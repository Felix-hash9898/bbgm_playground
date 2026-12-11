#!/usr/bin/env node
/**
 * Safe CLI wrapper for batch-calibrating existing BBGM saves (.json or .json.gz).
 * Protects real_saves/ (including symlinked/relative targets), blocks same-path overwrites,
 * and refuses to overwrite existing --out / --manifest destinations by default.
 *
 * Examples:
 *   node tools/calibrate-draft-save.mjs --mode preview --input real_saves/BBGM_League_7_2018_preseason.json.gz
 *   node tools/calibrate-draft-save.mjs --mode apply --input /tmp/copy.json.gz --out /tmp/copy.calibrated.json.gz --manifest /tmp/copy.rollback.json
 *   node tools/calibrate-draft-save.mjs --mode rollback --input /tmp/copy.calibrated.json.gz --out /tmp/copy.restored.json.gz
 */
import { spawnSync } from "node:child_process";
import { existsSync, lstatSync, realpathSync } from "node:fs";
import path from "node:path";

/**
 * Resolve a target path through any symlinks, even if the leaf file does not exist yet
 * (by resolving the deepest existing ancestor via realpathSync and appending remaining segments).
 */
const resolveCanonicalPath = (targetPath) => {
	const abs = path.resolve(process.cwd(), targetPath);
	if (existsSync(abs)) {
		return realpathSync(abs);
	}
	try {
		// Detect dangling symlink whose parent exists
		const lstat = lstatSync(abs);
		if (lstat.isSymbolicLink()) {
			const parentReal = realpathSync(path.dirname(abs));
			return path.join(parentReal, path.basename(abs));
		}
	} catch {}

	const missingSegments = [];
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

const isInsideProtectedRealSaves = (canonicalPath) => {
	const repoRealSaves = path.resolve(process.cwd(), "real_saves");
	const protectedDirs = [repoRealSaves];
	if (existsSync(repoRealSaves)) {
		protectedDirs.push(realpathSync(repoRealSaves));
	}
	for (const dir of protectedDirs) {
		if (
			canonicalPath === dir ||
			canonicalPath.startsWith(`${dir}${path.sep}`)
		) {
			return true;
		}
	}
	return canonicalPath.split(path.sep).includes("real_saves");
};

const args = process.argv.slice(2);
const opts = {};
for (let i = 0; i < args.length; i++) {
	const arg = args[i];
	if (arg === "--in-place" || arg === "--force-manual" || arg === "--force") {
		opts[arg.slice(2)] = true;
	} else if (arg.startsWith("--") && i + 1 < args.length) {
		opts[arg.slice(2)] = args[i + 1];
		i += 1;
	}
}

const mode = opts.mode ?? "preview";
const input = opts.input;
if (!input) {
	console.error(
		"Usage: node tools/calibrate-draft-save.mjs --mode preview|apply|rollback --input <save.json[.gz]> [--out <out.json[.gz]>] [--manifest <rollback.json>] [--force-manual] [--force]",
	);
	process.exit(1);
}

const canonicalInput = resolveCanonicalPath(input);
let out = opts.out;
if (mode === "apply" || mode === "rollback") {
	if (!out) {
		if (opts["in-place"]) {
			out = input;
		} else {
			console.error(
				`Mode "${mode}" requires --out <path> (copy-safe default).`,
			);
			process.exit(1);
		}
	}

	const canonicalOut = resolveCanonicalPath(out);
	if (isInsideProtectedRealSaves(canonicalOut)) {
		console.error(
			`Refusing to write output inside real_saves/: ${out} -> ${canonicalOut}`,
		);
		process.exit(1);
	}
	if (canonicalOut === canonicalInput && !opts["in-place"]) {
		console.error(
			`Refusing same-path overwrite for --out (${out} resolves to same target as --input). Pass a distinct --out path or explicit --in-place on a copy.`,
		);
		process.exit(1);
	}
	if (
		(existsSync(out) || existsSync(canonicalOut)) &&
		!opts.force &&
		!(opts["in-place"] && canonicalOut === canonicalInput)
	) {
		console.error(
			`Refusing to overwrite existing output file without --force: ${out}`,
		);
		process.exit(1);
	}

	if (opts.manifest && mode === "apply") {
		const canonicalManifest = resolveCanonicalPath(opts.manifest);
		if (isInsideProtectedRealSaves(canonicalManifest)) {
			console.error(
				`Refusing to write manifest inside real_saves/: ${opts.manifest} -> ${canonicalManifest}`,
			);
			process.exit(1);
		}
		if (
			canonicalManifest === canonicalInput ||
			canonicalManifest === canonicalOut
		) {
			console.error(
				`Refusing same-path manifest target: ${opts.manifest} resolves identically to --input or --out.`,
			);
			process.exit(1);
		}
		if (
			(existsSync(opts.manifest) || existsSync(canonicalManifest)) &&
			!opts.force
		) {
			console.error(
				`Refusing to overwrite existing manifest file without --force: ${opts.manifest}`,
			);
			process.exit(1);
		}
	} else if (opts.manifest && mode === "rollback") {
		const canonicalManifest = resolveCanonicalPath(opts.manifest);
		if (canonicalOut === canonicalManifest) {
			console.error(
				`Refusing same-path --out and --manifest on rollback: ${opts.out}`,
			);
			process.exit(1);
		}
	}
}

const env = {
	...process.env,
	DRAFT_SAVE_CLI: "1",
	DRAFT_SAVE_MODE: mode,
	DRAFT_SAVE_INPUT: input,
	...(out ? { DRAFT_SAVE_OUT: out } : {}),
	...(opts.manifest ? { DRAFT_SAVE_MANIFEST: opts.manifest } : {}),
	...(opts["force-manual"] ? { DRAFT_SAVE_FORCE_MANUAL: "1" } : {}),
	...(opts.force ? { DRAFT_SAVE_FORCE_OVERWRITE: "1" } : {}),
	...(opts["in-place"] ? { DRAFT_SAVE_IN_PLACE: "1" } : {}),
};

const result = spawnSync(
	"npx",
	[
		"vitest",
		"run",
		"analysis/draft-class-calibration/scripts/save_calibration_cli.test.ts",
		"--project",
		"basketball",
		"--maxWorkers=1",
		"--no-file-parallelism",
	],
	{ env, stdio: "inherit" },
);

process.exit(result.status ?? 1);
