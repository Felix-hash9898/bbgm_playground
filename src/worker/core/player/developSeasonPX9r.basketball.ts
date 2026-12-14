// PX9r formula from growth-g9-final-20261210, extended with frozen V3_gold2_sigW aging/liquidity refinements.
import { random } from "../../util/index.ts";
import type {
	PlayerRatings,
	RatingKey,
} from "../../../common/types.basketball.ts";
import { coachingEffect } from "../../../common/budgetLevels.ts";
import limitRating from "./limitRating.ts";
import ovr from "./ovr.basketball.ts";
import spec from "./growthPD.basketball.json";

type Key = Exclude<RatingKey, "hgt">;

/** Piecewise linear interpolation over sorted knot arrays. */
const interpArr = (x: number, xs: readonly number[], ys: readonly number[]) => {
	if (x <= xs[0]!) {
		return ys[0]!;
	}
	for (let i = 1; i < xs.length; i++) {
		if (x <= xs[i]!) {
			const t = (x - xs[i - 1]!) / (xs[i]! - xs[i - 1]!);
			return ys[i - 1]! + t * (ys[i]! - ys[i - 1]!);
		}
	}
	return ys.at(-1)!;
};

const interp = (age: number, ys: number[]) => interpArr(age, P.knots, ys);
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
const P = spec as unknown as PXSpec;

const PHYS_KEYS: Key[] = ["stre", "spd", "jmp", "endu"];

/** Frozen V3_gold2_sigW parameters validated in Batch 6 (run 49177078148). */
export const V3_GOLD2_SIGW_CFG = {
	yPhysBoost: { endu: 0.16, stre: 0.04 } as Record<string, number>,
	yPhysWeights: [0, 0.0, 0.35, 0.85, 1.0, 0.5, 0],
	yEtaBoost: 0.09,
	yEtaWeights: [0, 0.2, 0.85, 1.0, 0.5, 0],
	yIqBoost: 0.22,
	yIqWeights: [0, 0.2, 0.85, 1.0, 0.4, 0],
	ySigMult: 1.38,
	ySigWeights: [0, 0.35, 1.0, 0.9, 0.4, 0],
	rectScaleFrac: 0.96,
	iqHi: 1.75,
	yLcapStart: 24,
	yLcapMult: 1.22,
	ovrRelief: 0.85,
	sigCenter: 58.0,
	sigScale: 2.2,
	mStart: 25,
	mPhysStart: 29,
	mPhysRelFloor: 0.35,
	mTauRelFloor: 0.15,
	mRhoFloor: 0.36,
	mIqRhoFloor: 0.09,
	mRhoShift: {
		ins: 0.72,
		dnk: 0.76,
		ft: 0.56,
		fg: 0.64,
		tp: 0.12,
		oiq: 0.26,
		diq: 0.36,
		drb: 0.74,
		pss: 0.72,
		reb: 0.64,
	} as Record<string, number>,
	mTauMult: 2.05,
	mPhysShift: {
		stre: -0.15,
		spd: -0.34,
		jmp: -0.34,
		endu: -0.24,
	} as Record<string, number>,
	mPhysSdMult: 1.32,
	bStart: 31,
	bRamp: 2,
	bRhoFloor: {
		ins: 0.12,
		dnk: 0.24,
		ft: 0.16,
		fg: 0.22,
		tp: 0.02,
		oiq: 0.02,
		diq: 0.1,
		drb: 0.14,
		pss: 0.12,
		reb: 0.1,
	} as Record<string, number>,
	bRhoShift: {
		ins: 0.06,
		dnk: 0.12,
		ft: 0.08,
		fg: 0.1,
		tp: 0.02,
		oiq: 0.02,
		diq: 0.06,
		drb: 0.07,
		pss: 0.05,
		reb: 0.05,
	} as Record<string, number>,
	bPhysShift: {
		stre: -0.28,
		spd: -0.74,
		jmp: -0.74,
		endu: -0.58,
	} as Record<string, number>,
	bPhysRamp: {
		stre: 0.08,
		spd: 0.2,
		jmp: 0.2,
		endu: 0.16,
	} as Record<string, number>,
	bRampCap: 6,
	bPhysCorr: 0.78,
	bPhysSdMult: 1.38,
	bPhysDCorr: 0.56,
	bPhysLink: {
		ins: 0.1,
		dnk: 0.36,
		ft: 0.0,
		fg: 0.06,
		tp: 0,
		oiq: 0.0,
		diq: 0.14,
		drb: 0.1,
		pss: 0.06,
		reb: 0.06,
	} as Record<string, number>,
	bTauMult: 1.25,
	aPhysSlope: {
		stre: 1.05,
		spd: 2.35,
		jmp: 2.25,
		endu: 1.95,
	} as Record<string, number>,
	aPhysCap: 10,
	aPhysSdMult: 1.35,
	aRhoFloor38: 0.22,
	aRhoSlope: {
		ins: 0.24,
		dnk: 0.45,
		ft: 0.16,
		fg: 0.22,
		tp: 0.12,
		oiq: 0.14,
		diq: 0.22,
		drb: 0.22,
		pss: 0.14,
		reb: 0.18,
	} as Record<string, number>,
	aRhoCap: 8,
	aTauMult38: 1.22,
	aLearn38Mult: 0.48,
} as const;

/** Set false to roll back immediately to the original PX9r (growth-g9-final-20261210) behavior. */
const USE_V3_GOLD2_SIGW = true;

const ageKnots22_28 = [22, 23, 24, 25, 26, 27, 28];
const etaKnots = [22, 23, 25, 26, 27, 28];
const iqKnots = [22, 23, 24, 26, 27, 28];
const sigKnots = [22, 24, 26, 28, 29, 30];
const midKnots = [
	V3_GOLD2_SIGW_CFG.mStart - 1,
	V3_GOLD2_SIGW_CFG.mStart + 1,
	27,
	29,
	V3_GOLD2_SIGW_CFG.bStart,
];
const midWeights = [0, 0.5, 1.0, 1.0, 1.0];

/** Smooth logistic OVR relief targeting 50-59 stagnation without eroding prime 62+ stars. */
const computeSigmoidRelief = (preOvr: number) =>
	1 -
	V3_GOLD2_SIGW_CFG.ovrRelief /
		(1 +
			Math.exp(
				-(preOvr - V3_GOLD2_SIGW_CFG.sigCenter) / V3_GOLD2_SIGW_CFG.sigScale,
			));

const adjustPhysicalMeanSd = (
	key: Key,
	age: number,
	mean: number,
	sd: number,
	ovrRel: number,
) => {
	const C = V3_GOLD2_SIGW_CFG;
	let m = mean;
	let s = sd;
	if (C.yPhysBoost[key] && age >= 23 && age <= 27) {
		m += C.yPhysBoost[key]! * interpArr(age, ageKnots22_28, C.yPhysWeights);
	}
	if (age >= C.mPhysStart && age < C.bStart) {
		const mpw = (age - C.mPhysStart + 1) / Math.max(1, C.bStart - C.mPhysStart);
		const mpRel = C.mPhysRelFloor + (1 - C.mPhysRelFloor) * ovrRel;
		if (C.mPhysShift[key]) {
			m += C.mPhysShift[key]! * mpw * mpRel;
		}
	}
	if (age >= C.mStart && age < C.bStart) {
		const mw = (age - C.mStart + 1) / Math.max(1, C.bStart - C.mStart);
		s *= 1 + (C.mPhysSdMult - 1) * mw;
	}
	if (age >= C.bStart) {
		const bw = Math.min(1, (age - C.bStart + 1) / C.bRamp);
		if (C.bPhysShift[key]) {
			m += C.bPhysShift[key]! * bw;
		}
		if (C.bPhysRamp[key] && age >= 33) {
			m -= C.bPhysRamp[key]! * Math.min(C.bRampCap, age - 32);
		}
		s *= 1 + (C.bPhysSdMult - 1) * bw;
	}
	if (age >= 38 && C.aPhysSlope[key]) {
		const k38 = Math.min(C.aPhysCap, age - 37);
		m -= C.aPhysSlope[key]! * k38;
		s *= C.aPhysSdMult;
	}
	return [m, s] as const;
};

const adjustLearningAndCap = (
	key: Key,
	age: number,
	aBase: number,
	sigBase: number,
	capBase: number,
) => {
	const C = V3_GOLD2_SIGW_CFG;
	const isIq = key === "oiq" || key === "diq";
	let aVal = aBase;
	let sigVal = sigBase;
	let cap = capBase;
	if (isIq && age >= 23 && age <= 27) {
		aVal += C.yIqBoost * interpArr(age, iqKnots, C.yIqWeights);
	}
	if (age >= 23 && age <= 29) {
		const sw = interpArr(age, sigKnots, C.ySigWeights);
		const kSig = 1 + (C.ySigMult - 1) * sw;
		sigVal *= kSig;
		if (aVal < 0) {
			aVal *= 1 + C.rectScaleFrac * (kSig - 1);
		}
	}
	if (age >= 38) {
		aVal *= C.aLearn38Mult;
		sigVal *= C.aLearn38Mult;
	}
	if (age >= C.yLcapStart && age <= 27) {
		cap *= C.yLcapMult;
	}
	return [aVal, sigVal, cap] as const;
};

const adjustDeclineParams = (
	key: Key,
	age: number,
	rhoBase: number,
	tauBase: number,
	ovrRel: number,
) => {
	const C = V3_GOLD2_SIGW_CFG;
	const isIq = key === "oiq" || key === "diq";
	let rhoVal = rhoBase;
	let tauVal = tauBase;
	if (age >= C.mStart && age < C.bStart) {
		const mw = interpArr(age, midKnots, midWeights);
		if (key !== "tp") {
			const fl = isIq ? C.mIqRhoFloor : C.mRhoFloor;
			if (rhoVal < fl) {
				rhoVal += mw * (fl - rhoVal) * ovrRel;
			}
			const shR = C.mRhoShift[key] ?? 0;
			rhoVal += shR * mw * ovrRel;
		}
		const tRel = C.mTauRelFloor + (1 - C.mTauRelFloor) * ovrRel;
		tauVal *= 1 + (C.mTauMult - 1) * mw * tRel;
	}
	if (age >= C.bStart) {
		const bw = Math.min(1, (age - C.bStart + 1) / C.bRamp);
		if (key !== "tp") {
			const fl = C.bRhoFloor[key] ?? 0;
			if (rhoVal < fl) {
				rhoVal = fl;
			}
			rhoVal += (C.bRhoShift[key] ?? 0) * bw;
			tauVal *= 1 + (C.bTauMult - 1) * bw;
		}
	}
	if (age >= 38 && C.aRhoSlope[key]) {
		const k38 = Math.min(C.aRhoCap, age - 37);
		if (rhoVal < C.aRhoFloor38 && key !== "tp") {
			rhoVal = C.aRhoFloor38;
		}
		rhoVal += k38 * C.aRhoSlope[key]!;
		tauVal *= C.aTauMult38;
	}
	return [rhoVal, tauVal] as const;
};

/**
 * Shared season development runner supporting both V3_gold2_sigW and the exact PX9r rollback baseline.
 * When useSigWV3 is false, execution order and RNG draws match growth-g9-final-20261210 bit-identically.
 */
const runPXDevelopment = (
	ratings: PlayerRatings,
	age: number,
	coachingLevel: number,
	useSigWV3: boolean,
) => {
	growHeight(ratings, age);
	const ce = coachingEffect(coachingLevel);
	// the rating row before this offseason (foundation and physical erosion read it; hgt after growHeight, as Python)
	const before: Record<string, number> = {};
	for (const key of ["hgt", ...P.skills, ...PHYS_KEYS] as RatingKey[]) {
		before[key] = ratings[key];
	}
	const C = V3_GOLD2_SIGW_CFG;
	const ovrRel = useSigWV3
		? computeSigmoidRelief(ovr({ ...ratings, ...before } as PlayerRatings))
		: 1;
	const zPhysComm =
		useSigWV3 && age >= C.bStart ? clip3(random.realGauss(0, 1)) : 0;

	for (const key of PHYS_KEYS) {
		const [mRaw, sd] = useSigWV3
			? adjustPhysicalMeanSd(
					key,
					age,
					interp(age, P.phys[key]!.mean),
					interp(age, P.phys[key]!.sd),
					ovrRel,
				)
			: ([interp(age, P.phys[key]!.mean), interp(age, P.phys[key]!.sd)] as const);
		const m = mRaw * (1 + (mRaw > 0 ? 1 : -1) * ce);
		let z = clip3(random.realGauss(0, 1));
		if (useSigWV3 && age >= C.bStart) {
			z = C.bPhysCorr * zPhysComm + Math.sqrt(1 - C.bPhysCorr * C.bPhysCorr) * z;
		}
		ratings[key] = limitRating(
			Math.floor(ratings[key] + m + sd * z + Math.random()),
		);
	}

	let eta = interp(age, P.eta);
	if (useSigWV3 && age >= 23 && age <= 27) {
		eta += C.yEtaBoost * interpArr(age, etaKnots, C.yEtaWeights);
	}
	const gam = interp(age, P.gam);
	const mu = interp(age, P.mu);
	const mc = P.mclip ?? 3;
	const M = Math.exp(
		eta * Math.min(mc, Math.max(-mc, random.realGauss(0, 1))) - (eta * eta) / 2,
	);
	let d = clip3(random.realGauss(0, 1));
	if (useSigWV3 && age >= C.bStart) {
		d = -C.bPhysDCorr * zPhysComm + Math.sqrt(1 - C.bPhysDCorr * C.bPhysDCorr) * d;
	}
	const g: number[] = [];
	for (let i = 0; i < P.ngroups; i++) {
		g.push(clip3(random.realGauss(0, 1)));
	}
	const kap = P.kappa ? interp(age, P.kappa) : 0;
	const cc = P.kappa ? clip3(random.realGauss(0, 1)) : 0;
	const iqHi = useSigWV3 && age >= 23 ? C.iqHi : (P.iq_hi ?? 9);
	const iqTerm = Math.min(
		iqHi,
		Math.max(
			-(P.iq_lo ?? 9),
			((ratings.oiq + ratings.diq) / 2 - (P.iq_ref ?? 55)) / 10,
		),
	);
	const learn38Mult = useSigWV3 && age >= 38 ? C.aLearn38Mult : 1;
	const iqShift =
		(P.iq_learn ? interp(age, P.iq_learn) * iqTerm : 0) * learn38Mult;
	const nonIq = P.skills.filter((k) => k !== "oiq" && k !== "diq");
	const own = nonIq.reduce((s, k) => s + ratings[k], 0) / nonIq.length;
	const lam = (P.spec_learn ? interp(age, P.spec_learn) : 0) * learn38Mult;
	const sc = P.spec_clip ?? 1.5;

	P.skills.forEach((key, j) => {
		const sh =
			key === "oiq" || key === "diq"
				? 0
				: iqShift +
					lam * Math.min(sc, Math.max(-sc, (ratings[key] - own) / 10));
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
			shF =
				interp(age, P.found_learn) *
				Math.min(
					fc,
					Math.max(P.found_steady || P.found_one_sided ? 0 : -fc, gap),
				);
		}
		const e =
			kap * cc +
			gam * g[P.group[j]!]! +
			Math.sqrt(1 - gam * gam - kap * kap) * clip3(random.realGauss(0, 1));
		const rawCap = P.lcap
			? interp(age, P.lcap) *
				(key === "oiq" || key === "diq" ? (P.iq_cap_scale ?? 1.2) : 1)
			: 0;
		const [aVal, sigVal, cap] = useSigWV3
			? adjustLearningAndCap(
					key,
					age,
					interp(age, P.a[key]!),
					interp(age, P.sigma[key]!),
					rawCap,
				)
			: ([interp(age, P.a[key]!), interp(age, P.sigma[key]!), rawCap] as const);

		let L =
			Math.max(0, aVal + sh + (P.found_steady ? 0 : shF) + sigVal * e) *
			M *
			(1 + ce);
		if (P.found_steady || P.practice) {
			L +=
				Math.max(
					0,
					(P.practice ? interp(age, P.practice) : 0) +
						(P.found_steady ? shF : 0),
				) *
				(1 + ce);
		}
		if (P.lcap) {
			L = cap * Math.tanh(L / cap);
		}
		const v = mu * d + Math.sqrt(1 - mu * mu) * clip3(random.realGauss(0, 1));
		const [rhoVal, tauVal] = useSigWV3
			? adjustDeclineParams(
					key,
					age,
					interp(age, P.rho[key]!),
					interp(age, P.tau[key]!),
					ovrRel,
				)
			: ([interp(age, P.rho[key]!), interp(age, P.tau[key]!)] as const);
		let R = Math.max(0, rhoVal + tauVal * v) * (1 - ce);
		if (useSigWV3 && age >= C.bStart && C.bPhysLink[key]) {
			const dpAvg =
				(ratings.spd -
					before.spd! +
					ratings.jmp -
					before.jmp! +
					ratings.endu -
					before.endu!) /
				3;
			R += C.bPhysLink[key]! * Math.max(0, -dpAvg);
		}
		const pl = P.phys_link?.[key];
		if (pl) {
			const dp =
				pl.keys.reduce((s, p) => s + ratings[p] - before[p]!, 0) /
				pl.keys.length;
			R += pl.c * Math.max(0, -dp);
		}
		ratings[key] = limitRating(
			Math.floor(ratings[key] + L - R + Math.random()),
		);
	});
};

/** Original PX9r (growth-g9-final-20261210) baseline retained for regression checks and rollback. */
export const developPXBaseline = (
	ratings: PlayerRatings,
	age: number,
	coachingLevel: number,
) => runPXDevelopment(ratings, age, coachingLevel, false);

const developPX = (
	ratings: PlayerRatings,
	age: number,
	coachingLevel: number,
) => runPXDevelopment(ratings, age, coachingLevel, USE_V3_GOLD2_SIGW);

export default developPX;
