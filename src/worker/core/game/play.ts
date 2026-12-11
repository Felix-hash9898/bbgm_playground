import initUILocalGames from "../../util/initUILocalGames.ts";
import runDay, { drainDayCommit } from "./runDay.ts";
import { ALL_STAR_GAME_ONLY, isSport, PHASE } from "../../../common/index.ts";
import {
	GameSim,
	allStar,
	freeAgents,
	phase,
	player,
	season,
	team,
	trade,
} from "../index.ts";
import loadTeams from "./loadTeams.ts";
import updatePlayoffSeries from "./updatePlayoffSeries.ts";
import writeGameStats from "./writeGameStats.ts";
import writePlayerStats, {
	P_FATIGUE_DAILY_REDUCTION,
} from "./writePlayerStats.ts";
import writeTeamStats from "./writeTeamStats.ts";
import { idb } from "../../db/index.ts";
import {
	advStats,
	g,
	helpers,
	lock,
	logEvent,
	toUI,
	updatePlayMenu,
	updateStatus,
	recomputeLocalUITeamOvrs,
	local,
} from "../../util/index.ts";
import type {
	Conditions,
	GameResults,
	LocalStateUI,
	ScheduleGame,
	UpdateEvents,
} from "../../../common/types.ts";
import allowForceTie from "../../../common/allowForceTie.ts";
import getWinner from "../../../common/getWinner.ts";
import { setLiveSimRatingsStatsPopoverPlayers } from "./setLiveSimRatingsStatsPopoverPlayers.ts";
import { getOneUpcomingGame } from "../../util/recomputeLocalUITeamOvrs.ts";
import {
	getDaysOffBeforeGame,
	getDaysOffSimulationPlan,
} from "../season/getBasketballPlayoffDaysOff.ts";
import { isTeamRosterOrderClean } from "../team/rosterAutoSort.basketball.ts";
import { isStandardContract } from "../contracts/contractTwoWay.ts";
import { consumeRestAfterGames } from "../team/restNextGame.ts";

type GameDayPipeline = {
	gidsKey: string;
	results: GameResults[];
};

const yieldMacrotask = () =>
	new Promise<void>((resolve) => {
		if (typeof MessageChannel !== "undefined") {
			const channel = new MessageChannel();
			channel.port1.onmessage = () => {
				channel.port1.onmessage = null;
				resolve();
			};
			channel.port2.postMessage(null);
		} else {
			setTimeout(resolve, 0);
		}
	});

const scheduleGidsKey = (schedule: ScheduleGame[]) => {
	let key = "";
	for (let i = 0; i < schedule.length; i++) {
		key += i > 0 ? `,${schedule[i]!.gid}` : String(schedule[i]!.gid);
	}
	return key;
};

export const updateUIAfterDaysOff = async (
	conditions: Conditions,
	dependencies: {
		recomputeLocalUITeamOvrs: typeof recomputeLocalUITeamOvrs;
		realtimeUpdate: (
			updateEvents: UpdateEvents,
			conditions: Conditions,
		) => Promise<void>;
	} = {
		recomputeLocalUITeamOvrs,
		realtimeUpdate: async (updateEvents, conditions) => {
			await toUI("realtimeUpdate", [updateEvents], conditions);
		},
	},
) => {
	await dependencies.recomputeLocalUITeamOvrs();
	await dependencies.realtimeUpdate(["gameSim"], conditions);
};

export const processDayOver = async (
	conditions: Conditions,
	pidsInjuredOneGameOrLess: Set<number>,
	updateEvents: UpdateEvents,
) => {
	local.minFractionDiffs = undefined;

	const healedTexts: string[] = [];

	// Injury countdown - This must be after games are saved, of there is a race condition involving new injury assignment in writeStats. Free agents are handled in decreaseDemands.
	const players = await idb.cache.players.indexGetAll("playersByTid", [
		0,
		Infinity,
	]);

	const toPut: typeof players = [];
	const userTid = g.get("userTid");
	const baseball = isSport("baseball");
	for (const p of players) {
		let changed = false;

		if (p.injury.gamesRemaining > 0) {
			if (p.injury.skipDailyCountdown) {
				delete p.injury.skipDailyCountdown;
			} else {
				p.injury.gamesRemaining -= 1;
			}
			changed = true;
		}

		if (baseball && p.pFatigue !== undefined && p.pFatigue > 0) {
			p.pFatigue = helpers.bound(p.pFatigue - P_FATIGUE_DAILY_REDUCTION, 0, 80);
			changed = true;
		}

		// Is it already over?
		if (p.injury.type !== "Healthy" && p.injury.gamesRemaining <= 0) {
			const score = p.injury.score;
			p.injury = {
				type: "Healthy",
				gamesRemaining: 0,
			};
			changed = true;
			const healedText = `${
				p.ratings.at(-1)!.pos
			} <a href="${helpers.leagueUrl(["player", p.pid])}">${p.firstName} ${
				p.lastName
			}</a>`;

			if (p.tid === userTid && !pidsInjuredOneGameOrLess.has(p.pid)) {
				healedTexts.push(healedText);
			}

			await logEvent(
				{
					type: "healed",
					text: `${healedText} has recovered from ${helpers.pronoun(
						g.get("gender"),
						"his",
					)} injury.`,
					showNotification: false,
					pids: [p.pid],
					tids: [p.tid],
					score,
				},
				conditions,
			);
		}

		// Also check for gamesUntilTradable
		if (p.gamesUntilTradable === undefined) {
			p.gamesUntilTradable = 0; // Initialize for old leagues

			changed = true;
		} else if (p.gamesUntilTradable > 0) {
			p.gamesUntilTradable -= 1;
			changed = true;
		}

		if (changed) {
			toPut.push(p);
		}
	}
	await idb.cache.players.putAll(toPut);

	if (healedTexts.length > 0) {
		await logEvent(
			{
				type: "healedList",
				text: healedTexts.join("<br>"),
				showNotification: true,
				saveToDb: false,
			},
			conditions,
		);
	}

	// Tragic deaths only happen during the regular season!
	if (
		g.get("phase") !== PHASE.PLAYOFFS &&
		Math.random() < g.get("tragicDeathRate") &&
		!g.get("repeatSeason") &&
		!g.get("forceHistoricalRosters")
	) {
		await player.killOne(conditions);

		if (g.get("stopOnInjury")) {
			await lock.set("stopGameSim", true);
		}

		updateEvents.push("playerMovement");
	}

	// Do this stuff after injuries, so autoSign knows the injury status of players for the next game
	const currentPhase = g.get("phase");
	if (
		currentPhase === PHASE.REGULAR_SEASON ||
		currentPhase === PHASE.AFTER_TRADE_DEADLINE
	) {
		await freeAgents.decreaseDemands();
		await freeAgents.autoSign();
	}
	if (currentPhase === PHASE.REGULAR_SEASON) {
		await trade.betweenAiTeams({ deferUiRefresh: true });
	}
};

export const processDaysOffBeforeGame = async (
	nextGameDay: number | undefined,
	conditions: Conditions,
	maxDays: number = Infinity,
) => {
	if (
		nextGameDay === undefined ||
		!isSport("basketball") ||
		g.get("phase") !== PHASE.PLAYOFFS
	) {
		return 0;
	}

	const games = await idb.cache.games.getAll();
	const season = g.get("season");
	const numDaysOff = getDaysOffBeforeGame(
		nextGameDay,
		games,
		season,
		g.get("basketballPlayoffDaysProcessedThrough"),
	);
	const numDaysOffToProcess = Math.min(numDaysOff, maxDays);
	const firstDayToProcess = nextGameDay - numDaysOff;
	for (let i = 0; i < numDaysOffToProcess; i++) {
		await runDay(async () => {
			await processDayOver(conditions, new Set(), []);

			const daysProcessedThrough = {
				day: firstDayToProcess + i,
				season,
			};
			await idb.cache.gameAttributes.put({
				key: "basketballPlayoffDaysProcessedThrough",
				value: daysProcessedThrough,
			});
			g.setWithoutSavingToDB(
				"basketballPlayoffDaysProcessedThrough",
				daysProcessedThrough,
			);
		});
	}

	return numDaysOffToProcess;
};

type GameDayViewUpdates = {
	days: number;
	pending: Set<UpdateEvents[number]>;
	// Top bar results (user's games, All-Star Game) not sent to the UI yet
	games: LocalStateUI["games"];
};

/**
 * Play one or more days of games.
 *
 * This also handles the case where there are no more games to be played by switching the phase to either the playoffs or before the draft, as appropriate.
 *
 * @memberOf core.game
 * @param {number} numDays An integer representing the number of days to be simulated. If numDays is larger than the number of days remaining, then all games will be simulated up until either the end of the regular season or the end of the playoffs, whichever happens first.
 * @param {boolean} start Is this a new request from the user to play games (true) or a recursive callback to simulate another day (false)? If true, then there is a check to make sure simulating games is allowed. Default true.
 * @param {number?} gidOneGame Game ID number if we just want to sim one game rather than the whole day. Must be defined if playByPlay is true.
 * @param {boolean?} playByPlay When true, an array of strings representing the play-by-play game simulation are included in the api.realtimeUpdate raw call.
 */
const SPECULATIVE_NEXT_DAY = false as boolean;

const play = async (
	numDays: number,
	conditions: Conditions,
	start: boolean = true,
	gidOneGame?: number,
	playByPlay?: boolean,
	viewUpdates?: GameDayViewUpdates,
	pipelineHolder?: { current: GameDayPipeline | undefined },
) => {
	if (
		start &&
		isSport("basketball") &&
		numDays > 1 &&
		gidOneGame === undefined
	) {
		viewUpdates = { days: 0, pending: new Set(), games: [] };
	}
	if (start && !pipelineHolder) {
		pipelineHolder = { current: undefined };
	}
	const publishViewUpdates = async () => {
		if (viewUpdates && viewUpdates.pending.size > 0) {
			// Only durable days are published.
			await drainDayCommit();
			const events = [...viewUpdates.pending];
			await toUI("realtimeUpdate", [events]);
			viewUpdates.pending.clear();
		}
	};
	// Send held top bar results, and optionally the current upcoming entry.
	// Callers make sure every held result's day is already saved.
	const publishTopBarGames = async (withUpcoming: boolean) => {
		const gamesToUi = viewUpdates ? viewUpdates.games.splice(0) : [];
		if (withUpcoming) {
			const upcomingGame = await getOneUpcomingGame();
			if (upcomingGame) {
				gamesToUi.push(upcomingGame);
			}
		}
		if (gamesToUi.length > 0) {
			await toUI("mergeGames", [gamesToUi]);
		}
	};
	let showingPendingScore = false;
	const clearPendingScore = () => {
		if (showingPendingScore) {
			showingPendingScore = false;
			void toUI("updateLocal", [{ pendingGameScore: undefined }]).catch(
				console.error,
			);
		}
	};

	// This is called when there are no more games to play, either due to the user's request (e.g. 1 week) elapsing or at the end of the regular season
	const cbNoGames = async (playoffsOver: boolean = false) => {
		await drainDayCommit();
		// A request can end before its last planned day (end of the schedule,
		// Stop), with results still held for the top bar.
		if (viewUpdates && viewUpdates.games.length > 0) {
			await publishTopBarGames(true);
		}
		await updateStatus("Saving...");
		await idb.cache.flush(undefined, {
			retainCommittedPlayerJournal: idb.cache.playerDayJournalEnabled,
		});
		await publishViewUpdates();
		await updateStatus("Idle");

		let handedOff = false;
		const transitionTo = async (
			nextPhase: typeof PHASE.PLAYOFFS | typeof PHASE.DRAFT_LOTTERY,
		) => {
			handedOff = true;
			// newPhase acquires its lock synchronously before its first await.
			const transition = phase.newPhase(
				nextPhase,
				conditions,
				gidOneGame !== undefined,
			);
			const release = lock.set("gameSim", false);
			const settled = await Promise.allSettled([transition, release]);
			for (const result of settled) {
				if (result.status === "rejected") {
					throw result.reason;
				}
			}
		};

		// Check to see if the season is over
		const schedule = await season.getSchedule();
		if (g.get("phase") < PHASE.PLAYOFFS) {
			if (schedule.length === 0) {
				await transitionTo(PHASE.PLAYOFFS);
			}
		} else if (playoffsOver) {
			await transitionTo(PHASE.DRAFT_LOTTERY);
		}

		if (schedule.length > 0 && !playoffsOver) {
			const allStarNext = await allStar.nextGameIsAllStar(schedule);

			if (allStarNext && gidOneGame === undefined) {
				await toUI(
					"realtimeUpdate",
					[
						[],
						helpers.leagueUrl(
							ALL_STAR_GAME_ONLY ? ["all_star", "teams"] : ["all_star"],
						),
					],
					conditions,
				);
			}
		}

		if (!handedOff) {
			await lock.set("gameSim", false);
		}
		await updatePlayMenu();
	};

	// Saves a vector of results objects for a day, as is output from cbSimGames
	const cbSaveResults = async (results: GameResults[], dayOver: boolean) => {
		// Before writeGameStats, so LeagueTopBar can not update with game result
		if (gidOneGame !== undefined && playByPlay) {
			await toUI("updateLocal", [{ liveGameInProgress: true }]);

			// Run this before writing player stats
			await setLiveSimRatingsStatsPopoverPlayers(results);
		} else {
			// In case a live sim is still open in another tab
			local.liveSimRatingsStatsPopoverPlayers = undefined;
		}

		// Before writeGameStats, so injury is set correctly
		const { injuryTexts, pidsInjuredOneGameOrLess, stopPlay } =
			await writePlayerStats(results, conditions);

		let gameToUi: LocalStateUI["games"][number] | undefined;
		const gidsFinished: number[] = [];
		for (const result of results) {
			const att = await writeTeamStats(result);
			const maybeGameToUi = await writeGameStats(result, att, conditions);
			if (maybeGameToUi) {
				gameToUi = maybeGameToUi;
			}
			gidsFinished.push(result.gid);
		}

		// A rest request covers only the team's next game, so it ends with this
		// day's save (and survives if the day rolls back).
		if (isSport("basketball")) {
			await consumeRestAfterGames(
				results.flatMap((result) => [result.team[0].id, result.team[1].id]),
			);
		}

		// Delete finished games from schedule
		for (const gid of gidsFinished) {
			if (typeof gid === "number") {
				await idb.cache.schedule.delete(gid);
			}
		}

		// Invalidate leaders cache, if it exists
		local.seasonLeaders = undefined;

		if (g.get("phase") === PHASE.PLAYOFFS) {
			// Update playoff series W/L
			await updatePlayoffSeries(results, conditions);
		} else {
			// Update clinchedPlayoffs, only if there are games left in the schedule. Otherwise, this would be inaccruate (not correctly accounting for tiebreakers) and redundant (going to be called again on phase change)
			const schedule = await season.getSchedule();
			if (schedule.length > 0) {
				await team.updateClinchedPlayoffs(false, conditions);
			}
		}

		if (injuryTexts.length > 0) {
			await logEvent(
				{
					type: "injuredList",
					text: injuryTexts.join("<br>"),
					showNotification: true,
					persistent: stopPlay,
					hideInLiveGame: true,
					saveToDb: false,
				},
				conditions,
			);
		}

		// AI trades/signings defer their own refresh until this day is durable.
		const updateEvents: UpdateEvents = ["gameSim", "playerMovement"];

		if (dayOver) {
			await processDayOver(conditions, pidsInjuredOneGameOrLess, updateEvents);
		}

		await advStats();

		const playoffsOver =
			g.get("phase") === PHASE.PLAYOFFS &&
			(await season.newSchedulePlayoffsDay(undefined, {
				deferUiRefresh: true,
			}));

		return async () => {
			// More stuff for LeagueTopBar - update ovrs based on injuries, and (if user just played a game) update the score of the user's last game and add their next game
			// This is safe to do down here because injuries have been processed (if necessay) and games have been deleted from the schedule
			// Every result reaches the top bar once its day is saved. Dropping one
			// would leave a played game there as "upcoming", and the top bar stops
			// at the first game without a score, hiding all later results.
			const publishPoint =
				!viewUpdates ||
				viewUpdates.days === 0 ||
				viewUpdates.days % 16 === 0 ||
				numDays <= 1 ||
				playoffsOver ||
				lock.get("stopGameSim");
			if (publishPoint) {
				await drainDayCommit();
				if (viewUpdates) {
					if (gameToUi) {
						viewUpdates.games.push(gameToUi);
					}
					await publishTopBarGames(true);
				} else {
					// Also show next game
					const gamesToUi = gameToUi ? [gameToUi] : [];
					const upcomingGame = await getOneUpcomingGame();
					if (upcomingGame) {
						gamesToUi.push(upcomingGame);
					}
					if (gamesToUi.length > 0) {
						await toUI("mergeGames", [gamesToUi]);
					}
				}
			} else if (viewUpdates) {
				// Without waiting for this day's save: running this day already
				// settled the previous days, so their held results are saved.
				await publishTopBarGames(false);
				if (gameToUi) {
					viewUpdates.games.push(gameToUi);
				}
			}
			if (gameToUi) {
				clearPendingScore();
			}

			let raw;
			let url;

			// If there was a play by play done for one of these games, get it
			if (gidOneGame !== undefined && playByPlay) {
				for (const result of results) {
					if (result.playByPlay !== undefined) {
						raw = {
							gidOneGame,
							playByPlay: result.playByPlay,
						};
						url = helpers.leagueUrl(["live_game"]);
					}
				}

				// This is not ideal... it means no event will be sent to other open tabs. But I don't have a way of saying "send this update to all tabs except X" currently
				await toUI("realtimeUpdate", [updateEvents, url, raw], conditions);
			} else if (viewUpdates) {
				for (const event of updateEvents) {
					viewUpdates.pending.add(event);
				}
				viewUpdates.days += 1;
				if (
					viewUpdates.days === 1 ||
					viewUpdates.days % 16 === 0 ||
					numDays <= 1 ||
					playoffsOver ||
					lock.get("stopGameSim")
				) {
					await publishViewUpdates();
				}
			} else {
				url = undefined;
				await drainDayCommit();
				await toUI("realtimeUpdate", [updateEvents]);
			}

			if (numDays - 1 <= 0 || playoffsOver) {
				await cbNoGames(playoffsOver);
			} else {
				await play(
					numDays - 1,
					conditions,
					false,
					undefined,
					undefined,
					viewUpdates,
					pipelineHolder,
				);
			}
		};
	};

	const getResult = ({
		gid,
		day,
		teams,
		doPlayByPlay = false,
		homeCourtFactor = 1,
		neutralSite = false,
	}: {
		gid: number;
		day: number | undefined;
		teams: [any, any];
		doPlayByPlay?: boolean;
		homeCourtFactor?: number;
		neutralSite?: boolean;
	}) => {
		let dh;
		if (isSport("baseball")) {
			const dhSetting = g.get("dh");
			const cidHome = teams[0].cid;
			dh =
				dhSetting === "all" ||
				(Array.isArray(dhSetting) && dhSetting.includes(cidHome));
		}

		// In FBGM, need to do depth chart generation here (after deepCopy in forceWin case) to maintain referential integrity of players (same object in depth and team).
		for (const t of teams) {
			if (t.depth !== undefined) {
				t.depth = team.getDepthPlayers(t.depth, t.player, dh);
			}
		}

		let baseInjuryRate;
		const allStarGame = teams[0].id === -1 && teams[1].id === -2;
		if (allStarGame) {
			// Fewer injuries in All-Star Game, and no injuries in playoffs All-Star Game
			if (g.get("phase") === PHASE.PLAYOFFS) {
				baseInjuryRate = 0;
			} else {
				baseInjuryRate = g.get("injuryRate") / 4;
			}
		} else {
			baseInjuryRate = g.get("injuryRate");
		}

		return new GameSim({
			gid,
			day,
			teams,
			doPlayByPlay,
			homeCourtFactor,
			neutralSite: neutralSite || allStarGame,
			allStarGame,
			baseInjuryRate,

			// @ts-expect-error
			dh,
		}).run();
	};

	const simulateGamesForSchedule = async (
		schedule: ScheduleGame[],
		teams: Record<number, any>,
		emitPendingScore: boolean,
	) => {
		const results: GameResults[] = [];
		const scoringTid =
			isSport("basketball") && !playByPlay ? g.get("userTid") : undefined;
		const acceptResult = (result: GameResults) => {
			results.push(result);
			if (
				!emitPendingScore ||
				scoringTid === undefined ||
				showingPendingScore ||
				(result.team[0].id !== scoringTid && result.team[1].id !== scoringTid)
			) {
				return;
			}
			showingPendingScore = true;
			void toUI("updateLocal", [
				{
					pendingGameScore: {
						lid: g.get("lid"),
						gid: result.gid,
						teams: [
							{ tid: result.team[0].id, pts: result.team[0].stat.pts },
							{ tid: result.team[1].id, pts: result.team[1].stat.pts },
						],
					},
				},
			]).catch(console.error);
		};

		for (const game of schedule) {
			const doPlayByPlay = gidOneGame === game.gid && playByPlay;

			const teamsInput = [teams[game.homeTid], teams[game.awayTid]] as any;

			const forceTie = game.forceWin === "tie";
			const invalidForceTie =
				forceTie &&
				!allowForceTie({
					homeTid: game.homeTid,
					awayTid: game.awayTid,
					ties: season.hasTies("current"),
					phase: g.get("phase"),
					elam: g.get("elam"),
					elamASG: g.get("elamASG"),
				});

			if (g.get("godMode") && game.forceWin !== undefined && !invalidForceTie) {
				const NUM_TRIES = 2000;
				const START_CHANGING_HOME_COURT_ADVANTAGE = NUM_TRIES / 4;

				const forceWinHome = game.forceWin === game.homeTid;
				let homeCourtFactor = 1;

				let found = false;
				let homeWonLastGame = false;
				let homeWonCounter = 0;
				for (let i = 0; i < NUM_TRIES; i++) {
					if (i >= START_CHANGING_HOME_COURT_ADVANTAGE) {
						if (!forceTie) {
							// Scale from 1x to 3x linearly, after staying at 1x for some time
							homeCourtFactor =
								1 +
								(2 * (i - START_CHANGING_HOME_COURT_ADVANTAGE)) /
									(NUM_TRIES - START_CHANGING_HOME_COURT_ADVANTAGE);

							if (!forceWinHome) {
								homeCourtFactor = 1 / homeCourtFactor;
							}
						} else {
							// Keep track of homeWonCounter only after START_CHANGING_HOME_COURT_ADVANTAGE
							if (homeWonLastGame) {
								homeWonCounter += 1;
							} else {
								homeWonCounter -= 1;
							}

							// Scale from 1 to 3, where 3 happens when homeWonCounter is 1000
							homeCourtFactor =
								1 + Math.min(2, (Math.abs(homeWonCounter) * 2) / 1000);

							if (homeWonCounter > 0) {
								homeCourtFactor = 1 / homeCourtFactor;
							}
						}
					}

					const result = getResult({
						gid: game.gid,
						day: game.day,
						teams: helpers.deepCopy(teamsInput), // So stats start at 0 each time
						doPlayByPlay,
						homeCourtFactor,
					});

					const winner = getWinner([result.team[0].stat, result.team[1].stat]);
					let wonTid: number | undefined;
					if (winner === 0) {
						wonTid = result.team[0].id;
						homeWonLastGame = true;
					} else if (winner === 1) {
						wonTid = result.team[1].id;
						homeWonLastGame = false;
					}

					if (
						(forceTie && wonTid === undefined) ||
						(!forceTie && wonTid === game.forceWin)
					) {
						found = true;
						(result as any).forceWin = i + 1;
						acceptResult(result);
						break;
					}
				}

				if (!found) {
					const teamInfoCache = g.get("teamInfoCache");

					let suffix: string;
					if (game.forceWin === "tie") {
						const t = teamInfoCache[game.homeTid]!;
						const t2 = teamInfoCache[game.awayTid]!;

						suffix = `the ${t.region} ${t.name} tied the ${t2.region} ${
							t2.name
						}`;
					} else {
						const otherTid = forceWinHome ? game.awayTid : game.homeTid;
						const t = teamInfoCache[game.forceWin]!;
						const t2 = teamInfoCache[otherTid]!;

						suffix = `the ${t.region} ${t.name} beat the ${t2.region} ${
							t2.name
						}`;
					}

					await logEvent(
						{
							type: "error",
							text: `Could not find a simulation in ${helpers.numberWithCommas(
								NUM_TRIES,
							)} tries where ${suffix}.`,
							showNotification: true,
							persistent: true,
							saveToDb: false,
						},
						conditions,
					);
					await lock.set("stopGameSim", true);
				}
			} else {
				// Only do neutralSite when not forcing a win, since forcing a win uses homeCourtFactor and I don't want to worry about how that interacts with neutralSite
				const neutralSite =
					g.get("phase") === PHASE.PLAYOFFS &&
					(g.get("neutralSite") === "playoffs" ||
						(g.get("neutralSite") === "finals" && game.finals));

				const result = getResult({
					gid: game.gid,
					day: game.day,
					teams: teamsInput,
					doPlayByPlay,
					neutralSite,
				});
				acceptResult(result);
			}
		}

		return results;
	};

	// Simulates a day of games (whatever is in schedule) and passes the results to cbSaveResults
	const cbSimGames = async (
		schedule: ScheduleGame[],
		teams: Record<number, any>,
		dayOver: boolean,
	) => {
		const results = await simulateGamesForSchedule(schedule, teams, true);
		return cbSaveResults(results, dayOver);
	};

	const loadTeamsForSchedule = async (tids: Set<number>) => {
		return await loadTeams(Array.from(tids), conditions);
	};

	const canPrefetchNextDay = async (nextSchedule: ScheduleGame[]) => {
		if (lock.get("stopGameSim")) {
			return false;
		}
		if (
			nextSchedule.length === 0 ||
			(nextSchedule[0]?.homeTid === -3 && nextSchedule[0]?.awayTid === -3) ||
			(nextSchedule[0]?.homeTid === -1 && nextSchedule[0]?.awayTid === -2)
		) {
			return false;
		}
		if (typeof (idb.cache as any)._teamRosterVersion?.get !== "function") {
			return false;
		}
		const phaseVal = g.get("phase");
		if (phaseVal === PHASE.PLAYOFFS) {
			if (nextSchedule[0]?.day !== undefined) {
				const gap = getDaysOffBeforeGame(
					nextSchedule[0].day,
					await idb.cache.games.getAll(),
					g.get("season"),
					g.get("basketballPlayoffDaysProcessedThrough"),
				);
				if (gap > 0) {
					return false;
				}
			}
			return true;
		}
		const allTeams = await idb.cache.teams.getAll();
		const userTids = g.get("userTids");
		const autoOrSpec = Boolean(local.autoPlayUntil) || g.get("spectator");
		const minRosterSize = g.get("minRosterSize");
		const maxRosterSize = g.get("maxRosterSize");
		const trackedStdCount: Map<number, number> | undefined = (idb.cache as any)
			._teamStdCount;
		for (let i = 0; i < allTeams.length; i++) {
			const tm = allTeams[i]!;
			if (tm.disabled) {
				continue;
			}
			const isUserAndActive = !autoOrSpec && userTids.includes(tm.tid);
			let stdCount: number;
			if (trackedStdCount !== undefined && trackedStdCount.has(tm.tid)) {
				stdCount = trackedStdCount.get(tm.tid)!;
			} else {
				const roster = await idb.cache.players.indexGetAll(
					"playersByTid",
					tm.tid,
				);
				stdCount = 0;
				for (let j = 0; j < roster.length; j++) {
					if (isStandardContract(roster[j]!.contract)) {
						stdCount += 1;
					}
				}
			}
			if (stdCount < minRosterSize || stdCount > maxRosterSize) {
				return false;
			}
			if (
				(!isUserAndActive || tm.keepRosterSorted) &&
				!(await isTeamRosterOrderClean(tm.tid))
			) {
				return false;
			}
		}
		return true;
	};

	// Simulates a day of games. If there are no games left, it calls cbNoGames.
	// Promise is resolved after games are run
	const cbPlayGames = async () => {
		await updateStatus(`Playing (${helpers.daysLeft(false, numDays)})`);

		let schedule = await season.getSchedule(true);

		// If live game sim, only do that one game, not the whole day
		let dayOver = true;
		if (gidOneGame !== undefined) {
			const lengthBefore = schedule.length;
			schedule = schedule.filter((game) => game.gid === gidOneGame);
			const lengthAfter = schedule.length;
			if (lengthAfter === 0) {
				// A retry can name a game already committed by an earlier request.
				// Never fall through to the playoff schedule bootstrap in that case.
				return cbNoGames();
			}

			if (lengthBefore - lengthAfter > 0) {
				dayOver = false;
			}
		}

		if (schedule[0]?.homeTid === -3 && schedule[0].awayTid === -3) {
			// The previous day must be durable before the phase change opens its
			// own checkpoint.
			await drainDayCommit();
			// Held results go first, so the next game the phase change adds to the
			// top bar comes after them.
			await publishTopBarGames(false);
			// The phase journal owns the marker removal too, so a failed phase
			// change remains retryable at the same schedule position. Once it is
			// saved, the phase change swaps the marker for the next game in the
			// top bar (see newPhaseAfterTradeDeadline).
			await phase.newPhase(PHASE.AFTER_TRADE_DEADLINE, conditions, {
				tradeDeadlineGid: schedule[0].gid,
			});
			await play(
				numDays - 1,
				conditions,
				false,
				undefined,
				undefined,
				viewUpdates,
			);
		} else {
			// This should also call cbNoGames after the playoffs end, because g.get("phase") will have been incremented by season.newSchedulePlayoffsDay after the previous day's games
			if (schedule.length === 0 && g.get("phase") !== PHASE.PLAYOFFS) {
				return cbNoGames();
			}

			const tids = new Set<number>();

			// Will loop through schedule and simulate all games
			if (schedule.length === 0 && g.get("phase") === PHASE.PLAYOFFS) {
				// Sometimes the playoff schedule isn't made the day before, so make it now
				// This works because there should always be games in the playoffs phase. The next phase will start before reaching this point when the playoffs are over.
				await runDay(() =>
					season.newSchedulePlayoffsDay(undefined, { deferUiRefresh: true }),
				);
				schedule = await season.getSchedule(true);
			}

			const numDaysOff =
				isSport("basketball") &&
				g.get("phase") === PHASE.PLAYOFFS &&
				schedule[0]?.day
					? getDaysOffBeforeGame(
							schedule[0].day,
							await idb.cache.games.getAll(),
							g.get("season"),
							g.get("basketballPlayoffDaysProcessedThrough"),
						)
					: 0;
			const daysOffSimulationPlan = getDaysOffSimulationPlan(
				numDaysOff,
				numDays,
				gidOneGame !== undefined,
			);
			const numDaysOffProcessed = await processDaysOffBeforeGame(
				schedule[0]?.day,
				conditions,
				daysOffSimulationPlan.numDaysOffToProcess,
			);
			numDays = daysOffSimulationPlan.numDaysRemaining;

			if (!daysOffSimulationPlan.playGame) {
				if (numDaysOffProcessed > 0) {
					await updateUIAfterDaysOff(conditions);
				}
				return cbNoGames();
			}

			for (const matchup of schedule) {
				tids.add(matchup.homeTid);
				tids.add(matchup.awayTid);
			}

			// Speculative next-day simulation is disabled: when a prefetch is
			// discarded its Math.random draws are already spent, so the result is
			// no longer the sequential outcome for the same random stream.
			const canOverlapNext =
				SPECULATIVE_NEXT_DAY &&
				pipelineHolder !== undefined &&
				numDays > 1 &&
				gidOneGame === undefined &&
				isSport("basketball") &&
				!playByPlay &&
				!lock.get("stopGameSim");
			const overlapCommit = canOverlapNext
				? async () => {
						try {
							await yieldMacrotask();
							if (lock.get("stopGameSim")) {
								return;
							}
							const nextSchedule = await season.getSchedule(true);
							if (!(await canPrefetchNextDay(nextSchedule))) {
								return;
							}
							const nextTids = new Set<number>();
							for (let i = 0; i < nextSchedule.length; i++) {
								nextTids.add(nextSchedule[i]!.homeTid);
								nextTids.add(nextSchedule[i]!.awayTid);
							}
							const nextTeams = await loadTeamsForSchedule(nextTids);
							const nextResults = await simulateGamesForSchedule(
								nextSchedule,
								nextTeams,
								false,
							);
							pipelineHolder!.current = {
								gidsKey: scheduleGidsKey(nextSchedule),
								results: nextResults,
							};
						} catch {
							if (pipelineHolder) {
								pipelineHolder.current = undefined;
							}
						}
					}
				: undefined;

			try {
				// Pipeline the commit only when another day follows in this
				// request and nothing is shown game by game.
				const pipelineCommit =
					numDays > 1 && gidOneGame === undefined && !playByPlay;
				const publishResults = await runDay(
					async () => {
						const prefetched = pipelineHolder?.current;
						if (pipelineHolder) {
							pipelineHolder.current = undefined;
						}
						const dirtyPlayersBefore =
							idb.cache._dirtyRecords?.players?.size ?? -1;
						const dirtyTeamsBefore = idb.cache._dirtyRecords?.teams?.size ?? -1;
						if (g.get("phase") !== PHASE.PLAYOFFS) {
							await team.checkRosterSizes("other");
						}
						if (
							prefetched !== undefined &&
							dirtyPlayersBefore !== -1 &&
							idb.cache._dirtyRecords.players.size === dirtyPlayersBefore &&
							idb.cache._dirtyRecords.teams.size === dirtyTeamsBefore &&
							prefetched.gidsKey === scheduleGidsKey(schedule)
						) {
							return cbSaveResults(prefetched.results, dayOver);
						}
						const teams = await loadTeamsForSchedule(tids);
						return cbSimGames(schedule, teams, dayOver);
					},
					true,
					overlapCommit,
					pipelineCommit,
				);
				await publishResults();
			} finally {
				clearPendingScore();
			}
		}
	};

	// This simulates a day, including game simulation and any other bookkeeping that needs to be done
	const cbRunDay = async () => {
		const userTeamSizeError = await team.checkRosterSizes("user");

		if (!userTeamSizeError) {
			if (start) {
				await updatePlayMenu();
			}

			if (numDays > 0) {
				// If we didn't just stop games, let's play
				// Or, if we are starting games (and already passed the lock), continue even if stopGameSim was just seen
				const stopGameSim = lock.get("stopGameSim");

				if (start || !stopGameSim) {
					// If start is set, then reset stopGames
					if (stopGameSim) {
						await lock.set("stopGameSim", false);
					}

					await cbPlayGames();
				} else {
					// Update UI if stopped
					await cbNoGames();
				}
			} else {
				// Not sure why we get here sometimes, but we do
				const playoffsOver =
					g.get("phase") === PHASE.PLAYOFFS &&
					(await runDay(() =>
						season.newSchedulePlayoffsDay(undefined, { deferUiRefresh: true }),
					));
				await cbNoGames(playoffsOver);
			}
		} else {
			await drainDayCommit();
			await lock.set("gameSim", false); // Counteract auto-start in lock.canStartGames
			await updatePlayMenu();
			await updateStatus("Idle");
			await logEvent(
				{
					type: "error",
					text: userTeamSizeError,
					saveToDb: false,
				},
				conditions,
			);
		}
	};

	const cleanupAfterError = async (error: unknown): Promise<never> => {
		// canStartGames() sets this lock before cbRunDay starts. Always clear it
		// at the outer user-request boundary so recursive days do not repeat UI
		// cleanup. Cleanup failures must not replace the original error.
		const cleanupErrors: unknown[] = [];
		local.autoPlayUntil = undefined;
		local.liveSimRatingsStatsPopoverPlayers = undefined;
		local.playingUntilEndOfRound = false;
		try {
			await toUI("updateLocal", [{ liveGameInProgress: false }]);
			await initUILocalGames();
			if (viewUpdates) {
				viewUpdates.pending.add("gameSim");
				viewUpdates.pending.add("playerMovement");
				await publishViewUpdates();
			} else {
				await toUI("realtimeUpdate", [["gameSim", "playerMovement"]]);
			}
		} catch (cleanupError) {
			cleanupErrors.push(cleanupError);
		}
		try {
			await lock.set("gameSim", false);
		} catch (cleanupError) {
			cleanupErrors.push(cleanupError);
		}
		try {
			await updatePlayMenu();
		} catch (cleanupError) {
			cleanupErrors.push(cleanupError);
		}
		try {
			await updateStatus("Idle");
		} catch (cleanupError) {
			cleanupErrors.push(cleanupError);
		}
		for (const cleanupError of cleanupErrors) {
			console.error("Failed to clean up game day after an error", cleanupError);
		}
		throw error;
	};

	// If this is a request to start a new simulation... are we allowed to do
	// that? If so, set the lock and update the play menu
	if (start) {
		const canStartGames = await lock.canStartGames();

		if (canStartGames) {
			const cache = idb.cache;
			cache.playerDayJournalEnabled =
				isSport("basketball") && numDays >= 1 && gidOneGame === undefined;
			try {
				await cache._flushPromise;
				await cbRunDay();
				await drainDayCommit();
			} catch (error) {
				try {
					await drainDayCommit();
				} catch (drainError) {
					console.error("Failed to settle the last game day", drainError);
				}
				await cleanupAfterError(error);
			} finally {
				cache.playerDayJournalEnabled = false;
			}
		}
	} else {
		await cbRunDay();
	}
};

export default play;
