/**
 * Generates the 8 standalone importable draft-class JSON files (2018-2025) with
 * native BBGM derived fields (ovr, pot via monteCarloPot, skills, pos, draft.*)
 * recomputed from inputs/original/*.json and frozen 2018-2025-v1 calibration.
 *
 * Run:
 *   DRAFT_GENERATE_DELIVERABLES=1 npx vitest run analysis/draft-class-calibration/scripts/generate_deliverables.test.ts --project basketball --maxWorkers=1 --no-file-parallelism
 */
import { createHash } from "node:crypto";
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";
import { PLAYER } from "../../../src/common/constants.ts";
import { resetG } from "../../../src/test/helpers.ts";
import develop from "../../../src/worker/core/player/develop.ts";
import {
	DRAFT_PROSPECT_CALIBRATION_CLASSES,
	DRAFT_RATING_KEYS,
	getCalibratedProspectEntry,
} from "../../../src/worker/core/realRosters/draftProspectCalibration.ts";
import { g } from "../../../src/worker/util/index.ts";
import { installRealStatsFetch } from "../sim/fetchRealStats.ts";

const RUN = process.env.DRAFT_GENERATE_DELIVERABLES === "1";

const seedPrngFromString = (key: string) => {
	const digest = createHash("sha256").update(key).digest();
	let state = digest.readUInt32LE(0) || 1;
	return () => {
		state = (state + 0x6d2b79f5) | 0;
		let t = Math.imul(state ^ (state >>> 15), state | 1);
		t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
		return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
	};
};

describe.runIf(RUN)("generate 8 standalone draft-class deliverable JSONs", () => {
	it("writes 2018-2025.json without BOM and recomputes native derived fields", async () => {
		installRealStatsFetch();
		const inputsDir = path.resolve(
			process.cwd(),
			"analysis/draft-class-calibration/inputs/original",
		);
		const outDir = path.resolve(
			process.cwd(),
			"analysis/draft-class-calibration/deliverables/draft_classes",
		);
		mkdirSync(outDir, { recursive: true });

		const origRandom = Math.random;
		try {
			for (const yr of DRAFT_PROSPECT_CALIBRATION_CLASSES) {
				resetG();
				g.setWithoutSavingToDB("season", yr);
				g.setWithoutSavingToDB("numActiveTeams", 30);
				g.setWithoutSavingToDB("rpdPot", false);
				g.setWithoutSavingToDB("realPlayerDeterminism", 0);
				expect(g.get("numActiveTeams")).toBe(30);

				const raw = readFileSync(path.join(inputsDir, `${yr}.json`), "utf8").replace(
					/^\uFEFF/,
					"",
				);
				const data = JSON.parse(raw);
				expect(data.startingSeason).toBe(yr);

				for (const p of data.players) {
					expect(p.tid).toBe(PLAYER.UNDRAFTED);
					const entry = getCalibratedProspectEntry(p.srID);
					expect(entry).toBeDefined();

					const r = p.ratings[0];
					for (const key of DRAFT_RATING_KEYS) {
						r[key] = entry!.ratings[key];
					}
					r.season = yr;

					Math.random = seedPrngFromString(`draft-deliverable-${yr}-${p.srID}`);
					await develop(p, 0);

					expect(Number.isFinite(r.ovr)).toBe(true);
					expect(Number.isFinite(r.pot)).toBe(true);
					expect(r.pot).toBeGreaterThanOrEqual(r.ovr);
					expect(Array.isArray(r.skills)).toBe(true);
					expect(p.draft.ovr).toBe(r.ovr);
					expect(p.draft.pot).toBe(r.pot);
					expect(p.draft.skills).toEqual(r.skills);
				}

				const outPath = path.join(outDir, `${yr}.json`);
				writeFileSync(outPath, `${JSON.stringify(data, null, 2)}\n`, "utf8");
			}
		} finally {
			Math.random = origRandom;
		}
	});
});
