import { g, helpers, random } from "../../util/index.ts";
import { PHASE, STARTING_NUM_TIMEOUTS } from "../../../common/index.ts";
import jumpBallWinnerStartsThisPeriodWithPossession from "./jumpBallWinnerStartsThisPeriodWithPossession.ts";
import getInjuryRate, { getInjuryOverloadFactor } from "./getInjuryRate.ts";
import {
	DYNAMIC_MINUTES_CONFIG,
	getPlanAwareCourtTimer,
} from "./dynamicMinutes.ts";
import type {
	GameAttributesLeague,
	PlayerInjury,
	TeamNum,
} from "../../../common/types.ts";
import GameSimBase from "../GameSim/GameSimBase.ts";
import type { BasketballOffense } from "../../../common/types.basketball.ts";
import { maxBy } from "../../../common/utils.ts";
import {
	type BlockType,
	type FgaType,
	type FgMakeType,
	type FgMissType,
} from "./PlayByPlayLogger.ts";
import getWinner from "../../../common/getWinner.ts";
import { formatClock } from "../../../common/formatClock.ts";
import PlayByPlayLogger from "./PlayByPlayLogger.ts";
import {
	fillUsageWeightsInto,
	getShotPriorityContext,
	isNeutralUsageBias,
	SHOT_PRIORITY_SHARE_EPSILON,
	type ShotPriorityContext,
	type ShotPriorityPlayerContext,
} from "./shotPriority.ts";

const SHOT_CLOCK = 24;
// const NUM_TIMEOUTS_MAX_FINAL_PERIOD = 4;
// const NUM_TIMEOUTS_MAX_FINAL_PERIOD_LAST_3_MIN = 2;
const NUM_TIMEOUTS_OVERTIME = 2;

const TIMEOUTS_STOP_CLOCK = 2; // [minutes]

const TIP_IN_ONLY_LIMIT = 0.2; // [seconds] - only tip-ins from an inbound with less than this much time
const IN_GAME_INJURY_SHARE = 0.35;

// Baseline turnover environment calibrated against 2022-2025 real-team results.
export const TEAM_TOV_BASE_COEFFICIENT = 0.114;
// Conditional steal share is calibrated separately because steals are a subset of TOV.
export const TEAM_STEAL_CONDITIONAL_COEFFICIENT = 0.48;

// These are marginal make-probability point costs on only the incrementally
// displaced share, not percentage multipliers on every attempt.
export const USAGE_MARGINAL_MAKE_PENALTY_2P = 0.04;
export const USAGE_MARGINAL_MAKE_PENALTY_3P = 0.03;
// Preserve the prior absolute overload-TOV mass after lowering the baseline
// TOV environment: .114 * 1.23 is approximately the prior .14 product.
export const USAGE_TEAM_TOV_COEFFICIENT = 1.23;
// Fraction of modeled extra ordinary TOV mass assigned by finish displacement.
export const USAGE_EXTRA_TOV_FINISH_SHARE = 0.75;

type ShotType =
	| "atRim"
	| "ft"
	| "lowPost"
	| "midRange"
	| "threePointer"
	| "tipIn"
	| "putBack";
type Stat =
	| "ast"
	| "ba"
	| "benchTime"
	| "blk"
	| "courtTime"
	| "drb"
	| "energy"
	| "fg"
	| "fgAtRim"
	| "fgLowPost"
	| "fgMidRange"
	| "fga"
	| "fgaAtRim"
	| "fgaLowPost"
	| "fgaMidRange"
	| "ft"
	| "fta"
	| "offPossOn"
	| "defPossOn"
	| "gp"
	| "gs"
	| "min"
	| "orb"
	| "pf"
	| "pts"
	| "stl"
	| "tov"
	| "tp"
	| "tpa"
	| "sAtt"
	| "sPts";
type CompositeRating =
	| "blocking"
	| "defensiveRebounding"
	| "fouling"
	| "offensiveRebounding"
	| "passing"
	| "rebounding"
	| "stealing"
	| "turnovers"
	| "usage"
	| "jumpBall";
type PlayerGameSim = {
	id: number;
	name: string;
	age: number;
	pos: string;
	valueNoPot: number;
	stat: any;
	compositeRating: any;
	skills: string[];
	injured: boolean;
	newInjury: boolean;
	injury: PlayerInjury & {
		playingThrough: boolean;
	};
	ptModifier: number;
	targetMinutes?: number;
	plannedMinutes: number;
	usageBias: number;
	basketballOffense?: BasketballOffense;
	basketballFinishing?: { atRim: number; lowPost: number };
	pendingPostGameInjury?: boolean;
	newInjuryMode?: "inGame" | "postGame";
	_onCourt?: boolean;
	_wasOnCourt?: boolean;
	_ovr?: number;
	_zeroTargetLocked?: boolean;
	_positiveTargetAppeared?: boolean;
	_positiveTargetCompletedStint?: boolean;
};
type TeamGameSim = {
	id: number;
	pace: number; // mean number of possessions the team likes to have in a game
	stat: any;
	compositeRating: any;
	player: PlayerGameSim[];
	synergy: {
		def: number;
		off: number;
		reb: number;
	};
};

type DynamicMinutesState = {
	abandonedPlan: boolean;
	zeroTargetOpeningStarters: Set<number>;
	zeroTargetLocked: Set<number>;
	positiveTargetAppeared: Set<number>;
	positiveTargetCompletedStint: Set<number>;
};

type PlanAwareCourtTimerState = {
	onCourt: boolean;
	lastElapsed: number;
};

type PossessionOutcome =
	| "tov"
	| "stl"
	| "endOfPeriod"
	| "nonShootingFoul"
	| "drb"
	| "orb"
	| "fg"
	| "ft"
	| "timeout"
	| "outOfBoundsDefense"
	| "outOfBoundsOffense";

type ClockFactor = ReturnType<GameSim["getClockFactor"]>;

const teamNums: [TeamNum, TeamNum] = [0, 1];

export const possessionContinues = (outcome: PossessionOutcome | undefined) =>
	outcome === "orb" ||
	outcome === "nonShootingFoul" ||
	outcome === "timeout" ||
	outcome === "outOfBoundsDefense";

// Return the indexes of the elements in ovrs, sorted from smallest to largest.
// So [50, 70, 10, 20, 60] => [2, 3, 0, 4, 1]
// The set is to handle ties.
// The descending sort and reverse is so ties are handled with the later entry in ovrs getting the lower index, like:
// [0, 0, 0, 0, 0] => [4, 3, 2, 1, 0]
// Fill out[0..n-1] with indexes of ovrs[0..n-1] sorted from smallest to largest,
// preserving exact legacy getSortedIndexes tie semantics without allocations.
const fillSortedIndexes = (
	ovrs: number[],
	n: number,
	descBuf: number[],
	out: number[],
) => {
	for (let i = 0; i < n; i++) {
		const v = ovrs[i]!;
		let j = i;
		while (j > 0 && descBuf[j - 1]! < v) {
			descBuf[j] = descBuf[j - 1]!;
			j -= 1;
		}
		descBuf[j] = v;
	}

	let usedMask = 0;
	for (let k = 0; k < n; k++) {
		const ovr = descBuf[k]!;
		let index = 0;
		while (index < n && ovrs[index] !== ovr) {
			index += 1;
		}
		while (usedMask & (1 << index)) {
			index += 1;
		}
		usedMask |= 1 << index;
		out[n - 1 - k] = index;
	}
};

export const getSortedIndexes = (ovrs: number[]) => {
	const n = ovrs.length;
	if (n <= 30) {
		const desc = new Array<number>(n);
		const out = new Array<number>(n);
		fillSortedIndexes(ovrs, n, desc, out);
		return out;
	}

	const ovrsSortedDesc = [...ovrs].sort((a, b) => b - a);
	const usedIndexes = new Set();
	const sortedIndexes = ovrsSortedDesc
		.map((ovr) => {
			let index = ovrs.indexOf(ovr);
			while (usedIndexes.has(index)) {
				index += 1;
			}
			usedIndexes.add(index);
			return index;
		})
		.reverse();

	return sortedIndexes;
};

// Use if denominator of prob might be 0
const boundProb = (prob: number) => helpers.bound(prob, 0.001, 0.999);

export const applyUsageMarginalShotQuality = ({
	probAndOne,
	probMake,
	probMissAndFoul,
	incrementalFraction,
	penalty,
}: {
	probAndOne: number;
	probMake: number;
	probMissAndFoul: number;
	incrementalFraction: number;
	penalty: number;
}) => {
	if (
		!Number.isFinite(incrementalFraction) ||
		incrementalFraction <= SHOT_PRIORITY_SHARE_EPSILON ||
		!Number.isFinite(penalty) ||
		penalty <= 0
	) {
		return { probAndOne, probMake, probMissAndFoul };
	}

	const make = helpers.bound(probMake, 0, 1);
	const andOne = helpers.bound(probAndOne, 0, 1);
	const missAndFoul = helpers.bound(probMissAndFoul, 0, 1);
	const incremental = helpers.bound(incrementalFraction, 0, 1);
	const andOneMass = make * andOne;
	const missFoulMass = (1 - make) * missAndFoul;
	const adjustedMake = helpers.bound(
		make - incremental * penalty,
		andOneMass,
		1 - missFoulMass,
	);

	return {
		probMake: adjustedMake,
		probAndOne: adjustedMake > 0 ? andOneMass / adjustedMake : 0,
		probMissAndFoul: adjustedMake < 1 ? missFoulMass / (1 - adjustedMake) : 0,
	};
};

class GameSim extends GameSimBase {
	team: [TeamGameSim, TeamGameSim];

	playersOnCourt: [PlayerGameSim[], PlayerGameSim[]];

	private substitutionOrders = new Map<
		TeamNum,
		{
			roster: PlayerGameSim[];
			ids: number[];
			minutes: number[];
			values: number[];
			sorted: PlayerGameSim[];
		}
	>();

	// Only ordering inputs are cached. Injuries, energy, fouls, and controller
	// state remain live; edits/replacements of the roster or plan invalidate it.
	private getSubstitutionOrder(t: TeamNum) {
		const roster = this.team[t].player;
		const previous = this.substitutionOrders.get(t);
		if (
			previous &&
			previous.roster.length === roster.length &&
			roster.every(
				(p, i) =>
					p === previous.roster[i] &&
					p.id === previous.ids[i] &&
					p.plannedMinutes === previous.minutes[i] &&
					p.valueNoPot === previous.values[i],
			)
		) {
			return previous.sorted;
		}
		const sorted = [...roster].sort(
			(a, b) =>
				b.plannedMinutes - a.plannedMinutes ||
				b.valueNoPot - a.valueNoPot ||
				a.id - b.id,
		);
		this.substitutionOrders.set(t, {
			roster: [...roster],
			ids: roster.map((p) => p.id),
			minutes: roster.map((p) => p.plannedMinutes),
			values: roster.map((p) => p.valueNoPot),
			sorted,
		});
		return sorted;
	}

	t: number;

	numPeriods: number;

	foulsThisQuarter: [number, number];

	foulsLastTwoMinutes: [number, number];

	paceFactor: number;

	synergyFactor: number;

	lastScoringPlay: {
		team: TeamNum;
		player: PlayerGameSim;
		type: ShotType;
		time: number;
	}[];

	clutchPlays: {
		text: string;
		showNotification: boolean;
		pids: [number];
		tids: [number];
	}[];

	o: TeamNum;

	d: TeamNum;

	playByPlay: PlayByPlayLogger;

	elam: boolean;

	elamActive: boolean;

	elamDone: boolean;

	elamTarget: number;

	fatigueFactor: number;

	numPlayersOnCourt: number;

	gender: GameAttributesLeague["gender"];

	timeouts: [number, number] = [STARTING_NUM_TIMEOUTS!, STARTING_NUM_TIMEOUTS!];

	isClockRunning = true;

	// Individual possession state
	prevPossessionOutcome: PossessionOutcome | undefined;
	possessionLength = 0;
	lastOrbPlayer: PlayerGameSim | undefined;

	// Cached per-game league attributes and scratch buffers (with ?? g.get fallback for Object.create tests)
	private _pbpActive?: boolean;
	private _quarterLength?: number;
	private _foulsNeededToFoulOut?: number;
	private _foulsUntilBonus?: [number, number, number];
	private _pace?: number;
	private _foulRateFactor?: number;
	private _turnoverFactor?: number;
	private _stealFactor?: number;
	private _threePointTendencyFactor?: number;
	private _threePointers?: boolean;
	private _threePointAccuracyFactor?: number;
	private _twoPointAccuracyFactor?: number;
	private _blockFactor?: number;
	private _assistFactor?: number;
	private _ftAccuracyFactor?: number;
	private _orbFactor?: number;
	private _elamOvertime?: boolean;
	private _elamMinutes?: number;
	private _elamPoints?: number;
	private _fastInit?: boolean;

	private _weightBuf: number[] = [];
	private _fatigueBuf: number[] = [];
	private _ovrBuf: number[] = [];
	private _sortedIdxBuf: number[] = [];
	private _sortedDescBuf: number[] = [];
	private _lastDiff: [number, number] = [Number.NaN, Number.NaN];
	private _lastPerfFactor: [number, number] = [1, 1];
	private _subOrderRoster: [PlayerGameSim[] | undefined, PlayerGameSim[] | undefined] = [
		undefined,
		undefined,
	];
	private _subOrderSorted: [PlayerGameSim[] | undefined, PlayerGameSim[] | undefined] = [
		undefined,
		undefined,
	];

	dynamicMinutesState: [DynamicMinutesState, DynamicMinutesState] = [0, 1].map(
		() => ({
			abandonedPlan: false,
			zeroTargetOpeningStarters: new Set(),
			zeroTargetLocked: new Set(),
			positiveTargetAppeared: new Set(),
			positiveTargetCompletedStint: new Set(),
		}),
	) as [DynamicMinutesState, DynamicMinutesState];

	planAwareCourtTimerState: [
		Map<number, PlanAwareCourtTimerState>,
		Map<number, PlanAwareCourtTimerState>,
	] = [new Map(), new Map()];

	/**
	 * Initialize the two teams that are playing this game.
	 *
	 * When an instance of this class is created, information about the two teams is passed to GameSim. Then GameSim.run will actually simulate a game and return the results (i.e. stats) of the simulation. Also see core.game where the inputs to this function are generated.
	 */
	constructor({
		gid,
		day,
		teams,
		doPlayByPlay,
		homeCourtFactor,
		allStarGame,
		baseInjuryRate,
		neutralSite,
	}: {
		gid: number;
		day?: number;
		teams: [TeamGameSim, TeamGameSim];
		doPlayByPlay: boolean;
		homeCourtFactor: number;
		allStarGame: boolean;
		baseInjuryRate: number;
		neutralSite: boolean;
	}) {
		super({
			gid,
			day,
			allStarGame,
			baseInjuryRate,
			neutralSite,
		});
		this.playByPlay = new PlayByPlayLogger(doPlayByPlay);
		this._pbpActive = this.playByPlay.active;
		this._quarterLength = g.get("quarterLength");
		this._foulsNeededToFoulOut = g.get("foulsNeededToFoulOut");
		this._foulsUntilBonus = g.get("foulsUntilBonus");
		this._pace = g.get("pace");
		this._foulRateFactor = g.get("foulRateFactor");
		this._turnoverFactor = g.get("turnoverFactor");
		this._stealFactor = g.get("stealFactor");
		this._threePointTendencyFactor = g.get("threePointTendencyFactor");
		this._threePointers = g.get("threePointers");
		this._threePointAccuracyFactor = g.get("threePointAccuracyFactor");
		this._twoPointAccuracyFactor = g.get("twoPointAccuracyFactor");
		this._blockFactor = g.get("blockFactor");
		this._assistFactor = g.get("assistFactor");
		this._ftAccuracyFactor = g.get("ftAccuracyFactor");
		this._orbFactor = g.get("orbFactor");
		this._elamOvertime = g.get("elamOvertime");
		this._elamMinutes = g.get("elamMinutes");
		this._elamPoints = g.get("elamPoints");
		this._fastInit = true;

		this.team = teams; // If a team plays twice in a day, this needs to be a deep copy
		this.t = this._quarterLength * 60; // Game clock, in seconds
		this.numPeriods = g.get("numPeriods");
		this.gender = g.get("gender");

		// Starting lineups, which will be reset by updatePlayersOnCourt. This must be done because of injured players in the top 5.
		this.numPlayersOnCourt = g.get("numPlayersOnCourt");
		this.playersOnCourt = [
			this.team[0].player.slice(0, this.numPlayersOnCourt),
			this.team[1].player.slice(0, this.numPlayersOnCourt),
		];
		for (const t of teamNums) {
			const roster = this.team[t].player;
			for (let i = 0; i < roster.length; i++) {
				roster[i]!._onCourt = i < this.numPlayersOnCourt;
			}
		}

		this.updatePlayersOnCourt({
			recordStarters: true,
		});
		this.updateSynergy();

		this.paceFactor = this._pace / 100;
		this.paceFactor +=
			0.025 * helpers.bound((this.paceFactor - 1) / 0.2, -1, 1);

		// Sanity check for very small values - things behave weirdly below this
		this.paceFactor = Math.max(this.paceFactor, 0.1);

		this.foulsThisQuarter = [0, 0];
		this.foulsLastTwoMinutes = [0, 0];

		// Parameters
		this.synergyFactor = 0.1; // How important is synergy?

		this.lastScoringPlay = [];
		this.clutchPlays = [];
		this.elam = this.allStarGame ? g.get("elamASG") : g.get("elam");
		this.elamActive = false;
		this.elamDone = false;
		this.elamTarget = 0;

		this.fatigueFactor = 0.055;

		if (g.get("phase") === PHASE.PLAYOFFS) {
			this.fatigueFactor /= 1.85;
			this.synergyFactor *= 2.5;
		}

		if (!neutralSite) {
			this.homeCourtAdvantage(homeCourtFactor);
		}

		this.o = 0;
		this.d = 1;
	}

	/**
	 * Home court advantage.
	 *
	 * Scales composite ratings, giving home players bonuses and away players penalties.
	 *
	 */
	homeCourtAdvantage(homeCourtFactor: number) {
		const homeCourtModifier =
			homeCourtFactor *
			helpers.bound(1 + g.get("homeCourtAdvantage") / 100, 0.01, Infinity);

		for (const t of teamNums) {
			let factor;

			if (t === 0) {
				factor = homeCourtModifier; // Bonus for home team
			} else {
				factor = 1.0 / homeCourtModifier; // Penalty for away team
			}

			for (let p = 0; p < this.team[t].player.length; p++) {
				const comp = this.team[t].player[p]!.compositeRating;
				for (const r in comp) {
					if (r !== "endurance") {
						if (r === "turnovers" || r === "fouling") {
							// These are negative ratings, so the bonus or penalty should be inversed
							comp[r] /= factor;
						} else {
							// Apply bonus or penalty
							comp[r] *= factor;
						}
					}
				}
			}
		}
	}

	/**
	 * Simulates the game and returns the results.
	 *
	 * Also see core.game where the outputs of this function are used.
	 *
	 * @return {Array.<Object>} Game result object, an array of two objects similar to the inputs to GameSim, but with both the team and player "stat" objects filled in and the extraneous data (pace, valueNoPot, compositeRating) removed. In other words...
	 *     {
	 *         "gid": 0,
	 *         "overtimes": 0,
	 *         "team": [
	 *             {
	 *                 "id": 0,
	 *                 "stat": {},
	 *                 "player": [
	 *                     {
	 *                         "id": 0,
	 *                         "stat": {},
	 *                         "skills": [],
	 *                         "injured": false
	 *                     },
	 *                     ...
	 *                 ]
	 *             },
	 *         ...
	 *         ]
	 *     }
	 */
	run() {
		// Simulate the game up to the end of regulation
		this.simRegulation();

		// Play overtime periods if necessary
		let numOvertimes = 0;
		while (
			this.team[0].stat.pts === this.team[1].stat.pts &&
			numOvertimes < this.maxOvertimes
		) {
			this.checkGameTyingShot();
			this.simOvertime();
			numOvertimes += 1;
		}

		this.checkGameWinner();

		this.doShootout();

		if (this._pbpActive ?? this.playByPlay.active) {
			this.playByPlay.logEvent({
				type: "gameOver",
			});
		}

		// Delete stuff that isn't needed before returning
		for (const t of teamNums) {
			delete this.team[t].compositeRating;

			// @ts-expect-error
			delete this.team[t].pace;

			for (const p of this.team[t].player) {
				// @ts-expect-error
				delete p.age;

				// @ts-expect-error
				delete p.valueNoPot;
				delete p.compositeRating;
				delete p.basketballOffense;
				delete p.basketballFinishing;

				// @ts-expect-error
				delete p.ptModifier;
				delete p.targetMinutes;
				// @ts-expect-error
				delete p.plannedMinutes;
				delete p.stat.benchTime;
				delete p.stat.courtTime;
				delete p.stat.energy;
				delete p._onCourt;
				delete p._wasOnCourt;
				delete p._ovr;
				delete p._zeroTargetLocked;
				delete p._positiveTargetAppeared;
				delete p._positiveTargetCompletedStint;
			}
		}

		const out = {
			gid: this.id,
			day: this.day,
			overtimes: this.overtimes,
			team: this.team,
			clutchPlays: this.clutchPlays,
			playByPlay: this.playByPlay.getPlayByPlay(this.team),
			numPlayersOnCourt: this.numPlayersOnCourt,
			neutralSite: this.neutralSite,
			// scoringSummary: this.playByPlay.scoringSummary,
		};
		return out;
	}

	doShootoutShot(t: TeamNum, p: PlayerGameSim) {
		// 20% to 80%
		const probMake = p.compositeRating.shootingThreePointer * 0.6 + 0.2;

		const made = Math.random() < probMake;

		this.recordStat(t, undefined, "sAtt");
		if (made) {
			this.recordStat(t, undefined, "sPts");
		}

		this.playByPlay.logEvent({
			type: "shootoutShot",
			t,
			pid: p.id,
			made,
		});
	}

	doShootout() {
		if (
			this.shootoutRounds <= 0 ||
			this.team[0].stat.pts !== this.team[1].stat.pts
		) {
			return;
		}

		this.shootout = true;
		this.t = 1; // So fast-forward to end of period stops before the shootout
		this.team[0].stat.sPts = 0;
		this.team[0].stat.sAtt = 0;
		this.team[1].stat.sPts = 0;
		this.team[1].stat.sAtt = 0;

		this.playByPlay.logEvent({
			type: "shootoutStart",
			rounds: this.shootoutRounds,

			// So fast-forward to end of period stops before the shootout
			clock: this.t,
		});

		const shooters = teamNums.map((t) => {
			// Find best shooter - slight bias towards high usage players
			return maxBy(
				this.team[t].player,
				(p) =>
					p.compositeRating.shootingThreePointer +
					0.2 * p.compositeRating.usage -
					(p.injured ? 1000 : 0),
			)!;
		}) as [PlayerGameSim, PlayerGameSim];

		const reversedTeamNums = [1, 0] as const;

		for (const t of reversedTeamNums) {
			const shooter = shooters[t];

			this.playByPlay.logEvent({
				type: "shootoutTeam",
				t,
				pid: shooter.id,
			});

			for (let i = 0; i < this.shootoutRounds; i++) {
				if (
					this.shouldEndShootoutEarly(t, i, [
						this.team[0].stat.sPts,
						this.team[1].stat.sPts,
					])
				) {
					break;
				}

				this.doShootoutShot(t, shooter);
			}
		}

		if (this.team[0].stat.sPts === this.team[1].stat.sPts) {
			if (this._pbpActive ?? this.playByPlay.active) {
				this.playByPlay.logEvent({
					type: "shootoutTie",
				});
			}

			while (this.team[0].stat.sPts === this.team[1].stat.sPts) {
				for (const t of reversedTeamNums) {
					this.doShootoutShot(t, shooters[t]);
				}
			}
		}

		// Log winner
		const winner = this.team[0].stat.sPts > this.team[1].stat.sPts ? 0 : 1;
		const loser = winner === 0 ? 1 : 0;
		this.clutchPlays.push({
			text: `<a href="${helpers.leagueUrl(["player", shooters[winner].id])}">${
				shooters[winner].name
			}</a> defeated <a href="${helpers.leagueUrl(["player", shooters[loser].id])}">${
				shooters[loser].name
			}</a> in a shootout`,
			showNotification: this.team[winner].id === g.get("userTid"),
			pids: [shooters[winner].id],
			tids: [this.team[winner].id],
		});
	}

	jumpBall() {
		const jumpers = teamNums.map((t) => {
			const ratios = this.ratingArray("jumpBall", t);
			const maxRatio = Math.max(...ratios);
			let ind = ratios.indexOf(maxRatio);
			if (ind < 0) {
				ind = 0;
			}
			return this.playersOnCourt[t][ind];
		}) as [PlayerGameSim, PlayerGameSim];
		const prob =
			0.5 *
			(jumpers[0].compositeRating.jumpBall /
				jumpers[1].compositeRating.jumpBall) **
				3;

		// Team assignments are the opposite of what you'd expect, cause in simPossession it swaps possession at top
		this.o = Math.random() < prob ? 1 : 0;
		this.d = this.o === 0 ? 1 : 0;
		if (this._pbpActive ?? this.playByPlay.active) {
			this.playByPlay.logEvent({
				type: "jumpBall",
				t: this.d,
				pid: jumpers[this.d].id,
				pid2: jumpers[this.o].id,
				clock: this.t,
			});
		}
		return this.d;
	}

	checkElamEnding() {
		const elamOvertime = this._elamOvertime ?? g.get("elamOvertime");
		const elamMinutes = this._elamMinutes ?? g.get("elamMinutes");
		const elamPoints = this._elamPoints ?? g.get("elamPoints");
		if (
			this.elam &&
			!this.elamActive &&
			((elamOvertime &&
				this.team[0].stat.ptsQtrs.length > this.numPeriods) ||
				(!elamOvertime &&
					this.team[0].stat.ptsQtrs.length >= this.numPeriods &&
					this.t <= elamMinutes * 60))
		) {
			const maxPts = Math.max(
				this.team[this.d].stat.pts,
				this.team[this.o].stat.pts,
			);
			this.elamTarget = maxPts + elamPoints;
			this.elamActive = true;
			this.t = Infinity; // This disables any late clock effects
			if (this._pbpActive ?? this.playByPlay.active) {
				this.playByPlay.logEvent({
					type: "elamActive",
					target: this.elamTarget,
				});
			}
		}
	}

	logTimeouts() {
		if (this._pbpActive ?? this.playByPlay.active) {
			this.playByPlay.logEvent({
				type: "timeouts",
				timeouts: [...this.timeouts],
			});
		}
	}

	// Set the number of timeouts for each team to maxTimeouts, unless it's already lower than that in which case do nothing
	/*setMaxTimeouts(maxTimeouts: number) {
		this.timeouts = this.timeouts.map(timeouts => {
			return Math.min(timeouts, maxTimeouts);
		}) as [number, number];
		this.logTimeouts();
	}*/

	simRegulation() {
		let period = 1;
		const wonJump = this.jumpBall();
		// let doneSettingTimeoutsLastThreeMinutes = false;

		while (!this.elamDone) {
			if (period !== 1) {
				this.doSubstitutionsIfDeadBall({
					type: "newPeriod",
				});
			}

			const finalPeriod = period === this.numPeriods;
			/*if (finalPeriod) {
				this.setMaxTimeouts(NUM_TIMEOUTS_MAX_FINAL_PERIOD);
			}*/

			// Team assignments are the opposite of what you'd expect, cause in simPossession it swaps possession at top
			if (
				jumpBallWinnerStartsThisPeriodWithPossession(period, this.numPeriods)
			) {
				this.o = wonJump === 0 ? 1 : 0;
			} else {
				this.o = wonJump === 0 ? 0 : 1;
			}
			this.d = this.o === 0 ? 1 : 0;

			this.checkElamEnding(); // Before loop, in case it's at 0
			while (this.t > 0 && !this.elamDone) {
				/*if (
					finalPeriod &&
					!doneSettingTimeoutsLastThreeMinutes &&
					this.t <= 3 * 60
				) {
					this.setMaxTimeouts(NUM_TIMEOUTS_MAX_FINAL_PERIOD_LAST_3_MIN);
					doneSettingTimeoutsLastThreeMinutes = true;
				}*/

				this.simPossession();
				this.checkElamEnding();
			}

			if (finalPeriod) {
				break;
			}

			period += 1;

			this.team[0].stat.ptsQtrs.push(0);
			this.team[1].stat.ptsQtrs.push(0);
			this.foulsThisQuarter = [0, 0];
			this.foulsLastTwoMinutes = [0, 0];
			this.lastScoringPlay = [];
			this.t = (this._quarterLength ?? g.get("quarterLength")) * 60;
			if (this._pbpActive ?? this.playByPlay.active) {
				this.playByPlay.logEvent({
					type: "period",
					period: this.team[0].stat.ptsQtrs.length,
					clock: this.t,
				});
			}
		}
	}

	simOvertime() {
		this.t = 60 * this.getOvertimeLength();

		this.timeouts = [NUM_TIMEOUTS_OVERTIME, NUM_TIMEOUTS_OVERTIME];
		this.logTimeouts();

		this.lastScoringPlay = [];
		this.overtimes += 1;
		this.team[0].stat.ptsQtrs.push(0);
		this.team[1].stat.ptsQtrs.push(0);
		this.foulsThisQuarter = [0, 0];
		this.foulsLastTwoMinutes = [0, 0];
		this.lastScoringPlay = [];
		if (this._pbpActive ?? this.playByPlay.active) {
			this.playByPlay.logEvent({
				type: "overtime",
				period: this.team[0].stat.ptsQtrs.length,
				clock: this.t,
			});
		}

		// Check for elamOvertime
		this.checkElamEnding();

		this.doSubstitutionsIfDeadBall({
			type: "newPeriod",
		});

		this.jumpBall();

		while (this.t > 0 && !this.elamDone) {
			this.simPossession();
		}
	}

	getClockFactor() {
		if (this.elamActive) {
			return;
		}

		if (this.shouldIntentionalFoul()) {
			return "intentionalFoul";
		}

		const period = this.team[this.o].stat.ptsQtrs.length;
		const pointDifferential =
			this.team[this.o].stat.pts - this.team[this.d].stat.pts;

		// Run out the clock if winning
		if (period >= this.numPeriods && this.t <= 24 && pointDifferential > 0) {
			return "runOutClock" as const;
		}

		if (this.t <= 26 && (period < this.numPeriods || pointDifferential >= 0)) {
			return "holdForLastShot" as const;
		}

		if (
			period >= this.numPeriods &&
			((this.t <= 3 * 60 && pointDifferential <= -10) ||
				(this.t <= 2 * 60 && pointDifferential <= -5) ||
				(this.t <= 1 * 60 && pointDifferential < 0))
		) {
			return "catchUp";
		}
		if (
			period >= this.numPeriods &&
			((this.t <= 3 * 60 && pointDifferential > 10) ||
				(this.t <= 2 * 60 && pointDifferential > 5) ||
				(this.t <= 1 * 60 && pointDifferential > 0))
		) {
			return "maintainLead";
		}

		if (this.t >= 32 && this.t <= 52) {
			return "twoForOne";
		}
	}

	// Call this before running clock for possession
	shouldIntentionalFoul() {
		const diff = this.team[this.o].stat.pts - this.team[this.d].stat.pts;
		const offenseWinningByABit = diff > 0 && diff <= 6;
		const intentionalFoul =
			offenseWinningByABit &&
			this.team[0].stat.ptsQtrs.length >= this.numPeriods &&
			this.t < 27 &&
			this.t > 0.3 &&
			this.getNumFoulsUntilBonus() <= 10;

		return intentionalFoul;
	}

	// When a shot is made and the clock is still running, some time runs off the clock before the next possession starts. No need to worry about going into negative clock values, since the clock stops after made baskets with under 2 minutes left
	dtInbound() {
		let dt = 0;

		if (
			(this.prevPossessionOutcome === "fg" ||
				this.prevPossessionOutcome === "ft") &&
			this.isClockRunning
		) {
			// Time to gather ball after shot was made, and then to inbound it too
			dt += random.uniform(1, 5);
		}

		return dt;
	}

	doSubstitutionsIfDeadBall(
		info:
			| {
					type: "afterPossession";
					injuries: boolean;
			  }
			| {
					type: "newPeriod";
			  },
	) {
		const outcome = this.prevPossessionOutcome;
		const deadBall =
			info.type === "newPeriod" ||
			(info.type === "afterPossession" && info.injuries) ||
			outcome === "timeout" ||
			outcome === "outOfBoundsDefense" ||
			outcome === "outOfBoundsOffense" ||
			outcome === "nonShootingFoul" ||
			outcome === "ft";
		if (deadBall) {
			const substitutions = this.updatePlayersOnCourt();

			if (substitutions) {
				this.updateSynergy();
			}
		}
	}

	simPossession() {
		// Possession change
		this.o = this.o === 1 ? 0 : 1;
		this.d = this.o === 1 ? 0 : 1;

		// Offensive rebounds, non-shooting fouls, timeouts, and defensive out of
		// bounds plays jump back into this same possession. Count only when the
		// previous play did not explicitly preserve possession.
		if (!possessionContinues(this.prevPossessionOutcome)) {
			const offCourt = this.playersOnCourt[this.o];
			const defCourt = this.playersOnCourt[this.d];
			const nCourt = this.numPlayersOnCourt;
			for (let i = 0; i < nCourt; i++) {
				offCourt[i]!.stat.offPossOn += 1;
				defCourt[i]!.stat.defPossOn += 1;
			}
		}
		this.updateTeamCompositeRatings();

		const dtInbound = this.dtInbound();
		this.t -= dtInbound;
		this.possessionLength = 0;
		this.isClockRunning = true; // Set after computing dtIinbound!

		const clockFactor = this.getClockFactor();
		const outcome = this.getPossessionOutcome(clockFactor);

		// Swap o and d so that o will get another possession when they are swapped again at the beginning of the loop.
		if (
			outcome === "orb" ||
			outcome === "nonShootingFoul" ||
			outcome === "timeout" ||
			outcome === "outOfBoundsDefense"
		) {
			this.o = this.o === 1 ? 0 : 1;
			this.d = this.o === 1 ? 0 : 1;
		}

		this.updatePlayingTime(dtInbound + this.possessionLength);
		const injuries = this.injuries();

		this.prevPossessionOutcome = outcome;

		// With 0 on the clock, either the game is over (no subs) or the subs should happen at start of next period
		if (this.t > 0 && !this.elamDone) {
			this.doSubstitutionsIfDeadBall({
				type: "afterPossession",
				injuries,
			});
		}
	}

	isLateGame() {
		const quarter = this.team[0].stat.ptsQtrs.length;
		let lateGame;
		if (this.elamActive) {
			const ptsToTarget =
				this.elamTarget -
				Math.max(this.team[this.d].stat.pts, this.team[this.o].stat.pts);
			lateGame = ptsToTarget <= 15;
		} else {
			lateGame = quarter >= this.numPeriods && this.t < 6 * 60;
		}

		return lateGame;
	}

	/**
	 * Convert energy into fatigue, which can be multiplied by a rating to get a fatigue-adjusted value.
	 *
	 * @param {number} energy A player's energy level, from 0 to 1 (0 = lots of energy, 1 = none).
	 * @return {number} Fatigue, from 0 to 1 (0 = lots of fatigue, 1 = none).
	 */
	fatigue(energy: number, skip?: boolean): number {
		energy += 0.016;

		if (energy > 1) {
			energy = 1;
		}
		if (skip) {
			return energy;
		}

		// Late in games, or in OT, fatigue matters less
		if (this.isLateGame()) {
			const factor = this.elamActive ? 2 : 6 - this.t / 60;
			return (energy + factor) / (1 + factor);
		}

		return energy;
	}

	getShotPriorityContext() {
		const playersOnCourt = this.playersOnCourt[this.o];
		return getShotPriorityContext(
			playersOnCourt.map((p) => ({
				usage: p.compositeRating.usage ?? 0,
				usageBias: p.usageBias ?? 1,
				fatigueFactor: this.fatigue(p.stat.energy),
			})),
		);
	}

	getPlayerShotPriorityContext(
		p: PlayerGameSim,
		shotPriorityContext = this.getShotPriorityContext(),
	): ShotPriorityPlayerContext {
		const playersOnCourt = this.playersOnCourt[this.o];
		const index = playersOnCourt.indexOf(p);
		const context = shotPriorityContext.players[index];

		return (
			context ?? {
				baselineShare: 0,
				adjustedShare: 0,
				shareRatio: 1,
				excessShare: 0,
				incrementalFraction: 0,
			}
		);
	}

	hasNeutralShotPriority() {
		const onCourt = this.playersOnCourt[this.o];
		for (let i = 0; i < onCourt.length; i++) {
			if (!isNeutralUsageBias(onCourt[i]!.usageBias ?? 1)) {
				return false;
			}
		}
		return true;
	}

	getTeamDisplacement() {
		if (this.hasNeutralShotPriority()) {
			return 0;
		}
		return this.getShotPriorityContext().teamDisplacement;
	}

	getFoulTroubleLimit() {
		const foulsNeededToFoulOut =
			this._foulsNeededToFoulOut ?? g.get("foulsNeededToFoulOut");

		// No foul trouble in overtime or late in 4th quarter
		const quarter = this.team[0].stat.ptsQtrs.length;
		if (
			this.overtimes > 0 ||
			this.elamActive ||
			(quarter === this.numPeriods && this.t < 8 * 60)
		) {
			return foulsNeededToFoulOut;
		}

		const quarterLength = this._quarterLength ?? g.get("quarterLength");

		const gameCompletionFraction =
			(quarter - this.t / (quarterLength * 60)) / this.numPeriods;

		// For default settings, the limit by quarter is 2/3/5/5. (Last quarter is 5 because of that Math.min)
		let foulLimit = Math.ceil(gameCompletionFraction * foulsNeededToFoulOut);
		if (foulLimit < 2) {
			// Don't worry about 1 foul
			foulLimit = 2;
		} else if (foulLimit >= foulsNeededToFoulOut) {
			// Worry about actually fouling out, otherwise this does nothing
			foulLimit = foulsNeededToFoulOut - 1;
		}

		return foulLimit;
	}

	// 1 -> no foul trouble
	// less than 1 -> decreases
	getFoulTroubleFactor(p: PlayerGameSim, foulLimit: number) {
		if (p.stat.pf === foulLimit) {
			// More likely to sub off at limit
			return 0.75;
		} else if (p.stat.pf > foulLimit) {
			// Very likely to sub off beyond limit
			return 0.1;
		}

		return 1;
	}

	/**
	 * Perform appropriate substitutions.
	 *
	 * Can this be sped up?
	 *
	 * @return {boolean} true if a substitution occurred, false otherwise.
	 */
	updatePlayersOnCourt({
		recordStarters = false,
		shooter = undefined,
	}: {
		recordStarters?: boolean;
		shooter?: PlayerGameSim;
	} = {}) {
		let substitutions = false;
		let blowout = false;
		const lateGame = this.isLateGame();
		const foulsNeededToFoulOut =
			this._foulsNeededToFoulOut ?? g.get("foulsNeededToFoulOut");
		const quarterLength = this._quarterLength ?? g.get("quarterLength");
		const pbpActive = this._pbpActive ?? this.playByPlay.active;
		const lateFactor = lateGame ? (this.elamActive ? 2 : 6 - this.t / 60) : -1;

		if (this.o !== undefined && this.d !== undefined) {
			const diff = Math.abs(
				this.team[this.d].stat.pts - this.team[this.o].stat.pts,
			);
			const quarter = this.team[this.o].stat.ptsQtrs.length;
			if (this.elamActive) {
				const ptsToTarget =
					this.elamTarget -
					Math.max(this.team[this.d].stat.pts, this.team[this.o].stat.pts);
				blowout = diff >= 20 && ptsToTarget < diff;
			} else {
				blowout =
					quarter === this.numPeriods &&
					((diff >= 30 && this.t < 12 * 60) ||
						(diff >= 25 && this.t < 9 * 60) ||
						(diff >= 20 && this.t < 7 * 60) ||
						(diff >= 15 && this.t < 3 * 60) ||
						(diff >= 10 && this.t < 1 * 60));
			}
		}

		const foulLimit = this.getFoulTroubleLimit();
		const regulationMinutes = quarterLength * this.numPeriods;
		const period = this.team[0].stat.ptsQtrs.length;
		const elapsed =
			period > this.numPeriods
				? regulationMinutes
				: helpers.bound(
						(period - 1) * quarterLength +
							(quarterLength * 60 - this.t) / 60,
						0,
						regulationMinutes,
					);
		const positionCutoff =
			this.numPlayersOnCourt >= 5 ? 2 : this.numPlayersOnCourt >= 3 ? 1 : 0;
		const nCourt = this.numPlayersOnCourt;
		const fastInit = this._fastInit === true;
		const elapsedRatio = elapsed / regulationMinutes;
		const dynDenom = Math.max(
			DYNAMIC_MINUTES_CONFIG.stabilityFloorMinutes * (regulationMinutes / 48),
			regulationMinutes - elapsed,
		);
		const DYN_MIN = DYNAMIC_MINUTES_CONFIG.minMultiplier;
		const DYN_MAX = DYNAMIC_MINUTES_CONFIG.maxMultiplier;
		const DYN_GAIN = DYNAMIC_MINUTES_CONFIG.gain;
		const DYN_FAT_SOFT = DYNAMIC_MINUTES_CONFIG.fatigueEnergySoft;
		const DYN_FAT_SPAN = DYNAMIC_MINUTES_CONFIG.fatigueEnergySoft - DYNAMIC_MINUTES_CONFIG.fatigueEnergyHard;
		const DYN_STINT_SOFT = DYNAMIC_MINUTES_CONFIG.continuousStintSoft;
		const DYN_STINT_SPAN = DYNAMIC_MINUTES_CONFIG.continuousStintHard - DYNAMIC_MINUTES_CONFIG.continuousStintSoft;
		const DYN_CAP_SOFT = DYNAMIC_MINUTES_CONFIG.fatiguePositiveCapSoft;
		const DYN_CAP_DELTA = DYNAMIC_MINUTES_CONFIG.fatiguePositiveCapHard - DYNAMIC_MINUTES_CONFIG.fatiguePositiveCapSoft;
		const DYN_TINY_MAX = DYNAMIC_MINUTES_CONFIG.tinyTargetMaxMinutes;
		const DYN_TINY_TOL = DYNAMIC_MINUTES_CONFIG.tinyCompletionToleranceMinutes;
		const DYN_TINY_REENTRY = DYNAMIC_MINUTES_CONFIG.tinyReentryMaxMultiplier;

		for (const t of teamNums) {
			const state = this.dynamicMinutesState[t];
			const onCourt = this.playersOnCourt[t];
			const roster = this.team[t].player;
			const rosterLen = roster.length;
			if (!recordStarters) {
				const checkZeroStarters = state.zeroTargetOpeningStarters.size > 0;
				for (let i = 0; i < rosterLen; i++) {
					const rp = roster[i]!;
					const on = rp._onCourt === true;
					rp._wasOnCourt = on;
					if (checkZeroStarters && !on && state.zeroTargetOpeningStarters.has(rp.id)) {
						state.zeroTargetLocked.add(rp.id);
						rp._zeroTargetLocked = true;
					}
				}
			}
			if (blowout) {
				state.abandonedPlan = true;
			}

			const controllerActive = this.overtimes === 0 && !state.abandonedPlan;
			let players: PlayerGameSim[];
			if (controllerActive && !recordStarters) {
				if (fastInit && this._subOrderRoster[t] === roster && this._subOrderSorted[t] !== undefined) {
					players = this._subOrderSorted[t]!;
				} else {
					players = this.getSubstitutionOrder(t);
					if (fastInit) {
						this._subOrderRoster[t] = roster;
						this._subOrderSorted[t] = players;
					}
				}
			} else {
				players = roster;
			}
			const playersLen = players.length;

			let availablePositive = 0;
			for (let i = 0; i < playersLen; i++) {
				const p = players[i]!;
				if (
					!p.injured &&
					(foulsNeededToFoulOut <= 0 || p.stat.pf < foulsNeededToFoulOut) &&
					p.plannedMinutes > 0
				) {
					availablePositive += 1;
					if (availablePositive >= nCourt) {
						break;
					}
				}
			}
			const emergency = availablePositive < nCourt;

			// A plan equal to the regulation length means that the player has no
			// planned regulation rest. In normal regulation, protect that player
			// from ordinary fatigue/value removal by keeping the legacy on-court
			// eligibility gate closed. Injury, foul trouble/foul-out, emergency,
			// blowout abandonment, and overtime remain eligible to override this.
			if (controllerActive && !recordStarters && !emergency) {
				for (let i = 0; i < nCourt; i++) {
					const p = onCourt[i]!;
					if (
						p.injured ||
						Math.abs(p.plannedMinutes - regulationMinutes) > 1e-7
					) {
						continue;
					}
					const foulTrouble =
						(foulsNeededToFoulOut > 0 && p.stat.pf >= foulsNeededToFoulOut) ||
						this.getFoulTroubleFactor(p, foulLimit) < 1;
					if (foulTrouble) {
						continue;
					}
					p.stat.courtTime = Math.min(p.stat.courtTime ?? 0, 2);
				}
			}

			const runPass = (relaxPositions: boolean) => {
				let passSubstitutions = false;
				const getOvrs = (includeFouledOut: boolean) => {
					let eligibleCount = 0;
					for (let i = 0; i < playersLen; i++) {
						const p = players[i]!;
						if (
							p.injured ||
							(!includeFouledOut &&
								foulsNeededToFoulOut > 0 &&
								p.stat.pf >= foulsNeededToFoulOut)
						) {
							p._ovr = -Infinity;
							continue;
						}

						let energy = p.stat.energy + 0.016;
						if (energy > 1) {
							energy = 1;
						}
						const fat =
							lateFactor >= 0 ? (energy + lateFactor) / (1 + lateFactor) : energy;

						let value =
							p.valueNoPot *
							fat *
							(!lateGame ? random.uniform(0.9, 1.1) : 1);
						if (controllerActive) {
							const locked =
								state.zeroTargetLocked.size > 0 &&
								(p._zeroTargetLocked === true || state.zeroTargetLocked.has(p.id));
							if (p.plannedMinutes <= 0 && !emergency && locked) {
								p._ovr = -Infinity;
								continue;
							}
							const on = p._onCourt === true;
							const targetMin = p.plannedMinutes;
							let dynamicMinutesMultiplier: number;
							if (targetMin <= 0) {
								dynamicMinutesMultiplier = DYN_MIN;
							} else {
								const playedMin = p.stat.min ?? 0;
								const deficit = targetMin * elapsedRatio - playedMin;
								let rawMult = Math.exp(DYN_GAIN * (deficit / dynDenom));
								if (rawMult < DYN_MIN) {
									rawMult = DYN_MIN;
								} else if (rawMult > DYN_MAX) {
									rawMult = DYN_MAX;
								}
								dynamicMinutesMultiplier = rawMult;
								if (on && rawMult > 1) {
									let fatSev = (DYN_FAT_SOFT - p.stat.energy) / DYN_FAT_SPAN;
									if (fatSev < 0) {
										fatSev = 0;
									} else if (fatSev > 1) {
										fatSev = 1;
									}
									const stint = p.stat.courtTime > 0 ? p.stat.courtTime : 0;
									let stintSev = (stint - DYN_STINT_SOFT) / DYN_STINT_SPAN;
									if (stintSev < 0) {
										stintSev = 0;
									} else if (stintSev > 1) {
										stintSev = 1;
									}
									const sev = fatSev > stintSev ? fatSev : stintSev;
									if (sev > 0) {
										const posCap = DYN_CAP_SOFT + sev * DYN_CAP_DELTA;
										if (posCap < dynamicMinutesMultiplier) {
											dynamicMinutesMultiplier = posCap;
										}
									}
								}
								if (
									!on &&
									targetMin < DYN_TINY_MAX &&
									state.positiveTargetCompletedStint.size > 0 &&
									(p._positiveTargetCompletedStint === true ||
										state.positiveTargetCompletedStint.has(p.id)) &&
									playedMin >= (targetMin > DYN_TINY_TOL ? targetMin - DYN_TINY_TOL : 0)
								) {
									if (DYN_TINY_REENTRY < dynamicMinutesMultiplier) {
										dynamicMinutesMultiplier = DYN_TINY_REENTRY;
									}
								}
							}
							if (lateGame && targetMin > 0) {
								if (targetMin < DYN_TINY_MAX) {
									if (dynamicMinutesMultiplier > 1.05) {
										dynamicMinutesMultiplier = 1.05;
									}
								} else {
									if (dynamicMinutesMultiplier < 0.95) {
										dynamicMinutesMultiplier = 0.95;
									} else if (dynamicMinutesMultiplier > 1.05) {
										dynamicMinutesMultiplier = 1.05;
									}
								}
							}
							value *= dynamicMinutesMultiplier;
						}

						if (blowout) {
							value *= (i + 1) / 10;
						} else {
							const pf = p.stat.pf;
							if (pf === foulLimit) {
								value *= 0.75;
							} else if (pf > foulLimit) {
								value *= 0.1;
							}
						}
						p._ovr = value;
						if (value > -Infinity) {
							eligibleCount += 1;
						}
					}
					return eligibleCount;
				};

				if (getOvrs(false) < nCourt) {
					getOvrs(true);
				}

				let anyOnCourtCanSub = false;
				for (let i = 0; i < nCourt; i++) {
					const oc = onCourt[i]!;
					const ov = oc._ovr!;
					this._ovrBuf[i] = ov;
					if (ov === -Infinity || oc.stat.courtTime > 2) {
						anyOnCourtCanSub = true;
					}
				}
				if (!anyOnCourtCanSub) {
					return false;
				}
				if (nCourt <= 30) {
					fillSortedIndexes(
						this._ovrBuf,
						nCourt,
						this._sortedDescBuf,
						this._sortedIdxBuf,
					);
				} else {
					const sorted = getSortedIndexes(this._ovrBuf.slice(0, nCourt));
					for (let i = 0; i < nCourt; i++) {
						this._sortedIdxBuf[i] = sorted[i]!;
					}
				}

				let pids: number[] | undefined;
				let pidsOff: number[] | undefined;
				for (let k = 0; k < nCourt; k++) {
					const pp = this._sortedIdxBuf[k]!;
					const p = onCourt[pp]!;
					const pOvr = p._ovr!;
					const onCourtIsIneligible = pOvr === -Infinity;
					if (t === this.o && p === shooter) {
						continue;
					}
					if (!onCourtIsIneligible && p.stat.courtTime <= 2) {
						continue;
					}

					for (let bi = 0; bi < playersLen; bi++) {
						const b = players[bi]!;
						if (b._onCourt) {
							continue;
						}
						if (
							controllerActive &&
							!emergency &&
							b.plannedMinutes <= 0 &&
							state.zeroTargetLocked.size > 0 &&
							(b._zeroTargetLocked === true || state.zeroTargetLocked.has(b.id))
						) {
							continue;
						}
						const bOvr = b._ovr!;
						const benchIsValidAndBetter =
							p.stat.courtTime > 2 &&
							b.stat.benchTime > 2 &&
							bOvr > pOvr;
						const benchIsEligible = bOvr !== -Infinity;
						if (
							!benchIsValidAndBetter &&
							!(onCourtIsIneligible && benchIsEligible)
						) {
							continue;
						}

						if (!relaxPositions && positionCutoff > 0) {
							let numG = 0;
							let numPG = 0;
							let numF = 0;
							let numC = 0;
							for (let i = 0; i < onCourt.length; i++) {
								const pos2 = i === pp ? b.pos : onCourt[i]!.pos;
								if (pos2.includes("G")) {
									numG += 1;
								}
								if (pos2 === "PG") {
									numPG += 1;
								}
								if (pos2.includes("F")) {
									numF += 1;
								}
								if (pos2 === "C") {
									numC += 1;
								}
							}
							if (
								((numG < positionCutoff && numPG === 0) ||
									(numF < positionCutoff && numC === 0)) &&
								this.fatigue(p.stat.energy) > 0.728 &&
								!onCourtIsIneligible
							) {
								continue;
							}
						}

						onCourt[pp] = b;
						p._onCourt = false;
						b._onCourt = true;
						if (
							controllerActive &&
							p.plannedMinutes <= 0 &&
							state.zeroTargetOpeningStarters.has(p.id)
						) {
							state.zeroTargetLocked.add(p.id);
							p._zeroTargetLocked = true;
						}
						passSubstitutions = true;
						b.stat.courtTime = random.uniform(-2, 2);
						b.stat.benchTime = random.uniform(-2, 2);
						p.stat.courtTime = random.uniform(-2, 2);
						p.stat.benchTime = random.uniform(-2, 2);
						if (!recordStarters && pbpActive) {
							if (pids === undefined) {
								pids = [b.id];
								pidsOff = [p.id];
							} else {
								pids.push(b.id);
								pidsOff!.push(p.id);
							}
						}
						break;
					}
				}

				if (pids !== undefined) {
					this.playByPlay.logEvent({
						type: "sub",
						t,
						pids,
						pidsOff: pidsOff!,
						clock: this.t,
					});
				}
				return passSubstitutions;
			};

			let teamSubstitutions = runPass(false);
			if (!teamSubstitutions && !recordStarters && controllerActive) {
				teamSubstitutions = runPass(true);
			}
			if (teamSubstitutions) {
				substitutions = true;
			}

			if (recordStarters) {
				const courtTimerState = this.planAwareCourtTimerState[t];
				for (let i = 0; i < rosterLen; i++) {
					const p = roster[i]!;
					const isOnCourt = p._onCourt === true;
					courtTimerState.set(p.id, {
						onCourt: isOnCourt,
						lastElapsed: 0,
					});
					if (p.plannedMinutes > 0) {
						if (isOnCourt) {
							state.positiveTargetAppeared.add(p.id);
							p._positiveTargetAppeared = true;
						}
					} else if (isOnCourt) {
						state.zeroTargetOpeningStarters.add(p.id);
					} else {
						state.zeroTargetLocked.add(p.id);
						p._zeroTargetLocked = true;
					}
				}
			} else if (teamSubstitutions) {
				const courtTimerState = this.planAwareCourtTimerState[t];
				for (let i = 0; i < rosterLen; i++) {
					const p = roster[i]!;
					const wasOnCourt = p._wasOnCourt === true;
					const isOnCourt = p._onCourt === true;
					const previous = courtTimerState.get(p.id) ?? {
						onCourt: wasOnCourt,
						lastElapsed: 0,
					};

					if (
						!wasOnCourt &&
						isOnCourt &&
						controllerActive &&
						this.overtimes === 0 &&
						p.plannedMinutes > 0
					) {
						const legacyRequiredWait = Math.max(0, 2 - (p.stat.courtTime ?? 0));
						const remainingGame = Math.max(0, regulationMinutes - elapsed);
						const remainingNeed = Math.max(
							0,
							p.plannedMinutes - (p.stat.min ?? 0),
						);
						const restShare = Math.max(0, regulationMinutes - p.plannedMinutes);
						const completedBench = Math.max(0, elapsed - previous.lastElapsed);
						p.stat.courtTime = getPlanAwareCourtTimer({
							legacyRequiredWait,
							remainingGame,
							remainingNeed,
							restShare,
							completedBench,
							plannedMinutes: p.plannedMinutes,
						}).courtTime;
						previous.lastElapsed = elapsed;
					}

					if (wasOnCourt && !isOnCourt) {
						previous.lastElapsed = elapsed;
					}
					previous.onCourt = isOnCourt;
					courtTimerState.set(p.id, previous);

					if (p.plannedMinutes > 0) {
						if (isOnCourt) {
							state.positiveTargetAppeared.add(p.id);
							p._positiveTargetAppeared = true;
						}
						if (
							wasOnCourt &&
							!isOnCourt &&
							state.positiveTargetAppeared.size > 0 &&
							(p._positiveTargetAppeared === true || state.positiveTargetAppeared.has(p.id))
						) {
							state.positiveTargetCompletedStint.add(p.id);
							p._positiveTargetCompletedStint = true;
						}
					}
				}
			}
		}

		// Record starters if that hasn't been done yet. This should run the first time this function is called, and never again.
		for (const t of teamNums) {
			const onCourt = this.playersOnCourt[t];
			for (let i = 0; i < nCourt; i++) {
				const p = onCourt[i]!;
				if (recordStarters) {
					this.recordStat(t, p, "gs");
				}
				this.recordStat(t, p, "gp");
			}
		}

		return substitutions;
	}

	/**
	 * Update synergy.
	 *
	 * This should be called after this.updatePlayersOnCourt as it only produces different output when the players on the court change.
	 */
	updateSynergy() {
		const nCourt = this.numPlayersOnCourt;
		for (const t of teamNums) {
			// Count all the *fractional* skills of the active players on a team (including duplicates)
			let count3 = 0;
			let countA = 0;
			let countB = 0;
			let countDi = 0;
			let countDp = 0;
			let countPo = 0;
			let countPs = 0;
			let countR = 0;
			const onCourt = this.playersOnCourt[t];

			for (let i = 0; i < nCourt; i++) {
				const comp = onCourt[i]!.compositeRating;

				// 1 / (1 + e^-(15 * (x - 0.61))) from 0 to 1
				// 0.61 is not always used - keep in sync with skills.js!
				count3 += helpers.sigmoid(comp.shootingThreePointer, 15, 0.59);
				countA += helpers.sigmoid(comp.athleticism, 15, 0.63);
				countB += helpers.sigmoid(comp.dribbling, 15, 0.68);
				countDi += helpers.sigmoid(comp.defenseInterior, 15, 0.57);
				countDp += helpers.sigmoid(comp.defensePerimeter, 15, 0.61);
				countPo += helpers.sigmoid(comp.shootingLowPost, 15, 0.61);
				countPs += helpers.sigmoid(comp.passing, 15, 0.63);
				countR += helpers.sigmoid(comp.rebounding, 15, 0.61);
			}

			const syn = this.team[t].synergy;

			// Base offensive synergy
			let off = 0;
			off += 5 * helpers.sigmoid(count3, 3, 2); // 5 / (1 + e^-(3 * (x - 2))) from 0 to 5
			off +=
				3 * helpers.sigmoid(countB, 15, 0.75) +
				helpers.sigmoid(countB, 5, 1.75);
			off +=
				3 * helpers.sigmoid(countPs, 15, 0.75) +
				helpers.sigmoid(countPs, 5, 1.75) +
				helpers.sigmoid(countPs, 5, 2.75);
			off += helpers.sigmoid(countPo, 15, 0.75);
			off +=
				helpers.sigmoid(countA, 15, 1.75) +
				helpers.sigmoid(countA, 5, 2.75);
			off /= 17; // Punish teams for not having multiple perimeter skills

			const perimFactor =
				helpers.bound(Math.sqrt(1 + countB + countPs + count3) - 1, 0, 2) / 2; // Between 0 and 1, representing the perimeter skills

			syn.off = off * (0.5 + 0.5 * perimFactor);

			let def = 0;
			def += helpers.sigmoid(countDp, 15, 0.75);
			def += 2 * helpers.sigmoid(countDi, 15, 0.75);
			def +=
				helpers.sigmoid(countA, 5, 2) +
				helpers.sigmoid(countA, 5, 3.25);
			syn.def = def / 6;

			let reb = 0;
			reb +=
				helpers.sigmoid(countR, 15, 0.75) +
				helpers.sigmoid(countR, 5, 1.75);
			syn.reb = reb / 4;
		}
	}

	/**
	 * Update team composite ratings.
	 *
	 * This should be called once every possession, after this.updatePlayersOnCourt and this.updateSynergy as they influence output, to update the team composite ratings based on the players currently on the court.
	 */
	updateTeamCompositeRatings() {
		const foulLimit = this.getFoulTroubleLimit();
		const nCourt = this.numPlayersOnCourt;
		const lateFactor = this.isLateGame()
			? this.elamActive
				? 2
				: 6 - this.t / 60
			: -1;

		for (const t of teamNums) {
			const team = this.team[t];
			const opponent = this.team[teamNums[1 - t]!];
			const diff = team.stat.pts - opponent.stat.pts;
			let perfFactor = this._lastPerfFactor[t];
			if (diff !== this._lastDiff[t]) {
				this._lastDiff[t] = diff;
				perfFactor = 1 - 0.2 * Math.tanh(diff / 60);
				this._lastPerfFactor[t] = perfFactor;
			}
			const onCourt = this.playersOnCourt[t];
			let dribbling = 0;
			let passing = 0;
			let offensiveRebounding = 0;
			let defensiveRebounding = 0;
			let defense = 0;
			let defensePerimeter = 0;
			let blocking = 0;

			// Accumulate each rating in the same player order. Apply fatigue
			// before the score and foul factors to preserve rounding.
			for (let i = 0; i < nCourt; i++) {
				const p = onCourt[i]!;
				const rating = p.compositeRating;
				let energy = p.stat.energy + 0.016;
				if (energy > 1) {
					energy = 1;
				}
				const fatigue =
					lateFactor >= 0 ? (energy + lateFactor) / (1 + lateFactor) : energy;
				const fouls = p.stat.pf;
				const foulFactor =
					fouls === foulLimit ? 0.9 : fouls > foulLimit ? 0.75 : 1;

				dribbling += rating.dribbling * fatigue * perfFactor;
				passing += rating.passing * fatigue * perfFactor;
				offensiveRebounding += rating.offensiveRebounding * fatigue * perfFactor;
				defensiveRebounding += rating.defensiveRebounding * fatigue * perfFactor;
				defense += rating.defense * fatigue * perfFactor * foulFactor;
				defensePerimeter +=
					rating.defensePerimeter * fatigue * perfFactor * foulFactor;
				blocking += rating.blocking * fatigue * perfFactor * foulFactor;
			}

			const ratings = team.compositeRating;
			const offenseSynergy = this.synergyFactor * team.synergy.off;
			const reboundingSynergy = this.synergyFactor * team.synergy.reb;
			const defenseSynergy = this.synergyFactor * team.synergy.def;
			ratings.dribbling = dribbling / 5 + offenseSynergy;
			ratings.passing = passing / 5 + offenseSynergy;
			ratings.offensiveRebounding = offensiveRebounding / 5 + reboundingSynergy;
			ratings.defensiveRebounding = defensiveRebounding / 5 + reboundingSynergy;
			ratings.defense = defense / 5 + defenseSynergy;
			ratings.defensePerimeter = defensePerimeter / 5 + defenseSynergy;
			ratings.blocking = blocking / 5 + defenseSynergy;
		}
	}

	/**
	 * Update playing time stats.
	 *
	 * This should be called once every possession, at the end, to record playing time and bench time for players.
	 */
	updatePlayingTime(possessionLength: number) {
		const min = possessionLength / 60;
		const pbpActive = this._pbpActive ?? this.playByPlay?.active;
		for (const t of teamNums) {
			const team = this.team[t];
			const onCourt = this.playersOnCourt[t];
			const roster = team.player;
			// Update minutes (overall, court, and bench)
			for (let i = 0; i < roster.length; i++) {
				const p = roster[i]!;
				if (p._onCourt ?? onCourt.includes(p)) {
					p.stat.min += min;
					team.stat.min += min;
					if (pbpActive) {
						this.playByPlay.logStat(t, p.id, "min", min);
					}
					p.stat.courtTime += min;

					// This used to be 0.04. Increase more to lower PT
					p.stat.energy +=
						-min * this.fatigueFactor * (1 - p.compositeRating.endurance);

					if (p.stat.energy < 0) {
						p.stat.energy = 0;
					}
				} else {
					p.stat.benchTime += min;
					p.stat.energy += min * 0.094;

					if (p.stat.energy > 1) {
						p.stat.energy = 1;
					}
				}
			}
		}
	}

	/**
	 * See if any injuries occurred this possession, and handle the consequences.
	 *
	 * This doesn't actually compute the type of injury, it just determines if a player is injured bad enough to miss the rest of the game.
	 */
	injuries() {
		if (this.baseInjuryRate === 0) {
			return false;
		}

		let newInjury = false;
		let baseRate = this.baseInjuryRate;

		// Modulate by pace - since injuries are evaluated per possession, but really probably happen per minute played
		baseRate *= 100 / (this._pace ?? g.get("pace"));
		const pbpActive = this._pbpActive ?? this.playByPlay.active;

		for (const t of teamNums) {
			const roster = this.team[t].player;
			const onCourt = this.playersOnCourt[t];
			for (let i = 0; i < roster.length; i++) {
				const p = roster[i]!;
				// Only players on the court can be injured
				if (
					(p._onCourt ?? onCourt.includes(p)) &&
					!p.injured &&
					!p.pendingPostGameInjury
				) {
					const injuryRate =
						getInjuryRate(baseRate, p.age, p.injury.gamesRemaining > 0) *
						getInjuryOverloadFactor(p.stat.min ?? 0);

					const inGameInjuryRate = injuryRate * IN_GAME_INJURY_SHARE;
					const postGameInjuryRate = injuryRate - inGameInjuryRate;
					const rand = Math.random();

					if (rand < inGameInjuryRate) {
						p.injured = true;
						p.newInjury = true;
						p.newInjuryMode = "inGame";
						newInjury = true;
						if (pbpActive) {
							this.playByPlay.logEvent({
								type: "injury",
								t,
								pid: p.id,
								clock: this.t,
							});
						}
					} else if (rand < inGameInjuryRate + postGameInjuryRate) {
						p.pendingPostGameInjury = true;
						p.newInjuryMode = "postGame";
					}
				}
			}
		}

		return newInjury;
	}

	getNumFoulsUntilBonus() {
		const foulsUntilBonus = this._foulsUntilBonus ?? g.get("foulsUntilBonus");

		// Different cutoff for OT/regulation
		const normal =
			foulsUntilBonus[this.overtimes >= 1 ? 1 : 0] -
			this.foulsThisQuarter[this.d];

		// Also check last 2 minutes limit, when appropriate;
		if (this.t <= 2 * 60) {
			return Math.min(
				normal,
				foulsUntilBonus[2] - this.foulsLastTwoMinutes[this.d],
			);
		}

		// Not in last 2 minutes
		return normal;
	}

	advanceClockSeconds(seconds: number) {
		if (this.t === 0) {
			throw new Error("advanceClockSeconds called with 0 already on the clock");
		}

		// Adjust for pace up until near the end of the period, so we don't make end of game stuff too weird
		const secondsAdjusted =
			this.t - seconds / this.paceFactor > 40
				? seconds / this.paceFactor
				: seconds;

		if (secondsAdjusted > this.t) {
			this.possessionLength += this.t;
			this.t = 0;
		} else {
			this.possessionLength += secondsAdjusted;
			this.t -= secondsAdjusted;
		}
	}

	timeoutAdvancesBall() {
		return (
			this.team[this.o].stat.ptsQtrs.length >= this.numPeriods &&
			this.t <= TIMEOUTS_STOP_CLOCK * 60
		);
	}

	doOutOfBounds(probOffenseRetainsBall: number) {
		this.isClockRunning = false;
		const offenseRetainsBall = Math.random() < probOffenseRetainsBall;
		if (this._pbpActive ?? this.playByPlay.active) {
			this.playByPlay.logEvent({
				type: "outOfBounds",
				on: offenseRetainsBall ? "defense" : "offense",
				t: offenseRetainsBall ? this.d : this.o,
				clock: this.t,
			});
		}
		return offenseRetainsBall ? "outOfBoundsDefense" : "outOfBoundsOffense";
	}

	getPossessionOutcome(clockFactor: ClockFactor): PossessionOutcome {
		const pbpActive = this._pbpActive ?? this.playByPlay.active;
		// If winning at end of game, just run out the clock
		if (clockFactor === "runOutClock") {
			this.advanceClockSeconds(Infinity);
			if (pbpActive) {
				this.playByPlay.logEvent({
					type: "endOfPeriod",
					t: this.o,
					clock: this.t,
					reason: "runOutClock",
				});
			}
			return "endOfPeriod";
		}

		const tipInFromOutOfBounds =
			this.t <= TIP_IN_ONLY_LIMIT && this.sideOutOfBounds();
		const lateGamePutBack =
			this.prevPossessionOutcome === "orb" && this.t < 1.5;

		// With not much time on the clock at the end of a quarter, possession might end with the clock running out
		if (this.t <= 6 && !tipInFromOutOfBounds) {
			// When lateGamePutBack is true, more likely to get a shot up
			if (
				this.t <= 0.1 ||
				Math.random() > (this.t / 8) ** (1 / (lateGamePutBack ? 12 : 6))
			) {
				const period = this.team[this.o].stat.ptsQtrs.length;
				const pointDifferential =
					this.team[this.o].stat.pts - this.team[this.d].stat.pts;
				this.advanceClockSeconds(Infinity);
				if (pbpActive) {
					this.playByPlay.logEvent({
						type: "endOfPeriod",
						t: this.o,
						clock: this.t,
						reason:
							clockFactor === "intentionalFoul"
								? "intentionalFoul"
								: period >= this.numPeriods && pointDifferential > 0
									? "runOutClock"
									: "noShot",
					});
				}
				return "endOfPeriod";
			}
		}

		const timeoutAdvancesBall = this.timeoutAdvancesBall();
		const possessionStartsInFrontcourt =
			this.prevPossessionOutcome === "orb" ||
			this.prevPossessionOutcome === "nonShootingFoul" ||
			(this.prevPossessionOutcome === "timeout" && timeoutAdvancesBall);

		if (
			!possessionStartsInFrontcourt &&
			timeoutAdvancesBall &&
			this.t < 120 &&
			this.timeouts[this.o] > 0
		) {
			const pointDifferential =
				this.team[this.o].stat.pts - this.team[this.d].stat.pts;
			let takeTimeout = false;
			if (pointDifferential === 0) {
				if (this.t <= 10) {
					takeTimeout = true;
				}
			} else if (pointDifferential < 0) {
				// If comeback is very unlikely, no point in taking a timeout
				let comebackAttempt = false;
				if (this.t > 60 && pointDifferential >= -21) {
					comebackAttempt = true;
				} else if (this.t > 30 && pointDifferential >= -18) {
					comebackAttempt = true;
				} else if (this.t > 20 && pointDifferential >= -15) {
					comebackAttempt = true;
				} else if (this.t > 10 && pointDifferential >= -12) {
					comebackAttempt = true;
				} else if (this.t > 5 && pointDifferential >= -9) {
					comebackAttempt = true;
				} else if (this.t > 2 && pointDifferential >= -6) {
					comebackAttempt = true;
				} else if (pointDifferential >= -3) {
					comebackAttempt = true;
				}

				if (comebackAttempt) {
					if (this.t < 10) {
						// If time is really low, definitely take a timeout to advance ball
						takeTimeout = true;
					} else if (this.t < 25 && this.isClockRunning) {
						// If time is somewhat low, definitely take a timeout to advance ball
						takeTimeout = true;
					} else if (this.t < 60 && this.isClockRunning) {
						// If time is a little low, sometimes take a timeout to advance ball
						if ((this.t - 25) / (60 - 25) < Math.random()) {
							takeTimeout = true;
						}
					}
				}
			}

			if (takeTimeout) {
				this.isClockRunning = false;
				this.timeouts[this.o] -= 1;
				if (this._pbpActive ?? this.playByPlay.active) {
					this.logTimeouts();
					this.playByPlay.logEvent({
						type: "timeout",
						clock: this.t,
						t: this.o,
						numLeft: this.timeouts[this.o],
						advancesBall: this.timeoutAdvancesBall(),
					});
				}
				return "timeout";
			}
		}

		// Simulate backcourt events, only if necessary
		if (!possessionStartsInFrontcourt) {
			// Turnover in backcourt? Actually for possessions starting in backcourt, currently this simulates
			if (this.t > 0.2 && Math.random() < this.probTov()) {
				let dt;
				if (this.t < 8 || clockFactor === "intentionalFoul") {
					dt = random.uniform(0.1, Math.min(this.t, 5));
				} else {
					dt = random.uniform(1, 8);
				}
				this.advanceClockSeconds(dt);
				return this.doTov();
			}

			// Offense loses ball out of bounds, but retains possession
			if (Math.random() < 0.01) {
				return this.doOutOfBounds(1);
			}
		}

		const shotPriorityContext = this.hasNeutralShotPriority()
			? null
			: this.getShotPriorityContext();
		const shooter = this.pickPlayer(
			"usage",
			this.o,
			1.25,
			undefined,
			shotPriorityContext?.adjustedWeights,
		);

		// Non-shooting foul?
		if (
			Math.random() <
				0.08 * (this._foulRateFactor ?? g.get("foulRateFactor")) ||
			clockFactor === "intentionalFoul"
		) {
			let dt;
			if (clockFactor === "intentionalFoul") {
				if (this.t < 8) {
					if (this.t <= 0.2 || (this.t < 1 && Math.random() > this.t)) {
						// Time ran out while trying to foul
						this.advanceClockSeconds(Infinity);
						if (this._pbpActive ?? this.playByPlay.active) {
							this.playByPlay.logEvent({
								type: "endOfPeriod",
								t: this.o,
								clock: this.t,
								reason: "intentionalFoul",
							});
						}
						return "endOfPeriod";
					}
					dt = random.uniform(0.1, Math.min(this.t - 0.2, 4));
				} else {
					dt = random.uniform(1, 5);
				}
			} else {
				if (this.t < 2) {
					dt = random.uniform(0, this.t);
				} else {
					dt = random.uniform(
						1,
						Math.min(this.t, SHOT_CLOCK - this.possessionLength),
					);
				}
			}
			this.advanceClockSeconds(dt);
			this.isClockRunning = false;

			// In the bonus? Checks offset by 1, because the foul counter won't increment until doPf is called below
			const numFoulsUntilBonus = this.getNumFoulsUntilBonus();
			const inBonus = numFoulsUntilBonus <= 1;

			if (this.t <= 0) {
				throw new Error("Clock at 0 for non-shooting foul");
			}

			if (inBonus) {
				this.doPf({ t: this.d, type: "pfBonus", shooter });
			} else {
				this.doPf({ t: this.d, type: "pfNonShooting" });
			}

			if (inBonus) {
				return this.doFt(shooter, 2);
			}

			return "nonShootingFoul";
		}

		// Time to advance ball to frontcourt
		if (!possessionStartsInFrontcourt) {
			const upperLimitMin =
				clockFactor === "catchUp" ? 1 : clockFactor === "maintainLead" ? 4 : 2;
			const min = Math.max(Math.min(this.t - 0.3, upperLimitMin), 0);
			const upperLimitMax =
				clockFactor === "catchUp" ? 4 : clockFactor === "maintainLead" ? 8 : 6;
			const max = Math.max(Math.min(this.t - 0.3, upperLimitMax), 0);
			const dt = random.uniform(min, max);
			this.advanceClockSeconds(dt);
		}

		// Shot!
		return this.doShot(
			shooter,
			clockFactor,
			possessionStartsInFrontcourt,
			tipInFromOutOfBounds,
			lateGamePutBack,
			shotPriorityContext,
		);
	}

	/**
	 * Probability of the current possession ending in a turnover.
	 *
	 * @return {number} Probability from 0 to 1.
	 */
	getBaseTurnoverProbability() {
		return boundProb(
			((this._turnoverFactor ?? g.get("turnoverFactor")) *
				(TEAM_TOV_BASE_COEFFICIENT *
					this.team[this.d].compositeRating.defense)) /
				(0.5 *
					(this.team[this.o].compositeRating.dribbling +
						this.team[this.o].compositeRating.passing)),
		);
	}

	getTurnoverProbabilities(
		shotPriorityContext = this.getShotPriorityContext(),
	) {
		const base = this.getBaseTurnoverProbability();
		const displacement = shotPriorityContext.teamDisplacement;
		const adjusted = boundProb(
			base * (1 + USAGE_TEAM_TOV_COEFFICIENT * displacement),
		);
		return { adjusted, base };
	}

	probTov() {
		if (this.hasNeutralShotPriority()) {
			return this.getBaseTurnoverProbability();
		}
		return this.getTurnoverProbabilities().adjusted;
	}

	/**
	 * Turnover.
	 *
	 * @return {string} Either "tov" or "stl" depending on whether the turnover was caused by a steal or not.
	 */
	doTov(pOverride?: PlayerGameSim) {
		const p = pOverride ?? this.pickTurnoverPlayer();
		this.recordStat(this.o, p, "tov");

		if (this.probStl() > Math.random()) {
			return this.doStl(p);
		}

		// Ball could go out of bounds on the turnover
		const outOfBounds = Math.random() < 0.3;
		if (outOfBounds) {
			this.isClockRunning = false;
		}

		if (this._pbpActive ?? this.playByPlay.active) {
			this.playByPlay.logEvent({
				type: "tov",
				t: this.o,
				pid: p.id,
				outOfBounds,
				clock: this.t,
			});
		}
		return outOfBounds ? "outOfBoundsOffense" : ("tov" as const);
	}

	pickTurnoverPlayer() {
		if (this.hasNeutralShotPriority()) {
			return this.pickPlayer("turnovers", this.o, 2);
		}
		const shotPriorityContext = this.getShotPriorityContext();
		const displacement = shotPriorityContext.teamDisplacement;
		if (
			!Number.isFinite(displacement) ||
			displacement <= SHOT_PRIORITY_SHARE_EPSILON
		) {
			return this.pickPlayer("turnovers", this.o, 2);
		}

		const officialWeights = this.ratingArray("turnovers", this.o, 2);
		const officialTotal = officialWeights.reduce(
			(sum, weight) => sum + weight,
			0,
		);
		const numPlayers = officialWeights.length;
		const officialShares =
			Number.isFinite(officialTotal) && officialTotal > 0
				? officialWeights.map((weight) => weight / officialTotal)
				: officialWeights.map(() => 1 / numPlayers);
		const excessShares = shotPriorityContext.players.map(
			(context) => context.excessShare / displacement,
		);
		const { adjusted, base } =
			this.getTurnoverProbabilities(shotPriorityContext);
		const extraFraction =
			adjusted > 0 ? Math.max(adjusted - base, 0) / adjusted : 0;
		const finishWeight = USAGE_EXTRA_TOV_FINISH_SHARE * extraFraction;
		const weights = officialShares.map(
			(officialShare, index) =>
				(1 - finishWeight) * officialShare +
				finishWeight * excessShares[index]!,
		);
		const total = weights.reduce((sum, weight) => sum + weight, 0);

		if (
			!Number.isFinite(total) ||
			total <= 0 ||
			weights.some((weight) => !Number.isFinite(weight) || weight < 0)
		) {
			return this.pickPlayer("turnovers", this.o, 2);
		}

		return this.pickPlayer("turnovers", this.o, 2, undefined, weights);
	}

	pickDefensiveReboundPlayer() {
		const playersOnCourt = this.playersOnCourt[this.d];
		const n = playersOnCourt.length;
		const weights = this._weightBuf ?? (this._weightBuf = []);
		const fastInit = this._fastInit === true;
		const lateFactor = fastInit
			? this.isLateGame()
				? this.elamActive
					? 2
					: 6 - this.t / 60
				: -1
			: -1;
		let total = 0;

		for (let i = 0; i < n; i++) {
			const p = playersOnCourt[i]!;
			const defensiveRebounding = p.compositeRating.defensiveRebounding ?? 0;
			const passing = p.compositeRating.passing ?? 0;

			// Some teams intentionally funnel easy defensive boards to players
			// who can immediately start the break. Keep that effect small so this
			// influences who gets credited with a DRB, not whether the team secures it.
			const outletBias = 0.85 + 0.35 * passing;
			let fat: number;
			if (fastInit) {
				let energy = p.stat.energy + 0.016;
				if (energy > 1) {
					energy = 1;
				}
				fat =
					lateFactor >= 0 ? (energy + lateFactor) / (1 + lateFactor) : energy;
			} else {
				fat = this.fatigue(p.stat.energy);
			}

			const w = (defensiveRebounding * outletBias * fat) ** 3;
			weights[i] = w;
			total += w;
		}

		if (total <= 0) {
			return random.choice(playersOnCourt);
		}

		const floor = 0.05 * total;
		let adjustedTotal = 0;
		for (let i = 0; i < n; i++) {
			let w = weights[i]!;
			if (w < floor) {
				w = floor;
				weights[i] = w;
			}
			adjustedTotal += w;
		}

		let runningSum = 0;
		const rand = Math.random() * adjustedTotal;
		for (let i = 0; i < n; i++) {
			runningSum += weights[i]!;
			if (rand < runningSum) {
				return playersOnCourt[i]!;
			}
		}

		return playersOnCourt[0]!;
	}

	/**
	 * Probability that a turnover occurring in this possession is a steal.
	 *
	 * @return {number} Probability from 0 to 1.
	 */
	probStl() {
		return boundProb(
			(this._stealFactor ?? g.get("stealFactor")) *
				((TEAM_STEAL_CONDITIONAL_COEFFICIENT *
					this.team[this.d].compositeRating.defensePerimeter) /
					(0.5 *
						(this.team[this.o].compositeRating.dribbling +
							this.team[this.o].compositeRating.passing))),
		);
	}

	/**
	 * Steal.
	 *
	 * @return {string} Currently always returns "stl".
	 */
	doStl(pStoleFrom: PlayerGameSim) {
		// Ball could go out of bounds on the steal
		const outOfBounds = Math.random() < 0.1;
		if (outOfBounds) {
			this.isClockRunning = false;
		}

		const p = this.pickPlayer("stealing", this.d, 4);
		this.recordStat(this.d, p, "stl");
		if (this._pbpActive ?? this.playByPlay.active) {
			this.playByPlay.logEvent({
				type: "stl",
				t: this.d,
				pid: p.id,
				pidTov: pStoleFrom.id,
				outOfBounds,
				clock: this.t,
			});
		}
		return outOfBounds ? "outOfBoundsOffense" : ("stl" as const);
	}

	sideOutOfBounds() {
		return (
			this.prevPossessionOutcome === "nonShootingFoul" ||
			(this.prevPossessionOutcome === "timeout" &&
				this.timeoutAdvancesBall()) ||
			this.prevPossessionOutcome === "outOfBoundsDefense" ||
			this.prevPossessionOutcome === "outOfBoundsOffense"
		);
	}

	getShotInfo({
		currentFatigue,
		lateGamePutBack,
		p,
		passer,
		shotPriorityContext,
		tipInFromOutOfBounds,
		putBack,
	}: {
		currentFatigue: number;
		lateGamePutBack: boolean;
		p: PlayerGameSim;
		passer: PlayerGameSim | undefined;
		shotPriorityContext?: ShotPriorityContext | null;
		tipInFromOutOfBounds: boolean;
		putBack: boolean;
	}) {
		let shootingThreePointerScaled = p.compositeRating.shootingThreePointer;

		// Too many players shooting 3s at the high end - scale 0.55-1.0 to 0.55-0.85
		if (shootingThreePointerScaled > 0.55) {
			shootingThreePointerScaled =
				0.55 + (shootingThreePointerScaled - 0.55) * (0.3 / 0.45);
		}

		// Too many players shooting 3s at the low end - scale 0.35-0.45 to 0.1-0.45, and 0-0.35 to 0-0.1
		let shootingThreePointerScaled2 = shootingThreePointerScaled;
		if (shootingThreePointerScaled2 < 0.35) {
			shootingThreePointerScaled2 =
				0 + shootingThreePointerScaled2 * (0.1 / 0.35);
		} else if (shootingThreePointerScaled2 < 0.45) {
			shootingThreePointerScaled2 =
				0.1 + (shootingThreePointerScaled2 - 0.35) * (0.35 / 0.1);
		}

		// In some situations (4th quarter late game situations depending on score, and last second heaves in other quarters) players shoot more 3s
		const diff = this.team[this.d].stat.pts - this.team[this.o].stat.pts;
		const quarter = this.team[this.o].stat.ptsQtrs.length;
		const forceThreePointer =
			(diff >= 3 &&
				diff <= 10 &&
				this.t <= 10 &&
				quarter >= this.numPeriods &&
				Math.random() > this.t / 60) ||
			(quarter < this.numPeriods &&
				this.t < 2 &&
				this.possessionLength <= 3 &&
				!this.sideOutOfBounds());

		const rushed = this.t < 2 && this.possessionLength < 6;

		if (this.t <= 0) {
			throw new Error("Clock at 0 when a shot is taken");
		}

		// Pick the type of shot and store the success rate (with no defense) in probMake and the probability of an and one in probAndOne
		let probAndOne;
		let probMake;
		let probMissAndFoul;
		let type: ShotType;
		let fgaLogType: FgaType | "fgaTpFake" | "fgaTp" | "fgaTipIn";
		if (tipInFromOutOfBounds && passer !== undefined) {
			fgaLogType = "fgaTipIn";
			type = "tipIn";
			probMissAndFoul = 0.02;
			probMake = 0.1 + p.compositeRating.shootingAtRim * 0.1;
			probAndOne = 0.01;
		} else if (putBack) {
			type = "putBack";
			fgaLogType = "fgaPutBack";
			probMissAndFoul = 0.37;
			probMake = p.compositeRating.shootingAtRim * 0.41 + 0.54;
			probAndOne = 0.25;

			if (lateGamePutBack) {
				probMissAndFoul *= 0.75;
				probMake *= 0.75;
				probAndOne *= 0.75;
			}
		} else if (
			forceThreePointer ||
			Math.random() <
				(p.basketballOffense?.three ?? 0.67 * shootingThreePointerScaled2) *
					(this._threePointTendencyFactor ?? g.get("threePointTendencyFactor"))
		) {
			// Three pointer
			type = "threePointer";
			fgaLogType =
				(this._threePointers ?? g.get("threePointers"))
					? "fgaTp"
					: "fgaTpFake";
			probMissAndFoul = 0.02;
			probMake = shootingThreePointerScaled * 0.3 + 0.36;
			probAndOne = 0.01;

			// Better shooting in the ASG, why not?
			if (this.allStarGame) {
				probMake += 0.02;
			}
			probMake *=
				this._threePointAccuracyFactor ?? g.get("threePointAccuracyFactor");
		} else {
			const r1 = 0.8 * Math.random() * p.compositeRating.shootingMidRange;
			const r2 =
				Math.random() *
				(p.compositeRating.shootingAtRim +
					this.synergyFactor *
						(this.team[this.o].synergy.off - this.team[this.d].synergy.def)); // Synergy makes easy shots either more likely or less likely

			const r3 =
				Math.random() *
				(p.compositeRating.shootingLowPost +
					this.synergyFactor *
						(this.team[this.o].synergy.off - this.team[this.d].synergy.def)); // Synergy makes easy shots either more likely or less likely

			const mix = p.basketballOffense?.mix;
			const choice = mix ? Math.random() : undefined;
			if (choice !== undefined && mix ? choice >= mix[0] + mix[1] : r1 > r2 && r1 > r3) {
				// Two point jumper
				type = "midRange";
				fgaLogType = "fgaMidRange";
				probMissAndFoul = 0.07;
				probMake = p.compositeRating.shootingMidRange * 0.32 + 0.42;
				probAndOne = 0.05;
			} else if (choice !== undefined && mix ? choice < mix[0] : r2 > r3) {
				// Dunk, fast break or half court
				type = "atRim";
				fgaLogType = "fgaAtRim";
				probMissAndFoul = 0.37;
				probMake = p.compositeRating.shootingAtRim * 0.41 + 0.54;
				probAndOne = 0.25;
			} else {
				// Post up
				fgaLogType = "fgaLowPost";
				type = "lowPost";
				probMissAndFoul = 0.33;
				probMake = p.compositeRating.shootingLowPost * 0.32 + 0.34;
				probAndOne = 0.15;
			}
			// Better shooting in the ASG, why not?
			if (this.allStarGame) {
				probMake += 0.1;
			}

			const finishing = type === "midRange" ? 0 : p.basketballFinishing?.[type] ?? 0;
			probMake += (p.basketballOffense?.make?.[type] ?? 0) + finishing;
			probMake *=
				this._twoPointAccuracyFactor ?? g.get("twoPointAccuracyFactor");
		}

		if (
			p.basketballOffense &&
			!tipInFromOutOfBounds &&
			!putBack &&
			!forceThreePointer &&
			!this.allStarGame
		) {
			const phase = g.get("phase");
			if (phase === PHASE.REGULAR_SEASON || phase === PHASE.AFTER_TRADE_DEADLINE) {
				p.stat.chN = (p.stat.chN ?? 0) + 1;
				p.stat.ch3 = (p.stat.ch3 ?? 0) + Number(type === "threePointer");
			}
		}

		let blocked;
		if (this.probBlk() > Math.random()) {
			blocked = true;
		} else {
			blocked = false;

			let foulFactor =
				0.65 *
				(p.compositeRating.drawingFouls / 0.5) ** 2 *
				(this._foulRateFactor ?? g.get("foulRateFactor"));

			if (this.allStarGame) {
				foulFactor *= 0.4;
			}

			const calibratedFoul = p.basketballOffense?.shootingFoul;
			const isTwoPointZone = type === "atRim" || type === "lowPost" || type === "midRange";
			const shotFoulFactor =
				calibratedFoul === undefined
					? 1
					: (isTwoPointZone ? 0.886 : 1) * calibratedFoul;
			probMissAndFoul *= foulFactor * shotFoulFactor;
			probAndOne *= foulFactor * shotFoulFactor;
			probMake =
				(probMake -
					0.25 * this.team[this.d].compositeRating.defense +
					this.synergyFactor *
						(this.team[this.o].synergy.off - this.team[this.d].synergy.def)) *
				currentFatigue;

			if (!tipInFromOutOfBounds) {
				// Adjust probMake for end of quarter situations, where shot quality will be lower without much time
				if (rushed) {
					probMake *= Math.sqrt(this.possessionLength / 8);
				}

				// Assisted shots are easier
				if (passer !== undefined) {
					probMake += 0.025;
				}
			}

			if (
				type === "atRim" ||
				type === "lowPost" ||
				type === "midRange" ||
				type === "threePointer"
			) {
				const incrementalFraction =
					shotPriorityContext === null
						? 0
						: this.getPlayerShotPriorityContext(p, shotPriorityContext).incrementalFraction;
				const adjusted = applyUsageMarginalShotQuality({
					probAndOne,
					probMake,
					probMissAndFoul,
					incrementalFraction,
					penalty:
						type === "threePointer"
							? USAGE_MARGINAL_MAKE_PENALTY_3P
							: USAGE_MARGINAL_MAKE_PENALTY_2P,
				});
				probMake = adjusted.probMake;
				probAndOne = adjusted.probAndOne;
				probMissAndFoul = adjusted.probMissAndFoul;
			}
		}

		return {
			blocked,
			desperation: forceThreePointer || rushed,
			fgaLogType,
			probAndOne,
			probMake,
			probMissAndFoul,
			type,
		};
	}

	doShot(
		p: PlayerGameSim,
		clockFactor: ClockFactor,
		possessionStartsInFrontcourt: boolean,
		tipInFromOutOfBounds: boolean,
		lateGamePutBack: boolean,
		shotPriorityContext?: ShotPriorityContext | null,
	) {
		const putBack = lateGamePutBack; // Eventually use this in more situations

		// If it's a putback, override shooter selection with whoever got the last offensive rebound
		if (putBack && this.lastOrbPlayer !== undefined) {
			p = this.lastOrbPlayer;
		}

		const currentFatigue = this.fatigue(p.stat.energy);

		// Is this an "assisted" attempt (i.e. an assist will be recorded if it's made)
		let passer: PlayerGameSim | undefined;
		if (
			(tipInFromOutOfBounds ||
				(this.t > 1 && this.probAst() > Math.random())) &&
			!putBack &&
			this.numPlayersOnCourt > 1
		) {
			passer = this.pickPlayer("passing", this.o, 10, p);
		}

		// Ball is already in frontcourt. How long until the shot goes up?
		let lowerLimit = Math.min(this.t / 2, 2);
		let upperLimit = Math.min(SHOT_CLOCK - this.possessionLength, this.t - 0.1);
		if (upperLimit < 0) {
			lowerLimit = 0;
			upperLimit = 0;
		}

		// Time from the ball being in the frontcourt to a shot
		let dt;
		if (tipInFromOutOfBounds) {
			dt = 0;
		} else if (putBack) {
			dt = random.uniform(Math.min(this.t, 0.1), Math.min(this.t, 1));
		} else if (this.t <= 0.3) {
			dt = random.uniform(0, upperLimit);
		} else if (this.t < 1) {
			// Less than 1 second left
			dt = random.uniform(0.2, upperLimit);
		} else if (lowerLimit > upperLimit) {
			// Less than 2 seconds left
			dt = random.uniform(0.5, upperLimit);
		} else if (upperLimit - lowerLimit < 4) {
			// Due to being near the end of the quarter, upperLimit and lowerLimit are close
			dt = random.uniform(lowerLimit, upperLimit);
		} else {
			const mean =
				clockFactor === "catchUp"
					? 5
					: clockFactor === "maintainLead"
						? 12
						: 6.25;

			dt = random.truncGauss(mean, 5, lowerLimit, upperLimit);
		}
		this.advanceClockSeconds(dt);

		// Turnovers for possessions that start in the frontcourt only (other turnovers are already handled above for the entire possession, although I guess it'd be better to do it here)
		if (possessionStartsInFrontcourt) {
			if (Math.random() < this.probTov()) {
				let pTurnover;
				if (tipInFromOutOfBounds) {
					pTurnover = passer;
				} else if (putBack) {
					pTurnover = p;
				}
				return this.doTov(pTurnover);
			}

			// Offense loses ball out of bounds, but retains possession
			if (Math.random() < 0.01) {
				return this.doOutOfBounds(1);
			}
		}

		const {
			blocked,
			desperation,
			fgaLogType,
			probAndOne,
			probMake,
			probMissAndFoul,
			type,
		} = this.getShotInfo({
			currentFatigue,
			lateGamePutBack,
			p,
			passer,
			shotPriorityContext,
			tipInFromOutOfBounds,
			putBack,
		});

		if (this._pbpActive ?? this.playByPlay.active) {
			const baseLogInformation = {
				t: this.o,
				pid: p.id,
				clock: this.t,
			};
			if (
				fgaLogType === "fgaLowPost" ||
				fgaLogType === "fgaMidRange" ||
				fgaLogType === "fgaAtRim"
			) {
				this.playByPlay.logEvent({
					...baseLogInformation,
					type: fgaLogType,
				});
			} else if (fgaLogType === "fgaTp" || fgaLogType === "fgaTpFake") {
				this.playByPlay.logEvent({
					...baseLogInformation,
					type: fgaLogType,
					desperation,
				});
			} else if (fgaLogType === "fgaTipIn" && passer !== undefined) {
				this.playByPlay.logEvent({
					...baseLogInformation,
					type: fgaLogType,
					pidPass: passer.id,
				});
			}
		}
		if (blocked) {
			return this.doBlk(p, type); // orb or drb
		}

		const advanceClock = () => {
			if (!this.isClockRunning) {
				// Time between shot and foul being called, rarely
				if (Math.random() < 0.1) {
					this.advanceClockSeconds(random.uniform(0, 0.2));
				}
				return;
			}

			// Time between the shot being released and the shot being decided (either make or miss, not including time to rebound)
			this.advanceClockSeconds(
				random.uniform(
					...((type === "atRim" || type === "tipIn" || type === "putBack"
						? [0.2, 0.5]
						: type === "lowPost"
							? [0.7, 1.1]
							: type === "midRange"
								? [0.9, 1.3]
								: [1.2, 1.9]) as [number, number]),
				),
			);
		};

		// Make
		if (probMake > Math.random()) {
			const andOne = probAndOne > Math.random();
			if (andOne) {
				this.isClockRunning = false;
			}
			advanceClock();
			return this.doFg(p, passer, type, andOne);
		}

		// Miss, but fouled
		if (probMissAndFoul > Math.random()) {
			this.isClockRunning = false;
			advanceClock();
			const threePointer =
				type === "threePointer" &&
				(this._threePointers ?? g.get("threePointers"));

			this.doPf({
				t: this.d,
				type: threePointer ? "pfTP" : "pfFG",
				shooter: p,
			});

			if (threePointer) {
				return this.doFt(p, 3);
			}

			return this.doFt(p, 2);
		}

		// Miss
		advanceClock();
		this.recordStat(this.o, p, "fga");
		let fgMissLogType: FgMissType | undefined;
		if (type === "tipIn") {
			this.recordStat(this.o, p, "fgaAtRim");
			fgMissLogType = "missTipIn";
		} else if (type === "putBack") {
			this.recordStat(this.o, p, "fgaAtRim");
			fgMissLogType = "missPutBack";
		} else if (type === "atRim") {
			this.recordStat(this.o, p, "fgaAtRim");
			fgMissLogType = "missAtRim";
		} else if (type === "lowPost") {
			this.recordStat(this.o, p, "fgaLowPost");
			fgMissLogType = "missLowPost";
		} else if (type === "midRange") {
			this.recordStat(this.o, p, "fgaMidRange");
			fgMissLogType = "missMidRange";
		} else if (type === "threePointer") {
			this.recordStat(this.o, p, "tpa");
			fgMissLogType = "missTp";
		} else {
			throw new Error(`Should never happen ${fgMissLogType}`);
		}

		if (this._pbpActive ?? this.playByPlay.active) {
			this.playByPlay.logEvent({
				type: fgMissLogType,
				t: this.o,
				pid: p.id,
				clock: this.t,
			});
		}

		return this.doReb();
	}

	/**
	 * Probability that a shot taken this possession is blocked.
	 *
	 * @return {number} Probability from 0 to 1.
	 */
	probBlk() {
		return (
			(this._blockFactor ?? g.get("blockFactor")) *
			0.2 *
			this.team[this.d].compositeRating.blocking ** 2
		);
	}

	/**
	 * Blocked shot.
	 *
	 * @param {number} shooter Integer from 0 to 4 representing the index of this.playersOnCourt[this.o] for the shooting player.
	 * @return {string} Output of this.doReb.
	 */
	doBlk(p: PlayerGameSim, type: ShotType) {
		this.recordStat(this.o, p, "ba");
		this.recordStat(this.o, p, "fga");

		if (type === "atRim" || type === "tipIn" || type === "putBack") {
			this.recordStat(this.o, p, "fgaAtRim");
		} else if (type === "lowPost") {
			this.recordStat(this.o, p, "fgaLowPost");
		} else if (type === "midRange") {
			this.recordStat(this.o, p, "fgaMidRange");
		} else if (type === "threePointer") {
			this.recordStat(this.o, p, "tpa");
		}

		const p2 = this.pickPlayer("blocking", this.d, 10);
		this.recordStat(this.d, p2, "blk");
		let blockLogType: BlockType | undefined;
		if (type === "tipIn") {
			blockLogType = "blkTipIn";
		} else if (type === "putBack") {
			blockLogType = "blkPutBack";
		} else if (type === "lowPost") {
			blockLogType = "blkLowPost";
		} else if (type === "midRange") {
			blockLogType = "blkMidRange";
		} else if (type === "threePointer") {
			blockLogType = "blkTp";
		} else if (type === "atRim") {
			blockLogType = "blkAtRim";
		} else {
			throw new Error(`Should never happen ${type}`);
		}
		if (this._pbpActive ?? this.playByPlay.active) {
			this.playByPlay.logEvent({
				type: blockLogType,
				t: this.d,
				pid: p2.id,
				clock: this.t,
			});
		}
		return this.doReb();
	}

	/**
	 * Field goal.
	 *
	 * Simulate a successful made field goal.
	 *
	 * @param {number} shooter Integer from 0 to 4 representing the index of this.playersOnCourt[this.o] for the shooting player.
	 * @param {number} shooter Integer from 0 to 4 representing the index of this.playersOnCourt[this.o] for the passing player, who will get an assist. -1 if no assist.
	 * @param {number} type 2 for a two pointer, 3 for a three pointer.
	 * @return {string} fg, orb, or drb (latter two are for and ones)
	 */
	doFg(
		p: PlayerGameSim,
		passer: PlayerGameSim | undefined,
		type: ShotType,
		andOne: boolean = false,
	) {
		const pid = p.id;
		this.recordStat(this.o, p, "fga");
		this.recordStat(this.o, p, "fg");
		this.recordStat(this.o, p, "pts", 2); // 2 points for 2's

		let fouler;
		if (andOne) {
			fouler = this.pickPlayer("fouling", this.d, 1);
		}

		let fgMakeLogType: FgMakeType | undefined;
		if (type === "tipIn") {
			this.recordStat(this.o, p, "fgaAtRim");
			this.recordStat(this.o, p, "fgAtRim");
			fgMakeLogType = andOne ? "fgTipInAndOne" : "fgTipIn";
		} else if (type === "putBack") {
			this.recordStat(this.o, p, "fgaAtRim");
			this.recordStat(this.o, p, "fgAtRim");
			fgMakeLogType = andOne ? "fgPutBackAndOne" : "fgPutBack";
		} else if (type === "atRim") {
			this.recordStat(this.o, p, "fgaAtRim");
			this.recordStat(this.o, p, "fgAtRim");
			fgMakeLogType = andOne ? "fgAtRimAndOne" : "fgAtRim";
		} else if (type === "lowPost") {
			this.recordStat(this.o, p, "fgaLowPost");
			this.recordStat(this.o, p, "fgLowPost");
			fgMakeLogType = andOne ? "fgLowPostAndOne" : "fgLowPost";
		} else if (type === "midRange") {
			this.recordStat(this.o, p, "fgaMidRange");
			this.recordStat(this.o, p, "fgMidRange");
			fgMakeLogType = andOne ? "fgMidRangeAndOne" : "fgMidRange";
		} else if (type === "threePointer") {
			if (this._threePointers ?? g.get("threePointers")) {
				this.recordStat(this.o, p, "pts"); // Extra point for 3's
			}
			this.recordStat(this.o, p, "tpa");
			this.recordStat(this.o, p, "tp");
			fgMakeLogType = andOne ? "tpAndOne" : "tp";
		} else {
			throw new Error(`Should never happen ${type}`);
		}
		if (passer !== undefined) {
			this.recordStat(this.o, passer, "ast");
		}

		const pbpActive = this._pbpActive ?? this.playByPlay.active;
		if (
			fgMakeLogType === "fgAtRimAndOne" ||
			fgMakeLogType === "fgAtRim"
		) {
			// Randomly pick a name to be dunked on
			const pidDefense =
				fouler?.id ?? this.pickPlayer("blocking", this.d, 5).id;

			if (pbpActive) {
				this.playByPlay.logEvent({
					t: this.o,
					pid,
					clock: this.t,
					pidFoul: fouler?.id,
					type: fgMakeLogType,
					pidDefense,
					pidAst: passer?.id,
				});
			}
		} else if (pbpActive) {
			const baseLogInformation = {
				t: this.o,
				pid,
				clock: this.t,
				pidFoul: fouler?.id,
			};
			if (fgMakeLogType === "fgPutBackAndOne" || fgMakeLogType === "fgPutBack") {
				this.playByPlay.logEvent({
					...baseLogInformation,
					type: fgMakeLogType,
				});
			} else {
				this.playByPlay.logEvent({
					...baseLogInformation,
					type: fgMakeLogType,
					pidAst: passer?.id,
				});
			}
		}
		this.recordLastScore(this.o, p, type);

		if (andOne && !this.elamDone) {
			this.doPf({ t: this.d, type: "pfAndOne", shooter: p, fouler });
			return this.doFt(p, 1); // fg, orb, or drb
		}

		// In the last 2 minutes of a period, stop clock after made FG
		if (this.t <= 2 * 60) {
			this.isClockRunning = false;
		}

		return "fg";
	}

	/**
	 * Probability that a shot taken this possession is assisted.
	 *
	 * @return {number} Probability from 0 to 1.
	 */
	probAst() {
		return (
			((0.6 * (2 + this.team[this.o].compositeRating.passing)) /
				(2 + this.team[this.d].compositeRating.defense)) *
			(this._assistFactor ?? g.get("assistFactor"))
		);
	}

	// This runs before an overtime period is played, so all these shots lead to another overtime period, not the end of the game
	checkGameTyingShot() {
		// can assume that the last scoring play tied the game
		const play = this.lastScoringPlay.at(-1);

		if (!play || this.elamActive) {
			return;
		}

		let shotType = "a basket";

		switch (play.type) {
			case "atRim":
			case "tipIn":
			case "putBack":
			case "lowPost":
			case "midRange":
				break;

			case "threePointer":
				shotType = "a three-pointer";
				break;

			case "ft": {
				shotType = "a free throw";

				const prevPlay = this.lastScoringPlay.at(-2);
				if (play && prevPlay) {
					if (prevPlay.team === play.team) {
						switch (prevPlay.type) {
							case "atRim":
							case "tipIn":
							case "putBack":
							case "lowPost":
							case "midRange":
								shotType = "a three-point play";
								break;

							case "threePointer":
								shotType = "a four-point play";
								break;

							case "ft":
								if (
									this.lastScoringPlay.at(-3)?.team === play.team &&
									this.lastScoringPlay.at(-3)?.type === "ft"
								) {
									shotType = "three free throws";
								} else {
									shotType = "two free throws";
								}

								break;

							default:
						}
					}
				}

				break;
			}

			default:
		}

		const team = this.team[play.team];
		const p = play.player;
		let eventText = `<a href="${helpers.leagueUrl(["player", p.id])}">${
			p.name
		}</a> made ${shotType}`;

		if (play.time > 0) {
			eventText += ` with ${formatClock(play.time)} seconds remaining`;
		} else {
			eventText +=
				play.type === "ft" ? " with no time on the clock" : " at the buzzer";
		}

		eventText += ` to force ${helpers.overtimeCounter(
			this.team[0].stat.ptsQtrs.length - this.numPeriods + 1,
		)} overtime`;
		this.clutchPlays.push({
			text: eventText,
			showNotification: team.id === g.get("userTid"),
			pids: [p.id],
			tids: [team.id],
		});
	}

	// This runs after the game ends (except shootout) so it could be a game-tying shot if the game will end in a tie or shootout
	checkGameWinner() {
		if (this.lastScoringPlay.length === 0) {
			return;
		}

		const winner = getWinner([this.team[0].stat, this.team[1].stat])!;
		const loser = winner === 0 ? 1 : 0;
		const finalMargin =
			winner === -1
				? 0
				: this.team[winner].stat.pts - this.team[loser].stat.pts;
		let margin = finalMargin;

		// work backwards from last scoring plays, check if any resulted in a tie-break or lead change
		let pts = 0;
		let shotType = "basket";
		for (let i = this.lastScoringPlay.length - 1; i >= 0; i--) {
			const play = this.lastScoringPlay[i]!;

			switch (play.type) {
				case "atRim":
				case "tipIn":
				case "putBack":
				case "lowPost":
				case "midRange":
					pts = 2;
					break;

				case "threePointer":
					shotType = "three-pointer";
					pts = 3;
					break;

				case "ft":
					// Special handling for free throws
					shotType = "free throw";

					if (i > 0) {
						const prevPlay = this.lastScoringPlay[i - 1]!;

						if (prevPlay.team === play.team) {
							switch (prevPlay.type) {
								// cases where the basket ties the game, and the and-one wins it
								case "atRim":
								case "tipIn":
								case "putBack":
								case "lowPost":
								case "midRange":
									shotType = "three-point play";
									break;

								case "threePointer":
									shotType = "four-point play";
									break;

								default:
							}
						}
					}

					pts = 1;
					break;

				default:
			}

			margin -= winner === -1 || play.team === winner ? pts : -pts;

			if (margin <= 0) {
				const team = this.team[play.team];
				const p = play.player;

				const winningOrTying = winner === -1 ? "game-tying" : "game-winning";

				let eventText = `<a href="${helpers.leagueUrl([
					"player",
					p.id,
				])}">${p.name}</a> made a ${winningOrTying} ${shotType}`;

				if (!this.elamActive) {
					if (play.time > 0) {
						eventText += ` with ${formatClock(play.time)} seconds remaining`;
					} else {
						eventText +=
							play.type === "ft"
								? " with no time on the clock"
								: " at the buzzer";
					}
				}

				if (winner === -1 && this.shootoutRounds > 0) {
					eventText += " to force a shootout";
				}

				this.clutchPlays.push({
					text: eventText,
					showNotification: team.id === g.get("userTid"),
					pids: [p.id],
					tids: [team.id],
				});
				return;
			}
		}
	}

	recordLastScore(teamnum: TeamNum, playernum: PlayerGameSim, type: ShotType) {
		// only record plays in the fourth quarter or overtime...
		if (this.team[0].stat.ptsQtrs.length < this.numPeriods) {
			return;
		}

		// ...in the last 24 seconds...
		if (this.t > 24) {
			return;
		}

		// ...when the lead is 3 or less
		if (Math.abs(this.team[0].stat.pts - this.team[1].stat.pts) > 4) {
			return;
		}

		const currPlay = {
			team: teamnum,
			player: playernum,
			type,
			time: this.t,
		};

		if (!this.lastScoringPlay[0]) {
			this.lastScoringPlay.push(currPlay);
		} else {
			const lastPlay = this.lastScoringPlay[0];

			if (lastPlay.time !== currPlay.time) {
				this.lastScoringPlay = [];
			}

			this.lastScoringPlay.push(currPlay);
		}
	}

	doFt(p: PlayerGameSim, amount: number) {
		// 95% max, a 75 FT rating gets you 90%, and a 25 FT rating gets you 60%
		const ftp = helpers.bound(
			(this._ftAccuracyFactor ?? g.get("ftAccuracyFactor")) *
				p.compositeRating.shootingFT *
				0.6 +
				0.45,
			0,
			0.95,
		);
		const pbpActive = this._pbpActive ?? this.playByPlay.active;

		let outcome: PossessionOutcome | undefined;

		for (let i = 0; i < amount; i++) {
			this.recordStat(this.o, p, "fta");

			if (Math.random() < ftp) {
				// Between 60% and 90%
				this.recordStat(this.o, p, "ft");
				this.recordStat(this.o, p, "pts");
				if (pbpActive) {
					this.playByPlay.logEvent({
						type: "ft",
						t: this.o,
						pid: p.id,
						clock: this.t,
					});
				}
				outcome = "ft";
				this.recordLastScore(this.o, p, "ft");

				if (this.elamDone) {
					break;
				}
			} else {
				if (pbpActive) {
					this.playByPlay.logEvent({
						type: "missFt",
						t: this.o,
						pid: p.id,
						clock: this.t,
					});
				}
				outcome = undefined;
			}
		}

		if (outcome === "ft") {
			this.isClockRunning = false;
		} else {
			this.isClockRunning = true;
			outcome = this.doReb();
		}

		return outcome;
	}

	/**
	 * Personal foul.
	 *
	 * @param {number} t Team (0 or 1, this.o or this.d).
	 */
	doPf(
		info:
			| {
					t: TeamNum;
					type: "pfNonShooting";
					shooter?: undefined;
					fouler?: PlayerGameSim;
			  }
			| {
					t: TeamNum;
					type: "pfBonus" | "pfFG" | "pfTP" | "pfAndOne";
					shooter: PlayerGameSim;
					fouler?: PlayerGameSim;
			  },
	) {
		const t = info.t;
		const p = info.fouler ?? this.pickPlayer("fouling", t, 1);
		this.recordStat(t, p, "pf");
		const pbpActive = this._pbpActive ?? this.playByPlay.active;

		// pfAndOne is handled in the shot event
		if (pbpActive && info.type !== "pfAndOne") {
			const baseLogInformation = {
				t,
				pid: p.id,
				clock: this.t,
			};
			if (info.type === "pfNonShooting") {
				this.playByPlay.logEvent({
					...baseLogInformation,
					type: info.type,
				});
			} else {
				this.playByPlay.logEvent({
					...baseLogInformation,
					type: info.type,
					pidShooting: info.shooter.id,
				});
			}
		}

		// Foul out
		const foulsNeededToFoulOut =
			this._foulsNeededToFoulOut ?? g.get("foulsNeededToFoulOut");
		if (foulsNeededToFoulOut > 0 && p.stat.pf >= foulsNeededToFoulOut) {
			if (pbpActive) {
				this.playByPlay.logEvent({
					type: "foulOut",
					t,
					pid: p.id,
					clock: this.t,
				});
			}

			// Force substitutions now
			this.updatePlayersOnCourt({
				shooter: info.shooter,
			});
			this.updateSynergy();
		}

		this.foulsThisQuarter[t] += 1;

		if (this.t <= 2 * 60) {
			this.foulsLastTwoMinutes[t] += 1;
		}
	}

	doReb() {
		let p;

		if (this.t === 0) {
			return "endOfPeriod";
		}

		this.advanceClockSeconds(random.uniform(0.1, 0.7));

		if (this.t === 0) {
			return "endOfPeriod";
		}

		if (Math.random() < 0.1) {
			return this.doOutOfBounds(0.1);
		}

		const pbpActive = this._pbpActive ?? this.playByPlay.active;
		if (
			(0.75 * (2 + this.team[this.d].compositeRating.defensiveRebounding)) /
				((this._orbFactor ?? g.get("orbFactor")) *
					(2 + this.team[this.o].compositeRating.offensiveRebounding)) >
			Math.random()
		) {
			p = this.pickDefensiveReboundPlayer();
			this.recordStat(this.d, p, "drb");
			if (pbpActive) {
				this.playByPlay.logEvent({
					type: "drb",
					t: this.d,
					pid: p.id,
					clock: this.t,
				});
			}
			return "drb" as const;
		}

		this.lastOrbPlayer = this.pickPlayer("offensiveRebounding", this.o, 5);
		p = this.lastOrbPlayer;
		this.recordStat(this.o, p, "orb");
		if (pbpActive) {
			this.playByPlay.logEvent({
				type: "orb",
				t: this.o,
				pid: p.id,
				clock: this.t,
			});
		}
		return "orb" as const;
	}

	/**
	 * Generate an array of composite ratings.
	 *
	 * @param {string} rating Key of this.team[t].player[p].compositeRating to use.
	 * @param {number} t Team (0 or 1, this.or or this.d).
	 * @param {number=} power Power that the composite rating is raised to after the components are linearly combined by  the weights and scaled from 0 to 1. This can be used to introduce nonlinearities, like making a certain stat more uniform (power < 1) or more unevenly distributed (power > 1) or making a composite rating an inverse (power = -1). Default value is 1.
	 * @return {Array.<number>} Array of composite ratings of the players on the court for the given rating and team.
	 */
	private fillRatingArray(
		rating: CompositeRating,
		t: TeamNum,
		power: number,
		out: number[],
	) {
		const playersOnCourt = this.playersOnCourt[t];
		const n = playersOnCourt.length;
		const fastInit = this._fastInit === true;
		const lateFactor = fastInit
			? this.isLateGame()
				? this.elamActive
					? 2
					: 6 - this.t / 60
				: -1
			: -1;

		if (rating === "usage" && power === 1.25) {
			const fatigueBuf = this._fatigueBuf ?? (this._fatigueBuf = []);
			for (let i = 0; i < n; i++) {
				const p = playersOnCourt[i]!;
				if (fastInit) {
					let energy = p.stat.energy + 0.016;
					if (energy > 1) {
						energy = 1;
					}
					fatigueBuf[i] =
						lateFactor >= 0 ? (energy + lateFactor) / (1 + lateFactor) : energy;
				} else {
					fatigueBuf[i] = this.fatigue(p.stat.energy);
				}
			}
			fillUsageWeightsInto(playersOnCourt, fatigueBuf, out);
			return n;
		}

		const isUsage = rating === "usage";
		const isFouling = rating === "fouling";
		const foulLimit = isFouling ? this.getFoulTroubleLimit() : 0;
		let total = 0;

		for (let i = 0; i < n; i++) {
			const p = playersOnCourt[i]!;
			let compositeRating = p.compositeRating[rating];

			if (isUsage) {
				compositeRating *= p.usageBias ?? 1;
			}

			if (isFouling) {
				const pf = p.stat.pf;
				if (pf === foulLimit - 1) {
					compositeRating *= 0.8;
				} else if (pf === foulLimit) {
					compositeRating *= 0.5;
				} else if (pf > foulLimit) {
					compositeRating *= 0.25;
				}
			}

			let fat: number;
			if (fastInit) {
				let energy = p.stat.energy + 0.016;
				if (energy > 1) {
					energy = 1;
				}
				fat =
					lateFactor >= 0 ? (energy + lateFactor) / (1 + lateFactor) : energy;
			} else {
				fat = this.fatigue(p.stat.energy);
			}

			const value = (compositeRating * fat) ** power;
			out[i] = value;
			total += value;
		}

		// Set floor (5% of total)
		const floor = 0.05 * total;
		for (let i = 0; i < n; i++) {
			if (out[i]! < floor) {
				out[i] = floor;
			}
		}

		return n;
	}

	ratingArray(rating: CompositeRating, t: TeamNum, power: number = 1) {
		const array: number[] = [];
		this.fillRatingArray(rating, t, power, array);
		return array;
	}

	pickPlayer(
		rating: CompositeRating,
		t: TeamNum,
		power: number,
		exempt?: PlayerGameSim,
		ratiosOverride?: number[],
	) {
		const playersOnCourt = this.playersOnCourt[t];
		const n = playersOnCourt.length;
		let ratios: number[];
		if (ratiosOverride !== undefined) {
			if (exempt !== undefined) {
				const buf = this._weightBuf ?? (this._weightBuf = []);
				for (let i = 0; i < ratiosOverride.length; i++) {
					buf[i] = ratiosOverride[i]!;
				}
				ratios = buf;
			} else {
				ratios = ratiosOverride;
			}
		} else {
			ratios = this._weightBuf ?? (this._weightBuf = []);
			this.fillRatingArray(rating, t, power, ratios);
		}
		const ratioCount =
			ratiosOverride !== undefined ? ratiosOverride.length : n;

		if (exempt !== undefined) {
			const index = playersOnCourt.indexOf(exempt);
			if (index >= 0) {
				ratios[index] = 0;
			}
		}

		let sum = 0;
		for (let i = 0; i < ratioCount; i++) {
			sum += ratios[i]!;
		}

		// Special case for all 0 rated players - randomly pick one
		if (sum === 0) {
			const candidates = playersOnCourt.filter((p) => p !== exempt);
			return random.choice(candidates);
		}

		const rand = Math.random() * sum;

		let runningSum = 0;

		for (let i = 0; i < ratioCount; i++) {
			runningSum += ratios[i]!;
			if (rand < runningSum) {
				return playersOnCourt[i]!;
			}
		}

		return playersOnCourt[0]!;
	}

	/**
	 * Increments a stat (s) for a player (p) on a team (t) by amount (default is 1).
	 *
	 * @param {number} t Team (0 or 1, this.or or this.d).
	 * @param {number} p Integer index of this.team[t].player for the player of interest.
	 * @param {string} s Key for the property of this.team[t].player[p].stat to increment.
	 * @param {number} amt Amount to increment (default is 1).
	 */
	recordStat(
		t: TeamNum,
		p: PlayerGameSim | undefined,
		s: Stat,
		amt: number = 1,
	) {
		if (p !== undefined) {
			if (s === "gp") {
				p.stat[s] = 1;
			} else {
				p.stat[s] += amt;
			}
		}

		if (
			s !== "courtTime" &&
			s !== "benchTime" &&
			s !== "energy" &&
			s !== "offPossOn" &&
			s !== "defPossOn"
		) {
			if (s !== "gs" && s !== "gp") {
				this.team[t].stat[s] += amt; // Record quarter-by-quarter scoring too

				if (s === "pts") {
					this.team[t].stat.ptsQtrs[this.team[t].stat.ptsQtrs.length - 1] +=
						amt;

					for (let i = 0; i < 2; i++) {
						const delta = i === t ? amt : -amt;
						const oc = this.playersOnCourt[i]!;
						for (let j = 0; j < this.numPlayersOnCourt; j++) {
							oc[j]!.stat.pm += delta;
						}
					}

					if (
						this.elamActive &&
						(this.team[this.d].stat.pts >= this.elamTarget ||
							this.team[this.o].stat.pts >= this.elamTarget)
					) {
						this.elamDone = true;
					}
				}
			}

			if (this._pbpActive ?? this.playByPlay?.active) {
				this.playByPlay.logStat(t, p === undefined ? undefined : p.id, s, amt);
			}
		}
	}
}

export default GameSim;
