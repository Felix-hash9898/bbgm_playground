import * as entry from "./entryGrowth.ts";

export const ratingKeys = entry.ratingKeys;
export const createGrowthState = entry.createGrowthState;
export const forkGrowthState = entry.forkGrowthState;
export type GrowthState = entry.GrowthState;
export type GrowthRatings = entry.GrowthRatings;
export type GrowthAblation = entry.GrowthAblation;

const clamp = (value: number, min: number, max: number) => Math.max(min, Math.min(value, max));
const sigmoid = (x: number) => 1 / (1 + Math.exp(-x));
const smoothStep = (x: number) => {
	const t = clamp(x, 0, 1);
	return t * t * (3 - 2 * t);
};

export function developRatings(
	ratings: GrowthRatings,
	age: number,
	state: GrowthState,
	coaching = 0,
	yearsPro?: number,
	ablation?: GrowthAblation,
): { ratings: GrowthRatings; state: GrowthState } {
	const next = entry.developRatings(ratings, age, state, coaching, yearsPro, ablation);
	const season = age - .5;
	const stage = smoothStep((season - 23) / 3) * smoothStep((37 - season) / 5.5);
	if (stage === 0) {
		return next;
	}
	const r = ratings;
	const touch = .46 * r.ft + .33 * r.fg + .21 * r.tp;
	const reads = .43 * r.oiq + .35 * r.pss + .22 * r.drb;
	const movement = .46 * r.spd + .29 * r.endu + .25 * r.jmp;
	const interior = .37 * r.stre + .32 * r.hgt + .31 * movement;
	const work = .86 + .14 * Math.tanh(next.state.practiceResponse ?? 0);
	const earn = (rating: number, foundation: number) => stage * work
		* clamp((rating - 56) / 23, 0, 1) ** 1.55
		* sigmoid((foundation - 55) / 7.7)
		* Math.sqrt(clamp((100 - rating) / 30, 0, 1));
	const lifts = {
		ins: 2.2 * earn(r.ins, interior),
		fg: 2.5 * earn(r.fg, touch),
		tp: 2.4 * earn(r.tp, .76 * touch + .24 * reads),
		oiq: 1.8 * earn(r.oiq, reads),
		diq: 1.9 * earn(r.diq, .58 * movement + .42 * interior),
		drb: 2.4 * earn(r.drb, .60 * movement + .40 * reads),
		pss: 2.0 * earn(r.pss, reads),
		reb: 1.5 * earn(r.reb, interior),
	};
	const teaching = 1 + clamp(coaching, -.15, .15);
	for (const key of Object.keys(lifts) as Array<keyof typeof lifts>) {
		const expected = next.ratings[key] + (next.state.fraction[key] ?? 0);
		const level = Math.min(100, expected + teaching * lifts[key]);
		next.ratings[key] = Math.round(level);
		next.state.fraction[key] = level - next.ratings[key];
	}
	return next;
}
