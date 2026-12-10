import { allStar, player, season, team } from "../index.ts";
import { idb } from "../../db/index.ts";
import type Cache from "../../db/Cache.ts";
import { g, helpers, local, toUI } from "../../util/index.ts";
import type {
	BasketballRotation,
	Player,
	MinimalPlayerRatings,
	Conditions,
} from "../../../common/types.ts";
import {
	bySport,
	COMPOSITE_WEIGHTS,
	DEFAULT_PLAY_THROUGH_INJURIES,
	isSport,
	PHASE,
} from "../../../common/index.ts";
import playThroughInjuriesFactor from "../../../common/playThroughInjuriesFactor.ts";
import {
	getBasketballGameAvailability,
	getBasketballHonoredRestPids,
	getBasketballOvrPercentiles,
	getBasketballRotationPlayerInput,
	getBasketballRotationMinutes,
	getGameEffectiveBasketballMinutes,
	getLeagueRotationOvrPercentiles,
} from "../team/basketballMinutes.ts";
import reconcileBasketballRotation from "../team/reconcileBasketballRotation.ts";
import { getActiveRestPids } from "../team/restNextGame.ts";

const MAX_NUM_PLAYERS_PACE = 7;

const SKIP_PLAYER_STATS = new Set(["minAvailable"]);

// Is this a game 6/7 (generalized to other playoff series lengths than 7)
export const isGame6EliminationGameOrGame7 = async (
	playoffs: boolean,
	tid: number,
) => {
	if (!playoffs) {
		return false;
	}

	const playoffSeries = await idb.cache.playoffSeries.get(g.get("season"));
	if (playoffSeries) {
		if (playoffSeries.currentRound === -1) {
			return true;
		}

		const roundSeries = playoffSeries.series[playoffSeries.currentRound];
		const numGames = g.get("numGamesPlayoffSeries", "current")[
			playoffSeries.currentRound
		];
		if (roundSeries !== undefined && numGames !== undefined) {
			for (const series of roundSeries) {
				if (
					series.away?.tid !== undefined &&
					(tid === series.home.tid || tid === series.away.tid)
				) {
					const numGamesSeries = series.away.won + series.home.won;

					// Game 7?
					if (numGamesSeries === numGames - 1) {
						return true;
					}

					// Elimination game 6?
					if (numGamesSeries === numGames - 2) {
						const eliminationGame =
							series.home.tid === tid
								? series.home.won < series.away.won
								: series.away.won < series.home.won;
						return eliminationGame;
					}
				}
			}
		}
	}

	return false;
};

// Decrease rating by up to 40%
export const getNumConsecutiveGamesGFactor = (
	numConsecutiveGamesG: number,
	playoffs: boolean,
	game6EliminationGameOrGame7: boolean | undefined,
) => {
	const playoffsFactor = playoffs ? (game6EliminationGameOrGame7 ? 4 : 2) : 1;
	return helpers.bound(
		1 - (numConsecutiveGamesG / playoffsFactor) * 0.045,
		0.6,
		1,
	);
};

export const getBasketballCompositeInjuryFactor = (
	composite: string,
	injuryFactor: number,
) => (composite === "turnovers" ? 1 : injuryFactor);

let playerStats: Record<string, number | number[]>;
let teamStats: Record<string, number>;

const COMPOSITE_WEIGHTS_ENTRIES = Object.entries(COMPOSITE_WEIGHTS);
const COMPOSITE_WEIGHTS_KEYS = Object.keys(COMPOSITE_WEIGHTS);
const BASKETBALL_COMPOSITE_KEYS = isSport("basketball")
	? COMPOSITE_WEIGHTS_KEYS
	: undefined;

const baseCompositeCache = new WeakMap<
	MinimalPlayerRatings,
	{ ovr: number; vals: Float64Array }
>();

const fuzzedRatingCache = new WeakMap<
	MinimalPlayerRatings,
	{
		ovr: number;
		fuzz: number;
		ovrs: any;
		fuzzedOvr: number;
		fuzzedOvrs: any;
	}
>();

export const getActualPlayThroughInjuries = (
	t: { tid: number; playThroughInjuries: [number, number] } | "default",
) => {
	if (t === "default" || g.get("spectator")) {
		return DEFAULT_PLAY_THROUGH_INJURIES;
	}

	if (g.get("userTids").includes(t.tid)) {
		return t.playThroughInjuries;
	}

	return DEFAULT_PLAY_THROUGH_INJURIES;
};

export const processTeam = async (
	teamInput: {
		tid: number;
		playThroughInjuries: [number, number];
		depth?: any;
		basketballRotation?: BasketballRotation;
		restNextGame?: { season: number; pids: number[] };
		rotationOvrPercentiles?: ReadonlyMap<number, number>;
	},
	teamSeason: {
		won: number;
		lost: number;
		tied: number;
		otl: number;
		cid: number;
		did: number;
	},
	players: Player<MinimalPlayerRatings>[],
	exhibitionGame?: boolean,
) => {
	if (!playerStats) {
		playerStats = {};
		for (const key of player.stats.raw) {
			if (!SKIP_PLAYER_STATS.has(key) && !key.startsWith("opp")) {
				playerStats[key] = 0;
			}
		}
	}

	if (!teamStats) {
		teamStats = {};
		for (const key of team.stats.raw) {
			if (!key.startsWith("opp")) {
				teamStats[key] = 0;
			}
		}
		if (isSport("basketball")) {
			// ba is still recorded as a player stat for some reason, but not a team stat, so we need to add it here so it gets tracked for the box score correctly
			teamStats.ba = 0;
		}
	}

	const allStarGame = teamInput.tid === -1 || teamInput.tid === -2;

	if (!allStarGame) {
		players.sort((a, b) => a.rosterOrder - b.rosterOrder);
	}

	if (isSport("basketball")) {
		if (local.playerOvrMeanStdStale) {
			await player.updateOvrMeanStd(idb.cache, local);
		}
		for (let i = 0; i < players.length; i++) {
			player.updateValuesSync(players[i]!, local);
		}
	}

	const basketball = isSport("basketball");
	// Initialize team composite rating object
	const compositeRating: any = {};

	if (basketball) {
		for (let i = 0; i < BASKETBALL_COMPOSITE_KEYS!.length; i++) {
			compositeRating[BASKETBALL_COMPOSITE_KEYS![i]!] = 0;
		}
	}

	const playoffs = g.get("phase") === PHASE.PLAYOFFS;
	const currentSeason = g.get("season");
	const userTids = g.get("userTids");
	const spectator = g.get("spectator");
	const isAiOrSpectator = !userTids.includes(teamInput.tid) || spectator;

	const actualPlayThroughInjuries = getActualPlayThroughInjuries(teamInput);

	// Players the user rests this game. This is not an injury: they are only
	// unavailable, so the rotation's injury coverage moves their minutes. Rest
	// is dropped if it would leave too few players for a lineup.
	const restingPids =
		basketball && !isAiOrSpectator && !exhibitionGame && !allStarGame
			? getActiveRestPids(teamInput)
			: undefined;
	const restedPids =
		restingPids && restingPids.size > 0
			? getBasketballHonoredRestPids({
					players,
					playThroughInjuries: actualPlayThroughInjuries[playoffs ? 1 : 0],
					restingPids,
					available: getBasketballGameAvailability({
						players,
						playThroughInjuries: actualPlayThroughInjuries[playoffs ? 1 : 0],
						numPlayersOnCourt: g.get("numPlayersOnCourt"),
						restingPids,
					}),
				})
			: new Set<number>();

	// Injury-adjusted ovr
	const playersCurrent = new Array(players.length);
	for (let i = 0; i < players.length; i++) {
		const p = players[i]!;
		const rLast = p.ratings.at(-1)!;
		let cachedFuzz = fuzzedRatingCache.get(rLast);
		if (
			cachedFuzz === undefined ||
			cachedFuzz.ovr !== rLast.ovr ||
			cachedFuzz.fuzz !== rLast.fuzz ||
			cachedFuzz.ovrs !== rLast.ovrs
		) {
			cachedFuzz = {
				ovr: rLast.ovr,
				fuzz: rLast.fuzz,
				ovrs: rLast.ovrs,
				fuzzedOvr: player.fuzzRating(rLast.ovr, rLast.fuzz),
				fuzzedOvrs: player.fuzzOvrs(rLast.ovrs, rLast.fuzz),
			};
			fuzzedRatingCache.set(rLast, cachedFuzz);
		}
		playersCurrent[i] = {
			pid: p.pid,
			injury: p.injury,
			value: p.value,
			ratings: {
				ovr: cachedFuzz.fuzzedOvr,
				ovrs: cachedFuzz.fuzzedOvrs,
				pos: rLast.pos,
			},
		};
	}
	const ovr = team.ovr(
		restedPids.size > 0
			? playersCurrent.filter((p) => !restedPids.has(p.pid))
			: playersCurrent,
		{
			accountForInjuredPlayers: {
				numDaysInFuture: 0,
				playThroughInjuries: actualPlayThroughInjuries,
			},
			playoffs,
		},
	);

	const t: any = {
		id: teamInput.tid,
		pace: 0,
		won: teamSeason.won,
		lost: teamSeason.lost,
		tied: season.hasTies("current") ? teamSeason.tied : undefined,
		otl: g.get("otl", "current") ? teamSeason.otl : undefined,
		cid: teamSeason.cid,
		did: teamSeason.did,
		ovr,
		stat: {},
		player: [],
		synergy: {
			off: 0,
			def: 0,
			reb: 0,
		},
		compositeRating,
		depth: teamInput.depth,
	};

	const playThroughInjuries = actualPlayThroughInjuries[playoffs ? 1 : 0];

	let game6EliminationGameOrGame7: boolean | undefined;

	for (const p of players) {
		const injuryFactor = playThroughInjuriesFactor(p.injury.gamesRemaining);

		// p.jerseyNumber fallback is for exhibition game players for the current season with no stats
		const jerseyNumber =
			p.stats.length > 0 ? p.stats.at(-1).jerseyNumber : p.jerseyNumber;

		const rating = p.ratings.at(-1)!;
		const playerCompositeRatings: any = {};
		const p2 = {
			id: p.pid,
			pid: p.pid, // for getDepthPlayers, eventually do it all this way
			name: `${p.firstName} ${p.lastName}`,
			age: currentSeason - p.born.year,
			pos: rating.pos,
			valueNoPot: p.valueNoPot * injuryFactor,
			stat: {} as any,
			compositeRating: playerCompositeRatings,
			skills: rating.skills,
			injury: {
				...p.injury,
				playingThrough:
					p.injury.gamesRemaining > 0 &&
					p.injury.gamesRemaining <= playThroughInjuries,
			},
			injured: p.injury.gamesRemaining > playThroughInjuries,
			jerseyNumber,
			ptModifier: p.ptModifier,
			targetMinutes: p.targetMinutes,
			usageBias: p.usageBias ?? 1,
			ovrs: rating.ovrs,
		};

		// A resting player sits out like an injured one, without any injury.
		if (restedPids.has(p.pid)) {
			p2.injured = true;
			(p2 as typeof p2 & { resting?: true }).resting = true;
		}

		// Reset ptModifier for AI teams. This should not be necessary since it should always be 1, but let's be safe.
		if (isAiOrSpectator) {
			p2.ptModifier = 1;
			p2.targetMinutes = undefined;
			p2.usageBias = 1;
		}
		const seasonStats: Record<string, number> = {};

		// These use the same formulas as the skill definitions in player.skills!
		if (basketball) {
			let baseComp = baseCompositeCache.get(rating);
			if (baseComp === undefined || baseComp.ovr !== rating.ovr) {
				const vals = new Float64Array(COMPOSITE_WEIGHTS_ENTRIES.length);
				for (let wi = 0; wi < COMPOSITE_WEIGHTS_ENTRIES.length; wi++) {
					const weightInfo = COMPOSITE_WEIGHTS_ENTRIES[wi]![1];
					vals[wi] = player.compositeRating(
						rating,
						weightInfo.ratings,
						weightInfo.weights,
						false,
					);
				}
				baseComp = { ovr: rating.ovr, vals };
				baseCompositeCache.set(rating, baseComp);
			}
			const baseVals = baseComp.vals;
			for (let wi = 0; wi < COMPOSITE_WEIGHTS_ENTRIES.length; wi++) {
				const k = COMPOSITE_WEIGHTS_KEYS[wi]!;
				const compositeInjuryFactor =
					k === "turnovers" ? 1 : injuryFactor;
				playerCompositeRatings[k] = baseVals[wi]! * compositeInjuryFactor;
			}
			playerCompositeRatings.usage = playerCompositeRatings.usage ** 1.9;
		} else {
			for (const [k, weightInfo] of COMPOSITE_WEIGHTS_ENTRIES) {
				const compositeInjuryFactor = injuryFactor;
				p2.compositeRating[k] =
					player.compositeRating(
						rating,
						weightInfo.ratings,
						weightInfo.weights,
						false,
					) * compositeInjuryFactor;

				if (isSport("hockey") && k === "goalkeeping") {
					const numConsecutiveGamesG = p.numConsecutiveGamesG ?? 0;

					if (p.numConsecutiveGamesG !== undefined) {
						(p2 as any).numConsecutiveGamesG = p.numConsecutiveGamesG;
					}

					if (numConsecutiveGamesG > 0) {
						if (playoffs && game6EliminationGameOrGame7 === undefined) {
							game6EliminationGameOrGame7 = await isGame6EliminationGameOrGame7(
								playoffs,
								teamInput.tid,
							);
						}

						p2.compositeRating[k] *= await getNumConsecutiveGamesGFactor(
							numConsecutiveGamesG,
							playoffs,
							game6EliminationGameOrGame7,
						);
					}
				}
			}
		}
		const seasonStatsKeys = bySport({
			baseball: [
				"pa",
				"bb",
				"hbp",
				"sf",
				"h",
				"2b",
				"3b",
				"hr",
				"er",
				"outs",
				"w",
				"l",
				"sv",
				"bs",
				"hld",
				"sb",
			],
			basketball: undefined,
			football: [
				"pssTD",
				"rusTD",
				"recTD",
				"defSk",
				"fmb",
				"defInt",
				"pssInt",
				"krTD",
				"prTD",
				"defFmbFrc",
			],
			hockey: ["shG", "evG", "ppG", "shA", "evA", "ppA"],
		});
		if (seasonStatsKeys !== undefined) {
			// Only look at regular season stats for All-Star Game, in case All-Star Game is in playoffs
			const regularSeason = allStarGame || g.get("phase") < PHASE.PLAYOFFS;
			const pSeasonStats = await idb.getCopy.playersPlus(p, {
				stats: seasonStatsKeys,
				season: g.get("season"),
				regularSeason,
				playoffs: !regularSeason,
				mergeStats: "totOnly",
			});
			for (const key of seasonStatsKeys) {
				seasonStats[key] = pSeasonStats?.stats[key] ?? 0;
			}
			(p2 as any).seasonStats = seasonStats;
		}
		if (isSport("baseball")) {
			(p2 as any).pFatigue = p.pFatigue ?? 0;
		}

		p2.stat = {
			...playerStats,

			// Starters will play at least 3 minutes before being subbed out, after that the default here doesn't matter
			courtTime: -3,
			benchTime: 0,
			energy: 1,
			offPossOn: 0,
			defPossOn: 0,
		};

		if (player.stats.byPos) {
			for (const key of player.stats.byPos) {
				p2.stat[key] = [];
			}
		}

		t.player.push(p2);
	}

	for (const p of t.player) {
		delete p.pid;
	}

	if (isSport("basketball")) {
		const userControlled =
			g.get("userTids").includes(t.id) && !g.get("spectator");
		const minutesPlayers = players.map((p) => {
			const ratings = p.ratings.at(-1)!;
			return getBasketballRotationPlayerInput({
				pid: p.pid,
				rosterOrder: p.rosterOrder,
				ratings: ratings as unknown as Record<string, unknown>,
				challengeNoRatings: userControlled && g.get("challengeNoRatings"),
				useFuzzedRatings: userControlled,
				ovrPercentile: teamInput.rotationOvrPercentiles?.get(p.pid),
			});
		});
		const planned = getBasketballRotationMinutes({
			rotation: userControlled ? teamInput.basketballRotation : undefined,
			players: minutesPlayers,
			numPlayersOnCourt: g.get("numPlayersOnCourt"),
			playoffs,
		});
		if (!planned.gameReady) {
			const message = `Cannot start a basketball game: planned minutes must total ${48 * g.get("numPlayersOnCourt")} before simulating. Fix the custom plan on the Roster page.`;
			if (userControlled) {
				await toUI("showEvent", [
					{
						type: "error",
						text: message,
						persistent: false,
						extraClass: "notification-danger",
					},
				]);
			}
			throw new Error(message);
		}
		const available = getBasketballGameAvailability({
			players,
			playThroughInjuries,
			numPlayersOnCourt: g.get("numPlayersOnCourt"),
			restingPids,
		});
		const effective = getGameEffectiveBasketballMinutes({
			playoffs,
			players: minutesPlayers.map((p, i) => ({
				...p,
				available: available[i]!,
				value:
					userControlled && g.get("challengeNoRatings")
						? undefined
						: t.player[i]!.valueNoPot,
			})),
			minutesByPid: planned.minutesByPid,
			numPlayersOnCourt: g.get("numPlayersOnCourt"),
			regulationMinutes: g.get("quarterLength") * g.get("numPeriods"),
			noInjuryMinutesIncreasePids: userControlled
				? (teamInput.basketballRotation?.noInjuryMinutesIncreasePids ?? [])
				: [],
			rotationDepth: userControlled
				? teamInput.basketballRotation?.rotationDepth
				: undefined,
			coreReliance: userControlled
				? teamInput.basketballRotation?.coreReliance
				: undefined,
			currentMinutesOverrideByPid: userControlled
				? teamInput.basketballRotation?.currentMinutesOverrideByPid
				: undefined,
			currentMinutesOverrideContext: userControlled
				? teamInput.basketballRotation?.currentMinutesOverrideContext
				: undefined,
		});
		for (const p of t.player) {
			p.plannedMinutes = effective[p.id] ?? 0;
		}

		t.pace = 0;

		let numPlayers = 0;
		for (const p of t.player) {
			if (
				(p.injury.gamesRemaining === 0 || p.injury.playingThrough) &&
				!p.resting
			) {
				numPlayers += 1;
				t.pace += p.compositeRating.pace;

				if (numPlayers >= MAX_NUM_PLAYERS_PACE) {
					break;
				}
			}
		}

		if (numPlayers > 0) {
			t.pace /= numPlayers;
		}
		t.pace = t.pace * 15 + 100; // Scale between 100 and 115

		if (allStarGame) {
			t.pace *= 1.15;
		}
	}

	t.stat = { ...teamStats, pts: 0, ptsQtrs: isSport("baseball") ? [] : [0] };

	if (team.stats.byPos) {
		for (const key of team.stats.byPos) {
			if (!key.startsWith("opp")) {
				t.stat[key] = [];
			}
		}
	}

	return t;
};

/**
 * Load the teams specified by tids into an object of team objects.
 *
 * The team objects contain all the information needed to simulate games. It would be more efficient if it only loaded team data for teams that are actually playing, particularly in the playoffs.
 *
 * @memberOf core.game
 * @param {IDBTransaction} ot An IndexedDB transaction on players and teams.
 * @returns {Promise<Record<number, undefined | ReturnType<typeof processTeam>>>} Resolves to a record of team objects, ordered by tid.
 */
const leagueRotationPercentileCache = new WeakMap<
	Cache,
	{
		version: number;
		result: {
			trueOvrPercentiles: Map<number, number> | undefined;
			fuzzedOvrPercentiles: Map<number, number> | undefined;
		};
	}
>();

const getLeagueRotationOvrPercentileMaps = async () => {
	const cache = idb.cache;
	const cached = leagueRotationPercentileCache.get(cache);
	const version = cache._playerRosterVersion;
	if (cached !== undefined && cached.version === version) {
		return cached.result;
	}
	const players = await cache.players.indexGetAll("playersByTid", [
		0,
		Infinity,
	]);
	const versionAfterRead = cache._playerRosterVersion;
	const activeForTrue: { pid: number; ovr: number }[] = [];
	for (let i = 0; i < players.length; i++) {
		const p = players[i]!;
		if (p.tid >= 0) {
			activeForTrue.push({ pid: p.pid, ovr: p.ratings.at(-1)!.ovr });
		}
	}
	const result = {
		trueOvrPercentiles: getBasketballOvrPercentiles(activeForTrue),
		fuzzedOvrPercentiles: getLeagueRotationOvrPercentiles(players),
	};
	leagueRotationPercentileCache.set(cache, {
		version: versionAfterRead,
		result,
	});
	return result;
};

const loadTeams = async (tids: number[], conditions: Conditions) => {
	const teams: Record<
		number,
		undefined | Awaited<ReturnType<typeof processTeam>>
	> = {};
	if (tids.length === 2 && tids.includes(-1) && tids.includes(-2)) {
		// All-Star Game
		const allStars = await allStar.getOrCreate(g.get("season"));
		if (!allStars) {
			throw new Error("Should never happen");
		}
		if (!allStars.finalized) {
			await allStar.draftAll();
		}
		if (allStars.dunk && allStars.dunk.winner === undefined) {
			while (true) {
				const type = await allStar.dunkContest.simNextDunkEvent(conditions);
				if (type === "all") {
					break;
				}
			}
		}
		if (allStars.three && allStars.three.winner === undefined) {
			while (true) {
				const type = await allStar.threeContest.simNextThreeEvent(conditions);
				if (type === "all") {
					break;
				}
			}
		}

		for (const tid of tids) {
			const allStarsTeamInd = tid === -1 ? 0 : 1;
			const players = (
				await Promise.all(
					allStars.teams[allStarsTeamInd].map(async ({ pid }) => {
						const p = await idb.cache.players.get(pid);

						if (!p) {
							// Can happen if player was deleted before starting sim
							return;
						}

						return p;
					}),
				)
			).filter((p) => p !== undefined) as Player[];

			const depth = await team.genDepth(players);

			teams[tid] = await processTeam(
				{
					tid,
					playThroughInjuries: [0, 0],
					depth,
				},
				{
					cid: -1,
					did: -1,
					won: 0,
					lost: 0,
					tied: 0,
					otl: 0,
				},
				players,
			);
		}
	} else {
		const leagueRotationQuality = isSport("basketball")
			? await getLeagueRotationOvrPercentileMaps()
			: undefined;
		if (isSport("basketball") && !g.get("spectator")) {
			await reconcileBasketballRotation(
				tids.filter((tid) => g.get("userTids").includes(tid)),
				{
					rotationOvrPercentiles: g.get("challengeNoRatings")
						? undefined
						: leagueRotationQuality?.fuzzedOvrPercentiles,
				},
			);
		}
		const prepared = await Promise.allSettled(
			tids.map(async (tid) => {
				const [players, team, teamSeason] = await Promise.all([
					idb.cache.players.indexGetAll("playersByTid", tid),
					idb.cache.teams.get(tid),
					idb.cache.teamSeasons.indexGet("teamSeasonsByTidSeason", [
						tid,
						g.get("season"),
					]),
				]);

				if (!team) {
					throw new Error("Invalid tid");
				}
				if (!teamSeason) {
					throw new Error("Team season not found");
				}

				const userControlled =
					g.get("userTids").includes(tid) && !g.get("spectator");
				teams[tid] = await processTeam(
					{
						...team,
						rotationOvrPercentiles: userControlled
							? g.get("challengeNoRatings")
								? undefined
								: leagueRotationQuality?.fuzzedOvrPercentiles
							: leagueRotationQuality?.trueOvrPercentiles,
					},
					teamSeason,
					players,
				);
			}),
		);
		for (const result of prepared) {
			if (result.status === "rejected") {
				throw result.reason;
			}
		}
	}

	return teams;
};

export default loadTeams;
