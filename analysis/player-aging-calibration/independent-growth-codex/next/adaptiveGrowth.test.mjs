import assert from "node:assert/strict";
import test from "node:test";
import { createGrowthState, developRatings, forkGrowthState, ratingKeys } from "./adaptiveGrowth.ts";

const values = score => Object.fromEntries(ratingKeys.map(key => [key, score]));
const precise = (row, key) => row.ratings[key] + row.state.fraction[key];

test("work response expands young upside and downside while leaving shooting independent", () => {
	const tools = { ...values(49), spd: 66, stre: 57, dnk: 62, endu: 40, oiq: 44, diq: 45 };
	const base = createGrowthState(76514);
	const above = { ...base, practiceResponse: 1.6 };
	const below = { ...base, practiceResponse: -1.6 };
	const fast = developRatings(tools, 21, above, 0, 1);
	const slow = developRatings(tools, 21, below, 0, 1);
	assert.ok(precise(fast, "endu") >= precise(slow, "endu") + 3);
	assert.ok(precise(fast, "diq") >= precise(slow, "diq") + 2);
	assert.equal(fast.ratings.tp, slow.ratings.tp);
	assert.equal(fast.ratings.ft, slow.ratings.ft);
	assert.equal(
		precise(developRatings(tools, 21, above, 0, 1, "uniform-practice"), "endu"),
		precise(developRatings(tools, 21, below, 0, 1, "uniform-practice"), "endu"),
	);
	const withoutEntry = developRatings(tools, 21, above, 0, 1, "no-entry-conversion");
	assert.ok(precise(fast, "endu") > precise(withoutEntry, "endu"));
	assert.deepEqual(
		developRatings(tools, 23, above, 0, 3, "no-entry-conversion"),
		developRatings(tools, 23, above, 0, 3),
	);
});

test("recovery creates differing physical decline at the same age", () => {
	const veteran = { ...values(60), spd: 66 };
	const base = createGrowthState(17412);
	const faster = developRatings(veteran, 37, { ...base, recoveryResponse: -1.5 }, 0, 17);
	const slower = developRatings(veteran, 37, { ...base, recoveryResponse: 1.5 }, 0, 17);
	assert.ok(precise(faster, "spd") + 1.0 < precise(slower, "spd"));
	assert.equal(precise(faster, "tp"), precise(slower, "tp"));
	assert.equal(precise(faster, "oiq"), precise(slower, "oiq"));
	assert.equal(faster.ratings.hgt, slower.ratings.hgt);
});

test("a forecast keeps past response information and changes only its random stream", () => {
	const initial = createGrowthState(7411);
	const ready = developRatings(values(45), 23, initial, 0, 2);
	const observed = JSON.parse(JSON.stringify(ready.state));
	const future = forkGrowthState(3101, observed);
	assert.equal(future.practiceResponse, ready.state.practiceResponse);
	assert.notEqual(future.seed, ready.state.seed);
	assert.notEqual(future.momentum, observed.momentum);
	assert.deepEqual(forkGrowthState(3101, ready.state), future);
	assert.deepEqual(developRatings(ready.ratings, 24, future, 0, 3), developRatings(ready.ratings, 24, future, 0, 3));
	for (const edge of [0, 100]) {
		const example = developRatings(values(edge), 38, future, .15, 18);
		assert.ok(Object.values(example.ratings).every(n => Number.isInteger(n) && n >= 0 && n <= 100));
	}
});
