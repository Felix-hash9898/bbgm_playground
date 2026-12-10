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

// ---------------------------------------------------------------- OFF (zengm-games/zengm a94224c6e, verbatim behaviour)
const offShoot = (age: number) => (age <= 27 ? 0 : age <= 29 ? 0.5 : age <= 31 ? 1.5 : 2);
const offFormulas: Record<Key, RatingFormula> = {
	stre: { ageModifier: () => 0, changeLimits: () => [-Infinity, Infinity] },
	spd: {
		ageModifier: (age) => (age <= 27 ? 0 : age <= 30 ? -2 : age <= 35 ? -3 : age <= 40 ? -4 : -8),
		changeLimits: () => [-12, 2],
	},
	jmp: {
		ageModifier: (age) => (age <= 26 ? 0 : age <= 30 ? -3 : age <= 35 ? -4 : age <= 40 ? -5 : -10),
		changeLimits: () => [-12, 2],
	},
	endu: {
		ageModifier: (age) =>
			age <= 23 ? random.uniform(0, 9) : age <= 30 ? 0 : age <= 35 ? -2 : age <= 40 ? -4 : -8,
		changeLimits: () => [-11, 19],
	},
	dnk: { ageModifier: (age) => (age <= 27 ? 0 : 0.5), changeLimits: () => [-3, 13] },
	ins: { ageModifier: offShoot, changeLimits: () => [-3, 13] },
	ft: { ageModifier: offShoot, changeLimits: () => [-3, 13] },
	fg: { ageModifier: offShoot, changeLimits: () => [-3, 13] },
	tp: { ageModifier: offShoot, changeLimits: () => [-3, 13] },
	oiq: {
		ageModifier: (age) =>
			age <= 21 ? 4 : age <= 23 ? 3 : age <= 27 ? 0 : age <= 29 ? 0.5 : age <= 31 ? 1.5 : 2,
		changeLimits: (age) => (age >= 24 ? [-3, 9] : [-3, 7 + 5 * (24 - age)]),
	},
	diq: {
		ageModifier: (age) =>
			age <= 21 ? 4 : age <= 23 ? 3 : age <= 27 ? 0 : age <= 29 ? 0.5 : age <= 31 ? 1.5 : 2,
		changeLimits: (age) => (age >= 24 ? [-3, 9] : [-3, 7 + 5 * (24 - age)]),
	},
	drb: { ageModifier: offShoot, changeLimits: () => [-2, 5] },
	pss: { ageModifier: offShoot, changeLimits: () => [-2, 5] },
	reb: { ageModifier: offShoot, changeLimits: () => [-2, 5] },
};
const offBaseChange = (age: number, coachingLevel: number): number => {
	let val =
		age <= 21 ? 2 : age <= 25 ? 1 : age <= 27 ? 0 : age <= 29 ? -1 : age <= 31 ? -2 : age <= 34 ? -3 : age <= 40 ? -4 : age <= 43 ? -5 : -6;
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
const developOfficial = (ratings: PlayerRatings, age: number, coachingLevel: number) => {
	growHeight(ratings, age);
	const baseChange = offBaseChange(age, coachingLevel);
	for (const key of helpers.keys(offFormulas)) {
		const f = offFormulas[key];
		const lim = f.changeLimits(age);
		ratings[key] = limitRating(
			ratings[key] + helpers.bound((baseChange + f.ageModifier(age)) * random.uniform(0.4, 1.4), lim[0], lim[1]),
		);
	}
};

// ---------------------------------------------------------------- PX (Growth G8, scripts/800_g8_px.py; same draws order)
// Physical: delta = m + s z.  Skills: delta = L - R, L = max(0, a + sigma (gam g_G + sqrt(1 - gam^2) u)) * M (learning,
// never negative; M = exp(eta c - eta^2 / 2) is the player's good or poor learning year), R = max(0, rho + tau v)
// (regression, never negative; v = mu d + sqrt(1 - mu^2) w, d the player's declining year).  Coaching: L (1 + ce),
// R (1 - ce), physical mean as PD.  Unbiased rounding floor(x + U).
type PXSpec = {
	knots: number[];
	skills: Key[];
	group: number[];
	ngroups: number;
	eta: number[];
	gam: number[];
	mu: number[];
	phys: Record<string, { mean: number[]; sd: number[] }>;
	a: Record<string, number[]>;
	sigma: Record<string, number[]>;
	rho: Record<string, number[]>;
	tau: Record<string, number[]>;
	// learning shift of the non-reading skills per 10 points of reading (mean oiq, diq, before this year) above iq_ref
	iq_learn?: number[];
	iq_ref?: number;
	// PX8 bounds: one skill's learning in a year is lcap tanh(L / lcap); the good-year draw is clipped to +-mclip; the
	// reading term to [-iq_lo, iq_hi]; kappa = additive share of the learning shock common to all skills that year
	lcap?: number[];
	mclip?: number;
	iq_lo?: number;
	iq_hi?: number;
	iq_cap_scale?: number;
	kappa?: number[];
	// strengths develop: learning shift per 10 points a non-reading skill stands above the player's own mean of the
	// 8 non-reading skills (before this year), clipped to +-spec_clip
	spec_learn?: number[];
	spec_clip?: number;
	// PX9 (scripts/812_g9_px9.py): foundation - learning shift per 10 points a skill lies below the weighted mean of
	// its related ratings (found[k]), clipped to +-found_clip; physical erosion - extra regression of a skill equal to
	// phys_link[k].c times the player's physical decline this year (mean change of phys_link[k].keys, if negative).
	// No extra random draws: PX8 specs run bit-identically.
	found?: Record<string, { keys: RatingKey[]; w: number[]; off?: number }>;
	found_learn?: number[];
	found_clip?: number;
	phys_link?: Record<string, { keys: Key[]; c: number }>;
	// found[k].off is added to the foundation (the population's usual gap); found_steady: the foundation is learned as
	// steady practice outside the learning draw, max(0, practice + found_learn * clip(max(0, F - r) / 10)) a year,
	// instead of shifting the draw's location (two-sided)
	found_steady?: boolean;
	// related abilities only help a skill below them; a skill above them is not held back
	found_one_sided?: boolean;
	practice?: number[];
};
const PHYS_KEYS: Key[] = ["stre", "spd", "jmp", "endu"];
const developPX = (ratings: PlayerRatings, age: number, coachingLevel: number) => {
	const P = spec as unknown as PXSpec;
	growHeight(ratings, age);
	const ce = coachingEffect(coachingLevel);
	// the rating row before this offseason (foundation and physical erosion read it; hgt after growHeight, as Python)
	const before: Record<string, number> = {};
	for (const key of ["hgt", ...P.skills, ...PHYS_KEYS] as RatingKey[]) {
		before[key] = ratings[key];
	}
	for (const key of PHYS_KEYS) {
		let m = interp(age, P.phys[key]!.mean);
		m *= 1 + (m > 0 ? 1 : -1) * ce;
		const x = ratings[key] + m + interp(age, P.phys[key]!.sd) * clip3(random.realGauss(0, 1));
		ratings[key] = limitRating(Math.floor(x + Math.random()));
	}
	const eta = interp(age, P.eta);
	const gam = interp(age, P.gam);
	const mu = interp(age, P.mu);
	const mc = P.mclip ?? 3;
	const M = Math.exp(eta * Math.min(mc, Math.max(-mc, random.realGauss(0, 1))) - (eta * eta) / 2);
	const d = clip3(random.realGauss(0, 1));
	const g: number[] = [];
	for (let i = 0; i < P.ngroups; i++) {
		g.push(clip3(random.realGauss(0, 1)));
	}
	const kap = P.kappa ? interp(age, P.kappa) : 0;
	const cc = P.kappa ? clip3(random.realGauss(0, 1)) : 0;
	const iqTerm = Math.min(P.iq_hi ?? 9, Math.max(-(P.iq_lo ?? 9), ((ratings.oiq + ratings.diq) / 2 - (P.iq_ref ?? 55)) / 10));
	const iqShift = P.iq_learn ? interp(age, P.iq_learn) * iqTerm : 0;
	const nonIq = P.skills.filter(k => k !== "oiq" && k !== "diq");
	const own = nonIq.reduce((s, k) => s + ratings[k], 0) / nonIq.length;
	const lam = P.spec_learn ? interp(age, P.spec_learn) : 0;
	const sc = P.spec_clip ?? 1.5;
	P.skills.forEach((key, j) => {
		const sh =
			key === "oiq" || key === "diq"
				? 0
				: iqShift + lam * Math.min(sc, Math.max(-sc, (ratings[key] - own) / 10));
		let shF = 0;
		const fd = P.found?.[key];
		if (fd && P.found_learn) {
			let F = 0;
			let W = 0;
			fd.keys.forEach((r, q) => {
				F += fd.w[q]! * before[r]!;
				W += fd.w[q]!;
			});
			const fc = P.found_clip ?? 2;
			const gap = (F / W + (fd.off ?? 0) - before[key]!) / 10;
			shF = interp(age, P.found_learn) * Math.min(fc, Math.max(P.found_steady || P.found_one_sided ? 0 : -fc, gap));
		}
		const e = kap * cc + gam * g[P.group[j]!]! + Math.sqrt(1 - gam * gam - kap * kap) * clip3(random.realGauss(0, 1));
		let L =
			Math.max(0, interp(age, P.a[key]!) + sh + (P.found_steady ? 0 : shF) + interp(age, P.sigma[key]!) * e) *
			M *
			(1 + ce);
		if (P.found_steady || P.practice) {
			L += Math.max(0, (P.practice ? interp(age, P.practice) : 0) + (P.found_steady ? shF : 0)) * (1 + ce);
		}
		if (P.lcap) {
			const cap = interp(age, P.lcap) * (key === "oiq" || key === "diq" ? (P.iq_cap_scale ?? 1.2) : 1);
			L = cap * Math.tanh(L / cap);
		}
		const v = mu * d + Math.sqrt(1 - mu * mu) * clip3(random.realGauss(0, 1));
		let R = Math.max(0, interp(age, P.rho[key]!) + interp(age, P.tau[key]!) * v) * (1 - ce);
		const pl = P.phys_link?.[key];
		if (pl) {
			const dp = pl.keys.reduce((s, p) => s + ratings[p] - before[p]!, 0) / pl.keys.length;
			R += pl.c * Math.max(0, -dp);
		}
		ratings[key] = limitRating(Math.floor(ratings[key] + L - R + Math.random()));
	});
};

const developSeason = (ratings: PlayerRatings, age: number, coachingLevel: number) => {
	if (preDraft || S.name === "OLD" || age <= ((spec as { old_until?: number }).old_until ?? 0)) {
		developOld(ratings, age, coachingLevel);
	} else if (S.name === "OFF") {
		developOfficial(ratings, age, coachingLevel);
	} else if ((spec as { family?: string }).family === "PX") {
		developPX(ratings, age, coachingLevel);
	} else {
		developPD(ratings, age, coachingLevel);
	}
};

export default developSeason;
