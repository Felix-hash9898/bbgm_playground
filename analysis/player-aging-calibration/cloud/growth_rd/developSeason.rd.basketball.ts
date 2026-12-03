import { coachingEffect } from "../../../common/budgetLevels.ts";
import { realGauss, uniform } from "../../../common/random.ts";
import type {
	PlayerRatings,
	RatingKey,
} from "../../../common/types.basketball.ts";
import spec from "./growthRD.basketball.json";

// Growth R&D candidate (research only, swapped in by CI). Each season's change is
// mu[age] + L[age] z with z ~ N(0, I) clipped at 3 sd: K's per-age means, a target covariance
// for the 14 ratings, no per-rating change limits. Coaching acts like K: |base| * effect * U(0.4, 1.4).

type Key = Exclude<RatingKey, "hgt">;
type AgeRow = { mu: number[]; L: number[][] };

const KEYS = spec.keys as Key[];
const ages = spec.ages as Record<string, AgeRow>;
const BASE = { edges: [21, 25, 28, 31, 35, 40, 43], vals: [2, 1, 0, -1, -2, -3, -4, -5] };
const look = (t: { edges: number[]; vals: number[] }, age: number) => {
	for (let i = 0; i < t.edges.length; i++) {
		if (age <= t.edges[i]!) {
			return t.vals[i]!;
		}
	}
	return t.vals.at(-1)!;
};
const clip3 = (z: number) => (z > 3 ? 3 : z < -3 ? -3 : z);
const limitRating = (x: number) => (x > 100 ? 100 : x < 0 ? 0 : Math.floor(x));

const developSeason = (
	ratings: PlayerRatings,
	age: number,
	coachingLevel: number,
) => {
	if (age <= 21) {
		const heightRand = Math.random();
		if (heightRand > 0.99 && age <= 20 && ratings.hgt <= 99) {
			ratings.hgt += 1;
		}
		if (heightRand > 0.999 && ratings.hgt <= 99) {
			ratings.hgt += 1;
		}
	}
	const sd = age <= 25 ? 5 : 3;
	const base = look(BASE, age) + spec.lam * sd * clip3(realGauss(0, 1));
	const coach = Math.abs(base) * coachingEffect(coachingLevel);
	const a = Math.max(18, Math.min(44, Math.round(age)));
	const row = ages[String(a)]!;
	const z = KEYS.map(() => clip3(realGauss(0, 1)));
	KEYS.forEach((key, i) => {
		const Li = row.L[i]!;
		let d = row.mu[i]!;
		for (let j = 0; j <= i; j++) {
			d += Li[j]! * z[j]!;
		}
		d += coach * uniform(0.4, 1.4);
		ratings[key] = limitRating(ratings[key] + d);
	});
};

export default developSeason;
