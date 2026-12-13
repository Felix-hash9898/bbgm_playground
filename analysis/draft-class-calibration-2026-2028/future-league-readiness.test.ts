import "fake-indexeddb/auto";
import { readFileSync, writeFileSync } from "node:fs";
import path from "node:path";
import { expect, it } from "vitest";
import { DEFAULT_LEVEL } from "../../src/common/budgetLevels.ts";
import { PHASE } from "../../src/common/constants.ts";
import { previewLeagueObjectDraftCalibration } from "../../src/worker/core/realRosters/calibrateSavedDraftProspects.ts";
import {
	FUTURE_DRAFT_CALIBRATION_VERSION,
	getFutureDraftCalibrationDelta,
} from "../../src/worker/core/realRosters/draftProspectCalibration.ts";
import getLeague from "../../src/worker/core/realRosters/getLeague.ts";
import { player } from "../../src/worker/core/index.ts";
import { resetG } from "../../src/test/helpers.ts";
import { g } from "../../src/worker/util/index.ts";

const seedRandom = (seed: number) => {
	let value = seed >>> 0;
	Math.random = () => {
		value = (Math.imul(value, 1664525) + 1013904223) >>> 0;
		return value / 2 ** 32;
	};
};

it.skipIf(process.env.DRAFT_FUTURE_LEAGUE_PREFLIGHT !== "1")(
	"builds a native 2027 league with the verified 2026-2028 cohort rows",
	async () => {
		const seed = Number(process.env.FUTURE_LEAGUE_SEED ?? 2601);
		seedRandom(seed);
		const league: any = await getLeague({
			type: "real",
			season: 2027,
			phase: PHASE.PRESEASON,
			randomDebuts: false,
			randomDebutsKeepCurrent: false,
			realDraftRatings: "rookie",
			realStats: "none",
			includePlayers: true,
		});
		const gameAttributes = Array.isArray(league.gameAttributes)
			? Object.fromEntries(
					league.gameAttributes.map((row: any) => [row.key, row.value]),
				)
			: league.gameAttributes;
		resetG();
		Object.assign(g, structuredClone(gameAttributes));
		g.setWithoutSavingToDB("season", 2027);
		g.setWithoutSavingToDB("numActiveTeams", league.teams.length);
		const class2026 = JSON.parse(
			readFileSync(
				path.resolve(
					process.cwd(),
					"research/draft-calibration-2026-2028/baseline/2026.json",
				),
				"utf8",
			).replace(/^\uFEFF/, ""),
		);
		const activeTids = league.teams
			.filter((t: any) => !t.disabled)
			.map((t: any) => t.tid)
			.sort((a: number, b: number) => a - b);
		let nextPid = Math.max(...league.players.map((p: any) => p.pid)) + 1;
		for (const [index, source] of class2026.players.entries()) {
			const entry = getFutureDraftCalibrationDelta(source.srID);
			if (source.draft.year !== 2026) {
				continue;
			}
			const tid = activeTids[index % activeTids.length]!;
			const p = player.generate(
				tid,
				2027 - source.born.year,
				2027,
				true,
				DEFAULT_LEVEL,
			);
			Object.assign(p, source, {
				pid: nextPid++,
				tid,
				real: true,
				contract: { amount: 1_500, exp: 2030, rookie: true },
				salaries: [],
				stats: [],
			});
			const ratings = source.ratings[0];
			p.ratings = [
				structuredClone(ratings),
				{
					...ratings,
					...(entry?.growthBaseline ?? {}),
					season: 2027,
				},
			];
			p.draft = {
				...p.draft,
				...source.draft,
				year: 2026,
				tid,
				originalTid: tid,
				round: Math.floor(index / activeTids.length) + 1,
				pick: index + 1,
			};
			league.players.push(p);
		}
		for (const tid of activeTids) {
			const playersOnTeam = league.players.filter((p: any) => p.tid === tid);
			while (playersOnTeam.length < 12) {
				const p = player.generate(tid, 24, 2027, true, DEFAULT_LEVEL);
				p.pid = nextPid++;
				p.tid = tid;
				p.real = false;
				p.stats = [];
				league.players.push(p);
				playersOnTeam.push(p);
			}
		}
		const preview = await previewLeagueObjectDraftCalibration(league, {
			calibrationVersion: FUTURE_DRAFT_CALIBRATION_VERSION,
		});
		const result = {
			leagueSeason: preview.summary.leagueSeason,
			version: preview.summary.calibrationVersion,
			totalPlayers: preview.summary.totalPlayersInSave,
			matchedCandidates: preview.summary.matchedProspects,
			ready: preview.summary.ready,
			readyByReason: preview.summary.readyByReason,
			activePlayers: league.players.filter((p: any) => p.tid >= 0).length,
			teams: activeTids.length,
			unapproved: true,
		};
		writeFileSync(
			path.resolve(
				process.cwd(),
				"analysis/draft-class-calibration-2026-2028/validation/future-league-readiness.json",
			),
			`${JSON.stringify(result, null, 2)}\n`,
		);
		expect(preview.summary.leagueSeason).toBe(2027);
		expect(preview.summary.ready).toBe(159);
		expect(preview.summary.readyByReason).toEqual({
			verified_growth_delta_overlay: 70,
			exact_future_baseline: 89,
		});
	},
	5 * 60_000,
);
