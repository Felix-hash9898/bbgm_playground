import { idb } from "../db/index.ts";
import type { MinimalPlayerRatings, Player } from "../../common/types.ts";

const advStatsSave = async (
	players: any[],
	playersRaw: Player<MinimalPlayerRatings>[],
	updatedStats: Record<string, number[] | number[][]>,
) => {
	const keys = Object.keys(updatedStats);
	const rawByPid = new Map<number, Player<MinimalPlayerRatings>>();
	for (let i = 0; i < playersRaw.length; i++) {
		const raw = playersRaw[i]!;
		rawByPid.set(raw.pid, raw);
	}
	const toPut: Player<MinimalPlayerRatings>[] = [];
	for (let i = 0; i < players.length; i++) {
		const p = rawByPid.get(players[i].pid);
		if (p) {
			const ps = p.stats.at(-1);
			if (ps) {
				let changed = false;
				for (let k = 0; k < keys.length; k++) {
					const key = keys[k]!;
					const val = updatedStats[key]![i];
					if (!Number.isNaN(val) && !Object.is(ps[key], val)) {
						ps[key] = val;
						changed = true;
					}
				}
				if (changed) {
					toPut.push(p);
				}
			}
		}
	}
	await idb.cache.players.putAll(toPut);
};

export default advStatsSave;
