import { expect, test } from "vitest";
import mergeUILocalGames from "./mergeUILocalGames.ts";
import type { LocalStateUI } from "./types.ts";

type Game = LocalStateUI["games"][number];

const game = (gid: number, homeTid: number, awayTid: number, pts?: number) =>
	({
		gid,
		teams: [
			{ tid: homeTid, ovr: 50, pts },
			{ tid: awayTid, ovr: 50, pts },
		],
	}) as Game;

test("replacing the trade deadline yields the next game in one step", () => {
	const played = game(10, 0, 1, 100);
	const deadline = game(11, -3, -3);
	const next = game(12, 2, 0);

	expect(
		mergeUILocalGames([played, deadline], {
			deleteGids: [11],
			games: [next],
		}),
	).toEqual([played, next]);
});

test("merging updates existing games in place and appends new ones", () => {
	const upcoming = game(10, 0, 1);
	const final = game(10, 0, 1, 99);
	const next = game(11, 0, 2);
	const current = [upcoming];

	expect(mergeUILocalGames(current, { games: [final, next] })).toEqual([
		final,
		next,
	]);
	expect(current).toEqual([upcoming]);
});

test("deleting without replacements only removes", () => {
	expect(
		mergeUILocalGames([game(1, 0, 1), game(2, -3, -3)], { deleteGids: [2] }),
	).toEqual([game(1, 0, 1)]);
});
