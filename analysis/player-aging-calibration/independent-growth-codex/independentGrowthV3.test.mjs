import assert from "node:assert/strict";
import test from "node:test";
import * as v2 from "./independentGrowthV2.ts";
import { createGrowthState, developRatings, ratingKeys } from "./independentGrowthV3.ts";

const base = level => Object.fromEntries(ratingKeys.map(key => [key, level]));
const state = { seed: 617846, heightGrowthPoints: 1, fraction: {} };
const precise = (result, k) => result.ratings[k] + result.state.fraction[k];

test("professional entry improves early conditioning and reads with room to develop", () => {
	const r = { ...base(47), endu: 33, oiq: 35, diq: 36 };
	const first = developRatings(r, 21, state, 0, 1);
	const third = developRatings(r, 21, state, 0, 3);
	const veteranPath = developRatings(r, 21, state, 0, 5);
	for (const k of ["endu", "oiq", "diq"]) {
		assert.ok(precise(first, k) > precise(third, k));
		assert.ok(precise(third, k) > precise(veteranPath, k));
	}
	assert.equal(precise(first, "tp"), precise(veteranPath, "tp"));
	assert.equal(precise(first, "ft"), precise(veteranPath, "ft"));
});

test("prepared entrants can retain their existing level and veterans retain the v2 mechanism", () => {
	const r = base(77);
	const first = developRatings(r, 23, state, 0, 1);
	const later = developRatings(r, 23, state, 0, 7);
	assert.deepEqual(first, later);
	assert.deepEqual(developRatings(r, 37, state, -0.08, 14), v2.developRatings(r, 37, state, -0.08));
});

test("contrasting creative roles affect several related abilities over multiple years", () => {
	const ratings = base(58);
	const advance = points => {
		let r = ratings;
		let s = { ...state, creationChange: { startAge: 23, duration: 5, points, interior: 0.2 } };
		const path = [];
		for (const age of [24, 25, 26, 27, 28]) {
			({ ratings: r, state: s } = developRatings(r, age, s, 0, 4 + age - 24));
			path.push(r.drb);
		}
		return { r, path };
	};
	const up = advance(31);
	const down = advance(-15);
	assert.ok(up.path[0] - down.path[0] < 10);
	assert.ok(up.r.drb - down.r.drb >= 22 && up.r.fg - down.r.fg >= 18);
	assert.equal(up.r.diq, down.r.diq);
	assert.equal(up.r.endu, down.r.endu);
});

test("worst-case bounds, deterministic sampling and reload still cover every skill", () => {
	for (const initial of [0, 46, 100]) {
		const r = base(initial);
		for (const age of [19, 23, 31, 44]) {
			const s = createGrowthState(r, 517987);
			const first = developRatings(r, age, s, 0.14, 1);
			const replay = developRatings(r, age, JSON.parse(JSON.stringify(s)), 0.14, 1);
			assert.deepEqual(first.ratings, replay.ratings);
			assert.equal(Object.keys(first.ratings).length, 15);
			assert.ok(Object.values(first.ratings).every(n => Number.isInteger(n) && n >= 0 && n <= 100));
			assert.ok(Object.values(r).every(n => n === initial));
		}
	}
});
