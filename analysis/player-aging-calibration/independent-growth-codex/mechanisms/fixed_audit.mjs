/** Paired C4 ablations. The only generated modules live in the runner's temporary directory. */
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { gzipSync } from "node:zlib";
import ovr from "../../../../src/worker/core/player/ovr.basketball.ts";
import * as c4 from "../next/entryGrowth.ts";

const output = process.env.GROWTH_AUDIT_OUT;
assert.ok(output && process.env.GITHUB_ACTIONS === "true", "Fixed multiyear runs use the cloud workflow.");
const dir = mkdtempSync(join(tmpdir(), "c4-audit-"));
const files = ["continuousGrowth.ts", "adaptiveGrowth.ts", "roleGrowth.ts", "entryGrowth.ts"];
const originals = Object.fromEntries(files.map(file => [file, readFileSync(new URL("../next/" + file, import.meta.url), "utf8")]));
const replacements = {
	"c1 entry practice": [files[0], "professionalPractice(ratings, c, ageInYear, yearsPro)", "{}"],
	"c2 entry conversion": [files[1], 'ablation === "no-entry-conversion" ? 0', "true ? 0"],
	"c3 newcomer fit": [files[2], "newcomerFit(ratings, age, yearsPro, next.state.practiceResponse ?? 0)", "{}"],
	"c4 entry practice": [files[3], "entryPractice(ratings, age - yearsPro, next.state.practiceResponse ?? 0, coaching)", "{} as CompletedPractice"],
	"c3 scoring work": [files[2], "scoringWork(ratings, age, scoringResponse)", "{}"],
	"c3 scoring symmetry": [files[2], "clamp(rating / 40, 0, 1)", "clamp((100 - rating) / 55, 0, 1.2)"],
	"c3 scoring gains": [files[2], "const added = work[key] ?? 0;", "const added = Math.max(0, work[key] ?? 0);"],
	"half scoring gains": [files[2], "const added = work[key] ?? 0;", "const added = 0.5 * Math.max(0, work[key] ?? 0);"],
	"longer scoring window": [files[2], "sigmoid((27.2 - age) / 1.45)", "sigmoid((30.0 - age) / 2.1)"],
	"c1 scoring drift": [files[0], "const drift = clamp(pressure, -7, 8);", 'const drift = (["ins", "dnk", "drb", "fg", "tp"].includes(key)) ? 0 : clamp(pressure, -7, 8);'],
	"c1 level noise": [files[0], "const techNoise = noise - (state.levelError[key] ?? 0);", "const techNoise = 0;"],
	"c2 signed practice": [files[1], "(learned * youth + conversion)", "conversion"],
	"c3 creation loss": [files[2], "loseCreation(ratings, age, state, next)", "{}"],
	"c1 veteran transfer": [files[0], "veteranTransfer(ratings, c);", "{};"],
	"c2 recovery": [files[1], "Math.max(0, current - developed) * .38 * veteran * recovery", "0"],
};
const entryFactors = ["c1 entry practice", "c2 entry conversion", "c3 newcomer fit", "c4 entry practice"];
const selective = JSON.parse(readFileSync(new URL("./selective-scoring.json", import.meta.url), "utf8")).edits;
for (const [index, [before, after]] of selective.entries()) {
	replacements["selective " + index] = [files[2], before, after];
}
const selections = {
	C4: [],
	NO_SCORING: ["c3 scoring work"],
	SYMMETRIC_SCORING: ["c3 scoring symmetry"],
	SCORING_GAINS: ["c3 scoring gains"],
	SCORING_HALF_GAINS: ["half scoring gains"],
	SELECTIVE_GAIN: selective.map((_, index) => "selective " + index),
	SCORING_GAINS_EXTENDED: ["c3 scoring gains", "longer scoring window"],
	NO_SCORING_DRIFT: ["c1 scoring drift"],
	NO_LEVEL_NOISE: ["c1 level noise"],
	NO_SIGNED_PRACTICE: ["c2 signed practice"],
	NO_SCORING_OR_DRIFT: ["c3 scoring work", "c1 scoring drift"],
	NO_CREATION_LOSS: ["c3 creation loss"],
	NO_VETERAN_TRANSFER: ["c1 veteran transfer"],
	NO_RECOVERY: ["c2 recovery"],
	NO_RECOVERY_OR_CREATION_LOSS: ["c2 recovery", "c3 creation loss"],
};
for (let mask = 1; mask < 16; mask++) {
	selections["ENTRY_OFF_" + mask] = entryFactors.filter((_, i) => mask & (1 << i));
}

async function load(name, changes) {
	const sources = { ...originals };
	for (const factor of changes) {
		const [file, before, after] = replacements[factor];
		assert.equal(sources[file].split(before).length, 2, factor);
		sources[file] = sources[file].replace(before, after);
	}
	const folder = join(dir, name);
	mkdirSync(folder);
	for (const [file, source] of Object.entries(sources)) {
		writeFileSync(join(folder, file), source);
	}
	return import(pathToFileURL(join(folder, files.at(-1))).href);
}

const profileSources = ["../next/fixed_profiles.json", "../next/entry_profiles.json", "./mature_profiles.json"];
const profileContents = profileSources.map(file => readFileSync(new URL(file, import.meta.url), "utf8"));
const profiles = profileContents.flatMap(contents => JSON.parse(contents));
const replicates = 48;
const youngControls = ["NO_SCORING", "SYMMETRIC_SCORING", "SCORING_GAINS", "SCORING_HALF_GAINS", "SCORING_GAINS_EXTENDED", "SELECTIVE_GAIN", "NO_SCORING_DRIFT", "NO_LEVEL_NOISE", "NO_SIGNED_PRACTICE", "NO_SCORING_OR_DRIFT"];
const oldControls = ["NO_CREATION_LOSS", "NO_VETERAN_TRANSFER", "NO_RECOVERY", "NO_RECOVERY_OR_CREATION_LOSS", "NO_LEVEL_NOISE"];

function ratingsOnly(result) {
	return c4.ratingKeys.map(k => result.ratings[k]);
}

function precise(result) {
	return c4.ratingKeys.map(k => result.ratings[k] + (result.state.fraction[k] ?? 0));
}

const records = [];
const oneStep = [];
try {
	const models = Object.fromEntries(await Promise.all(Object.entries(selections).map(async ([name, changes]) => [name, await load(name, changes)])));
	for (const profile of profiles) {
		assert.deepEqual(Object.keys(profile.ratings), [...c4.ratingKeys]);
		const finalAge = Math.min(43, Math.max(32, profile.startAge + 9));
		const entryProfile = profile.yearsPro === 0;
		const selected = new Set(["C4", ...(profile.startAge <= 29 ? youngControls : []), ...oldControls]);
		if (entryProfile) {
			for (const name of Object.keys(selections).filter(k => k.startsWith("ENTRY_OFF_"))) {
				selected.add(name);
			}
		}
		for (let replicate = 0; replicate < replicates; replicate++) {
			// The frozen C4 probe used this same seed recipe.
			const seed = createHash("sha256").update(["career", profile.id, replicate].join("/")).digest().readUInt32LE();
			const initial = { ratings: profile.ratings, state: c4.createGrowthState(seed) };
			const outcomes = new Map([...selected].map(name => [name, initial]));
			for (let age = profile.startAge + 1; age <= finalAge; age++) {
				const pro = profile.yearsPro + age - profile.startAge;
				const c4Before = outcomes.get("C4");
				const forecast = (model, before) => model.developRatings(before.ratings, age, before.state, 0, pro);
				const control = forecast(c4, c4Before);
				assert.deepEqual(forecast(models.C4, c4Before), control);
				for (const name of selected) {
					const model = models[name];
					if (name.startsWith("ENTRY_OFF_") && pro > 6) {
						continue;
					}
					if (youngControls.includes(name) && name !== "NO_LEVEL_NOISE" && age > 32) {
						continue;
					}
					const result = name === "C4" ? control : forecast(model, outcomes.get(name));
					assert.ok(ratingsOnly(result).every(n => Number.isInteger(n) && n >= 0 && n <= 100));
					outcomes.set(name, result);
					const key = [profile.id, replicate, age, pro, name];
					records.push([...key, ovr(result.ratings), ...ratingsOnly(result)]);
					const step = name === "C4" ? control : forecast(model, c4Before);
					oneStep.push([...key, ...precise(c4Before), ...precise(step)]);
				}
			}
		}
	}
} finally {
	rmSync(dir, { recursive: true, force: true });
}

mkdirSync(output, { recursive: true });
const axes = [...c4.ratingKeys];
const id = ["profile", "replicate", "age", "pro", "arm"];
for (const [file, rows] of [["paths", records], ["one_step", oneStep]]) {
	const header = file === "paths" ? [...id, "ovr", ...axes] : [...id, ...axes.map(k => "pre_" + k), ...axes.map(k => "post_" + k)];
	writeFileSync(join(output, file + ".csv.gz"), gzipSync(header.join(",") + "\n" + rows.map(row => row.join(",")).join("\n") + "\n"));
}
writeFileSync(join(output, "design.json"), JSON.stringify({
	replicates, entryFactors, selections, selectiveSha256: createHash("sha256").update(readFileSync(new URL("./selective-scoring.json", import.meta.url))).digest("hex"), profileSources, profiles: profiles.length, records: records.length, oneStep: oneStep.length,
	sha256: Object.fromEntries([...Object.entries(originals), ...profileSources.map((name, i) => [name, profileContents[i]])]
		.map(([name, text]) => [name, createHash("sha256").update(text).digest("hex")])),
}, null, 2) + "\n");
