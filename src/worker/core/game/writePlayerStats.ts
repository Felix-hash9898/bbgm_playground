import { bySport, isSport, PHASE } from "../../../common/index.ts";
import { finances, player } from "../index.ts";
import { idb } from "../../db/index.ts";
import {
	g,
	helpers,
	local,
	lock,
	logEvent,
	processPlayerStats,
	random,
} from "../../util/index.ts";
import type { Conditions, GameResults, Player } from "../../../common/types.ts";
import stats from "../player/stats.ts";
import statsRowIsCurrent from "../player/statsRowIsCurrent.ts";
import { maxBy } from "../../../common/utils.ts";
import getWinner from "../../../common/getWinner.ts";
import reachesStopOnInjuryThreshold from "../../../common/reachesStopOnInjuryThreshold.ts";
import getBasketballPermanentInjuryRatingLoss, {
	basketballPermanentInjuryRollout,
} from "./getBasketballPermanentInjuryRatingLoss.ts";

export const P_FATIGUE_DAILY_REDUCTION = 20;

const gameOrWeek = bySport({ default: "game", football: "week" });

// Decide which permanent-loss mechanism applies and compute the losses.
// Basketball injuries inside the studied rollout set use the new profile
// mechanism. Everything else (unstudied basketball injuries and all
// non-basketball sports) uses the pre-existing duration-based logic exactly.
export const getPermanentInjuryRatingsLoss = ({
	isBasketball,
	injuryType,
	isReaggravation,
	ratingsLocked,
	gamesRemaining,
	randomUniform = Math.random,
	randomInt = (a: number, b: number) => random.randInt(a, b),
}: {
	isBasketball: boolean;
	injuryType: string;
	isReaggravation: boolean;
	ratingsLocked: boolean;
	gamesRemaining: number;
	randomUniform?: () => number;
	randomInt?: (a: number, b: number) => number;
}): Array<[rating: string, amount: number]> | undefined => {
	if (isBasketball && basketballPermanentInjuryRollout.has(injuryType)) {
		const losses = getBasketballPermanentInjuryRatingLoss({
			injuryType,
			isReaggravation,
			ratingsLocked,
			random: randomUniform,
		});
		return losses ? Object.entries(losses) : undefined;
	}

	const gamesRemainingNormalized = bySport({
		baseball: gamesRemaining / 2,
		basketball: gamesRemaining,
		football: gamesRemaining * 3,
		hockey: gamesRemaining,
	});

	// These injuries should not cause permanent rating drops
	const noRatingDropInjuries = ["Torn Meniscus", "Fractured Foot"];

	if (
		gamesRemainingNormalized > 25 &&
		randomUniform() < gamesRemainingNormalized / 82 &&
		!ratingsLocked &&
		!noRatingDropInjuries.includes(injuryType)
	) {
		// Modern medicine reduces long-term impact of these injuries
		const reducedImpactInjuries = [
			"Torn ACL",
			"Torn Achilles Tendon",
			"Torn MCL",
		];
		const isReducedImpact = reducedImpactInjuries.includes(injuryType);
		const biggestRatingsLoss = isReducedImpact ? 10 : 20;

		const ratingsToNerf = bySport({
			baseball: ["spd", "endu", "hpw", "thr", "ppw"],
			basketball: ["spd", "endu", "jmp"],
			football: ["spd", "endu", "thp"],
			hockey: ["spd", "endu"],
		});
		return ratingsToNerf.map((rating) => [
			rating,
			randomInt(1, biggestRatingsLoss),
		]);
	}

	return;
};

const doInjury = async (
	p: any,
	p2: Player,
	pidsInjuredOneGameOrLess: Set<number>,
	injuryTexts: string[],
	conditions: Conditions,
	occurrence: "inGame" | "postGame" = "inGame",
) => {
	const healthLevel = await finances.getLevelLastThree("health", {
		tid: p2.tid,
	});

	p2.injury = player.injury(healthLevel, {
		occurrence,
	});

	// Is this a reinjury or not?
	let reaggravateExtraDays;
	if (p.injury.gamesRemaining > 0) {
		if (
			p2.injury.gamesRemaining < p.injury.gamesRemaining ||
			Math.random() < 0.33
		) {
			// Reaggravate previous injury
			reaggravateExtraDays = random.randInt(1, 10);
			p2.injury.gamesRemaining = p.injury.gamesRemaining + reaggravateExtraDays;
			p2.injury.type = p.injury.type;
		}
	}

	if (occurrence === "inGame") {
		// So it gets written to box score... save the old injury (if playing through injury
		if (p.injury.playingThrough) {
			p.injuryAtStart = {
				type: p.injury.type,
				gamesRemaining: p.injury.gamesRemaining,
			};
		}
		p.injury = {
			type: p2.injury.type,
			gamesRemaining: p2.injury.gamesRemaining,
			newThisGame: true,
		};
	} else {
		p2.injury.skipDailyCountdown = true;
	}

	if (p2.injury.gamesRemaining <= 1) {
		pidsInjuredOneGameOrLess.add(p2.pid);
	}

	if (!p2.injuries) {
		// Not sure why this is needed, but some users had problems
		p2.injuries = [];
	}
	p2.injuries.push({
		season: g.get("season"),
		games: p2.injury.gamesRemaining,
		type: p2.injury.type,
	});
	let stopPlay = false;
	const gamesMissedAfterThis =
		occurrence === "inGame"
			? p2.injury.gamesRemaining - 1
			: p2.injury.gamesRemaining;
	const injuryText = `${p.pos} <a href="${helpers.leagueUrl([
		"player",
		p2.pid,
	])}">${p2.firstName} ${p2.lastName}</a> - ${
		occurrence === "inGame"
			? p2.injury.type
			: `diagnosed with ${p2.injury.type}`
	}, ${gamesMissedAfterThis} ${
		gamesMissedAfterThis === 1 ? gameOrWeek : `${gameOrWeek}s`
	}`;

	if (g.get("userTid") === p2.tid) {
		if (p2.injury.gamesRemaining > 1) {
			injuryTexts.push(injuryText);
		}

		stopPlay =
			g.get("stopOnInjury") &&
			reachesStopOnInjuryThreshold(
				p2.injury.gamesRemaining,
				g.get("stopOnInjuryGames"),
			) &&
			!local.autoPlayUntil;
	}

	const playoffs = g.get("phase") === PHASE.PLAYOFFS;

	let injuryLength = "short";
	if (p2.injury.gamesRemaining >= bySport({ default: 10, football: 4 })) {
		injuryLength = "medium";
	} else if (
		p2.injury.gamesRemaining >= bySport({ default: 20, football: 8 })
	) {
		injuryLength = "long";
	}

	let score;
	// 0 to 25, where 0 is role player and 25 is star
	let playerQuality = helpers.bound(p2.valueNoPotFuzz - 50, 0, 25);
	if (isSport("football")) {
		playerQuality -= 7;
	}

	if (playerQuality <= 0) {
		if (playoffs && injuryLength !== "short") {
			// Bad player, playoffs, medium/long injury
			score = 10;
		} else {
			// Bad player, regular season or short injury
			score = 0;
		}
	} else {
		if (playoffs) {
			if (playerQuality > 10 || injuryLength === "medium") {
				// Good player or medium injury in playoffs
				score = 20;
			} else {
				// Mediocre player, short injury in playoffs
				score = 10;
			}
		} else {
			if (playerQuality > 10 && injuryLength === "long") {
				// Good player, long injury
				score = 20;
			} else if (playerQuality > 10 || injuryLength === "medium") {
				// Good player or medium injury
				score = 10;
			} else {
				// Mediocre player, short injury
				score = 0;
			}
		}
	}

	if (p2.injury.gamesRemaining === 1) {
		// Never really care about single game injuries much
		score = 0;
	}

	p2.injury.score = score;

	await logEvent(
		{
			type: "injured",
			text:
				occurrence === "inGame"
					? `${p.pos} <a href="${helpers.leagueUrl(["player", p2.pid])}">${
							p2.firstName
						} ${p2.lastName}</a> ${
							reaggravateExtraDays === undefined
								? "was injured"
								: `reaggravated ${helpers.pronoun(g.get("gender"), "his")} injury`
						}! (${p2.injury.type}, out for ${p2.injury.gamesRemaining} ${
							p2.injury.gamesRemaining === 1 ? gameOrWeek : `${gameOrWeek}s`
						})`
					: `${p.pos} <a href="${helpers.leagueUrl(["player", p2.pid])}">${
							p2.firstName
						} ${p2.lastName}</a> ${
							reaggravateExtraDays === undefined
								? "was diagnosed after the game"
								: `reaggravated ${helpers.pronoun(g.get("gender"), "his")} injury after the game`
						}! (${p2.injury.type}, out for ${p2.injury.gamesRemaining} ${
							p2.injury.gamesRemaining === 1 ? gameOrWeek : `${gameOrWeek}s`
						})`,
			showNotification: false,
			pids: [p2.pid],
			tids: [p2.tid],
			score,
		},
		conditions,
	);

	const ratingsLosses = getPermanentInjuryRatingsLoss({
		isBasketball: isSport("basketball"),
		injuryType: p2.injury.type,
		isReaggravation: reaggravateExtraDays !== undefined,
		ratingsLocked: p2.ratings.at(-1).locked,
		gamesRemaining: p2.injury.gamesRemaining,
	});

	let ratingsLoss = false;
	if (ratingsLosses && ratingsLosses.length > 0) {
		ratingsLoss = true;

		player.addRatingsRow(p2, undefined, p2.injuries.length - 1);
		const r = p2.ratings.length - 1; // New ratings row

		for (const [rating, amount] of ratingsLosses) {
			p2.ratings[r][rating] = player.limitRating(
				p2.ratings[r][rating] - amount,
			);
		}

		// Update ovr and pot
		await player.develop(p2, 0);

		const r2 = p2.ratings.length - 2; // Prev ratings row

		// Bound pot - can't go up after injury!
		if (p2.ratings[r].pot > p2.ratings[r2].pot) {
			p2.ratings[r].pot = p2.ratings[r2].pot;
		}
		if (p2.ratings[r].pots) {
			for (const pos of Object.keys(p2.ratings[r].pots)) {
				if (p2.ratings[r].pots[pos] > p2.ratings[r2].pots[pos]) {
					p2.ratings[r].pots[pos] = p2.ratings[r2].pots[pos];
				}
			}
		}

		p2.injuries.at(-1)!.ovrDrop = p2.ratings[r2].ovr - p2.ratings[r].ovr;
		p2.injuries.at(-1)!.potDrop = p2.ratings[r2].pot - p2.ratings[r].pot;
	}

	return {
		ratingsLoss,
		stopPlay,
	};
};

const writePlayerStats = async (
	results: GameResults[],
	conditions: Conditions,
) => {
	const injuryTexts: string[] = [];
	const pidsInjuredOneGameOrLess = new Set<number>();
	let stopPlay = false;

	const basketball = isSport("basketball");
	const playoffs = g.get("phase") === PHASE.PLAYOFFS;
	const currentSeason = g.get("season");
	const derivedMaxStats = bySport({
		baseball: ["ab", "ip", "tb"],
		basketball: ["2p", "2pa", "trb", "gmsc"],
		hockey: ["g", "a", "pts"],
		football: undefined,
	});
	const statsByPos = stats.byPos;
	const statsMax = stats.max;
	const statsMaxStatNames = statsMax.map((k) => k.replace("Max", ""));
	const canDirectPlayerLookup =
		idb.cache._status === "full" &&
		idb.cache.players.get === Object.getPrototypeOf(idb.cache.players).get &&
		typeof idb.cache._captureCheckpointRecord === "function";
	if (local.playerOvrMeanStdStale) {
		await player.updateOvrMeanStd(idb.cache, local);
	}

	for (const result of results) {
		const allStarGame = result.team[0].id === -1 && result.team[1].id === -2;

		const winner = getWinner([result.team[0].stat, result.team[1].stat]);

		const qbgResults = new Map<number, "W" | "L" | "OTL" | "T">();
		if (isSport("football") || isSport("hockey")) {
			const otl = result.overtimes > 0 && g.get("otl", "current");

			for (let i = 0; i < result.team.length; i++) {
				let maxStat = 0;
				let id;

				const stat = isSport("football") ? "pss" : "sv";

				for (const p of result.team[i].player) {
					if (p.stat[stat] > maxStat) {
						id = p.id;
						maxStat = p.stat[stat];
					}
				}

				if (id !== undefined) {
					let qbgResult: "W" | "L" | "OTL" | "T";
					if (winner === -1) {
						qbgResult = "T";
					} else if (winner === i) {
						qbgResult = "W";
					} else if (otl) {
						qbgResult = "OTL";
					} else {
						qbgResult = "L";
					}

					qbgResults.set(id, qbgResult);
				}
			}
		}

		const toPut: Player[] = [];
		for (const i of [0, 1] as const) {
			const t = result.team[i];
			let goaliePID: number | undefined;

			// This needs to be before checkStatisticalFeat
			// This might be better in GameSim.run, like it is for basebal...
			if (isSport("hockey")) {
				const goalies = t.player.filter((p: any) => p.stat.gpGoalie === 1);

				// As in NHL, shutout only is credited if a single goalie plays the whole game
				if (goalies.length === 1 && goalies[0].stat.ga === 0) {
					goalies[0].stat.so = 1;
				}

				// Goalie who played the most minutes counts towards numConsecutiveGamesG, the rest get reset. Would be nice to have this use the same criteria as qbgResults, but 99.99% of the time they'll be the same.
				const goalie = maxBy(goalies, (p: any) => p.stat.min);
				if (goalie) {
					goaliePID = goalie.id;
				}

				// Check for gwG/gwA - can only be done by looking at complete scoring log for the game, since we're looking for the goal that is one more than what the losing team had in the game
				if (winner === i) {
					const j = i === 0 ? 1 : 0;
					const winningGoalScore = result.team[j].stat.pts + 1;
					let currentScore = 0;
					for (const event of result.scoringSummary) {
						if (event.type === "goal" && event.t === i) {
							currentScore += 1;
							if (currentScore === winningGoalScore) {
								const scorer = t.player.find(
									(p: any) => p.id === event.pids[0],
								);
								scorer.stat.gwG += 1;

								const assisterPIDs = event.pids.slice(1);
								const assisters = t.player.filter((p: any) =>
									assisterPIDs.includes(p.id),
								);
								for (const assister of assisters) {
									assister.stat.gwA += 1;
								}
							}
						}
					}
				}
			}

			let p2List: (Player | undefined)[];
			if (canDirectPlayerLookup) {
				p2List = new Array(t.player.length);
				for (let pi = 0; pi < t.player.length; pi++) {
					const pid = t.player[pi]!.id;
					idb.cache._captureCheckpointRecord("players", pid);
					p2List[pi] = idb.cache._data.players[pid];
				}
			} else {
				p2List = await Promise.all(
					t.player.map((p: { id: number }) => idb.cache.players.get(p.id)),
				);
			}

			for (let pi = 0; pi < t.player.length; pi++) {
				const p = t.player[pi]!;
				const p2 = p2List[pi];
				if (!p2) {
					throw new Error("Invalid pid");
				}

				let ps = p2.stats.at(-1);

				// Previously we called addStatsRow when joining a team, but now we do it dynamically
				const addNewStatsRow =
					!statsRowIsCurrent(ps, t.id, playoffs) && !allStarGame;
				if (addNewStatsRow) {
					player.addStatsRow(p2, currentSeason, playoffs);
					ps = p2.stats.at(-1);
				}

				// Only need to write stats if player got minutes, except for minAvailable in BBGM
				const updatePlayer = basketball
					? true
					: bySport({
							baseball: p.stat.gp > 0,
							basketball: true,
							football: p.stat.min > 0,
							hockey: p.pos === "G" || p.stat.min > 0,
						});
				if (!updatePlayer) {
					if (addNewStatsRow) {
						toPut.push(p2);
					}
					continue;
				}

				// In theory this could be used by checkStatisticalFeat, but wouldn't really make sense because that scales the cutoff by game length
				if (basketball) {
					let numDoubles = 0;
					let numFives = 0;
					const ptsVal = p.stat.pts;
					const astVal = p.stat.ast;
					const stlVal = p.stat.stl;
					const blkVal = p.stat.blk;
					const trbVal = p.stat.orb + p.stat.drb;
					if (ptsVal >= 5) {
						numFives += 1;
						if (ptsVal >= 10) {
							numDoubles += 1;
						}
					}
					if (astVal >= 5) {
						numFives += 1;
						if (astVal >= 10) {
							numDoubles += 1;
						}
					}
					if (stlVal >= 5) {
						numFives += 1;
						if (stlVal >= 10) {
							numDoubles += 1;
						}
					}
					if (blkVal >= 5) {
						numFives += 1;
						if (blkVal >= 10) {
							numDoubles += 1;
						}
					}
					if (trbVal >= 5) {
						numFives += 1;
						if (trbVal >= 10) {
							numDoubles += 1;
						}
					}

					if (numDoubles >= 2) {
						p.stat.dd = 1;
						t.stat.dd += 1;
						if (numDoubles >= 3) {
							p.stat.td = 1;
							t.stat.td += 1;
							if (numDoubles >= 4) {
								p.stat.qd = 1;
								t.stat.qd += 1;
							}
						}
					}
					if (numFives >= 5) {
						p.stat.fxf = 1;
						t.stat.fxf += 1;
					}
				}

				const hasFeat = player.checkStatisticalFeat(
					p.id,
					t.id,
					p,
					result,
					conditions,
				);
				if (hasFeat) {
					t.playerFeat = true;
				}

				if (!allStarGame) {
					if (isSport("hockey")) {
						if (p2.pid === goaliePID) {
							if (p2.numConsecutiveGamesG === undefined) {
								p2.numConsecutiveGamesG = 0;
							}
							p2.numConsecutiveGamesG += 1;
						} else if (p2.numConsecutiveGamesG !== undefined) {
							p2.numConsecutiveGamesG = 0;
						}
					} else if (isSport("baseball")) {
						if (p.stat.pc > 0) {
							if (p2.pFatigue === undefined) {
								p2.pFatigue = 0;
							}

							// Need to add P_FATIGUE_DAILY_REDUCTION for anyone who pitched in this game, cause that will be subtracted later
							p2.pFatigue += p.stat.pc + P_FATIGUE_DAILY_REDUCTION;
						}
					}

					// Update stats
					const playedInGame = p.stat.gp > 0;
					if (playedInGame) {
						// Too many other parts of the codebase use "min", so put a dummy value there
						if (isSport("baseball")) {
							p.stat.min = 1;
						}

						for (const key in p.stat) {
							if (ps[key] === undefined) {
								ps[key] = 0;
							}

							if (isSport("football") && key.endsWith("Lng")) {
								if (p.stat[key] > ps[key]) {
									ps[key] = p.stat[key];
								}
							} else if (statsByPos && statsByPos.includes(key)) {
								for (let k = 0; k < p.stat[key].length; k++) {
									const value = p.stat[key][k];
									if (value !== undefined) {
										if (ps[key][k] === undefined) {
											ps[key][k] = 0;
										}
										ps[key][k] += value;
									}
								}
							} else {
								ps[key] += p.stat[key];
							}
						}

						if (isSport("football") || isSport("hockey")) {
							const qbgRes = qbgResults.get(p.id);
							if (qbgRes) {
								const key = isSport("football") ? `qb${qbgRes}` : `g${qbgRes}`;
								if (ps[key] === undefined) {
									ps[key] = 0;
								}
								ps[key] += 1;
							}
						}

						const derivedMaxValues: Record<string, number> | undefined =
							derivedMaxStats
								? processPlayerStats(p.stat, derivedMaxStats)
								: undefined;

						for (let mk = 0; mk < statsMax.length; mk++) {
							const key = statsMax[mk]!;
							const stat = statsMaxStatNames[mk]!;

							const value = p.stat[stat] ?? derivedMaxValues?.[stat];

							if (value !== undefined) {
								// !ps[key] is for upgraded leagues
								if (!ps[key] || value > ps[key][0]) {
									ps[key] = [value, result.gid];
								}
							}
						}
					}

					if (
						ps.minAvailable !== undefined &&
						!p.injured &&
						p.injury.gamesRemaining === 0
					) {
						ps.minAvailable += t.stat.min / 5;
					}
				}

				const injuredThisGame =
					p.newInjury &&
					(p.newInjuryMode === undefined || p.newInjuryMode === "inGame");
				const injuredAfterGame = !injuredThisGame && p.pendingPostGameInjury;

				let ratingsLoss = false;

				if (injuredThisGame) {
					const output = await doInjury(
						p,
						p2,
						pidsInjuredOneGameOrLess,
						injuryTexts,
						conditions,
						"inGame",
					);
					ratingsLoss = output.ratingsLoss;

					if (output.stopPlay && !stopPlay) {
						await lock.set("stopGameSim", true);
						stopPlay = true;
					}
				} else if (injuredAfterGame) {
					const output = await doInjury(
						p,
						p2,
						pidsInjuredOneGameOrLess,
						injuryTexts,
						conditions,
						"postGame",
					);
					ratingsLoss = output.ratingsLoss;

					if (output.stopPlay && !stopPlay) {
						await lock.set("stopGameSim", true);
						stopPlay = true;
					}
				}

				// Player value depends on ratings and regular season stats, neither of which can change in the playoffs (except for severe injuries)
				if (p.stat.min > 0 && (!playoffs || ratingsLoss)) {
					if (local.playerOvrMeanStdStale) {
						await player.updateOvrMeanStd(idb.cache, local);
					}
					player.updateValuesSync(p2, local);
				}

				toPut.push(p2);
			}
		}
		await idb.cache.players.putAll(toPut);
	}

	return {
		injuryTexts,
		pidsInjuredOneGameOrLess,
		stopPlay,
	};
};

export default writePlayerStats;
