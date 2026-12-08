import assert from "node:assert/strict";
import test from "node:test";
import * as entry from "./entryGrowth.ts";
import * as role from "./roleGrowth.ts";

const uniform = score => Object.fromEntries(entry.ratingKeys.map(key => [key, score]));
const level = (row, skill) => row.ratings[skill] + (row.state.fraction[skill] ?? 0);

test("earlier preparation depends on an existing tool and a complementary gap", () => {
	const ordinary = uniform(43);
	const shooter = { ...ordinary, tp: 67, fg: 64, ft: 71 };
	const state = entry.createGrowthState(80291);
	const gain = (r, age) => level(entry.developRatings(r, age, state, 0, 1), "diq")
		- level(role.developRatings(r, age, state, 0, 1), "diq");
	assert.ok(gain(shooter, 20) > 3);
	assert.ok(gain(ordinary, 20) < 1);
	assert.ok(gain(shooter, 24) < .5);
});

test("previously completed work affects future gains without forcing a decline", () => {
	const ratings = { ...uniform(49), tp: 55, diq: 42 };
	const state = { ...entry.createGrowthState(84191), completedPractice: { diq: 6, endu: 3 } };
	const without = role.developRatings(ratings, 23, state, 0, 3);
	const developed = entry.developRatings(ratings, 23, state, 0, 3);
	assert.equal(level(developed, "tp"), level(without, "tp"));
	assert.ok(level(developed, "diq") >= Math.min(ratings.diq, level(without, "diq")));
	assert.ok(level(developed, "diq") <= level(without, "diq"));
	const future = entry.forkGrowthState(17917, developed.state);
	assert.deepEqual(future.completedPractice, developed.state.completedPractice);
	assert.notEqual(future.completedPractice, developed.state.completedPractice);
	assert.notEqual(future.seed, developed.state.seed);
});
