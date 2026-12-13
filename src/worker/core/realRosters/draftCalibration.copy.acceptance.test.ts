import { createHash } from "node:crypto";
import { readFileSync, writeFileSync } from "node:fs";
import path from "node:path";
import { gunzipSync } from "node:zlib";
import { expect, it } from "vitest";
import { PLAYER } from "../../../common/constants.ts";
import {
	applyLeagueObjectDraftCalibration,
	previewLeagueObjectDraftCalibration,
	rollbackLeagueObjectDraftCalibration,
} from "./calibrateSavedDraftProspects.ts";
import {
	DRAFT_RATING_KEYS,
	FUTURE_DRAFT_CALIBRATION_VERSION,
	getFutureDraftCalibrationDelta,
	getFutureDraftCalibrationIds,
} from "./draftProspectCalibration.ts";

it("applies and rolls back real League 13 cohort rows on a disposable copy", async () => {
	const league = JSON.parse(
		readFileSync(
			new URL(
				"./__fixtures__/future-calibration-league13-sample.json",
				import.meta.url,
			),
			"utf8",
		),
	);
	const options = { calibrationVersion: FUTURE_DRAFT_CALIBRATION_VERSION };
	const preview = await previewLeagueObjectDraftCalibration(league, options);
	expect(preview.summary.ready).toBe(3);
	expect(preview.summary.readyByReason).toEqual({
		verified_growth_delta_overlay: 1,
		exact_future_baseline: 2,
	});
	const originalRows = league.players.map((p: any) =>
		structuredClone(p.ratings),
	);
	const apply = await applyLeagueObjectDraftCalibration(league, options);
	expect(apply.updatedCount).toBe(3);
	expect(league.players[0].ratings[0]).toMatchObject(originalRows[0][0]);
	expect(league.players[0].ratings[1].stre).not.toBe(originalRows[0][1].stre);
	const rollback = await rollbackLeagueObjectDraftCalibration(
		league,
		undefined,
		options,
	);
	expect(rollback.restoredCount).toBe(3);
	expect(league.players.map((p: any) => p.ratings)).toEqual(originalRows);
});

it("applies and rolls back all 159 source-derived future candidates as a copy", async () => {
	const root = path.resolve(
		process.cwd(),
		"research/draft-calibration-2026-2028/baseline",
	);
	const players: any[] = [];
	for (const classYear of [2026, 2027, 2028]) {
		const source = JSON.parse(
			readFileSync(path.join(root, `${classYear}.json`), "utf8").replace(
				/^\uFEFF/,
				"",
			),
		);
		for (const sourcePlayer of source.players) {
			const entry = getFutureDraftCalibrationDelta(sourcePlayer.srID);
			if (!entry || entry.classYear !== classYear) {
				continue;
			}
			const draftDay = structuredClone(sourcePlayer.ratings[0]);
			const ratings =
				classYear === 2026
					? [
							draftDay,
							{
								...draftDay,
								...entry.growthBaseline,
								season: 2027,
								fuzz: draftDay.fuzz,
								locked: false,
							},
						]
					: [draftDay];
			players.push({
				...sourcePlayer,
				pid: players.length + 10_000,
				tid: classYear === 2026 ? 0 : PLAYER.UNDRAFTED,
				real: true,
				ratings,
				stats:
					classYear === 2026
						? [{ season: 2026, gp: 1, min: 1, pts: 1, playoffs: false }]
						: [],
				contract: { amount: 1_500, exp: classYear + 3 },
				value: 1,
				valueNoPot: 1,
				valueFuzz: 1,
				valueNoPotFuzz: 1,
			});
		}
	}
	const league = {
		version: 70,
		startingSeason: 2027,
		gameAttributes: { season: 2027, realDraftRatings: "rookie" },
		teams: [],
		players,
	};
	const options = { calibrationVersion: FUTURE_DRAFT_CALIBRATION_VERSION };
	const preview = await previewLeagueObjectDraftCalibration(league, options);
	expect(players).toHaveLength(159);
	expect(preview.summary.ready).toBe(159);
	expect(preview.summary.readyByReason).toEqual({
		verified_growth_delta_overlay: 70,
		exact_future_baseline: 89,
	});
	const protectedRows = players.map((p) => ({
		pid: p.pid,
		tid: p.tid,
		draftIdentity: {
			year: p.draft.year,
			round: p.draft.round,
			pick: p.draft.pick,
			tid: p.draft.tid,
			originalTid: p.draft.originalTid,
			dpid: p.draft.dpid,
		},
		contract: structuredClone(p.contract),
		stats: structuredClone(p.stats),
	}));
	const originalRatings = players.map((p) => structuredClone(p.ratings));
	const originalDrafts = players.map((p) => structuredClone(p.draft));
	const apply = await applyLeagueObjectDraftCalibration(league, options);
	expect(apply.updatedCount).toBe(159);
	for (const [index, p] of players.entries()) {
		expect({
			pid: p.pid,
			tid: p.tid,
			draftIdentity: {
				year: p.draft.year,
				round: p.draft.round,
				pick: p.draft.pick,
				tid: p.draft.tid,
				originalTid: p.draft.originalTid,
				dpid: p.draft.dpid,
			},
			contract: p.contract,
			stats: p.stats,
		}).toEqual(protectedRows[index]);
		for (const key of DRAFT_RATING_KEYS) {
			expect(p.ratings.at(-1)[key], `${p.srID}.${key}`).toBe(
				Math.max(
					0,
					Math.min(
						100,
						originalRatings[index].at(-1)[key] +
							(getFutureDraftCalibrationDelta(p.srID)!.deltas[key] ?? 0),
					),
				),
			);
		}
		if (p.tid === PLAYER.UNDRAFTED) {
			expect(p.draft.ovr).toBe(p.ratings.at(-1).ovr);
			expect(p.draft.pot).toBe(p.ratings.at(-1).pot);
			expect(p.draft.skills).toEqual(p.ratings.at(-1).skills);
		}
	}
	const repeated = await applyLeagueObjectDraftCalibration(league, options);
	expect(repeated.updatedCount).toBe(0);
	const rollback = await rollbackLeagueObjectDraftCalibration(
		league,
		undefined,
		options,
	);
	expect(rollback.restoredCount).toBe(159);
	expect(players.map((p) => p.ratings)).toEqual(originalRatings);
	expect(players.map((p) => p.draft)).toEqual(originalDrafts);
});

it.skipIf(process.env.DRAFT_CALIBRATION_FULL_COPY !== "1")(
	"applies and rolls back League 13 on a read-only source-derived copy",
	async () => {
		const inputPath = process.env.DRAFT_CALIBRATION_COPY_PATH;
		if (!inputPath) {
			throw new Error(
				"Set DRAFT_CALIBRATION_COPY_PATH to a disposable save copy",
			);
		}
		const compressed = readFileSync(inputPath);
		const league = JSON.parse(
			inputPath.endsWith(".gz")
				? gunzipSync(compressed).toString("utf8")
				: compressed.toString("utf8"),
		);
		const targets = new Set(getFutureDraftCalibrationIds());
		const unaffectedPlayersDigest = () => {
			const hash = createHash("sha256");
			for (const p of league.players) {
				if (!targets.has(p.srID)) {
					hash.update(JSON.stringify(p)).update("\n");
				}
			}
			return hash.digest("hex");
		};
		const unaffectedDigestBefore = unaffectedPlayersDigest();
		const readGameAttribute = (key: string) => {
			const attrs = league.gameAttributes;
			return Array.isArray(attrs)
				? attrs.find((row: any) => row.key === key)?.value
				: (attrs as Record<string, unknown> | undefined)?.[key];
		};
		const historicalCalibrationState = structuredClone(
			readGameAttribute("draftProspectCalibration"),
		);
		const targetPlayers = league.players.filter(
			(p: any) => p.real && p.srID && targets.has(p.srID),
		);
		const originalRatings = targetPlayers.map((p: any) =>
			structuredClone(p.ratings),
		);
		const originalDrafts = targetPlayers.map((p: any) =>
			structuredClone(p.draft),
		);
		const protectedFields = targetPlayers.map((p: any) => ({
			pid: p.pid,
			srID: p.srID,
			tid: p.tid,
			born: structuredClone(p.born),
			contract: structuredClone(p.contract),
			stats: structuredClone(p.stats),
			awards: structuredClone(p.awards),
			injuries: structuredClone(p.injuries),
			salaries: structuredClone(p.salaries),
			draftIdentity: {
				year: p.draft?.year,
				round: p.draft?.round,
				pick: p.draft?.pick,
				tid: p.draft?.tid,
				originalTid: p.draft?.originalTid,
				dpid: p.draft?.dpid,
			},
		}));
		const options = {
			calibrationVersion: FUTURE_DRAFT_CALIBRATION_VERSION,
		};
		const preview = await previewLeagueObjectDraftCalibration(league, options);
		expect(preview.summary.ready).toBe(159);
		expect(preview.summary.readyByReason).toEqual({
			verified_growth_delta_overlay: 70,
			exact_future_baseline: 89,
		});
		const apply = await applyLeagueObjectDraftCalibration(league, options);
		expect(apply.updatedCount).toBe(159);
		expect(readGameAttribute("draftProspectCalibration")).toEqual(
			historicalCalibrationState,
		);
		expect(
			readGameAttribute("draftProspectCalibration2026_2028"),
		).toBeDefined();
		for (const [index, p] of targetPlayers.entries()) {
			expect({
				pid: p.pid,
				srID: p.srID,
				tid: p.tid,
				born: p.born,
				contract: p.contract,
				stats: p.stats,
				awards: p.awards,
				injuries: p.injuries,
				salaries: p.salaries,
				draftIdentity: {
					year: p.draft?.year,
					round: p.draft?.round,
					pick: p.draft?.pick,
					tid: p.draft?.tid,
					originalTid: p.draft?.originalTid,
					dpid: p.draft?.dpid,
				},
			}).toEqual(protectedFields[index]);
			expect(p.ratings.slice(0, -1)).toEqual(
				originalRatings[index].slice(0, -1),
			);
			for (const key of DRAFT_RATING_KEYS) {
				const entry = getFutureDraftCalibrationDelta(p.srID)!;
				const delta = entry.deltas[key] ?? 0;
				expect(p.ratings.at(-1)[key]).toBe(
					Math.max(
						0,
						Math.min(100, originalRatings[index].at(-1)[key] + delta),
					),
				);
			}
		}
		expect(unaffectedPlayersDigest()).toBe(unaffectedDigestBefore);
		const repeat = await applyLeagueObjectDraftCalibration(league, options);
		expect(repeat.updatedCount).toBe(0);
		const rollback = await rollbackLeagueObjectDraftCalibration(
			league,
			undefined,
			options,
		);
		expect(rollback.restoredCount).toBe(159);
		expect(targetPlayers.map((p: any) => p.ratings)).toEqual(originalRatings);
		expect(targetPlayers.map((p: any) => p.draft)).toEqual(originalDrafts);
		expect(unaffectedPlayersDigest()).toBe(unaffectedDigestBefore);
		expect(readGameAttribute("draftProspectCalibration")).toEqual(
			historicalCalibrationState,
		);
		expect(
			readGameAttribute("draftProspectCalibration2026_2028"),
		).toBeUndefined();
		const byYear = targetPlayers.reduce(
			(counts: Record<number, number>, p: any) => {
				counts[p.draft.year] = (counts[p.draft.year] ?? 0) + 1;
				return counts;
			},
			{},
		);
		const report = {
			version: FUTURE_DRAFT_CALIBRATION_VERSION,
			inputFile: path.basename(inputPath),
			inputSha256: createHash("sha256").update(compressed).digest("hex"),
			fullLeaguePlayers: league.players.length,
			matchedCandidatePlayers: targetPlayers.length,
			matchedByDraftYear: byYear,
			previewReady: preview.summary.ready,
			previewReadyByReason: preview.summary.readyByReason,
			applyUpdated: apply.updatedCount,
			repeatApplyUpdated: repeat.updatedCount,
			rollbackRestored: rollback.restoredCount,
			assertions: [
				"all 15 candidate rating attributes equal baseline plus bounded delta",
				"2026 Growth G9 ratings are used as the overlay base",
				"PID, srID, team, birth data, contract, stats, awards, injuries, salaries, and draft identity are preserved",
				"non-target player records remain unchanged",
				"2018-2025 calibration state is untouched and future state is removed on rollback",
				"second Apply is idempotent",
				"Rollback restores all original rating rows and draft metadata",
			],
			outputFileWritten: false,
		};
		writeFileSync(
			path.resolve(
				process.cwd(),
				"analysis/draft-class-calibration-2026-2028/validation/league13-copy-acceptance.json",
			),
			`${JSON.stringify(report, null, 2)}\n`,
		);
	},
	30 * 60 * 1000,
);
