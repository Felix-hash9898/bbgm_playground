import fuzzRating from "./fuzzRating.ts";
import { g } from "../../util/index.ts";
import type {
	MinimalPlayerRatings,
	Player,
	PlayerWithoutKey,
} from "../../../common/types.ts";
import valueCombineOvrPot from "./valueCombineOvrPot.ts";
import { bySport, isSport } from "../../../common/index.ts";

const DEFAULT_OVR_MEAN_BASKETBALL = 47;
const DEFAULT_OVR_STD_BASKETBALL = 10;

export const computeAllValues = (
	p: Player<MinimalPlayerRatings> | PlayerWithoutKey<MinimalPlayerRatings>,
	options: {
		season?: number;
		ovrMean: number;
		ovrStd: number;
		skipPotential?: boolean;
	},
): {
	valueNoPot: number;
	valueNoPotFuzz: number;
	value: number;
	valueFuzz: number;
	ratingObj: MinimalPlayerRatings;
	ps1: Player["stats"][number] | undefined;
	ps2: Player["stats"][number] | undefined;
} => {
	// Latest season
	const ratings =
		(options.season === undefined
			? undefined
			: p.ratings.find((row) => row.season === options.season)) ??
		p.ratings.at(-1)!;
	const pos = ratings.pos;

	const basketball = isSport("basketball");
	const defaultOvrMean = basketball
		? DEFAULT_OVR_MEAN_BASKETBALL
		: bySport({
				baseball: 47,
				basketball: 47,
				football: 48,
				hockey: 50,
			});
	const defaultOvrStd = basketball
		? DEFAULT_OVR_STD_BASKETBALL
		: bySport({
				baseball: 11,
				basketball: 10,
				football: 11,
				hockey: 11,
			});

	const rawOvr = ratings.ovr;
	const rawPot = ratings.pot;
	const fuzz = ratings.fuzz;
	const rawOvrFuzz = fuzzRating(rawOvr, fuzz);
	const rawPotFuzz = fuzzRating(rawPot, fuzz);

	let ovr: number;
	let pot: number;
	let ovrFuzz: number;
	let potFuzz: number;
	if (options.ovrStd > 0) {
		ovr =
			((rawOvr - options.ovrMean) / options.ovrStd) * defaultOvrStd +
			defaultOvrMean;
		pot =
			((rawPot - options.ovrMean) / options.ovrStd) * defaultOvrStd +
			defaultOvrMean;
		ovrFuzz =
			((rawOvrFuzz - options.ovrMean) / options.ovrStd) * defaultOvrStd +
			defaultOvrMean;
		potFuzz =
			((rawPotFuzz - options.ovrMean) / options.ovrStd) * defaultOvrStd +
			defaultOvrMean;
	} else {
		ovr = rawOvr - options.ovrMean + defaultOvrMean;
		pot = rawPot - options.ovrMean + defaultOvrMean;
		ovrFuzz = rawOvrFuzz - options.ovrMean + defaultOvrMean;
		potFuzz = rawPotFuzz - options.ovrMean + defaultOvrMean;
	}

	// From linear regression OVR ~ PER
	const slope = 1.531;
	const intercept = 31.693;

	let current = ovr;
	let currentFuzz = ovrFuzz;
	let ps1: Player["stats"][number] | undefined;
	let ps2: Player["stats"][number] | undefined;

	if (basketball) {
		for (let i = p.stats.length - 1; i >= 0; i--) {
			if (!(i in p.stats) || p.stats[i].playoffs) {
				continue;
			}
			if (ps1 === undefined) {
				ps1 = p.stats[i];
				if (ps1.min >= 2000 || !Object.hasOwn(ps1, "per")) {
					break;
				}
			} else {
				ps2 = p.stats[i];
				break;
			}
		}

		if (ps1 !== undefined && Object.hasOwn(ps1, "per")) {
			if (ps2 === undefined) {
				const statCur = intercept + slope * ps1.per;
				if (ps1.min < 2000) {
					const wStat = (statCur * ps1.min) / 2000;
					const oneMinusMin = 1 - ps1.min / 2000;
					current = wStat + ovr * oneMinusMin;
					currentFuzz = wStat + ovrFuzz * oneMinusMin;
				} else {
					current = statCur;
					currentFuzz = statCur;
				}
			} else if (Object.hasOwn(ps2, "per")) {
				const totMin = ps1.min + ps2.min;
				if (totMin > 0) {
					const statCur =
						intercept +
						(slope * (ps1.per * ps1.min + ps2.per * ps2.min)) / totMin;
					if (totMin < 2000) {
						const wStat = (statCur * totMin) / 2000;
						const oneMinusMin = 1 - totMin / 2000;
						current = wStat + ovr * oneMinusMin;
						currentFuzz = wStat + ovrFuzz * oneMinusMin;
					} else {
						current = statCur;
						currentFuzz = statCur;
					}
				}
			}

			current = 0.8 * ovr + 0.2 * current;
			currentFuzz = 0.8 * ovrFuzz + 0.2 * currentFuzz;
		}
	}

	let potential = pot;
	let potentialFuzz = potFuzz;

	if (isSport("football")) {
		if (pos === "QB") {
			current *= 1.1;
			potential *= 1.1;
			currentFuzz *= 1.1;
			potentialFuzz *= 1.1;
		} else if (pos === "K" || pos === "P") {
			current *= 0.7;
			potential *= 0.7;
			currentFuzz *= 0.7;
			potentialFuzz *= 0.7;
		}
	}

	if (options.skipPotential) {
		return {
			valueNoPot: current,
			valueNoPotFuzz: currentFuzz,
			value: current,
			valueFuzz: currentFuzz,
			ratingObj: ratings,
			ps1,
			ps2,
		};
	}

	if (current >= potential) {
		potential = current;
	}
	if (currentFuzz >= potentialFuzz) {
		potentialFuzz = currentFuzz;
	}

	const season = options.season ?? g.get("season");
	const age =
		p.draft.year > season
			? p.draft.year - p.born.year
			: season - p.born.year;

	const combined = valueCombineOvrPot(current, potential, age);
	const combinedFuzz = valueCombineOvrPot(currentFuzz, potentialFuzz, age);

	return {
		valueNoPot: current,
		valueNoPotFuzz: currentFuzz,
		value: combined < 0 ? Number.MIN_VALUE : combined,
		valueFuzz: combinedFuzz < 0 ? Number.MIN_VALUE : combinedFuzz,
		ratingObj: ratings,
		ps1,
		ps2,
	};
};

/**
 * Returns a numeric value for a given player, representing is general worth to a typical team
 * (i.e. ignoring how well he fits in with his teammates and the team's strategy/finances). It
 * is similar in scale to the overall and potential ratings of players (0-100), but it is based
 * on stats in addition to ratings. The main components are:
 *
 * 1. Recent stats: Avg of last 2 seasons' PER if min > 2000. Otherwise, scale by min / 2000 and
 *     use ratings to estimate the rest.
 * 2. Potential for improvement (or risk for decline): Based on age and potential rating.
 *
 * @memberOf core.player
 * @param {Object} p Player object.
 * @param {Object=} options Object containing several optional options:
 *     noPot: When true, don't include potential in the value calcuation (useful for roster
 *         ordering and game simulation). Default false.
 *     fuzz: When true, used fuzzed ratings (useful for roster ordering, draft prospect
 *         ordering). Default false.
 * @return {number} Value of the player, usually between 50 and 100 like overall and potential
 *     ratings.
 */
const value = (
	p: Player<MinimalPlayerRatings> | PlayerWithoutKey<MinimalPlayerRatings>,
	options: {
		fuzz?: boolean;
		noPot?: boolean;
		season?: number;
		ovrMean: number;
		ovrStd: number;
	},
): number => {
	options.noPot = !!options.noPot;
	options.fuzz = !!options.fuzz;

	// Latest season
	const ratings =
		(options.season === undefined
			? undefined
			: p.ratings.find((row) => row.season === options.season)) ??
		p.ratings.at(-1)!;
	const pos = ratings.pos;

	// Current values, adjusted for fuzz
	let ovr;
	let pot;

	// Fuzz?
	if (options.fuzz) {
		ovr = fuzzRating(ratings.ovr, ratings.fuzz);
		pot = fuzzRating(ratings.pot, ratings.fuzz);
	} else {
		ovr = ratings.ovr;
		pot = ratings.pot;
	}

	// Normalize ovr/pot, these are values for a typical random players league
	const defaultOvrMean = bySport({
		baseball: 47,
		basketball: 47,
		football: 48,
		hockey: 50,
	});
	const defaultOvrStd = bySport({
		baseball: 11,
		basketball: 10,
		football: 11,
		hockey: 11,
	});
	if (options.ovrStd > 0) {
		ovr =
			((ovr - options.ovrMean) / options.ovrStd) * defaultOvrStd +
			defaultOvrMean;
		pot =
			((pot - options.ovrMean) / options.ovrStd) * defaultOvrStd +
			defaultOvrMean;
	} else {
		ovr = ovr - options.ovrMean + defaultOvrMean;
		pot = pot - options.ovrMean + defaultOvrMean;
	}

	// From linear regression OVR ~ PER
	const slope = 1.531;
	const intercept = 31.693;

	// 1. Account for stats (and current ratings if not enough stats)
	let current = ovr;

	if (isSport("basketball")) {
		let ps1: Player["stats"][number] | undefined;
		let ps2: Player["stats"][number] | undefined;
		for (let i = p.stats.length - 1; i >= 0; i--) {
			if (!(i in p.stats) || p.stats[i].playoffs) {
				continue;
			}
			if (ps1 === undefined) {
				ps1 = p.stats[i];
				if (ps1.min >= 2000 || !Object.hasOwn(ps1, "per")) {
					break;
				}
			} else {
				ps2 = p.stats[i];
				break;
			}
		}

		// PER may be undefined for exhibition game players from old historical seasons. See ps2 check below too.
		if (ps1 !== undefined && Object.hasOwn(ps1, "per")) {
			if (ps2 === undefined) {
				// Only one year of stats
				current = intercept + slope * ps1.per;

				if (ps1.min < 2000) {
					current = (current * ps1.min) / 2000 + ovr * (1 - ps1.min / 2000);
				}
			} else {
				// Two most recent seasons
				if (Object.hasOwn(ps2, "per")) {
					if (ps1.min + ps2.min > 0) {
						current =
							intercept +
							(slope * (ps1.per * ps1.min + ps2.per * ps2.min)) /
								(ps1.min + ps2.min);

						if (ps1.min + ps2.min < 2000) {
							current =
								(current * (ps1.min + ps2.min)) / 2000 +
								ovr * (1 - (ps1.min + ps2.min) / 2000);
						}
					}
				}
			}

			current = 0.8 * ovr + 0.2 * current; // Include some part of the ratings
		}
	}

	// 2. Potential
	let potential = pot;

	if (isSport("football")) {
		if (pos === "QB") {
			current *= 1.1;
			potential *= 1.1;
		} else if (pos === "K" || pos === "P") {
			current *= 0.7;
			potential *= 0.7;
		}
	}

	// Short circuit if we don't care about potential
	if (options.noPot) {
		return current;
	}

	// If performance is already exceeding predicted potential, just use that
	if (current >= potential) {
		potential = current;
	}

	let age;

	const season = options.season ?? g.get("season");
	if (p.draft.year > season) {
		// Draft prospect
		age = p.draft.year - p.born.year;
	} else {
		age = season - p.born.year;
	}

	// Otherwise, combine based on age
	const combined = valueCombineOvrPot(current, potential, age);

	return combined < 0 ? Number.MIN_VALUE : combined;
};

export default value;
