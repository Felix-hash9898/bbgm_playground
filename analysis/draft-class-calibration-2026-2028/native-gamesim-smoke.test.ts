import "fake-indexeddb/auto";
import { mkdirSync, writeFileSync } from "node:fs";
import path from "node:path";
import { DEFAULT_LEVEL } from "../../src/common/budgetLevels.ts";
import { PHASE } from "../../src/common/constants.ts";
import { readFileSync } from "node:fs";
import { resetCache, resetG } from "../../src/test/helpers.ts";
import { player, team } from "../../src/worker/core/index.ts";
import GameSim from "../../src/worker/core/GameSim.basketball/index.ts";
import loadTeams from "../../src/worker/core/game/loadTeams.ts";
import { g, helpers, local } from "../../src/worker/util/index.ts";
import {
	DRAFT_RATING_KEYS,
	getFutureDraftCalibrationDelta,
} from "../../src/worker/core/realRosters/draftProspectCalibration.ts";
import { expect, it } from "vitest";

const fixture = JSON.parse(
	readFileSync(
		path.resolve(
			process.cwd(),
			"src/worker/core/realRosters/__fixtures__/future-calibration-league13-sample.json",
		),
		"utf8",
	),
);
const classes = [
	[2026, "dp_2026_aday_mara"],
	[2027, "dp_2027_aaron_bradshaw"],
	[2028, "dp_2028_cj_rosser"],
] as const;
const PLAN = [34, 32, 30, 28, 26, 24, 22, 18, 14, 12];

const seedRandom = (seed: number) => {
	let value = seed >>> 0;
	Math.random = () => {
		value = (Math.imul(value, 1664525) + 1013904223) >>> 0;
		return value / 2 ** 32;
	};
};

const runGame = async (
	year: number,
	srID: string,
	calibrated: boolean,
	seed: number,
	rotationMode: "fixed" | "auto",
) => {
	resetG();
	g.setWithoutSavingToDB("season", 2027);
	g.setWithoutSavingToDB("phase", PHASE.REGULAR_SEASON);
	g.setWithoutSavingToDB("numActiveTeams", 2);
	g.setWithoutSavingToDB("userTids", [0, 1]);
	g.setWithoutSavingToDB("injuryRate", 0);
	g.setWithoutSavingToDB("spectator", false);
	seedRandom(seed);
	const teams = helpers
		.getTeamsDefault()
		.slice(0, 2)
		.map((row) => team.generate(row));
	const players: any[] = [];
	for (const tid of [0, 1]) {
		for (let i = 0; i < 10; i++) {
			const p = player.generate(tid, 24 + (i % 3), 2027, true, DEFAULT_LEVEL);
			p.pid = tid * 100 + i;
			p.rosterOrder = i;
			p.injury = { type: "Healthy", gamesRemaining: 0 };
			p.stats = [];
			p.ptModifier = 1;
			p.targetMinutes = undefined;
			p.usageBias = 1;
			players.push(p);
		}
	}
	const sourcePlayer = fixture.players.find((p: any) => p.srID === srID);
	const future = getFutureDraftCalibrationDelta(srID)!;
	const simPlayer = players[0];
	const sourceRatings = sourcePlayer.ratings.at(-1);
	const ratings = { ...sourceRatings, season: 2027, fuzz: 0, locked: false };
	for (const key of DRAFT_RATING_KEYS) {
		ratings[key] = sourceRatings[key];
		if (calibrated) {
			ratings[key] = Math.max(
				0,
				Math.min(100, ratings[key] + (future.deltas[key] ?? 0)),
			);
		}
	}
	ratings.ovr = player.ovr(ratings);
	ratings.pot = ratings.ovr + 5;
	ratings.skills = player.skills(ratings);
	ratings.pos = sourcePlayer.pos ?? player.pos(ratings);
	simPlayer.srID = srID;
	simPlayer.name = sourcePlayer.name ?? srID;
	simPlayer.born = structuredClone(sourcePlayer.born);
	simPlayer.pos = ratings.pos;
	simPlayer.draft = { ...simPlayer.draft, year };
	simPlayer.ratings = [ratings];
	for (const p of players) {
		p.targetMinutes = undefined;
	}
	for (const t of teams) {
		t.basketballRotation =
			rotationMode === "fixed"
				? {
						version: 1,
						mode: "custom",
						minutesByPid: Object.fromEntries(
							players
								.filter((p) => p.tid === t.tid)
								.map((p, i) => [p.pid, PLAN[i]!]),
						),
						numPlayersOnCourtAtSave: 5,
					}
				: { version: 1, mode: "auto" };
	}
	await resetCache({
		players,
		teams,
		teamSeasons: teams.map((t) => team.genSeasonRow(t)),
		teamStats: teams.map((t) => team.genStatsRow(t.tid)),
	});
	local.playerOvrMeanStdStale = true;
	await player.updateOvrMeanStd();
	for (const p of players) {
		await player.updateValues(p);
	}
	for (const tid of [0, 1]) {
		await team.rosterAutoSort(tid);
	}
	const loaded = await loadTeams([0, 1], {});
	const result = new GameSim({
		gid: seed,
		teams: [loaded[0]!, loaded[1]!],
		baseInjuryRate: 0,
		doPlayByPlay: false,
		homeCourtFactor: 1,
		allStarGame: false,
		neutralSite: true,
	}).run();
	const target = result.team[0]!.player.find((p) => p.id === simPlayer.pid)!;
	return {
		season: year,
		srID,
		arm: calibrated ? "candidate" : "baseline",
		seed,
		rotationMode,
		teamScore: result.team.map((t) => t.stat.pts),
		rotationMinutes: target.stat.min,
		playerStats: {
			pts: target.stat.pts,
			orb: target.stat.orb,
			drb: target.stat.drb,
			ast: target.stat.ast,
			fga: target.stat.fga,
			tpa: target.stat.tpa,
			tov: target.stat.tov,
		},
		ovr: ratings.ovr,
	};
};

it.skipIf(process.env.DRAFT_FUTURE_GAMESIM_SMOKE !== "1")(
	"runs paired native GameSim smoke games for one verified prospect in each class",
	async () => {
		const results = [];
		const origRand = Math.random;
		try {
			for (const [year, srID] of classes) {
				for (const rotationMode of ["fixed", "auto"] as const) {
					for (const seed of [2601, 2701, 2801]) {
						results.push(await runGame(year, srID, false, seed, rotationMode));
						results.push(await runGame(year, srID, true, seed, rotationMode));
					}
				}
			}
		} finally {
			Math.random = origRand;
		}
		const outDir = path.resolve(
			process.cwd(),
			"analysis/draft-class-calibration-2026-2028/validation",
		);
		mkdirSync(outDir, { recursive: true });
		writeFileSync(
			path.join(outDir, "native-gamesim-smoke.json"),
			JSON.stringify(
				{
					engine: "current Playground GameSim",
					seedPairs: [2601, 2701, 2801],
					perClassPlayers: 1,
					rotationModes: ["fixed 34-12 minute slots", "native auto rotation"],
					results,
				},
				null,
				2,
			) + "\n",
		);
		expect(results).toHaveLength(36);
		for (const row of results) {
			expect(row.teamScore.every((score) => score > 0)).toBe(true);
			expect(row.rotationMinutes).toBeGreaterThanOrEqual(0);
			expect(row.rotationMinutes).toBeLessThanOrEqual(48);
		}
	},
	60_000,
);
