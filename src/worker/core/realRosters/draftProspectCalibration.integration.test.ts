import "fake-indexeddb/auto";
import { deleteDB } from "@dumbmatter/idb";
import { execFileSync } from "node:child_process";
import {
	existsSync,
	mkdirSync,
	mkdtempSync,
	readFileSync,
	rmSync,
	symlinkSync,
	writeFileSync,
} from "node:fs";
import os from "node:os";
import path from "node:path";
import { gunzipSync, gzipSync } from "node:zlib";
import { afterEach, describe, expect, it, vi } from "vitest";
import { PHASE, PLAYER } from "../../../common/constants.ts";
import type { GetLeagueOptionsReal } from "../../../common/types.ts";
import { resetG } from "../../../test/helpers.ts";
import api from "../../api/index.ts";
import Cache, { STORES } from "../../db/Cache.ts";
import { connectLeague, idb } from "../../db/index.ts";
import { g, helpers, local, lock } from "../../util/index.ts";
import { captureSigningContext } from "../capturedContext.ts";
import { league, team } from "../index.ts";
import initRandomDebutsForRandomPlayersLeague from "../league/initRandomDebutsForRandomPlayersLeague.ts";
import developSeason from "../player/developSeason.ts";
import ovr from "../player/ovr.ts";
import updateValues from "../player/updateValues.ts";
import {
	applyLeagueObjectDraftCalibration,
	CALIBRATION_META_KEY,
	FUTURE_CALIBRATION_META_KEY,
	previewLeagueObjectDraftCalibration,
	rollbackLeagueObjectDraftCalibration,
} from "./calibrateSavedDraftProspects.ts";
import {
	DRAFT_PROSPECT_CALIBRATION_CLASSES,
	DRAFT_PROSPECT_CALIBRATION_VERSION,
	DRAFT_RATING_KEYS,
	getCalibratedProspectEntry,
	getCalibratedProspectIds,
	getFutureDraftCalibrationDelta,
	FUTURE_DRAFT_CALIBRATION_VERSION,
	hasSameBaseRatings,
	setDraftProspectCalibrationEnabled,
} from "./draftProspectCalibration.ts";
import getDraftProspects from "./getDraftProspects.ts";
import getLeague from "./getLeague.ts";
import loadDataBasketball from "./loadData.basketball.ts";
import setDraftProspectRatingsBasedOnDraftPosition from "./setDraftProspectRatingsBasedOnDraftPosition.ts";
import updateRandomDebutsForever from "./updateRandomDebutsForever.ts";

const cleanupIds: number[] = [];

const initTestIdbLeague = async (
	season: number,
	realDraftRatings: "rookie" | "draft" = "rookie",
	randomDebutsForever: number | undefined = undefined,
) => {
	resetG();
	g.setWithoutSavingToDB("season", season);
	g.setWithoutSavingToDB("phase", PHASE.PRESEASON);
	g.setWithoutSavingToDB("realDraftRatings", realDraftRatings);
	g.setWithoutSavingToDB("randomDebutsForever", randomDebutsForever);
	g.setWithoutSavingToDB("numActiveTeams", 2);
	const lid = 810_000 + Math.floor(Math.random() * 80_000);
	cleanupIds.push(lid);
	g.setWithoutSavingToDB("lid", lid);
	local.autoSave = true;

	idb.league = await connectLeague(lid);
	idb.cache = new Cache();
	for (const store of STORES) {
		idb.cache._data[store] = {};
		idb.cache._deletes[store] = new Set();
		idb.cache._dirtyRecords[store] = new Set();
		idb.cache._maxIds[store] = -1;
		idb.cache._markDirtyIndexes(store);
	}
	idb.cache._status = "full";
	idb.cache.stopAutoFlush();

	for (const row of helpers.getTeamsDefault().slice(0, 2)) {
		await idb.cache.teams.add(team.generate(row));
	}
	await idb.cache.gameAttributes.put({ key: "season", value: season });
	await idb.cache.gameAttributes.put({ key: "startingSeason", value: season });
	await idb.cache.gameAttributes.put({ key: "phase", value: PHASE.PRESEASON });
	await idb.cache.gameAttributes.put({
		key: "realDraftRatings",
		value: realDraftRatings,
	});
	await idb.cache.gameAttributes.put({ key: "numActiveTeams", value: 2 });
	await idb.cache.flush(undefined, {
		league: idb.league,
		updateLastPlayed: false,
	});
	return lid;
};

afterEach(async () => {
	vi.restoreAllMocks();
	lock.reset();
	setDraftProspectCalibrationEnabled(true);
	if (idb.cache) {
		idb.cache.stopAutoFlush();
	}
	if (idb.league) {
		try {
			idb.league.close();
		} catch {}
	}
	while (cleanupIds.length > 0) {
		const lid = cleanupIds.pop()!;
		await deleteDB(`league${lid}`);
	}
	resetG();
});

describe("draft prospect calibration permanent integration", () => {
	it("applies calibrated 2018-2025 ratings by default in historical leagues without double-nerfing or changing non-targets", async () => {
		const baseOpts: GetLeagueOptionsReal = {
			type: "real",
			season: 2018,
			phase: PHASE.PRESEASON,
			randomDebuts: false,
			randomDebutsKeepCurrent: false,
			realDraftRatings: "rookie",
			realStats: "none",
			includePlayers: true,
		};

		const calibratedLeague = await getLeague(baseOpts);
		setDraftProspectCalibrationEnabled(false);
		const originalLeague = await getLeague(baseOpts);
		setDraftProspectCalibrationEnabled(true);

		const targetSet = new Set(getCalibratedProspectIds());
		expect(targetSet.size).toBe(918);

		const calUndrafted = calibratedLeague.players!.filter(
			(p: any) =>
				p.tid === PLAYER.UNDRAFTED && p.real && p.srID && targetSet.has(p.srID),
		);
		expect(calUndrafted.length).toBe(918);

		for (const p of calUndrafted) {
			const entry = getCalibratedProspectEntry(p.srID)!;
			expect(hasSameBaseRatings(p.ratings[0], entry.ratings)).toBe(true);
		}

		// Spot check no double-nerfing on Zach Edey, Stephon Castle, and alreadySet Cooper Flagg
		const calBySr = new Map(calUndrafted.map((p: any) => [p.srID, p]));
		expect(calBySr.get("edeyza01")!.ratings[0].endu).toBe(25);
		expect(calBySr.get("castlst01")!.ratings[0].stre).toBe(48);
		expect(calBySr.get("flaggco01")!.ratings[0]).toMatchObject(
			getCalibratedProspectEntry("flaggco01")!.ratings,
		);

		// Delayed NBA entrants in 2018-2025 stay in their native class years with real born year
		const harte = calBySr.get("harteis01")!;
		expect(harte.draft.year).toBe(2018);
		expect(harte.born.year).toBe(1998);
		const canc = calBySr.get("cancavl01")!;
		expect(canc.draft.year).toBe(2019);
		const micic = calBySr.get("micicva01")!;
		expect(micic.draft.year).toBe(2023);

		// Active incumbent historical players (<2018) remain bit-identical to original
		const origBySr = new Map(
			originalLeague.players!.map((p: any) => [`${p.srID}:${p.tid}`, p]),
		);
		const lebronCal = calibratedLeague.players!.find(
			(p: any) => p.srID === "jamesle01" && p.tid >= 0,
		);
		const lebronOrig = origBySr.get(`jamesle01:${lebronCal?.tid}`);
		expect(lebronCal).toBeDefined();
		expect(lebronCal!.ratings).toEqual(lebronOrig!.ratings);
	}, 30_000);

	it("preserves calibrated archetype shape before setDraftProspectRatingsBasedOnDraftPosition in Draft Ratings mode", async () => {
		const basketball = await loadDataBasketball();
		const opts: GetLeagueOptionsReal = {
			type: "real",
			season: 2022,
			phase: PHASE.PRESEASON,
			randomDebuts: false,
			randomDebutsKeepCurrent: false,
			realDraftRatings: "draft",
			realStats: "none",
			includePlayers: true,
		};
		const prospects = await getDraftProspects(
			basketball,
			[],
			[],
			[],
			-1,
			0,
			opts,
		);
		const chet = prospects.find((p: any) => p.srID === "holmgch01")!;
		const chetCal = getCalibratedProspectEntry("holmgch01")!;

		// Pick #2 adjusts non-hgt attributes identically to native setDraftProspectRatingsBasedOnDraftPosition on calibrated base
		const expectedDraftRatings = { ...chetCal.ratings };
		setDraftProspectRatingsBasedOnDraftPosition(
			expectedDraftRatings,
			chet.ratings[0].season! - chet.born.year,
			basketball.bios.holmgch01!,
		);
		expect(hasSameBaseRatings(chet.ratings[0], expectedDraftRatings)).toBe(
			true,
		);
		expect(ovr(chet.ratings[0] as any)).toBeGreaterThanOrEqual(52);
	}, 20_000);

	it("handles post-draft same-season historical starts and delayed NBA entrants", async () => {
		const league2018PostDraft = await getLeague({
			type: "real",
			season: 2018,
			phase: PHASE.FREE_AGENCY,
			randomDebuts: false,
			randomDebutsKeepCurrent: false,
			realDraftRatings: "rookie",
			realStats: "none",
			includePlayers: true,
		});

		const doncic = league2018PostDraft.players!.find(
			(p: any) => p.srID === "doncilu01",
		)!;
		expect(doncic.tid).toBeGreaterThanOrEqual(0);
		expect(
			hasSameBaseRatings(
				doncic.ratings[0],
				getCalibratedProspectEntry("doncilu01")!.ratings,
			),
		).toBe(true);

		const harte = league2018PostDraft.players!.find(
			(p: any) => p.srID === "harteis01",
		)!;
		expect(harte.tid).toBeGreaterThanOrEqual(0);
		expect(
			hasSameBaseRatings(
				harte.ratings[0],
				getCalibratedProspectEntry("harteis01")!.ratings,
			),
		).toBe(true);

		const league2023PostDraft = await getLeague({
			type: "real",
			season: 2023,
			phase: PHASE.FREE_AGENCY,
			randomDebuts: false,
			randomDebutsKeepCurrent: false,
			realDraftRatings: "rookie",
			realStats: "none",
			includePlayers: true,
		});
		const micic = league2023PostDraft.players!.find(
			(p: any) => p.srID === "micicva01",
		)!;
		expect(micic.tid).toBeGreaterThanOrEqual(0);
		expect(
			hasSameBaseRatings(
				micic.ratings[0],
				getCalibratedProspectEntry("micicva01")!.ratings,
			),
		).toBe(true);

		// Already-active 2018 draftees in a 2023 post-draft start use untouched 2023 NBA ratings
		const doncic2023 = league2023PostDraft.players!.find(
			(p: any) => p.srID === "doncilu01",
		)!;
		expect(doncic2023.ratings.at(-1)!.season).toBe(2023);
		expect(
			hasSameBaseRatings(
				doncic2023.ratings.at(-1)!,
				getCalibratedProspectEntry("doncilu01")!.ratings,
			),
		).toBe(false);
	}, 30_000);

	it("applies calibration across Random Debuts, updateRandomDebutsForever, and initRandomDebutsForRandomPlayersLeague", async () => {
		const randLeague = await getLeague({
			type: "real",
			season: 2018,
			phase: PHASE.PRESEASON,
			randomDebuts: true,
			randomDebutsKeepCurrent: false,
			realDraftRatings: "rookie",
			realStats: "none",
			includePlayers: true,
		});
		const randTargetProspects = randLeague.players!.filter(
			(p: any) =>
				p.tid === PLAYER.UNDRAFTED &&
				p.srID &&
				getCalibratedProspectEntry(p.srID),
		);
		expect(randTargetProspects.length).toBeGreaterThan(0);
		for (const p of randTargetProspects) {
			expect(
				hasSameBaseRatings(
					p.ratings[0],
					getCalibratedProspectEntry(p.srID)!.ratings,
				),
			).toBe(true);
		}

		await initTestIdbLeague(2005, "rookie", 0);
		const existingSrIds = new Set<string>();
		// Run updateRandomDebutsForever across years until we confirm any matched 2018-2025 prospect
		const basketball = await loadDataBasketball();
		const targetInPool = basketball.bios.doncilu01;
		expect(targetInPool).toBeDefined();
		await updateRandomDebutsForever(2006, 0, captureSigningContext());
		const addedProspects = (await idb.cache.players.getAll()).filter(
			(p) =>
				p.tid === PLAYER.UNDRAFTED &&
				p.srID &&
				getCalibratedProspectEntry(p.srID),
		);
		for (const p of addedProspects) {
			existingSrIds.add(p.srID!);
			expect(
				hasSameBaseRatings(
					p.ratings[0],
					getCalibratedProspectEntry(p.srID)!.ratings,
				),
			).toBe(true);
		}

		// Also verify initRandomDebutsForRandomPlayersLeague draft prospects get calibrated
		const rdpPlayers = await initRandomDebutsForRandomPlayersLeague({
			activeTids: [0, 1],
			basketball,
			players: [],
			numActiveTeams: 2,
			phase: PHASE.PRESEASON,
			season: 2020,
			realDraftRatings: "rookie",
		});
		const rdpProspect = rdpPlayers.find(
			(p: any) =>
				p.tid === PLAYER.UNDRAFTED &&
				p.srID &&
				getCalibratedProspectEntry(p.srID),
		);
		expect(rdpProspect).toBeDefined();
		expect(
			hasSameBaseRatings(
				rdpProspect!.ratings[0],
				getCalibratedProspectEntry(rdpProspect!.srID)!.ratings,
			),
		).toBe(true);
	}, 30_000);

	it("keeps real-player-data RPD targets untouched when developSeason runs with RPD=1", async () => {
		const basketball = await loadDataBasketball();
		const calWemby = getCalibratedProspectEntry("wembavi01")!;
		const simRatings: any = { ...calWemby.ratings, season: 2024 };
		const prevRpdPot = Object.hasOwn(g, "rpdPot") ? g.get("rpdPot") : undefined;
		const prevRpd = Object.hasOwn(g, "realPlayerDeterminism")
			? g.get("realPlayerDeterminism")
			: undefined;
		g.setWithoutSavingToDB("rpdPot", false);
		g.setWithoutSavingToDB("realPlayerDeterminism", 1);
		try {
			// Age 21 corresponds to Wemby's 2025 season row (born 2004 + 21 = 2025)
			await developSeason(simRatings, 21, "wembavi01", 0, false);
			const target2025 = basketball.ratings.find(
				(row) => row.slug === "wembavi01" && row.season === 2025,
			)!;
			for (const key of DRAFT_RATING_KEYS) {
				if (key !== "hgt") {
					expect(simRatings[key]).toBe(target2025[key]);
				}
			}
		} finally {
			if (prevRpdPot !== undefined) {
				g.setWithoutSavingToDB("rpdPot", prevRpdPot);
			}
			if (prevRpd !== undefined) {
				g.setWithoutSavingToDB("realPlayerDeterminism", prevRpd);
			}
		}
	});
});

describe("existing save batch calibration (cloned real_saves + live IDB Worker API)", () => {
	it.runIf(
		existsSync(
			path.resolve(
				process.cwd(),
				"real_saves/BBGM_League_7_2018_preseason.json.gz",
			),
		),
	)(
		"previews, applies cleanly preserving fuzz/pid/age/locked/manual, is idempotent, and rolls back cleanly on cloned 2018 save",
		async () => {
			const gz = readFileSync(
				path.resolve(
					process.cwd(),
					"real_saves/BBGM_League_7_2018_preseason.json.gz",
				),
			);
			const clonedSave = JSON.parse(gunzipSync(gz).toString("utf8"));

			// Lock Mitchell Robinson & manually edit Luka Doncic on the in-memory copy
			const lockedTarget = clonedSave.players.find(
				(p: any) => p.srID === "robinmi01",
			);
			const manualTarget = clonedSave.players.find(
				(p: any) => p.srID === "doncilu01",
			);
			const normalTarget = clonedSave.players.find(
				(p: any) => p.srID === "flaggco01",
			);
			const legacyTarget = clonedSave.players.find(
				(p: any) => p.srID === "hinsobl01",
			);
			const veteranNonTarget = clonedSave.players.find(
				(p: any) => p.srID === "jamesle01",
			);

			lockedTarget.ratings.at(-1).locked = true;
			const origLukaTp = manualTarget.ratings.at(-1).tp;
			manualTarget.ratings.at(-1).tp = Math.min(100, origLukaTp + 12);

			const lockedSnapshot = structuredClone(lockedTarget);
			const manualSnapshot = structuredClone(manualTarget);
			const vetSnapshot = structuredClone(veteranNonTarget);
			const preApplyFlagg = structuredClone(normalTarget);

			const mbeng = clonedSave.players.find((p: any) => p.srID === "mbengbe01");
			const smith = clonedSave.players.find((p: any) => p.srID === "smithma02");
			const mbengSnapshot = structuredClone(mbeng);
			const smithSnapshot = structuredClone(smith);

			const previewBefore =
				await previewLeagueObjectDraftCalibration(clonedSave);
			expect(previewBefore.summary.calibrationVersion).toBe(
				DRAFT_PROSPECT_CALIBRATION_VERSION,
			);
			expect(previewBefore.summary.matchedProspects).toBe(913);
			expect(previewBefore.summary.skippedLocked).toBe(1);
			// Includes 1 explicit Luka edit + 2 legacy uniform non-hgt shift rows (mbengbe01, smithma02) no longer treated as safe baseline
			expect(previewBefore.summary.skippedManual).toBe(3);
			expect(
				previewBefore.summary.ready +
					previewBefore.summary.skippedAlreadyCalibrated,
			).toBe(909);
			expect(previewBefore.summary.ready).toBeGreaterThan(650);
			expect(previewBefore.summary.hasRollbackBackup).toBe(false);
			// Preview must not mutate normalTarget
			expect(normalTarget).toEqual(preApplyFlagg);

			const applyRes = await applyLeagueObjectDraftCalibration(clonedSave);
			expect(applyRes.updatedCount).toBe(previewBefore.summary.ready);
			expect(applyRes.skippedPids.locked).toEqual([lockedTarget.pid]);
			expect(applyRes.skippedPids.manual).toEqual(
				expect.arrayContaining([manualTarget.pid, mbeng.pid, smith.pid]),
			);
			expect(applyRes.skippedPids.manual.length).toBe(3);
			expect(applyRes.summary.ready).toBe(0);
			expect(applyRes.summary.hasRollbackBackup).toBe(true);

			// Locked, manual, uniform-shift unknown, and non-target players untouched
			expect(lockedTarget).toEqual(lockedSnapshot);
			expect(manualTarget).toEqual(manualSnapshot);
			expect(mbeng).toEqual(mbengSnapshot);
			expect(smith).toEqual(smithSnapshot);
			expect(veteranNonTarget).toEqual(vetSnapshot);

			// Normal + legacy targets updated with preserved pid/born/fuzz/draft.year & native derived values
			expect(normalTarget.pid).toBe(preApplyFlagg.pid);
			expect(normalTarget.born).toEqual(preApplyFlagg.born);
			expect(normalTarget.draft.year).toBe(preApplyFlagg.draft.year);
			expect(normalTarget.ratings.at(-1).fuzz).toBe(
				preApplyFlagg.ratings.at(-1).fuzz,
			);
			expect(
				hasSameBaseRatings(
					normalTarget.ratings.at(-1),
					getCalibratedProspectEntry("flaggco01")!.ratings,
				),
			).toBe(true);
			expect(
				hasSameBaseRatings(
					legacyTarget.ratings.at(-1),
					getCalibratedProspectEntry("hinsobl01")!.ratings,
				),
			).toBe(true);
			expect(normalTarget.ratings.at(-1).ovr).toBe(normalTarget.draft.ovr);
			expect(normalTarget.ratings.at(-1).pot).toBe(normalTarget.draft.pot);
			expect(Number.isFinite(normalTarget.valueFuzz)).toBe(true);

			// Idempotency
			const secondApply = await applyLeagueObjectDraftCalibration(clonedSave);
			expect(secondApply.updatedCount).toBe(0);
			expect(secondApply.summary.skippedAlreadyCalibrated).toBe(909);
			expect(secondApply.rollbackManifest).toEqual(applyRes.rollbackManifest);

			// Rollback restores exact pre-calibration state and cleans up metadata
			const rollbackRes =
				await rollbackLeagueObjectDraftCalibration(clonedSave);
			expect(rollbackRes.restoredCount).toBe(applyRes.updatedCount);
			expect(rollbackRes.remainingBackupCount).toBe(0);
			expect(normalTarget).toEqual(preApplyFlagg);
			const storedAfterRollback = Array.isArray(clonedSave.gameAttributes)
				? clonedSave.gameAttributes.find(
						(row: any) => row.key === CALIBRATION_META_KEY,
					)
				: clonedSave.gameAttributes[CALIBRATION_META_KEY];
			expect(storedAfterRollback).toBeUndefined();

			const secondRollback =
				await rollbackLeagueObjectDraftCalibration(clonedSave);
			expect(secondRollback.restoredCount).toBe(0);
		},
		60_000,
	);

	it.runIf(
		existsSync(
			path.resolve(
				process.cwd(),
				"real_saves/BBGM_League_9_2022_re_sign_players.json.gz",
			),
		),
	)(
		"updates only undrafted prospects on cloned 2022 mid-save while keeping all drafted players identical",
		async () => {
			const gz = readFileSync(
				path.resolve(
					process.cwd(),
					"real_saves/BBGM_League_9_2022_re_sign_players.json.gz",
				),
			);
			const clonedSave = JSON.parse(gunzipSync(gz).toString("utf8"));

			const draftedBefore = structuredClone(
				clonedSave.players.filter((p: any) => p.tid !== PLAYER.UNDRAFTED),
			);
			const wembyBefore = structuredClone(
				clonedSave.players.find((p: any) => p.srID === "wembavi01"),
			);

			const preview2022 = await previewLeagueObjectDraftCalibration(clonedSave);
			const res = await applyLeagueObjectDraftCalibration(clonedSave);
			expect(res.updatedCount).toBe(preview2022.summary.ready);
			expect(
				res.updatedCount + preview2022.summary.skippedAlreadyCalibrated,
			).toBe(333);
			expect(res.summary.skippedDrafted).toBe(585);

			const draftedAfter = clonedSave.players.filter(
				(p: any) => p.tid !== PLAYER.UNDRAFTED,
			);
			expect(draftedAfter).toEqual(draftedBefore);

			const wembyAfter = clonedSave.players.find(
				(p: any) => p.srID === "wembavi01",
			);
			expect(wembyAfter.ratings.at(-1).fuzz).toBe(
				wembyBefore.ratings.at(-1).fuzz,
			);
			expect(
				hasSameBaseRatings(
					wembyAfter.ratings.at(-1),
					getCalibratedProspectEntry("wembavi01")!.ratings,
				),
			).toBe(true);

			const rollback = await rollbackLeagueObjectDraftCalibration(clonedSave);
			expect(rollback.restoredCount).toBe(res.updatedCount);
			expect(
				clonedSave.players.find((p: any) => p.srID === "wembavi01"),
			).toEqual(wembyBefore);
		},
		45_000,
	);

	it("works end-to-end via Worker API (preview, apply, idempotency, rollback) and imports all 8 standalone JSONs", async () => {
		await initTestIdbLeague(2018, "rookie");

		// Seed uncalibrated 2018-2025 draft prospects in IDB
		setDraftProspectCalibrationEnabled(false);
		const basketball = await loadDataBasketball();
		const prospects = await getDraftProspects(basketball, [], [], [], 0, 0, {
			type: "real",
			season: 2018,
			phase: PHASE.PRESEASON,
			randomDebuts: false,
			randomDebutsKeepCurrent: false,
			realDraftRatings: "rookie",
			realStats: "none",
			includePlayers: true,
		});
		setDraftProspectCalibrationEnabled(true);

		for (const p of prospects.slice(0, 60) as any[]) {
			const r = p.ratings[0];
			r.fuzz = 1.25;
			r.ovr = ovr(r);
			r.pot = r.ovr + 10;
			r.skills = [];
			r.pos = p.pos;
			p.stats = p.stats ?? [];
			p.salaries = p.salaries ?? [];
			p.awards = p.awards ?? [];
			p.injuries = p.injuries ?? [];
			p.contract = p.contract ?? { amount: 1500, exp: 2018 };
			p.draft.ovr = r.ovr;
			p.draft.pot = r.pot;
			p.draft.skills = [];
			await updateValues(p as any);
			await idb.cache.players.add(p as any);
		}
		await idb.cache.flush(undefined, {
			league: idb.league,
			updateLastPlayed: false,
		});

		const pre = await api.main.previewDraftProspectCalibration();
		expect(pre.summary.ready).toBeGreaterThan(0);

		const applied = await api.main.applyDraftProspectCalibration();
		expect(applied.updatedCount).toBe(pre.summary.ready);

		const idem = await api.main.applyDraftProspectCalibration();
		expect(idem.updatedCount).toBe(0);

		const rolled = await api.main.rollbackDraftProspectCalibration();
		expect(rolled.restoredCount).toBe(applied.updatedCount);

		// Verify all 8 standalone deliverable JSON files import cleanly via handleUploadedDraftClass
		const expectedCounts = new Map([
			[2018, 106],
			[2019, 138],
			[2020, 101],
			[2021, 141],
			[2022, 99],
			[2023, 109],
			[2024, 110],
			[2025, 114],
		]);
		// The standalone 2018–2025 deliverables live in the separate research archive,
		// and are intentionally not copied into the code repository's CI checkout.
		const legacyDeliverablesDir = path.resolve(
			process.cwd(),
			"analysis/draft-class-calibration/deliverables/draft_classes",
		);
		if (
			DRAFT_PROSPECT_CALIBRATION_CLASSES.every((yr) =>
				existsSync(path.join(legacyDeliverablesDir, `${yr}.json`)),
			)
		) {
			for (const yr of DRAFT_PROSPECT_CALIBRATION_CLASSES) {
				const filePath = path.resolve(
					process.cwd(),
					`analysis/draft-class-calibration/deliverables/draft_classes/${yr}.json`,
				);
				expect(existsSync(filePath)).toBe(true);
				const rawBytes = readFileSync(filePath);
				expect(
					rawBytes.subarray(0, 3).equals(Buffer.from([0xef, 0xbb, 0xbf])),
				).toBe(false);
				const uploadedFile = JSON.parse(rawBytes.toString("utf8"));
				await api.main.handleUploadedDraftClass({
					uploadedFile,
					draftYear: yr,
				});
				const loadedForYear = (await idb.cache.players.getAll()).filter(
					(p) => p.tid === PLAYER.UNDRAFTED && p.draft.year === yr,
				);
				const expectedSrIds = new Set(
					uploadedFile.players.map((p: any) => p.srID),
				);
				const extraRows = loadedForYear
					.filter((p) => !expectedSrIds.has(p.srID))
					.map((p: any) => ({
						pid: p.pid,
						srID: p.srID,
						name: p.name,
						draftYear: p.draft.year,
						retiredYear: p.retiredYear,
					}));
				expect(extraRows).toEqual([]);
				expect(loadedForYear.length).toBe(expectedCounts.get(yr));
				for (const p of loadedForYear) {
					const entry = getCalibratedProspectEntry(p.srID);
					expect(entry).toBeDefined();
					expect(hasSameBaseRatings(p.ratings[0], entry!.ratings)).toBe(true);
				}
			}
		}
	}, 60_000);
});

describe("hardening: rollback ownership, conflict detection, concurrency, persistence, CLI, and RPD updates", () => {
	it("uses a separate future-calibration version and overlays verified 2026 growth rows", async () => {
		const entry = getFutureDraftCalibrationDelta("dp_2026_aday_mara")!;
		const first: any = {
			...entry.baseline,
			season: 2026,
			ovr: 40,
			pot: 55,
			skills: [],
			pos: "C",
			fuzz: 1,
		};
		const current: any = {
			...entry.growthBaseline!,
			season: 2027,
			ovr: 44,
			pot: 58,
			skills: [],
			pos: "C",
			fuzz: 1,
		};
		const save: any = {
			startingSeason: 2027,
			teams: [{ tid: 0, abbrev: "T0", name: "Team0", disabled: false }],
			gameAttributes: {
				season: 2027,
				startingSeason: 2027,
				realDraftRatings: "rookie",
			},
			players: [
				{
					pid: 501,
					srID: "dp_2026_aday_mara",
					name: "Aday Mara",
					real: true,
					tid: 0,
					pos: "C",
					born: { year: 2005, loc: "Spain" },
					draft: {
						year: 2026,
						round: 1,
						pick: 1,
						tid: 0,
						originalTid: 0,
						skills: [],
					},
					ratings: [first, current],
					stats: [{ season: 2026, tid: 0, gp: 1 }],
					contract: { amount: 1000, exp: 2028 },
				},
			],
		};
		const preview = await previewLeagueObjectDraftCalibration(save, {
			calibrationVersion: FUTURE_DRAFT_CALIBRATION_VERSION,
		});
		expect(preview.summary.calibrationVersion).toBe(
			FUTURE_DRAFT_CALIBRATION_VERSION,
		);
		expect({
			ready: preview.summary.ready,
			item: preview.items[0],
		}).toMatchObject({
			ready: 1,
			item: { reason: "verified_growth_delta_overlay" },
		});
		expect(preview.items[0]?.reason).toBe("verified_growth_delta_overlay");
		expect(
			preview.items[0]?.diffs.find((diff) => diff.key === "stre")?.after,
		).toBe(helpers.bound(current.stre + (entry.deltas.stre ?? 0), 0, 100));
		expect(save.players[0].contract.amount).toBe(1000);
		expect(save.players[0].stats[0].gp).toBe(1);
		const beforeNonRating = {
			tid: save.players[0].tid,
			draft: structuredClone(save.players[0].draft),
			stats: structuredClone(save.players[0].stats),
			contract: structuredClone(save.players[0].contract),
		};
		const options = { calibrationVersion: FUTURE_DRAFT_CALIBRATION_VERSION };
		const applied = await applyLeagueObjectDraftCalibration(save, options);
		expect(applied.updatedCount).toBe(1);
		expect(save.gameAttributes[FUTURE_CALIBRATION_META_KEY]).toBeDefined();
		expect(save.gameAttributes[CALIBRATION_META_KEY]).toBeUndefined();
		expect(save.players[0].ratings[1].stre).toBe(
			helpers.bound(current.stre + (entry.deltas.stre ?? 0), 0, 100),
		);
		const reapplied = await applyLeagueObjectDraftCalibration(save, options);
		expect(reapplied.updatedCount).toBe(0);
		save.gameAttributes[FUTURE_CALIBRATION_META_KEY].appliedVersion =
			"2026-2028-v0.1-delta1";
		const rolledBack = await rollbackLeagueObjectDraftCalibration(
			save,
			undefined,
			options,
		);
		expect(rolledBack.restoredCount).toBe(1);
		expect(save.players[0].ratings[1].stre).toBe(current.stre);
		expect(save.players[0].tid).toBe(beforeNonRating.tid);
		expect(save.players[0].draft).toEqual(beforeNonRating.draft);
		expect(save.players[0].stats).toEqual(beforeNonRating.stats);
		expect(save.players[0].contract).toEqual(beforeNonRating.contract);
		expect(save.gameAttributes[FUTURE_CALIBRATION_META_KEY]).toBeUndefined();
		const manuallyEdited2026 = structuredClone(save);
		manuallyEdited2026.players = [
			{
				pid: 501,
				srID: "dp_2026_aday_mara",
				name: "Aday Mara",
				real: true,
				tid: 0,
				pos: "C",
				born: { year: 2005, loc: "Spain" },
				draft: {
					year: 2026,
					round: 1,
					pick: 1,
					tid: 0,
					originalTid: 0,
					skills: [],
				},
				ratings: [first, { ...current, tp: current.tp + 1 }],
				stats: [],
			},
		];
		manuallyEdited2026.gameAttributes.season = 2027;
		const growthEditPreview = await previewLeagueObjectDraftCalibration(
			manuallyEdited2026,
			options,
		);
		expect(growthEditPreview.summary.ready).toBe(0);
		expect(growthEditPreview.items[0]?.reason).toBe(
			"future_baseline_or_growth_history_mismatch",
		);

		const futurePlayers = [
			[2027, "dp_2027_aaron_bradshaw", 601],
			[2028, "dp_2028_cj_rosser", 602],
		].map(([year, srID, pid]) => {
			const futureEntry = getFutureDraftCalibrationDelta(srID as string)!;
			return {
				pid,
				srID,
				name: srID,
				real: true,
				tid: PLAYER.UNDRAFTED,
				pos: "G",
				born: { year: (year as number) - 19, loc: "USA" },
				draft: {
					year,
					round: 0,
					pick: 0,
					tid: -1,
					originalTid: -1,
					skills: [],
				},
				ratings: [
					{
						...futureEntry.baseline,
						season: year,
						ovr: 40,
						pot: 55,
						skills: [],
						pos: "G",
						fuzz: 1,
					},
				],
				stats: [],
			};
		});
		save.players = futurePlayers;
		save.gameAttributes.season = 2027;
		const futurePreview = await previewLeagueObjectDraftCalibration(
			save,
			options,
		);
		expect({
			ready: futurePreview.summary.ready,
			items: futurePreview.items.map(({ srID, status, reason }) => ({
				srID,
				status,
				reason,
			})),
		}).toEqual({
			ready: 2,
			items: futurePlayers.map((p) => ({
				srID: p.srID,
				status: "ready",
				reason: "exact_future_baseline",
			})),
		});
		expect(
			futurePreview.items.every(
				(item) => item.reason === "exact_future_baseline",
			),
		).toBe(true);
		futurePlayers[0].ratings[0].tp += 1;
		const manualPreview = await previewLeagueObjectDraftCalibration(
			save,
			options,
		);
		expect(
			manualPreview.items.find((item) => item.srID === futurePlayers[0].srID)
				?.status,
		).toBe("skipped_manual");
		const wrongDraftYearSave = structuredClone(save);
		wrongDraftYearSave.players = [structuredClone(futurePlayers[0])];
		wrongDraftYearSave.players[0].draft.year = 2026;
		const wrongDraftYearPreview = await previewLeagueObjectDraftCalibration(
			wrongDraftYearSave,
			options,
		);
		expect(wrongDraftYearPreview.items[0]?.status).toBe("skipped_manual");
		expect(wrongDraftYearPreview.items[0]?.reason).toBe(
			"future_baseline_or_growth_history_mismatch",
		);
	});

	const makeSaveWithProspect = (
		srID: string,
		season: number,
		fuzz: number,
		pid: number,
		shiftNonHgt = 0,
	) => {
		const entry = getCalibratedProspectEntry(srID)!;
		const r: any = {
			...entry.baseline,
			season,
			ovr: 45,
			pot: 65,
			skills: [],
			pos: "G",
			fuzz,
		};
		if (shiftNonHgt !== 0) {
			for (const k of DRAFT_RATING_KEYS) {
				if (k !== "hgt") {
					r[k] = helpers.bound(r[k] + shiftNonHgt, 0, 100);
				}
			}
		}
		return {
			startingSeason: season,
			teams: [{ tid: 0, abbrev: "T0", name: "Team0", disabled: false }],
			gameAttributes: {
				season,
				startingSeason: season,
				phase: PHASE.PRESEASON,
				realDraftRatings: "rookie",
			},
			players: [
				{
					pid,
					srID,
					name: entry.name,
					real: true,
					tid: PLAYER.UNDRAFTED,
					pos: "G",
					born: { year: season - 19, loc: "USA" },
					draft: {
						tid: -1,
						originalTid: -1,
						round: 0,
						pick: 0,
						year: season,
						ovr: 45,
						pot: 65,
						skills: [],
					},
					ratings: [r],
					stats: [],
					salaries: [],
					awards: [],
					injuries: [],
					value: 10,
					valueNoPot: 5,
					valueFuzz: 10,
					valueNoPotFuzz: 5,
				},
			],
		};
	};

	it("rejects uniform_rpd_shift in rookie mode without forceOverwriteManual", async () => {
		const saveUniform = makeSaveWithProspect("castlst01", 2024, 0.5, 10, -4);
		const pre = await previewLeagueObjectDraftCalibration(saveUniform);
		expect(pre.summary.ready).toBe(0);
		expect(pre.summary.skippedManual).toBe(1);
		expect(pre.items[0]!.reason).toBe("uniform_shift_unverified");

		const res = await applyLeagueObjectDraftCalibration(saveUniform);
		expect(res.updatedCount).toBe(0);
		expect(saveUniform.players[0]!.ratings[0]!.stre).toBe(
			helpers.bound(
				getCalibratedProspectEntry("castlst01")!.baseline.stre - 4,
				0,
				100,
			),
		);

		const forced = await applyLeagueObjectDraftCalibration(saveUniform, {
			forceOverwriteManual: true,
		});
		expect(forced.updatedCount).toBe(1);
		expect(
			hasSameBaseRatings(
				saveUniform.players[0]!.ratings[0]!,
				getCalibratedProspectEntry("castlst01")!.ratings,
			),
		).toBe(true);
	});

	it("rejects cross-save manifests, never falls back silently to mismatched ratings rows, and skips post-calibration edits", async () => {
		const saveA = makeSaveWithProspect("castlst01", 2024, 0.123456, 10);
		saveA.players.push(
			makeSaveWithProspect("edeyza01", 2024, 0.222222, 11).players[0]!,
		);
		const saveB = makeSaveWithProspect("castlst01", 2024, 0.987654, 10);
		saveB.players.push(
			makeSaveWithProspect("edeyza01", 2024, 0.888888, 11).players[0]!,
		);

		const applyA = await applyLeagueObjectDraftCalibration(saveA);
		expect(applyA.updatedCount).toBe(2);

		// Uncalibrated saveB must reject manifest from saveA
		await expect(
			rollbackLeagueObjectDraftCalibration(saveB, applyA.rollbackManifest),
		).rejects.toThrow(/manifest/i);

		// Independently calibrated saveB must also reject saveA's manifest (archiveToken & fingerprint differ)
		await applyLeagueObjectDraftCalibration(saveB);
		const saveBBeforeReject = structuredClone(saveB);
		await expect(
			rollbackLeagueObjectDraftCalibration(saveB, applyA.rollbackManifest),
		).rejects.toThrow(/archivetoken|fingerprint/i);
		expect(saveB).toEqual(saveBBeforeReject);

		// Post-calibration manual edit on castlst01 must be detected & skipped, while untouched edeyza01 rolls back
		const castleInA = saveA.players[0]!;
		const origCastleTp = castleInA.ratings[0]!.tp;
		castleInA.ratings[0]!.tp = Math.min(100, origCastleTp + 10);
		const editedCastleSnap = structuredClone(castleInA);

		const rbPartial = await rollbackLeagueObjectDraftCalibration(saveA);
		expect(rbPartial.restoredCount).toBe(1);
		expect(rbPartial.restoredPids).toEqual([11]);
		expect(rbPartial.skippedManualPids).toEqual([10]);
		expect(rbPartial.conflicts).toEqual([
			expect.objectContaining({
				pid: 10,
				srID: "castlst01",
				reason: "post_calibration_modified",
			}),
		]);
		expect(castleInA).toEqual(editedCastleSnap);
		expect(rbPartial.remainingBackupCount).toBe(1);

		// Never silently fall back to ratings.at(-1) when ratingsIndex/season mismatches, or when srID mismatches
		const saveMismatch = makeSaveWithProspect("castlst01", 2024, 0.333333, 10);
		const edeySnap = makeSaveWithProspect("edeyza01", 2024, 0.444444, 11)
			.players[0]!;
		saveMismatch.players.push(edeySnap);
		const applyM = await applyLeagueObjectDraftCalibration(saveMismatch);
		// Add a newer season row and shift season on stored row so [0] no longer matches backup.season
		const mismatchP0 = saveMismatch.players[0]!;
		const rowClone = structuredClone(mismatchP0.ratings[0]!);
		rowClone.season = 2024;
		mismatchP0.ratings[0]!.season = 2023;
		mismatchP0.ratings.push(rowClone);
		// Also tamper srID on pid 11 in state (same archiveToken/fingerprint, mismatched player identity)
		const mismatchState = structuredClone(applyM.rollbackManifest!);
		mismatchState.backups["11"]!.srID = "wrongsr01";
		saveMismatch.gameAttributes = writeStateForTest(
			saveMismatch.gameAttributes,
			mismatchState,
		);

		const rbMismatch = await rollbackLeagueObjectDraftCalibration(saveMismatch);
		expect(rbMismatch.restoredCount).toBe(0);
		expect(rbMismatch.skippedMismatchedPids).toEqual([10, 11]);
		expect(rbMismatch.conflicts.map((c) => c.reason).sort()).toEqual([
			"ratings_row_mismatch",
			"srID_mismatch",
		]);
	});

	it("enforces lock, context-switch, and atomic rollback-on-flush-failure guards on live IDB", async () => {
		const seedProspectsIntoIdb = async (lidSeason = 2018) => {
			await initTestIdbLeague(lidSeason, "rookie");
			setDraftProspectCalibrationEnabled(false);
			const basketball = await loadDataBasketball();
			const prospects = await getDraftProspects(basketball, [], [], [], 0, 0, {
				type: "real",
				season: lidSeason,
				phase: PHASE.PRESEASON,
				randomDebuts: false,
				randomDebutsKeepCurrent: false,
				realDraftRatings: "rookie",
				realStats: "none",
				includePlayers: true,
			});
			setDraftProspectCalibrationEnabled(true);
			for (const p of prospects.slice(0, 12) as any[]) {
				const r = p.ratings[0];
				r.fuzz = 0.75;
				r.ovr = ovr(r);
				r.pot = r.ovr + 8;
				r.skills = [];
				r.pos = p.pos;
				p.stats = [];
				p.salaries = [];
				p.awards = [];
				p.injuries = [];
				p.contract = { amount: 1500, exp: lidSeason };
				p.draft.ovr = r.ovr;
				p.draft.pot = r.pot;
				p.draft.skills = [];
				await updateValues(p);
				await idb.cache.players.add(p);
			}
			await idb.cache.flush(undefined, {
				league: idb.league,
				updateLastPlayed: false,
			});
		};

		await seedProspectsIntoIdb(2018);

		// Active locks must block apply & rollback cleanly
		for (const lockName of ["gameSim", "newPhase", "drafting"] as const) {
			await lock.set(lockName, true);
			await expect(api.main.applyDraftProspectCalibration()).rejects.toThrow();
			await expect(
				api.main.rollbackDraftProspectCalibration(undefined),
			).rejects.toThrow();
			await lock.set(lockName, false);
		}

		// League context switch mid-flight must abort before committing any writes
		const playersBeforeSwitch = structuredClone(
			await idb.cache.players.getAll(),
		);
		const origGetAll = idb.cache.players.getAll.bind(idb.cache.players);
		vi.spyOn(idb.cache.players, "getAll").mockImplementationOnce(async () => {
			const res = await origGetAll();
			g.setWithoutSavingToDB("lid", 999_999);
			return res;
		});
		await expect(api.main.applyDraftProspectCalibration()).rejects.toThrow(
			/active league changed/i,
		);
		g.setWithoutSavingToDB("lid", cleanupIds.at(-1)!);
		expect(await idb.cache.players.getAll()).toEqual(playersBeforeSwitch);

		// Flush failure mid-commit must restore pre-commit cache state cleanly with no partial update
		vi.spyOn(idb.cache, "flush").mockRejectedValueOnce(
			new Error("disk flush error"),
		);
		await expect(api.main.applyDraftProspectCalibration()).rejects.toThrow(
			/disk flush error/,
		);
		expect(await idb.cache.players.getAll()).toEqual(playersBeforeSwitch);
		expect(
			await idb.cache.gameAttributes.get(CALIBRATION_META_KEY),
		).toBeUndefined();
	}, 45_000);

	it("persists calibration and cleanly rolls back after full IDB close and cold reload", async () => {
		const lid = await initTestIdbLeague(2018, "rookie");
		setDraftProspectCalibrationEnabled(false);
		const basketball = await loadDataBasketball();
		const prospects = await getDraftProspects(basketball, [], [], [], 0, 0, {
			type: "real",
			season: 2018,
			phase: PHASE.PRESEASON,
			randomDebuts: false,
			randomDebutsKeepCurrent: false,
			realDraftRatings: "rookie",
			realStats: "none",
			includePlayers: true,
		});
		setDraftProspectCalibrationEnabled(true);

		const targetIds: number[] = [];
		for (const p of prospects.slice(0, 20) as any[]) {
			const r = p.ratings[0];
			r.fuzz = -0.625;
			r.ovr = ovr(r);
			r.pot = r.ovr + 10;
			r.skills = [];
			r.pos = p.pos;
			p.stats = [];
			p.salaries = [];
			p.awards = [];
			p.injuries = [];
			p.contract = { amount: 1500, exp: 2018 };
			p.draft.ovr = r.ovr;
			p.draft.pot = r.pot;
			p.draft.skills = [];
			await updateValues(p);
			await idb.cache.players.add(p);
			targetIds.push(p.pid);
		}
		await idb.cache.flush(undefined, {
			league: idb.league,
			updateLastPlayed: false,
		});

		const initialSnapshot = structuredClone(await idb.cache.players.getAll());

		// Cold reload helper: closes DB, clears memory/g, reopens from IndexedDB
		const coldReload = async () => {
			idb.cache.stopAutoFlush();
			idb.league.close();
			resetG();
			g.setWithoutSavingToDB("lid", lid);
			local.autoSave = true;
			idb.league = await connectLeague(lid);
			idb.cache = new Cache();
			await idb.cache.fill();
			await league.loadGameAttributes();
		};

		await coldReload();
		const applied = await api.main.applyDraftProspectCalibration();
		expect(applied.updatedCount).toBeGreaterThan(0);

		// Reload after apply: confirm calibrated values & backup persisted in IDB
		await coldReload();
		const reloadedPreview = await api.main.previewDraftProspectCalibration();
		expect(reloadedPreview.summary.ready).toBe(0);
		expect(reloadedPreview.summary.hasRollbackBackup).toBe(true);
		expect(reloadedPreview.summary.backupCount).toBe(applied.updatedCount);

		const rb = await api.main.rollbackDraftProspectCalibration();
		expect(rb.restoredCount).toBe(applied.updatedCount);
		expect(rb.remainingBackupCount).toBe(0);

		// Reload after rollback: confirm exact restoration persisted in IDB
		await coldReload();
		const playersAfterColdRollback = await idb.cache.players.getAll();
		expect(playersAfterColdRollback).toEqual(initialSnapshot);
		expect(
			await idb.cache.gameAttributes.get(CALIBRATION_META_KEY),
		).toBeUndefined();
	}, 45_000);

	it("protects real_saves (including symlinks), same-path, and existing target files in CLI", () => {
		const tmpDir = mkdtempSync(path.join(os.tmpdir(), "bbgm-cli-safety-"));
		const realSavesDir = path.resolve(process.cwd(), "real_saves");
		mkdirSync(realSavesDir, { recursive: true });
		const dummySavePath = path.join(tmpDir, "copy.json.gz");
		const existingDest = path.join(tmpDir, "already_exists.json.gz");
		const symlinkIntoRealSaves = path.join(tmpDir, "link_to_real_saves");
		try {
			const minimalSave = {
				startingSeason: 2018,
				teams: [{ tid: 0, abbrev: "T0", name: "Team0", disabled: false }],
				gameAttributes: { season: 2018, phase: 0, realDraftRatings: "rookie" },
				players: [],
			};
			writeFileSync(dummySavePath, gzipSync(JSON.stringify(minimalSave)));
			writeFileSync(existingDest, "occupied");
			symlinkSync(realSavesDir, symlinkIntoRealSaves);

			const runCli = (args: string[]) => {
				try {
					execFileSync(
						process.execPath,
						["tools/calibrate-draft-save.mjs", ...args],
						{ cwd: process.cwd(), stdio: "pipe", encoding: "utf8" },
					);
					return { status: 0, stderr: "" };
				} catch (error: any) {
					return {
						status: error.status ?? 1,
						stderr: String(error.stderr ?? ""),
					};
				}
			};

			// 1. Direct real_saves write blocked (--out and --manifest)
			const r1 = runCli([
				"--mode",
				"apply",
				"--input",
				dummySavePath,
				"--out",
				"real_saves/blocked_out.json.gz",
			]);
			expect(r1.status).not.toBe(0);
			expect(r1.stderr).toMatch(/real_saves/i);

			const r2 = runCli([
				"--mode",
				"apply",
				"--input",
				dummySavePath,
				"--out",
				path.join(tmpDir, "ok_out.json.gz"),
				"--manifest",
				"real_saves/blocked_manifest.json",
			]);
			expect(r2.status).not.toBe(0);
			expect(r2.stderr).toMatch(/real_saves/i);

			// 2. Symlink resolving into real_saves blocked for --out, --manifest, and --in-place
			const r3 = runCli([
				"--mode",
				"apply",
				"--input",
				dummySavePath,
				"--out",
				path.join(symlinkIntoRealSaves, "symlink_out.json.gz"),
			]);
			expect(r3.status).not.toBe(0);
			expect(r3.stderr).toMatch(/real_saves/i);

			const r4 = runCli([
				"--mode",
				"apply",
				"--input",
				dummySavePath,
				"--out",
				path.join(tmpDir, "ok_out2.json.gz"),
				"--manifest",
				path.join(symlinkIntoRealSaves, "symlink_manifest.json"),
			]);
			expect(r4.status).not.toBe(0);
			expect(r4.stderr).toMatch(/real_saves/i);

			const symlinkFile = path.join(tmpDir, "link_existing_real_save.json.gz");
			const realSample = path.join(
				realSavesDir,
				"BBGM_League_9_2022_re_sign_players.json.gz",
			);
			if (existsSync(realSample)) {
				symlinkSync(realSample, symlinkFile);
				const rInPlaceSymlink = runCli([
					"--mode",
					"apply",
					"--input",
					symlinkFile,
					"--in-place",
				]);
				expect(rInPlaceSymlink.status).not.toBe(0);
				expect(rInPlaceSymlink.stderr).toMatch(/real_saves/i);
			}

			// 3. Same-path overwrite (--out === --input) blocked
			const r5 = runCli([
				"--mode",
				"apply",
				"--input",
				dummySavePath,
				"--out",
				dummySavePath,
			]);
			expect(r5.status).not.toBe(0);
			expect(r5.stderr).toMatch(/same-path/i);

			// 4. Existing destination file blocked without --force
			const r6 = runCli([
				"--mode",
				"apply",
				"--input",
				dummySavePath,
				"--out",
				existingDest,
			]);
			expect(r6.status).not.toBe(0);
			expect(r6.stderr).toMatch(/existing output/i);

			const r7 = runCli([
				"--mode",
				"apply",
				"--input",
				dummySavePath,
				"--out",
				path.join(tmpDir, "ok_out3.json.gz"),
				"--manifest",
				existingDest,
			]);
			expect(r7.status).not.toBe(0);
			expect(r7.stderr).toMatch(/existing manifest/i);
		} finally {
			rmSync(tmpDir, { recursive: true, force: true });
		}
	});

	it("keeps 2018-2025 overlay isolated under simulated official RPD updates (2026+ class & RPD changes)", async () => {
		const basketball = structuredClone(await loadDataBasketball());
		// Simulate an official RPD update adding a 2026 prospect & shifting Wemby's 2025 NBA row
		basketball.bios.futuretest26 = {
			name: "Future Prospect",
			bornYear: 2007,
			diedYear: Infinity,
			country: "USA",
			weight: 210,
			pos: "SF",
			height: 79,
			college: "Duke",
			draftYear: 2026,
			draftRound: 1,
			draftPick: 1,
		};
		basketball.ratings.push({
			slug: "futuretest26",
			season: 2027,
			hgt: 60,
			stre: 55,
			spd: 62,
			jmp: 64,
			endu: 58,
			ins: 52,
			dnk: 60,
			ft: 72,
			fg: 61,
			tp: 64,
			diq: 50,
			oiq: 56,
			drb: 58,
			pss: 54,
			reb: 57,
		});
		const wemby2025 = basketball.ratings.find(
			(r) => r.slug === "wembavi01" && r.season === 2025,
		)!;
		wemby2025.tp = Math.min(100, wemby2025.tp + 7);

		const prospects = await getDraftProspects(basketball, [], [], [], 0, 0, {
			type: "real",
			season: 2024,
			phase: PHASE.PRESEASON,
			randomDebuts: false,
			randomDebutsKeepCurrent: false,
			realDraftRatings: "rookie",
			realStats: "none",
			includePlayers: true,
		});

		const flagg = prospects.find((p: any) => p.srID === "flaggco01")!;
		expect(
			hasSameBaseRatings(
				flagg.ratings[0],
				getCalibratedProspectEntry("flaggco01")!.ratings,
			),
		).toBe(true);

		const future26 = prospects.find((p: any) => p.srID === "futuretest26")!;
		expect(future26.draft.year).toBe(2026);
		// Synthetic 2026 class is not in 2018-2025 calibration, so native nerfDraftProspect runs on updated RPD row
		expect(future26.ratings[0].endu).toBe(53);
		expect(future26.ratings[0].diq).toBe(46);
		expect(future26.ratings[0].oiq).toBe(52);
	});
});

function writeStateForTest(ga: any, state: any) {
	if (Array.isArray(ga)) {
		const idx = ga.findIndex((r: any) => r.key === CALIBRATION_META_KEY);
		if (idx >= 0) {
			ga[idx] = { key: CALIBRATION_META_KEY, value: state };
		} else {
			ga.push({ key: CALIBRATION_META_KEY, value: state });
		}
		return ga;
	}
	return { ...(ga ?? {}), [CALIBRATION_META_KEY]: state };
}
