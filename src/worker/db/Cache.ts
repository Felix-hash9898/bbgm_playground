import {
	compactPlayerJournal,
	diffPlayerForJournal,
	hasPlayerJournal,
	hasStagedPlayerJournal,
	readCommittedPlayer,
	registerCompactionPlayers,
	rememberCommittedPlayerJournal,
	stagedPlayerJournalDays,
	type PlayerDayJournal,
} from "./playerDayJournal.ts";
import {
	PLAYER_STATS_ARCHIVE_VERSION,
	storePlayerStats,
} from "../../common/playerStatsStorage.ts";
import {
	PLAYER,
	helpers,
	isSport,
} from "../../common/index.ts";
import { idb } from "./index.ts";
import cmp from "./cmp.ts";
import { g, local, lock } from "../util/index.ts";
import type {
	AllStars,
	DraftLotteryResult,
	DraftPick,
	DraftPickWithoutKey,
	EventBBGM,
	Game,
	GameAttribute,
	HeadToHead,
	Message,
	MessageWithoutKey,
	MinimalPlayerRatings,
	Negotiation,
	Player,
	PlayerWithoutKey,
	PlayerFeat,
	PlayerFeatWithoutKey,
	PlayoffSeries,
	ReleasedPlayer,
	ReleasedPlayerWithoutKey,
	SavedTrade,
	ScheduleGame,
	ScheduleGameWithoutKey,
	ScheduledEvent,
	ScheduledEventWithoutKey,
	TeamSeason,
	TeamSeasonWithoutKey,
	TeamStats,
	TeamStatsWithoutKey,
	Team,
	Trade,
	EventBBGMWithoutKey,
	SeasonLeaders,
	SavedTradingBlock,
	NonEmptyArray,
} from "../../common/types.ts";
import { unwrap, type IDBPTransaction } from "@dumbmatter/idb";
import type { LeagueDB } from "./connectLeague.ts";
import getAll from "./getAll.ts";
import { league } from "../core/index.ts";

export const NUM_SEASON_LEADERS_CACHE = 50;

type Status = "empty" | "error" | "filling" | "full";

// Only these IDB object stores for now. Keep in memory only player info for non-retired players and team info for the current season.
export type Store =
	| "allStars"
	| "awards"
	| "draftLotteryResults"
	| "draftPicks"
	| "events"
	| "gameAttributes"
	| "games"
	| "headToHeads"
	| "messages"
	| "negotiations"
	| "playerFeats"
	| "players"
	| "playoffSeries"
	| "releasedPlayers"
	| "savedTrades"
	| "savedTradingBlock"
	| "schedule"
	| "scheduledEvents"
	| "seasonLeaders"
	| "teamSeasons"
	| "teamStats"
	| "teams"
	| "trade";

export type FlushRecordScope = Partial<
	Record<Store, readonly (number | string)[]>
>;
// Checkpoints contain IDB-compatible records. Native cloning avoids traversing
// every historical stats/ratings object in JS; keep the legacy fallback for
// non-persistable staging records so validation/rollback semantics stay intact.
const cloneCheckpointRecord = <T>(value: T): T => {
	try {
		return structuredClone(value);
	} catch {
		return helpers.deepCopy(value);
	}
};

const prepareDayPlayerSnapshot = (player: Player, season: number) => {
	const { stats } = player;
	if (!Array.isArray(stats) || Object.keys(stats).length !== stats.length) {
		return { player, history: undefined };
	}

	// Game-day stat writers only update or append the final row. Keep that
	// row and all rows from the current season in the copied portion.
	let split = 0;
	while (split < stats.length - 1 && stats[split]?.season < season) {
		split += 1;
	}
	if (split === 0) {
		return { player, history: undefined };
	}

	return {
		player: { ...player, stats: stats.slice(split) },
		history: stats.slice(0, split),
	};
};

const cloneStatsRowFast = (row: any) => {
	if (!row || typeof row !== "object") {
		return row;
	}
	if (isSport("basketball")) {
		return { ...row };
	}
	const copy: any = {};
	for (const k in row) {
		if (Object.hasOwn(row, k)) {
			const v = row[k];
			copy[k] = Array.isArray(v) ? [...v] : v;
		}
	}
	return copy;
};

const isDenseStatsArray = (stats: any[]) => {
	for (let i = 0; i < stats.length; i++) {
		if (!(i in stats)) {
			return false;
		}
	}
	return true;
};

const cloneDayPlayerFast = (player: any, season: number): any => {
	const { stats, ratings } = player;
	if (
		!Array.isArray(stats) ||
		!isDenseStatsArray(stats) ||
		!Array.isArray(ratings) ||
		ratings.length === 0
	) {
		const prepared = prepareDayPlayerSnapshot(player, season);
		const snapshot = cloneCheckpointRecord(prepared.player);
		if (prepared.history) {
			snapshot.stats = [...prepared.history, ...snapshot.stats];
		}
		return snapshot;
	}

	let split = 0;
	while (split < stats.length - 1 && stats[split]?.season < season) {
		split += 1;
	}
	const statsLen = stats.length;
	const nextStats = stats.slice();
	for (let i = split; i < statsLen; i++) {
		nextStats[i] = cloneStatsRowFast(stats[i]);
	}

	const basketball = isSport("basketball");
	const rLen = ratings.length;
	const nextRatings = new Array(rLen);
	let rSplit = 0;
	while (rSplit < rLen - 1 && ratings[rSplit]?.season < season) {
		rSplit += 1;
	}
	for (let i = 0; i < rSplit; i++) {
		nextRatings[i] = ratings[i];
	}
	for (let i = rSplit; i < rLen; i++) {
		const r = ratings[i];
		if (r && typeof r === "object") {
			const rCopy: any = { ...r };
			if (Array.isArray(r.skills)) {
				rCopy.skills = r.skills.length > 0 ? [...r.skills] : [];
			}
			if (!basketball && r.ovrs && typeof r.ovrs === "object") {
				rCopy.ovrs = { ...r.ovrs };
			}
			if (r.pots && typeof r.pots === "object") {
				rCopy.pots = { ...r.pots };
			}
			nextRatings[i] = rCopy;
		} else {
			nextRatings[i] = r;
		}
	}

	const copy: any = { ...player };
	copy.stats = nextStats;
	copy.ratings = nextRatings;
	if (player.contract && typeof player.contract === "object") {
		copy.contract = { ...player.contract };
	}
	if (player.injury && typeof player.injury === "object") {
		copy.injury = { ...player.injury };
	}
	if (Array.isArray(player.injuries)) {
		copy.injuries = player.injuries.length > 0 ? [...player.injuries] : [];
	}
	if (Array.isArray(player.salaries)) {
		copy.salaries = player.salaries.length > 0 ? [...player.salaries] : [];
	}
	if (Array.isArray(player.statsTids)) {
		copy.statsTids = player.statsTids.length > 0 ? [...player.statsTids] : [];
	}
	if (Array.isArray(player.transactions)) {
		copy.transactions =
			player.transactions.length > 0 ? [...player.transactions] : [];
	}
	if (Array.isArray(player.awards)) {
		copy.awards = player.awards.length > 0 ? [...player.awards] : [];
	}
	if (Array.isArray(player.moodTraits)) {
		copy.moodTraits = player.moodTraits.length > 0 ? [...player.moodTraits] : [];
	}
	if (player.tradeReputationByTid && typeof player.tradeReputationByTid === "object") {
		copy.tradeReputationByTid = { ...player.tradeReputationByTid };
	}
	return copy;
};

const snapshotDayPlayer = (player: Player, season: number) => {
	return cloneDayPlayerFast(player, season);
};

const cloneJournalValue = (value: unknown, depth = 0): any => {
	if (!value || typeof value !== "object") {
		return value;
	}
	if (depth >= 4) {
		return structuredClone(value);
	}
	if (Array.isArray(value)) {
		const len = value.length;
		if (
			len === 2 &&
			(typeof value[0] !== "object" || value[0] === null) &&
			(typeof value[1] !== "object" || value[1] === null)
		) {
			return [value[0], value[1]];
		}
		const out = new Array(len);
		for (let i = 0; i < len; i++) {
			if (i in value) {
				out[i] = cloneJournalValue(value[i], depth + 1);
			}
		}
		return out;
	}
	if (Object.getPrototypeOf(value) !== Object.prototype) {
		return structuredClone(value);
	}
	const src = value as Record<string, unknown>;
	const copy: Record<string, unknown> = {};
	for (const k in src) {
		if (Object.hasOwn(src, k)) {
			const v = src[k];
			copy[k] = !v || typeof v !== "object" ? v : cloneJournalValue(v, depth + 1);
		}
	}
	return copy;
};

const clonePlayerDayJournalQuick = (journal: PlayerDayJournal): PlayerDayJournal => {
	const changes = journal.changes;
	const outChanges = new Array(changes.length);
	for (let i = 0; i < changes.length; i++) {
		const c = changes[i]!;
		if ("reset" in c) {
			outChanges[i] = { pid: c.pid, reset: true };
		} else {
			const set = c.fields.set;
			const outSet: [string, unknown][] = new Array(set.length);
			for (let j = 0; j < set.length; j++) {
				const pair = set[j]!;
				outSet[j] = [pair[0], cloneJournalValue(pair[1], 0)];
			}
			const next: any = {
				pid: c.pid,
				fields: {
					set: outSet,
					remove: c.fields.remove.length > 0 ? [...c.fields.remove] : [],
				},
			};
			if (c.stats !== undefined) {
				const st = c.stats;
				const srcRows = st.rows;
				const outRows: [number, unknown][] = new Array(srcRows.length);
				for (let r = 0; r < srcRows.length; r++) {
					const rowPair = srcRows[r]!;
					outRows[r] = [rowPair[0], cloneJournalValue(rowPair[1], 0)];
				}
				const nextStats: any = {
					length: st.length,
					rows: outRows,
				};
				if (st.fields !== undefined) {
					const srcFields = st.fields;
					const outFields: [number, [string, unknown][]][] = new Array(srcFields.length);
					for (let f = 0; f < srcFields.length; f++) {
						const fEntry = srcFields[f]!;
						const pairs = fEntry[1];
						const outPairs: [string, unknown][] = new Array(pairs.length);
						for (let k = 0; k < pairs.length; k++) {
							const p = pairs[k]!;
							const v = p[1];
							outPairs[k] = [p[0], !v || typeof v !== "object" ? v : cloneJournalValue(v, 0)];
						}
						outFields[f] = [fEntry[0], outPairs];
					}
					nextStats.fields = outFields;
				}
				next.stats = nextStats;
			}
			outChanges[i] = next;
		}
	}
	return { changes: outChanges };
};

const snapshotDayPlayers = (players: Player[], season: number) => {
	const snapshots = new Array<Player>(players.length);
	for (let i = 0; i < players.length; i++) {
		snapshots[i] = cloneDayPlayerFast(players[i]!, season);
	}
	return snapshots;
};

type MutationCheckpointRecord = {
	deleted: boolean;
	dirty: boolean;
	existed: boolean;
	ownedToken?: number;
	token?: number;
	value?: any;
	globalDefault?: { existed: boolean; value: any };
};
type MutationCheckpointState = {
	active: boolean;
	mutations: number;
	lid: number | undefined;
	gameDaySeason?: number;
	records: Map<Store, Map<number | string, MutationCheckpointRecord>>;
};

export type CacheMutationCheckpoint = {
	commit: () => void;
	rollback: () => void;
	// Stop capturing new records while keeping the rollback data. Used when a
	// day's writes are queued but not yet durable and the next day begins.
	seal: () => void;
	// Whether any record was written or deleted while this checkpoint captured.
	mutated: () => boolean;
};
type Index =
	| "draftPicksBySeason"
	| "draftPicksByTid"
	| "playersByDraftYearRetiredYear"
	| "playersByTid"
	| "releasedPlayers"
	| "releasedPlayersByTid"
	| "teamSeasonsBySeasonTid"
	| "teamSeasonsByTidSeason"
	| "teamStatsByPlayoffsTid";

export const STORES: Store[] = [
	"allStars",
	"awards",
	"draftLotteryResults",
	"draftPicks",
	"events",
	"gameAttributes",
	"games",
	"headToHeads",
	"messages",
	"negotiations",
	"playerFeats",
	"players",
	"playoffSeries",
	"releasedPlayers",
	"savedTrades",
	"savedTradingBlock",
	"schedule",
	"scheduledEvents",
	"seasonLeaders",
	"teamSeasons",
	"teamStats",
	"teams",
	"trade",
];
const AUTO_FLUSH_INTERVAL = 4000; // 4 seconds

export const NUM_PRIOR_SEASONS_TEAM_SEASONS = 2;

// Hacks to support stringifying/parsing an array containing strings and numbers, including Infinity. Currently used for retiredYear.
const stringifyInfinity = (array: (number | string | boolean)[]) => {
	if (array.length === 2) {
		const a = array[0];
		const b = array[1];
		if (typeof a === "number" && typeof b === "number") {
			return `[${Number.isFinite(a) ? a : "null"},${Number.isFinite(b) ? b : "null"}]`;
		}
	}
	return JSON.stringify(array);
};
const parseInfinity = (string: string) => {
	return JSON.parse(string).map((val: any) => (val === null ? Infinity : val));
};
const getIndexKey = (
	index: {
		key: NonEmptyArray<string>;
	},
	row: any,
) => {
	if (index.key.length === 1) {
		return row[index.key[0]];
	}
	if (index.key.length === 2) {
		const k0 = index.key[0]!;
		const k1 = index.key[1]!;
		const a = k0 === "draft.year" ? row.draft.year : row[k0];
		const b = k1 === "draft.year" ? row.draft.year : row[k1];
		if (typeof a === "number" && typeof b === "number") {
			return `[${Number.isFinite(a) ? a : "null"},${Number.isFinite(b) ? b : "null"}]`;
		}
		return JSON.stringify([a, b]);
	}

	// Array keys are special, because they need to be stored in a JS object and then recovered
	return stringifyInfinity(
		index.key.map((field) => {
			return field === "draft.year" ? row.draft.year : row[field];
		}),
	);
};

class StoreAPI<Input, Output, ID extends string | number> {
	cache: Cache;

	store: Store;

	constructor(cache: Cache, store: Store) {
		this.cache = cache;
		this.store = store;
	}

	get(id: ID): Promise<Output | undefined> {
		if (typeof id !== "number" && typeof id !== "string") {
			throw new Error("Invalid input type");
		}

		return this.cache._get(this.store, id);
	}

	getAll(): Promise<Output[]> {
		return this.cache._getAll(this.store);
	}

	// Not sure how to type key as ID in some methods below
	indexGet(
		index: Index,
		key: number | string | (number | string | boolean)[],
	): Promise<Output | undefined> {
		return this.cache._indexGet(index, key);
	}

	indexGetAll(
		index: Index,
		key: number | string | [any, any] | any[],
	): Promise<Output[]> {
		return this.cache._indexGetAll(index, key);
	}

	add(obj: Input): Promise<ID> {
		return this.cache._add(this.store, obj) as any;
	}

	put(obj: Input): Promise<ID> {
		return this.cache._put(this.store, obj) as any;
	}

	async putAll(objs: Input[]): Promise<void> {
		if (
			this.put !== StoreAPI.prototype.put ||
			this.cache._put !== Cache.prototype._put
		) {
			for (let i = 0; i < objs.length; i++) {
				await this.put(objs[i]!);
			}
			return;
		}
		return this.cache._putAll(this.store, objs);
	}

	delete(id: ID): Promise<void> {
		return this.cache._delete(this.store, id);
	}

	clear(): Promise<void> {
		return this.cache._clear(this.store);
	}
}

class Cache {
	_data: Record<Store, any>;

	_deletes: Record<Store, Set<number | string>>;

	_dirty: boolean;

	_dirtyIndexes: Set<Store>;

	_dirtyRecords: Record<Store, Set<number | string>>;

	_index2store: Record<Index, Store>;

	_indexes: Record<Index, any>;

	_maxIds: Record<Store, number>;

	newLeague: boolean;

	_requestInd: number;

	_requestQueue: Map<
		number,
		{
			resolve: () => void;
			timeoutID: number;
			validStatuses: Status[];
		}
	>;

	_status: Status;

	_season: number | undefined;

	_stopAutoFlush: boolean;

	_autoFlushTimer: number | undefined;

	_autoFlushPauseCount: number;

	_dirtyTokens: Record<Store, Map<number | string, number>>;

	_mutationCounters: Record<Store, number>;

	_autoFlushGeneration: number;

	_flushPromise: Promise<void> | undefined;

	// Set while a game day's commit is queued but not yet settled by the day
	// pipeline. Resolves (never rejects) once settled.
	_pipelineBarrier: Promise<void> | undefined;

	// Dirty tokens of records whose write is queued in a deferred (pipelined)
	// transaction that has not completed yet.
	_inFlightTokens: Map<Store, Map<number | string, number>> | undefined;

	// In-flight tokens of the last deferred write that failed; see
	// _restoreFailedInFlight.
	_failedInFlightTokens: Map<Store, Map<number | string, number>> | undefined;

	_metaUpdatePending: boolean;

	_mutationCheckpoint: MutationCheckpointState | undefined;

	/** True while processing a continuous Play request. */
	playerDayJournalEnabled = false;

	/** Bumped whenever active player tid/ovr/fuzz changes (for loadTeams rotation percentiles cache). */
	_playerRosterVersion = 0;

	_playerRosterMeta: Map<
		number,
		{ tid: number; ovr: number; fuzz: number; isStd: boolean }
	>;

	_teamRosterVersion: Map<number, number>;

	_teamStdCount: Map<number, number>;

	_indexRowKeys: Partial<Record<Store, Map<any, any[]>>>;

	_indexParsedEntries: Partial<
		Record<Index, { keyMode: "array" | "number" | "string"; entries: [any, any][] }>
	>;

	storeInfos: Record<
		Store,
		{
			pk: string;
			pkType: "number" | "string";
			autoIncrement: boolean;
			getData?: (
				tx: IDBPTransaction<LeagueDB>,
				season: number,
			) => Promise<any[]> | any[];
			indexes?: {
				name: Index;
				filter?: (a: any) => boolean;
				key: NonEmptyArray<string>;
				unique?: boolean;
			}[];

			// Should be true if we want to fetch data from getData on a new season, even with autoSave disabled. This happens if you use season in getData such that there are objects for future seasons left out of the cache.
			getDataWithAutoSaveDisabled?: boolean;
		}
	>;

	allStars: StoreAPI<AllStars, AllStars, number>;

	awards: StoreAPI<any, any, number>;

	draftLotteryResults: StoreAPI<DraftLotteryResult, DraftLotteryResult, number>;

	draftPicks: StoreAPI<DraftPickWithoutKey, DraftPick, number>;

	events: StoreAPI<EventBBGMWithoutKey, EventBBGM, number>;

	gameAttributes: StoreAPI<GameAttribute<any>, GameAttribute<any>, string>;

	games: StoreAPI<Game, Game, number>;

	headToHeads: StoreAPI<HeadToHead, HeadToHead, number>;

	messages: StoreAPI<MessageWithoutKey, Message, number>;

	negotiations: StoreAPI<Negotiation, Negotiation, number>;

	playerFeats: StoreAPI<PlayerFeatWithoutKey, PlayerFeat, number>;

	players: StoreAPI<
		PlayerWithoutKey<MinimalPlayerRatings>,
		Player<MinimalPlayerRatings>,
		number
	>;

	playoffSeries: StoreAPI<PlayoffSeries, PlayoffSeries, number>;

	releasedPlayers: StoreAPI<ReleasedPlayerWithoutKey, ReleasedPlayer, number>;

	savedTrades: StoreAPI<SavedTrade, SavedTrade, string>;

	savedTradingBlock: StoreAPI<SavedTradingBlock, SavedTradingBlock, number>;

	schedule: StoreAPI<ScheduleGameWithoutKey, ScheduleGame, number>;

	scheduledEvents: StoreAPI<ScheduledEventWithoutKey, ScheduledEvent, number>;

	seasonLeaders: StoreAPI<SeasonLeaders, SeasonLeaders, number>;

	teamSeasons: StoreAPI<TeamSeasonWithoutKey, TeamSeason, number>;

	teamStats: StoreAPI<TeamStatsWithoutKey, TeamStats, number>;

	teams: StoreAPI<Team, Team, number>;

	trade: StoreAPI<Trade, Trade, number>;

	constructor() {
		this._status = "empty";
		// @ts-expect-error
		this._data = {};
		// @ts-expect-error
		this._deletes = {};
		this._dirty = false;
		this._dirtyIndexes = new Set();
		// @ts-expect-error
		this._dirtyRecords = {};
		// @ts-expect-error
		this._indexes = {};
		// @ts-expect-error
		this._maxIds = {};
		this.newLeague = false;
		this._requestQueue = new Map();
		this._requestInd = 0;
		this._stopAutoFlush = false;
		this._autoFlushTimer = undefined;
		this._autoFlushPauseCount = 0;
		this._autoFlushGeneration = 0;
		this._flushPromise = undefined;
		this._pipelineBarrier = undefined;
		this._inFlightTokens = undefined;
		this._failedInFlightTokens = undefined;
		this._metaUpdatePending = false;
		this._mutationCheckpoint = undefined;
		this._playerRosterMeta = new Map();
		this._teamRosterVersion = new Map();
		this._teamStdCount = new Map();
		this._indexRowKeys = {};
		this._indexParsedEntries = {};
		this._dirtyTokens = {} as Record<Store, Map<number | string, number>>;
		this._mutationCounters = {} as Record<Store, number>;
		for (const store of STORES) {
			this._dirtyTokens[store] = new Map();
			this._mutationCounters[store] = 0;
		}
		this.storeInfos = {
			allStars: {
				pk: "season",
				pkType: "number",
				autoIncrement: false,
				// Current season
				getData: (tx, season) => tx.objectStore("allStars").getAll(season),
			},
			awards: {
				pk: "season",
				pkType: "number",
				autoIncrement: false,
			},
			draftLotteryResults: {
				pk: "season",
				pkType: "number",
				autoIncrement: false,
			},
			draftPicks: {
				pk: "dpid",
				pkType: "number",
				autoIncrement: true,
				getData: (tx) => tx.objectStore("draftPicks").getAll(),
				indexes: [
					{
						name: "draftPicksBySeason",
						key: ["season"],
					},
					{
						name: "draftPicksByTid",
						key: ["tid"],
					},
				],
			},
			events: {
				pk: "eid",
				pkType: "number",
				autoIncrement: true,
			},
			gameAttributes: {
				pk: "key",
				pkType: "string",
				autoIncrement: false,
				getData: (tx) => tx.objectStore("gameAttributes").getAll(),
			},
			games: {
				pk: "gid",
				pkType: "number",
				autoIncrement: false,
				// Current season
				getData: (tx, season) =>
					getAll(tx.objectStore("games").index("season"), season),
			},
			headToHeads: {
				pk: "season",
				pkType: "number",
				autoIncrement: false,
				// Current season
				getData: (tx, season) => tx.objectStore("headToHeads").getAll(season),
			},
			messages: {
				pk: "mid",
				pkType: "number",
				autoIncrement: true,
			},
			negotiations: {
				pk: "pid",
				pkType: "number",
				autoIncrement: false,
				getData: (tx) => tx.objectStore("negotiations").getAll(),
			},
			playerFeats: {
				pk: "fid",
				pkType: "number",
				autoIncrement: true,
			},
			players: {
				pk: "pid",
				pkType: "number",
				autoIncrement: true,
				getData: async (tx) => {
					// Non-retired players
					const players1 = await tx
						.objectStore("players")
						.index("tid")
						.getAll(IDBKeyRange.lowerBound(PLAYER.UNDRAFTED));
					const players2 = await tx
						.objectStore("players")
						.index("tid")
						.getAll(PLAYER.UNDRAFTED_FANTASY_TEMP);
					return players1
						.concat(players2)
						.map((player) => readCommittedPlayer(tx.db, player));
				},
				indexes: [
					{
						name: "playersByTid",
						key: ["tid"],
					},
					{
						name: "playersByDraftYearRetiredYear",
						key: ["draft.year", "retiredYear"],
					},
				],
			},
			playoffSeries: {
				pk: "season",
				pkType: "number",
				autoIncrement: false,
				// Current season
				getData: (tx, season) => tx.objectStore("playoffSeries").getAll(season),
			},
			releasedPlayers: {
				pk: "rid",
				pkType: "number",
				autoIncrement: true,
				getData: (tx) => tx.objectStore("releasedPlayers").getAll(),
				indexes: [
					{
						name: "releasedPlayersByTid",
						key: ["tid"],
					},
				],
			},
			savedTrades: {
				pk: "hash",
				pkType: "string",
				autoIncrement: false,
				getData: (tx) => tx.objectStore("savedTrades").getAll(),
			},
			savedTradingBlock: {
				pk: "rid",
				pkType: "number",
				autoIncrement: false,
				getData: (tx) => tx.objectStore("savedTradingBlock").getAll(),
			},
			schedule: {
				pk: "gid",
				pkType: "number",
				autoIncrement: true,
				getData: (tx) => tx.objectStore("schedule").getAll(),
			},
			scheduledEvents: {
				pk: "id",
				pkType: "number",
				autoIncrement: true,
				getData: (tx, season) => {
					return tx
						.objectStore("scheduledEvents")
						.index("season")
						.getAll(season);
				},
				getDataWithAutoSaveDisabled: true,
			},
			seasonLeaders: {
				pk: "season",
				pkType: "number",
				autoIncrement: false,
				// Get enough for any non-retired player
				getData: (tx, season) => {
					return tx
						.objectStore("seasonLeaders")
						.getAll(
							IDBKeyRange.bound(season - NUM_SEASON_LEADERS_CACHE, Infinity),
						);
				},
			},
			teamSeasons: {
				pk: "rid",
				pkType: "number",
				autoIncrement: true,
				// Past 3 seasons
				getData: (tx, season) => {
					return tx
						.objectStore("teamSeasons")
						.index("season, tid")
						.getAll(
							IDBKeyRange.bound(
								[season - NUM_PRIOR_SEASONS_TEAM_SEASONS],
								[season, ""],
							),
						);
				},
				indexes: [
					{
						name: "teamSeasonsBySeasonTid",
						key: ["season", "tid"],
						unique: true,
					},
					{
						name: "teamSeasonsByTidSeason",
						key: ["tid", "season"],
						unique: true,
					},
				],
			},
			teamStats: {
				pk: "rid",
				pkType: "number",
				autoIncrement: true,
				// Current season
				getData: (tx, season) => {
					return tx
						.objectStore("teamStats")
						.index("season, tid")
						.getAll(IDBKeyRange.bound([season], [season, ""]));
				},
				indexes: [
					{
						name: "teamStatsByPlayoffsTid",
						key: ["playoffs", "tid"],
						unique: true,
					},
				],
			},
			teams: {
				pk: "tid",
				pkType: "number",
				autoIncrement: false,
				getData: (tx: IDBPTransaction<LeagueDB>) =>
					tx.objectStore("teams").getAll(),
			},
			trade: {
				pk: "rid",
				pkType: "number",
				autoIncrement: false,
				getData: (tx: IDBPTransaction<LeagueDB>) =>
					tx.objectStore("trade").getAll(),
			},
		};

		// @ts-expect-error
		this._index2store = {};

		for (const store of helpers.keys(this.storeInfos)) {
			const indexes = this.storeInfos[store].indexes;
			if (indexes) {
				for (const index of indexes) {
					this._index2store[index.name] = store;
				}
			}
		}

		this.allStars = new StoreAPI(this, "allStars");
		this.awards = new StoreAPI(this, "awards");
		this.draftLotteryResults = new StoreAPI(this, "draftLotteryResults");
		this.draftPicks = new StoreAPI(this, "draftPicks");
		this.events = new StoreAPI(this, "events");
		this.gameAttributes = new StoreAPI(this, "gameAttributes");
		this.games = new StoreAPI(this, "games");
		this.headToHeads = new StoreAPI(this, "headToHeads");
		this.messages = new StoreAPI(this, "messages");
		this.negotiations = new StoreAPI(this, "negotiations");
		this.playerFeats = new StoreAPI(this, "playerFeats");
		this.players = new StoreAPI(this, "players");
		this.playoffSeries = new StoreAPI(this, "playoffSeries");
		this.releasedPlayers = new StoreAPI(this, "releasedPlayers");
		this.savedTrades = new StoreAPI(this, "savedTrades");
		this.savedTradingBlock = new StoreAPI(this, "savedTradingBlock");
		this.schedule = new StoreAPI(this, "schedule");
		this.scheduledEvents = new StoreAPI(this, "scheduledEvents");
		this.seasonLeaders = new StoreAPI(this, "seasonLeaders");
		this.teamSeasons = new StoreAPI(this, "teamSeasons");
		this.teamStats = new StoreAPI(this, "teamStats");
		this.teams = new StoreAPI(this, "teams");
		this.trade = new StoreAPI(this, "trade");
	}

	_validateStatus(...validStatuses: Status[]) {
		if (!validStatuses.includes(this._status)) {
			throw new Error(`Invalid cache status "${this._status}"`);
		}
	}

	_waitForStatus(...validStatuses: Status[]): Promise<void> | void {
		if (!validStatuses.includes(this._status)) {
			return new Promise((resolve, reject) => {
				this._requestInd += 1;
				const ind = this._requestInd;

				const timeoutID = setTimeout(() => {
					reject(
						new Error(
							`Timeout while waiting for valid status (${validStatuses.join(
								"/",
							)})`,
						),
					);

					this._requestQueue.delete(ind);
				}, 30000) as unknown as number;

				this._requestQueue.set(ind, {
					resolve,
					timeoutID,
					validStatuses,
				});
			});
		}
	}

	_setStatus(status: Status) {
		this._status = status;

		for (const [ind, entry] of this._requestQueue.entries()) {
			if (entry.validStatuses.includes(status)) {
				self.clearTimeout(entry.timeoutID);
				entry.resolve();

				this._requestQueue.delete(ind);
			}
		}
	}

	_markDirtyIndexes(store: Store, row?: any) {
		const indexes = this.storeInfos[store].indexes;
		if (!indexes || this._dirtyIndexes.has(store)) {
			return;
		}

		if (row) {
			const prevKeys = this._indexRowKeys[store]?.get(row);
			if (prevKeys !== undefined) {
				for (let i = 0; i < indexes.length; i++) {
					if (getIndexKey(indexes[i]!, row) !== prevKeys[i]) {
						this._dirtyIndexes.add(store);
						break;
					}
				}
				return;
			}
			for (const index of indexes) {
				const key = getIndexKey(index, row);

				if (!index.unique) {
					if (
						!Object.hasOwn(this._indexes[index.name], key) ||
						!this._indexes[index.name][key].includes(row)
					) {
						this._dirtyIndexes.add(store);

						break;
					}
				} else if (this._indexes[index.name][key] !== row) {
					this._dirtyIndexes.add(store);

					break;
				}
			}
		} else {
			this._dirtyIndexes.add(store);
		}
	}

	_refreshIndexes(store: Store) {
		const storeInfo = this.storeInfos[store];

		if (storeInfo.indexes) {
			const rowKeys = new Map<any, any[]>();
			const numIndexes = storeInfo.indexes.length;
			for (let ii = 0; ii < numIndexes; ii++) {
				const index = storeInfo.indexes[ii]!;
				const indexMap: any = {};
				this._indexes[index.name] = indexMap;

				const rows = Object.values(this._data[store]);
				for (let ri = 0; ri < rows.length; ri++) {
					const row = rows[ri];
					if (index.filter && !index.filter(row)) {
						continue;
					}

					const key = getIndexKey(index, row);
					let entryKeys = rowKeys.get(row);
					if (entryKeys === undefined) {
						entryKeys = new Array(numIndexes);
						rowKeys.set(row, entryKeys);
					}
					entryKeys[ii] = key;

					if (!index.unique) {
						if (!Object.hasOwn(indexMap, key)) {
							indexMap[key] = [row];
						} else {
							indexMap[key].push(row);
						}
					} else {
						indexMap[key] = row;
					}
				}
			}

			this._indexRowKeys[store] = rowKeys;
			for (let ii = 0; ii < numIndexes; ii++) {
				delete this._indexParsedEntries[storeInfo.indexes[ii]!.name];
			}
			this._dirtyIndexes.delete(store);
		}
	}

	// append is for autoSave false in rare situations
	_updatePlayerRosterTracking(pid: number, obj: any) {
		const rLast =
			Array.isArray(obj.ratings) && obj.ratings.length > 0
				? obj.ratings.at(-1)
				: undefined;
		const tid = typeof obj.tid === "number" ? obj.tid : -999;
		const ovr = typeof rLast?.ovr === "number" ? rLast.ovr : -999;
		const fuzz = typeof rLast?.fuzz === "number" ? rLast.fuzz : 0;
		const isStd = (obj.contract?.type ?? "standard") === "standard";
		const prevMeta = this._playerRosterMeta.get(pid);
		if (prevMeta === undefined) {
			this._playerRosterMeta.set(pid, { tid, ovr, fuzz, isStd });
			this._playerRosterVersion += 1;
			if (tid >= 0) {
				this._teamRosterVersion.set(
					tid,
					(this._teamRosterVersion.get(tid) ?? 0) + 1,
				);
				if (isStd) {
					this._teamStdCount.set(tid, (this._teamStdCount.get(tid) ?? 0) + 1);
				}
			}
			return;
		}
		if (
			prevMeta.tid !== tid ||
			((prevMeta.tid >= 0 || tid >= 0) &&
				(prevMeta.ovr !== ovr || prevMeta.fuzz !== fuzz))
		) {
			this._playerRosterVersion += 1;
		}
		if (prevMeta.tid >= 0 && prevMeta.tid !== tid) {
			this._teamRosterVersion.set(
				prevMeta.tid,
				(this._teamRosterVersion.get(prevMeta.tid) ?? 0) + 1,
			);
			if (prevMeta.isStd) {
				this._teamStdCount.set(
					prevMeta.tid,
					Math.max(0, (this._teamStdCount.get(prevMeta.tid) ?? 0) - 1),
				);
			}
		}
		if (tid >= 0) {
			this._teamRosterVersion.set(
				tid,
				(this._teamRosterVersion.get(tid) ?? 0) + 1,
			);
			if (prevMeta.tid === tid) {
				if (prevMeta.isStd !== isStd) {
					this._teamStdCount.set(
						tid,
						Math.max(0, (this._teamStdCount.get(tid) ?? 0) + (isStd ? 1 : -1)),
					);
				}
			} else if (isStd) {
				this._teamStdCount.set(tid, (this._teamStdCount.get(tid) ?? 0) + 1);
			}
		}
		prevMeta.tid = tid;
		prevMeta.ovr = ovr;
		prevMeta.fuzz = fuzz;
		prevMeta.isStd = isStd;
	}

	_deletePlayerRosterTracking(pid: number) {
		const prevMeta = this._playerRosterMeta.get(pid);
		if (prevMeta !== undefined) {
			if (prevMeta.tid >= 0) {
				this._playerRosterVersion += 1;
				this._teamRosterVersion.set(
					prevMeta.tid,
					(this._teamRosterVersion.get(prevMeta.tid) ?? 0) + 1,
				);
				if (prevMeta.isStd) {
					this._teamStdCount.set(
						prevMeta.tid,
						Math.max(0, (this._teamStdCount.get(prevMeta.tid) ?? 0) - 1),
					);
				}
			}
			this._playerRosterMeta.delete(pid);
		} else {
			this._playerRosterVersion += 1;
		}
	}

	async _loadStore(
		store: Store,
		transaction: IDBPTransaction<LeagueDB>,
		season: number,
		append: boolean,
	) {
		const storeInfo = this.storeInfos[store];
		if (!append) {
			this._deletes[store] = new Set();
			this._dirtyRecords[store] = new Set();
			this._dirtyTokens[store] = new Map();
			this._mutationCounters[store] = 0;
		}

		{
			// No getData implies no need to store any records in cache except new ones
			const data = storeInfo.getData
				? await storeInfo.getData(transaction, season)
				: [];
			if (!append) {
				this._data[store] = {};
			}

			for (const row of data) {
				const key = row[storeInfo.pk];
				this._data[store][key] = row;
			}
			if (store === "players") {
				if (!append) {
					this._playerRosterMeta.clear();
					this._teamRosterVersion.clear();
					this._teamStdCount.clear();
				}
				for (const row of data) {
					this._updatePlayerRosterTracking(row.pid, row);
				}
				this._playerRosterVersion += 1;
			}

			this._refreshIndexes(store);
		}

		{
			// Special case for games is due to interaction with schedule (see hack below)
			if (storeInfo.autoIncrement || store === "games") {
				this._maxIds[store] = -1;

				const cursor = await transaction
					.objectStore(store)
					.openCursor(undefined, "prev");
				if (cursor) {
					this._maxIds[store] = cursor.value[storeInfo.pk];
				}
			}
		}
	}

	// Load database from disk and save in cache, wiping out any prior values in cache
	async fill(season?: number) {
		this._validateStatus("empty", "full");

		this._setStatus("filling");

		let season2 = season;

		if (season2 === undefined) {
			try {
				season2 = g.get("season");
			} catch {}
		}

		if (season2 === undefined) {
			const seasonAttr = await idb.league.get("gameAttributes", "season");

			if (seasonAttr) {
				season2 = seasonAttr.value;
			}
		}

		if (season2 === undefined) {
			// Seems that gameAttributes is empty when this happens, possibly due to Chrome inappropriately deleting things?
			throw new Error(
				"Undefined season - an error may have occurred while creating this league",
			);
		}

		if (local.autoSave) {
			// @ts-expect-error
			this._data = {};
		}

		for (const store of STORES) {
			if (local.autoSave) {
				await this._loadStore(
					store,
					idb.league.transaction([store]),
					season2,
					false,
				);
			} else if (this.storeInfos[store].getDataWithAutoSaveDisabled) {
				await this._loadStore(
					store,
					idb.league.transaction([store]),
					season2,
					true,
				);
			}
		}

		if (local.autoSave) {
			this._dirty = false;
		}

		this._setStatus("full");
	}

	// Take current contents in database and write to disk
	async _flushOnce(
		storesToCheck: Store[],
		leagueDB = idb.league,
		updateLastPlayed = true,
		recordScope?: FlushRecordScope,
		checkpointToCommit?: CacheMutationCheckpoint,
		retainCommittedPlayerJournal = false,
		overlapCommit?: (baseDone: Promise<unknown>) => Promise<void>,
		relaxedDurability = false,
		deferDurable = false,
	): Promise<{ durable: Promise<void> } | undefined> {
		if (!local.autoSave) {
			return;
		}

		this._validateStatus("full");

		const journalPlayers =
			this.playerDayJournalEnabled && !!checkpointToCommit && hasPlayerJournal(leagueDB);
		// A continuous request can finish with the exact committed journal still
		// on disk. Consolidation bounds replay and precedes canonical writes.
		const retainJournal =
			retainCommittedPlayerJournal &&
			this._dirtyRecords.players.size === 0 &&
			this._deletes.players.size === 0;
		if (
			storesToCheck.includes("players") &&
			hasStagedPlayerJournal(leagueDB) &&
			((!journalPlayers && !retainJournal) || stagedPlayerJournalDays(leagueDB) >= 128)
		) {
			const knownEntry =
				leagueDB === idb.league
					? {
							players: this._data.players,
							dirty: this._dirtyRecords.players,
							deletes: this._deletes.players,
						}
					: undefined;
			registerCompactionPlayers(leagueDB, knownEntry);
			await compactPlayerJournal(leagueDB, g.get("season"));
		}

		// Only open transaction on stores with dirty records - code below does nothing unless this._deletes or this._dirtyRecords has something in it
		const allowedKeys = (store: Store) =>
			recordScope === undefined ? undefined : new Set(recordScope[store] ?? []);
		const stores = storesToCheck.filter((store) => {
			if (recordScope === undefined) {
				return this._deletes[store].size > 0 || this._dirtyRecords[store].size > 0;
			}
			const allowed = allowedKeys(store)!;
			for (const id of this._deletes[store]) {
				if (allowed.has(id)) {
					return true;
				}
			}
			for (const id of this._dirtyRecords[store]) {
				if (allowed.has(id)) {
					return true;
				}
			}
			return false;
		});
		if (stores.length === 0) {
			this._recomputeDirty();
			if (!this._dirty && this._metaUpdatePending && updateLastPlayed) {
				await this._updateLastPlayed();
			}
			// Skip making any transaction if possible
			return;
		}

		const historySeason =
			isSport("basketball") &&
			leagueDB.version >= PLAYER_STATS_ARCHIVE_VERSION &&
			checkpointToCommit
				? g.get("season")
				: undefined;
		const writeJournal = journalPlayers && stores.includes("players");
		const journal: PlayerDayJournal = { changes: [] };
		const txStores = writeJournal ? [...stores, "playerDayJournal"] : stores;
		let rawTransaction: any;
		if (checkpointToCommit !== undefined || relaxedDurability) {
			try {
				rawTransaction = (leagueDB.transaction as any)(txStores, "readwrite", {
					durability: "relaxed",
				});
			} catch {
				rawTransaction = leagueDB.transaction(txStores as typeof stores, "readwrite");
			}
		} else {
			rawTransaction = leagueDB.transaction(txStores as typeof stores, "readwrite");
		}
		let transaction: any = rawTransaction;
		if (overlapCommit) {
			let wrappedDone: Promise<unknown> | undefined;
			transaction = {
				objectStore: (name: Store | "playerDayJournal") =>
					rawTransaction.objectStore(name),
				abort: () => rawTransaction.abort(),
				get done() {
					if (wrappedDone === undefined) {
						const baseDone = rawTransaction.done;
						wrappedDone = Promise.all([baseDone, overlapCommit(baseDone)]);
					}
					return wrappedDone;
				},
			};
		}
		// With deferDurable, done resolves once every write is queued; the real
		// completion is awaited afterwards (see complete below).
		let deferredDone: Promise<unknown> | undefined;
		if (deferDurable) {
			const inner = transaction;
			let aborted = false;
			transaction = {
				objectStore: (name: Store | "playerDayJournal") =>
					inner.objectStore(name),
				abort: () => {
					aborted = true;
					inner.abort();
				},
				get done() {
					deferredDone ??= inner.done;
					return aborted ? inner.done : Promise.resolve();
				},
			};
		}
		let journalToRemember: PlayerDayJournal | undefined;

		const captured = new Map<
			Store,
			{
				deletes: Set<number | string>;
				records: Set<number | string>;
				tokens: Map<number | string, number>;
			}
		>();
		try {
			for (const store of stores) {
				const allowed = allowedKeys(store);
				let deletes: Set<number | string>;
				let records: Set<number | string>;
				if (allowed === undefined) {
					deletes = new Set(this._deletes[store]);
					records = new Set(this._dirtyRecords[store]);
				} else {
					deletes = new Set();
					for (const id of this._deletes[store]) {
						if (allowed.has(id)) {
							deletes.add(id);
						}
					}
					records = new Set();
					for (const id of this._dirtyRecords[store]) {
						if (allowed.has(id)) {
							records.add(id);
						}
					}
				}
				const tokens = new Map<number | string, number>();
				const dirtyTokenMap = this._getDirtyTokenMap(store);
				for (const id of deletes) {
					tokens.set(id, dirtyTokenMap.get(id) ?? 0);
				}
				for (const id of records) {
					tokens.set(id, dirtyTokenMap.get(id) ?? 0);
				}
				captured.set(store, { deletes, records, tokens });
				const objectStore = transaction.objectStore(store);
				// Cache observes the transaction outcome. Individual request results
				// are unused, and request errors still abort the transaction.
				const nativeStore = unwrap(objectStore) as unknown as IDBObjectStore | undefined;
				for (const id of deletes) {
					if (writeJournal && store === "players") {
						journal.changes.push({pid: id as number, reset: true});
					}
					if (nativeStore) {
						nativeStore.delete(id);
					} else {
						void objectStore.delete(id).catch(() => {});
					}
				}

				for (const id of records) {
					const record = this._data[store][id];

					// If record was deleted after being marked as dirty, it will be undefined here
					if (record !== undefined) {
						if (writeJournal && store === "players") {
							const before = this._mutationCheckpoint?.records.get(store)?.get(id);
							if (before?.existed && !before.dirty && !before.deleted) {
								const change = diffPlayerForJournal(before.value, record);
								if (!change) {
									continue;
								}
								journal.changes.push(change);
								if (!("reset" in change)) {
									continue;
								}
							} else {
								journal.changes.push({pid: id as number, reset: true});
							}
						}
						const value =
							store === "players" && historySeason !== undefined
								? storePlayerStats(record, historySeason)
								: record;
						if (nativeStore) {
							nativeStore.put(value);
						} else {
							void objectStore.put(value).catch(() => {});
						}
					}
				}
			}

			if (journal.changes.length > 0) {
				journalToRemember = clonePlayerDayJournalQuick(journal);
				void transaction.objectStore("playerDayJournal").add(journalToRemember).catch(() => {});
			}
			await transaction.done;
		} catch (error) {
			// IDB put/delete may throw synchronously (for example DataCloneError).
			// Abort earlier queued writes too, and observe done on that path.
			try {
				transaction.abort();
			} catch {
				// Already completed/aborted.
			}
			await transaction.done.catch(() => {});
			// Keep all captured dirty state so the next flush can retry the failed transaction.
			this._recomputeDirty();
			throw error;
		}

		// With deferDurable every write is already queued: the caller may go on
		// mutating records (put() cloned them) while the commit completes.
		// Cleanup then only clears dirty state whose token did not change.
		let inFlight: Map<Store, Map<number | string, number>> | undefined;
		if (deferDurable) {
			inFlight = new Map();
			for (const [store, state] of captured) {
				inFlight.set(store, state.tokens);
			}
			this._inFlightTokens = inFlight;
		}
		const complete = async () => {
			try {
				await completeWrite();
			} catch (error) {
				this._failedInFlightTokens = inFlight;
				throw error;
			} finally {
				if (inFlight && this._inFlightTokens === inFlight) {
					this._inFlightTokens = undefined;
				}
			}
		};
		const completeWrite = async () => {
			if (deferredDone) {
				try {
					await deferredDone;
				} catch (error) {
					try {
						transaction.abort();
					} catch {
						// Already completed/aborted.
					}
					this._recomputeDirty();
					throw error;
				}
			}

			// Final day saves finish their journal at the durable boundary. Do this
			// before dirty cleanup, avoiding snapshots that would be discarded right
			// afterward. Ordinary/scoped saves still rebase active phase journals.
			if (journalToRemember) {
				rememberCommittedPlayerJournal(leagueDB, journalToRemember);
			}
			checkpointToCommit?.commit();
			for (const store of stores) {
				const state = captured.get(store)!;
				const dirtyTokens = this._getDirtyTokenMap(store);
				for (const id of state.deletes) {
					if ((dirtyTokens.get(id) ?? 0) === state.tokens.get(id)) {
						this._deletes[store].delete(id);
						this._dirtyRecords[store].delete(id);
						dirtyTokens.delete(id);
						this._rebaseCheckpointRecord(store, id, deferDurable);
					}
				}
				for (const id of state.records) {
					if ((dirtyTokens.get(id) ?? 0) === state.tokens.get(id)) {
						this._deletes[store].delete(id);
						this._dirtyRecords[store].delete(id);
						dirtyTokens.delete(id);
						this._rebaseCheckpointRecord(store, id, deferDurable);
					}
				}
			}
			this._recomputeDirty();

			if (!this._dirty && updateLastPlayed) {
				await this._updateLastPlayed();
			}
		};
		if (deferDurable) {
			const durable = complete();
			// Observed by the day pipeline; mark handled to avoid a spurious
			// unhandled rejection before it is awaited.
			durable.catch(() => {});
			return { durable };
		}
		await complete();
		return undefined;
	}

	async flush(
		storesToCheck = STORES,
		options?: {
			league?: typeof idb.league;
			updateLastPlayed?: boolean;
			records?: FlushRecordScope;
			autoFlushGeneration?: number;
			checkpointToCommit?: CacheMutationCheckpoint;
			retainCommittedPlayerJournal?: boolean;
			overlapCommit?: (baseDone: Promise<unknown>) => Promise<void>;
			relaxedDurability?: boolean;
			// Resolve once every write is queued; the result's durable promise
			// settles when the transaction commits. Only for the day pipeline.
			deferDurable?: boolean;
		},
	): Promise<{ durable: Promise<void> } | undefined> {
		// A flush scoped to a captured league database must never use the global
		// league metadata context. Callers that pass `league` must explicitly opt
		// out of metadata updates; otherwise a later league switch could update the
		// wrong lid through league.updateMeta().
		if (options?.league !== undefined && options.updateLastPlayed !== false) {
			throw new Error("Scoped Cache.flush requires updateLastPlayed:false");
		}
		const leagueDB = options?.league ?? idb.league;
		const updateLastPlayed = options?.updateLastPlayed ?? true;
		const recordScope = options?.records;
		if (
			options?.checkpointToCommit &&
			(recordScope || !STORES.every((store) => storesToCheck.includes(store)))
		) {
			throw new Error("Finishing a checkpoint requires a full-cache flush");
		}
		while (true) {
			if (
				options?.autoFlushGeneration !== undefined &&
				(options.autoFlushGeneration !== this._autoFlushGeneration ||
					this._stopAutoFlush ||
					this._autoFlushPauseCount > 0 ||
					lock.get("gameSim") ||
					lock.get("newPhase") ||
					local.autoPlayUntil)
			) {
				return;
			}
			if (this._flushPromise) {
				await this._flushPromise;
				continue;
			}
			if (this._pipelineBarrier && !options?.deferDurable) {
				// A queued game day is not durable yet; its owner settles it
				// (rolling it back on failure) before anything else is written.
				await this._pipelineBarrier;
				continue;
			}

			const queued = this._flushOnce(
				storesToCheck,
				leagueDB,
				updateLastPlayed,
				recordScope,
				options?.checkpointToCommit,
				options?.retainCommittedPlayerJournal,
				options?.overlapCommit,
				options?.relaxedDurability,
				options?.deferDurable,
			);
			const promise = queued.then(() => {});
			// Concurrent waiters still see the rejection; this caller observes
			// it through queued.
			promise.catch(() => {});
			this._flushPromise = promise;
			try {
				return await queued;
			} finally {
				if (this._flushPromise === promise) {
					this._flushPromise = undefined;
				}
			}
		}
	}

	async _updateLastPlayed() {
		try {
			await league.updateMeta({
				lastPlayed: new Date(),
			});
			this._metaUpdatePending = false;
		} catch (error) {
			// The main data transaction already committed. Keep this separate pending
			// state so a later flush retries metadata without rewriting main data.
			this._metaUpdatePending = true;
			console.error(
				"Failed to update league metadata after cache flush",
				error,
			);
		}
	}

	async _autoFlush(generation = this._autoFlushGeneration) {
		if (
			generation !== this._autoFlushGeneration ||
			this._stopAutoFlush ||
			this._autoFlushPauseCount > 0
		) {
			return;
		}

		try {
			// Only flush if cache is dirty and nothing is going on
			if (this._dirty) {
				const skipFlush =
					lock.get("gameSim") || lock.get("newPhase") || !!local.autoPlayUntil;

				if (!skipFlush) {
					await this.flush(undefined, { autoFlushGeneration: generation });
				}
			}
		} catch (error) {
			// Background flushes must keep a retry timer after a transaction failure.
			console.error("Auto-flush failed; will retry", error);
		} finally {
			if (
				generation === this._autoFlushGeneration &&
				!this._stopAutoFlush &&
				this._autoFlushPauseCount === 0
			) {
				this._scheduleAutoFlush();
			}
		}
	}

	startAutoFlush() {
		this._stopAutoFlush = false;
		this._autoFlushGeneration += 1;
		this._cancelAutoFlushTimer();
		this._scheduleAutoFlush();
	}

	stopAutoFlush() {
		this._stopAutoFlush = true;
		this._autoFlushGeneration += 1;
		this._cancelAutoFlushTimer();
	}

	pauseAutoFlush() {
		this._autoFlushPauseCount += 1;
		this._autoFlushGeneration += 1;
		this._cancelAutoFlushTimer();
		let released = false;
		return () => {
			if (released) {
				return;
			}
			released = true;
			this._autoFlushPauseCount -= 1;
			if (this._autoFlushPauseCount === 0 && !this._stopAutoFlush) {
				this._autoFlushGeneration += 1;
				this._scheduleAutoFlush();
			}
		};
	}

	_cancelAutoFlushTimer() {
		if (this._autoFlushTimer !== undefined) {
			clearTimeout(this._autoFlushTimer);
			this._autoFlushTimer = undefined;
		}
	}

	_scheduleAutoFlush() {
		if (this._stopAutoFlush || this._autoFlushPauseCount > 0) {
			return;
		}

		this._cancelAutoFlushTimer();
		const generation = this._autoFlushGeneration;
		const timer = setTimeout(() => {
			if (this._autoFlushTimer !== timer) {
				return;
			}
			this._autoFlushTimer = undefined;
			void this._autoFlush(generation);
		}, AUTO_FLUSH_INTERVAL) as unknown as number;
		this._autoFlushTimer = timer;
	}

	_recomputeDirty() {
		this._dirty = STORES.some(
			(store) =>
				this._deletes[store]?.size > 0 || this._dirtyRecords[store]?.size > 0,
		);
	}

	// After a failed deferred write and the rollback of everything after it,
	// a record still carrying the token it was queued with was never written:
	// keep it dirty (a later checkpoint may have captured it as clean).
	_restoreFailedInFlight() {
		const failed = this._failedInFlightTokens;
		this._failedInFlightTokens = undefined;
		if (!failed) {
			return;
		}
		for (const [store, tokens] of failed) {
			const dirtyTokens = this._getDirtyTokenMap(store);
			for (const [id, token] of tokens) {
				if ((dirtyTokens.get(id) ?? 0) !== token) {
					continue;
				}
				if (Object.hasOwn(this._data[store], id)) {
					this._dirtyRecords[store].add(id);
				} else {
					this._deletes[store].add(id);
				}
			}
		}
		this._recomputeDirty();
	}

	_rebaseCheckpointRecord(
		store: Store,
		id: number | string,
		flagsOnly = false,
	) {
		const checkpointRecord = this._mutationCheckpoint?.records
			.get(store)
			?.get(id);
		if (!checkpointRecord) {
			return;
		}
		if (flagsOnly) {
			// The write of an earlier day became durable while a later checkpoint
			// is open. The caller verified the dirty token did not change since
			// that earlier write was queued, so the value captured by this
			// checkpoint is still the durable value; only its flags are stale.
			checkpointRecord.deleted = this._deletes[store].has(id);
			checkpointRecord.dirty = this._dirtyRecords[store].has(id);
			checkpointRecord.token = this._getDirtyTokenMap(store).get(id);
			return;
		}

		const existed = Object.hasOwn(this._data[store], id);
		checkpointRecord.deleted = this._deletes[store].has(id);
		checkpointRecord.dirty = this._dirtyRecords[store].has(id);
		checkpointRecord.existed = existed;
		checkpointRecord.token = this._getDirtyTokenMap(store).get(id);
		checkpointRecord.ownedToken = undefined;
		checkpointRecord.value = existed
			? cloneCheckpointRecord(this._data[store][id])
			: undefined;
	}

	beginMutationCheckpoint(gameDaySeason?: number): CacheMutationCheckpoint {
		if (this._mutationCheckpoint?.active) {
			throw new Error("Cache mutation checkpoints cannot be nested");
		}

		const checkpoint: MutationCheckpointState = {
			active: true,
			mutations: 0,
			lid: (g as any).lid,
			gameDaySeason,
			records: new Map(),
		};
		this._mutationCheckpoint = checkpoint;
		let completed = false;

		const finish = () => {
			if (this._mutationCheckpoint === checkpoint) {
				this._mutationCheckpoint = undefined;
			}
			checkpoint.active = false;
			completed = true;
		};

		return {
			commit: () => {
				if (!completed) {
					finish();
				}
			},
			seal: () => {
				if (this._mutationCheckpoint === checkpoint) {
					this._mutationCheckpoint = undefined;
				}
				checkpoint.active = false;
			},
			mutated: () => checkpoint.mutations > 0,
			rollback: () => {
				if (completed) {
					return;
				}
				// Stop journaling before restoring the journal itself.
				finish();
				for (const [store, records] of checkpoint.records) {
					if (store === "players") {
						this._playerRosterVersion += 1;
					}
					for (const [id, old] of records) {
						if (
							this._getDirtyTokenMap(store).get(id) !==
							(old.ownedToken ?? old.token)
						) {
							// A newer mutation owns this key, so rollback must not overwrite it.
							continue;
						}

						if (old.existed) {
							const restored = helpers.deepCopy(old.value);
							this._data[store][id] = restored;
							if (store === "players") {
								this._updatePlayerRosterTracking(Number(id), restored);
							}
						} else {
							delete this._data[store][id];
							if (store === "players") {
								this._deletePlayerRosterTracking(Number(id));
							}
						}
						if (old.deleted) {
							this._deletes[store].add(id);
						} else {
							this._deletes[store].delete(id);
						}
						if (old.dirty) {
							this._dirtyRecords[store].add(id);
						} else {
							this._dirtyRecords[store].delete(id);
						}
						if (old.token === undefined) {
							this._getDirtyTokenMap(store).delete(id);
						} else {
							this._getDirtyTokenMap(store).set(id, old.token);
						}
						this._markDirtyIndexes(store);

						if (
							store === "gameAttributes" &&
							(g as any).lid === checkpoint.lid
						) {
							if (old.existed) {
								g.setWithoutSavingToDB(
									id as any,
									helpers.deepCopy(old.value.value),
								);
							} else if (old.globalDefault?.existed) {
								g.setWithoutSavingToDB(
									id as any,
									helpers.deepCopy(old.globalDefault.value),
								);
							} else {
								delete (g as any)[id];
							}
						}
					}
				}
				this._recomputeDirty();
			},
		};
	}

	_captureCheckpointRecord(
		store: Store,
		id: number | string,
		playerSnapshot?: Player,
	) {
		const checkpoint = this._mutationCheckpoint;
		if (!checkpoint?.active) {
			return;
		}
		let records = checkpoint.records.get(store);
		if (!records) {
			records = new Map();
			checkpoint.records.set(store, records);
		}
		if (records.has(id)) {
			return;
		}
		const existed = Object.hasOwn(this._data[store], id);
		// Unchanged since a queued day write: relative to that write it is
		// clean, so the next day can journal a diff instead of a full record.
		const inFlightToken = this._inFlightTokens?.get(store)?.get(id);
		const pendingWrite =
			inFlightToken !== undefined &&
			inFlightToken === (this._getDirtyTokenMap(store).get(id) ?? 0);
		records.set(id, {
			deleted: this._deletes[store].has(id) && !pendingWrite,
			dirty: this._dirtyRecords[store].has(id) && !pendingWrite,
			existed,
			token: this._getDirtyTokenMap(store).get(id),
			value: existed
				? (playerSnapshot ??
					(store === "players"
						? snapshotDayPlayer(
								this._data[store][id],
								checkpoint.gameDaySeason ?? -Infinity,
							)
						: cloneCheckpointRecord(this._data[store][id])))
				: undefined,
			// Older leagues can have a default in g without a stored row. A
			// failed first write must preserve that default (including undefined).
			globalDefault:
				store === "gameAttributes" && !existed
					? {
							existed: Object.hasOwn(g, id),
							value: helpers.deepCopy((g as any)[id]),
						}
					: undefined,
		});
	}

	_captureCheckpointRows(store: Store, rows: any[]) {
		const checkpoint = this._mutationCheckpoint;
		if (!checkpoint?.active || store === "games") {
			return;
		}
		const pk = this.storeInfos[store].pk;
		if (store === "players" && rows.length > 1) {
			const seasonCutoff = checkpoint.gameDaySeason ?? -Infinity;
			const captured = checkpoint.records.get(store);
			const pending = new Map<number, Player>();
			for (const row of rows) {
				const id = row.pid;
				if (!captured?.has(id) && !pending.has(id)) {
					const player = this._data.players[id];
					if (player === undefined) {
						this._captureCheckpointRecord(store, id);
					} else {
						pending.set(id, player);
					}
				}
			}
			if (pending.size > 1) {
				const snapshots = snapshotDayPlayers(
					[...pending.values()],
					seasonCutoff,
				);
				let index = 0;
				for (const id of pending.keys()) {
					this._captureCheckpointRecord(store, id, snapshots[index++]);
				}
			} else {
				for (const id of pending.keys()) {
					this._captureCheckpointRecord(store, id);
				}
			}
			return;
		}
		for (const row of rows) {
			this._captureCheckpointRecord(store, row[pk]);
		}
	}

	_getDirtyTokenMap(store: Store) {
		if (!this._dirtyTokens[store]) {
			this._dirtyTokens[store] = new Map();
		}
		return this._dirtyTokens[store];
	}

	_recordMutation(store: Store, id: number | string) {
		if (this._mutationCheckpoint?.active) {
			this._mutationCheckpoint.mutations += 1;
		}
		const nextToken = (this._mutationCounters[store] ?? 0) + 1;
		this._mutationCounters[store] = nextToken;
		this._getDirtyTokenMap(store).set(id, nextToken);
		const checkpointRecord = this._mutationCheckpoint?.records
			.get(store)
			?.get(id);
		if (checkpointRecord) {
			checkpointRecord.ownedToken = nextToken;
		}
	}

	async _get(store: Store, id: number | string): Promise<any> {
		await this._waitForStatus("full");
		if (store !== "games") {
			this._captureCheckpointRecord(store, id);
		}
		return this._data[store][id];
	}

	async _getAll(store: Store): Promise<any[]> {
		await this._waitForStatus("full");
		const rows = Object.values(this._data[store]);
		this._captureCheckpointRows(store, rows);
		return rows;
	}

	_checkIndexFreshness(index: Index) {
		const store = this._index2store[index];

		if (this._dirtyIndexes.has(store)) {
			this._refreshIndexes(store);
		}
	}

	async _indexGet(
		index: Index,
		key: number | string | (number | string | boolean)[],
	): Promise<any> {
		await this._waitForStatus("full");

		this._checkIndexFreshness(index);

		// Array keys are special, because they need to be stored in a JS object and then recovered
		const actualKey = Array.isArray(key) ? stringifyInfinity(key) : key;
		const val = this._indexes[index][actualKey];

		if (Array.isArray(val)) {
			this._captureCheckpointRows(this._index2store[index], val);
			return val[0];
		}
		if (val !== undefined) {
			this._captureCheckpointRows(this._index2store[index], [val]);
		}

		return val;
	}

	// Key is kind of like IDB key range, except there is no "only" support for compound keys so in that case you have to query like [[2018, 1], [2018, 1]] instead of [2018, 1], otherwise it can't tell if it's an "only" compound key or a min/max range for a numeric key
	async _indexGetAll(
		index: Index,
		key: number | string | [any, any] | any[],
	): Promise<any[]> {
		await this._waitForStatus("full");

		this._checkIndexFreshness(index);

		if (typeof key === "number" || typeof key === "string") {
			if (Object.hasOwn(this._indexes[index], key)) {
				const val = this._indexes[index][key];

				if (!Array.isArray(val)) {
					this._captureCheckpointRows(this._index2store[index], [val]);
					return [val];
				}

				this._captureCheckpointRows(this._index2store[index], val);
				return val;
			}

			return [];
		}

		const [min, max] = key;
		const output: any[] = [];
		const indexMap = this._indexes[index];
		const keyMode = Array.isArray(min)
			? "array"
			: typeof min === "number"
				? "number"
				: "string";
		const cachedIndex = this._indexParsedEntries[index];
		let parsedEntries: [any, any][];
		if (cachedIndex === undefined || cachedIndex.keyMode !== keyMode) {
			const keys = Object.keys(indexMap);
			parsedEntries = new Array(keys.length);
			for (let i = 0; i < keys.length; i++) {
				const keyString = keys[i]!;
				let keyParsed: any;
				if (keyMode === "array") {
					keyParsed = parseInfinity(keyString);
				} else if (keyMode === "number") {
					keyParsed = helpers.localeParseFloat(keyString);
					if (Number.isNaN(keyParsed)) {
						throw new Error(
							`Was expecting numeric key for index "${index}" but got "${keyString}"`,
						);
					}
				} else {
					keyParsed = keyString;
				}
				parsedEntries[i] = [keyParsed, indexMap[keyString]];
			}
			this._indexParsedEntries[index] = { keyMode, entries: parsedEntries };
		} else {
			parsedEntries = cachedIndex.entries;
		}
		for (let i = 0; i < parsedEntries.length; i++) {
			const [keyParsed, val] = parsedEntries[i]!;
			if (cmp(keyParsed, min) >= 0 && cmp(keyParsed, max) <= 0) {
				if (Array.isArray(val)) {
					for (let j = 0; j < val.length; j++) {
						output.push(val[j]);
					}
				} else {
					output.push(val);
				}
			}
		}
		this._captureCheckpointRows(this._index2store[index], output);

		return output;
	}

	async _storeObj(
		type: "add" | "put",
		store: Store,
		obj: any,
	): Promise<number | string> {
		await this._waitForStatus("full");
		const pk = this.storeInfos[store].pk;

		if (Object.hasOwn(obj, pk)) {
			if (type === "add" && this._data[store][obj[pk]]) {
				throw new Error(
					`Primary key "${obj[pk]}" already exists in "${store}"`,
				);
			}

			if (Object.hasOwn(this._maxIds, store) && obj[pk] > this._maxIds[store]) {
				this._maxIds[store] = obj[pk];
			}
		} else {
			if (!this.storeInfos[store].autoIncrement) {
				throw new Error(
					`Primary key field "${pk}" is required for non-autoincrementing store "${store}"`,
				);
			}

			// HACK - special case for schedule store, maxId can come from schedule or games because we can't rely on schedule always being populated
			if (store === "schedule" && this._maxIds.schedule < this._maxIds.games) {
				this._maxIds.schedule = this._maxIds.games;
			}

			this._maxIds[store] += 1;
			obj[pk] = this._maxIds[store];
		}

		// Need to have the correct type here for IndexedDB
		const idParsed =
			this.storeInfos[store].pkType === "number"
				? Number.parseInt(obj[pk])
				: obj[pk];
		this._captureCheckpointRecord(store, idParsed);
		if (store === "players") {
			this._updatePlayerRosterTracking(idParsed as number, obj);
		}
		this._data[store][obj[pk]] = obj;

		this._dirtyRecords[store].add(idParsed);
		this._recordMutation(store, idParsed);

		this._dirty = true;

		this._markDirtyIndexes(store, obj);

		return obj[pk];
	}

	_storeObjSync(type: "add" | "put", store: Store, obj: any): number | string {
		const pk = this.storeInfos[store].pk;

		if (Object.hasOwn(obj, pk)) {
			if (type === "add" && this._data[store][obj[pk]]) {
				throw new Error(
					`Primary key "${obj[pk]}" already exists in "${store}"`,
				);
			}

			if (Object.hasOwn(this._maxIds, store) && obj[pk] > this._maxIds[store]) {
				this._maxIds[store] = obj[pk];
			}
		} else {
			if (!this.storeInfos[store].autoIncrement) {
				throw new Error(
					`Primary key field "${pk}" is required for non-autoincrementing store "${store}"`,
				);
			}

			if (store === "schedule" && this._maxIds.schedule < this._maxIds.games) {
				this._maxIds.schedule = this._maxIds.games;
			}

			this._maxIds[store] += 1;
			obj[pk] = this._maxIds[store];
		}

		const idParsed =
			this.storeInfos[store].pkType === "number"
				? Number.parseInt(obj[pk])
				: obj[pk];
		this._captureCheckpointRecord(store, idParsed);
		if (store === "players") {
			this._updatePlayerRosterTracking(idParsed as number, obj);
		}
		this._data[store][obj[pk]] = obj;

		this._dirtyRecords[store].add(idParsed);
		this._recordMutation(store, idParsed);

		this._dirty = true;

		this._markDirtyIndexes(store, obj);

		return obj[pk];
	}

	_add(store: Store, obj: any): Promise<number | string> {
		return this._storeObj("add", store, obj);
	}

	_put(store: Store, obj: any): Promise<number | string> {
		return this._storeObj("put", store, obj);
	}

	async _putAll(store: Store, objs: any[]): Promise<void> {
		if (objs.length === 0) {
			return;
		}
		await this._waitForStatus("full");
		for (let i = 0; i < objs.length; i++) {
			this._storeObjSync("put", store, objs[i]);
		}
	}

	async _delete(store: Store, id: number | string) {
		await this._waitForStatus("full");

		// Need to have the correct type here for IndexedDB
		const idParsed =
			this.storeInfos[store].pkType === "number" && typeof id === "string"
				? Number.parseInt(id)
				: id;
		this._captureCheckpointRecord(store, idParsed);

		if (Object.hasOwn(this._data[store], id)) {
			if (store === "players") {
				this._deletePlayerRosterTracking(Number(id));
			}
			delete this._data[store][id];
		}

		this._deletes[store].add(idParsed);
		this._recordMutation(store, idParsed);

		this._dirty = true;

		this._markDirtyIndexes(store);
	}

	async _clear(store: Store) {
		await this._waitForStatus("full");
		if (store === "players") {
			this._playerRosterMeta.clear();
			this._teamRosterVersion.clear();
			this._teamStdCount.clear();
			this._playerRosterVersion += 1;
		}

		for (const id of Object.keys(this._data[store])) {
			// Need to have the correct type here for IndexedDB
			const idParsed =
				this.storeInfos[store].pkType === "number" ? Number.parseInt(id) : id;
			this._captureCheckpointRecord(store, idParsed);
			delete this._data[store][id];

			this._deletes[store].add(idParsed);
			this._recordMutation(store, idParsed);
		}

		this._dirty = true;

		this._markDirtyIndexes(store);
	}
}

export default Cache;
