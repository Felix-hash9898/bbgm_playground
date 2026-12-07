import assert from "node:assert/strict";
import test from "node:test";
import * as v1 from "./independentGrowth.ts";
import { createGrowthState, developRatings, ratingKeys } from "./independentGrowthV2.ts";

const ratingsAt = level => Object.fromEntries(ratingKeys.map(key => [key, level]));
const basicState = { seed: 613319, heightGrowthPoints: 1, fraction: {} };
const precise = (result, k) => result.ratings[k] + result.state.fraction[k];

test("player condition and defensive preparation improve sooner", () => {
	const before = ratingsAt(48);
	const first = v1.developRatings(before, 21, basicState);
	const next = developRatings(before, 21, basicState);
	assert.ok(precise(next, "endu") > precise(first, "endu"));
	assert.ok(precise(next, "diq") > precise(first, "diq"));
	assert.equal(next.ratings.hgt, before.hgt);
});

test("later mobility retreats faster while a passer retains his technique", () => {
	const before = { ...ratingsAt(60), pss: 76 };
	const first = v1.developRatings(before, 33, basicState);
	const next = developRatings(before, 33, basicState);
	assert.ok(precise(next, "spd") < precise(first, "spd"));
	assert.ok(precise(next, "endu") < precise(first, "endu"));
	assert.ok(precise(next, "dnk") < precise(first, "dnk"));
	assert.equal(precise(next, "pss"), precise(first, "pss"));
});

test("free throw changes accumulate gradually in either direction on the same initial player", () => {
	const saved = ratingsAt(64);
	const run = points => {
		let ratings = saved;
		let state = { ...basicState, lateFreeThrows: { startAge: 32, duration: 4, points } };
		const annual = [];
		for (const age of [33, 34, 35, 36, 37]) {
			({ ratings, state } = developRatings(ratings, age, state));
			annual.push(ratings.ft);
		}
		return { ratings, annual };
	};
	const plus = run(14);
	const minus = run(-14);
	assert.ok(plus.annual[0] - minus.annual[0] <= 6);
	assert.ok(plus.ratings.ft - minus.ratings.ft >= 20);
	assert.equal(plus.ratings.tp, minus.ratings.tp);
});

test("forecast inputs are untouched, and ability limits and the saved state survive round trips", () => {
	for (const value of [0, 48, 100]) {
		const start = ratingsAt(value);
		for (const age of [19, 25, 31, 42]) {
			const state = createGrowthState(start, 21228);
			const first = developRatings(start, age, state);
			const replay = developRatings(start, age, JSON.parse(JSON.stringify(state)));
			assert.deepEqual(first.ratings, replay.ratings);
			assert.ok(Object.values(first.ratings).every(n => Number.isInteger(n) && n >= 0 && n <= 100));
			assert.ok(Object.values(start).every(n => n === value));
		}
	}
});
