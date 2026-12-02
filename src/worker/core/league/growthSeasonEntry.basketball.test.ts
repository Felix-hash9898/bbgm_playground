import "fake-indexeddb/auto";
import { readFileSync } from "node:fs";
import { gunzipSync } from "node:zlib";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import defaultGameAttributes from "../../../common/defaultGameAttributes.ts";
import { PHASE, PLAYER } from "../../../common/index.ts";
import type {
	GameAttributesLeague,
	GetLeagueOptionsReal,
	Phase,
	Player,
} from "../../../common/types.ts";
import unwrapGameAttribute from "../../../common/unwrapGameAttribute.ts";
import { Cache, connectLeague, idb } from "../../db/index.ts";
import { g, helpers, local } from "../../util/index.ts";
import { game, league, phase, player } from "../index.ts";
import genPlayersWithoutSaving from "../draft/genPlayersWithoutSaving.ts";
import * as developSeason from "../player/developSeason.ts";
import getLeague from "../realRosters/getLeague.ts";
import createStreamFromLeagueObject from "./create/createStreamFromLeagueObject.ts";
import { getDefaultSettings } from "../../views/newLeague.ts";

type Input = {
	gameAttributes?: Record<string, unknown>;
	startingSeason?: number;
	teams?: Parameters<typeof league.createStream>[1]["teamsFromInput"];
	version?: number;
	players?: Player[];
};
let nextLid = 750001;
const keep = (p: Player) => ({
	ratings: p.ratings,
	contract: p.contract,
	stats: p.stats,
	injury: p.injury,
	finish: p.basketballFinishing,
	offense: p.basketballOffense,
});
function teamsFor(input: Input) {
	if (input.teams) {
		return input.teams;
	}
	const teams = helpers.getTeamsDefault();
	const byPopulation = [...teams].sort((a, b) => b.pop - a.pop);
	return teams.map((team) => ({
		...team,
		popRank: byPopulation.indexOf(team) + 1,
	}));
}

async function open(input: Input, getLeagueOptions?: GetLeagueOptionsReal) {
	idb.cache?.stopAutoFlush();
	const attributes = input.gameAttributes ?? {};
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
			attributes,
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
	const lid = nextLid++;
	await league.createStream(createStreamFromLeagueObject(input), {
		conditions: {},
		confs: (attributes.confs ??
			defaultGameAttributes.confs) as GameAttributesLeague["confs"],
		divs: (attributes.divs ??
			defaultGameAttributes.divs) as GameAttributesLeague["divs"],
		fromFile: {
			gameAttributes: input.gameAttributes,
			hasRookieContracts: true,
			maxGid: undefined,
			startingSeason: input.startingSeason,
			teams: input.teams,
			version: input.version,
		},
		getLeagueOptions,
		keptKeys: new Set(Object.keys(input).filter((key) => key !== "meta")),
		lid,
		name: `Growth migration regression ${lid}`,
		setLeagueCreationStatus: () => {},
		settings,
		shuffleRosters: false,
		startingSeasonFromInput: input.startingSeason
			? String(input.startingSeason)
			: undefined,
		teamsFromInput: teamsFor(input),
		tid: 0,
	});
	return lid;
}

async function openReal(season: number, at: Phase = PHASE.PRESEASON) {
	const options: GetLeagueOptionsReal = {
		type: "real",
		season,
		phase: at,
		randomDebuts: false,
		randomDebutsKeepCurrent: false,
		realDraftRatings: "rookie",
		realStats: "allActiveHOF",
		includePlayers: true,
	};
	const input = await getLeague(options);
	return open(input as unknown as Input, options);
}

async function reload(lid: number) {
	idb.cache.stopAutoFlush();
	await idb.cache.flush();
	helpers.resetG();
	idb.league = await connectLeague(lid);
	g.setWithoutSavingToDB("lid", lid);
	idb.cache = new Cache();
	await idb.cache.fill();
	await league.loadGameAttributes();
	local.leagueLoaded = true;
}

const setupFetch = globalThis.fetch;
beforeEach(() => {
	vi.spyOn(globalThis, "fetch").mockImplementation((url, options) =>
		setupFetch(
			url === "/gen/real-player-stats.json"
				? "/gen/real-player-stats.basketball.json"
				: url,
			options,
		),
	);
});

afterEach(() => {
	vi.restoreAllMocks();
	idb.cache?.stopAutoFlush();
	local.autoPlayUntil = undefined;
});

test.each([2024, 2008, 1998])(
	"real %i opening prepares K, plays one normal day, and reloads",
	async (season) => {
		const lid = await openReal(season);
		expect(g.get("phase")).toBe(PHASE.PRESEASON);
		expect(g.get("basketballOpeningProspectsSeason")).toBe(season);
		const before = (await idb.cache.players.getAll()).filter((p) => p.tid >= 0);
		expect(before.length).toBeGreaterThan(320);
		expect(before.filter((p) => p.basketballFinishing).length).toBeGreaterThan(
			150,
		);
		const future = await idb.cache.players.indexGetAll(
			"playersByTid",
			PLAYER.UNDRAFTED,
		);
		expect(future.every((p) => !p.basketballFinishing)).toBe(true);
		const openingClass = future
			.filter((p) => p.real && p.draft.year === 2026)
			.map((p) => [p.pid, p.ratings.at(-1)!.spd] as const);
		expect(openingClass.length).toBeGreaterThanOrEqual(40);
		const snapshot = before.map(keep);
		await reload(lid);
		expect(g.get("basketballOpeningProspectsSeason")).toBe(season);
		if (season === 2024) {
			const put = idb.cache.players.put.bind(idb.cache.players);
			let updates = 0;
			const interrupt = vi
				.spyOn(idb.cache.players, "put")
				.mockImplementation(async (p) => {
					if (p.tid === PLAYER.UNDRAFTED && p.draft.year === 2026) {
						updates += 1;
						if (updates === 2) {
							throw new Error("Interrupted opening prospect refresh");
						}
					}
					return put(p);
				});
			try {
				await expect(phase.newPhase(PHASE.REGULAR_SEASON, {})).rejects.toThrow(
					"Interrupted opening prospect refresh",
				);
			} finally {
				interrupt.mockRestore();
			}
			expect(g.get("phase")).toBe(PHASE.PRESEASON);
			expect(g.get("basketballOpeningProspectsSeason")).toBe(season);
			for (const [pid, speed] of openingClass) {
				const p = await idb.cache.players.get(pid);
				expect(p?.ratings.at(-1)!.spd).toBe(speed);
			}
		}
		await phase.newPhase(PHASE.REGULAR_SEASON, {});
		expect(g.get("basketballOpeningProspectsSeason")).toBeNull();
		for (const [pid, speed] of openingClass) {
			const p = await idb.cache.players.get(pid);
			expect(p?.ratings.at(-1)!.spd).toBe(Math.min(100, speed + 2));
		}
		const prepared = (await idb.cache.players.getAll()).filter(
			(p) => p.tid >= 0,
		);
		expect(prepared.map((p) => p.ratings)).toEqual(
			snapshot.map((p) => p.ratings),
		);
		expect(prepared.map((p) => p.contract)).toEqual(
			snapshot.map((p) => p.contract),
		);
		expect(prepared.every((p) => p.basketballOffense?.season === season)).toBe(
			true,
		);
		expect(prepared.some((p) => p.basketballOffense?.mix)).toBe(
			g.get("threePointTendencyFactor") >= 0.8,
		);
		await game.play(1, {});
		const saved = (await idb.cache.players.getAll()).filter((p) => p.tid >= 0);
		expect(
			saved.some((p) =>
				p.stats.some((row) => row.season === season && row.chN > 0),
			),
		).toBe(true);
		expect(
			saved.every((p) =>
				p.stats.every((row) => row.ch3 === undefined || row.ch3 <= row.chN),
			),
		).toBe(true);
		const beforeReload = structuredClone(saved.map(keep));
		await reload(lid);
		expect(g.get("basketballOffenseCalibration")?.season).toBe(season);
		expect(g.get("basketballOpeningProspectsSeason")).toBeNull();
		expect(
			(await idb.cache.players.getAll()).filter((p) => p.tid >= 0).map(keep),
		).toEqual(beforeReload);
	},
	90_000,
);

test.runIf(Boolean(process.env.GROWTH_FINAL_OLD_SAVE))(
	"preserves a legacy export on import and uses K after normal season entry",
	async () => {
		const path = process.env.GROWTH_FINAL_OLD_SAVE;
		if (!path) {
			throw new Error("Set GROWTH_FINAL_OLD_SAVE to the read-only copy");
		}
		const input = JSON.parse(
			gunzipSync(readFileSync(path)).toString(),
		) as Input;
		const lid = await open(input);
		const season = g.get("season");
		const roster = (await idb.cache.players.getAll()).filter((p) => p.tid >= 0);
		expect(roster.length).toBeGreaterThan(300);
		expect(
			roster.every((p) => !p.basketballFinishing && !p.basketballOffense),
		).toBe(true);
		const sample = roster
			.filter((p) => (p.ratings.at(-1)?.ovr ?? 0) > 65)
			.slice(0, 12);
		const original = new Map(input.players!.map((p) => [p.pid, p]));
		for (const p of sample) {
			expect(p.ratings.at(-1)?.ovr).toBe(
				original.get(p.pid)?.ratings.at(-1).ovr,
			);
			expect(p.ratings.at(-1)?.pot).toBe(
				original.get(p.pid)?.ratings.at(-1).pot,
			);
			expect(p.contract.amount).toBe(original.get(p.pid)?.contract.amount);
		}
		await phase.newPhase(PHASE.REGULAR_SEASON, {});
		await reload(lid);
		expect(g.get("basketballOffenseCalibration")?.season).toBe(season);
		expect(
			(await idb.cache.players.getAll())
				.filter((p) => p.tid >= 0)
				.every((p) => p.basketballOffense?.season === season),
		).toBe(true);
	},
	90_000,
);

test("random opening and prospect creation respect imported and locked ratings and route POT through K", async () => {
	await open({ startingSeason: 2025 });
	const available = (await idb.cache.players.getAll()).filter(
		(p) => p.tid >= 0,
	);
	expect(available.length).toBeGreaterThan(300);
	await phase.newPhase(PHASE.REGULAR_SEASON, {});
	expect(
		(await idb.cache.players.getAll())
			.filter((p) => p.tid >= 0)
			.every((p) => p.basketballOffense?.season === 2025),
	).toBe(true);
	const draft = await idb.cache.players.indexGetAll(
		"playersByTid",
		PLAYER.UNDRAFTED,
	);
	expect(draft.filter((p) => p.draft.year === 2025).length).toBeGreaterThan(55);
	const custom = structuredClone(draft.find((p) => p.draft.year === 2025)!);
	const original = structuredClone(custom);
	await genPlayersWithoutSaving(2025, 34, [custom], true);
	expect(custom).toEqual(original);
	const prospect = structuredClone(available.find((p) => p.born.year >= 2002)!);
	const call = vi.spyOn(developSeason, "default");
	await player.develop(prospect, 1, false);
	expect(call.mock.calls.some((args) => args[4] === false)).toBe(true);
	expect(call.mock.calls.some((args) => args[4] === true)).toBe(true);
	const r = prospect.ratings.at(-1)!;
	expect(r.pot).toBeGreaterThanOrEqual(r.ovr);
	r.locked = true;
	const locked = { ...r };
	const calls = call.mock.calls.length;
	await player.develop(prospect, 1, false);
	expect(call.mock.calls.length).toBe(calls);
	expect(r).toEqual(locked);
}, 90_000);

test("reproduces the archived 2001 league's 2004 expansion checkpoint independently", async () => {
	await openReal(2004, PHASE.PLAYOFFS);
	const event = (await idb.cache.scheduledEvents.getAll()).find(
		(e) => e.season === 2004 && e.type === "expansionDraft",
	);
	expect(event).toBeDefined();
	await expect(phase.newPhase(PHASE.DRAFT_LOTTERY, {})).rejects.toThrow(
		"Cache mutation checkpoints cannot be nested",
	);
}, 90_000);
