/** Repeated careers from fixed inputs. Run in the research workflow. */
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { gzipSync } from "node:zlib";
import ovr from "../../../../src/worker/core/player/ovr.basketball.ts";
import * as v5 from "../independentGrowthV5.ts";
import * as continuous from "./continuousGrowth.ts";
import * as adaptive from "./adaptiveGrowth.ts";
import * as role from "./roleGrowth.ts";
import * as entry from "./entryGrowth.ts";
import * as mature from "./matureGrowth.ts";

const output = process.env.GROWTH_FIXED_OUT;
if (!output || process.env.GITHUB_ACTIONS !== "true") {
	throw new Error("Run the fixed multi-season experiment in the isolated cloud workflow.");
}
const variant = process.env.GROWTH_FIXED_VARIANT ?? "continuous";
const sources = variant === "entry" || variant === "mature"
	? ["fixed_profiles.json", "entry_profiles.json"]
	: ["fixed_profiles.json"];
const inputs = sources.map(file => readFileSync(new URL(file, import.meta.url), "utf8"));
const profiles = inputs.flatMap(contents => JSON.parse(contents));
const replications = 48;
const draws = 20;
const continuousArms = [
	{ name: "CODEX_V5", model: v5 },
	{ name: "CONTINUOUS", model: continuous },
	{ name: "NO_MEMORY", model: continuous, ablation: "memoryless" },
	{ name: "FIXED_COVARIANCE", model: continuous, ablation: "constant-covariance" },
	{ name: "NO_VETERAN_TRANSFER", model: continuous, ablation: "no-veteran-transfer" },
];
const common = [...continuousArms.slice(0, 2), { name: "ADAPTIVE", model: adaptive }];
const experiments = {
	continuous: continuousArms,
	adaptive: [
		...common,
		{ name: "UNIFORM_PRACTICE", model: adaptive, ablation: "uniform-practice" },
		{ name: "NO_ENTRY_CONVERSION", model: adaptive, ablation: "no-entry-conversion" },
		{ name: "UNIFORM_RECOVERY", model: adaptive, ablation: "uniform-recovery" },
	],
	role: [
		...common,
		{ name: "ROLE", model: role },
		{ name: "NO_SCORING_RESPONSE", model: role, ablation: "no-scoring-response" },
		{ name: "NO_NEWCOMER_FIT", model: role, ablation: "no-newcomer-fit" },
		{ name: "NO_LATE_ROLE_SHIFT", model: role, ablation: "no-late-role-shift" },
	],
	entry: [
		{ name: "CODEX_V5", model: v5 },
		{ name: "ROLE", model: role },
		{ name: "ENTRY", model: entry },
	],
	mature: [
		{ name: "CODEX_V5", model: v5 },
		{ name: "ENTRY", model: entry },
		{ name: "MATURE", model: mature },
	],
};
const candidates = experiments[variant];
assert.ok(candidates, "Unknown fixed experimental design");

const stableSeed = (...context) => createHash("sha256").update(context.join("/")).digest().readUInt32LE();
const initialState = (model, ratings, seed) => model === v5 ? model.createGrowthState(ratings, seed) : model.createGrowthState(seed);
const grade = (ratings) => ovr(ratings);
const careers = [];
const forecasts = [];

function forecast(model, observed, profile, age, replicate, useHistory) {
	const maxima = [];
	for (let draw = 0; draw < draws; draw++) {
		const seed = stableSeed("projection", profile.id, age, replicate, draw);
		let ratings = observed.ratings;
		let state = model !== v5 && useHistory
			? model.forkGrowthState(seed, observed.state)
			: initialState(model, ratings, seed);
		let peak = grade(ratings);
		for (let year = age + 1; year <= 29; year++) {
			const yearsPro = profile.yearsPro + year - profile.startAge;
			({ ratings, state } = model.developRatings(ratings, year, state, 0, yearsPro));
			peak = Math.max(peak, grade(ratings));
		}
		maxima.push(peak);
	}
	maxima.sort((a, b) => a - b);
	return maxima[Math.floor(.75 * draws)];
}

for (const profile of profiles) {
	assert.deepEqual(Object.keys(profile.ratings), [...continuous.ratingKeys]);
	const lastAge = Math.min(43, Math.max(31, profile.startAge + 10));
	for (let replicate = 0; replicate < replications; replicate++) {
		const seed = stableSeed("career", profile.id, replicate);
		for (const { name, model, ablation } of candidates) {
			const history = new Map();
			let ratings = profile.ratings;
			let state = initialState(model, ratings, seed);
			for (let age = profile.startAge; age <= lastAge; age++) {
				if (age > profile.startAge) {
					const yearsPro = profile.yearsPro + age - profile.startAge;
					({ ratings, state } = model.developRatings(ratings, age, state, 0, yearsPro, ablation));
				}
				const rating = grade(ratings);
				careers.push({ arm: name, profile: profile.id, replicate, age, ovr: rating, ...ratings });
				history.set(age, { ratings, state, ovr: rating });
			}
			if (ablation) {
				continue;
			}
			for (const [age, observed] of history) {
				if (age > 27 || age < profile.startAge + 2) {
					continue;
				}
				const actual = Math.max(...Array.from(history).filter(([n]) => n >= age && n <= 29).map(([, p]) => p.ovr));
				const modes = model === v5 ? [false] : [false, true];
				for (const useHistory of modes) {
					forecasts.push({
						arm: name, profile: profile.id, replicate, age, useHistory,
						ovr: observed.ovr, recentGain: observed.ovr - history.get(age - 2).ovr,
						actual, pot: forecast(model, observed, profile, age, replicate, useHistory),
					});
				}
			}
		}
	}
}

assert.equal(new Set(careers.map(row => row.arm)).size, candidates.length);
assert.ok(careers.every(row => continuous.ratingKeys.every(key => Number.isInteger(row[key]) && row[key] >= 0 && row[key] <= 100)));
mkdirSync(output, { recursive: true });
for (const [name, data] of [["fixed_paths", careers], ["fixed_forecasts", forecasts]]) {
	writeFileSync(join(output, name + ".jsonl.gz"), gzipSync(data.map(row => JSON.stringify(row)).join("\n") + "\n"));
}
writeFileSync(join(output, "design.json"), JSON.stringify({
	replications, draws, profiles: profiles.length, arms: candidates.map(candidate => candidate.name),
	careers: careers.length, forecasts: forecasts.length,
	profileSources: sources,
	profilesSha256: createHash("sha256").update(inputs.join("")).digest("hex"),
}, null, 2) + "\n");
