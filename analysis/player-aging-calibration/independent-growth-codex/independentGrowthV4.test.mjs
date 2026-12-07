import assert from "node:assert/strict";
import test from "node:test";
import * as v3 from "./independentGrowthV3.ts";
import { createGrowthState, developRatings, ratingKeys } from "./independentGrowthV4.ts";

const ratingsAt = level => Object.fromEntries(ratingKeys.map(key => [key, level]));

test("strong and weak scoring paths can diverge early without a birthday jump", () => {
	const r = { ...ratingsAt(53), hgt: 39 };
	const rise = createGrowthState(r, 3).creationChange;
	const fall = createGrowthState(r, 7).creationChange;
	assert.ok(rise.points > 0 && fall.points < 0);
	assert.ok(rise.startAge + rise.duration < 30);
	const follow = creationChange => {
		let ratings = r;
		let state = { seed: 617846, heightGrowthPoints: 1, fraction: {}, creationChange };
		for (let age = 20; age <= 29; age += 1) {
			const next = developRatings(ratings, age, state);
			assert.ok(Math.abs(next.ratings.drb - ratings.drb) <= 10);
			({ ratings, state } = next);
		}
		return ratings;
	};
	const risen = follow(rise);
	const fallen = follow(fall);
	assert.ok(risen.drb - fallen.drb >= 35);
	assert.ok(risen.fg - fallen.fg >= 35);
	assert.equal(risen.endu, fallen.endu);
	assert.equal(risen.diq, fallen.diq);
});

test("a veteran with transferable touch can develop usable range while slowing down", () => {
	const base = { ...ratingsAt(60), tp: 31, ft: 73 };
	let state = { seed: 517987, lateProgramStart: 29.5, heightGrowthPoints: 1, fraction: {} };
	let ratings = base;
	for (let age = 30; age <= 35; age += 1) {
		const prior = ratings;
		({ ratings, state } = developRatings(ratings, age, state));
		assert.ok(ratings.tp - prior.tp <= 10);
	}
	assert.equal(state.lateProgram.name, "spacing");
	assert.ok(ratings.tp >= 51 && ratings.spd <= base.spd - 7);
	assert.ok(Math.abs(ratings.ft - base.ft) <= 7);
});

test("established shooters and veterans without a new program preserve the v3 trajectory", () => {
	const r = { ...ratingsAt(60), tp: 72 };
	const begins = { seed: 517987, lateProgramStart: 29.5, heightGrowthPoints: 1, fraction: {} };
	assert.deepEqual(developRatings(r, 31, begins), v3.developRatings(r, 31, begins));
	const existing = { ...begins, lateProgramStart: undefined };
	assert.deepEqual(developRatings(r, 37, existing), v3.developRatings(r, 37, existing));
});

test("professional readiness, stored fractional ratings, and bounds remain usable", () => {
	const r = ratingsAt(40);
	const state = createGrowthState(r, 221127);
	const first = developRatings(r, 21, state, 0, 1);
	const later = developRatings(r, 21, state, 0, 5);
	assert.ok(first.ratings.endu > later.ratings.endu);
	const reloaded = JSON.parse(JSON.stringify(first.state));
	const continued = developRatings(first.ratings, 22, first.state, 0, 2);
	const resumed = developRatings(first.ratings, 22, reloaded, 0, 2);
	assert.deepEqual(resumed.ratings, continued.ratings);
	assert.deepEqual(resumed.state.fraction, continued.state.fraction);
	for (const initial of [0, 100]) {
		const extreme = developRatings(ratingsAt(initial), 44, state, 0.1);
		assert.equal(Object.keys(extreme.ratings).length, 15);
		assert.ok(Object.values(extreme.ratings).every(value => Number.isInteger(value) && value >= 0 && value <= 100));
	}
});
