/**
 * Controlled GameSim comparison across draft-class calibration arms (original, v2, v3_candidate, or custom candidate JSON).
 * Opt-in via DRAFT_GAMESIM_RUN=1.
 *
 * Experiment A (Class-wide rotation & production):
 *   Injects each class (2018-2025) deterministically into a fixed 30-team 2018 NBA shell (trimming rosters to top 11
 *   incumbents per team and adding ~3-4 prospects per team), runs native rosterAutoSort + loadTeams + GameSim
 *   with paired game seeds. Measures both rotation minutes earned and per-game / per-36 box & shooting zones.
 *
 * Experiment B (Fixed-minutes / fixed-lineup pure GameSim response):
 *   Tests priority/outlier prospects in an identical 10-man NBA lineup with fixed custom rotation minutes (28 min)
 *   against a fixed benchmark NBA opponent across paired game seeds, isolating pure GameSim response from rotation changes.
 *
 * Run:
 *   DRAFT_GAMESIM_RUN=1 npx vitest run analysis/draft-class-calibration/sim/gamesim_compare.test.ts \
 *     --project basketball --maxWorkers=1 --no-file-parallelism
 */
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";
import { PHASE } from "../../../src/common/constants.ts";
import unwrapGameAttribute from "../../../src/common/unwrapGameAttribute.ts";
import { resetCache, resetG } from "../../../src/test/helpers.ts";
import { player, realRosters, team } from "../../../src/worker/core/index.ts";
import GameSim from "../../../src/worker/core/GameSim.basketball/index.ts";
import loadTeams from "../../../src/worker/core/game/loadTeams.ts";
import { g, local } from "../../../src/worker/util/index.ts";
import { installRealStatsFetch } from "./fetchRealStats.ts";

const RATING_KEYS = [
	"hgt",
	"stre",
	"spd",
	"jmp",
	"endu",
	"ins",
	"dnk",
	"ft",
	"fg",
	"tp",
	"diq",
	"oiq",
	"drb",
	"pss",
	"reb",
] as const;

const STAT_KEYS = [
	"gp",
	"gs",
	"min",
	"pts",
	"fg",
	"fga",
	"fgAtRim",
	"fgaAtRim",
	"fgLowPost",
	"fgaLowPost",
	"fgMidRange",
	"fgaMidRange",
	"tp",
	"tpa",
	"ft",
	"fta",
	"orb",
	"drb",
	"ast",
	"tov",
	"stl",
	"blk",
	"ba",
	"pf",
	"pm",
	"offPossOn",
	"defPossOn",
] as const;

const TEAM_STAT_KEYS = [
	"pts",
	"fg",
	"fga",
	"fgAtRim",
	"fgaAtRim",
	"fgLowPost",
	"fgaLowPost",
	"fgMidRange",
	"fgaMidRange",
	"tp",
	"tpa",
	"ft",
	"fta",
	"orb",
	"drb",
	"ast",
	"tov",
	"stl",
	"blk",
	"pf",
] as const;

function pairedRandom(seed: number) {
	let state = seed | 0;
	return () => {
		state = (state + 0x6d2b79f5) | 0;
		let n = Math.imul(state ^ (state >>> 15), state | 1);
		n ^= n + Math.imul(n ^ (n >>> 7), n | 61);
		return ((n ^ (n >>> 14)) >>> 0) / 4294967296;
	};
}

const INPUTS_DIR = path.resolve(
	process.cwd(),
	"analysis/draft-class-calibration/inputs",
);
const OUT_DIR = path.resolve(
	process.cwd(),
	process.env.DRAFT_GAMESIM_OUT ?? "analysis/draft-class-calibration/sim/out_gamesim",
);
const ARMS = (process.env.DRAFT_GAMESIM_ARMS ?? "original,v2,v3_candidate")
	.split(",")
	.map((s) => s.trim())
	.filter(Boolean);
const EXTRA_CANDIDATE_PATH = process.env.DRAFT_CANDIDATE_JSON ?? "";
const ROUNDS = Number(process.env.DRAFT_GAMESIM_ROUNDS ?? 8);
const SEEDS = (process.env.DRAFT_GAMESIM_SEEDS ?? "101,202")
	.split(",")
	.map((s) => Number(s.trim()))
	.filter(Boolean);
const FIXED_GAMES = Number(process.env.DRAFT_GAMESIM_FIXED_GAMES ?? 60);

type ArmRatingsMap = Map<
	string,
	{
		year: number;
		name: string;
		ratings: Record<(typeof RATING_KEYS)[number], number>;
	}
>;

function loadArmRatings(arm: string): ArmRatingsMap {
	const map: ArmRatingsMap = new Map();
	if (arm === "final" || arm === "candidate") {
		if (!EXTRA_CANDIDATE_PATH || !existsSync(EXTRA_CANDIDATE_PATH)) {
			throw new Error(`Missing DRAFT_CANDIDATE_JSON: ${EXTRA_CANDIDATE_PATH}`);
		}
		const data = JSON.parse(readFileSync(EXTRA_CANDIDATE_PATH, "utf8"));
		for (const rec of data.records ?? Object.values(data)) {
			map.set(rec.srID, {
				year: rec.year,
				name: rec.name,
				ratings: rec.ratings ?? rec[arm],
			});
		}
		return map;
	}
	for (let yr = 2018; yr <= 2025; yr++) {
		const raw = readFileSync(path.join(INPUTS_DIR, "ratings", `${yr}.json`), "utf8").replace(
			/^\uFEFF/,
			"",
		);
		const data = JSON.parse(raw);
		for (const rec of data.records) {
			if (!rec[arm]) {
				throw new Error(`Arm "${arm}" missing on ${yr} ${rec.srID}`);
			}
			map.set(rec.srID, { year: yr, name: rec.name, ratings: rec[arm] });
		}
	}
	return map;
}

function loadOriginalProspectMeta() {
	const meta = new Map<string, any>();
	for (let yr = 2018; yr <= 2025; yr++) {
		const raw = readFileSync(path.join(INPUTS_DIR, "original", `${yr}.json`), "utf8").replace(
			/^\uFEFF/,
			"",
		);
		const data = JSON.parse(raw);
		for (const [idx, p] of data.players.entries()) {
			meta.set(p.srID, {
				...p,
				_classYear: yr,
				_origOrder: idx,
			});
		}
	}
	return meta;
}

async function buildBase2018State() {
	installRealStatsFetch();
	const origRand = Math.random;
	Math.random = pairedRandom(424242);
	try {
		const realLeague: any = await realRosters.getLeague({
			type: "real",
			season: 2018,
			phase: PHASE.PRESEASON,
			randomDebuts: false,
			randomDebutsKeepCurrent: false,
			realDraftRatings: "rookie",
			realStats: "lastSeason",
			includePlayers: true,
		});
		const teams = realLeague.teams.filter((t: any) => !t.disabled);
		const ga: Record<string, unknown> = {};
		for (const k of Object.keys(realLeague.gameAttributes)) {
			const val = unwrapGameAttribute(realLeague.gameAttributes, k as any);
			if (val !== undefined) {
				ga[k] = val;
			}
		}
		resetG();
		Object.assign(g, structuredClone(ga));
		g.setWithoutSavingToDB("season", 2018);
		await resetCache({ players: [], teams });
		local.playerOvrMeanStdStale = false;
		local.playerOvrMean = 50;
		local.playerOvrStd = 10;
		const activeByTid = new Map<number, any[]>();
		for (const p of realLeague.players) {
			if (p.tid >= 0) {
				p.injury = { type: "Healthy", gamesRemaining: 0 };
				p.stats = [];
				p.firstName = p.name?.split(" ")[0] ?? p.firstName ?? "Player";
				p.lastName = p.name?.split(" ").slice(1).join(" ") ?? p.lastName ?? "";
				p.rosterOrder = 0;
				p.ptModifier = 1;
				const r = { ...p.ratings.at(-1)! };
				r.fuzz = 0;
				r.ovr = player.ovr(r);
				r.pot = r.ovr + 5;
				r.pos = p.pos ?? player.pos(r);
				r.skills = player.skills(r);
				p.ratings = [r];
				p.valueNoPot = player.value(p, {
					season: 2018,
					noPot: true,
					ovrMean: 50,
					ovrStd: 10,
				});
				p.value = p.valueNoPot;
				p.valueNoPotFuzz = p.valueNoPot;
				p.valueFuzz = p.value;
				const list = activeByTid.get(p.tid) ?? [];
				list.push(p);
				activeByTid.set(p.tid, list);
			}
		}
		// Keep top 11 players per team by valueNoPot so adding ~3-4 prospects keeps NBA bench realistic
		const baseActivePlayers: any[] = [];
		for (const t of teams) {
			const list = (activeByTid.get(t.tid) ?? []).sort((a, b) => b.valueNoPot - a.valueNoPot);
			for (const [i, p] of list.slice(0, 11).entries()) {
				p.rosterOrder = i;
				baseActivePlayers.push(p);
			}
		}
		return { teams, ga, baseActivePlayers };
	} finally {
		Math.random = origRand;
	}
}

function hydrateProspect(
	origPlayer: any,
	ratingsOverride: Record<(typeof RATING_KEYS)[number], number>,
	tid: number,
	pid: number,
) {
	const p = structuredClone(origPlayer);
	p.pid = pid;
	p.tid = tid;
	p.injury = { type: "Healthy", gamesRemaining: 0 };
	p.stats = [];
	p.rosterOrder = 0;
	p.ptModifier = 1;
	p.targetMinutes = undefined;
	p.usageBias = 1;
	const r = { ...p.ratings[0], ...ratingsOverride, season: 2018, fuzz: 0 };
	r.ovr = player.ovr(r);
	r.pot = Math.max(r.ovr, p.ratings[0].pot ?? r.ovr);
	r.pos = p.pos ?? player.pos(r);
	r.skills = player.skills(r);
	p.ratings = [r];
	p.draft = {
		...p.draft,
		ovr: r.ovr,
		pot: r.pot,
		skills: r.skills,
	};
	return p;
}

function buildSchedule(tids: number[], rounds: number, seed: number) {
	const rng = pairedRandom(seed);
	const schedule: [number, number][] = [];
	for (let r = 0; r < rounds; r++) {
		const order = [...tids];
		for (let i = order.length - 1; i > 0; i--) {
			const j = Math.floor(rng() * (i + 1));
			[order[i], order[j]] = [order[j]!, order[i]!];
		}
		for (let i = 0; i + 1 < order.length; i += 2) {
			schedule.push([order[i]!, order[i + 1]!]);
		}
	}
	return schedule;
}

describe.skipIf(process.env.DRAFT_GAMESIM_RUN !== "1")("draft class GameSim comparison", () => {
	it("runs Experiment A (class-wide rotation+production) and Experiment B (fixed-minutes pure GameSim)", async () => {
		const tStart = Date.now();
		mkdirSync(OUT_DIR, { recursive: true });
		const origMeta = loadOriginalProspectMeta();
		const { teams: baseTeams, ga, baseActivePlayers } = await buildBase2018State();
		const tids = baseTeams.map((t: any) => t.tid).sort((a: number, b: number) => a - b);

		const armMaps = new Map<string, ArmRatingsMap>();
		for (const arm of ARMS) {
			armMaps.set(arm, loadArmRatings(arm));
		}

		// Experiment A: Class-wide rotation + production across all 8 draft classes
		const expARows: any[] = [];
		const expATeamRows: any[] = [];

		for (let yr = 2018; yr <= 2025; yr++) {
			const classProspects = Array.from(origMeta.values())
				.filter((p) => p._classYear === yr)
				.sort((a, b) => b.ratings[0].ovr - a.ratings[0].ovr || a._origOrder - b._origOrder);

			for (const arm of ARMS) {
				const armMap = armMaps.get(arm)!;
				resetG();
				Object.assign(g, structuredClone(ga));
				g.setWithoutSavingToDB("season", 2018);
				g.setWithoutSavingToDB("phase", PHASE.REGULAR_SEASON);
				g.setWithoutSavingToDB("spectator", true);
				g.setWithoutSavingToDB("godMode", false);
				g.setWithoutSavingToDB("injuryRate", 0);

				const simPlayers = baseActivePlayers.map((p) => structuredClone(p));
				let nextPid = Math.max(...simPlayers.map((p) => p.pid)) + 1;
				const prospectPids: number[] = [];
				const prospectSrByPid = new Map<number, string>();

				for (const [idx, origP] of classProspects.entries()) {
					const roundBlock = Math.floor(idx / tids.length);
					const slot = roundBlock % 2 === 0 ? idx % tids.length : tids.length - 1 - (idx % tids.length);
					const tid = tids[slot]!;
					const override = armMap.get(origP.srID)!;
					const pid = nextPid++;
					const hydrated = hydrateProspect(origP, override.ratings, tid, pid);
					simPlayers.push(hydrated);
					prospectPids.push(pid);
					prospectSrByPid.set(pid, origP.srID);
				}

				const teamsCopy = baseTeams.map((t: any) => ({
					...structuredClone(t),
					basketballRotation: { version: 1, mode: "auto" },
				}));
				const teamSeasons = tids.map((tid: number) => ({
					tid,
					season: 2018,
					won: 0,
					lost: 0,
					tied: 0,
					otl: 0,
					cid: teamsCopy.find((t: any) => t.tid === tid)!.cid,
					did: teamsCopy.find((t: any) => t.tid === tid)!.did,
				}));

				await resetCache({ players: simPlayers, teams: teamsCopy, teamSeasons });
				local.playerOvrMeanStdStale = true;
				await player.updateOvrMeanStd();
				for (const p of await (await import("../../../src/worker/db/index.ts")).idb.cache.players.getAll()) {
					await player.updateValues(p);
				}
				for (const tid of tids) {
					await team.rosterAutoSort(tid);
				}
				const loadedTeams = await loadTeams(tids, {} as never);

				const pSums = new Map<number, Record<string, number>>();
				const tSums = new Map<number, Record<string, number>>();
				let totalGames = 0;

				const origRand = Math.random;
				try {
					for (const seed of SEEDS) {
						const schedule = buildSchedule(tids, ROUNDS, 50000 + yr * 10 + seed);
						for (const [gi, [a, b]] of schedule.entries()) {
							Math.random = pairedRandom(1000000 * seed + yr * 1000 + gi);
							const sim = new GameSim({
								gid: gi,
								day: 1,
								teams: [structuredClone(loadedTeams[a]!), structuredClone(loadedTeams[b]!)],
								doPlayByPlay: false,
								homeCourtFactor: 1,
								allStarGame: false,
								baseInjuryRate: 0,
								neutralSite: true,
							});
							const res = sim.run();
							totalGames += 1;
							for (const tm of res.team as any[]) {
								const tRow = tSums.get(tm.id) ?? { games: 0 };
								tRow.games = (tRow.games ?? 0) + 1;
								for (const k of TEAM_STAT_KEYS) {
									tRow[k] = (tRow[k] ?? 0) + (tm.stat[k] ?? 0);
								}
								tSums.set(tm.id, tRow);
								for (const pl of tm.player) {
									if (!prospectSrByPid.has(pl.id)) continue;
									const pRow = pSums.get(pl.id) ?? { gamesTeam: 0 };
									pRow.gamesTeam = (pRow.gamesTeam ?? 0) + 1;
									for (const k of STAT_KEYS) {
										pRow[k] = (pRow[k] ?? 0) + (pl.stat[k] ?? 0);
									}
									pSums.set(pl.id, pRow);
								}
							}
						}
					}
				} finally {
					Math.random = origRand;
				}

				const { idb } = await import("../../../src/worker/db/index.ts");
				for (const pid of prospectPids) {
					const dbP = await idb.cache.players.get(pid);
					const srID = prospectSrByPid.get(pid)!;
					const r = dbP!.ratings.at(-1)!;
					const sum = pSums.get(pid) ?? { gamesTeam: 0 };
					const ltPlayer = loadedTeams[dbP!.tid]!.player.find((x: any) => x.id === pid);
					expARows.push({
						year: yr,
						arm,
						srID,
						name: `${dbP!.firstName} ${dbP!.lastName}`,
						tid: dbP!.tid,
						pos: r.pos,
						ovr: r.ovr,
						skills: r.skills,
						plannedMin: ltPlayer?.plannedMinutes ?? 0,
						gamesTeam: sum.gamesTeam ?? 0,
						...Object.fromEntries(STAT_KEYS.map((k) => [k, sum[k] ?? 0])),
					});
				}
				const aggTeam: Record<string, number> = { totalTeamGames: totalGames * 2 };
				for (const k of TEAM_STAT_KEYS) {
					aggTeam[k] = Array.from(tSums.values()).reduce((acc, row) => acc + (row[k] ?? 0), 0);
				}
				expATeamRows.push({ year: yr, arm, ...aggTeam });
			}
		}

		// Experiment B: Fixed-role / fixed-minutes pure GameSim response on representative & high-impact cases
		const targetCases = [
			"williro03", // Robert Williams (2018, big athletic fix)
			"robinmi01", // Mitchell Robinson (2018, athletic fix)
			"doncilu01", // Luka Doncic (2018, top star)
			"youngtr01", // Trae Young (2018, small guard shooting/reb/stre drops)
			"shamela01", // Landry Shamet (2018, shooter + combine)
			"thybuma01", // Matisse Thybulle (2019, defensive specialist)
			"claxtni01", // Nic Claxton (2019, check TP inflation)
			"willigr01", // Grant Williams (2019, diq/pss/oiq jump)
			"konchjo01", // John Konchar (2019, diq+29 reb+34)
			"ballla01",  // LaMelo Ball (2020)
			"tillmxa01", // Xavier Tillman (2020, oiq/diq/pss jump)
			"mobleev01", // Evan Mobley (2021, top star ins/fg drop)
			"barnesc01", // Scottie Barnes (2021, ins/dnk/reb drop, pss/diq jump)
			"holmgch01", // Chet Holmgren (2022, +14 OVR jump)
			"banchpa01", // Paolo Banchero (2022, +5 OVR)
			"wembavi01", // Victor Wembanyama (2023)
			"thompam01", // Amen Thompson (2023)
			"thompau01", // Ausar Thompson (2023, +10 OVR jump)
			"jacksan03", // Andre Jackson Jr (2023, +11 OVR jump, OVR 54)
			"castlst01", // Stephon Castle (2024, fg -38, oiq -12)
			"sheppre01", // Reed Sheppard (2024, +13 OVR)
			"sheadja01", // Jamal Shead (2024, +13 OVR)
			"scheiba01", // Baylor Scheierman (2024, OVR 53 > POT 49)
			"mogbojo01", // Jonathan Mogbo (2024, +13 OVR)
			"dilliro01", // Rob Dillingham (2024, ins-31, dnk+39, drb+33)
			"flaggco01", // Cooper Flagg (2025, +6 OVR)
			"edgecvj01", // VJ Edgecombe (2025, fg-32)
			"markobo01", // Bogoljub Markovic (2025, low-OVR jumper 22->30)
		].filter((sr) => origMeta.has(sr));

		// Use two clean 10-man NBA squads (tid 0 and tid 1 from 2018 shell)
		const team0Base = baseActivePlayers
			.filter((p) => p.tid === 0)
			.sort((a, b) => b.valueNoPot - a.valueNoPot)
			.slice(0, 10);
		const team1Base = baseActivePlayers
			.filter((p) => p.tid === 1)
			.sort((a, b) => b.valueNoPot - a.valueNoPot)
			.slice(0, 10);
		const fixedLineupMins = [32, 32, 32, 32, 28, 22, 20, 16, 14, 12]; // sums to 240!

		const expBRows: any[] = [];
		for (const srID of targetCases) {
			const origP = origMeta.get(srID)!;
			for (const arm of ARMS) {
				const override = armMaps.get(arm)!.get(srID)!;
				resetG();
				Object.assign(g, structuredClone(ga));
				g.setWithoutSavingToDB("season", 2018);
				g.setWithoutSavingToDB("phase", PHASE.REGULAR_SEASON);
				g.setWithoutSavingToDB("spectator", false);
				g.setWithoutSavingToDB("userTid", 0);
				g.setWithoutSavingToDB("userTids", [0]);
				g.setWithoutSavingToDB("godMode", true); // fuzz = 0
				g.setWithoutSavingToDB("injuryRate", 0);

				// Replace slot 4 (5th starter, 28 min) on Team 0 with target prospect
				const t0Players = team0Base.map((p, idx) => {
					const clone = structuredClone(p);
					clone.rosterOrder = idx;
					return clone;
				});
				const prospectPid = 999001;
				const hydrated = hydrateProspect(origP, override.ratings, 0, prospectPid);
				hydrated.rosterOrder = 4;
				t0Players[4] = hydrated;

				const t1Players = team1Base.map((p, idx) => {
					const clone = structuredClone(p);
					clone.rosterOrder = idx;
					return clone;
				});

				const minutesByPid: Record<number, number> = {};
				for (const [idx, p] of t0Players.entries()) {
					minutesByPid[p.pid] = fixedLineupMins[idx]!;
				}
				const teamsPair = [
					{
						...structuredClone(baseTeams.find((t: any) => t.tid === 0)!),
						playThroughInjuries: [0, 0] as [number, number],
						basketballRotation: {
							version: 1,
							mode: "custom",
							minutesByPid,
							numPlayersOnCourtAtSave: 5,
						},
					},
					{
						...structuredClone(baseTeams.find((t: any) => t.tid === 1)!),
						playThroughInjuries: [0, 0] as [number, number],
						basketballRotation: { version: 1, mode: "auto" },
					},
				];
				const teamSeasons = [0, 1].map((tid) => ({
					tid,
					season: 2018,
					won: 0,
					lost: 0,
					tied: 0,
					otl: 0,
					cid: teamsPair[tid]!.cid,
					did: teamsPair[tid]!.did,
				}));

				await resetCache({ players: [...t0Players, ...t1Players], teams: teamsPair, teamSeasons });
				local.playerOvrMeanStdStale = true;
				await player.updateOvrMeanStd();
				const { idb } = await import("../../../src/worker/db/index.ts");
				for (const p of await idb.cache.players.getAll()) {
					await player.updateValues(p);
				}
				const loaded = await loadTeams([0, 1], {} as never);

				const pSum: Record<string, number> = {};
				const t0Sum: Record<string, number> = {};
				const origRand = Math.random;
				try {
					for (let gi = 0; gi < FIXED_GAMES; gi++) {
						Math.random = pairedRandom(7700000 + gi);
						const sim = new GameSim({
							gid: gi,
							day: 1,
							teams: [structuredClone(loaded[0]!), structuredClone(loaded[1]!)],
							doPlayByPlay: false,
							homeCourtFactor: 1,
							allStarGame: false,
							baseInjuryRate: 0,
							neutralSite: true,
						});
						const res = sim.run();
						const tm0 = res.team[0] as any;
						for (const k of TEAM_STAT_KEYS) {
							t0Sum[k] = (t0Sum[k] ?? 0) + (tm0.stat[k] ?? 0);
						}
						const pl = tm0.player.find((x: any) => x.id === prospectPid);
						if (pl) {
							for (const k of STAT_KEYS) {
								pSum[k] = (pSum[k] ?? 0) + (pl.stat[k] ?? 0);
							}
						}
					}
				} finally {
					Math.random = origRand;
				}
				const r = hydrated.ratings[0];
				expBRows.push({
					srID,
					year: origP._classYear,
					arm,
					name: `${hydrated.firstName} ${hydrated.lastName}`,
					pos: r.pos,
					ovr: r.ovr,
					skills: r.skills,
					games: FIXED_GAMES,
					teamPts: t0Sum.pts ?? 0,
					...Object.fromEntries(STAT_KEYS.map((k) => [k, pSum[k] ?? 0])),
				});
			}
		}

		const tag = process.env.DRAFT_GAMESIM_TAG ?? "baseline";
		writeFileSync(
			path.join(OUT_DIR, `gamesim_${tag}.json`),
			JSON.stringify(
				{
					tag,
					arms: ARMS,
					rounds: ROUNDS,
					seeds: SEEDS,
					fixedGames: FIXED_GAMES,
					elapsedSeconds: (Date.now() - tStart) / 1000,
					expA: expARows,
					expATeams: expATeamRows,
					expB: expBRows,
				},
				null,
				2,
			),
		);
		expect(expARows.length).toBe(918 * ARMS.length);
		expect(expBRows.length).toBe(targetCases.length * ARMS.length);
	}, 600_000);
});
