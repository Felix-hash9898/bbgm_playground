import type { LocalStateUI } from "../../common/types.ts";
import { getUpcoming } from "../views/schedule.ts";
import addUILocalGameTeamBranding from "./addUILocalGameTeamBranding.ts";
import g from "./g.ts";
import toUI from "./toUI.ts";

export const getOneUpcomingGame = async (): Promise<
	LocalStateUI["games"][number] | undefined
> => {
	const game = (
		await getUpcoming({
			tid: g.get("userTid"),
			onlyOneGame: true,
		})
	)[0];
	if (game) {
		const games = await addUILocalGameTeamBranding([
			{
				finals: game.finals,
				gid: game.gid,
				teams: [
					{
						ovr: game.teams[0].ovr,
						tid: game.teams[0].tid,
						playoffs: game.teams[0].playoffs,
					},
					{
						ovr: game.teams[1].ovr,
						tid: game.teams[1].tid,
						playoffs: game.teams[1].playoffs,
					},
				],
			},
		]);
		return games[0];
	}
};

/**
 * The trade deadline is shown in the top bar as the user's upcoming "game".
 * Once it has been removed from the schedule, swap it for the next upcoming
 * game in one UI update, so the top bar neither keeps showing a deadline that
 * already passed nor is left without an upcoming game.
 */
export const replaceRemovedScheduleEntryInUI = async (removedGid: number) => {
	const upcomingGame = await getOneUpcomingGame();
	await toUI("replaceGames", [
		[removedGid],
		upcomingGame ? [upcomingGame] : [],
	]);
};

const recomputeLocalUITeamOvrs = async () => {
	// Only need to recompute ovrs for the user's upcoming game, no other ones are shown in UI
	const upcomingGame = await getOneUpcomingGame();
	if (upcomingGame) {
		await toUI("mergeGames", [[upcomingGame]]);
	}
};

export default recomputeLocalUITeamOvrs;
