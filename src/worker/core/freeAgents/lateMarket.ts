import { isSport, PHASE, PLAYER } from "../../../common/index.ts";
import type { Player, PlayerContract, Team } from "../../../common/types.ts";
import type { CapturedSigningContext } from "../capturedContext.ts";
import {
	getContractException,
	getMaxContractForPlayerAndTerm,
	getPriorContractTid,
	hasDesignatedVeteranContractRights,
} from "../contracts/contractLimits.ts";
import {
	getContractCapHit,
	getMinContractForPlayer,
	withContractCapHitForPlayer,
} from "../contracts/contractMinimum.ts";
import {
	getEffectiveOfferAmount,
	getRealAmountForEffectiveOffer,
} from "../contracts/contractOption.ts";
import {
	getBasketballContractForMechanism,
	getContractExpirationForYears,
	getContractYearsFromExpiration,
} from "../contracts/contractTerm.ts";
import { isStandardContract } from "../contracts/contractTwoWay.ts";
import getLuxuryTaxAmount from "../finances/getLuxuryTaxAmount.ts";
import moodInfo from "../player/moodInfo.ts";
import { g, local } from "../../util/index.ts";
import { team } from "../index.ts";

type Context = CapturedSigningContext;
type Execute = (
	p: Player,
	tid: number,
	marker: undefined,
	contract: PlayerContract,
	lateBid: true,
) => Promise<Player>;
type Board = { club: Team; payroll: number; roster: Player[] };

const priorMinutes = (p: Player, year: number) =>
	p.stats
		.filter((s) => !s.playoffs && s.season === year)
		.reduce((sum, s) => sum + s.min, 0);

function consider(p: Player, context: Context) {
	return (
		p.tid === PLAYER.FREE_AGENT &&
		p.yearsFreeAgent === 0 &&
		p.injury.gamesRemaining === 0 &&
		priorMinutes(p, context.season) >= 500 &&
		p.numDaysFreeAgent >= 23 &&
		p.draft.year < context.season
	);
}

function latestTeamMinutes(p: Player, tid: number, year: number) {
	return p.stats
		.filter((s) => !s.playoffs && s.season === year && s.tid === tid)
		.reduce((sum, s) => sum + s.min, 0);
}

// We grant an ordinary incumbent exception for the pilot transaction only, never a
// designated-veteran salary tier. One recent season allows a traded incumbent to bid.
function ordinaryRights(p: Player, tid: number, context: Context) {
	return (
		context.salaryCapType === "soft" &&
		context.phase === PHASE.FREE_AGENCY &&
		consider(p, context) &&
		getPriorContractTid(p) === tid &&
		latestTeamMinutes(p, tid, context.season) >= 500
	);
}

/** One rule for AI and user teams: a proven incumbent may re-sign its own player over the cap in the last week. */
export const hasLateIncumbentRights = (
	p: Player,
	tid: number,
	context: CapturedSigningContext,
) =>
	isSport("basketball") &&
	g.get("daysLeft") <= 8 &&
	ordinaryRights(p, tid, context);

/**
 * A healthy regular of the last season who is still unsigned in the closing week of free agency, or once games have
 * started, lowers the market price everybody sees. The player minimum and the ordinary clamps still apply afterwards.
 */
export function lateAskCut(p: Player) {
	if (
		!isSport("basketball") ||
		p.tid !== PLAYER.FREE_AGENT ||
		p.yearsFreeAgent > 0 ||
		p.numDaysFreeAgent < 23 ||
		p.injury.gamesRemaining > 0
	) {
		return 0;
	}
	const phase = g.get("phase");
	const offseason = phase === PHASE.FREE_AGENCY;
	const inSeason =
		phase === PHASE.REGULAR_SEASON || phase === PHASE.AFTER_TRADE_DEADLINE;
	if (!inSeason && !(offseason && g.get("daysLeft") <= 8)) {
		return 0;
	}
	const last = offseason ? g.get("season") : g.get("season") - 1;
	const minutes = p.stats.reduce(
		(sum, s) => sum + (!s.playoffs && s.season === last ? s.min : 0),
		0,
	);
	return minutes >= 1000 ? (offseason ? 0.05 : 0.02) * p.contract.amount : 0;
}

async function quote(p: Player, board: Board, context: Context) {
	const { club, payroll, roster } = board;
	const tid = club.tid;
	const nativeRights = hasDesignatedVeteranContractRights(p, tid);
	const legalRights = ordinaryRights(p, tid, context) || nativeRights;
	const bench = roster
		.filter(
			(q) => q.injury.gamesRemaining <= 14 && isStandardContract(q.contract),
		)
		.sort((a, b) => b.valueNoPot - a.valueNoPot);
	const starterFloor = bench[4]?.valueNoPot ?? 40;
	const rotationFloor = bench[7]?.valueNoPot ?? 40;
	const upgrade = p.valueNoPot - rotationFloor;
	if (
		upgrade <= 0 ||
		p.valueNoPot < starterFloor - (club.strategy === "contending" ? 2 : 0)
	) {
		return;
	}
	// Use the regular salary tier and quote logic. The incumbent exception below only
	// changes the accounting test. A rescue quote cannot acquire a new five-year maximum.
	const ordinary = getBasketballContractForMechanism(p, "capSpace", {
		context,
		teamTid: tid,
	});
	if (!ordinary) {
		return;
	}
	const years = getContractYearsFromExpiration({
		expiration: ordinary.exp,
		context,
	});
	// A non-incumbent pilot may bid for a two-year deal only with genuine cap room.
	// Limit the reduction to 10% of the current (already decayed) annual ask.
	const maxByCap = context.salaryCap - payroll;
	const offeredYears = 2;
	const floored = Math.ceil((ordinary.amount * 0.9) / 10) * 10;
	const capOffer =
		!legalRights &&
		years >= offeredYears &&
		context.minContractLength <= offeredYears &&
		maxByCap >= floored &&
		maxByCap < ordinary.amount;
	const reducedOffer = capOffer
		? withContractCapHitForPlayer(p, {
				amount: Math.floor(maxByCap / 10) * 10,
				exp: getContractExpirationForYears({ years: offeredYears, context }),
			})
		: ordinary;
	const first =
		payroll + getContractCapHit(ordinary) <= context.salaryCap
			? ordinary
			: reducedOffer;
	const reserve = capOffer ? floored : p.contract.amount;

	async function evaluate(contract: PlayerContract) {
		const term = getContractYearsFromExpiration({
			expiration: contract.exp,
			context,
		});
		const exception = getContractException({
			birdException:
				legalRights &&
				payroll + getContractCapHit(contract) > context.salaryCap,
			contract,
			p,
			payroll,
			team: club,
		}).type;
		if (
			(exception !== "bird" && exception !== "capSpace") ||
			contract.amount < getMinContractForPlayer(p) ||
			contract.amount >
				getMaxContractForPlayerAndTerm(p, tid, term, contract.option)
		) {
			return;
		}
		const mood = await moodInfo(p, tid, {
			contractAmount: reserve,
			contractYears: term,
		});
		// Carry the player-specific mood price through the actual option conversion.
		const effective = getEffectiveOfferAmount(contract.amount, contract.option);
		const after = payroll + getContractCapHit(contract);
		const incrementalTax =
			getLuxuryTaxAmount(after) - getLuxuryTaxAmount(payroll);
		const payrollBurden =
			(getContractCapHit(contract) + 0.25 * incrementalTax) / context.salaryCap;
		const willingness = Math.min(
			0.52,
			0.12 +
				0.012 * upgrade +
				(club.strategy === "contending" ? 0.06 : 0) -
				0.015 * Math.max(0, term - 2) -
				0.008 * Math.max(0, context.season - p.born.year - 32),
		);
		if (
			mood.willing &&
			effective + 1 >= mood.contractAmount &&
			payrollBurden <= willingness
		) {
			return { tid, contract, mood: mood.probWilling, term };
		}
	}
	const chosen = await evaluate(first);
	if (
		chosen ||
		!legalRights ||
		years <= 2 ||
		context.minContractLength > 2 ||
		g.get("daysLeft") > 4
	) {
		return chosen;
	}
	const { willing, contractAmount } = await moodInfo(p, tid, {
		contractAmount: reserve,
		contractYears: 2,
	});
	if (!willing) {
		return;
	}
	let option = ordinary.option;
	let amount = getRealAmountForEffectiveOffer(contractAmount, option);
	const maxAmount = getMaxContractForPlayerAndTerm(p, tid, 2, option);
	if (amount > maxAmount) {
		option = undefined;
		amount = Math.min(
			contractAmount,
			getMaxContractForPlayerAndTerm(p, tid, 2),
		);
	}
	return evaluate(
		withContractCapHitForPlayer(p, {
			amount,
			option,
			exp: getContractExpirationForYears({ years: 2, context }),
		}),
	);
}

export async function clearLateMarket(context: Context, execute: Execute) {
	if (
		!isSport("basketball") ||
		context.salaryCapType !== "soft" ||
		context.phase !== PHASE.FREE_AGENCY ||
		context.forceHistoricalRosters ||
		g.get("challengeNoFreeAgents") ||
		g.get("daysLeft") > 8
	) {
		return;
	}
	const candidates = (
		await context.cache.players.indexGetAll("playersByTid", PLAYER.FREE_AGENT)
	)
		.filter((p) => consider(p, context))
		.sort((a, b) => b.valueNoPot - a.valueNoPot || a.pid - b.pid);
	const clubs = (await context.cache.teams.getAll()).filter(
		(t) =>
			!t.disabled &&
			(!context.userTids.includes(t.tid) ||
				local.autoPlayUntil ||
				context.spectator),
	);
	const occupied = new Set<number>();
	for (const p of candidates) {
		const bids = [];
		for (const club of clubs) {
			if (occupied.has(club.tid)) {
				continue;
			}
			const payroll = await team.getPayroll(club.tid, undefined, context.cache);
			const roster = await context.cache.players.indexGetAll(
				"playersByTid",
				club.tid,
			);
			const offer = await quote(p, { club, payroll, roster }, context);
			if (offer) {
				bids.push(offer);
			}
		}
		// Observe actual offers first, then rank by salary and willingness to join the club.
		const best = bids.sort(
			(a, b) =>
				b.contract.amount - a.contract.amount ||
				b.mood - a.mood ||
				b.term - a.term ||
				a.tid - b.tid,
		)[0];
		if (!best) {
			continue;
		}
		await execute(p, best.tid, undefined, best.contract, true);
		occupied.add(best.tid);
	}
}
