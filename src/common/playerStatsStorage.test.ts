import { assert, test } from "vitest";
import type { Player } from "./types.ts";
import { restorePlayerStats, storePlayerStats } from "./playerStatsStorage.ts";

const player = (stats: any[]): Player => ({ pid: 1, stats }) as Player;

test("keeps logical stats and replaces archive when historic rows are edited", () => {
	const original = player([
		{ season: 2018, points: 80, high: [38, 1], optional: null },
		{ season: 2019, points: 77, high: [40, 2], name: "Ž" },
		{ season: 2020, points: 21, high: [21, 3] },
	]);
	const first = storePlayerStats(original, 2020);
	assert.equal(first.stats.length, 1);
	assert(first.playerStatsHistoryV1 instanceof Uint8Array);
	assert.deepStrictEqual(restorePlayerStats(structuredClone(first)), original);
	assert.equal(original.stats.length, 3);

	original.stats[0].high[0] = 52;
	const updated = storePlayerStats(original, 2020);
	assert.deepStrictEqual(restorePlayerStats(structuredClone(updated)), original);
	assert.notDeepEqual(first.playerStatsHistoryV1, updated.playerStatsHistoryV1);
});

test("uses the native clone representation for unusual historical values", () => {
	// Deliberately unusual values: NaN and a sparse array must keep the native clone path.
	// eslint-disable-next-line unicorn/prefer-number-properties, no-sparse-arrays
	for (const value of [undefined, -0, NaN, Infinity, new Date(0), [1, , 3]]) {
		const original = player([{ season: 2018, value }, { season: 2019 }]);
		assert.strictEqual(storePlayerStats(original, 2020), original);
	}
	const shared = [1, 2];
	const original = player([
		{ season: 2018, value: shared },
		{ season: 2019, value: shared },
	]);
	assert.strictEqual(storePlayerStats(original, 2020), original);
});
