// CI-only verification of the Growth K integration. It is gated by environment variables, so the normal test run skips it.
//
// LEGACY_MODE=export  (run on the pre-Growth base): creates a real 2021 league with the old code, then saves it in
//                      league-file form at PRESEASON and again in the middle of the regular season.
// LEGACY_MODE=import  (run on the integrated code): loads those old-format files, checks that nothing old was rewritten
//                      and that new league attributes default safely, then advances one full season through the
//                      normal worker (regular season, playoffs, draft, free agency, player development).
import "fake-indexeddb/auto";
import { appendFileSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { setTimeout as delay } from "node:timers/promises";
import { gunzipSync, gzipSync } from "node:zlib";
import { expect, test, vi } from "vitest";
import { PHASE } from "../../src/common/index.ts";
import type {
	GameAttributesLeague,
	GetLeagueOptionsReal,
} from "../../src/common/types.ts";
import unwrapGameAttribute from "../../src/common/unwrapGameAttribute.ts";
import {
	game,
	league,
	phase,
	realRosters,
} from "../../src/worker/core/index.ts";
import createStreamFromLeagueObject from "../../src/worker/core/league/create/createStreamFromLeagueObject.ts";
import { Cache, connectLeague, idb } from "../../src/worker/db/index.ts";
import { g, helpers, local, lock } from "../../src/worker/util/index.ts";
import { getDefaultSettings } from "../../src/worker/views/newLeague.ts";

const MODE = process.env.LEGACY_MODE;
const OUT = process.env.LEGACY_OUT;
const START = 2021;
const SCENARIOS = ["legacy-preseason", "legacy-midseason"] as const;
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
	"ovr",
] as const;
// Every store a league file can carry that exists in the worker cache.
const DUMP_STORES = [
	"allStars",
	"awards",
	"draftLotteryResults",
	"draftPicks",
	"events",
	"games",
	"headToHeads",
	"negotiations",
	"playerFeats",
	"players",
	"playoffSeries",
	"releasedPlayers",
	"schedule",
	"scheduledEvents",
	"seasonLeaders",
	"teamSeasons",
	"teamStats",
	"teams",
	"trade",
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

const beat = (event: string, details: object = {}) => {
	if (!OUT) {
		return;
	}
	appendFileSync(
		join(OUT, `heartbeat-${MODE}.jsonl`),
		`${JSON.stringify({ event, season: g.get("season"), phase: g.get("phase"), ...details })}\n`,
	);
};

async function connect(lid: number) {
	idb.cache?.stopAutoFlush();
	idb.league?.close();
	helpers.resetG();
	idb.league = await connectLeague(lid);
	g.setWithoutSavingToDB("lid", lid);
	idb.cache = new Cache();
	await idb.cache.fill();
	await league.loadGameAttributes();
	local.leagueLoaded = true;
}

// Same entry point the app uses for a built-in real-roster league.
async function openRealLeague(lid: number) {
	const options: GetLeagueOptionsReal = {
		type: "real",
		season: START,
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
		name: `legacy source ${START}`,
		setLeagueCreationStatus: () => {},
		settings,
		shuffleRosters: false,
		startingSeasonFromInput: undefined,
		teamsFromInput: helpers.addPopRank(input.teams),
		tid: 0,
	});
	await connect(lid);
	await league.setGameAttributes({ spectator: true, stopOnInjury: false });
}

// Writes the whole league in the same shape as an exported league file.
async function dumpLeague(file: string) {
	await idb.cache.flush();
	const rows = await idb.cache.gameAttributes.getAll();
	const gameAttributes: Record<string, unknown> = {};
	for (const row of rows) {
		if (row.key !== "lid") {
			gameAttributes[row.key] = row.value;
		}
	}
	const dump: Record<string, unknown> = {
		version: idb.league.version,
		startingSeason: g.get("startingSeason"),
		gameAttributes,
	};
	for (const store of DUMP_STORES) {
		dump[store] = await (idb.cache as any)[store].getAll();
	}
	writeFileSync(file, gzipSync(JSON.stringify(dump)), { flag: "wx" });
	return {
		season: g.get("season"),
		phase: g.get("phase"),
		players: (dump.players as unknown[]).length,
		games: (dump.games as unknown[]).length,
	};
}

// Restores an old league the way it exists on a user's disk: the stored rows go straight into a fresh league
// database, and then the current code opens it normally. No import or migration code runs on the way in.
async function loadLegacyFile(file: string, lid: number) {
	const input = JSON.parse(gunzipSync(readFileSync(file)).toString()) as Record<
		string,
		any
	>;
	const empty = await connectLeague(lid);
	for (const store of DUMP_STORES) {
		const tx = empty.transaction(store, "readwrite");
		for (const row of input[store] as object[]) {
			await tx.objectStore(store).put(row);
		}
		await tx.done;
	}
	const tx = empty.transaction("gameAttributes", "readwrite");
	for (const [key, value] of Object.entries(input.gameAttributes)) {
		await tx.objectStore("gameAttributes").put({ key, value });
	}
	await tx.done;
	empty.close();
	await connect(lid);
	await league.setGameAttributes({ spectator: true, stopOnInjury: false });
	return input;
}

// Normal Auto Play through a whole season, exactly as a user would advance it.
async function advanceToPreseason(target: number) {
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

// What a finished season looks like, measured the same way on the old code and on the integrated code.
async function seasonMetrics() {
	// The cache keeps only the current season's games, so read the finished season from the database.
	await idb.cache.flush();
	const games = await idb.league.getAll("games");
	const players = await idb.cache.players.getAll();
	let nonFinite = 0;
	let staleSeason = 0;
	for (const p of players) {
		const r = p.ratings.at(-1) as Record<string, any>;
		if (
			p.tid >= -1 &&
			RATING_KEYS.some(
				(key) => !Number.isFinite(r[key]) || r[key] < 0 || r[key] > 100,
			)
		) {
			nonFinite += 1;
		}
		if (p.tid >= -1 && r.season !== START + 1) {
			staleSeason += 1;
		}
	}
	const rosterSizes = new Map<number, number>();
	for (const p of players) {
		if (p.tid >= 0) {
			rosterSizes.set(p.tid, (rosterSizes.get(p.tid) ?? 0) + 1);
		}
	}
	const sizes = [...rosterSizes.values()];
	const played = players.filter((p) =>
		p.stats.some((s) => s.season === START && s.gp > 0),
	);
	return {
		season: g.get("season"),
		phase: g.get("phase"),
		regularSeasonGames: games.filter((x) => x.season === START && !x.playoffs)
			.length,
		playoffGames: games.filter((x) => x.season === START && x.playoffs).length,
		draftedClass: players.filter((p) => p.draft.year === START).length,
		playersWhoPlayed: played.length,
		playersWithOffenseIdentity: played.filter(
			(p) => p.basketballOffense !== undefined,
		).length,
		nonFinite,
		staleSeason,
		teamsWithRosters: rosterSizes.size,
		rosterMin: Math.min(...sizes),
		rosterMax: Math.max(...sizes),
	};
}

function useFixtureFetch() {
	const originalFetch = globalThis.fetch;
	return vi
		.spyOn(globalThis, "fetch")
		.mockImplementation((url, options) =>
			originalFetch(
				url === "/gen/real-player-stats.json"
					? "/gen/real-player-stats.basketball.json"
					: url,
				options,
			),
		);
}

test.runIf(MODE === "export" && Boolean(OUT))(
	"saves old-format leagues with the pre-Growth code and records how the old code plays them",
	async () => {
		mkdirSync(OUT!, { recursive: true });
		const originalRandom = Math.random;
		const fixture = useFixtureFetch();
		try {
			Math.random = pairedRandom(4242);
			await openRealLeague(881001);
			const summary: Record<string, unknown> = {};
			summary[SCENARIOS[0]] = await dumpLeague(join(OUT!, `${SCENARIOS[0]}.json.gz`));
			await phase.newPhase(PHASE.REGULAR_SEASON, {});
			await game.play(40, {});
			summary[SCENARIOS[1]] = await dumpLeague(join(OUT!, `${SCENARIOS[1]}.json.gz`));
			writeFileSync(join(OUT!, "export-summary.json"), JSON.stringify(summary, null, 2));
			expect(g.get("phase")).toBe(PHASE.REGULAR_SEASON);

			// Control: the old code plays each saved league through one season, so the integrated code has something to be compared with.
			const base: Record<string, unknown> = {};
			Math.random = pairedRandom(5252);
			await advanceToPreseason(START + 1);
			base[SCENARIOS[1]] = await seasonMetrics();
			idb.cache.stopAutoFlush();
			idb.league.close();
			Math.random = pairedRandom(5252);
			await loadLegacyFile(join(OUT!, `${SCENARIOS[0]}.json.gz`), 881002);
			await advanceToPreseason(START + 1);
			base[SCENARIOS[0]] = await seasonMetrics();
			writeFileSync(join(OUT!, "base-metrics.json"), JSON.stringify(base, null, 2));
		} finally {
			idb.cache?.stopAutoFlush();
			idb.league?.close();
			Math.random = originalRandom;
			fixture.mockRestore();
		}
	},
	3 * 3_600_000,
);

test.runIf(MODE === "import" && Boolean(OUT))(
	"loads old-format leagues with the integrated Growth code and advances a season",
	async () => {
		mkdirSync(OUT!, { recursive: true });
		const originalRandom = Math.random;
		const fixture = useFixtureFetch();
		const summary: Record<string, unknown> = {};
		const base = JSON.parse(
			readFileSync(join(process.env.LEGACY_IN!, "base-metrics.json"), "utf8"),
		) as Record<string, Awaited<ReturnType<typeof seasonMetrics>>>;
		try {
			let lid = 882001;
			for (const name of SCENARIOS) {
				Math.random = pairedRandom(5252);
				const file = join(process.env.LEGACY_IN!, `${name}.json.gz`);
				const input = await loadLegacyFile(file, lid++);

				// 1. Loading must not rewrite anything old.
				const oldPlayers = new Map<number, any>(
					input.players.map((p: any) => [p.pid, p]),
				);
				const loaded = await idb.cache.players.getAll();
				expect(loaded.length).toBe(oldPlayers.size);
				let changedRatings = 0;
				let changedPot = 0;
				for (const p of loaded) {
					const before = oldPlayers.get(p.pid).ratings.at(-1);
					const after = p.ratings.at(-1) as Record<string, any>;
					if (RATING_KEYS.some((key) => before[key] !== after[key])) {
						changedRatings += 1;
					}
					if (before.pot !== after.pot) {
						changedPot += 1;
					}
				}
				expect(changedRatings).toBe(0);

				// 2. New league attributes fall back to their defaults, and the old state is intact.
				expect(g.get("basketballOffenseCalibration")).toBeNull();
				expect(g.get("basketballOpeningProspectsSeason")).toBeNull();
				const gamesBefore = (await idb.cache.games.getAll()).length;
				expect(gamesBefore).toBe(input.games.length);
				expect(g.get("season")).toBe(START);

				// 3. One normal season through the worker.
				const t0 = Date.now();
				await advanceToPreseason(START + 1);
				const seconds = (Date.now() - t0) / 1000;

				// 4. Invariants after the season, compared with what the old code did with the same save.
				const now = await seasonMetrics();
				const old = base[name]!;
				summary[name] = {
					seconds,
					playersLoaded: loaded.length,
					changedRatings,
					changedPot,
					integrated: now,
					base: old,
				};
				beat("scenario-complete", { name, ...(summary[name] as object) });
				expect(now.season).toBe(START + 1);
				expect(now.phase).toBe(PHASE.PRESEASON);
				expect(now.regularSeasonGames).toBe(old.regularSeasonGames);
				expect(now.playoffGames).toBeGreaterThan(0);
				expect(now.nonFinite).toBe(0);
				expect(now.staleSeason).toBe(0);
				expect(now.teamsWithRosters).toBe(old.teamsWithRosters);
				expect(now.rosterMin).toBeGreaterThanOrEqual(5);
				// Preseason rosters include the training-camp surplus, so compare with the old code rather than a fixed cap.
				expect(now.rosterMax).toBeLessThanOrEqual(old.rosterMax + 2);
				expect(now.draftedClass).toBeGreaterThan(0);
				expect(now.playersWhoPlayed).toBeGreaterThan(0);
				idb.cache.stopAutoFlush();
				idb.league.close();
			}
			writeFileSync(
				join(OUT!, "import-summary.json"),
				JSON.stringify(summary, null, 2),
			);
		} catch (error) {
			beat("failed", {
				error: error instanceof Error ? error.stack : String(error),
			});
			writeFileSync(
				join(OUT!, "import-summary.json"),
				JSON.stringify({ ...summary, failed: String(error) }, null, 2),
			);
			throw error;
		} finally {
			local.autoPlayUntil = undefined;
			idb.cache?.stopAutoFlush();
			idb.league?.close();
			Math.random = originalRandom;
			fixture.mockRestore();
		}
	},
	4 * 3_600_000,
);
