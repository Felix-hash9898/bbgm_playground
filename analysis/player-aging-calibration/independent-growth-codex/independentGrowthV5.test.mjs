import assert from "node:assert/strict";
import test from "node:test";
import * as v4 from "./independentGrowthV4.ts";
import { developRatings, ratingKeys } from "./independentGrowthV5.ts";

const ratingsAt = level => Object.fromEntries(ratingKeys.map(key => [key, level]));
const baseState = { seed: 617846, heightGrowthPoints: 1, fraction: {} };

function playFiveYears(model, base, state = baseState) {
	let ratings = base;
	for (let age = 31; age <= 35; age += 1) {
		({ ratings, state } = model(ratings, age, state));
	}
	return ratings;
}

test("an established shooter can preserve range without preserving physical ratings", () => {
	const player = { ...ratingsAt(45), tp: 65, ft: 80, fg: 66, spd: 61, oiq: 62 };
	const old = playFiveYears(v4.developRatings, player);
	const revised = playFiveYears(developRatings, player);
	assert.ok(revised.tp >= old.tp + 3);
	assert.ok(revised.spd < player.spd - 6);
	for (const key of ["spd", "jmp", "endu", "ft", "dnk"]) {
		assert.equal(revised[key], old[key]);
	}
});

test("a skilled interior scorer keeps footwork without acquiring range", () => {
	const player = { ...ratingsAt(46), hgt: 71, ins: 67, oiq: 65, stre: 73, tp: 26 };
	const old = playFiveYears(v4.developRatings, player);
	const revised = playFiveYears(developRatings, player);
	assert.ok(revised.ins >= old.ins + 4);
	assert.equal(revised.dnk, old.dnk);
	assert.equal(revised.tp, old.tp);
	assert.deepEqual(playFiveYears(developRatings, ratingsAt(37)), playFiveYears(v4.developRatings, ratingsAt(37)));
});

test("young growth, replay and rating boundaries retain their prior behavior", () => {
	const p = ratingsAt(41);
	assert.deepEqual(developRatings(p, 22, baseState, 0.07, 2), v4.developRatings(p, 22, baseState, 0.07, 2));
	const a = developRatings(ratingsAt(100), 34, baseState, 0.12);
	const b = developRatings(a.ratings, 35, JSON.parse(JSON.stringify(a.state)), 0.12);
	assert.deepEqual(b.ratings, developRatings(a.ratings, 35, a.state, 0.12).ratings);
	assert.ok(Object.values(b.ratings).every(r => r >= 0 && r <= 100 && Number.isInteger(r)));
});
