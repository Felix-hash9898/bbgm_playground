/**
 * Internal Vitest runner behind tools/calibrate-draft-save.mjs so offline
 * preview / apply / rollback on .json and .json.gz saves executes using the
 * native BBGM basketball engine (develop, ovr, skills, pos, monteCarloPot, updateValues).
 * Opt-in via DRAFT_SAVE_CLI=1.
 */
import {
	existsSync,
	lstatSync,
	readFileSync,
	realpathSync,
	writeFileSync,
} from "node:fs";
import path from "node:path";
import { gunzipSync, gzipSync } from "node:zlib";
import { describe, expect, it } from "vitest";
import {
	applyLeagueObjectDraftCalibration,
	previewLeagueObjectDraftCalibration,
	rollbackLeagueObjectDraftCalibration,
	type StoredCalibrationState,
} from "../../../src/worker/core/realRosters/calibrateSavedDraftProspects.ts";
import { installRealStatsFetch } from "../sim/fetchRealStats.ts";

const RUN = process.env.DRAFT_SAVE_CLI === "1";

const resolveCanonicalPath = (targetPath: string) => {
	const abs = path.resolve(process.cwd(), targetPath);
	if (existsSync(abs)) {
		return realpathSync(abs);
	}
	try {
		if (lstatSync(abs).isSymbolicLink()) {
			const parentReal = realpathSync(path.dirname(abs));
			return path.join(parentReal, path.basename(abs));
		}
	} catch {}

	const missingSegments: string[] = [];
	let cur = abs;
	while (!existsSync(cur)) {
		const parent = path.dirname(cur);
		if (parent === cur) {
			break;
		}
		missingSegments.unshift(path.basename(cur));
		cur = parent;
	}
	const resolvedBase = existsSync(cur) ? realpathSync(cur) : cur;
	return path.join(resolvedBase, ...missingSegments);
};

const isProtectedRealSavesPath = (canonicalPath: string) => {
	const repoRealSaves = path.resolve(process.cwd(), "real_saves");
	const protectedDirs = [repoRealSaves];
	if (existsSync(repoRealSaves)) {
		protectedDirs.push(realpathSync(repoRealSaves));
	}
	for (const dir of protectedDirs) {
		if (canonicalPath === dir || canonicalPath.startsWith(`${dir}${path.sep}`)) {
			return true;
		}
	}
	return canonicalPath.split(path.sep).includes("real_saves");
};

const assertSafeWriteTarget = ({
	targetPath,
	canonicalInput,
	forceOverwrite,
	allowInPlace,
	label,
}: {
	targetPath: string;
	canonicalInput: string;
	forceOverwrite: boolean;
	allowInPlace: boolean;
	label: string;
}) => {
	const canonicalTarget = resolveCanonicalPath(targetPath);
	if (isProtectedRealSavesPath(canonicalTarget)) {
		throw new Error(
			`Refusing to write ${label} inside real_saves/: ${canonicalTarget}`,
		);
	}
	if (canonicalTarget === canonicalInput && !allowInPlace) {
		throw new Error(
			`Refusing same-path overwrite for ${label}: ${canonicalTarget}`,
		);
	}
	if (
		(existsSync(targetPath) || existsSync(canonicalTarget)) &&
		!forceOverwrite &&
		!(allowInPlace && canonicalTarget === canonicalInput)
	) {
		throw new Error(
			`Refusing to overwrite existing ${label} without force: ${canonicalTarget}`,
		);
	}
	return canonicalTarget;
};

const readSaveFile = (filePath: string) => {
	const buf = readFileSync(filePath);
	const text = filePath.endsWith(".gz")
		? gunzipSync(buf).toString("utf8")
		: buf.toString("utf8");
	return JSON.parse(text.replace(/^\uFEFF/, ""));
};

const writeSaveFile = (filePath: string, data: unknown) => {
	const jsonStr = `${JSON.stringify(data)}\n`;
	if (filePath.endsWith(".gz")) {
		writeFileSync(filePath, gzipSync(jsonStr));
	} else {
		writeFileSync(filePath, jsonStr, "utf8");
	}
};

describe.runIf(RUN)("calibrate saved draft prospects CLI runner", () => {
	it("executes requested preview / apply / rollback operation", async () => {
		installRealStatsFetch();
		const mode = process.env.DRAFT_SAVE_MODE ?? "preview";
		const inputPath = process.env.DRAFT_SAVE_INPUT;
		const outPath = process.env.DRAFT_SAVE_OUT;
		const manifestPath = process.env.DRAFT_SAVE_MANIFEST;
		const forceManual = process.env.DRAFT_SAVE_FORCE_MANUAL === "1";
		const forceOverwrite = process.env.DRAFT_SAVE_FORCE_OVERWRITE === "1";
		const allowInPlace = process.env.DRAFT_SAVE_IN_PLACE === "1";

		if (!inputPath) {
			throw new Error("Missing DRAFT_SAVE_INPUT");
		}
		const canonicalInput = resolveCanonicalPath(inputPath);
		const leagueObj = readSaveFile(canonicalInput);

		if (mode === "preview") {
			const res = await previewLeagueObjectDraftCalibration(leagueObj, {
				forceOverwriteManual: forceManual,
				maxSampleItems: 50,
			});
			console.log(JSON.stringify(res, null, 2));
			expect(res.summary).toBeDefined();
			return;
		}

		if (mode === "apply") {
			if (!outPath) {
				throw new Error("apply mode requires DRAFT_SAVE_OUT");
			}
			const canonicalOut = assertSafeWriteTarget({
				targetPath: outPath,
				canonicalInput,
				forceOverwrite,
				allowInPlace,
				label: "--out",
			});
			const canonicalManifest = manifestPath
				? assertSafeWriteTarget({
						targetPath: manifestPath,
						canonicalInput,
						forceOverwrite,
						allowInPlace: false,
						label: "--manifest",
					})
				: undefined;
			if (canonicalManifest && canonicalManifest === canonicalOut) {
				throw new Error(
					`Refusing same-path --manifest and --out: ${canonicalManifest}`,
				);
			}

			const res = await applyLeagueObjectDraftCalibration(leagueObj, {
				forceOverwriteManual: forceManual,
			});
			writeSaveFile(canonicalOut, leagueObj);
			if (canonicalManifest && res.rollbackManifest) {
				writeFileSync(
					canonicalManifest,
					`${JSON.stringify(res.rollbackManifest, null, 2)}\n`,
					"utf8",
				);
			}
			console.log(
				JSON.stringify(
					{
						summary: res.summary,
						updatedCount: res.updatedCount,
						skippedPids: res.skippedPids,
						outPath: canonicalOut,
						manifestPath: canonicalManifest,
					},
					null,
					2,
				),
			);
			expect(res.summary).toBeDefined();
			return;
		}

		if (mode === "rollback") {
			if (!outPath) {
				throw new Error("rollback mode requires DRAFT_SAVE_OUT");
			}
			const canonicalOut = assertSafeWriteTarget({
				targetPath: outPath,
				canonicalInput,
				forceOverwrite,
				allowInPlace,
				label: "--out",
			});
			let manifest: StoredCalibrationState | undefined;
			if (manifestPath) {
				const canonicalManifest = resolveCanonicalPath(manifestPath);
				if (canonicalManifest === canonicalOut) {
					throw new Error(
						`Refusing same-path --out and --manifest on rollback: ${canonicalOut}`,
					);
				}
				manifest = JSON.parse(
					readFileSync(canonicalManifest, "utf8"),
				) as StoredCalibrationState;
			}
			const res = await rollbackLeagueObjectDraftCalibration(
				leagueObj,
				manifest,
			);
			writeSaveFile(canonicalOut, leagueObj);
			console.log(
				JSON.stringify({ ...res, outPath: canonicalOut }, null, 2),
			);
			expect(res).toBeDefined();
			return;
		}

		throw new Error(`Unsupported DRAFT_SAVE_MODE: ${mode}`);
	}, 120_000);
});
