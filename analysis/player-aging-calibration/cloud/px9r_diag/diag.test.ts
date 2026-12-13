import "fake-indexeddb/auto";
import { type IDBPDatabase, unwrap } from "@dumbmatter/idb";
import { appendFileSync, mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { setTimeout as delay } from "node:timers/promises";
import { gzipSync } from "node:zlib";
import { expect, test, vi } from "vitest";
import { LEAGUE_DATABASE_VERSION, PHASE, PLAYER } from "../../../../src/common/index.ts";
import type {
	GameAttributesLeague,
	GetLeagueOptionsReal,
} from "../../../../src/common/types.ts";
import type { PlayerRatings } from "../../../../src/common/types.basketball.ts";
import unwrapGameAttribute from "../../../../src/common/unwrapGameAttribute.ts";
import {
	league,
	player,
	realRosters,
} from "../../../../src/worker/core/index.ts";
import createStreamFromLeagueObject from "../../../../src/worker/core/league/create/createStreamFromLeagueObject.ts";
import { Cache, connectLeague, idb } from "../../../../src/worker/db/index.ts";
import { defaultGameAttributes, g, helpers, local, lock } from "../../../../src/worker/util/index.ts";
import { getDefaultSettings } from "../../../../src/worker/views/newLeague.ts";

const skills = [
	"hgt", "stre", "spd", "jmp", "endu", "ins", "dnk", "ft", "fg", "tp",
	"oiq", "diq", "drb", "pss", "reb",
] as const;

const statsKeys = [
	"gp", "gs", "min", "pts", "fg", "fga", "tp", "tpa", "ft", "fta",
	"orb", "drb", "ast", "tov", "stl", "blk", "ba", "pf", "pm",
	"fgAtRim", "fgaAtRim", "fgLowPost", "fgaLowPost", "fgMidRange", "fgaMidRange",
	"per", "ows", "dws", "obpm", "dbpm", "ewa", "vorp", "chN", "ch3",
] as const;

const settingsKeys = [
	"salaryCap", "minContract", "maxContract", "luxuryPayroll", "minPayroll",
	"salaryCapType", "maxRosterSize", "minRosterSize", "numGames", "quarterLength",
	"threePointTendencyFactor", "threePointAccuracyFactor", "twoPointAccuracyFactor",
	"ftAccuracyFactor", "injuryRate", "spectator", "realPlayerDeterminism",
] as const;

function pairedRandom(seed: number) {
	let state = seed | 0;
	return () => {
		state = (state + 0x6d2b79f5) | 0;
		let n = Math.imul(state ^ (state >>> 15), state | 1);
		n ^= n + Math.imul(n ^ (n >>> 7), n | 61);
		return ((n ^ (n >>> 14)) >>> 0) / 4294967296;
	};
}

async function openLeague(mode: string, start: number, lid: number) {
	if (mode === "random") {
		const settings = getDefaultSettings();
		Object.assign(settings, {
			spectator: true,
			realPlayerDeterminism: 0,
		});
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
			name: `Diag Random ${start}`,
			setLeagueCreationStatus: () => {},
			settings,
			shuffleRosters: false,
			startingSeasonFromInput: String(start),
			teamsFromInput: helpers.addPopRank(helpers.getTeamsDefault()),
			tid: 0,
		});
	} else {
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
			if (["noStartingInjuries", "randomization", "realStats", "giveMeWorstRoster"].includes(key)) {
				continue;
			}
			const value = unwrapGameAttribute(input.gameAttributes, key as keyof GameAttributesLeague);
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
				...Object.keys(input).filter((key) => key !== "version" && key !== "meta"),
				"startingSeason",
				"version",
			]),
			lid,
			name: `Diag ${mode === "fd" ? "FD" : "Real"} ${start}`,
			setLeagueCreationStatus: () => {},
			settings,
			shuffleRosters: mode === "fd",
			startingSeasonFromInput: undefined,
			teamsFromInput: helpers.addPopRank(input.teams),
			tid: 0,
		});
	}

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

async function snapshot() {
	const season = g.get("season");
	const teams = await idb.cache.teamSeasons.indexGetAll("teamSeasonsBySeasonTid", [
		[season - 1, -Infinity],
		[season - 1, Infinity],
	]);
	const players = (await idb.cache.players.getAll())
		.filter((p) => p.tid >= PLAYER.FREE_AGENT)
		.sort((a, b) => a.pid - b.pid);
	return {
		season,
		cap: g.get("salaryCap"),
		teamRecords: teams.map((t) => [t.tid, t.won, t.lost, t.tied ?? 0, t.playoffRoundsWon]),
		market: players.map((p) => [p.pid, p.tid, p.contract.amount, p.contract.exp, p.injury.gamesRemaining]),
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

async function exportLeagueAudit(
	start: number,
	arm: string,
	mode: string,
	seed: number,
	years: number,
	openingMarket: Awaited<ReturnType<typeof snapshot>>["market"],
	snapshots: Awaited<ReturnType<typeof snapshot>>[],
	timings: { season: number; seconds: number }[],
) {
	await idb.cache.flush();
	const rawPlayers = await idb.league.getAll("players");
	const teams = await idb.league.getAll("teams");
	const teamSeasons = await idb.league.getAll("teamSeasons");

	const players = rawPlayers.map((p) => ({
		pid: p.pid,
		firstName: p.firstName,
		lastName: p.lastName,
		srID: p.srID ?? null,
		real: !!p.real,
		born: p.born.year,
		hgt: p.hgt,
		weight: p.weight,
		tid: p.tid,
		retiredYear: p.retiredYear ?? null,
		hof: (p as any).hof ?? false,
		contract: p.contract,
		draft: {
			year: p.draft.year,
			pick: p.draft.pick,
			round: p.draft.round,
			ovr: p.draft.ovr,
			pot: p.draft.pot,
		},
		ratings: p.ratings.map((r) => ({
			season: r.season,
			ovr: r.ovr,
			pot: r.pot,
			pos: r.pos,
			injuryIndex: (r as any).injuryIndex ?? null,
			agingFrailty: (r as any).agingFrailty ?? null,
			...Object.fromEntries(skills.map((key) => [key, (r as PlayerRatings)[key]])),
		})),
		stats: p.stats.filter((s) => !s.playoffs).map(mapStatRow),
		injuries: (p.injuries ?? []).map((i) => ({
			season: i.season,
			type: i.type,
			games: i.games,
			ovrDrop: i.ovrDrop ?? 0,
			potDrop: (i as any).potDrop ?? 0,
		})),
		salaryHistory: p.salaries,
	}));

	const settingsUsed = Object.fromEntries(settingsKeys.map((key) => [key, g.get(key)]));
	return {
		arm,
		mode,
		start,
		seed,
		years,
		openingMarket,
		snapshots,
		timings,
		settingsUsed,
		teams: teams.map((t) => ({ tid: t.tid, abbrev: t.abbrev, disabled: !!t.disabled })),
		teamSeasons,
		players,
	};
}

async function advance(target: number, beat: (event: string, details?: object) => void) {
	let error: unknown;
	const began = Date.now();
	let lastBeat = began;
	let idleSince = began;
	local.autoPlayUntil = { season: target, phase: PHASE.PRESEASON, start: began };
	const reportError = vi.spyOn(console, "error").mockImplementation((...args) => {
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
			if (error) throw error;
			const active = lock.get("newPhase") || lock.get("gameSim") || lock.get("drafting");
			if (g.get("season") === target && g.get("phase") === PHASE.PRESEASON && !active && !local.autoPlayUntil) {
				return;
			}
			const now = Date.now();
			if (active) idleSince = now;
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

test.runIf(Boolean(process.env.DIAG_OUT))(
	"px9r diagnostic simulation",
	async () => {
		const out = process.env.DIAG_OUT!;
		const arm = process.env.DIAG_ARM!;
		const mode = process.env.DIAG_MODE!;
		const start = Number(process.env.DIAG_START);
		const seed = Number(process.env.DIAG_SEED);
		const years = Number(process.env.DIAG_YEARS ?? 0);
		expect(["real", "random", "fd"].includes(mode)).toBe(true);
		expect([0, 10, 20].includes(years)).toBe(true);
		if (years > 0) {
			expect(process.platform === "linux" && process.env.GITHUB_ACTIONS === "true").toBe(true);
		}
		mkdirSync(out, { recursive: true });
		const beat = (event: string, details = {}) =>
			appendFileSync(
				join(out, "heartbeat.jsonl"),
				`${JSON.stringify({ event, season: g.get("season"), phase: g.get("phase"), ...details })}\n`,
			);
		const originalRandom = Math.random;
		const originalFetch = globalThis.fetch;
		const fetchFixture = vi.spyOn(globalThis, "fetch").mockImplementation((url, options) =>
			originalFetch(url === "/gen/real-player-stats.json" ? "/gen/real-player-stats.basketball.json" : url, options),
		);
		let pruneTimer: ReturnType<typeof setInterval> | undefined;
		try {
			Math.random = pairedRandom(1000 + seed);
			await openLeague(mode, start, 791001);
			const openingMarket = (await snapshot()).market;
			const activeOpening = (await idb.cache.players.getAll()).filter((p) => p.tid >= PLAYER.FREE_AGENT);
			beat("opened", { count: activeOpening.length });
			Math.random = pairedRandom(2000 + seed);

			if (years === 0) {
				const ovrs = activeOpening.map((p) => p.ratings.at(-1)!.ovr);
				const summary = {
					arm,
					mode,
					start,
					seed,
					activeCount: activeOpening.length,
					n_50_59: ovrs.filter((v) => v >= 50 && v <= 59).length,
					n_60p: ovrs.filter((v) => v >= 60).length,
					n_38p: activeOpening.filter((p) => start - p.born.year >= 38).length,
				};
				writeFileSync(join(out, `smoke__${mode}__${start}__${arm}__${seed}.json`), JSON.stringify(summary));
				return;
			}

			const db = unwrap(idb.league as unknown as IDBPDatabase) as unknown as {
				_rawDatabase: { transactions: { _state: string }[] };
			};
			const prune = () => {
				db._rawDatabase.transactions = db._rawDatabase.transactions.filter((t) => t._state !== "finished");
			};
			prune();
			pruneTimer = setInterval(prune, 2000);

			const snapshots = [];
			const timings = [];
			for (let i = 1; i <= years; i++) {
				const target = start + i;
				beat("start", { target });
				const t0 = Date.now();
				await advance(target, beat);
				snapshots.push(await snapshot());
				timings.push({ season: target, seconds: (Date.now() - t0) / 1000 });
				beat("completed", timings.at(-1));
				const stores = ["games", "events", "playerFeats", "messages"] as const;
				for (const store of stores) await idb.cache[store].clear();
				await idb.cache.flush();
				const tx = idb.league.transaction(stores, "readwrite");
				for (const store of stores) await tx.objectStore(store).clear();
				await tx.done;
				prune();
			}

			const payload = await exportLeagueAudit(start, arm, mode, seed, years, openingMarket, snapshots, timings);
			writeFileSync(
				join(out, `full__${mode}__${start}__${arm}__${seed}.json.gz`),
				gzipSync(JSON.stringify(payload)),
				{ flag: "wx" },
			);
		} catch (error) {
			beat("failed", { error: error instanceof Error ? error.stack : String(error) });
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
