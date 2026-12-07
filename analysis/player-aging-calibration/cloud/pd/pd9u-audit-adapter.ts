// Copied into the transient CI checkout only.
import developOld from "./growthAuditOld.basketball.ts";
import developPD9U from "./growthAuditPD9U.basketball.ts";
export { setPreDraft } from "./growthAuditPD9U.basketball.ts";

const developSeason: typeof developPD9U = (...args) => {
	if (process.env.GROWTH_AUDIT_OPENING_MODEL === "OLD") {
		return developOld(...args);
	}
	return developPD9U(...args);
};

export default developSeason;
