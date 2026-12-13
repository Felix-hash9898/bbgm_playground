import "fake-indexeddb/auto";
import { unwrap } from "@dumbmatter/idb";
import { createHash } from "node:crypto";
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import path from "node:path";
import { gzipSync } from "node:zlib";
import { expect, it } from "vitest";
import { DEFAULT_LEVEL } from "../../src/common/budgetLevels.ts";
import { PHASE, PLAYER } from "../../src/common/constants.ts";
import type {
	GameAttributesLeague,
	GetLeagueOptionsReal,
} from "../../src/common/types.ts";
import unwrapGameAttribute from "../../src/common/unwrapGameAttribute.ts";
import {
	applyLeagueObjectDraftCalibration,
	previewLeagueObjectDraftCalibration,
} from "../../src/worker/core/realRosters/calibrateSavedDraftProspects.ts";
import {
	FUTURE_DRAFT_CALIBRATION_VERSION,
	getFutureDraftCalibrationDelta,
} from "../../src/worker/core/realRosters/draftProspectCalibration.ts";
import { league, player, realRosters } from "../../src/worker/core/index.ts";
import createStreamFromLeagueObject from "../../src/worker/core/league/create/createStreamFromLeagueObject.ts";
import { Cache, connectLeague, idb } from "../../src/worker/db/index.ts";
import { resetG } from "../../src/test/helpers.ts";
import { g, helpers, local, lock } from "../../src/worker/util/index.ts";
import { getDefaultSettings } from "../../src/worker/views/newLeague.ts";

const RUN = process.env.FUTURE_NATIVE_LEAGUE_RUN === "1";
const ARM = process.env.FUTURE_NATIVE_LEAGUE_ARM ?? "baseline";
const SEED = Number(process.env.FUTURE_NATIVE_LEAGUE_SEED ?? 2601);
const YEARS = Number(process.env.FUTURE_NATIVE_LEAGUE_YEARS ?? 10);
const OUT_DIR = path.resolve(
	process.cwd(),
	"analysis/draft-class-calibration-2026-2028/validation/longterm",
);
const TARGETS = new Set([
	...[2026, 2027, 2028].flatMap((year) => {
		const data = JSON.parse(
			readFileSync(
				path.resolve(
					process.cwd(),
					`research/draft-calibration-2026-2028/baseline/${year}.json`,
				),
				"utf8",
			).replace(/^\uFEFF/, ""),
		);
		return data.players
			.map((p: any) => p.srID)
			.filter((srID: string) => getFutureDraftCalibrationDelta(srID));
	}),
]);

// Match the real-player-stats fetch shim used by the 2018–2025 research harness,
// kept local so this test can run from the code repository without that archive.
const installRealStatsFetch = () => {
	const orig = (globalThis as any).fetch;
	if (orig.__futureDraftCalibrationShim) {
		return;
	}
	const shim = async (url: string, ...rest: unknown[]) => {
		if (typeof url === "string" && url.endsWith("real-player-stats.json")) {
			return orig(
				url.replace(
					"real-player-stats.json",
					"real-player-stats.basketball.json",
				),
				...rest,
			);
		}
		return orig(url, ...rest);
	};
	(shim as any).__futureDraftCalibrationShim = true;
	(globalThis as any).fetch = shim;
};

let randomState = 1;
const seedRandom = (seed: number) => {
	randomState = seed >>> 0;
	Math.random = () => {
		randomState = (Math.imul(randomState, 1664525) + 1013904223) >>> 0;
		return randomState / 2 ** 32;
	};
};
const digest = (value: unknown) =>
	createHash("sha256").update(JSON.stringify(value)).digest("hex");

const finiteNextPid = (players: any[]) => {
	const pids = players.map((p) => p.pid).filter(Number.isSafeInteger);
	return (pids.length ? Math.max(...pids) : -1) + 1;
};

const readClass = (year: number) =>
	JSON.parse(
		readFileSync(
			path.resolve(
				process.cwd(),
				`research/draft-calibration-2026-2028/baseline/${year}.json`,
			),
			"utf8",
		).replace(/^\uFEFF/, ""),
	);

const buildLeagueObject = async () => {
	seedRandom(1000 + SEED);
	const options: GetLeagueOptionsReal = {
		type: "real",
		season: 2027,
		phase: PHASE.PRESEASON,
		randomDebuts: false,
		randomDebutsKeepCurrent: false,
		realDraftRatings: "rookie",
		realStats: "allActiveHOF",
		includePlayers: true,
	};
	const realLeague: any = await realRosters.getLeague(options);
	const attrs = Array.isArray(realLeague.gameAttributes)
		? Object.fromEntries(
				realLeague.gameAttributes.map((r: any) => [r.key, r.value]),
			)
		: realLeague.gameAttributes;
	resetG();
	Object.assign(g, structuredClone(attrs));
	g.setWithoutSavingToDB("season", 2027);
	g.setWithoutSavingToDB("numActiveTeams", realLeague.teams.length);
	const activeTids = realLeague.teams
		.filter((t: any) => !t.disabled)
		.map((t: any) => t.tid)
		.sort((a: number, b: number) => a - b);
	if (activeTids.length !== 30) {
		throw new Error(`Expected 30 active teams; found ${activeTids.length}`);
	}
	let nextPid = finiteNextPid(realLeague.players);
	const insertClass = (year: 2026 | 2027 | 2028) => {
		const data = readClass(year);
		for (const [index, source] of data.players.entries()) {
			const entry = getFutureDraftCalibrationDelta(source.srID);
			if (!entry || entry.classYear !== year) {
				continue;
			}
			const existing = realLeague.players.find(
				(p: any) => p.real && p.srID === source.srID,
			);
			if (existing) {
				continue;
			}
			const draftDay = year > 2026;
			const tid = draftDay
				? PLAYER.UNDRAFTED
				: activeTids[index % activeTids.length]!;
			const age = 2027 - source.born.year;
			const p = player.generate(tid, age, 2027, true, DEFAULT_LEVEL);
			Object.assign(p, source, {
				pid: nextPid++,
				tid,
				real: true,
				contract: draftDay
					? { amount: 0, exp: 0, rookie: false }
					: { amount: 1_500, exp: 2030, rookie: true },
				salaries: [],
				stats: [],
			});
			const draftRow = structuredClone(source.ratings[0]);
			const currentRow = { ...draftRow, season: 2027 };
			if (year === 2026) {
				Object.assign(currentRow, entry.growthBaseline);
			}
			p.ratings = year === 2026 ? [draftRow, currentRow] : [currentRow];
			p.draft = {
				...p.draft,
				...source.draft,
				year,
				tid,
				originalTid: tid,
				...(year === 2026
					? {
							round: Math.floor(index / activeTids.length) + 1,
							pick: index + 1,
						}
					: {}),
			};
			if (year === 2026) {
				p.contract.rookie = true;
			}
			realLeague.players.push(p);
		}
	};
	insertClass(2026);
	insertClass(2027);
	insertClass(2028);
	for (const tid of activeTids) {
		const roster = realLeague.players.filter((p: any) => p.tid === tid);
		while (roster.length < 10) {
			const p = player.generate(tid, 24, 2027, true, DEFAULT_LEVEL);
			p.pid = nextPid++;
			p.tid = tid;
			p.real = false;
			p.stats = [];
			realLeague.players.push(p);
			roster.push(p);
		}
	}
	return { options, realLeague, attrs };
};

const waitForSeason = async (target: number, timeoutMs: number) => {
	const started = Date.now();
	while (
		g.get("season") !== target ||
		g.get("phase") !== PHASE.PRESEASON ||
		lock.get("newPhase") ||
		lock.get("gameSim") ||
		local.autoPlayUntil !== undefined
	) {
		if (Date.now() - started > timeoutMs) {
			throw new Error(
				`Timed out waiting for preseason ${target}; current=${g.get("season")}/${g.get("phase")}`,
			);
		}
		await new Promise((resolve) => setTimeout(resolve, 150));
	}
};

const snapshot = async (season: number) => {
	const players = await idb.cache.players.getAll();
	const active = players.filter((p: any) => p.tid >= 0);
	const candidates = players.filter((p: any) => p.srID && TARGETS.has(p.srID));
	const thresholds = [40, 50, 60, 70];
	const distribution = (list: any[]) => ({
		n: list.length,
		meanOvr:
			list.length > 0
				? list.reduce((sum, p) => sum + (p.ratings.at(-1)?.ovr ?? 0), 0) /
					list.length
				: 0,
		...Object.fromEntries(
			thresholds.map((n) => [
				`ge${n}`,
				list.filter((p) => (p.ratings.at(-1)?.ovr ?? 0) >= n).length,
			]),
		),
	});
	const classDistribution = Object.fromEntries(
		[2026, 2027, 2028].map((year) => {
			const group = candidates.filter((p: any) => p.draft?.year === year);
			return [
				year,
				{
					active: group.filter((p: any) => p.tid >= 0).length,
					freeAgents: group.filter((p: any) => p.tid === PLAYER.FREE_AGENT)
						.length,
					undrafted: group.filter((p: any) => p.tid === PLAYER.UNDRAFTED)
						.length,
					distribution: distribution(group),
				},
			];
		}),
	);
	return {
		season,
		active: distribution(active),
		freeAgents: distribution(
			players.filter((p: any) => p.tid === PLAYER.FREE_AGENT),
		),
		candidateCount: candidates.length,
		classDistribution,
		teamRecords: (
			await idb.cache.teamSeasons.indexGetAll("teamSeasonsBySeasonTid", [
				[season - 1, -Infinity],
				[season - 1, Infinity],
			])
		).map((t: any) => ({
			tid: t.tid,
			won: t.won,
			lost: t.lost,
			playoffRoundsWon: t.playoffRoundsWon,
		})),
	};
};

const careerRecord = (p: any) => ({
	srID: p.srID,
	draftYear: p.draft?.year,
	tid: p.tid,
	retiredYear: p.retiredYear ?? null,
	ratings: p.ratings.map((r: any) => ({
		season: r.season,
		ovr: r.ovr,
		pot: r.pot,
	})),
	stats: (p.stats ?? [])
		.filter((s: any) => !s.playoffs && s.season >= 2027)
		.map((s: any) => ({
			season: s.season,
			gp: s.gp ?? 0,
			min: s.min ?? 0,
			pts: s.pts ?? 0,
		})),
});

it.skipIf(!RUN)(
	`runs a native ${YEARS}-season 30-team league; arm=${ARM}, seed=${SEED}`,
	async () => {
		if (ARM !== "baseline" && ARM !== "candidate") {
			throw new Error(`Unknown arm ${ARM}`);
		}
		mkdirSync(OUT_DIR, { recursive: true });
		const outputPath = path.join(
			OUT_DIR,
			`native-league-${ARM}-${SEED}-${YEARS}y.json.gz`,
		);
		if (existsSync(outputPath)) {
			throw new Error(`Refusing to overwrite ${outputPath}`);
		}
		installRealStatsFetch();
		const { options, realLeague, attrs } = await buildLeagueObject();
		// getLeague may omit empty stat histories for undrafted future prospects;
		// the save schema persists these as empty arrays and the value engine reads .length.
		for (const p of realLeague.players) {
			if (p.real && p.srID && TARGETS.has(p.srID) && !Array.isArray(p.stats)) {
				p.stats = [];
			}
		}
		const optionsForCalibration = {
			calibrationVersion: FUTURE_DRAFT_CALIBRATION_VERSION,
		};
		const preview = await previewLeagueObjectDraftCalibration(
			realLeague,
			optionsForCalibration,
		);
		expect(preview.summary.ready).toBe(159);
		expect(preview.summary.readyByReason).toEqual({
			verified_growth_delta_overlay: 70,
			exact_future_baseline: 89,
		});
		let applied = 0;
		if (ARM === "candidate") {
			const result = await applyLeagueObjectDraftCalibration(
				realLeague,
				optionsForCalibration,
			);
			applied = result.updatedCount;
			expect(applied).toBe(159);
		}
		const settings: any = structuredClone(getDefaultSettings());
		for (const key of Object.keys(settings)) {
			if (
				[
					"noStartingInjuries",
					"randomization",
					"realStats",
					"giveMeWorstRoster",
				].includes(key)
			) {
				continue;
			}
			const value = unwrapGameAttribute(
				realLeague.gameAttributes,
				key as keyof GameAttributesLeague,
			);
			if (value !== undefined) {
				settings[key] =
					key === "repeatSeason" ? (value as { type?: string })?.type : value;
			}
		}
		Object.assign(settings, {
			realStats: "allActiveHOF",
			realPlayerDeterminism: 0,
			realDraftRatings: "rookie",
			spectator: true,
		});
		const lid =
			820000 + (Math.abs(SEED + (ARM === "candidate" ? 1 : 0)) % 70000);
		const keptKeys = new Set([
			...Object.keys(realLeague).filter(
				(key) => key !== "version" && key !== "meta",
			),
			"startingSeason",
			"version",
		]);
		await league.createStream(createStreamFromLeagueObject(realLeague), {
			conditions: {},
			confs: attrs.confs,
			divs: attrs.divs,
			fromFile: {
				gameAttributes: realLeague.gameAttributes,
				hasRookieContracts: true,
				maxGid: undefined,
				startingSeason: realLeague.startingSeason,
				teams: realLeague.teams,
				version: realLeague.version,
			},
			getLeagueOptions: options,
			keptKeys,
			lid,
			name: `future-calibration-${ARM}-${SEED}`,
			setLeagueCreationStatus: () => {},
			settings,
			shuffleRosters: false,
			startingSeasonFromInput: undefined,
			teamsFromInput: helpers.addPopRank(realLeague.teams),
			tid: 0,
		} as any);
		if (idb.cache) {
			idb.cache.stopAutoFlush();
		}
		helpers.resetG();
		idb.league = await connectLeague(lid);
		g.setWithoutSavingToDB("lid", lid);
		idb.cache = new Cache();
		await idb.cache.fill();
		idb.cache.startAutoFlush();
		await league.loadGameAttributes();
		local.leagueLoaded = true;
		await league.setGameAttributes({
			spectator: true,
			realPlayerDeterminism: 0,
			stopOnInjury: false,
		});
		const initialPlayers = await idb.cache.players.getAll();
		const openingDigest = digest(
			initialPlayers
				.filter((p: any) => p.tid >= 0)
				.map((p: any) => [p.pid, p.srID ?? null, p.tid, p.ratings.at(-1)?.ovr]),
		);
		const openingRosterDigest = digest(
			initialPlayers
				.filter((p: any) => p.tid >= 0)
				.map((p: any) => [p.pid, p.srID ?? null, p.tid]),
		);
		const openingCandidates = initialPlayers.filter(
			(p: any) => p.real && p.srID && TARGETS.has(p.srID),
		);
		expect(openingCandidates.length).toBe(159);
		expect(
			openingCandidates.every((p: any) => Number.isSafeInteger(p.pid)),
		).toBe(true);
		expect(new Set(openingCandidates.map((p: any) => p.pid)).size).toBe(159);
		expect(
			initialPlayers.filter((p: any) => p.tid >= 0).length,
		).toBeGreaterThanOrEqual(300);
		const rawDb = (unwrap(idb.league as any) as any)._rawDatabase;
		const prune = () => {
			rawDb.transactions = rawDb.transactions.filter(
				(transaction: any) => transaction._state !== "finished",
			);
		};
		const pruneTimer = setInterval(prune, 2000);
		const snapshots: any[] = [];
		const timings: any[] = [];
		// Long-running league sims may purge retired players. Archive candidate
		// rows after each season so the final output retains all 159 opening targets.
		const careerArchive = new Map(
			openingCandidates.map((p: any) => [p.srID, careerRecord(p)]),
		);
		seedRandom(2000 + SEED);
		for (let year = 0; year < YEARS; year++) {
			const target = g.get("season") + 1;
			const started = Date.now();
			local.autoPlayUntil = {
				season: target,
				phase: PHASE.PRESEASON,
				start: Date.now(),
			};
			void league.autoPlay({}).catch((error) => {
				throw error;
			});
			await waitForSeason(
				target,
				Number(process.env.FUTURE_NATIVE_SEASON_TIMEOUT_MS ?? 40 * 60_000),
			);
			snapshots.push(await snapshot(target));
			for (const p of await idb.cache.players.getAll()) {
				if (p.srID && TARGETS.has(p.srID)) {
					careerArchive.set(p.srID, careerRecord(p));
				}
			}
			for (const store of [
				"games",
				"events",
				"playerFeats",
				"messages",
			] as const) {
				await (idb.cache as any)[store].clear();
			}
			await idb.cache.flush();
			const transaction = idb.league.transaction(
				["games", "events", "playerFeats", "messages"],
				"readwrite",
			);
			for (const store of ["games", "events", "playerFeats", "messages"]) {
				await transaction.objectStore(store as any).clear();
			}
			await transaction.done;
			prune();
			(globalThis as any).gc?.();
			timings.push({
				season: target,
				seconds: (Date.now() - started) / 1000,
				heapMB: Math.round(process.memoryUsage().heapUsed / 1048576),
			});
		}
		clearInterval(pruneTimer);
		await idb.cache.flush();
		const teamStats = await idb.league.getAll("teamStats");
		const careers = [...careerArchive.values()];
		const output = {
			arm: ARM,
			seed: SEED,
			startSeason: 2027,
			years: YEARS,
			openingDigest,
			openingRosterDigest,
			openingPlayers: initialPlayers.length,
			openingActivePlayers: initialPlayers.filter((p: any) => p.tid >= 0)
				.length,
			openingCandidates: openingCandidates.length,
			appliedCandidates: applied,
			growthVersion: "growth-g9-final-20261210",
			snapshots,
			timings,
			teamStats: teamStats
				.filter((row: any) => !row.playoffs && row.season >= 2027)
				.map((row: any) => ({
					season: row.season,
					tid: row.tid,
					gp: row.gp,
					pts: row.pts,
					oppPts: row.oppPts,
				})),
			careers,
			unapproved: true,
		};
		writeFileSync(outputPath, gzipSync(JSON.stringify(output)), { flag: "wx" });
		idb.cache.stopAutoFlush();
		idb.league.close();
		expect(snapshots).toHaveLength(YEARS);
		expect(careers).toHaveLength(159);
	},
	4 * 3_600_000,
);
