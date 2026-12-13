import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import path from "node:path";
import { expect, it } from "vitest";
import { DEFAULT_LEVEL } from "../../src/common/budgetLevels.ts";
import { PHASE } from "../../src/common/constants.ts";
import type { DraftRatingKey } from "../../src/worker/core/realRosters/draftProspectCalibration.ts";
import {
	DRAFT_RATING_KEYS,
	getFutureDraftCalibrationDelta,
} from "../../src/worker/core/realRosters/draftProspectCalibration.ts";
import { resetCache, resetG } from "../../src/test/helpers.ts";
import { player, team } from "../../src/worker/core/index.ts";
import GameSim from "../../src/worker/core/GameSim.basketball/index.ts";
import loadTeams from "../../src/worker/core/game/loadTeams.ts";
import { g, helpers, local } from "../../src/worker/util/index.ts";

type Prospect = {
	srID: string;
	classYear: number;
	name: string;
	born: { year: number; loc?: string };
	pos: string;
	ratings: Record<DraftRatingKey, number>;
};

type SimStats = {
	gp: number;
	min: number;
	pts: number;
	fg: number;
	fga: number;
	tp: number;
	tpa: number;
	ast: number;
	orb: number;
	drb: number;
	tov: number;
};

const ROOT = process.cwd();
const OUT_DIR = path.resolve(
	ROOT,
	"analysis/draft-class-calibration-2026-2028/validation",
);
const ROUNDS = Number(process.env.FUTURE_GAMESIM_ROUNDS ?? 8);
const SEEDS = (process.env.FUTURE_GAMESIM_SEEDS ?? "2601,2701")
	.split(",")
	.map(Number)
	.filter(Number.isFinite);
const PLAN = [34, 32, 30, 28, 26, 24, 22, 18, 14, 12];
const STAT_KEYS: (keyof SimStats)[] = [
	"min",
	"pts",
	"fg",
	"fga",
	"tp",
	"tpa",
	"ast",
	"orb",
	"drb",
	"tov",
];

const seedRandom = (seed: number) => {
	let value = seed >>> 0;
	Math.random = () => {
		value = (Math.imul(value, 1664525) + 1013904223) >>> 0;
		return value / 2 ** 32;
	};
};

const pairedRandom = (seed: number) => {
	let state = seed | 0;
	return () => {
		state = (state + 0x6d2b79f5) | 0;
		let n = Math.imul(state ^ (state >>> 15), state | 1);
		n ^= n + Math.imul(n ^ (n >>> 7), n | 61);
		return ((n ^ (n >>> 14)) >>> 0) / 4294967296;
	};
};

const loadProspects = (classYear: number): Prospect[] => {
	const file = path.resolve(
		ROOT,
		`research/draft-calibration-2026-2028/baseline/${classYear}.json`,
	);
	const raw = JSON.parse(readFileSync(file, "utf8").replace(/^\uFEFF/, ""));
	const prospects: Prospect[] = [];
	for (const source of raw.players) {
		const entry = getFutureDraftCalibrationDelta(source.srID);
		if (!entry || entry.classYear !== classYear) {
			continue;
		}
		// League 13's 2026 row has already passed through Growth G9. Use that exact
		// observed post-growth row as the control arm; never replay growth here.
		const baseline = entry.growthBaseline ?? entry.baseline;
		prospects.push({
			srID: source.srID,
			classYear,
			name: `${source.firstName} ${source.lastName}`,
			born: source.born,
			pos: source.pos,
			ratings: Object.fromEntries(
				DRAFT_RATING_KEYS.map((key) => [key, baseline[key]]),
			) as Record<DraftRatingKey, number>,
		});
	}
	if (prospects.length === 0) {
		throw new Error(`No verified future calibration players for ${classYear}`);
	}
	return prospects.sort((a, b) => a.srID.localeCompare(b.srID));
};

const buildSchedule = (tids: number[], rounds: number, seed: number) => {
	const random = pairedRandom(seed);
	const schedule: [number, number][] = [];
	for (let round = 0; round < rounds; round++) {
		const order = [...tids];
		for (let i = order.length - 1; i > 0; i--) {
			const j = Math.floor(random() * (i + 1));
			[order[i], order[j]] = [order[j]!, order[i]!];
		}
		for (let i = 0; i + 1 < order.length; i += 2) {
			schedule.push([order[i]!, order[i + 1]!]);
		}
	}
	return schedule;
};

const buildArm = async (
	prospects: Prospect[],
	calibrated: boolean,
	rotationMode: "fixed" | "auto",
	seed: number,
) => {
	resetG();
	g.setWithoutSavingToDB("season", 2027);
	g.setWithoutSavingToDB("phase", PHASE.REGULAR_SEASON);
	g.setWithoutSavingToDB("numActiveTeams", 30);
	g.setWithoutSavingToDB("spectator", false);
	g.setWithoutSavingToDB("godMode", false);
	g.setWithoutSavingToDB("injuryRate", 0);
	seedRandom(seed);
	const teams = helpers
		.getTeamsDefault()
		.filter((row: any) => !row.disabled)
		.map((row: any) => team.generate(row));
	const tids = teams
		.map((t: any) => t.tid)
		.sort((a: number, b: number) => a - b);
	if (tids.length !== 30) {
		throw new Error(`Expected 30 active teams; found ${tids.length}`);
	}
	g.setWithoutSavingToDB("userTids", tids);
	const rosters = new Map<number, any[]>();
	for (const tid of tids) {
		rosters.set(tid, []);
	}
	const players: any[] = [];
	let nextPid = 0;
	for (const prospect of prospects) {
		const tid = tids[players.length % tids.length]!;
		const p = player.generate(
			tid,
			2027 - prospect.born.year,
			2027,
			true,
			DEFAULT_LEVEL,
		);
		p.pid = nextPid++;
		p.srID = prospect.srID;
		p.firstName = prospect.name.split(" ")[0] ?? prospect.name;
		p.lastName = prospect.name.split(" ").slice(1).join(" ");
		p.name = prospect.name;
		p.pos = prospect.pos;
		p.born = structuredClone(prospect.born);
		p.draft = { ...p.draft, year: prospect.classYear };
		p.injury = { type: "Healthy", gamesRemaining: 0 };
		p.stats = [];
		p.rosterOrder = 0;
		p.ptModifier = 1;
		p.targetMinutes = undefined;
		p.usageBias = 1;
		const ratings: any = { season: 2027, fuzz: 0, locked: false };
		for (const key of DRAFT_RATING_KEYS) {
			ratings[key] = prospect.ratings[key];
		}
		if (calibrated) {
			const entry = getFutureDraftCalibrationDelta(prospect.srID)!;
			for (const key of DRAFT_RATING_KEYS) {
				ratings[key] = helpers.bound(
					ratings[key] + (entry.deltas[key] ?? 0),
					0,
					100,
				);
			}
		}
		ratings.ovr = player.ovr(ratings);
		ratings.pot = ratings.ovr + 5;
		ratings.pos = prospect.pos || player.pos(ratings);
		ratings.skills = player.skills(ratings);
		p.ratings = [ratings];
		p.tid = tid;
		players.push(p);
		rosters.get(tid)!.push(p);
	}
	// Keep each team at ten players and use identical replacement players in
	// paired baseline/candidate runs.
	for (const tid of tids) {
		while (rosters.get(tid)!.length < 10) {
			const p = player.generate(tid, 24, 2027, true, DEFAULT_LEVEL);
			p.pid = nextPid++;
			p.injury = { type: "Healthy", gamesRemaining: 0 };
			p.stats = [];
			p.rosterOrder = 0;
			p.ptModifier = 1;
			p.targetMinutes = undefined;
			p.usageBias = 1;
			players.push(p);
			rosters.get(tid)!.push(p);
		}
	}
	for (const t of teams) {
		const roster = rosters.get(t.tid)!;
		roster.sort((a, b) => player.ovr(b.ratings[0]) - player.ovr(a.ratings[0]));
		roster.forEach((p, i) => (p.rosterOrder = i));
		t.basketballRotation =
			rotationMode === "fixed"
				? {
						version: 1,
						mode: "custom",
						minutesByPid: Object.fromEntries(
							roster.map((p, i) => [p.pid, PLAN[i]!]),
						),
						numPlayersOnCourtAtSave: 5,
					}
				: { version: 1, mode: "auto" };
	}
	await resetCache({
		players,
		teams,
		teamSeasons: teams.map((t: any) => team.genSeasonRow(t)),
		teamStats: teams.map((t: any) => team.genStatsRow(t.tid)),
	});
	local.playerOvrMeanStdStale = true;
	await player.updateOvrMeanStd();
	for (const p of players) {
		await player.updateValues(p);
	}
	for (const tid of tids) {
		await team.rosterAutoSort(tid);
	}
	return { tids, loadedTeams: await loadTeams(tids, {}) };
};

it.skipIf(process.env.FUTURE_GAMESIM_RUN !== "1")(
	"compares each full future calibration cohort in paired 30-team GameSim rotations",
	async () => {
		const results: any[] = [];
		const originalRandom = Math.random;
		try {
			for (const classYear of [2026, 2027, 2028]) {
				const prospects = loadProspects(classYear);
				for (const rotationMode of ["fixed", "auto"] as const) {
					for (const seed of SEEDS) {
						for (const calibrated of [false, true]) {
							const { tids, loadedTeams } = await buildArm(
								prospects,
								calibrated,
								rotationMode,
								seed,
							);
							const sums = new Map<number, SimStats>();
							const random = Math.random;
							try {
								const schedule = buildSchedule(
									tids,
									ROUNDS,
									50000 + classYear * 10 + seed,
								);
								for (const [gameIndex, [a, b]] of schedule.entries()) {
									seedRandom(1_000_000 * seed + classYear * 1000 + gameIndex);
									const result = new GameSim({
										gid: gameIndex,
										day: 1,
										teams: [
											structuredClone(loadedTeams[a]!),
											structuredClone(loadedTeams[b]!),
										],
										doPlayByPlay: false,
										homeCourtFactor: 1,
										allStarGame: false,
										baseInjuryRate: 0,
										neutralSite: true,
									}).run();
									for (const gameTeam of result.team as any[]) {
										for (const line of gameTeam.player) {
											if (line.id >= prospects.length) {
												continue;
											}
											const sum = sums.get(line.id) ?? {
												gp: 0,
												min: 0,
												pts: 0,
												fg: 0,
												fga: 0,
												tp: 0,
												tpa: 0,
												ast: 0,
												orb: 0,
												drb: 0,
												tov: 0,
											};
											if ((line.stat.min ?? 0) > 0) {
												sum.gp++;
											}
											for (const key of STAT_KEYS) {
												sum[key] += line.stat[key] ?? 0;
											}
											sums.set(line.id, sum);
										}
									}
								}
							} finally {
								Math.random = random;
							}
							results.push({
								classYear,
								rotationMode,
								seed,
								arm: calibrated ? "candidate" : "baseline",
								cohortSize: prospects.length,
								games: (30 / 2) * ROUNDS,
								players: prospects.map((p, index) => {
									const sum = sums.get(index);
									return {
										srID: p.srID,
										gp: sum?.gp ?? 0,
										mpg: sum && sum.gp > 0 ? sum.min / sum.gp : 0,
										ppg: sum && sum.gp > 0 ? sum.pts / sum.gp : 0,
										fg: sum?.fg ?? 0,
										fga: sum?.fga ?? 0,
										tp: sum?.tp ?? 0,
										tpa: sum?.tpa ?? 0,
										ast: sum?.ast ?? 0,
										orb: sum?.orb ?? 0,
										drb: sum?.drb ?? 0,
										tov: sum?.tov ?? 0,
									};
								}),
							});
						}
					}
				}
			}
		} finally {
			Math.random = originalRandom;
		}
		mkdirSync(OUT_DIR, { recursive: true });
		writeFileSync(
			path.join(OUT_DIR, "future-gamesim-cohort.json"),
			JSON.stringify(
				{
					engine: "current Playground native GameSim",
					baseline2026: "League 13 observed post-Growth G9 ratings",
					seeds: SEEDS,
					roundsPerSeed: ROUNDS,
					rotationModes: ["fixed", "auto"],
					results,
				},
				null,
				2,
			) + "\n",
		);
		expect(results).toHaveLength(3 * 2 * SEEDS.length * 2);
		for (const row of results) {
			expect(row.players).toHaveLength(row.cohortSize);
			expect(row.players.every((p: any) => p.gp >= 0 && p.mpg <= 48)).toBe(
				true,
			);
		}
	},
	60 * 60 * 1000,
);
