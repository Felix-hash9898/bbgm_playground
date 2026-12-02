import { draft } from "../../index.ts";
import { PHASE, PLAYER } from "../../../../common/index.ts";
import type { PlayerWithoutKey } from "../../../../common/types.ts";
import { g } from "../../../util/index.ts";

const addDraftProspects = async ({
	players,
	scoutingLevel,
	useOpeningGrowth = false,
}: {
	players: PlayerWithoutKey[];
	scoutingLevel: number;
	useOpeningGrowth?: boolean;
}) => {
	const draftProspectsByDraftYear = Map.groupBy(
		players.filter((p) => p.tid === PLAYER.UNDRAFTED),
		(p) => p.draft.year,
	);

	const seasonOffset = g.get("phase") >= PHASE.RESIGN_PLAYERS ? 1 : 0;
	const requiredYears = [
		g.get("season") + seasonOffset,
		g.get("season") + seasonOffset + 1,
		g.get("season") + seasonOffset + 2,
	];
	for (const year of requiredYears) {
		if (!draftProspectsByDraftYear.has(year)) {
			draftProspectsByDraftYear.set(year, []);
		}
	}

	if (g.get("phase") >= 0) {
		const upcomingDraftYear = g.get("season") + seasonOffset;
		for (const [season, draftClass] of draftProspectsByDraftYear) {
			// Skip a past draft, including the current draft after it has started.
			const phase = g.get("phase");
			if (
				season > upcomingDraftYear ||
				(season === upcomingDraftYear &&
					(phase <= PHASE.DRAFT_LOTTERY || phase >= PHASE.RESIGN_PLAYERS))
			) {
				const extraPlayers = await draft.genPlayersWithoutSaving(
					season,
					scoutingLevel,
					draftClass,
					undefined,
					undefined,
					useOpeningGrowth,
				);
				players.push(...extraPlayers);
			}
		}
	}
};

export default addDraftProspects;
