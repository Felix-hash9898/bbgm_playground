import * as role from "./roleGrowth.ts";

export const ratingKeys = role.ratingKeys;
export type GrowthRatings = role.GrowthRatings;
export type GrowthAblation = role.GrowthAblation;
const supports = ["stre", "endu", "oiq", "diq"] as const;
type Support = (typeof supports)[number];
type CompletedPractice = Partial<Record<Support, number>>;
export type GrowthState = role.GrowthState & { completedPractice?: CompletedPractice };

const clamp = (value: number, min: number, max: number) => Math.max(min, Math.min(value, max));
const sigmoid = (x: number) => 1 / (1 + Math.exp(-x));

export function createGrowthState(seed: number): GrowthState {
	return role.createGrowthState(seed);
}

export function forkGrowthState(seed: number, observed?: GrowthState): GrowthState {
	const state = role.forkGrowthState(seed, observed);
	return observed?.completedPractice ? { ...state, completedPractice: { ...observed.completedPractice } } : state;
}

function entryPractice(r: GrowthRatings, draftAge: number, response: number, coaching: number) {
	const perimeter = .49 * r.tp + .29 * r.fg + .22 * r.ft;
	const finishing = .31 * r.hgt + .31 * r.dnk + .21 * r.stre + .17 * r.ins;
	const playmaking = .42 * r.drb + .42 * r.pss + .16 * r.oiq;
	const defense = .36 * r.diq + .33 * r.spd + .16 * r.jmp + .15 * r.reb;
	const tool = Math.max(perimeter, finishing, playmaking, defense);
	const readiness = .21 * r.stre + .22 * r.endu + .27 * r.oiq + .30 * r.diq;
	const unconverted = sigmoid((tool - readiness - 5) / 4.5);
	const preparation = sigmoid((tool - 53) / 6.5) * (.58 + .42 * sigmoid((response - .14) / .58));
	const ageAtEntry = sigmoid((20.55 - draftAge) / .74);
	const scale = ageAtEntry * unconverted * preparation * (1 + clamp(coaching, -.15, .15));
	const gap = (n: number) => clamp((tool + 11 - n) / 27, 0, 1);
	return {
		stre: 4.0 * scale * gap(r.stre),
		endu: 9.6 * scale * gap(r.endu),
		oiq: 10.1 * scale * gap(r.oiq),
		diq: 12.3 * scale * gap(r.diq),
	};
}

export function developRatings(
	ratings: GrowthRatings,
	age: number,
	state: GrowthState,
	coaching = 0,
	yearsPro?: number,
	ablation?: GrowthAblation,
): { ratings: GrowthRatings; state: GrowthState } {
	const next = role.developRatings(ratings, age, state, coaching, yearsPro, ablation);
	if (yearsPro === undefined || yearsPro < 1 || yearsPro > 5) {
		return next;
	}
	if (yearsPro !== 1 && !state.completedPractice) {
		return next;
	}

	const early = yearsPro === 1
		? entryPractice(ratings, age - yearsPro, next.state.practiceResponse ?? 0, coaching)
		: undefined;
	const completedPractice: CompletedPractice = {};
	for (const key of supports) {
		const before = ratings[key] + (state.fraction[key] ?? 0);
		const after = next.ratings[key] + (next.state.fraction[key] ?? 0);
		const earlier = state.completedPractice?.[key] ?? 0;
		const gain = Math.min(100 - after, early?.[key] ?? 0);
		const progress = Math.max(0, after - before);
		const absorbed = early ? 0 : Math.min(earlier / (6 - yearsPro), .55 * progress);
		const level = clamp(after + gain - absorbed, 0, 100);
		next.ratings[key] = Math.round(level);
		next.state.fraction[key] = level - next.ratings[key];
		completedPractice[key] = earlier + gain - absorbed;
	}
	return { ratings: next.ratings, state: { ...next.state, completedPractice } };
}
