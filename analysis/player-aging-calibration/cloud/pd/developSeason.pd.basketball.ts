// PD restart research build of basketball developSeason (CI checkout only; never the daily Playground).
// One rating per ability: every offseason each rating changes once and keeps the result. No hidden value.
//
//   PD1:  delta_k = m_k(age) * coaching + s_k(age) * e_k - kappa_k * (r_k - ref_k),   e ~ N(0, R) truncated at +-3
//         r_k <- clip(floor(r_k + delta_k + U), 0, 100),  U ~ U(0, 1)  (stochastic rounding: unbiased integers)
//   m, s: age knots, linear between, flat outside (results/pd_restart/DESIGN.md, EVIDENCE.md);
//   R: Cholesky factor L of the evidence-based correlation matrix; kappa only on technical ratings.
//   PD2: optional lam (age knots) adds a yearly common shock shared by a player's ratings (EVIDENCE study 23).
//
// Pre-draft development keeps the fb38275a0 formula (OLD below, verbatim) so that draft classes are those of the daily
// base: prospect generation is a separate module. develop.pd.ts sets the flag for players with tid === UNDRAFTED.
import { helpers, random } from "../../util/index.ts";
import type {
	PlayerRatings,
	RatingKey,
} from "../../../common/types.basketball.ts";
import { coachingEffect } from "../../../common/budgetLevels.ts";
import limitRating from "./limitRating.ts";
import spec from "./growthPD.basketball.json";

type Key = Exclude<RatingKey, "hgt">;
type Spec = {
	name: string;
	keys: Key[];
	knots: number[];
	mean: Record<string, number[]>;
	sd: Record<string, number[]>;
	L: number[][];
	kappa: number[];
	ref: number[];
	lam?: number[]; // PD2: per-age-knot loading of a yearly common development shock (absent = 0, PD1 unchanged)
};
const S = spec as unknown as Spec;

let preDraft = false;
export const setPreDraft = (value: boolean) => {
	preDraft = value;
};

const interp = (age: number, ys: number[]) => {
	const xs = S.knots;
	if (age <= xs[0]!) {
		return ys[0]!;
	}
	for (let i = 1; i < xs.length; i++) {
		if (age <= xs[i]!) {
			const t = (age - xs[i - 1]!) / (xs[i]! - xs[i - 1]!);
			return ys[i - 1]! + t * (ys[i]! - ys[i - 1]!);
		}
	}
	return ys.at(-1)!;
};
const clip3 = (z: number) => (z > 3 ? 3 : z < -3 ? -3 : z);

const growHeight = (ratings: PlayerRatings, age: number) => {
	if (age <= 21) {
		const heightRand = Math.random();
		if (heightRand > 0.99 && age <= 20 && ratings.hgt <= 99) {
			ratings.hgt += 1;
		}
		if (heightRand > 0.999 && ratings.hgt <= 99) {
			ratings.hgt += 1;
		}
	}
};

const developPD = (ratings: PlayerRatings, age: number, coachingLevel: number) => {
	growHeight(ratings, age);
	const ce = coachingEffect(coachingLevel);
	const n = S.keys.length;
	const z: number[] = [];
	for (let i = 0; i < n; i++) {
		z.push(clip3(random.realGauss(0, 1)));
	}
	// PD2 only: one common shock per player-season, e = sqrt(1 - lam^2) * (L z)_i + lam * f (variance unchanged).
	// PD1 specs have no lam, so no extra random draw happens and PD1 runs are bit-identical to before.
	const lam = S.lam ? interp(age, S.lam) : 0;
	const f = S.lam ? clip3(random.realGauss(0, 1)) : 0;
	S.keys.forEach((key, i) => {
		let e = 0;
		const Li = S.L[i]!;
		for (let j = 0; j <= i; j++) {
			e += Li[j]! * z[j]!;
		}
		if (S.lam) {
			e = Math.sqrt(1 - lam * lam) * e + lam * f;
		}
		let m = interp(age, S.mean[key]!);
		m *= 1 + (m > 0 ? 1 : -1) * ce;
		const x =
			ratings[key] +
			m +
			interp(age, S.sd[key]!) * e -
			S.kappa[i]! * (ratings[key] - S.ref[i]!);
		ratings[key] = limitRating(Math.floor(x + Math.random()));
	});
};

// ---------------------------------------------------------------- OLD (fb38275a0, verbatim behaviour)
type RatingFormula = {
	ageModifier: (age: number) => number;
	changeLimits: (age: number) => [number, number];
};
const shootingFormula: RatingFormula = {
	ageModifier: (age) => (age <= 28 ? 0 : age <= 31 ? 0.5 : age <= 35 ? 1.5 : 2),
	changeLimits: () => [-3, 13],
};
const iqFormula: RatingFormula = {
	ageModifier: (age) =>
		age <= 21 ? 4 : age <= 23 ? 3 : age <= 28 ? 0 : age <= 31 ? 1 : age <= 35 ? 2 : age <= 40 ? 2.5 : 2,
	changeLimits: (age) => (age >= 24 ? [-3, 9] : [-3, 7 + 5 * (24 - age)]),
};
const athletic = (age: number) =>
	age <= 27 ? 0 : age <= 28 ? -0.5 : age <= 32 ? -1.5 : age <= 35 ? -2.0 : age <= 38 ? -2.5 : age <= 40 ? -3.5 : -7.0;
const oldFormulas: Record<Key, RatingFormula> = {
	stre: {
		ageModifier: (age) => (age <= 25 ? 1 : age <= 32 ? 1.5 : age <= 36 ? 0.5 : 0),
		changeLimits: () => [-8, 12],
	},
	spd: { ageModifier: athletic, changeLimits: () => [-12, 2] },
	jmp: { ageModifier: athletic, changeLimits: () => [-12, 2] },
	endu: {
		ageModifier: (age) =>
			age <= 23 ? random.uniform(0, 9) : age <= 31 ? 0 : age <= 33 ? -1 : age <= 36 ? -2 : age <= 41 ? -4 : -8,
		changeLimits: () => [-11, 19],
	},
	dnk: { ageModifier: (age) => (age <= 28 ? 0 : 0.5), changeLimits: () => [-3, 13] },
	ins: shootingFormula,
	ft: shootingFormula,
	fg: shootingFormula,
	tp: shootingFormula,
	oiq: iqFormula,
	diq: iqFormula,
	drb: { ageModifier: shootingFormula.ageModifier, changeLimits: () => [-2, 5] },
	pss: { ageModifier: shootingFormula.ageModifier, changeLimits: () => [-2, 5] },
	reb: { ageModifier: shootingFormula.ageModifier, changeLimits: () => [-2, 5] },
};
const calcBaseChange = (age: number, coachingLevel: number): number => {
	let val =
		age <= 21 ? 2 : age <= 25 ? 1 : age <= 28 ? 0 : age <= 31 ? -1 : age <= 35 ? -2 : age <= 40 ? -3 : age <= 43 ? -4 : -5;
	if (age <= 23) {
		val += helpers.bound(random.realGauss(0, 5), -4, 20);
	} else if (age <= 25) {
		val += helpers.bound(random.realGauss(0, 5), -4, 10);
	} else {
		val += helpers.bound(random.realGauss(0, 3), -2, 4);
	}
	val *= 1 + (val > 0 ? 1 : -1) * coachingEffect(coachingLevel);
	return val;
};
const developOld = (ratings: PlayerRatings, age: number, coachingLevel: number) => {
	growHeight(ratings, age);
	const baseChange = calcBaseChange(age, coachingLevel);
	for (const key of helpers.keys(oldFormulas)) {
		const f = oldFormulas[key];
		const lim = f.changeLimits(age);
		ratings[key] = limitRating(
			ratings[key] + helpers.bound((baseChange + f.ageModifier(age)) * random.uniform(0.4, 1.4), lim[0], lim[1]),
		);
	}
};

const developSeason = (ratings: PlayerRatings, age: number, coachingLevel: number) => {
	if (preDraft || S.name === "OLD") {
		developOld(ratings, age, coachingLevel);
	} else {
		developPD(ratings, age, coachingLevel);
	}
};

export default developSeason;
