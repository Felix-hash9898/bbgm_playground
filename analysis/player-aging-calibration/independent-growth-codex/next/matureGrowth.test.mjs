import assert from "node:assert/strict";
import test from "node:test";
import * as entry from "./entryGrowth.ts";
import * as mature from "./matureGrowth.ts";

const uniform = score => Object.fromEntries(mature.ratingKeys.map(key => [key, score]));
const exact = (row, key) => row.ratings[key] + (row.state.fraction[key] ?? 0);

test("mature work reinforces an established tool with supporting skill", () => {
	const state = mature.createGrowthState(4161);
	const trait = { ...uniform(52), tp: 82, fg: 68, ft: 76 };
	const specialized = mature.developRatings(trait, 28, state, 0, 8);
	const original = entry.developRatings(trait, 28, state, 0, 8);
	assert.ok(exact(specialized, "tp") > exact(original, "tp") + 1);
	assert.equal(exact(specialized, "spd"), exact(original, "spd"));
	assert.equal(exact(specialized, "ft"), exact(original, "ft"));
	const ordinary = uniform(52);
	assert.deepEqual(mature.developRatings(ordinary, 28, state, 0, 8).ratings,
		entry.developRatings(ordinary, 28, state, 0, 8).ratings);
});

test("young and very old direct transitions retain the same role and age mechanisms", () => {
	const state = mature.createGrowthState(3757);
	const ratings = uniform(78);
	for (const [age, experience] of [[21, 1], [38, 18]]) {
		assert.deepEqual(mature.developRatings(ratings, age, state, 0, experience),
			entry.developRatings(ratings, age, state, 0, experience));
	}
});
