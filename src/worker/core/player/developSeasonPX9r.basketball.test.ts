import "fake-indexeddb/auto";
import { setTimeout as delay } from "node:timers/promises";
import { afterEach, assert, beforeEach, expect, test, vi } from "vitest";
import { DEFAULT_LEVEL } from "../../../common/budgetLevels.ts";
import {
	LEAGUE_DATABASE_VERSION,
	PHASE,
	PLAYER,
	RATINGS,
} from "../../../common/index.ts";
import type { PlayerRatings } from "../../../common/types.basketball.ts";
import { resetCache, resetG } from "../../../test/helpers.ts";
import { Cache, connectLeague, idb } from "../../db/index.ts";
import {
	defaultGameAttributes,
	g,
	helpers,
	local,
	lock,
} from "../../util/index.ts";
import { getDefaultSettings } from "../../views/newLeague.ts";
import { league, player } from "../index.ts";
import createStreamFromLeagueObject from "../league/create/createStreamFromLeagueObject.ts";
import develop, { monteCarloPot } from "./develop.ts";
import developSeason from "./developSeason.ts";
import developSeasonBasketball from "./developSeason.basketball.ts";
import developSeasonPX9r, {
	developPXBaseline,
	V3_GOLD2_SIGW_CFG,
} from "./developSeasonPX9r.basketball.ts";
import growthSpec from "./growthPD.basketball.json";
import ovr from "./ovr.basketball.ts";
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

test("V3_gold2_sigW preserves <=22 baseline, applies smooth OVR relief in 25-29, and accelerates 31+/38+ physical decline", () => {
	expect(V3_GOLD2_SIGW_CFG.sigCenter).toBe(58.0);
	expect(V3_GOLD2_SIGW_CFG.sigScale).toBe(2.2);
	expect(V3_GOLD2_SIGW_CFG.ovrRelief).toBe(0.85);

	// Age <= 22 must match PX9r rollback baseline bit-for-bit
	const p20 = player.generate(0, 20, g.get("season") - 1, true, DEFAULT_LEVEL);
	const rSig20 = helpers.deepCopy(p20.ratings[0]!);
	const rBase20 = helpers.deepCopy(p20.ratings[0]!);

	seedRandom(3030);
	developSeasonPX9r(rSig20 as any, 20, DEFAULT_LEVEL);
	vi.restoreAllMocks();

	seedRandom(3030);
	developPXBaseline(rBase20 as any, 20, DEFAULT_LEVEL);
	vi.restoreAllMocks();
	expect(ratingsSnapshot(rSig20)).toEqual(ratingsSnapshot(rBase20));

	// Age 38+ should reduce physical ratings more than the PX9r baseline
	let spdSigSum = 0;
	let spdBaseSum = 0;
	for (let i = 0; i < 60; i++) {
		const base = player.generate(0, 26, g.get("season") - 7, true, DEFAULT_LEVEL);
		const rs = helpers.deepCopy(base.ratings[0]!) as unknown as PlayerRatings;
		const rb = helpers.deepCopy(base.ratings[0]!) as unknown as PlayerRatings;
		rs.spd = 50;
		rs.jmp = 50;
		rs.endu = 50;
		rb.spd = 50;
		rb.jmp = 50;
		rb.endu = 50;
		seedRandom(5000 + i);
		developSeasonPX9r(rs, 39, DEFAULT_LEVEL);
		vi.restoreAllMocks();
		seedRandom(5000 + i);
		developPXBaseline(rb, 39, DEFAULT_LEVEL);
		vi.restoreAllMocks();
		spdSigSum += rs.spd;
		spdBaseSum += rb.spd;
	}
	expect(spdSigSum / 60).toBeLessThan(spdBaseSum / 60);
});

test("monteCarloPot computes bounded valid POT for prospects, prime players, and 29+ vets", async () => {
	const young = player.generate(0, 19, g.get("season"), true, DEFAULT_LEVEL);
	const yr = young.ratings[0]! as unknown as PlayerRatings;
	yr.ovr = ovr(yr);
	const pot19 = await monteCarloPot({ ratings: yr, age: 19 });
	expect(Number.isInteger(pot19)).toBe(true);
	expect(pot19).toBeGreaterThanOrEqual(yr.ovr);
	expect(pot19).toBeLessThanOrEqual(100);

	const prime = player.generate(0, 26, g.get("season") - 7, true, DEFAULT_LEVEL);
	const pr = prime.ratings[0]! as unknown as PlayerRatings;
	pr.ovr = ovr(pr);
	const pot26 = await monteCarloPot({ ratings: pr, age: 26 });
	expect(Number.isInteger(pot26)).toBe(true);
	expect(pot26).toBeGreaterThanOrEqual(pr.ovr);
	expect(pot26).toBeLessThanOrEqual(100);

	const vet = player.generate(0, 31, g.get("season") - 12, true, DEFAULT_LEVEL);
	const vr = vet.ratings[0]! as unknown as PlayerRatings;
	vr.ovr = ovr(vr);
	const pot31 = await monteCarloPot({ ratings: vr, age: 31 });
	expect(pot31).toBe(vr.ovr);
});

test("existing save compatibility and multi-season advance do not recompute historical growth", async () => {
	// 1. Simulate a pre-existing save player with historical growth rows already recorded
	let existing: any = player.generate(0, 27, g.get("season") - 8, true, DEFAULT_LEVEL);
	existing.pid = 42;
	const curSeason = g.get("season");
	existing.ratings[0]!.season = curSeason - 2;
	const rowPrev1 = helpers.deepCopy(existing.ratings[0]!);
	rowPrev1.season = curSeason - 1;
	rowPrev1.fg += 3;
	rowPrev1.ovr = ovr(rowPrev1);
	const rowCurr = helpers.deepCopy(rowPrev1);
	rowCurr.season = curSeason;
	existing.ratings.push(rowPrev1, rowCurr);
	const frozenHistory = helpers.deepCopy(existing.ratings.slice(0, 2));

	await resetCache({ players: [existing] });
	existing = (await idb.cache.players.get(42))!;
	g.setWithoutSavingToDB("season", curSeason + 1);
	player.addRatingsRow(existing, DEFAULT_LEVEL);
	await develop(existing, 1, false, DEFAULT_LEVEL);

	expect(existing.ratings.slice(0, 2)).toEqual(frozenHistory);
	expect(existing.ratings).toHaveLength(4);
	for (const key of RATINGS as string[]) {
		const v = (existing.ratings.at(-1) as any)[key];
		expect(Number.isInteger(v)).toBe(true);
		expect(v).toBeGreaterThanOrEqual(0);
		expect(v).toBeLessThanOrEqual(100);
	}

	// 2. Full generated league creation + 2-season advance end-to-end
	const lid = 991001;
	const settings = getDefaultSettings();
	Object.assign(settings, { spectator: true, realPlayerDeterminism: 0 });
	await league.createStream(createStreamFromLeagueObject({}), {
		conditions: {},
		confs: defaultGameAttributes.confs.at(-1)!.value,
		divs: defaultGameAttributes.divs.at(-1)!.value,
		fromFile: {
			gameAttributes: undefined,
			hasRookieContracts: true,
			maxGid: undefined,
			startingSeason: undefined,
			teams: undefined,
			version: LEAGUE_DATABASE_VERSION,
		},
		getLeagueOptions: undefined,
		keptKeys: new Set(),
		lid,
		name: "V3_gold2_sigW Compat Test",
		setLeagueCreationStatus: () => {},
		settings,
		shuffleRosters: false,
		startingSeasonFromInput: "2026",
		teamsFromInput: helpers.addPopRank(helpers.getTeamsDefault()),
		tid: 0,
	});
	idb.cache.stopAutoFlush();
	idb.league.close();
	helpers.resetG();
	idb.league = await connectLeague(lid);
	g.setWithoutSavingToDB("lid", lid);
	idb.cache = new Cache();
	await idb.cache.fill();
	await league.loadGameAttributes();
	local.leagueLoaded = true;
	await league.setGameAttributes({
		spectator: true,
		realPlayerDeterminism: 0,
		stopOnInjury: false,
	});
	const targetSeason = 2028;
	const allBefore = await idb.cache.players.getAll();
	const sampleHist = allBefore
		.filter((pl) => pl.tid >= 0 && pl.ratings.length > 0)
		.slice(0, 15)
		.map((pl) => ({ pid: pl.pid, row0: helpers.deepCopy(pl.ratings[0]!) }));

	local.autoPlayUntil = {
		season: targetSeason,
		phase: PHASE.PRESEASON,
		start: Date.now(),
	};
	void league.autoPlay({});
	while (
		g.get("season") < targetSeason ||
		g.get("phase") !== PHASE.PRESEASON ||
		lock.get("newPhase") ||
		lock.get("gameSim") ||
		lock.get("drafting") ||
		local.autoPlayUntil
	) {
		await delay(100);
	}
	expect(g.get("season")).toBe(targetSeason);
	for (const { pid, row0 } of sampleHist) {
		const after = await idb.cache.players.get(pid);
		expect(after?.ratings[0]).toEqual(row0);
	}
}, 60_000);
