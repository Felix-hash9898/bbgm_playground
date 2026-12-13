import "fake-indexeddb/auto";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { DEFAULT_LEVEL } from "../../../../src/common/budgetLevels.ts";
import { PHASE, RATINGS } from "../../../../src/common/index.ts";
import { resetCache, resetG } from "../../../../src/test/helpers.ts";
import { idb } from "../../../../src/worker/db/index.ts";
import { g, helpers } from "../../../../src/worker/util/index.ts";
import { player } from "../../../../src/worker/core/index.ts";
import develop from "../../../../src/worker/core/player/develop.ts";
import developSeasonPX9r from "../../../../src/worker/core/player/developSeasonPX9r.basketball.ts";
import { regrowRatings } from "../../../../src/worker/core/player/regrow.ts";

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

beforeEach(() => {
	resetG();
	g.setWithoutSavingToDB("phase", PHASE.REGULAR_SEASON);
	g.setWithoutSavingToDB("godMode", true);
});

afterEach(() => {
	vi.restoreAllMocks();
});

test("legacy save compatibility: 33-year-old without agingFrailty develops cleanly", async () => {
	const p = player.generate(0, 33, g.get("season") - 15, true, DEFAULT_LEVEL);
	delete p.ratings[0]!.agingFrailty;
	seedRandom(42);
	await develop(p, 1, false, DEFAULT_LEVEL);
	const last = p.ratings.at(-1)!;
	expect(Number.isFinite(last.ovr)).toBe(true);
	for (const k of RATINGS) {
		expect(Number.isFinite((last as any)[k])).toBe(true);
	}
	if (last.agingFrailty !== undefined) {
		expect(Number.isFinite(last.agingFrailty)).toBe(true);
	}
});

test("regrowRatings works deterministically on age-32 veteran with agingFrailty without mutating baseline", async () => {
	let p: any = player.generate(0, 32, g.get("season") - 14, true, DEFAULT_LEVEL);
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
	expect(typeof grown.agingFrailty).toBe("number");
	expect(p.growthBaseline.ratings.agingFrailty).toBeUndefined();

	seedRandom(2026);
	await regrowRatings(p);
	vi.restoreAllMocks();
	expect(p.ratings.at(-1)).toEqual(grown);
});

test("developSeasonPX9r does not set agingFrailty at age <= 30", () => {
	const base = player.generate(0, 29, g.get("season") - 10, true, DEFAULT_LEVEL);
	for (const age of [20, 24, 29, 30]) {
		const r = helpers.deepCopy(base.ratings[0]!);
		seedRandom(100 + age);
		developSeasonPX9r(r as any, age, DEFAULT_LEVEL);
		vi.restoreAllMocks();
		expect(r.agingFrailty).toBeUndefined();
	}
});
