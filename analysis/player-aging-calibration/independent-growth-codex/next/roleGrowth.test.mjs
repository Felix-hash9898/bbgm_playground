import assert from "node:assert/strict";
import test from "node:test";
import { createGrowthState, developRatings, forkGrowthState, ratingKeys } from "./roleGrowth.ts";

const balanced = n => Object.fromEntries(ratingKeys.map(key => [key, n]));
const exact = (result, key) => result.ratings[key] + (result.state.fraction[key] ?? 0);

test("continued drive development can change finishing without changing range", () => {
	const state = createGrowthState(10671);
	const higher = { ...state, scoringResponse: { drive: 1.6, shooting: .4 } };
	const lower = { ...state, scoringResponse: { drive: -1.6, shooting: .4 } };
	const first = developRatings(balanced(55), 23, higher, 0, 3);
	const second = developRatings(balanced(55), 23, lower, 0, 3);
	assert.ok(exact(first, "ins") > exact(second, "ins") + 5);
	assert.equal(exact(first, "tp"), exact(second, "tp"));
	assert.deepEqual(
		developRatings(balanced(55), 23, higher, 0, 3, "no-scoring-response").ratings,
		developRatings(balanced(55), 23, lower, 0, 3, "no-scoring-response").ratings,
	);
	const future = forkGrowthState(863, first.state);
	assert.deepEqual(future.scoringResponse, first.state.scoringResponse);
	assert.notEqual(future.scoringResponse, first.state.scoringResponse);
	assert.notEqual(future.seed, first.state.seed);
});

test("entry fit rewards a young player with an existing tool and room to support it", () => {
	const base = balanced(42);
	const shooter = { ...base, tp: 71, fg: 64, ft: 68 };
	const state = { ...createGrowthState(9021), practiceResponse: 1.8 };
	const improve = ratings => exact(developRatings(ratings, 20, state, 0, 1), "diq")
		- exact(developRatings(ratings, 20, state, 0, 1, "no-newcomer-fit"), "diq");
	assert.ok(improve(shooter) > improve(base) + 1.0);
	assert.deepEqual(
		developRatings(shooter, 23, state, 0, 4),
		developRatings(shooter, 23, state, 0, 4, "no-newcomer-fit"),
	);
});

test("late role adjustment responds to physical decline and preserves the same shot touch", () => {
	const ratings = { ...balanced(64), spd: 72, jmp: 74 };
	const state = { ...createGrowthState(9258), recoveryResponse: -1.2 };
	const full = developRatings(ratings, 37, state, 0, 17);
	const unchanged = developRatings(ratings, 37, state, 0, 17, "no-late-role-shift");
	assert.ok(exact(full, "ins") + 1 < exact(unchanged, "ins"));
	for (const key of ["spd", "endu", "tp", "ft", "diq"]) {
		assert.equal(exact(full, key), exact(unchanged, key));
	}
});
