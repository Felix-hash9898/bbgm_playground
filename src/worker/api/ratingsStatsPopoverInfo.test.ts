import { assert, beforeEach, test } from "vitest";
import { PHASE, PLAYER } from "../../common/index.ts";
import { DEFAULT_LEVEL } from "../../common/budgetLevels.ts";
import { resetCache, resetG } from "../../test/helpers.ts";
import { player } from "../core/index.ts";
import { g, local } from "../util/index.ts";
import api from "./index.ts";

beforeEach(async () => {
	resetG();
	g.setWithoutSavingToDB("season", 2024);
	g.setWithoutSavingToDB("phase", PHASE.REGULAR_SEASON);
	local.exhibitionGamePlayers = undefined;
	local.liveSimRatingsStatsPopoverPlayers = undefined;
	await resetCache();
});

const setupPlayer = async (
	configure?: (p: ReturnType<typeof player.generate>) => void,
) => {
	const p = player.generate(PLAYER.UNDRAFTED, 25, 2020, true, DEFAULT_LEVEL);
	p.pid = 42;
	p.tid = 0;
	p.draft.year = 2019;
	p.ratings = [
		{ ...p.ratings[0]!, season: 2023, ovr: 49, fuzz: 2 },
		{ ...p.ratings[0]!, season: 2024, ovr: 66, fuzz: 2 },
	];
	p.stats = [];
	p.statsTids = [];

	player.addStatsRow(p, 2023, false);
	Object.assign(p.stats.at(-1), {
		gp: 70,
		pts: 1400,
		tpa: 350,
		obpm: 1.2,
		dbpm: 0.9,
	});
	player.addStatsRow(p, 2023, true);
	Object.assign(p.stats.at(-1), {
		gp: 5,
		pts: 120,
		tpa: 25,
		obpm: 5.1,
		dbpm: 3.3,
	});
	player.addStatsRow(p, 2024, false);
	Object.assign(p.stats.at(-1), {
		gp: 30,
		pts: 750,
		tpa: 90,
		obpm: 1.7,
		dbpm: 2.5,
	});

	configure?.(p);
	await resetCache({ players: [p] });
	return p;
};

test("explicit current season with no playoff row never falls back to prior playoffs", async () => {
	const p = await setupPlayer();

	const result = await api.main.ratingsStatsPopoverInfo({
		pid: p.pid!,
		season: 2024,
		playoffsCombined: "playoffs",
	});

	assert.strictEqual(result.hasPlayoffStats, false);
	assert.strictEqual(result.stats.gp, 0);
	assert.strictEqual(result.stats.pts, 0);
	assert.strictEqual(result.stats.tpa, 0);
});

test("explicit historical season returns that season's playoff data and canonical stats", async () => {
	const p = await setupPlayer();

	const result = await api.main.ratingsStatsPopoverInfo({
		pid: p.pid!,
		season: 2023,
		playoffsCombined: "playoffs",
	});

	assert.strictEqual(result.type, 2023);
	assert.strictEqual(result.ratings.season, 2023);
	assert.strictEqual(result.ratings.ovr, 51);
	assert.strictEqual(result.hasPlayoffStats, true);
	assert.strictEqual(result.stats.gp, 5);
	assert.strictEqual(result.stats.pts, 24);
	assert.strictEqual(result.stats.tpa, 5);
	assert.closeTo(result.stats.bpm, 8.4, 0.01);
});

test.each([2024, 2025])(
	"roster player shows current ratings when draft.year is %i",
	async (draftYear) => {
		const p = await setupPlayer((p) => {
			p.draft.year = draftYear;
			// A newly drafted player may have no stats in their new league yet.
			p.stats = [];
		});

		const result = await api.main.ratingsStatsPopoverInfo({ pid: p.pid! });

		assert.strictEqual(result.type, "current");
		assert.strictEqual(result.ratings.season, 2024);
		assert.strictEqual(result.ratings.ovr, 68);
		assert.isUndefined(result.stats.gp);
	},
);

test("2019 Thunder roster uses age 22 and 57 OVR despite the saved draft year", async () => {
	g.setWithoutSavingToDB("season", 2019);
	const p = await setupPlayer((p) => {
		p.firstName = "OG";
		p.lastName = "Anunoby";
		p.srID = "anunoog01";
		p.born.year = 1997;
		p.draft = { ...p.draft, year: 2019, round: 1, pick: 23, tid: 27 };
		p.ratings = [
			{ ...p.ratings[0]!, season: 2017, ovr: 48, fuzz: 0 },
			{ ...p.ratings[1]!, season: 2019, ovr: 57, fuzz: 0 },
		];
		p.stats = [];
	});

	const result = await api.main.ratingsStatsPopoverInfo({ pid: p.pid! });

	assert.strictEqual(result.type, "current");
	assert.strictEqual(result.age, 22);
	assert.strictEqual(result.ratings.season, 2019);
	assert.strictEqual(result.ratings.ovr, 57);
});

test.each([2023, 2024])(
	"historical request for 2023 stays historical when draft.year is %i",
	async (draftYear) => {
		const p = await setupPlayer((p) => {
			p.draft.year = draftYear;
			p.ratings.unshift({ ...p.ratings[0]!, season: 2022, ovr: 35 });
		});

		const result = await api.main.ratingsStatsPopoverInfo({
			pid: p.pid!,
			season: 2023,
		});

		assert.strictEqual(result.type, 2023);
		assert.strictEqual(result.ratings.season, 2023);
		assert.strictEqual(result.ratings.ovr, 51);
		assert.strictEqual(result.stats.gp, 70);
	},
);

test.each([
	[PHASE.REGULAR_SEASON, PLAYER.UNDRAFTED],
	[PHASE.FANTASY_DRAFT, PLAYER.UNDRAFTED_FANTASY_TEMP],
])(
	"prospect in phase %i uses the latest ratings row from their draft year",
	async (phase, tid) => {
		g.setWithoutSavingToDB("phase", phase);
		const p = await setupPlayer((p) => {
			p.tid = tid;
			p.draft.year = 2025;
			p.stats = [];
			p.ratings.push(
				{ ...p.ratings[1]!, season: 2025, ovr: 72 },
				{ ...p.ratings[1]!, season: 2025, ovr: 74 },
			);
		});

		const result = await api.main.ratingsStatsPopoverInfo({
			pid: p.pid!,
			season: 2024,
		});

		assert.strictEqual(result.type, "draft");
		assert.strictEqual(result.ratings.season, 2025);
		assert.strictEqual(result.ratings.ovr, 76);
	},
);

test("Fantasy Draft pool uses current ratings and stats for a temporarily undrafted veteran", async () => {
	g.setWithoutSavingToDB("phase", PHASE.FANTASY_DRAFT);
	const p = await setupPlayer((p) => {
		p.tid = PLAYER.UNDRAFTED;
		p.draft.year = 2024;
	});

	const result = await api.main.ratingsStatsPopoverInfo({ pid: p.pid! });

	assert.strictEqual(result.type, "current");
	assert.strictEqual(result.ratings.season, 2024);
	assert.strictEqual(result.ratings.ovr, 68);
	assert.strictEqual(result.stats.gp, 30);
});

test("career view displays the fuzzed peak ratings and uses the peak season's age", async () => {
	const p = await setupPlayer((p) => {
		p.tid = PLAYER.RETIRED;
		p.ratings.pop();
		p.stats = p.stats.filter((row) => row.season === 2023);
	});

	const result = await api.main.ratingsStatsPopoverInfo({ pid: p.pid! });

	assert.strictEqual(result.type, "career");
	assert.strictEqual(result.ratings.season, 2023);
	assert.strictEqual(result.ratings.ovr, 51);
	assert.strictEqual(result.age, 2023 - p.born.year);
});
