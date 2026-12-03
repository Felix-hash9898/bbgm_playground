import { unwrap, type IDBPDatabase } from "@dumbmatter/idb";
import { restorePlayerStats, storePlayerStats } from "../../common/playerStatsStorage.ts";
import type { Player } from "../../common/types.ts";
import type { LeagueDB } from "./connectLeague.ts";

type Fields = Record<string, unknown>;
type FieldChanges = {
	set: [string, unknown][];
	remove: string[];
};
type StatsChanges = {
	length: number;
	rows: [number, unknown][];
	fields?: [number, FieldChanges["set"]][];
};
type PlayerChange =
	| { pid: number; reset: true }
	| { pid: number; fields: FieldChanges; stats?: StatsChanges };
export type PlayerDayJournal = { changes: PlayerChange[] };

const keysPool: string[][] = Array.from({ length: 14 }, () => []);
const statsKeysBufL: string[] = [];
const playerKeysBufL: string[] = [];
const playerKeysBufR: string[] = [];

const isDenseStats = (stats: unknown[]) => {
	for (let i = 0; i < stats.length; i++) {
		if (!(i in stats)) {
			return false;
		}
	}
	return true;
};

// Compare the full value, including key order, holes, undefined and signed zero.
// Other structured-clone values stay on the ordinary player write path.
const sameValue = (a: unknown, b: unknown, depth = 0): boolean => {
	if (Object.is(a, b)) {
		return true;
	}
	if (!a || !b || typeof a !== "object" || typeof b !== "object" || depth > 12) {
		return false;
	}
	if (Object.getPrototypeOf(a) !== Object.getPrototypeOf(b)) {
		return false;
	}
	if (Array.isArray(a)) {
		if (!Array.isArray(b) || a.length !== b.length) {
			return false;
		}
		const len = a.length;
		let dense = true;
		for (let i = 0; i < len; i++) {
			const hasA = i in a;
			if (hasA !== (i in b)) {
				return false;
			}
			if (!hasA) {
				dense = false;
			} else if (!sameValue(a[i], b[i], depth + 1)) {
				return false;
			}
		}
		if (dense && Object.keys(a).length === len && Object.keys(b).length === len) {
			return true;
		}
	} else if (Object.getPrototypeOf(a) !== Object.prototype) {
		return false;
	}
	const left = a as Fields;
	const right = b as Fields;
	const keys = keysPool[depth]!;
	let n = 0;
	for (const k in left) {
		if (Object.hasOwn(left, k)) {
			keys[n++] = k;
		}
	}
	let idx = 0;
	for (const k in right) {
		if (Object.hasOwn(right, k)) {
			if (idx >= n || k !== keys[idx] || !sameValue(left[k], right[k], depth + 1)) {
				return false;
			}
			idx += 1;
		}
	}
	return idx === n;
};

// An unchanged row needs no write. Sparse updates retain the original property
// order and can replay on top of older journals that use complete rows.
const diffStatsFields = (before: unknown, after: unknown) => {
	if (
		!before ||
		!after ||
		typeof before !== "object" ||
		typeof after !== "object" ||
		Object.getPrototypeOf(before) !== Object.prototype ||
		Object.getPrototypeOf(after) !== Object.prototype
	) {
		return sameValue(before, after) ? [] : undefined;
	}
	const previous = before as Fields;
	const current = after as Fields;
	let oldLen = 0;
	for (const k in previous) {
		if (Object.hasOwn(previous, k)) {
			statsKeysBufL[oldLen++] = k;
		}
	}
	let newLen = 0;
	const changes: FieldChanges["set"] = [];
	for (const k in current) {
		if (Object.hasOwn(current, k)) {
			if (newLen >= oldLen || k !== statsKeysBufL[newLen]) {
				return undefined;
			}
			newLen += 1;
			if (!sameValue(previous[k], current[k])) {
				changes.push([k, current[k]]);
			}
		}
	}
	if (newLen !== oldLen) {
		return undefined;
	}
	return changes.length * 3 <= newLen ? changes : undefined;
};

export const diffPlayerForJournal = (before: Player, after: Player): PlayerChange | undefined => {
	const previous = before as unknown as Fields;
	const current = after as unknown as Fields;
	if (
		previous.tid !== current.tid ||
		previous.retiredYear !== current.retiredYear ||
		previous.hof !== current.hof ||
		previous.watch !== current.watch ||
		previous.noteBool !== current.noteBool ||
		previous.srID !== current.srID ||
		!sameValue(previous.statsTids, current.statsTids) ||
		!sameValue(previous.draft, current.draft)
	) {
		return {pid: after.pid, reset: true};
	}
	let oldLen = 0;
	for (const k in previous) {
		if (Object.hasOwn(previous, k)) {
			playerKeysBufL[oldLen++] = k;
		}
	}
	let newLen = 0;
	for (const k in current) {
		if (Object.hasOwn(current, k)) {
			playerKeysBufR[newLen++] = k;
		}
	}
	let sameKeyOrder = oldLen === newLen;
	if (sameKeyOrder) {
		for (let i = 0; i < newLen; i++) {
			if (playerKeysBufL[i] !== playerKeysBufR[i]) {
				sameKeyOrder = false;
				break;
			}
		}
	}
	let remove: string[];
	if (sameKeyOrder) {
		remove = [];
	} else {
		const oldKeys = playerKeysBufL.slice(0, oldLen);
		const newKeys = playerKeysBufR.slice(0, newLen);
		remove = oldKeys.filter(key => !Object.hasOwn(current, key));
		const expected = oldKeys.filter(key => Object.hasOwn(current, key)).concat(
			newKeys.filter(key => !Object.hasOwn(previous, key)),
		);
		if (expected.some((key, index) => key !== newKeys[index])) {
			return {pid: after.pid, reset: true};
		}
	}
	const set: FieldChanges["set"] = [];
	let stats: StatsChanges | undefined;
	for (let ki = 0; ki < newLen; ki++) {
		const key = playerKeysBufR[ki]!;
		if (
			key === "stats" &&
			Array.isArray(before.stats) &&
			Array.isArray(after.stats) &&
			isDenseStats(before.stats) &&
			isDenseStats(after.stats)
		) {
			const rows: StatsChanges["rows"] = [];
			const fields: NonNullable<StatsChanges["fields"]> = [];
			for (let i = 0; i < after.stats.length; i++) {
				if (i < before.stats.length && Object.is(before.stats[i], after.stats[i])) {
					continue;
				}
				const changes =
					i < before.stats.length
						? diffStatsFields(before.stats[i], after.stats[i])
						: undefined;
				if (changes === undefined) {
					rows.push([i, after.stats[i]]);
				} else if (changes.length > 0) {
					fields.push([i, changes]);
				}
			}
			if (rows.length > 0 || fields.length > 0 || after.stats.length !== before.stats.length) {
				stats = {
					length: after.stats.length,
					rows,
					fields: fields.length > 0 ? fields : undefined,
				};
			}
		} else if ((!sameKeyOrder && !Object.hasOwn(previous, key)) || !sameValue(previous[key], current[key])) {
			set.push([key, current[key]]);
		}
	}
	if (set.length === 0 && remove.length === 0 && !stats) {
		return undefined;
	}
	return {pid: after.pid, fields: {set, remove}, stats};
};

type PlayerEdit = Exclude<PlayerChange, {reset: true}>;
type Overlay = Map<number, PlayerEdit[]>;
const staged = new WeakMap<IDBPDatabase<LeagueDB>, { overlay: Overlay; days: number }>();

const remember = (overlay: Overlay, journal: PlayerDayJournal) => {
	for (const change of journal.changes) {
		if ("reset" in change) {
			overlay.delete(change.pid);
		} else {
			const edits = overlay.get(change.pid);
			if (edits) {
				edits.push(change);
			} else {
				overlay.set(change.pid, [change]);
			}
		}
	}
};

export const applyPlayerJournal = (player: Player, edits: PlayerEdit[]) => {
	const record = player as unknown as Fields;
	for (const {fields, stats} of edits) {
		for (const key of fields.remove) {
			delete record[key];
		}
		for (const [key, value] of fields.set) {
			Object.defineProperty(record, key, {
				value, writable: true, configurable: true, enumerable: true,
			});
		}
		if (stats) {
			player.stats.length = stats.length;
			for (const [index, value] of stats.rows) {
				player.stats[index] = value;
			}
			for (const [index, changes] of stats.fields ?? []) {
				const row = player.stats[index];
				for (const [key, value] of changes) {
					row[key] = value;
				}
			}
		}
	}
	return player;
};

export const rememberCommittedPlayerJournal = (db: IDBPDatabase<LeagueDB>, journal: PlayerDayJournal) => {
	let state = staged.get(db);
	if (!state) {
		state = { overlay: new Map(), days: 0 };
		staged.set(db, state);
	}
	remember(state.overlay, journal);
	state.days += 1;
};

export const readCommittedPlayer = (db: IDBPDatabase<LeagueDB>, player: Player) => {
	const edits = staged.get(db)?.overlay.get(player.pid);
	const row = restorePlayerStats(player);
	return edits ? applyPlayerJournal(row, structuredClone(edits)) : row;
};

export const hasStagedPlayerJournal = (db: IDBPDatabase<LeagueDB>) =>
	staged.has(db);

export const stagedPlayerJournalDays = (db: IDBPDatabase<LeagueDB>) =>
	staged.get(db)?.days ?? 0;

export const hasPlayerJournal = (db: IDBPDatabase<LeagueDB>) =>
	db.objectStoreNames?.contains("playerDayJournal") === true;

type CompactionKnownEntry = {
	players: Record<number, Player>;
	dirty: Set<number | string>;
	deletes: Set<number | string>;
};

const compactionKnownPlayers = new WeakMap<
	IDBPDatabase<LeagueDB>,
	CompactionKnownEntry | undefined
>();

export const registerCompactionPlayers = (
	db: IDBPDatabase<LeagueDB>,
	entry: CompactionKnownEntry | undefined,
) => {
	compactionKnownPlayers.set(db, entry);
};

// Replay and clear in one transaction. If the browser exits or any write fails
// during consolidation, the original canonical rows and complete log survive.
export const compactPlayerJournal = async (
	db: IDBPDatabase<LeagueDB>,
	season?: number,
) => {
	const knownEntry = compactionKnownPlayers.get(db);
	compactionKnownPlayers.delete(db);
	if (!hasPlayerJournal(db)) {
		return;
	}
	const readSeason = season === undefined && db.objectStoreNames.contains("gameAttributes");
	const stores = ["players", "playerDayJournal"] as ("players" | "playerDayJournal" | "gameAttributes")[];
	if (readSeason) {
		stores.push("gameAttributes");
	}
	let tx: any;
	try {
		tx = (db.transaction as any)(stores, "readwrite", { durability: "relaxed" });
	} catch {
		tx = db.transaction(stores, "readwrite");
	}
	const journalStore = tx.objectStore("playerDayJournal");
	try {
		const journals = await journalStore.getAll();
		if (journals.length > 0) {
			const archiveBefore = readSeason
				? (await tx.objectStore("gameAttributes").get("season"))?.value
				: season;
			const overlay: Overlay = new Map();
			for (const journal of journals) {
				remember(overlay, journal);
			}
			const players = tx.objectStore("players");
			const nativePlayers = unwrap(players) as unknown as IDBObjectStore | undefined;
			const archiveSeason = typeof archiveBefore === "number" ? archiveBefore : undefined;
			if (knownEntry !== undefined) {
				const { players: knownPlayers, dirty, deletes } = knownEntry;
				const fallbackPids: number[] = [];
				for (const pid of overlay.keys()) {
					const known =
						!dirty.has(pid) && !deletes.has(pid)
							? knownPlayers[pid]
							: undefined;
					if (known !== undefined) {
						const nextRow =
							archiveSeason !== undefined ? storePlayerStats(known, archiveSeason) : known;
						if (nativePlayers) {
							nativePlayers.put(nextRow);
						} else {
							void players.put(nextRow).catch(() => {});
						}
					} else {
						fallbackPids.push(pid);
					}
				}
				if (fallbackPids.length > 0) {
					await Promise.all(
						fallbackPids.map(async (pid) => {
							const row = await players.get(pid);
							if (!row) {
								throw new Error(`Missing base player ${pid} while recovering day journal`);
							}
							const player = applyPlayerJournal(restorePlayerStats(row), overlay.get(pid)!);
							await players.put(
								archiveSeason !== undefined ? storePlayerStats(player, archiveSeason) : player,
							);
						}),
					);
				}
			} else if (overlay.size >= 100) {
				const allRows = await players.getAll();
				let applied = 0;
				for (let i = 0; i < allRows.length; i++) {
					const row = allRows[i]!;
					const edits = overlay.get(row.pid);
					if (edits === undefined) {
						continue;
					}
					applied += 1;
					const player = applyPlayerJournal(restorePlayerStats(row), edits);
					const nextRow =
						archiveSeason !== undefined ? storePlayerStats(player, archiveSeason) : player;
					if (nativePlayers) {
						nativePlayers.put(nextRow);
					} else {
						void players.put(nextRow).catch(() => {});
					}
				}
				if (applied !== overlay.size) {
					const present = new Set(allRows.map((row: Player) => row.pid));
					for (const pid of overlay.keys()) {
						if (!present.has(pid)) {
							throw new Error(`Missing base player ${pid} while recovering day journal`);
						}
					}
				}
			} else {
				// Queue reads together before processing their results.
				await Promise.all([...overlay].map(async ([pid, edits]) => {
					const row = await players.get(pid);
					if (!row) {
						throw new Error(`Missing base player ${pid} while recovering day journal`);
					}
					const player = applyPlayerJournal(restorePlayerStats(row), edits);
					await players.put(archiveSeason !== undefined ? storePlayerStats(player, archiveSeason) : player);
				}));
			}
			await journalStore.clear();
		}
		await tx.done;
		staged.delete(db);
	} catch (error) {
		try {
			tx.abort();
		} catch {}
		await tx.done.catch(() => {});
		throw error;
	}
};
