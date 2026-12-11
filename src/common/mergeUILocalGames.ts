import type { LocalStateUI } from "./types.ts";

type Games = LocalStateUI["games"];

const isPlayed = (game: Games[number]) => game.teams[0].pts !== undefined;

/**
 * Remove some games from the top bar list and merge others into it in a single
 * step. Used when a scheduled event (the trade deadline) is replaced by the
 * next upcoming game, so the top bar never renders an intermediate state with
 * the stale event still shown or with no upcoming game at all.
 *
 * The top bar shows games up to the first one without a score, so the list
 * keeps every played game ahead of unplayed ones. The worker only ever sends
 * its single current upcoming entry (next game, All-Star Game or trade
 * deadline); when it does, any other unplayed entry is stale and is dropped,
 * so it can never hide later results.
 */
const mergeUILocalGames = (
	current: Games,
	{ deleteGids = [], games = [] }: { deleteGids?: number[]; games?: Games },
): Games => {
	let newGames =
		deleteGids.length > 0
			? current.filter((game) => !deleteGids.includes(game.gid))
			: current.slice();

	const upcomingGids = new Set(
		games.filter((game) => !isPlayed(game)).map((game) => game.gid),
	);
	if (upcomingGids.size > 0) {
		newGames = newGames.filter(
			(game) => isPlayed(game) || upcomingGids.has(game.gid),
		);
	}

	for (const game of games) {
		const index = newGames.findIndex((newGame) => newGame.gid === game.gid);
		if (index >= 0) {
			newGames[index] = game;
		} else {
			newGames.push(game);
		}
	}

	return [
		...newGames.filter(isPlayed),
		...newGames.filter((game) => !isPlayed(game)),
	];
};

export default mergeUILocalGames;
