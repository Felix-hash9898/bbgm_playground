import "fake-indexeddb/auto";
import { afterEach, assert, beforeEach, expect, test, vi } from "vitest";
import { DEFAULT_LEVEL } from "../../../common/budgetLevels.ts";
import { PHASE, PLAYER, RATINGS } from "../../../common/index.ts";
import { resetCache, resetG } from "../../../test/helpers.ts";
import { idb } from "../../db/index.ts";
import { g, helpers } from "../../util/index.ts";
import { player } from "../index.ts";
import develop from "./develop.ts";
import developSeason from "./developSeason.ts";
import developSeasonBasketball from "./developSeason.basketball.ts";
import developSeasonPX9r from "./developSeasonPX9r.basketball.ts";
import growthSpec from "./growthPD.basketball.json";
import { regrowRatings } from "./regrow.ts";

const seedRandom = (seed: number) => {
	let a = seed >>> 0;
	vi.spyOn(Math, "random").mockImplementation(() => {
		a = (a + 0x6d2b79f5) >>> 0;
		let t = a;
		t = Math.imul(t ^ (t >>> 15), t | 1);
		t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
		return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
	});
};

const ratingsSnapshot = (row: Record<string, any>) =>
	Object.fromEntries((RATINGS as string[]).map((key) => [key, row[key]]));

beforeEach(() => {
	resetG();
	g.setWithoutSavingToDB("phase", PHASE.REGULAR_SEASON);
	g.setWithoutSavingToDB("godMode", true);
});

afterEach(() => {
	vi.restoreAllMocks();
});

test("growthPD.basketball.json exposes the PX9r spec", () => {
	assert.strictEqual(growthSpec.name, "PX9r");
	assert.strictEqual(growthSpec.family, "PX");
	assert.strictEqual(growthSpec.knots[0], 19);
	assert.strictEqual(growthSpec.knots.at(-1), 40);
	assert.strictEqual(growthSpec.keys.length, 14);
});

test("developSeason routes basketball to PX9r by default and legacy basketball when preDraft is true", async () => {
	const base = player.generate(0, 22, g.get("season") - 3, true, DEFAULT_LEVEL);
	const r1 = helpers.deepCopy(base.ratings[0]!);
	const r2 = helpers.deepCopy(base.ratings[0]!);
	const r3 = helpers.deepCopy(base.ratings[0]!);
	const r4 = helpers.deepCopy(base.ratings[0]!);

	seedRandom(123);
	await developSeason(r1, 22, undefined, DEFAULT_LEVEL, false);
	vi.restoreAllMocks();

	seedRandom(123);
	developSeasonPX9r(r2 as any, 22, DEFAULT_LEVEL);
	vi.restoreAllMocks();

	expect(ratingsSnapshot(r1)).toEqual(ratingsSnapshot(r2));

	seedRandom(123);
	await developSeason(r3, 19, undefined, DEFAULT_LEVEL, false, true);
	vi.restoreAllMocks();

	seedRandom(123);
	developSeasonBasketball(r4 as any, 19, DEFAULT_LEVEL);
	vi.restoreAllMocks();

	expect(ratingsSnapshot(r3)).toEqual(ratingsSnapshot(r4));
});

test("develop uses PX9r for rostered/real players, legacy for undrafted prospects, and respects locked ratings", async () => {
	const rostered = player.generate(
		0,
		22,
		g.get("season") - 3,
		true,
		DEFAULT_LEVEL,
	);
	rostered.srID = "testpl01";
	const rosteredExpected = helpers.deepCopy(rostered.ratings[0]!);

	seedRandom(456);
	await develop(rostered, 1, false, DEFAULT_LEVEL);
	vi.restoreAllMocks();

	seedRandom(456);
	developSeasonPX9r(
		rosteredExpected as any,
		g.get("season") - rostered.born.year,
		DEFAULT_LEVEL,
	);
	vi.restoreAllMocks();

	expect(ratingsSnapshot(rostered.ratings[0]!)).toEqual(
		ratingsSnapshot(rosteredExpected),
	);
	for (const key of RATINGS as string[]) {
		const val = (rostered.ratings[0] as any)[key];
		assert.isTrue(Number.isInteger(val));
		assert.isAtLeast(val, 0);
		assert.isAtMost(val, 100);
	}

	const undrafted = player.generate(
		PLAYER.UNDRAFTED,
		19,
		g.get("season") + 1,
		true,
		DEFAULT_LEVEL,
	);
	const undraftedExpected = helpers.deepCopy(undrafted.ratings[0]!);

	seedRandom(789);
	await develop(undrafted, 1, false, DEFAULT_LEVEL);
	vi.restoreAllMocks();

	seedRandom(789);
	developSeasonBasketball(
		undraftedExpected as any,
		g.get("season") - undrafted.born.year,
		DEFAULT_LEVEL,
	);
	vi.restoreAllMocks();

	expect(ratingsSnapshot(undrafted.ratings[0]!)).toEqual(
		ratingsSnapshot(undraftedExpected),
	);

	const locked = player.generate(
		0,
		24,
		g.get("season") - 4,
		true,
		DEFAULT_LEVEL,
	);
	locked.ratings[0]!.locked = true;
	const beforeLocked = ratingsSnapshot(locked.ratings[0]!);
	seedRandom(999);
	await develop(locked, 1, false, DEFAULT_LEVEL);
	vi.restoreAllMocks();
	expect(ratingsSnapshot(locked.ratings[0]!)).toEqual(beforeLocked);
});

test("regrowRatings reproduces PX9r growth deterministically", async () => {
	let p: any = player.generate(0, 22, g.get("season") - 3, true, DEFAULT_LEVEL);
	p.pid = 1;
	await resetCache({ players: [p] });
	p = (await idb.cache.players.get(1))!;
	await player.updateValues(p);

	g.setWithoutSavingToDB("season", g.get("season") + 1);
	player.addRatingsRow(p, DEFAULT_LEVEL);
	p.growthBaseline = {
		season: g.get("season"),
		ratingsIndex: p.ratings.length - 1,
		ratings: helpers.deepCopy(p.ratings.at(-1)!),
		coachingLevel: DEFAULT_LEVEL,
		bornYear: p.born.year,
		weight: p.weight,
	};

	seedRandom(2026);
	await develop(p, 1, false, DEFAULT_LEVEL);
	vi.restoreAllMocks();
	const grown = helpers.deepCopy(p.ratings.at(-1)!);

	seedRandom(2026);
	await regrowRatings(p);
	vi.restoreAllMocks();
	expect(p.ratings.at(-1)).toEqual(grown);
});
