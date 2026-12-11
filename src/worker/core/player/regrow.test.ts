import "fake-indexeddb/auto";
import { afterEach, assert, beforeEach, expect, test, vi } from "vitest";
import { DEFAULT_LEVEL } from "../../../common/budgetLevels.ts";
import { PHASE, PLAYER, RATINGS } from "../../../common/index.ts";
import { resetCache, resetG } from "../../../test/helpers.ts";
import { idb } from "../../db/index.ts";
import { g, helpers } from "../../util/index.ts";
import { player } from "../index.ts";
import regrow, {
	getRegrowIneligibleReason,
	getRegrowUsesLeft,
	regrowRatings,
} from "./regrow.ts";

// Deterministic Math.random, restartable from a seed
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

const COACHING = 7;

// What newPhasePreseason does for one player, with the growth's randomness
// coming from `seed`.
const growLikePreseason = async (p: any, seed: number) => {
	g.setWithoutSavingToDB("season", g.get("season") + 1);
	player.addRatingsRow(p, DEFAULT_LEVEL);
	p.growthBaseline = {
		season: g.get("season"),
		ratingsIndex: p.ratings.length - 1,
		ratings: helpers.deepCopy(p.ratings.at(-1)),
		coachingLevel: COACHING,
		bornYear: p.born.year,
		weight: p.weight,
	};
	seedRandom(seed);
	await player.develop(p, 1, false, COACHING);
	vi.restoreAllMocks();
};

const ratingsOnly = (row: any) =>
	Object.fromEntries((RATINGS as string[]).map((key) => [key, row[key]]));

let p: any;

beforeEach(async () => {
	resetG();
	g.setWithoutSavingToDB("phase", PHASE.REGULAR_SEASON);
	g.setWithoutSavingToDB("godMode", true);
	g.setWithoutSavingToDB("regrowUses", undefined);
	p = player.generate(0, 22, g.get("season") - 3, true, DEFAULT_LEVEL);
	p.pid = 1;
	await resetCache({ players: [p] });
	p = await idb.cache.players.get(1);
	await player.updateValues(p);
});

afterEach(() => {
	vi.restoreAllMocks();
});

test("regrow with the same random draws reproduces the original growth, without stacking or aging", async () => {
	const prevRow = helpers.deepCopy(p.ratings.at(-1));
	await growLikePreseason(p, 42);
	const grown = helpers.deepCopy(p.ratings.at(-1));
	const bornYear = p.born.year;
	const numRows = p.ratings.length;

	for (let i = 0; i < 2; i++) {
		seedRandom(42);
		await regrowRatings(p);
		vi.restoreAllMocks();
		expect(p.ratings.at(-1)).toEqual(grown);
		assert.strictEqual(p.ratings.length, numRows);
		assert.strictEqual(p.born.year, bornYear);
		expect(p.ratings.at(-2)).toEqual(prevRow);
	}

	// Different draws give a different growth from the same starting point
	seedRandom(7);
	await regrowRatings(p);
	vi.restoreAllMocks();
	expect(ratingsOnly(p.ratings.at(-1))).not.toEqual(ratingsOnly(grown));
	assert.strictEqual(p.ratings.at(-1).fuzz, grown.fuzz);
	assert.strictEqual(p.ratings.at(-1).season, grown.season);
});

test("in-season injury losses stay on top of the new growth", async () => {
	await growLikePreseason(p, 42);
	const growthIndex = p.ratings.length - 1;
	const grownSpd = p.ratings.at(-1).spd;
	p.injuries.push({ season: g.get("season"), games: 30, type: "Torn ACL" });
	player.addRatingsRow(p, undefined, p.injuries.length - 1);
	p.ratings.at(-1).spd = player.limitRating(p.ratings.at(-1).spd - 6);
	await player.develop(p, 0);
	const injuredBefore = helpers.deepCopy(p.ratings.at(-1));
	const injuriesBefore = helpers.deepCopy(p.injuries);

	// Same growth draws: the injury row's ratings come back unchanged
	seedRandom(42);
	await regrowRatings(p);
	vi.restoreAllMocks();
	expect(ratingsOnly(p.ratings.at(-1))).toEqual(ratingsOnly(injuredBefore));
	assert.strictEqual(p.ratings.at(-1).injuryIndex, injuredBefore.injuryIndex);
	assert.strictEqual(p.ratings.at(-1).ovr, injuredBefore.ovr);

	// New growth: the injury still costs exactly the same speed
	seedRandom(99);
	await regrowRatings(p);
	vi.restoreAllMocks();
	const growth = p.ratings[growthIndex];
	const injured = p.ratings.at(-1);
	const lost = grownSpd - injuredBefore.spd;
	assert.strictEqual(injured.spd, player.limitRating(growth.spd - lost));
	assert.isAtMost(injured.pot, growth.pot);
	expect(p.injuries).toEqual(injuriesBefore);
});

test("eligibility follows this season's recorded growth", async () => {
	assert.match(getRegrowIneligibleReason(p)!, /no yearly growth/);
	await growLikePreseason(p, 1);
	assert.isUndefined(getRegrowIneligibleReason(p));

	p.ratings.at(-1).locked = true;
	assert.match(getRegrowIneligibleReason(p)!, /locked/);
	delete p.ratings.at(-1).locked;

	p.tid = PLAYER.RETIRED;
	assert.match(getRegrowIneligibleReason(p)!, /Retired/);
	p.tid = 0;

	g.setWithoutSavingToDB("season", g.get("season") + 1);
	assert.match(getRegrowIneligibleReason(p)!, /no yearly growth/);
});

test("God Mode is required and the league gets two uses per season", async () => {
	await growLikePreseason(p, 1);
	await idb.cache.players.put(p);

	g.setWithoutSavingToDB("godMode", false);
	await expect(regrow(1)).rejects.toThrow(/God Mode/);
	g.setWithoutSavingToDB("godMode", true);

	assert.strictEqual(getRegrowUsesLeft(), 2);
	const first = await regrow(1);
	assert.strictEqual(first.usesLeft, 1);
	const second = await regrow(1);
	assert.strictEqual(second.usesLeft, 0);
	await expect(regrow(1)).rejects.toThrow(/2 times this season/);
	expect(g.get("regrowUses")).toEqual({ season: g.get("season"), count: 2 });
	expect(await idb.cache.gameAttributes.get("regrowUses")).toEqual({
		key: "regrowUses",
		value: { season: g.get("season"), count: 2 },
	});

	// A new season starts a new count
	g.setWithoutSavingToDB("season", g.get("season") + 1);
	assert.strictEqual(getRegrowUsesLeft(), 2);
});

test("a failed regrow does not use up a Regrow", async () => {
	await idb.cache.players.put(p);
	await expect(regrow(1)).rejects.toThrow(/no yearly growth/);
	assert.strictEqual(getRegrowUsesLeft(), 2);
});
