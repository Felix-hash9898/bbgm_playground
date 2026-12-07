import assert from "node:assert/strict";
import test from "node:test";
import { createGrowthState, developRatings, ratingKeys } from "./independentGrowth.ts";

function uniformRatings(level) {
	return Object.fromEntries(ratingKeys.map(key => [key, level]));
}

function plainState(seed) {
	return {
		seed,
		heightGrowthPoints: 1,
		fraction: {},
	};
}

test("all 15 ratings stay integer, finite, and in range at the boundaries", () => {
	assert.equal(ratingKeys.length, 15);
	for (const level of [0, 50, 100]) {
		for (const age of [19, 27, 44]) {
			const raw = uniformRatings(level);
			const state = createGrowthState(raw, 28001);
			const out = developRatings(raw, age, state);
			for (const key of ratingKeys) {
				assert.ok(Number.isInteger(out.ratings[key]));
				assert.ok(out.ratings[key] >= 0 && out.ratings[key] <= 100);
				assert.equal(raw[key], level);
			}
		}
	}
});

test("inherited technique persists across a save round trip", () => {
	const before = uniformRatings(52);
	const first = developRatings(before, 22, createGrowthState(before, 10743));
	const saved = JSON.parse(JSON.stringify(first));
	const fromSave = developRatings(saved.ratings, 23, saved.state);
	const fromMemory = developRatings(first.ratings, 23, first.state);
	assert.equal(JSON.stringify(fromSave), JSON.stringify(fromMemory));
	assert.deepEqual(new Set(Object.keys(fromSave.state.fraction)), new Set(ratingKeys.slice(1)));
});

test("a shooting project spreads the gain across seasons and leaves it in the rating", () => {
	const before = uniformRatings(51);
	let plan = { ...plainState(311), earlyProgram: { name: "spacing", startAge: 25, duration: 3, points: 14 } };
	let comparison = plainState(311);
	let withProgram = before;
	let withoutProgram = before;
	const gap = [];
	for (const age of [26, 27, 28, 29]) {
		({ ratings: withProgram, state: plan } = developRatings(withProgram, age, plan));
		({ ratings: withoutProgram, state: comparison } = developRatings(withoutProgram, age, comparison));
		gap.push(withProgram.tp - withoutProgram.tp);
	}
	assert.ok(gap[0] >= 2 && gap[0] <= 5);
	assert.ok(gap[1] > gap[0] && gap[2] > gap[1] && gap[3] >= 10);
	assert.ok(withProgram.tp - withoutProgram.tp > withProgram.fg - withoutProgram.fg);
	assert.equal(withProgram.spd, withoutProgram.spd);
});

test("existing physical losses are carried forward through Growth", () => {
	const healthy = uniformRatings(60);
	const dropped = { ...healthy, spd: 49, jmp: 51 };
	const state = plainState(5711);
	const first = developRatings(healthy, 33, state);
	const second = developRatings(dropped, 33, state);
	assert.ok(first.ratings.spd - second.ratings.spd >= 10);
	assert.ok(first.ratings.jmp - second.ratings.jmp >= 8);
	assert.equal(first.ratings.ft, second.ratings.ft);
});

test("a physical transition is gradual and leaves a veteran's shooting intact", () => {
	const before = uniformRatings(73);
	const state = plainState(460);
	const early = developRatings(before, 28, state);
	const later = developRatings(before, 39, state);
	assert.ok(later.ratings.spd < early.ratings.spd);
	assert.ok(later.ratings.spd < later.ratings.ft);
	assert.ok(Math.abs(later.ratings.ft - before.ft) <= 3);
});

test("coaching nudges development without changing adult stature", () => {
	const before = uniformRatings(46);
	const state = plainState(799);
	const low = developRatings(before, 20, state, -0.12);
	const high = developRatings(before, 20, state, 0.12);
	const underlying = (result, key) => result.ratings[key] + result.state.fraction[key];
	assert.ok(underlying(high, "oiq") > underlying(low, "oiq"));
	assert.ok(underlying(high, "stre") > underlying(low, "stre"));
	assert.equal(high.ratings.hgt, low.ratings.hgt);
	const growth = { ...state, heightGrowthAge: 19, heightGrowthPoints: 3 };
	assert.equal(developRatings(before, 19, growth).ratings.hgt, 49);
	assert.equal(developRatings(before, 29, growth).ratings.hgt, 46);
});
