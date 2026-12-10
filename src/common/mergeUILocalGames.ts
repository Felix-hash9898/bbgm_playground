import type { LocalStateUI } from "./types.ts";

type Games = LocalStateUI["games"];

/**
 * Remove some games from the top bar list and merge others into it in a single
 * step. Used when a scheduled event (the trade deadline) is replaced by the
 * next upcoming game, so the top bar never renders an intermediate state with
 * the stale event still shown or with no upcoming game at all.
 */
const mergeUILocalGames = (
	current: Games,
	{ deleteGids = [], games = [] }: { deleteGids?: number[]; games?: Games },
): Games => {
	const newGames =
		deleteGids.length > 0
			? current.filter((game) => !deleteGids.includes(game.gid))
			: current.slice();

	for (const game of games) {
		const index = newGames.findIndex((newGame) => newGame.gid === game.gid);
		if (index >= 0) {
			newGames[index] = game;
		} else {
			newGames.push(game);
		}
	}

	return newGames;
};

export default mergeUILocalGames;
