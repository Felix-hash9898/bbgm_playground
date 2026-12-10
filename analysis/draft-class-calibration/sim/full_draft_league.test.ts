/**
 * Full 10-season BBGM league simulation (2018 -> 2028 preseason) sequentially importing
 * and drafting the 2018-2025 real draft classes across calibration arms.
 * Opt-in via DRAFT_LEAGUE_RUN=1.
 *
 * Uses native realRosters.getLeague + league.createStream + league.autoPlay (spectator=true).
 * Arms: original | v2 | v3_candidate | final (with DRAFT_CANDIDATE_JSON).
 *
 * Env:
 *   DRAFT_LEAGUE_RUN=1
 *   DRAFT_LEAGUE_ARM=original|v2|v3_candidate|final
 *   DRAFT_LEAGUE_SEED=201801
 *   DRAFT_LEAGUE_START=2018
 *   DRAFT_LEAGUE_YEARS=10
 *   DRAFT_LEAGUE_RPD=0
 *   DRAFT_LEAGUE_OUT=analysis/draft-class-calibration/sim/out_league
 *   DRAFT_CANDIDATE_JSON=... (when arm=final)
 */
import "fake-indexeddb/auto";
import { unwrap } from "@dumbmatter/idb";
import { createHash } from "node:crypto";
import { appendFileSync, existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import path from "node:path";
import { gzipSync } from "node:zlib";
import { describe, expect, it } from "vitest";
import { PHASE, PLAYER } from "../../../src/common/constants.ts";
import type { GameAttributesLeague, GetLeagueOptionsReal } from "../../../src/common/types.ts";
import unwrapGameAttribute from "../../../src/common/unwrapGameAttribute.ts";
import { league, realRosters } from "../../../src/worker/core/index.ts";
import createStreamFromLeagueObject from "../../../src/worker/core/league/create/createStreamFromLeagueObject.ts";
import { Cache, connectLeague, idb } from "../../../src/worker/db/index.ts";
import { g, helpers, local, lock } from "../../../src/worker/util/index.ts";
import { getDefaultSettings } from "../../../src/worker/views/newLeague.ts";
import { installRealStatsFetch } from "./fetchRealStats.ts";

const RATING_KEYS = [
	"hgt",
	"stre",
	"spd",
	"jmp",
	"endu",
	"ins",
	"dnk",
	"ft",
	"fg",
	"tp",
	"oiq",
	"diq",
	"drb",
	"pss",
	"reb",
] as const;

const STAT_KEYS = [
	"gp",
	"gs",
	"min",
	"pts",
	"fg",
	"fga",
	"fgAtRim",
	"fgaAtRim",
	"fgLowPost",
	"fgaLowPost",
	"fgMidRange",
	"fgaMidRange",
	"tp",
	"tpa",
	"ft",
	"fta",
	"orb",
	"drb",
	"ast",
	"tov",
	"stl",
	"blk",
	"ba",
	"pf",
	"pm",
	"per",
	"ows",
	"dws",
	"obpm",
	"dbpm",
	"ewa",
	"vorp",
] as const;

const ARM = process.env.DRAFT_LEAGUE_ARM ?? "original";
const SEED = Number(process.env.DRAFT_LEAGUE_SEED ?? 201801);
const START = Number(process.env.DRAFT_LEAGUE_START ?? 2018);
const YEARS = Number(process.env.DRAFT_LEAGUE_YEARS ?? 10);
const RPD = Number(process.env.DRAFT_LEAGUE_RPD ?? 0);
const OUT = path.resolve(
	process.cwd(),
	process.env.DRAFT_LEAGUE_OUT ?? "analysis/draft-class-calibration/sim/out_league",
);
const INPUTS_DIR = path.resolve(
	process.cwd(),
	"analysis/draft-class-calibration/inputs",
);
const CANDIDATE_JSON = process.env.DRAFT_CANDIDATE_JSON ?? "";

let rngState = 1;
const seeded = () => {
	rngState = (rngState + 0x6d2b79f5) | 0;
	let t = rngState;
	t = Math.imul(t ^ (t >>> 15), t | 1);
	t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
	return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
};
const seedRandom = (seed: number) => {
	rngState = seed | 0;
	Math.random = seeded;
};

function hash(s: string) {
	let h = 2166136261;
	for (let i = 0; i < s.length; i++) {
		h = Math.imul(h ^ s.charCodeAt(i), 16777619);
	}
	return h | 0;
}

const digest = (x: unknown) => createHash("sha256").update(JSON.stringify(x)).digest("hex");

function loadArmRatings(arm: string): Map<string, Record<(typeof RATING_KEYS)[number], number>> {
	const map = new Map<string, Record<(typeof RATING_KEYS)[number], number>>();
	if (arm === "final" || arm === "candidate") {
		if (!CANDIDATE_JSON || !existsSync(CANDIDATE_JSON)) {
			throw new Error(`Missing DRAFT_CANDIDATE_JSON: ${CANDIDATE_JSON}`);
		}
		const data = JSON.parse(readFileSync(CANDIDATE_JSON, "utf8"));
		for (const rec of data.records ?? Object.values(data)) {
			map.set(rec.srID, rec.ratings ?? rec[arm]);
		}
		return map;
	}
	for (let yr = 2018; yr <= 2025; yr++) {
		const raw = readFileSync(path.join(INPUTS_DIR, "ratings", `${yr}.json`), "utf8").replace(
			/^\uFEFF/,
			"",
		);
		const data = JSON.parse(raw);
		for (const rec of data.records) {
			if (!rec[arm]) {
				throw new Error(`Arm "${arm}" missing on ${yr} ${rec.srID}`);
			}
			map.set(rec.srID, rec[arm]);
		}
	}
	return map;
}

const beat = (event: string, extra: Record<string, unknown> = {}) => {
	try {
		appendFileSync(
			path.join(OUT, "heartbeat.jsonl"),
			`${JSON.stringify({
				t: new Date().toISOString(),
				arm: ARM,
				seed: SEED,
				event,
				season: (g as any).get?.("season"),
				phase: (g as any).get?.("phase"),
				heapMB: Math.round(process.memoryUsage().heapUsed / 1048576),
				...extra,
			})}\n`,
		);
	} catch {}
};

const waitForSeason = async (target: number, timeoutMs: number) => {
	const t0 = Date.now();
	let idleSince: number | undefined;
	let rearms = 0;
	let lastBeat = 0;
	while (
		!(
			g.get("season") === target &&
			g.get("phase") === PHASE.PRESEASON &&
			!lock.get("newPhase") &&
			!lock.get("gameSim") &&
			local.autoPlayUntil === undefined
		)
	) {
		const now = Date.now();
		if (now - lastBeat > 60_000) {
			beat("heartbeat", { target });
			lastBeat = now;
		}
		if (now - t0 > timeoutMs) {
			throw new Error(`timeout waiting for season ${target} (phase ${g.get("phase")})`);
		}
		const stalled = !lock.get("newPhase") && !lock.get("gameSim") && !lock.get("drafting");
		if (stalled) {
			idleSince ??= now;
			if (now - idleSince > 60_000) {
				if (rearms >= 20) {
					throw new Error(`autoPlay stalled repeatedly at season ${g.get("season")} phase ${g.get("phase")}`);
				}
				rearms += 1;
				beat("rearm", { target, rearms });
				await lock.set("stopGameSim", false);
				local.autoPlayUntil = { season: target, phase: PHASE.PRESEASON, start: Date.now() };
				void league.autoPlay({}).catch((e) => beat("autoPlayError", { msg: String(e) }));
				idleSince = undefined;
			}
		} else {
			idleSince = undefined;
		}
		await new Promise((r) => setTimeout(r, 150));
	}
	return rearms;
};

async function createAndLoadLeague(
	lid: number,
	armRatings: Map<string, Record<(typeof RATING_KEYS)[number], number>>,
) {
	const options: GetLeagueOptionsReal = {
		type: "real",
		season: START,
		phase: PHASE.PRESEASON,
		randomDebuts: false,
		randomDebutsKeepCurrent: false,
		realDraftRatings: "rookie",
		realStats: "allActiveHOF",
		includePlayers: true,
	};
	const realLeague: any = await realRosters.getLeague(options);

	let appliedCount = 0;
	for (const p of realLeague.players) {
		if (p.tid === PLAYER.UNDRAFTED && p.real && p.srID && armRatings.has(p.srID)) {
			const override = armRatings.get(p.srID)!;
			Object.assign(p.ratings[0], override);
			appliedCount += 1;
		}
	}
	if (appliedCount !== 918) {
		throw new Error(`Expected to match 918 prospects, matched ${appliedCount}`);
	}

	const settings: any = structuredClone(getDefaultSettings());
	for (const key of Object.keys(settings)) {
		if (["noStartingInjuries", "randomization", "realStats", "giveMeWorstRoster"].includes(key)) {
			continue;
		}
		const value = unwrapGameAttribute(realLeague.gameAttributes, key as keyof GameAttributesLeague);
		if (value !== undefined) {
			settings[key] = key === "repeatSeason" ? (value as { type?: string })?.type : value;
		}
	}
	Object.assign(settings, {
		realStats: "allActiveHOF",
		realPlayerDeterminism: RPD,
		realDraftRatings: "rookie",
		spectator: true,
	});
	const keptKeys = new Set([
		...Object.keys(realLeague).filter((k) => k !== "version" && k !== "meta"),
		"startingSeason",
		"version",
	]);
	await league.createStream(createStreamFromLeagueObject(realLeague), {
		conditions: {},
		confs: realLeague.gameAttributes.confs,
		divs: realLeague.gameAttributes.divs,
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
		name: `draft_calib_${ARM}_${SEED}`,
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
		realPlayerDeterminism: RPD,
		stopOnInjury: false,
	});
}

async function preseasonSnapshot() {
	const season = g.get("season");
	const prevSeason = season - 1;
	const teamSeasons = await idb.cache.teamSeasons.indexGetAll("teamSeasonsBySeasonTid", [
		[prevSeason, -Infinity],
		[prevSeason, Infinity],
	]);
	const allPlayers = await idb.cache.players.getAll();
	const active = allPlayers.filter((p: any) => p.tid >= 0);
	const fa = allPlayers.filter((p: any) => p.tid === PLAYER.FREE_AGENT);
	const ovrCounts = (list: any[]) => ({
		n: list.length,
		ge65: list.filter((p) => p.ratings.at(-1).ovr >= 65).length,
		ge60: list.filter((p) => p.ratings.at(-1).ovr >= 60).length,
		ge55: list.filter((p) => p.ratings.at(-1).ovr >= 55).length,
		ge50: list.filter((p) => p.ratings.at(-1).ovr >= 50).length,
		ge45: list.filter((p) => p.ratings.at(-1).ovr >= 45).length,
		ge40: list.filter((p) => p.ratings.at(-1).ovr >= 40).length,
		lt35: list.filter((p) => p.ratings.at(-1).ovr < 35).length,
		meanOvr:
			list.length > 0
				? list.reduce((s, p) => s + p.ratings.at(-1).ovr, 0) / list.length
				: 0,
	});
	const unsignedMin500 = fa.filter((p: any) => {
		const prevMin = (p.stats as any[])
			.filter((s) => !s.playoffs && s.season === prevSeason)
			.reduce((acc, s) => acc + (s.min ?? 0), 0);
		return prevMin >= 500;
	});
	const unsignedMin1000 = fa.filter((p: any) => {
		const prevMin = (p.stats as any[])
			.filter((s) => !s.playoffs && s.season === prevSeason)
			.reduce((acc, s) => acc + (s.min ?? 0), 0);
		return prevMin >= 1000;
	});
	const payrolls = new Map<number, number>();
	for (const p of active) {
		payrolls.set(p.tid, (payrolls.get(p.tid) ?? 0) + (p.contract?.amount ?? 0));
	}
	let totalPrevMin = 0;
	let rookiePrevMin = 0;
	let class18_25PrevMin = 0;
	let class18_25ActiveCount = 0;
	for (const p of allPlayers) {
		const isClass1825 = p.real && p.draft?.year >= 2018 && p.draft?.year <= 2025;
		if (p.tid >= 0 && isClass1825) class18_25ActiveCount += 1;
		for (const s of p.stats as any[]) {
			if (!s.playoffs && s.season === prevSeason) {
				const m = s.min ?? 0;
				totalPrevMin += m;
				if (p.draft?.year === prevSeason - 1) rookiePrevMin += m;
				if (isClass1825) class18_25PrevMin += m;
			}
		}
	}
	const activeSalaries = active.map((p: any) => p.contract?.amount ?? 0).sort((a: number, b: number) => a - b);
	return {
		season,
		salaryCap: g.get("salaryCap"),
		luxuryPayroll: g.get("luxuryPayroll"),
		activeDist: ovrCounts(active),
		faDist: ovrCounts(fa),
		unsignedMin500Count: unsignedMin500.length,
		unsignedMin1000Count: unsignedMin1000.length,
		unsignedGe45Ovrs: fa
			.filter((p: any) => p.ratings.at(-1).ovr >= 45)
			.map((p: any) => ({
				pid: p.pid,
				srID: p.srID ?? null,
				age: season - p.born.year,
				ovr: p.ratings.at(-1).ovr,
				pot: p.ratings.at(-1).pot,
				asking: p.contract?.amount ?? 0,
			})),
		totalPrevMin,
		rookiePrevMin,
		class18_25PrevMin,
		class18_25ActiveCount,
		meanActiveSalary:
			activeSalaries.length > 0
				? activeSalaries.reduce((a: number, b: number) => a + b, 0) / activeSalaries.length
				: 0,
		payrollValues: Array.from(payrolls.values()).sort((a, b) => a - b),
		teamRecords: teamSeasons.map((t: any) => [t.tid, t.won, t.lost, t.playoffRoundsWon]),
	};
}

describe.skipIf(process.env.DRAFT_LEAGUE_RUN !== "1")("full league draft class verification", () => {
	it(`runs ${START}..${START + YEARS} for arm=${ARM} seed=${SEED}`, async () => {
		mkdirSync(OUT, { recursive: true });
		const outName = `league__${START}__${ARM}__${SEED}.json.gz`;
		const outPath = path.join(OUT, outName);
		if (existsSync(outPath)) {
			throw new Error(`Refusing to overwrite ${outPath}`);
		}
		installRealStatsFetch();
		const armRatings = loadArmRatings(ARM);
		const lid = 800000 + (Math.abs(hash(`${ARM}|${SEED}|${START}`)) % 90000);
		seedRandom(1000 + SEED);
		const t0 = Date.now();
		await createAndLoadLeague(lid, armRatings);
		const tCreate = (Date.now() - t0) / 1000;

		const allStartPlayers = (await idb.cache.players.getAll()).sort((a: any, b: any) => a.pid - b.pid);
		const openingActiveDigest = digest(
			allStartPlayers
				.filter((p: any) => p.tid >= 0)
				.map((p: any) => [
					p.pid,
					p.srID,
					p.tid,
					p.ratings.at(-1).ovr,
					...RATING_KEYS.map((k) => p.ratings.at(-1)[k]),
				]),
		);

		const rawDb = (unwrap(idb.league as any) as any)._rawDatabase;
		const prune = () => {
			rawDb.transactions = rawDb.transactions.filter((t: any) => t._state !== "finished");
		};
		const pruneTimer = setInterval(prune, 2000);

		seedRandom(2000 + SEED);
		const snapshots: any[] = [];
		const timings: any[] = [];

		for (let y = 0; y < YEARS; y++) {
			const target = g.get("season") + 1;
			const t1 = Date.now();
			local.autoPlayUntil = { season: target, phase: PHASE.PRESEASON, start: Date.now() };
			beat("seasonStart", { target });
			void league.autoPlay({}).catch((e) => beat("autoPlayError", { msg: String(e) }));
			const rearms = await waitForSeason(target, Number(process.env.DRAFT_SEASON_TIMEOUT_MS ?? 40 * 60_000));
			snapshots.push(await preseasonSnapshot());
			for (const store of ["games", "events", "playerFeats", "messages"] as const) {
				await (idb.cache as any)[store].clear();
			}
			await idb.cache.flush();
			{
				const tx = idb.league.transaction(["games", "events", "playerFeats", "messages"], "readwrite");
				for (const store of ["games", "events", "playerFeats", "messages"]) {
					await tx.objectStore(store as any).clear();
				}
				await tx.done;
			}
			prune();
			(globalThis as any).gc?.();
			timings.push({
				season: target,
				seconds: (Date.now() - t1) / 1000,
				heapMB: Math.round(process.memoryUsage().heapUsed / 1048576),
				rearms,
			});
			beat("seasonDone", timings.at(-1));
		}
		clearInterval(pruneTimer);

		await idb.cache.flush();
		const finalPlayers = await idb.league.getAll("players");
		const teamStats = await idb.league.getAll("teamStats");

		const targetSrIds = new Set(armRatings.keys());
		const calibratedCareers = finalPlayers
			.filter((p: any) => p.srID && targetSrIds.has(p.srID))
			.map((p: any) => ({
				pid: p.pid,
				srID: p.srID,
				name: `${p.firstName} ${p.lastName}`,
				born: p.born.year,
				tid: p.tid,
				retiredYear: p.retiredYear ?? null,
				contract: p.contract,
				salaries: p.salaries ?? [],
				draft: p.draft,
				ratings: p.ratings.map((r: any) => ({
					season: r.season,
					ovr: r.ovr,
					pot: r.pot,
					pos: r.pos,
					skills: r.skills ?? [],
					...Object.fromEntries(RATING_KEYS.map((k) => [k, r[k]])),
				})),
				stats: (p.stats ?? [])
					.filter((s: any) => !s.playoffs && s.season >= START)
					.map((s: any) => ({
						season: s.season,
						tid: s.tid,
						...Object.fromEntries(STAT_KEYS.map((k) => [k, s[k] ?? 0])),
					})),
				playoffs: (p.stats ?? [])
					.filter((s: any) => s.playoffs && s.season >= START)
					.map((s: any) => ({
						season: s.season,
						tid: s.tid,
						gp: s.gp ?? 0,
						min: s.min ?? 0,
						pts: s.pts ?? 0,
					})),
			}));

		const nonTargetSummary = finalPlayers
			.filter((p: any) => !p.srID || !targetSrIds.has(p.srID))
			.filter((p: any) => p.tid >= PLAYER.FREE_AGENT)
			.map((p: any) => ({
				pid: p.pid,
				srID: p.srID ?? null,
				real: !!p.real,
				tid: p.tid,
				draftYear: p.draft?.year,
				ovr: p.ratings.at(-1)?.ovr,
				pot: p.ratings.at(-1)?.pot,
				contract: p.contract,
			}));

		writeFileSync(
			outPath,
			gzipSync(
				JSON.stringify({
					arm: ARM,
					seed: SEED,
					start: START,
					years: YEARS,
					rpd: RPD,
					tCreate,
					openingActiveDigest,
					timings,
					snapshots,
					teamStats: teamStats
						.filter((ts: any) => !ts.playoffs && ts.season >= START)
						.map((ts: any) => ({
							season: ts.season,
							tid: ts.tid,
							gp: ts.gp,
							min: ts.min,
							pts: ts.pts,
							oppPts: ts.oppPts,
							fga: ts.fga,
							fg: ts.fg,
							tpa: ts.tpa,
							tp: ts.tp,
							fta: ts.fta,
							ft: ts.ft,
							orb: ts.orb,
							drb: ts.drb,
							ast: ts.ast,
							tov: ts.tov,
							stl: ts.stl,
							blk: ts.blk,
							pf: ts.pf,
						})),
					calibratedCareers,
					nonTargetSummary,
				}),
			),
			{ flag: "wx" },
		);

		idb.cache.stopAutoFlush();
		idb.league.close();
		expect(calibratedCareers.length).toBe(918);
	}, 4 * 3_600_000);
});
