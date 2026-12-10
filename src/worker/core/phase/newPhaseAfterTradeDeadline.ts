import { idb } from "../../db/index.ts";
import { replaceRemovedScheduleEntryInUI } from "../../util/recomputeLocalUITeamOvrs.ts";
import type { Conditions, PhaseReturn } from "../../../common/types.ts";

const newPhaseAfterTradeDeadline = async (
	_conditions: Conditions,
	extra?: { tradeDeadlineGid?: number },
): Promise<PhaseReturn> => {
	const tradeDeadlineGid = extra?.tradeDeadlineGid;
	if (tradeDeadlineGid === undefined) {
		return {};
	}

	// The marker removal belongs to the phase checkpoint, so a failed phase
	// change keeps it. The top bar follows only after the change is saved.
	await idb.cache.schedule.delete(tradeDeadlineGid);
	return {
		afterCommit: () => replaceRemovedScheduleEntryInUI(tradeDeadlineGid),
	};
};

export default newPhaseAfterTradeDeadline;
