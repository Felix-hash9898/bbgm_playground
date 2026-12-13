import { readFileSync } from "node:fs";
import { expect, it } from "vitest";
import {
	applyLeagueObjectDraftCalibration,
	previewLeagueObjectDraftCalibration,
	rollbackLeagueObjectDraftCalibration,
} from "./calibrateSavedDraftProspects.ts";
import { FUTURE_DRAFT_CALIBRATION_VERSION } from "./draftProspectCalibration.ts";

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
