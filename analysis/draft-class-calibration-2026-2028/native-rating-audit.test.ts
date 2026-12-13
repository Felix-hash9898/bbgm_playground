import { mkdirSync, writeFileSync } from "node:fs";
import path from "node:path";
import { expect, it } from "vitest";
import {
	DRAFT_RATING_KEYS,
	getFutureDraftCalibrationDelta,
	getFutureDraftCalibrationIds,
} from "../../src/worker/core/realRosters/draftProspectCalibration.ts";
import ovr from "../../src/worker/core/player/ovr.ts";
import pos from "../../src/worker/core/player/pos.ts";
import skills from "../../src/worker/core/player/skills.ts";

it.skipIf(process.env.DRAFT_FUTURE_RATING_AUDIT !== "1")(
	"audits native OVR, position, and skill deltas across all 159 candidates",
	() => {
		const rows = getFutureDraftCalibrationIds().map((srID) => {
			const entry = getFutureDraftCalibrationDelta(srID)!;
			const baseline = { ...(entry.growthBaseline ?? entry.baseline) };
			const calibrated = { ...baseline };
			const clampedKeys: string[] = [];
			for (const key of DRAFT_RATING_KEYS) {
				const delta = entry.deltas[key] ?? 0;
				const raw = baseline[key] + delta;
				calibrated[key] = Math.max(0, Math.min(100, raw));
				if (calibrated[key] !== raw) {
					clampedKeys.push(key);
				}
			}
			return {
				srID,
				classYear: entry.classYear,
				baselineOvr: ovr(baseline),
				calibratedOvr: ovr(calibrated),
				deltaOvr: ovr(calibrated) - ovr(baseline),
				baselinePos: pos(baseline),
				calibratedPos: pos(calibrated),
				baselineSkills: skills(baseline),
				calibratedSkills: skills(calibrated),
				changedSkills: skills(baseline).filter(
					(skill) => !skills(calibrated).includes(skill),
				),
				addedSkills: skills(calibrated).filter(
					(skill) => !skills(baseline).includes(skill),
				),
				clampedKeys,
			};
		});
		const byClass = Object.fromEntries(
			[2026, 2027, 2028].map((year) => {
				const cohort = rows.filter((row) => row.classYear === year);
				const deltas = cohort.map((row) => row.deltaOvr).sort((a, b) => a - b);
				return [
					year,
					{
						players: cohort.length,
						meanOvrBefore:
							cohort.reduce((sum, row) => sum + row.baselineOvr, 0) /
							cohort.length,
						meanOvrAfter:
							cohort.reduce((sum, row) => sum + row.calibratedOvr, 0) /
							cohort.length,
						meanDelta:
							deltas.reduce((sum, delta) => sum + delta, 0) / deltas.length,
						medianDelta: deltas[Math.floor(deltas.length / 2)],
						plus5OrMore: deltas.filter((delta) => delta >= 5).length,
						plus8OrMore: deltas.filter((delta) => delta >= 8).length,
						minus5OrMore: deltas.filter((delta) => delta <= -5).length,
						positionChanges: cohort.filter(
							(row) => row.baselinePos !== row.calibratedPos,
						).length,
						skillAdditions: cohort.filter((row) => row.addedSkills.length > 0)
							.length,
						skillRemovals: cohort.filter((row) => row.changedSkills.length > 0)
							.length,
						clampedAttributes: cohort.reduce(
							(sum, row) => sum + row.clampedKeys.length,
							0,
						),
					},
				];
			}),
		);
		const report = {
			engine: "current Playground OVR/pos/skills formulas",
			cohortSummary: byClass,
			outliers: rows.filter((row) => Math.abs(row.deltaOvr) >= 5),
			rows,
		};
		const outDir = path.resolve(
			process.cwd(),
			"analysis/draft-class-calibration-2026-2028/validation",
		);
		mkdirSync(outDir, { recursive: true });
		writeFileSync(
			path.join(outDir, "native-rating-audit.json"),
			`${JSON.stringify(report, null, 2)}\n`,
		);
		expect(rows).toHaveLength(159);
		expect(rows.every((row) => Number.isFinite(row.deltaOvr))).toBe(true);
	},
);
