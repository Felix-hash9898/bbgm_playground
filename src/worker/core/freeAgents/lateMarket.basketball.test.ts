import { expect, test } from "vitest";
import { DEFAULT_LEVEL } from "../../../common/budgetLevels.ts";
import { PHASE, PLAYER } from "../../../common/index.ts";
import { resetCache, resetG } from "../../../test/helpers.ts";
import { g } from "../../util/index.ts";
import { captureSigningContext } from "../capturedContext.ts";
import { getMaxContractForPlayerAndTerm } from "../contracts/contractLimits.ts";
import { player } from "../index.ts";
import { hasLateIncumbentRights, lateAskCut } from "./lateMarket.ts";

test("the late incumbent exception preserves the ordinary salary tier and checks the previous team, health, and window", async () => {
	resetG();
	await resetCache();
	const season = g.get("season");
	g.setWithoutSavingToDB("phase", PHASE.FREE_AGENCY);
	g.setWithoutSavingToDB("daysLeft", 7);
	g.setWithoutSavingToDB("salaryCapType", "soft");
	const incumbent = {
		...player.generate(PLAYER.FREE_AGENT, 34, season - 10, true, DEFAULT_LEVEL),
		pid: 1,
	};
	incumbent.priorContractTid = 1;
	incumbent.yearsFreeAgent = 0;
	incumbent.numDaysFreeAgent = 24;
	incumbent.contract.amount = 24000;
	incumbent.stats = [{ season, tid: 1, playoffs: false, min: 1200 }];

	const outside = captureSigningContext();
	expect(getMaxContractForPlayerAndTerm(incumbent, 1, 2)).toBe(
		getMaxContractForPlayerAndTerm(incumbent, 2, 2),
	);
	expect(hasLateIncumbentRights(incumbent, 1, outside)).toBe(true);
	expect(hasLateIncumbentRights(incumbent, 2, outside)).toBe(false);
	expect(lateAskCut(incumbent)).toBe(1200);

	g.setWithoutSavingToDB("daysLeft", 9);
	expect(hasLateIncumbentRights(incumbent, 1, outside)).toBe(false);
	expect(lateAskCut(incumbent)).toBe(0);
	g.setWithoutSavingToDB("daysLeft", 7);
	incumbent.injury.gamesRemaining = 1;
	expect(hasLateIncumbentRights(incumbent, 1, outside)).toBe(false);
	expect(lateAskCut(incumbent)).toBe(0);
	incumbent.injury.gamesRemaining = 0;
	g.setWithoutSavingToDB("phase", PHASE.REGULAR_SEASON);
	g.setWithoutSavingToDB("season", season + 1);
	expect(hasLateIncumbentRights(incumbent, 1, captureSigningContext())).toBe(
		false,
	);
	expect(lateAskCut(incumbent)).toBe(480);
});
