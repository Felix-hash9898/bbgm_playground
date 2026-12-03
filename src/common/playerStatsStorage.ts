import { deflateSync, inflateSync, strFromU8, strToU8 } from "fflate";
import type { Player } from "./types.ts";

export const PLAYER_STATS_ARCHIVE_VERSION = 71;

// This marker exists only on physical player rows in IndexedDB.
type StoredHistory = { playerStatsHistoryV1?: Uint8Array };
const compressionMemo = new WeakMap<Player, { json: string; bytes: Uint8Array }>();
const unsupported = Symbol("unsupported player stats history");

// Stats created by the game and existing JSON exports use plain values.
// Keep the original IndexedDB representation for values JSON cannot round-trip.
const encodePlainStats = (history: unknown[]): string | undefined => {
	const seen = new WeakSet<object>();
	try {
		return JSON.stringify(history, function (key, value) {
			const original = this[key];
			if (!Object.is(original, value)) {
				throw unsupported;
			}
			switch (typeof value) {
				case "string":
				case "boolean":
					return value;
				case "number":
					if (Number.isFinite(value) && !Object.is(value, -0)) {
						return value;
					}
					break;
				case "object":
					if (value === null) {
						return value;
					}
					if (seen.has(value)) {
						break;
					}
					if (Array.isArray(value)) {
						if (Object.keys(value).length !== value.length) {
							break;
						}
					} else if (Object.getPrototypeOf(value) !== Object.prototype) {
						break;
					}
					seen.add(value);
					return value;
			}
			throw unsupported;
		});
	} catch (error) {
		if (error !== unsupported) {
			throw error;
		}
	}
};

export const storePlayerStats = (
	player: Player,
	season: number,
): Player & StoredHistory => {
	if (
		Object.hasOwn(player, "playerStatsHistoryV1") ||
		!Array.isArray(player.stats) ||
		player.stats.length < 2
	) {
		return player;
	}

	let split = 0;
	while (split < player.stats.length && player.stats[split]?.season < season) {
		split += 1;
	}
	if (split < 2) {
		return player;
	}

	const json = encodePlainStats(player.stats.slice(0, split));
	if (json === undefined) {
		return player;
	}

	let entry = compressionMemo.get(player);
	if (entry?.json !== json) {
		const bytes = deflateSync(strToU8(json), { level: 1 });
		entry = { json, bytes };
		compressionMemo.set(player, entry);
	}

	// Never modify the full record in the cache or the mutation checkpoint.
	return {
		...player,
		stats: player.stats.slice(split),
		playerStatsHistoryV1: entry.bytes,
	};
};

export const restorePlayerStats = <T>(row: T): T => {
	if (row === undefined || row === null) {
		return row;
	}
	const player = row as T & StoredHistory & Pick<Player, "stats">;
	if (player.playerStatsHistoryV1 instanceof Uint8Array) {
		const archive = JSON.parse(strFromU8(inflateSync(player.playerStatsHistoryV1)));
		if (!Array.isArray(archive)) {
			throw new Error("Invalid player stats history");
		}
		player.stats = [...archive, ...player.stats];
		delete player.playerStatsHistoryV1;
	}
	return row;
};
