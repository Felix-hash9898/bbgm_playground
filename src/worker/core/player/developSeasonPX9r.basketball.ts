// PX9r formula from growth-g9-final-20261210.
import { random } from "../../util/index.ts";
import type {
	PlayerRatings,
	RatingKey,
} from "../../../common/types.basketball.ts";
import { coachingEffect } from "../../../common/budgetLevels.ts";
import limitRating from "./limitRating.ts";
import spec from "./growthPD.basketball.json";

type Key = Exclude<RatingKey, "hgt">;

const interp = (age: number, ys: number[]) => {
	const xs = P.knots;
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
const developPX = (
	ratings: PlayerRatings,
	age: number,
	coachingLevel: number,
) => {
	growHeight(ratings, age);
	const ce = coachingEffect(coachingLevel);
	// the rating row before this offseason (foundation and physical erosion read it; hgt after growHeight, as Python)
	const before: Record<string, number> = {};
	for (const key of ["hgt", ...P.skills, ...PHYS_KEYS] as RatingKey[]) {
		before[key] = ratings[key];
	}
	const CAND_CFG = {
	"cStart": 99,
	"cPhysShift": null,
	"cPhysSdMult": 1,
	"cPhysCorr": 0,
	"cPhysDCorr": 0,
	"cSigmaMult": 1,
	"cAShift": 0,
	"cRhoFloor": null,
	"cRhoShift": 0,
	"cTauMult": 1,
	"cPhysLinkScalar": 0,
	"bStart": 31,
	"tpExempt": true,
	"bPhysShift": {
		"stre": -0.08,
		"spd": -0.22,
		"jmp": -0.18,
		"endu": -0.2
	},
	"bPhysSdMult": 1.32,
	"bPhysCorr": 0.75,
	"bPhysDCorr": 0.65,
	"bRhoFloor": 0.02,
	"bRhoShift": 0.1,
	"bTauMult": 1.3,
	"bPhysLink": {
		"ins": 0.187,
		"dnk": 0.289,
		"ft": 0.034,
		"fg": 0.153,
		"tp": 0,
		"oiq": 0.051,
		"diq": 0.17,
		"drb": 0.153,
		"pss": 0.102,
		"reb": 0.187
	},
	"useFrailty": true,
	"persistAr": 0.78,
	"persistPhys": 0.8,
	"persistDCorr": 0,
	"persistSkillVec": {
		"ins": 0.35,
		"dnk": 0.45,
		"ft": 0.05,
		"fg": 0.28,
		"tp": 0,
		"oiq": 0.08,
		"diq": 0.25,
		"drb": 0.25,
		"pss": 0.18,
		"reb": 0.3
	},
	"aPhysSlope": {
		"stre": 0.55,
		"spd": 1.15,
		"jmp": 1.05,
		"endu": 1.05
	},
	"aPhysCap": 8,
	"aPhysSdMult": 1.25,
	"aRhoFloor38": 0.15,
	"aRhoSlope": {
		"ins": 0.3,
		"dnk": 0.4,
		"ft": 0.12,
		"fg": 0.25,
		"tp": 0.12,
		"oiq": 0.2,
		"diq": 0.28,
		"drb": 0.28,
		"pss": 0.2,
		"reb": 0.24
	},
	"aRhoCap": 8,
	"aTauMult38": 1.15,
	"aLearn38Mult": 0.6
} as const;
	const inC = age >= CAND_CFG.cStart && age <= 29;
	const inB = age >= CAND_CFG.bStart;
	const inA = age >= 38;
	let fPos = 0;
	if (inB && (CAND_CFG.useFrailty || CAND_CFG.persistAr > 0)) {
		const eps = clip3(random.realGauss(0, 1));
		if (CAND_CFG.persistAr > 0) {
			const prevF = ratings.agingFrailty;
			const f =
				prevF === undefined
					? eps
					: CAND_CFG.persistAr * prevF +
						Math.sqrt(1 - CAND_CFG.persistAr * CAND_CFG.persistAr) * eps;
			ratings.agingFrailty = f;
			fPos = Math.max(0, f);
		} else {
			fPos = Math.max(0, eps);
		}
	}
	const needComm =
		(inB && (CAND_CFG.bPhysCorr > 0 || CAND_CFG.bPhysDCorr > 0)) ||
		(inC && (CAND_CFG.cPhysCorr > 0 || CAND_CFG.cPhysDCorr > 0));
	const zPhysComm = needComm ? clip3(random.realGauss(0, 1)) : 0;
	for (const key of PHYS_KEYS) {
		let m = interp(age, P.phys[key]!.mean);
		let sd = interp(age, P.phys[key]!.sd);
		if (inC) {
			if (CAND_CFG.cPhysShift) {
				m += (CAND_CFG.cPhysShift as Record<string, number>)[key] ?? 0;
			}
			sd *= CAND_CFG.cPhysSdMult;
		}
		if (inB) {
			if (CAND_CFG.bPhysShift) {
				m += (CAND_CFG.bPhysShift as Record<string, number>)[key] ?? 0;
			}
			sd *= CAND_CFG.bPhysSdMult;
			if (CAND_CFG.persistPhys > 0 && fPos > 0) {
				m -= CAND_CFG.persistPhys * fPos;
			}
		}
		if (inA) {
			if (CAND_CFG.aPhysSlope) {
				const k38 = Math.min(CAND_CFG.aPhysCap, age - 37);
				m -= k38 * ((CAND_CFG.aPhysSlope as Record<string, number>)[key] ?? 0);
			}
			sd *= CAND_CFG.aPhysSdMult;
		}
		m *= 1 + (m > 0 ? 1 : -1) * ce;
		let z = clip3(random.realGauss(0, 1));
		if (inC && CAND_CFG.cPhysCorr > 0) {
			z =
				CAND_CFG.cPhysCorr * zPhysComm +
				Math.sqrt(1 - CAND_CFG.cPhysCorr * CAND_CFG.cPhysCorr) * z;
		} else if (inB && CAND_CFG.bPhysCorr > 0) {
			z =
				CAND_CFG.bPhysCorr * zPhysComm +
				Math.sqrt(1 - CAND_CFG.bPhysCorr * CAND_CFG.bPhysCorr) * z;
		}
		const x = ratings[key] + m + sd * z;
		ratings[key] = limitRating(Math.floor(x + Math.random()));
	}
	const eta = interp(age, P.eta);
	const gam = interp(age, P.gam);
	const mu = interp(age, P.mu);
	const mc = P.mclip ?? 3;
	const M = Math.exp(
		eta * Math.min(mc, Math.max(-mc, random.realGauss(0, 1))) - (eta * eta) / 2,
	);
	let d = clip3(random.realGauss(0, 1));
	if (inC && CAND_CFG.cPhysDCorr > 0) {
		d =
			-CAND_CFG.cPhysDCorr * zPhysComm +
			Math.sqrt(1 - CAND_CFG.cPhysDCorr * CAND_CFG.cPhysDCorr) * d;
	}
	if (inB && CAND_CFG.bPhysDCorr > 0) {
		d =
			-CAND_CFG.bPhysDCorr * zPhysComm +
			Math.sqrt(1 - CAND_CFG.bPhysDCorr * CAND_CFG.bPhysDCorr) * d;
	}
	if (inB && CAND_CFG.persistDCorr > 0 && fPos > 0) {
		d =
			CAND_CFG.persistDCorr * fPos +
			Math.sqrt(1 - CAND_CFG.persistDCorr * CAND_CFG.persistDCorr) * d;
	}
	const g: number[] = [];
	for (let i = 0; i < P.ngroups; i++) {
		g.push(clip3(random.realGauss(0, 1)));
	}
	const kap = P.kappa ? interp(age, P.kappa) : 0;
	const cc = P.kappa ? clip3(random.realGauss(0, 1)) : 0;
	const iqTerm = Math.min(
		P.iq_hi ?? 9,
		Math.max(
			-(P.iq_lo ?? 9),
			((ratings.oiq + ratings.diq) / 2 - (P.iq_ref ?? 55)) / 10,
		),
	);
	const iqShift = P.iq_learn ? interp(age, P.iq_learn) * iqTerm : 0;
	const nonIq = P.skills.filter((k) => k !== "oiq" && k !== "diq");
	const own = nonIq.reduce((s, k) => s + ratings[k], 0) / nonIq.length;
	const lam = P.spec_learn ? interp(age, P.spec_learn) : 0;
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
		let L =
			Math.max(
				0,
				(interp(age, P.a[key]!) + (inC ? CAND_CFG.cAShift : 0)) +
					sh +
					(P.found_steady ? 0 : shF) +
					(interp(age, P.sigma[key]!) * (inC ? CAND_CFG.cSigmaMult : 1)) * e,
			) *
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
			const cap =
				interp(age, P.lcap) *
				(key === "oiq" || key === "diq" ? (P.iq_cap_scale ?? 1.2) : 1);
			L = cap * Math.tanh(L / cap);
		if (inA && CAND_CFG.aLearn38Mult !== 1) {
			L *= CAND_CFG.aLearn38Mult;
		}
		}
		const v = mu * d + Math.sqrt(1 - mu * mu) * clip3(random.realGauss(0, 1));
		let rhoVal = interp(age, P.rho[key]!);
		let tauVal = interp(age, P.tau[key]!);
		if (inC) {
			rhoVal += CAND_CFG.cRhoShift;
			if (CAND_CFG.cRhoFloor !== null) {
				rhoVal = Math.max(rhoVal, CAND_CFG.cRhoFloor);
			}
			tauVal *= CAND_CFG.cTauMult;
		}
		if (inB && !(CAND_CFG.tpExempt && key === "tp")) {
			rhoVal += CAND_CFG.bRhoShift;
			if (CAND_CFG.bRhoFloor !== null) {
				rhoVal = Math.max(rhoVal, CAND_CFG.bRhoFloor);
			}
			tauVal *= CAND_CFG.bTauMult;
		} else if (inB && CAND_CFG.tpExempt && key === "tp") {
			tauVal *= CAND_CFG.bTauMult;
		}
		if (inA) {
			if (CAND_CFG.aRhoSlope) {
				const k38 = Math.min(CAND_CFG.aRhoCap, age - 37);
				rhoVal += k38 * ((CAND_CFG.aRhoSlope as Record<string, number>)[key] ?? 0);
			}
			if (CAND_CFG.aRhoFloor38 !== null) {
				rhoVal = Math.max(rhoVal, CAND_CFG.aRhoFloor38);
			}
			tauVal *= CAND_CFG.aTauMult38;
		}
		let R = Math.max(0, rhoVal + tauVal * v) * (1 - ce);
		if (inB && CAND_CFG.bPhysLink) {
			const dpAvg =
				(ratings.spd - before.spd! + ratings.jmp - before.jmp! + ratings.endu - before.endu!) /
				3;
			R +=
				((CAND_CFG.bPhysLink as Record<string, number>)[key] ?? 0) *
				Math.max(0, -dpAvg);
		}
		if (inC && CAND_CFG.cPhysLinkScalar > 0) {
			const dpAvg =
				(ratings.spd - before.spd! + ratings.jmp - before.jmp! + ratings.endu - before.endu!) /
				3;
			R += CAND_CFG.cPhysLinkScalar * Math.max(0, -dpAvg);
		}
		if (inB && CAND_CFG.persistSkillVec && fPos > 0) {
			R += fPos * ((CAND_CFG.persistSkillVec as Record<string, number>)[key] ?? 0);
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

export default developPX;
