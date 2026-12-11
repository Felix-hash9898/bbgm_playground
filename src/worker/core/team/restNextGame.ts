import { PHASE } from "../../../common/index.ts";
import type { Team } from "../../../common/types.ts";
import { idb } from "../../db/index.ts";
import { g } from "../../util/index.ts";

/**
 * Players the user asked to rest for their team's next game. A request only
 * lives until that game is played (see consumeRestAfterGames), and expires
 * when its season's games are over. Nothing else about the player or the
 * rotation changes: at game time they are simply unavailable, like an
 * injured player, and the normal injury coverage moves their minutes.
 */
export const getActiveRestPids = (
	t: Pick<Team, "restNextGame"> | undefined,
): Set<number> => {
	const rest = t?.restNextGame;
	if (
		!rest ||
		rest.pids.length === 0 ||
		rest.season !== g.get("season") ||
		g.get("phase") > PHASE.PLAYOFFS
	) {
		return new Set();
	}
	return new Set(rest.pids);
};

/**
 * Called inside the game day's save, so a rolled-back day keeps the request
 * and a committed day clears it together with the game it applied to.
 */
export const consumeRestAfterGames = async (tids: Iterable<number>) => {
	const userTids = g.get("userTids");
	for (const tid of new Set(tids)) {
		if (tid < 0 || !userTids.includes(tid)) {
			continue;
		}
		const t = await idb.cache.teams.get(tid);
		if (t?.restNextGame) {
			delete t.restNextGame;
			await idb.cache.teams.put(t);
		}
	}
};
