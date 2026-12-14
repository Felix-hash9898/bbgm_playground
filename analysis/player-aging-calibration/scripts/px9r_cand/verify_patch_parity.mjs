/**
 * Bit-for-bit parity check verifying that the refactored clean TS implementation in
 * src/worker/core/player/developSeasonPX9r.basketball.ts matches Batch 6's
 * patch_cand.mjs (V3_gold2_sigW) AND that developPXBaseline matches original HEAD PX9r.
 */
import { execFileSync } from "node:child_process";
import { readFileSync, unlinkSync, writeFileSync } from "node:fs";
import { join } from "node:path";

const repo = "/tmp/bbgm-px9r-cand-20261213";
const pDir = join(repo, "src/worker/core/player");
const origFile = join(pDir, "developSeasonPX9r.basketball.ts");
const baseRef = join(pDir, ".parity_base_ref.ts");
const batch6Ref = join(pDir, ".parity_batch6_ref.ts");
const testFile = join(pDir, ".parity_check.test.ts");

const cleanBackup = readFileSync(origFile, "utf8");
try {
	const headSrc = execFileSync("git", ["show", "HEAD:src/worker/core/player/developSeasonPX9r.basketball.ts"], {
		cwd: repo,
		env: { ...process.env, DEVELOPER_DIR: "/Library/Developer/CommandLineTools" },
		encoding: "utf8",
	});
	writeFileSync(baseRef, headSrc);

	// Temporarily generate exact Batch 6 patched file using patch_cand.mjs
	writeFileSync(origFile, headSrc);
	execFileSync("node", ["analysis/player-aging-calibration/cloud/px9r_cand/patch_cand.mjs", "V3_gold2_sigW"], {
		cwd: repo,
		stdio: "inherit",
	});
	const patchedSrc = readFileSync(origFile, "utf8");
	writeFileSync(batch6Ref, patchedSrc);
	// Restore clean integrated implementation
	writeFileSync(origFile, cleanBackup);

	writeFileSync(
		testFile,
		`import "fake-indexeddb/auto";
import { afterEach, expect, test, vi } from "vitest";
import { RATINGS } from "../../../common/index.ts";
import { resetG } from "../../../test/helpers.ts";
import { player } from "../index.ts";
import { helpers } from "../../util/index.ts";
import developPX, { developPXBaseline } from "./developSeasonPX9r.basketball.ts";
import batch6Ref from "./.parity_batch6_ref.ts";
import baseRef from "./.parity_base_ref.ts";

const seedRandom = (seed: number) => {
	let a = seed >>> 0;
	vi.spyOn(Math, "random").mockImplementation(() => {
		a = (a + 0x6d2b79f5) >>> 0;
		let t = a;
		t = Math.imul(t ^ (t >>> 15), t | 1);
		t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
		return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
	});
};

afterEach(() => vi.restoreAllMocks());

test("bit-for-bit parity with Batch 6 V3_gold2_sigW and HEAD PX9r baseline (1000 random draws)", () => {
	resetG();
	const ages = [19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32, 34, 36, 38, 40, 42, 44];
	const coachLevels = [-1, 0, 1, 2];
	for (let i = 0; i < 1000; i++) {
		const age = ages[i % ages.length]!;
		const cl = coachLevels[i % coachLevels.length]!;
		const gen = player.generate(0, 22, 2004, true, cl).ratings[0]!;
		// Vary OVR across 35..80 to stress ovrRelief sigmoid and edge floors
		const shift = ((i * 7) % 40) - 18;
		for (const k of RATINGS) {
			(gen as any)[k] = Math.max(0, Math.min(100, (gen as any)[k] + shift));
		}

		const a1 = helpers.deepCopy(gen);
		const a2 = helpers.deepCopy(gen);
		seedRandom(10000 + i);
		developPX(a1 as any, age, cl);
		vi.restoreAllMocks();
		seedRandom(10000 + i);
		batch6Ref(a2 as any, age, cl);
		vi.restoreAllMocks();
		for (const k of RATINGS) {
			if ((a1 as any)[k] !== (a2 as any)[k]) {
				throw new Error(\`SigW mismatch i=\${i} age=\${age} key=\${k}: \${(a1 as any)[k]} vs \${(a2 as any)[k]}\`);
			}
		}

		const b1 = helpers.deepCopy(gen);
		const b2 = helpers.deepCopy(gen);
		seedRandom(20000 + i);
		developPXBaseline(b1 as any, age, cl);
		vi.restoreAllMocks();
		seedRandom(20000 + i);
		baseRef(b2 as any, age, cl);
		vi.restoreAllMocks();
		for (const k of RATINGS) {
			if ((b1 as any)[k] !== (b2 as any)[k]) {
				throw new Error(\`Baseline mismatch i=\${i} age=\${age} key=\${k}: \${(b1 as any)[k]} vs \${(b2 as any)[k]}\`);
			}
		}
	}
	expect(true).toBe(true);
});
`,
	);

	execFileSync(
		"node",
		[
			"node_modules/vitest/vitest.mjs",
			"run",
			"--project",
			"basketball",
			"--maxWorkers=1",
			"--no-file-parallelism",
			"src/worker/core/player/.parity_check.test.ts",
		],
		{ cwd: repo, stdio: "inherit" },
	);
	console.log("PARITY CHECK PASSED: 1000/1000 exact bit-for-bit match for V3_gold2_sigW and PX9r baseline.");
} finally {
	writeFileSync(origFile, cleanBackup);
	for (const f of [baseRef, batch6Ref, testFile]) {
		try {
			unlinkSync(f);
		} catch {}
	}
}
