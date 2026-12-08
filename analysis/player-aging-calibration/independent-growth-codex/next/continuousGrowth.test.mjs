import assert from "node:assert/strict";
import test from "node:test";
import { createGrowthState, developRatings, forkGrowthState, ratingKeys } from "./continuousGrowth.ts";

const ratings = value => Object.fromEntries(ratingKeys.map(key => [key, value]));
const precise = (row, key) => row.ratings[key] + (row.state.fraction[key] ?? 0);

test("all fifteen ratings and their fractions stay valid at either limit", () => {
	for (const at of [0, 100]) {
		const start = ratings(at);
		const trial = developRatings(start, 34, createGrowthState(2863), -0.15, 13);
		assert.equal(Object.keys(trial.ratings).length, 15);
		assert.ok(Object.values(trial.ratings).every(n => Number.isInteger(n) && n >= 0 && n <= 100));
		assert.ok(Object.values(trial.state.fraction).every(n => Math.abs(n) <= .5));
		assert.deepEqual(start, ratings(at));
		assert.equal(trial.ratings.hgt, at);
	}
});

test("the same current ability supports distinct trajectories after different observed histories", () => {
	const start = ratings(55);
	const base = createGrowthState(421);
	const rising = { ...base, momentum: { drb: 3, pss: 3, oiq: 2 } };
	const falling = { ...base, momentum: { drb: -3, pss: -3, oiq: -2 } };
	const higher = developRatings(start, 24, rising, 0, 5);
	const lower = developRatings(start, 24, falling, 0, 5);
	assert.ok(precise(higher, "drb") - precise(lower, "drb") > 2.5);
	assert.ok(precise(higher, "pss") - precise(lower, "pss") > 2.5);
	assert.equal(precise(higher, "endu"), precise(lower, "endu"));
	assert.deepEqual(
		developRatings(start, 24, rising, 0, 5, "memoryless"),
		developRatings(start, 24, falling, 0, 5, "memoryless"),
	);
});

test("forecast replay preserves observations and can sample an independent future", () => {
	const start = ratings(53);
	const observed = { ...createGrowthState(42), momentum: { tp: 1.1 }, fraction: { tp: .2 }, levelError: { tp: -.22 } };
	const fork = forkGrowthState(77, observed);
	assert.deepEqual(fork.momentum, observed.momentum);
	assert.notEqual(fork.momentum, observed.momentum);
	assert.notEqual(fork.fraction, observed.fraction);
	const first = developRatings(start, 23, fork, .03, 3);
	const saved = JSON.parse(JSON.stringify(fork));
	assert.deepEqual(developRatings(start, 23, saved, .03, 3), first);
	assert.notDeepEqual(developRatings(start, 23, forkGrowthState(79, observed), .03, 3), first);
	assert.equal(observed.seed, 42);
	assert.deepEqual(observed.momentum, { tp: 1.1 });
});

test("entry practice responds to complementary tools instead of draft status", () => {
	const prepared = { ...ratings(43), spd: 63, stre: 59, jmp: 58 };
	const eligible = developRatings(prepared, 22, createGrowthState(17), 0, 1);
	const veteran = developRatings(prepared, 22, createGrowthState(17), 0, 6);
	assert.ok(precise(eligible, "endu") - precise(veteran, "endu") > 2);
	assert.equal(precise(eligible, "ft"), precise(veteran, "ft"));
	const conditioned = { ...prepared, endu: 80 };
	const start = developRatings(conditioned, 22, createGrowthState(17), 0, 1);
	const later = developRatings(conditioned, 22, createGrowthState(17), 0, 6);
	assert.equal(precise(start, "endu"), precise(later, "endu"));
});

test("late transfer is plausible for a player with touch without sheltering physical decline", () => {
	const shooter = { ...ratings(52), tp: 36, fg: 67, ft: 76 };
	const weak = { ...shooter, ft: 29, fg: 31 };
	const state = createGrowthState(18);
	const improve = (player, mode) => precise(developRatings(player, 35, state, 0, 15, mode), "tp");
	assert.ok(improve(shooter) - improve(shooter, "no-veteran-transfer") > 1.4);
	assert.ok(improve(shooter) - improve(shooter, "no-veteran-transfer") >
		improve(weak) - improve(weak, "no-veteran-transfer"));
	assert.equal(
		precise(developRatings(shooter, 35, state, 0, 15), "spd"),
		precise(developRatings(shooter, 35, state, 0, 15, "no-veteran-transfer"), "spd"),
	);
});
