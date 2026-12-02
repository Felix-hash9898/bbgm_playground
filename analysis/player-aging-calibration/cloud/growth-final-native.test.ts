import "fake-indexeddb/auto";
import { type IDBPDatabase, unwrap } from "@dumbmatter/idb";
import { createHash } from "node:crypto";
import { appendFileSync, mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { setTimeout as delay } from "node:timers/promises";
import { gzipSync } from "node:zlib";
import { expect, test, vi } from "vitest";
import { PHASE, PLAYER } from "../../../src/common/index.ts";
import type {
	GameAttributesLeague,
	GetLeagueOptionsReal,
} from "../../../src/common/types.ts";
import type { PlayerRatings } from "../../../src/common/types.basketball.ts";
import unwrapGameAttribute from "../../../src/common/unwrapGameAttribute.ts";
import {
	game,
	league,
	phase,
	realRosters,
} from "../../../src/worker/core/index.ts";
import createStreamFromLeagueObject from "../../../src/worker/core/league/create/createStreamFromLeagueObject.ts";
import { Cache, connectLeague, idb } from "../../../src/worker/db/index.ts";
import { g, helpers, local, lock } from "../../../src/worker/util/index.ts";
import { getDefaultSettings } from "../../../src/worker/views/newLeague.ts";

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
const stats = [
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
	"pf",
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
	"spectator",
	"realPlayerDeterminism",
] as const;
const digest = (value: unknown) =>
	createHash("sha256").update(JSON.stringify(value)).digest("hex");

function pairedRandom(seed: number) {
	let state = seed | 0;
	return () => {
		state = (state + 0x6d2b79f5) | 0;
		let n = Math.imul(state ^ (state >>> 15), state | 1);
		n ^= n + Math.imul(n ^ (n >>> 7), n | 61);
		return ((n ^ (n >>> 14)) >>> 0) / 4294967296;
	};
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
		name: `K native ${start}`,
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

async function exportPlayers(start: number) {
	await idb.cache.flush();
	const players = await idb.league.getAll("players");
	return players.map((p) => ({
		pid: p.pid,
		srID: p.srID ?? null,
		real: !!p.real,
		born: p.born.year,
		tid: p.tid,
		retiredYear: p.retiredYear ?? null,
		contract: p.contract,
		salaries: p.salaries.length,
		draft: { year: p.draft.year, pick: p.draft.pick, round: p.draft.round },
		ratings: p.ratings.map((r) => ({
			season: r.season,
			ovr: r.ovr,
			pot: r.pot,
			pos: r.pos,
			locked: !!r.locked,
			...Object.fromEntries(
				skills.map((key) => [key, (r as PlayerRatings)[key]]),
			),
		})),
		stats: p.stats
			.filter((s) => !s.playoffs)
			.map((s) => ({
				season: s.season,
				tid: s.tid,
				...Object.fromEntries(stats.map((key) => [key, s[key] ?? 0])),
			})),
		injuries: (p.injuries ?? []).map((i) => ({
			season: i.season,
			type: i.type,
			games: i.games,
			ovrDrop: i.ovrDrop ?? 0,
		})),
		transactions: (p.transactions ?? []).map((t) => ({
			season: t.season,
			phase: t.phase,
			tid: t.tid,
			type: t.type,
			...(t.type === "trade" ? { fromTid: t.fromTid } : {}),
		})),
		firstNBAContract: p.firstNBAContract ?? null,
		salaryHistory: p.salaries,
		playoffs: p.stats
			.filter((s) => s.playoffs && s.season >= start)
			.map(({ season, tid, gp, min }) => ({ season, tid, gp, min })),
	}));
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

test.runIf(Boolean(process.env.GROWTH_MIGRATION_OUT))(
	"advances the native K worker and exports acceptance inputs",
	async () => {
		const out = process.env.GROWTH_MIGRATION_OUT!;
		const start = Number(process.env.GROWTH_MIGRATION_START);
		const seed = Number(process.env.GROWTH_MIGRATION_SEED);
		const years = Number(process.env.GROWTH_MIGRATION_YEARS ?? 0);
		expect(
			Number.isInteger(start) &&
				start > 1900 &&
				Number.isInteger(seed) &&
				seed > 0,
		).toBe(true);
		expect([0, 6, 18].includes(years)).toBe(true);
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
		try {
			Math.random = pairedRandom(1000 + seed);
			await open(start, 791001);
			const opening = await openingReceipt();
			const openingMarket = (await snapshot()).market;
			beat("opened", { opening });
			if (years === 0 && process.env.GROWTH_MIGRATION_OPEN_ONLY === "1") {
				const players = (await idb.cache.players.getAll()).sort(
					(a, b) => a.pid - b.pid,
				);
				writeFileSync(
					join(out, "opening.json.gz"),
					gzipSync(
						JSON.stringify({
							opening,
							players: players.map((p) => ({
								pid: p.pid,
								srID: p.srID,
								real: p.real ?? false,
								tid: p.tid,
								born: p.born.year,
								draft: p.draft.year,
								ratings: p.ratings.at(-1),
								contract: p.contract,
								injury: p.injury,
							})),
						}),
					),
					{ flag: "wx" },
				);
				return;
			}
			Math.random = pairedRandom(2000 + seed);
			if (years === 0) {
				await phase.newPhase(PHASE.REGULAR_SEASON, {});
				await game.play(1, {});
				const games = await idb.cache.games.getAll();
				const players = await idb.cache.players.getAll();
				const choices = players.filter((p) =>
					p.stats.some(
						(s) => s.season === start && !s.playoffs && (s.chN ?? 0) > 0,
					),
				);
				expect(games.length).toBeGreaterThan(0);
				expect(choices.length).toBeGreaterThan(0);
				writeFileSync(
					join(out, "probe.json"),
					JSON.stringify({
						start,
						seed,
						opening,
						openingMarket,
						games: games.length,
						choices: choices.length,
					}),
					{ flag: "wx" },
				);
				return;
			}
			// fake-indexeddb 6.2.5 retains completed transactions in RAM. This only prunes finished test-library bookkeeping.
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
			const snapshots = [];
			const timings = [];
			for (let i = 1; i <= years; i++) {
				const target = start + i;
				beat("start", { target });
				const time = Date.now();
				await advance(target, beat);
				snapshots.push(await snapshot());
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
			const players = await exportPlayers(start);
			const settingsUsed = Object.fromEntries(
				settingsKeys.map((key) => [key, g.get(key)]),
			);
			writeFileSync(
				join(out, `full__${start}__K-native__${seed}.json.gz`),
				gzipSync(
					JSON.stringify({
						arm: "K-native",
						start,
						seed,
						years,
						opening,
						openingMarket,
						snapshots,
						timings,
						settingsUsed,
						players,
					}),
				),
				{ flag: "wx" },
			);
		} catch (error) {
			beat("failed", {
				error: error instanceof Error ? error.stack : String(error),
			});
			throw error;
		} finally {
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
