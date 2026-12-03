// One-step replay of growth formulas on real players' actual starting ratings.
// Input: GROWTH_AUDIT_REPLAY_IN (json.gz, rows [id, age, hgt, stre, ..., reb]).
// Output: GROWTH_AUDIT_REPLAY_OUT/<formula>.csv.gz with one line per (row, replicate): id,rep,d_<skill>...
// The workflow copies the frozen pre-K Playground and Official formulas next to the production file
// (developSeason.old.basketball.ts, developSeason.official.basketball.ts) only inside the CI checkout.
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { gunzipSync, gzipSync } from "node:zlib";
import { expect, test } from "vitest";
import type { PlayerRatings } from "../../../../src/common/types.basketball.ts";

const skills = [
	"hgt",
	"stre",
	"spd",
	"jmp",
	"endu",
	"ins",
	"dnk",
	"ft",
	"fg",
	"tp",
	"oiq",
	"diq",
	"drb",
	"pss",
	"reb",
] as const;

function pairedRandom(seed: number) {
	let state = seed | 0;
	return () => {
		state = (state + 0x6d2b79f5) | 0;
		let n = Math.imul(state ^ (state >>> 15), state | 1);
		n ^= n + Math.imul(n ^ (n >>> 7), n | 61);
		return ((n ^ (n >>> 14)) >>> 0) / 4294967296;
	};
}

test.runIf(Boolean(process.env.GROWTH_AUDIT_REPLAY_OUT))(
	"replays growth formulas on real starting ratings",
	async () => {
		const out = process.env.GROWTH_AUDIT_REPLAY_OUT!;
		const reps = Number(process.env.GROWTH_AUDIT_REPLAY_REPS ?? 20);
		mkdirSync(out, { recursive: true });
		const rows = JSON.parse(
			gunzipSync(readFileSync(process.env.GROWTH_AUDIT_REPLAY_IN!)).toString(),
		) as number[][];
		expect(rows.length).toBeGreaterThan(1000);
		const formulas: [string, string, number][] = [
			["K", "src/worker/core/player/developSeason.basketball.ts", 11],
			["OLD", "src/worker/core/player/developSeason.old.basketball.ts", 12],
			[
				"OFFICIAL",
				"src/worker/core/player/developSeason.official.basketball.ts",
				13,
			],
		];
		const original = Math.random;
		const receipt: Record<string, number> = {};
		try {
			for (const [name, path, seed] of formulas) {
				const mod = await import(join(process.cwd(), path));
				const developSeason = mod.default as (
					r: PlayerRatings,
					age: number,
					coachingLevel: number,
				) => void;
				Math.random = pairedRandom(seed);
				const lines = [
					["id", "rep", ...skills.map((s) => `d_${s}`)].join(","),
				];
				for (const row of rows) {
					const [id, age, ...vals] = row;
					for (let rep = 0; rep < reps; rep++) {
						const r = Object.fromEntries(
							skills.map((key, i) => [key, vals[i]]),
						) as unknown as PlayerRatings;
						developSeason(r, age!, 34);
						lines.push(
							[
								id,
								rep,
								...skills.map((key, i) => (r[key] as number) - vals[i]!),
							].join(","),
						);
					}
				}
				writeFileSync(
					join(out, `${name}.csv.gz`),
					gzipSync(lines.join("\n") + "\n"),
					{ flag: "wx" },
				);
				receipt[name] = lines.length - 1;
			}
		} finally {
			Math.random = original;
		}
		writeFileSync(join(out, "receipt.json"), JSON.stringify(receipt));
	},
	3_600_000,
);
