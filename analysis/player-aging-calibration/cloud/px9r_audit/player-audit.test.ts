import "fake-indexeddb/auto";
import { type IDBPDatabase, unwrap } from "@dumbmatter/idb";
import { createHash } from "node:crypto";
import { appendFileSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { setTimeout as delay } from "node:timers/promises";
import { gzipSync } from "node:zlib";
import { expect, test, vi } from "vitest";
import { PHASE, PLAYER } from "../../../../src/common/index.ts";
import type {
	GameAttributesLeague,
	GetLeagueOptionsReal,
} from "../../../../src/common/types.ts";
import type { PlayerRatings } from "../../../../src/common/types.basketball.ts";
import unwrapGameAttribute from "../../../../src/common/unwrapGameAttribute.ts";
import {
	game,
	league,
	phase,
	player,
	realRosters,
} from "../../../../src/worker/core/index.ts";
import createStreamFromLeagueObject from "../../../../src/worker/core/league/create/createStreamFromLeagueObject.ts";
import { Cache, connectLeague, idb } from "../../../../src/worker/db/index.ts";
import { g, helpers, local, lock, random } from "../../../../src/worker/util/index.ts";
import { getDefaultSettings } from "../../../../src/worker/views/newLeague.ts";
import developSeasonBasketball from "../../../../src/worker/core/player/developSeason.basketball.ts";
import loadTeams from "../../../../src/worker/core/game/loadTeams.ts";
import GameSim from "../../../../src/worker/core/GameSim.basketball/index.ts";
import { team as teamCore } from "../../../../src/worker/core/index.ts";

const skills = [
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

const statsKeys = [
	"gp",
	"gs",
	"min",
	"pts",
	"fg",
	"fga",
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
	"fgAtRim",
	"fgaAtRim",
	"fgLowPost",
	"fgaLowPost",
	"fgMidRange",
	"fgaMidRange",
	"per",
	"ows",
	"dws",
	"obpm",
	"dbpm",
	"ewa",
	"vorp",
	"chN",
	"ch3",
] as const;

const settingsKeys = [
	"salaryCap",
	"minContract",
	"maxContract",
	"luxuryPayroll",
	"minPayroll",
	"salaryCapType",
	"maxRosterSize",
	"minRosterSize",
	"numGames",
	"quarterLength",
	"threePointTendencyFactor",
	"threePointAccuracyFactor",
	"twoPointAccuracyFactor",
	"ftAccuracyFactor",
	"injuryRate",
	"spectator",
	"realPlayerDeterminism",
] as const;

const digest = (value: unknown) =>
	createHash("sha256").update(JSON.stringify(value)).digest("hex");

function formulaSelfTest(arm: string) {
	const saved = Math.random;
	Math.random = pairedRandom(99);
	const n = 4000;
	const ds: number[][] = [];
	try {
		for (let i = 0; i < n; i++) {
			const r = Object.fromEntries(
				skills.map((key) => [key, 50]),
			) as unknown as PlayerRatings;
			developSeasonBasketball(r, 21, 34);
			ds.push(skills.map((key) => (r[key] as number) - 50));
		}
	} finally {
		Math.random = saved;
	}
	const mean = skills.map((_, j) => ds.reduce((a, d) => a + d[j]!, 0) / n);
	const sd = skills.map((_, j) =>
		Math.sqrt(ds.reduce((a, d) => a + (d[j]! - mean[j]!) ** 2, 0) / n),
	);
	const ft = skills.indexOf("ft" as never);
	const tp = skills.indexOf("tp" as never);
	const corrFtTp =
		ds.reduce((a, d) => a + (d[ft]! - mean[ft]!) * (d[tp]! - mean[tp]!), 0) /
		n /
		(sd[ft]! * sd[tp]!);
	let ok = false;
	let detail: Record<string, unknown> = {};
	if (arm.startsWith("OLD") || arm === "OFF" || arm.endsWith("Y")) {
		// (an arm ending in Y runs the Playground formula through age 23, so its age-21 draws are one-factor too)
		// one-factor formulas (Playground, Official): every rating shares the yearly base change
		ok = corrFtTp > 0.6;
	} else {
		const spec = JSON.parse(readFileSync(process.env.GROWTH_RD_SPEC!, "utf8"));
		const expMean: number[] = spec.selftest.mean;
		const expSd: number[] = spec.selftest.sd;
		const keys: string[] = spec.keys;
		const cols = keys.map((k) => skills.indexOf(k as never));
		const dMean = Math.max(
			...cols.map((c, o) => Math.abs(mean[c]! - expMean[o]!)),
		);
		const dSd = Math.max(
			...cols.map((c, o) => Math.abs(sd[c]! / expSd[o]! - 1)),
		);
		let corrMean = NaN;
		{
			const iu: number[] = [];
			let sum = 0;
			for (let a = 0; a < cols.length; a++) {
				for (let b = a + 1; b < cols.length; b++) {
					const ca = cols[a]!;
					const cb = cols[b]!;
					sum +=
						ds.reduce(
							(acc, d) =>
								acc + (d[ca]! - mean[ca]!) * (d[cb]! - mean[cb]!),
							0,
						) /
						n /
						(sd[ca]! * sd[cb]!);
					iu.push(1);
				}
			}
			corrMean = sum / iu.length;
		}
		const expCorr: number | undefined = spec.selftest.corrMean;
		ok =
			(expCorr === undefined || Math.abs(corrMean - expCorr) < 0.03) &&
			spec.name === arm.replace(/[EG]\d+/g, "") &&
			cols.every((c) => c >= 0) &&
			dMean < 0.4 &&
			// PX learning has a heavy-tailed good-year multiplier: a 4000-draw sd is noisier than for Gaussian specs
			dSd < (spec.family === "PX" ? 0.2 : 0.08) &&
			corrFtTp < 0.6;
		detail = { dMean, dSd, corrMean, expCorr, specName: spec.name };
	}
	return { arm, ok, corrFtTp, mean, sd, ...detail };
}

function pairedRandom(seed: number) {
	let state = seed | 0;
	return () => {
		state = (state + 0x6d2b79f5) | 0;
		let n = Math.imul(state ^ (state >>> 15), state | 1);
		n ^= n + Math.imul(n ^ (n >>> 7), n | 61);
		return ((n ^ (n >>> 14)) >>> 0) / 4294967296;
	};
}

// PX9r independent player-experience audit: optional fantasy draft of the whole real league right after opening
// (GROWTH_AUDIT_FANTASY=1). Team order is a seeded shuffle; every team is AI (spectator), autoPlay runs the picks.
async function startFantasyDraft() {
	const tids = (await idb.cache.teams.getAll())
		.filter((t) => !t.disabled)
		.map((t) => t.tid);
	random.shuffle(tids);
	await phase.newPhase(PHASE.FANTASY_DRAFT, {}, tids);
	return tids;
}

// ---------------------------------------------------------------- study 814: fixed-input GameSim interventions
// On the opening league (regular season, day 1): every intervention changes the ratings of a random half of the
// rostered players, re-sorts rosters and reloads teams as the game does, then replays the same schedule of games with
// the same random numbers as the untouched baseline (common random numbers, no injuries). The own-player effect is
// treated minus control of (intervened - baseline) box stats; teammates and opponents adapt as they would in play.
const R15 = ["hgt", "stre", "spd", "jmp", "endu", "ins", "dnk", "ft", "fg", "tp", "oiq", "diq", "drb", "pss", "reb"] as const;
const STAT_KEYS = ["min", "pts", "fg", "fga", "fgAtRim", "fgaAtRim", "fgLowPost", "fgaLowPost", "fgMidRange", "fgaMidRange",
	"tp", "tpa", "ft", "fta", "orb", "drb", "ast", "tov", "stl", "blk", "pf", "pm"] as const;
function interventions() {
	const list: { name: string; d: Record<string, number> }[] = [];
	for (const k of R15) {
		list.push({ name: `${k}+8`, d: { [k]: 8 } }, { name: `${k}-8`, d: { [k]: -8 } });
	}
	// five years of the verified physical path at 31-35 (PX8k = R8L means), and of PX8k's own skill change there
	const phys5 = { stre: -1.5, spd: -7.5, jmp: -5, endu: -10 };
	const skill5 = { ins: -1.7, dnk: -3.2, ft: -1.4, fg: -1.6, tp: -2.0, oiq: -3.9, diq: -1.4, drb: -2.1, pss: -2.3, reb: -2.4 };
	list.push({ name: "phys5", d: phys5 }, { name: "skill5", d: skill5 }, { name: "phys5+skill5", d: { ...phys5, ...skill5 } });
	return list;
}
async function interventionStudy(out: string, seed: number, start: number) {
	const rounds = Number(process.env.GROWTH_INTERVENE_ROUNDS ?? 60);
	const players = (await idb.cache.players.indexGetAll("playersByTid", [0, Infinity])) as any[];
	const tids = [...new Set(players.map((p) => p.tid))].sort((x, y) => x - y);
	const original = new Map(players.map((p) => [p.pid, { ...p.ratings.at(-1) }]));
	const rng = pairedRandom(7000 + seed);
	const schedule: [number, number][] = [];
	for (let r = 0; r < rounds; r++) {
		const order = [...tids];
		for (let i = order.length - 1; i > 0; i--) {
			const j = Math.floor(rng() * (i + 1));
			[order[i], order[j]] = [order[j]!, order[i]!];
		}
		for (let i = 0; i + 1 < order.length; i += 2) {
			schedule.push([order[i]!, order[i + 1]!]);
		}
	}
	const sortAll = async () => {
		for (const tid of tids) {
			await teamCore.rosterAutoSort(tid);
		}
	};
	const setRatings = async (delta: Record<string, number> | undefined, treated: Set<number>) => {
		for (const p of players) {
			const r = p.ratings.at(-1);
			Object.assign(r, original.get(p.pid));
			if (delta && treated.has(p.pid)) {
				for (const [k, v] of Object.entries(delta)) {
					r[k] = helpers.bound(Math.round(original.get(p.pid)![k] + v), 0, 100);
				}
				r.ovr = player.ovr(r);
				r.skills = player.skills(r);
			}
			await idb.cache.players.put(p);
		}
		await sortAll();
	};
	const runAll = async () => {
		Math.random = pairedRandom(8000 + seed);
		const teams = await loadTeams(tids, {} as never);
		const sums = new Map<number, number[]>();
		schedule.forEach(([a, b], gi) => {
			Math.random = pairedRandom(100000 * seed + gi);
			const res = new GameSim({
				gid: gi,
				day: 1,
				teams: [structuredClone(teams[a]), structuredClone(teams[b])] as never,
				doPlayByPlay: false,
				homeCourtFactor: 1,
				allStarGame: false,
				baseInjuryRate: 0,
				neutralSite: true,
			}).run();
			for (const tm of res.team as any[]) {
				for (const pl of tm.player) {
					const row = sums.get(pl.id) ?? new Array(STAT_KEYS.length + 1).fill(0);
					STAT_KEYS.forEach((k, i) => {
						row[i] += pl.stat[k] ?? 0;
					});
					row[STAT_KEYS.length] += pl.stat.min > 0 ? 1 : 0;
					sums.set(pl.id, row);
				}
			}
		});
		return Object.fromEntries(sums);
	};
	await setRatings(undefined, new Set());
	const t0 = Date.now();
	const base = await runAll();
	const baseSeconds = (Date.now() - t0) / 1000;
	const results = [];
	for (const [i, iv] of interventions().entries()) {
		const pick = pairedRandom(9000 + 31 * seed + i);
		const treated = new Set(players.filter(() => pick() < 0.5).map((p) => p.pid));
		await setRatings(iv.d, treated);
		results.push({ ...iv, treated: [...treated], sums: await runAll() });
	}
	await setRatings(undefined, new Set());
	const payload = {
		start,
		seed,
		rounds,
		games: schedule.length,
		baseSeconds,
		statKeys: [...STAT_KEYS, "gp"],
		players: players.map((p) => ({
			pid: p.pid, tid: p.tid, slug: p.srID, age: g.get("season") - p.born.year, pos: original.get(p.pid)!.pos,
			ovr: original.get(p.pid)!.ovr, ratings: Object.fromEntries(R15.map((k) => [k, original.get(p.pid)![k]])),
		})),
		base,
		results,
	};
	writeFileSync(join(out, `intervene__${start}__${seed}.json.gz`), gzipSync(JSON.stringify(payload)), { flag: "wx" });
}

async function open(start: number, lid: number) {
	const options: GetLeagueOptionsReal = {
		type: "real",
		season: start,
		phase: PHASE.PRESEASON,
		includePlayers: true,
		randomDebuts: false,
		randomDebutsKeepCurrent: false,
		realDraftRatings: "rookie",
		realStats: "allActiveHOF",
	};
	const input = await realRosters.getLeague(options);
	const settings = getDefaultSettings();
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
			input.gameAttributes,
			key as keyof GameAttributesLeague,
		);
		if (value !== undefined) {
			(settings as Record<string, unknown>)[key] =
				key === "repeatSeason" ? (value as { type?: string })?.type : value;
		}
	}
	Object.assign(settings, {
		realStats: "allActiveHOF",
		realPlayerDeterminism: 0,
		realDraftRatings: "rookie",
		spectator: true,
	});
	await league.createStream(createStreamFromLeagueObject(input), {
		conditions: {},
		confs: input.gameAttributes.confs,
		divs: input.gameAttributes.divs,
		fromFile: {
			gameAttributes: input.gameAttributes,
			hasRookieContracts: true,
			maxGid: undefined,
			startingSeason: input.startingSeason,
			teams: input.teams,
			version: input.version,
		},
		getLeagueOptions: options,
		keptKeys: new Set([
			...Object.keys(input).filter(
				(key) => key !== "version" && key !== "meta",
			),
			"startingSeason",
			"version",
		]),
		lid,
		name: `Growth R6 ${start}`,
		setLeagueCreationStatus: () => {},
		settings,
		shuffleRosters: false,
		startingSeasonFromInput: undefined,
		teamsFromInput: helpers.addPopRank(input.teams),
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
}

async function openingReceipt() {
	const players = (await idb.cache.players.getAll()).sort(
		(a, b) => a.pid - b.pid,
	);
	const env = [
		"salaryCap",
		"minContract",
		"maxContract",
		"salaryCapType",
		"numGames",
		"quarterLength",
		"threePointTendencyFactor",
		"twoPointAccuracyFactor",
		"injuryRate",
		"spectator",
		"realPlayerDeterminism",
	] as const;
	return {
		env: Object.fromEntries(env.map((key) => [key, g.get(key)])),
		teams: digest(
			(await idb.cache.teams.getAll())
				.sort((a, b) => a.tid - b.tid)
				.map((t) => [t.tid, t.cid, t.did, t.abbrev, t.disabled]),
		),
		players: digest(
			players.map((p) => {
				const r = p.ratings.at(-1)! as PlayerRatings;
				return [
					p.pid,
					p.srID,
					p.tid,
					p.born.year,
					p.draft.year,
					p.draft.round,
					p.draft.pick,
					p.contract.amount,
					p.contract.exp,
					p.injury,
					r.season,
					r.ovr,
					r.pos,
					...skills.map((key) => r[key]),
				];
			}),
		),
		potential: digest(players.map((p) => [p.pid, p.ratings.at(-1)!.pot])),
		playerCount: players.length,
	};
}

async function snapshot() {
	const season = g.get("season");
	const teams = await idb.cache.teamSeasons.indexGetAll(
		"teamSeasonsBySeasonTid",
		[
			[season - 1, -Infinity],
			[season - 1, Infinity],
		],
	);
	const players = (await idb.cache.players.getAll())
		.filter((p) => p.tid >= PLAYER.FREE_AGENT)
		.sort((a, b) => a.pid - b.pid);
	return {
		season,
		cap: g.get("salaryCap"),
		teamRecords: teams.map((t) => [
			t.tid,
			t.won,
			t.lost,
			t.tied ?? 0,
			t.playoffRoundsWon,
		]),
		market: players.map((p) => [
			p.pid,
			p.tid,
			p.contract.amount,
			p.contract.exp,
			p.injury.gamesRemaining,
		]),
	};
}

async function snapshotDraftClass(draftYear: number) {
	const undrafted = (
		await idb.cache.players.indexGetAll("playersByTid", PLAYER.UNDRAFTED)
	)
		.filter((p) => p.draft.year === draftYear)
		.sort((a, b) => a.pid - b.pid);
	return {
		season: draftYear,
		prospects: undrafted.map((p) => {
			const r = p.ratings.at(-1)! as PlayerRatings;
			return {
				pid: p.pid,
				firstName: p.firstName,
				lastName: p.lastName,
				srID: p.srID ?? null,
				real: !!p.real,
				born: p.born.year,
				hgt: p.hgt,
				weight: p.weight,
				college: p.college,
				draft: {
					year: p.draft.year,
					ovr: p.draft.ovr,
					pot: p.draft.pot,
					skills: p.draft.skills ?? [],
				},
				ratings: {
					season: r.season,
					ovr: r.ovr,
					pot: r.pot,
					pos: r.pos,
					fuzz: r.fuzz,
					skills: r.skills ?? [],
					...Object.fromEntries(skills.map((key) => [key, r[key]])),
				},
			};
		}),
	};
}

function mapStatRow(s: any) {
	return {
		season: s.season,
		tid: s.tid,
		playoffs: !!s.playoffs,
		...Object.fromEntries(statsKeys.map((key) => [key, s[key] ?? 0])),
	};
}

const withDevelopmentTrace = (trace: unknown[][]) => {
	const develop = player.develop;
	return vi.spyOn(player, "develop").mockImplementation(async (...args) => {
		const [p, years, newPlayer, coaching] = args;
		const rating = p.ratings.at(-1);
		if (
			years !== 1 || newPlayer !== false || !rating ||
			p.tid < PLAYER.FREE_AGENT || rating.season !== g.get("season") ||
			!("pid" in p) || typeof p.pid !== "number"
		) {
			return develop(...args);
		}
		const before = rating as PlayerRatings;
		const start = skills.map((key) => before[key]);
		const [basisOvr, basisPot] = [before.ovr, before.pot];
		const priorRows = p.ratings.filter((r) => r.season === before.season - 1);
		const firstPriorRatings = priorRows[0] as PlayerRatings | undefined;
		const result = await develop(...args);
		const after = p.ratings.at(-1)! as PlayerRatings;
		trace.push([
			p.pid, p.srID ?? null, p.tid, after.season, after.season - p.born.year,
			coaching ?? null, !!before.locked, basisOvr, basisPot, after.ovr, after.pot,
			firstPriorRatings ? skills.map((key) => firstPriorRatings[key]) : null,
			start, skills.map((key) => after[key]),
		]);
		return result;
	});
};

const developmentTraceKeys = [
	"pid", "srID", "tid", "season", "age", "coaching", "locked",
	"beforeOvr", "beforePot", "afterOvr", "afterPot",
	"firstPriorRatings", "before", "after",
] as const;

async function openingAbility() {
	return (await idb.cache.players.getAll())
		.filter((p) => p.tid >= PLAYER.UNDRAFTED)
		.sort((a, b) => a.pid - b.pid)
		.map((p) => {
			const r = p.ratings.at(-1)! as PlayerRatings;
			return [p.pid, p.srID ?? null, p.tid, p.born.year, p.draft.year, r.season,
				r.pos, r.ovr, r.pot, r.fuzz, skills.map((key) => r[key])];
		});
}

const openingAbilityKeys = [
	"pid", "srID", "tid", "born", "draftYear", "season", "pos", "ovr", "pot", "fuzz", "ratings",
] as const;

async function exportLeagueAudit(
	start: number,
	arm: string,
	selfTest: ReturnType<typeof formulaSelfTest>,
	seed: number,
	years: number,
	opening: Awaited<ReturnType<typeof openingReceipt>>,
	openingMarket: Awaited<ReturnType<typeof snapshot>>["market"],
	snapshots: Awaited<ReturnType<typeof snapshot>>[],
	draftClasses: Awaited<ReturnType<typeof snapshotDraftClass>>[],
	timings: { season: number; seconds: number }[],
	extra?: {
		openingAbility: Awaited<ReturnType<typeof openingAbility>>;
		developmentTrace: unknown[][];
	},
) {
	await idb.cache.flush();
	const rawPlayers = await idb.league.getAll("players");
	const teams = await idb.league.getAll("teams");
	const teamSeasons = await idb.league.getAll("teamSeasons");
	const teamStats = await idb.league.getAll("teamStats");
	const awards = await idb.league.getAll("awards");
	const draftLotteryResults = await idb.league.getAll("draftLotteryResults");
	const playoffSeries = await idb.league.getAll("playoffSeries");

	const players = rawPlayers.map((p) => ({
		pid: p.pid,
		firstName: p.firstName,
		lastName: p.lastName,
		srID: p.srID ?? null,
		real: !!p.real,
		born: p.born.year,
		hgt: p.hgt,
		weight: p.weight,
		college: p.college,
		tid: p.tid,
		retiredYear: p.retiredYear ?? null,
		diedYear: p.diedYear ?? null,
		hof: (p as any).hof ?? false,
		contract: p.contract,
		salaries: p.salaries.length,
		draft: {
			year: p.draft.year,
			pick: p.draft.pick,
			round: p.draft.round,
			tid: p.draft.tid,
			originalTid: p.draft.originalTid,
			ovr: p.draft.ovr,
			pot: p.draft.pot,
			skills: p.draft.skills ?? [],
		},
		awards: p.awards ?? [],
		ratings: p.ratings.map((r) => ({
			season: r.season,
			ovr: r.ovr,
			pot: r.pot,
			pos: r.pos,
			fuzz: r.fuzz,
			locked: !!r.locked,
			injuryIndex: (r as any).injuryIndex ?? null,
			skills: r.skills ?? [],
			...Object.fromEntries(
				skills.map((key) => [key, (r as PlayerRatings)[key]]),
			),
		})),
		stats: p.stats.filter((s) => !s.playoffs).map(mapStatRow),
		playoffs: p.stats
			.filter((s) => s.playoffs && s.season >= start)
			.map(mapStatRow),
		injuries: (p.injuries ?? []).map((i) => ({
			season: i.season,
			type: i.type,
			games: i.games,
			ovrDrop: i.ovrDrop ?? 0,
			potDrop: (i as any).potDrop ?? 0,
		})),
		transactions: (p.transactions ?? []).map((t) => ({
			season: t.season,
			phase: t.phase,
			tid: t.tid,
			type: t.type,
			...(t.type === "trade" ? { fromTid: t.fromTid } : {}),
			...(t.type === "draft" ? { pickNum: (t as any).pickNum } : {}),
		})),
		firstNBAContract: p.firstNBAContract ?? null,
		salaryHistory: p.salaries,
	}));

	const settingsUsed = Object.fromEntries(
		settingsKeys.map((key) => [key, g.get(key)]),
	);

	return {
		arm,
		selfTest,
		start,
		seed,
		years,
		opening,
		openingMarket,
		...(extra ? { ...extra, ratingKeys: skills, openingAbilityKeys, developmentTraceKeys } : {}),
		snapshots,
		draftClasses,
		timings,
		settingsUsed,
		teams: teams.map((t) => ({
			tid: t.tid,
			cid: t.cid,
			did: t.did,
			region: t.region,
			name: t.name,
			abbrev: t.abbrev,
			disabled: !!t.disabled,
			pop: t.pop,
		})),
		teamSeasons,
		teamStats,
		awards,
		draftLotteryResults,
		playoffSeries,
		players,
	};
}

async function advance(
	target: number,
	beat: (event: string, details?: object) => void,
) {
	let error: unknown;
	const began = Date.now();
	let lastBeat = began;
	let idleSince = began;
	local.autoPlayUntil = {
		season: target,
		phase: PHASE.PRESEASON,
		start: began,
	};
	const reportError = vi
		.spyOn(console, "error")
		.mockImplementation((...args) => {
			const failure = args.find((arg): arg is Error => arg instanceof Error);
			if (failure) {
				error ??= failure;
				beat("error", { error: failure.stack ?? failure.message });
			}
		});
	try {
		void league.autoPlay({}).catch((failure) => {
			error = failure;
		});
		while (true) {
			if (error) {
				throw error;
			}
			const active =
				lock.get("newPhase") || lock.get("gameSim") || lock.get("drafting");
			if (
				g.get("season") === target &&
				g.get("phase") === PHASE.PRESEASON &&
				!active &&
				!local.autoPlayUntil
			) {
				return;
			}
			const now = Date.now();
			if (active) {
				idleSince = now;
			}
			if (now - lastBeat >= 60_000) {
				beat("running", { target, active });
				lastBeat = now;
			}
			if (now - idleSince >= 120_000 || now - began >= 80 * 60_000) {
				throw new Error(`Auto Play stopped before preseason ${target}`);
			}
			await delay(200);
		}
	} finally {
		reportError.mockRestore();
	}
}

test.runIf(Boolean(process.env.GROWTH_RD_OUT))(
	"advances the native basketball worker and exports full audit data",
	async () => {
		const out = process.env.GROWTH_RD_OUT!;
		const start = Number(process.env.GROWTH_RD_START);
		const seed = Number(process.env.GROWTH_RD_SEED);
		const years = Number(process.env.GROWTH_RD_YEARS ?? 0);
		const arm = process.env.GROWTH_RD_ARM ?? "";
		expect(["OLD", "PD8", "PD8G4", "PD9", "PD9A", "PD9C", "PD9R", "PD9U", "R7A", "R7B", "R7C", "R7D", "R8E", "R8H", "R8F", "R8P", "R8Q", "R8X", "R8V", "R8M", "R8L", "R8T", "R8U", "R8W", "R8Y", "R8Z", "R8N", "OFF", "PX6", "PX6B", "PX7e", "PX8d", "PX8h", "PX8k", "PX8kY", "PX9a", "PX9nn", "PX9e", "PX9b", "PX9c", "PX9g", "PX9s", "PX9v", "PX9w", "PX9x", "PX9y", "PX9z", "PX9q", "PX9r"].includes(arm)).toBe(true);
		expect(
			Number.isInteger(start) &&
				start > 1900 &&
				Number.isInteger(seed) &&
				seed > 0,
		).toBe(true);
		expect([0, 10, 20].includes(years)).toBe(true);
		if (years > 0) {
			expect(
				process.platform === "linux" && process.env.GITHUB_ACTIONS === "true",
			).toBe(true);
		}
		mkdirSync(out, { recursive: true });
		const beat = (event: string, details = {}) =>
			appendFileSync(
				join(out, "heartbeat.jsonl"),
				`${JSON.stringify({ event, season: g.get("season"), phase: g.get("phase"), ...details })}\n`,
			);
		const originalRandom = Math.random;
		const originalFetch = globalThis.fetch;
		const fetchFixture = vi
			.spyOn(globalThis, "fetch")
			.mockImplementation((url, options) =>
				originalFetch(
					url === "/gen/real-player-stats.json"
						? "/gen/real-player-stats.basketball.json"
						: url,
					options,
				),
			);
		let pruneTimer: ReturnType<typeof setInterval> | undefined;
		let traceSpy: ReturnType<typeof withDevelopmentTrace> | undefined;
		try {
			const selfTest = formulaSelfTest(arm);
			writeFileSync(join(out, "selftest.json"), JSON.stringify(selfTest));
			expect(selfTest.ok).toBe(true);
			if (arm.startsWith("R8")) {
				// NBA-adaptation step: counts completed seasons with games since the draft (see develop.pd.ts)
				const { experienceStep } = await import("../../../../src/worker/core/player/develop.ts");
				const row = (season: number, gp: number, playoffs = false) => ({ season, gp, playoffs });
				const cases: [unknown, number, number][] = [
					[{ draft: { year: 2010 }, stats: [row(2011, 50)] }, 2012, 1],
					[{ draft: { year: 2010 }, stats: [row(2011, 50), row(2011, 5, true), row(2012, 3)] }, 2013, 2],
					[{ draft: { year: 2010 }, stats: [row(2011, 50), row(2012, 3), row(2013, 60)] }, 2014, 0],
					[{ draft: { year: 2010 }, stats: [row(2011, 0), row(2012, 40)] }, 2013, 1],
					[{ draft: { year: 2010 }, stats: [row(2011, 50)] }, 2013, 0],
					[{ draft: { year: 2004 }, stats: [row(2011, 50)] }, 2012, 0],
				];
				const got = cases.map(([pl, season]) => experienceStep(pl as never, season));
				writeFileSync(join(out, "experience_selftest.json"), JSON.stringify(got));
				expect(got).toEqual(cases.map((c) => c[2]));
				const { experienceDone } = await import("../../../../src/worker/core/player/develop.ts");
				const done = cases.map(([pl, season]) => experienceDone(pl as never, season));
				writeFileSync(join(out, "experience_done_selftest.json"), JSON.stringify(done));
				expect(done).toEqual([1, 2, 2, 1, 1, 2]);
			}
			Math.random = pairedRandom(1000 + seed);
			if (process.env.GROWTH_AUDIT_OPENING === "shared") {
				process.env.GROWTH_AUDIT_OPENING_MODEL = "OLD";
			}
			try {
				await open(start, 791001);
			} finally {
				delete process.env.GROWTH_AUDIT_OPENING_MODEL;
			}
			const opening = await openingReceipt();
			const openingMarket = (await snapshot()).market;
			const openingRows = process.env.GROWTH_AUDIT_OPENING ? await openingAbility() : undefined;
			beat("opened", { opening });
			Math.random = pairedRandom(2000 + seed);
			// the shuffle draws first from the same fresh stream in every arm, so all arms share the draft order
			const fantasyOrder =
				process.env.GROWTH_AUDIT_FANTASY === "1" ? await startFantasyDraft() : null;
			beat("fantasy", { fantasyOrder });
			if (years === 0) {
				await phase.newPhase(PHASE.REGULAR_SEASON, {});
				if (process.env.GROWTH_INTERVENE) {
					await interventionStudy(out, seed, start);
					return;
				}
				await game.play(1, {});
				const games = await idb.cache.games.getAll();
				expect(games.length).toBeGreaterThan(0);
				writeFileSync(
					join(out, "probe.json"),
					JSON.stringify({
						start,
						seed,
						arm,
						opening,
						games: games.length,
						...(openingRows ? { openingAbility: openingRows, openingAbilityKeys, ratingKeys: skills } : {}),
					}),
					{ flag: "wx" },
				);
				return;
			}

			const db = unwrap(idb.league as unknown as IDBPDatabase) as unknown as {
				_rawDatabase: { transactions: { _state: string }[] };
			};
			const prune = () => {
				db._rawDatabase.transactions = db._rawDatabase.transactions.filter(
					(transaction) => transaction._state !== "finished",
				);
			};
			prune();
			pruneTimer = setInterval(prune, 2000);

			const developmentTrace: unknown[][] = [];
			if (openingRows) traceSpy = withDevelopmentTrace(developmentTrace);
			const snapshots = [];
			const draftClasses = [await snapshotDraftClass(start)];
			const timings = [];
			for (let i = 1; i <= years; i++) {
				const target = start + i;
				beat("start", { target });
				const time = Date.now();
				const firstTrace = developmentTrace.length;
				await advance(target, beat);
				if (traceSpy) expect(developmentTrace.length - firstTrace).toBeGreaterThan(300);
				snapshots.push(await snapshot());
				draftClasses.push(await snapshotDraftClass(target));
				timings.push({ season: target, seconds: (Date.now() - time) / 1000 });
				beat("completed", timings.at(-1));
				const stores = ["games", "events", "playerFeats", "messages"] as const;
				for (const store of stores) {
					await idb.cache[store].clear();
				}
				await idb.cache.flush();
				const tx = idb.league.transaction(stores, "readwrite");
				for (const store of stores) {
					await tx.objectStore(store).clear();
				}
				await tx.done;
				prune();
			}

			const payload = await exportLeagueAudit(
				start,
				arm,
				selfTest,
				seed,
				years,
				opening,
				openingMarket,
				snapshots,
				draftClasses,
				timings,
				openingRows ? { openingAbility: openingRows, developmentTrace } : undefined,
			);

			writeFileSync(
				join(out, `full__${start}__${arm}__${seed}.json.gz`),
				gzipSync(JSON.stringify({ ...payload, fantasyOrder })),
				{ flag: "wx" },
			);
		} catch (error) {
			beat("failed", {
				error: error instanceof Error ? error.stack : String(error),
			});
			throw error;
		} finally {
			traceSpy?.mockRestore();
			clearInterval(pruneTimer);
			local.autoPlayUntil = undefined;
			idb.cache?.stopAutoFlush();
			idb.league?.close();
			Math.random = originalRandom;
			fetchFixture.mockRestore();
		}
	},
	6 * 3_600_000,
);
