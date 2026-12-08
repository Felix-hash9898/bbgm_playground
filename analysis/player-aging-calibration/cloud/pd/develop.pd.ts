import {
	bySport,
	isSport,
	NOT_REAL_POSITIONS,
	PLAYER,
	POSITIONS,
} from "../../../common/index.ts";
import developSeason from "./developSeason.ts";
// PD restart research build (CI checkout only): pre-draft development keeps the fb38275a0 formula.
import { setPreDraft } from "./developSeason.basketball.ts";
import limitRatingPD from "./limitRating.ts";
// PD restart attribution probe (prospect / initial-rating module, research only): a one-time per-rating level shift at
// the first in-league development of a generated player after his draft, by overall-pick band (scripts/312_pd_entry.py).
// Empty spec ({}) for arms without an entry probe. Real players (srID) are never touched.
import entrySpec from "./entryPD.basketball.json";
// study 46: generator spec; predraft "PD" develops prospects with the arm's own growth (default: fb38275a0 formula)
import genSpec from "./genPD.basketball.json";
// Growth R8 (results/g7/EVIDENCE_R7.md section 9): NBA adaptation. Real players gain BPM in their first two NBA seasons
// beyond what same-age veterans gain (+.5 then +.35 at ages 22-26, mostly fewer turnovers), whatever their age. Arms
// whose spec has `exp` add exp.add[n-1] to exp.keys after the yearly step that follows the n-th completed NBA season
// with games played (n = 1, 2). Specs without `exp` are unchanged.
import growthSpec from "./growthPD.basketball.json";
const EXP = (growthSpec as { exp?: { keys: string[]; add: number[][] } }).exp;
const GEN = genSpec as { predraft?: string };
// Number of completed regular seasons with games played since the draft, or 0 when the step should not apply:
// the season just finished must have games, and the player must be within four seasons of his draft class.
export const experienceStep = (
	p: { draft?: { year?: number }; stats?: { season: number; gp: number; playoffs?: boolean }[] },
	season: number,
) => {
	const draftYear = p.draft?.year;
	if (draftYear === undefined || season - 1 - draftYear > 4) {
		return 0;
	}
	const played = new Set<number>();
	for (const row of p.stats ?? []) {
		if (!row.playoffs && row.gp > 0 && row.season > draftYear && row.season <= season - 1) {
			played.add(row.season);
		}
	}
	if (!played.has(season - 1)) {
		return 0;
	}
	return played.size <= 2 ? played.size : 0;
};
// Adaptation steps already taken by the start of `season` (for the potential projection): 0 for prospects and players
// before their first completed NBA season, 2 when the window is over.
export const experienceDone = (
	p: { draft?: { year?: number }; stats?: { season: number; gp: number; playoffs?: boolean }[] },
	season: number,
) => {
	if (!EXP || (typeof process !== "undefined" && process.env.GROWTH_AUDIT_OPENING_MODEL === "OLD")) {
		return undefined;
	}
	const draftYear = p.draft?.year;
	if (draftYear === undefined || season - 1 - draftYear > 4) {
		return 2;
	}
	const played = new Set<number>();
	for (const row of p.stats ?? []) {
		if (!row.playoffs && row.gp > 0 && row.season > draftYear && row.season <= season - 1) {
			played.add(row.season);
		}
	}
	return Math.min(2, played.size);
};
const applyExperience = (p: any, ratings: any) => {
	if (
		!EXP ||
		p.tid < PLAYER.FREE_AGENT ||
		(typeof process !== "undefined" && process.env.GROWTH_AUDIT_OPENING_MODEL === "OLD")
	) {
		return;
	}
	const n = experienceStep(p, g.get("season"));
	if (n === 0) {
		return;
	}
	EXP.keys.forEach((k, i) => {
		ratings[k] = limitRatingPD(Math.floor(ratings[k] + EXP.add[n - 1]![i]! + Math.random()));
	});
};
const PD_ENTRY = entrySpec as {
	keys?: string[];
	edges?: number[];
	bands?: string[];
	shift?: Record<string, number[]>;
};
const pdEntry = (p: any, ratings: any, years: number, newPlayer: boolean) => {
	const E = PD_ENTRY;
	if (
		!E.shift ||
		newPlayer ||
		years < 1 ||
		p.tid === PLAYER.UNDRAFTED ||
		p.srID !== undefined ||
		p.real ||
		p.pdEntry
	) {
		return;
	}
	if (p.draft?.year !== g.get("season") - 1) {
		return;
	}
	const round = p.draft.round ?? 0;
	const pick = p.draft.pick ?? 0;
	const overall = round >= 1 ? (round - 1) * 30 + pick : Infinity;
	let b = E.bands!.length - 1;
	for (let i = 0; i < E.edges!.length; i++) {
		if (overall <= E.edges![i]!) {
			b = i;
			break;
		}
	}
	const sh = E.shift[E.bands![b]!]!;
	E.keys!.forEach((k, i) => {
		ratings[k] = limitRatingPD(Math.floor(ratings[k] + sh[i]! + Math.random()));
	});
	p.pdEntry = 1;
};
import ovr from "./ovr.ts";
import pos from "./pos.ts";
import skills from "./skills.ts";
import { g, helpers, random } from "../../util/index.ts";
import type { MinimalPlayerRatings } from "../../../common/types.ts";
import genWeight from "./genWeight.ts";
import potEstimator from "./potEstimator.ts";
import { TOO_MANY_TEAMS_TOO_SLOW } from "../season/getInitialNumGamesConfDivSettings.ts";
import { DEFAULT_LEVEL } from "../../../common/budgetLevels.ts";
import type { CapturedSigningContext } from "../capturedContext.ts";

const NUM_SIMULATIONS = 20; // Higher is more accurate, but slower. Low accuracy is fine, though!

// Repeatedly simulate aging up to 29, and pick the 75th percentile max
export const monteCarloPot = async ({
	ratings,
	age,
	srID,
	pos,
	usePotEstimator,
	numActiveTeams,
	expDone,
}: {
	ratings: MinimalPlayerRatings;
	age: number;
	srID?: string;
	pos?: string;
	usePotEstimator?: boolean;
	numActiveTeams?: number;
	expDone?: number; // R8: adaptation steps already taken (0-2); the projection adds the remaining ones
}): Promise<number> => {
	if (age >= 29) {
		return pos ? ratings.ovrs[pos] : ratings.ovr;
	}

	if (
		bySport({
			baseball: true,
			basketball:
				usePotEstimator ||
				(numActiveTeams ?? g.get("numActiveTeams")) >= TOO_MANY_TEAMS_TOO_SLOW,
			football: true,
			hockey: true,
		})
	) {
		let ovr;
		let pot;

		if (!isSport("basketball")) {
			if (pos === undefined) {
				throw new Error("pos is required for potEstimator");
			}

			ovr = ratings.ovrs[pos];
			pot = potEstimator(ovr, age, pos);
		} else {
			ovr = ratings.ovr;
			pot = potEstimator(ovr, age);
		}

		pot += random.randInt(-2, 2);

		if (ovr > pot) {
			return ovr;
		}

		return helpers.bound(Math.round(pot), 0, 100);
	}

	const maxOvrs = [];

	for (let i = 0; i < NUM_SIMULATIONS; i++) {
		const copiedRatings = helpers.deepCopy(ratings);
		let maxOvr = pos ? ratings.ovrs[pos] : ratings.ovr;

		for (let ageTemp = age + 1; ageTemp < 30; ageTemp++) {
			await developSeason(copiedRatings, ageTemp, srID, DEFAULT_LEVEL, true);
			const n = expDone === undefined || !EXP ? 3 : expDone + (ageTemp - age);
			if (n <= 2) {
				EXP!.keys.forEach((k, j) => {
					(copiedRatings as any)[k] = limitRatingPD(
						Math.floor((copiedRatings as any)[k] + EXP!.add[n - 1]![j]! + Math.random()),
					);
				});
			}

			const currentOvr = ovr(copiedRatings, pos);

			if (currentOvr > maxOvr) {
				maxOvr = currentOvr;
			}
		}

		maxOvrs.push(maxOvr);
	}

	return maxOvrs.sort((a, b) => a - b)[Math.floor(0.75 * NUM_SIMULATIONS)];
};

/**
 * Develop (increase/decrease) player's ratings. This operates on whatever the last row of p.ratings is.
 *
 * Make sure to call updateValues after this! Otherwise, player values will be out of sync.
 *
 * @memberOf core.player
 * @param {Object} p Player object.
 * @param {number=} years Number of years to develop (default 1).
 * @param {boolean=} newPlayer Generating a new player? (default false). If true, then the player's age is also updated based on years.
 * @param {number=} coachingLevel
 * @return {Object} Updated player object.
 */
const develop = async (
	p: {
		born: {
			loc: string;
			year: number;
		};
		draft: {
			ovr: number;
			pot: number;
			skills: string[];
		};
		pos?: string;
		ratings: MinimalPlayerRatings[];
		tid: number;
		weight: number;
		srID?: string;
	},
	years: number = 1,
	newPlayer: boolean = false,
	coachingLevel: number = DEFAULT_LEVEL,
	skipPot: boolean = false, // Only for making testing or core/debug faster
	context?: CapturedSigningContext,
) => {
	const ratings = p.ratings.at(-1)!;
	let age = ratings.season - p.born.year;

	pdEntry(p, ratings, years, newPlayer);

	for (let i = 0; i < years; i++) {
		// (CONFUSING!) Don't increment age for existing players developing one season (i.e. newPhasePreseason) because the season is already incremented before this function is called. But in other scenarios (new league and draft picks), the season is not changing, so age should be incremented every iteration of this loop.
		if (newPlayer || years > 1) {
			age += 1;
		}

		if (!ratings.locked) {
			setPreDraft(p.tid === PLAYER.UNDRAFTED && GEN.predraft !== "PD");
			try {
				await developSeason(ratings, age, p.srID, coachingLevel, false);
			} finally {
				setPreDraft(false);
			}
		}
	}
	if (years === 1 && !newPlayer && !ratings.locked) {
		applyExperience(p, ratings);
	}

	// years===0 condition is so editing locked player in God Mode will update ovr and pot
	if (!ratings.locked || years === 0) {
		// Run these even for players developing 0 seasons
		if (isSport("basketball")) {
			ratings.ovr = ovr(ratings);

			if (!skipPot) {
				ratings.pot = await monteCarloPot({
					ratings,
					age,
					srID: p.srID,
					numActiveTeams: context?.numActiveTeams,
					expDone: experienceDone(p, g.get("season")),
				});
			}

			if (typeof p.pos === "string") {
				// Must be a custom league player, let's not rock the boat
				ratings.pos = p.pos;
			} else {
				ratings.pos = pos(ratings);
			}
		} else {
			let pos;
			let maxOvr = -Infinity; // A player can never have KR or PR as his main position

			ratings.ovrs = POSITIONS.reduce((ovrs, pos2) => {
				ovrs[pos2] = ovr(ratings, pos2);

				if (!NOT_REAL_POSITIONS.includes(pos2) && ovrs[pos2] > maxOvr) {
					pos = pos2;
					maxOvr = ovrs[pos2];
				}

				return ovrs;
			}, {});

			if (!skipPot) {
				ratings.pots = {};
				for (const pos2 of POSITIONS) {
					ratings.pots[pos2] = await monteCarloPot({
						ratings,
						age,
						srID: p.srID,
						pos: pos2,
						numActiveTeams: context?.numActiveTeams,
					});
				}
			}

			if (pos === undefined) {
				throw new Error("Should never happen");
			}

			if (typeof p.pos === "string") {
				pos = p.pos;
			}

			ratings.ovr = ratings.ovrs[pos];
			ratings.pot = ratings.pots[pos];
			ratings.pos = pos;
		}
	}

	if (!ratings.locked && years > 0) {
		// In the NBA displayed weights seem to never change and seem inaccurate
		if (isSport("football")) {
			const newWeight = genWeight(
				ratings.hgt,
				(ratings as any).stre,
				ratings.pos,
			);
			if (p.ratings.length <= 1) {
				p.weight = newWeight;
			} else {
				// Not a new player? Don't adjust too much.
				const oldWeight = p.weight;
				if (newWeight - oldWeight > 10) {
					p.weight = oldWeight + 10;
				} else if (newWeight - oldWeight < -10) {
					p.weight = oldWeight - 10;
				} else {
					p.weight = newWeight;
				}
			}
		}
	}

	ratings.skills = skills(ratings);

	if (p.tid === PLAYER.UNDRAFTED) {
		p.draft.ovr = ratings.ovr;

		if (!skipPot) {
			p.draft.pot = ratings.pot;
		}

		p.draft.skills = ratings.skills;
	}

	if (newPlayer) {
		p.born.year -= years;
	}
};

export default develop;
