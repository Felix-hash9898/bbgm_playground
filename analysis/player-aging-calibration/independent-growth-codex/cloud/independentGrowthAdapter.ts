// This is installed beside develop.ts in the transient research runner.
import { coachingEffect } from "../../../common/budgetLevels.ts";
import type { MinimalPlayerRatings } from "../../../common/types.ts";
import { createGrowthState, developRatings, ratingKeys } from "./independentGrowth.ts";
import type { GrowthRatings, GrowthState } from "./independentGrowth.ts";

export type CareerSubject = {
	pid?: number;
	independentGrowth?: { season: number; state: GrowthState };
};

export const candidateEnabled = () => process.env.CODEX_GROWTH_ACTIVE === "1";

function update(ratings: MinimalPlayerRatings, age: number, state: GrowthState, coaching: number) {
	const r = ratings as MinimalPlayerRatings & GrowthRatings;
	const result = developRatings(r, age, state, coachingEffect(coaching));
	for (const key of ratingKeys) {
		r[key] = result.ratings[key];
	}
	return result.state;
}

export function developCareer(subject: CareerSubject, ratings: MinimalPlayerRatings, age: number, coaching: number) {
	const last = subject.independentGrowth;
	if (last?.season === ratings.season) {
		return;
	}
	const seed = (Number(process.env.GROWTH_RD_SEED) ^ Math.imul(subject.pid!, 0x9e3779b9)) >>> 0;
	const state = last?.state ?? createGrowthState(ratings as MinimalPlayerRatings & GrowthRatings, seed);
	subject.independentGrowth = { season: ratings.season, state: update(ratings, age, state, coaching) };
}

export function createForecast(ratings: MinimalPlayerRatings) {
	const seed = Math.floor(0x100000000 * Math.random());
	let state = createGrowthState(ratings as MinimalPlayerRatings & GrowthRatings, seed);
	return (age: number, coaching: number) => {
		state = update(ratings, age, state, coaching);
	};
}
