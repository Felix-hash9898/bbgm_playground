import { readFileSync } from "node:fs";
import ovr from "../../../../src/worker/core/player/ovr.basketball.ts";
import pos from "../../../../src/worker/core/player/pos.basketball.ts";
import limitRating from "../../../../src/worker/core/player/limitRating.ts";

const spec = JSON.parse(
	readFileSync(
		"/tmp/bbgm-px9r-cand-20261213/src/worker/core/player/growthPD.basketball.json",
		"utf8",
	),
);
const fixture = JSON.parse(readFileSync("/tmp/px9r-cand-fixture.json", "utf8"));

function makeRng(seed) {
	let s = seed >>> 0;
	const rand = () => {
		s += 0x6d2b79f5;
		let t = Math.imul(s ^ (s >>> 15), 1 | s);
		t ^= t + Math.imul(t ^ (t >>> 7), 61 | t);
		return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
	};
	let spare = null;
	const gauss = () => {
		if (spare !== null) {
			const v = spare;
			spare = null;
			return v;
		}
		let u = 0;
		let v = 0;
		while (u === 0) u = rand();
		while (v === 0) v = rand();
		const mag = Math.sqrt(-2 * Math.log(u));
		spare = mag * Math.sin(2 * Math.PI * v);
		return mag * Math.cos(2 * Math.PI * v);
	};
	const uniform = (a, b) => a + (b - a) * rand();
	return { rand, gauss, uniform };
}

const bound = (x, lo, hi) => (x < lo ? lo : x > hi ? hi : x);
const clip3 = (z) => (z > 3 ? 3 : z < -3 ? -3 : z);
const PHYS_KEYS = ["stre", "spd", "jmp", "endu"];
const R15 = ["hgt", "stre", "spd", "jmp", "endu", "ins", "dnk", "ft", "fg", "tp", "oiq", "diq", "drb", "pss", "reb"];

function interpKnots(age, knots, ys) {
	if (age <= knots[0]) return ys[0];
	for (let i = 1; i < knots.length; i++) {
		if (age <= knots[i]) {
			const t = (age - knots[i - 1]) / (knots[i] - knots[i - 1]);
			return ys[i - 1] + t * (ys[i] - ys[i - 1]);
		}
	}
	return ys[ys.length - 1];
}

const shootMod = (age) => (age <= 28 ? 0 : age <= 31 ? 0.5 : age <= 35 ? 1.5 : 2);
const iqMod = (age) => (age <= 21 ? 4 : age <= 23 ? 3 : age <= 28 ? 0 : age <= 31 ? 1 : age <= 35 ? 2 : age <= 40 ? 2.5 : 2);
const spdMod = (age) => (age <= 27 ? 0 : age <= 28 ? -0.5 : age <= 32 ? -1.5 : age <= 35 ? -2.0 : age <= 38 ? -2.5 : age <= 40 ? -3.5 : -7.0);
function developOLD(ratings, age, rng) {
	if (age <= 21) {
		const hr = rng.rand();
		if (hr > 0.99 && age <= 20 && ratings.hgt <= 99) ratings.hgt += 1;
		if (hr > 0.999 && ratings.hgt <= 99) ratings.hgt += 1;
	}
	let val = age <= 21 ? 2 : age <= 25 ? 1 : age <= 28 ? 0 : age <= 31 ? -1 : age <= 35 ? -2 : age <= 40 ? -3 : age <= 43 ? -4 : -5;
	if (age <= 23) val += bound(rng.gauss() * 5, -4, 20);
	else if (age <= 25) val += bound(rng.gauss() * 5, -4, 10);
	else val += bound(rng.gauss() * 3, -2, 4);
	const formulas = {
		stre: [age <= 25 ? 1 : age <= 32 ? 1.5 : age <= 36 ? 0.5 : 0, -8, 12],
		spd: [spdMod(age), -12, 2],
		jmp: [spdMod(age), -12, 2],
		endu: [age <= 23 ? rng.uniform(0, 9) : age <= 31 ? 0 : age <= 33 ? -1 : age <= 36 ? -2 : age <= 41 ? -4 : -8, -11, 19],
		dnk: [age <= 28 ? 0 : 0.5, -3, 13],
		ins: [shootMod(age), -3, 13], ft: [shootMod(age), -3, 13], fg: [shootMod(age), -3, 13], tp: [shootMod(age), -3, 13],
		oiq: [iqMod(age), -3, age >= 24 ? 9 : 7 + 5 * (24 - age)],
		diq: [iqMod(age), -3, age >= 24 ? 9 : 7 + 5 * (24 - age)],
		drb: [shootMod(age), -2, 5], pss: [shootMod(age), -2, 5], reb: [shootMod(age), -2, 5],
	};
	for (const [k, [mod, lo, hi]] of Object.entries(formulas)) {
		ratings[k] = limitRating(ratings[k] + bound((val + mod) * rng.uniform(0.4, 1.4), lo, hi));
	}
}

function makePXKernel(cfg = {}) {
	const knots = spec.knots;
	return function develop(ratings, age, rng) {
		if (age <= 21) {
			const hr = rng.rand();
			if (hr > 0.99 && age <= 20 && ratings.hgt <= 99) ratings.hgt += 1;
			if (hr > 0.999 && ratings.hgt <= 99) ratings.hgt += 1;
		}
		const before = {};
		for (const k of R15) before[k] = ratings[k];
		const preOvr = ovr(before);
		const ovrStarReliefFn = () =>
			cfg.ovrRelief ? 1 - cfg.ovrRelief * Math.max(0, Math.min(1, (preOvr - (cfg.reliefStart ?? 57)) / (cfg.reliefSpan ?? 8))) : 1;

		const physG = clip3(rng.gauss());
		const physC = age >= (cfg.bStart ?? 31) ? (cfg.bPhysCorr ?? 0) : 0;
		for (const k of PHYS_KEYS) {
			let m = interpKnots(age, knots, spec.phys[k].mean);
			let sd = interpKnots(age, knots, spec.phys[k].sd);
			if (cfg.yPhysBoost?.[k] && age >= 23 && age <= 27) {
				const w = cfg.yPhysWeights ? interpKnots(age, [22, 23, 24, 25, 26, 27, 28], cfg.yPhysWeights) : 0;
				m += cfg.yPhysBoost[k] * w;
			}
			if (cfg.mPhysStart && age >= cfg.mPhysStart && age < (cfg.bStart ?? 31)) {
				const mpw = (age - cfg.mPhysStart + 1) / Math.max(1, (cfg.bStart ?? 31) - cfg.mPhysStart);
				const mpRel = cfg.mPhysRel ? (cfg.mPhysRelFloor ?? 0.3) + (1 - (cfg.mPhysRelFloor ?? 0.3)) * ovrStarReliefFn() : 1;
				if (cfg.mPhysShift?.[k]) m += cfg.mPhysShift[k] * mpw * mpRel;
			}
			if (cfg.mStart && age >= cfg.mStart && age < (cfg.bStart ?? 31)) {
				const mw = (age - cfg.mStart + 1) / Math.max(1, (cfg.bStart ?? 31) - cfg.mStart);
				if (!cfg.mPhysStart && cfg.mPhysShift?.[k]) m += cfg.mPhysShift[k] * mw;
				if (cfg.mPhysSdMult) sd *= 1 + (cfg.mPhysSdMult - 1) * mw;
			}
			if (age >= (cfg.bStart ?? 31)) {
				const bw = Math.min(1, (age - (cfg.bStart ?? 31) + 1) / (cfg.bRamp ?? 4));
				if (cfg.bPhysShift?.[k]) m += cfg.bPhysShift[k] * bw;
				if (cfg.bPhysRamp?.[k] && age >= 33) m -= cfg.bPhysRamp[k] * Math.min(cfg.bRampCap ?? 5, age - 32);
				if (cfg.bPhysSdMult) sd *= 1 + (cfg.bPhysSdMult - 1) * bw;
			}
			if (age >= 38 && cfg.aPhysSlope?.[k]) {
				const d37 = Math.min(cfg.aPhysCap ?? 8, age - 37);
				m -= cfg.aPhysSlope[k] * d37;
				if (cfg.aPhysSdMult) sd *= cfg.aPhysSdMult;
			}
			const z = physC > 0 ? physC * physG + Math.sqrt(1 - physC * physC) * clip3(rng.gauss()) : clip3(rng.gauss());
			ratings[k] = limitRating(Math.floor(ratings[k] + m + sd * z + rng.rand()));
		}

		let eta = interpKnots(age, knots, spec.eta);
		if (cfg.yEtaBoost && age >= 23 && age <= 27) {
			const yEw = cfg.yEtaWeights ?? [0, 0.7, 1, 0.9, 0.4, 0];
			eta += cfg.yEtaBoost * interpKnots(age, [22, 23, 25, 26, 27, 28], yEw);
		}
		const gam = interpKnots(age, knots, spec.gam);
		const mu = interpKnots(age, knots, spec.mu);
		const mc = spec.mclip ?? 2.5;
		const M = Math.exp(eta * Math.min(mc, Math.max(-mc, rng.gauss())) - (eta * eta) / 2);
		const dRaw = clip3(rng.gauss());
		const d =
			age >= (cfg.bStart ?? 31) && (cfg.bPhysDCorr ?? 0) > 0
				? -cfg.bPhysDCorr * physG + Math.sqrt(1 - cfg.bPhysDCorr ** 2) * dRaw
				: dRaw;
		const g = [];
		for (let i = 0; i < spec.ngroups; i++) g.push(clip3(rng.gauss()));
		const kap = interpKnots(age, knots, spec.kappa);
		const cc = clip3(rng.gauss());
		const iqHi = age >= 23 ? (cfg.iqHi ?? spec.iq_hi ?? 1.25) : (spec.iq_hi ?? 1.25);
		const iqTerm = Math.min(iqHi, Math.max(-(spec.iq_lo ?? 1.5), ((before.oiq + before.diq) / 2 - (spec.iq_ref ?? 50)) / 10));
		const iqMult = age >= 38 && cfg.aLearn38Mult ? cfg.aLearn38Mult : 1;
		const iqShift = interpKnots(age, knots, spec.iq_learn) * iqTerm * iqMult;
		const nonIq = spec.skills.filter((k) => k !== "oiq" && k !== "diq");
		const own = nonIq.reduce((s, k) => s + before[k], 0) / nonIq.length;
		const lam = interpKnots(age, knots, spec.spec_learn) * iqMult;
		const sc = spec.spec_clip ?? 1.5;

		const iqStarRelief = cfg.starRelief ? 1 - cfg.starRelief * Math.max(0, Math.min(1, ((before.oiq + before.diq) / 2 - 55) / 14)) : 1;
		const ovrStarRelief = ovrStarReliefFn();
		const rel = Math.min(iqStarRelief, ovrStarRelief);

		spec.skills.forEach((key, j) => {
			const isIq = key === "oiq" || key === "diq";
			const sh = isIq ? 0 : iqShift + lam * Math.min(sc, Math.max(-sc, (before[key] - own) / 10));
			const e = kap * cc + gam * g[spec.group[j]] + Math.sqrt(1 - gam * gam - kap * kap) * clip3(rng.gauss());
			let aVal = interpKnots(age, knots, spec.a[key]);
			let sigVal = interpKnots(age, knots, spec.sigma[key]);
			if (cfg.yIqBoost && isIq && age >= 23 && age <= 27) {
				const yIw = cfg.yIqWeights ?? [0, 0.8, 1.0, 0.8, 0.3, 0];
				aVal += cfg.yIqBoost * interpKnots(age, [22, 23, 24, 26, 27, 28], yIw);
			}
			if (cfg.ySkillA && !isIq && age >= 23 && age <= 28) {
				aVal += cfg.ySkillA * interpKnots(age, [22, 23, 25, 27, 28, 29], [0, 0.6, 1.0, 0.8, 0.3, 0]);
			}
			if (cfg.ySigMult && age >= 23 && age <= 29) {
				const swW = cfg.ySigWeights ?? [0, 0.8, 1.0, 0.9, 0.5, 0];
				const sw = interpKnots(age, [22, 24, 26, 28, 29, 30], swW);
				const kSig = 1 + (cfg.ySigMult - 1) * sw;
				sigVal *= kSig;
				if (cfg.rectScaleFrac && aVal < 0) aVal *= 1 + cfg.rectScaleFrac * (kSig - 1);
			}
			if (age >= 38 && cfg.aLearn38Mult) {
				aVal *= cfg.aLearn38Mult;
				sigVal *= cfg.aLearn38Mult;
			}
			let L = Math.max(0, aVal + sh + sigVal * e) * M;
			let cap = interpKnots(age, knots, spec.lcap) * (isIq ? 1.2 : 1);
			if (cfg.yLcapMult && age >= (cfg.yLcapStart ?? 24) && age <= 27) cap *= cfg.yLcapMult;
			L = cap * Math.tanh(L / cap);

			const v = mu * d + Math.sqrt(1 - mu * mu) * clip3(rng.gauss());
			let rho = interpKnots(age, knots, spec.rho[key]);
			let tau = interpKnots(age, knots, spec.tau[key]);

			if (cfg.mStart && age >= cfg.mStart && age < (cfg.bStart ?? 31)) {
				const mw = interpKnots(age, [cfg.mStart - 1, cfg.mStart + 1, 27, 29, cfg.bStart ?? 31], [0, 0.5, 1.0, 1.0, 1.0]);
				if (cfg.mRhoFloor !== undefined && key !== "tp") {
					const fl = isIq ? (cfg.mIqRhoFloor ?? cfg.mRhoFloor) : cfg.mRhoFloor;
					if (rho < fl) rho = rho + mw * (fl - rho) * (cfg.reliefFloor ? rel : 1);
				}
				if (cfg.mRhoShift && (!cfg.mTpExempt || key !== "tp")) {
					const shR = typeof cfg.mRhoShift === "object" ? (cfg.mRhoShift[key] ?? 0) : cfg.mRhoShift;
					rho += shR * mw * rel;
				}
				if (cfg.mTauMult) {
					const tRel = cfg.mTauRel ? (cfg.mTauRelFloor ?? 0.2) + (1 - (cfg.mTauRelFloor ?? 0.2)) * rel : 1;
					tau *= 1 + (cfg.mTauMult - 1) * mw * tRel;
				}
			}
			if (age >= (cfg.bStart ?? 31)) {
				const bw = Math.min(1, (age - (cfg.bStart ?? 31) + 1) / (cfg.bRamp ?? 3));
				if (cfg.bRhoFloor !== undefined && (!cfg.tpExempt || key !== "tp")) {
					const fl = typeof cfg.bRhoFloor === "object" ? (cfg.bRhoFloor[key] ?? 0) : cfg.bRhoFloor;
					if (rho < fl) rho = fl;
				}
				if (cfg.bRhoShift && (!cfg.tpExempt || key !== "tp")) {
					const shR = typeof cfg.bRhoShift === "object" ? (cfg.bRhoShift[key] ?? 0) : cfg.bRhoShift;
					rho += shR * bw;
				}
				if (cfg.bTauMult && (!cfg.tpExempt || key !== "tp")) tau *= 1 + (cfg.bTauMult - 1) * bw;
			}
			if (age >= 38 && cfg.aRhoSlope?.[key]) {
				const d37 = Math.min(cfg.aRhoCap ?? 8, age - 37);
				if (cfg.aRhoFloor38 !== undefined && rho < cfg.aRhoFloor38 && (!cfg.tpExempt || key !== "tp")) rho = cfg.aRhoFloor38;
				rho += cfg.aRhoSlope[key] * d37;
				if (cfg.aTauMult38) tau *= cfg.aTauMult38;
			}
			let R = Math.max(0, rho + tau * v);
			if (age >= (cfg.bStart ?? 31) && cfg.bPhysLink?.[key]) {
				const dp = (ratings.spd - before.spd + ratings.jmp - before.jmp + ratings.endu - before.endu) / 3;
				R += cfg.bPhysLink[key] * Math.max(0, -dp);
			}
			ratings[key] = limitRating(Math.floor(ratings[key] + L - R + rng.rand()));
		});
	};
}

const PL_TP0 = { ins: 0.22, dnk: 0.34, ft: 0.04, fg: 0.18, tp: 0, oiq: 0.06, diq: 0.2, drb: 0.18, pss: 0.12, reb: 0.22 };
const PL_PHYS = { ins: 0.1, dnk: 0.36, ft: 0.0, fg: 0.06, tp: 0, oiq: 0.0, diq: 0.14, drb: 0.1, pss: 0.06, reb: 0.06 };

const ARMS = {
	PX9r_MAIN: makePXKernel({}),
	OLD_MAIN: developOLD,
	AB_S3v2: makePXKernel({
		bStart: 31, tpExempt: true, bRamp: 1,
		bRhoFloor: 0.03, bRhoShift: 0.15, bPhysShift: { stre: -0.1, spd: -0.28, jmp: -0.24, endu: -0.26 },
		bPhysCorr: 0.75, bPhysSdMult: 1.35, bPhysDCorr: 0.68, bPhysLink: PL_TP0, bTauMult: 1.4,
		aPhysSlope: { stre: 0.6, spd: 1.25, jmp: 1.15, endu: 1.15 }, aPhysCap: 8, aPhysSdMult: 1.25,
		aRhoFloor38: 0.15, aRhoSlope: { ins: 0.34, dnk: 0.44, ft: 0.14, fg: 0.28, tp: 0.14, oiq: 0.22, diq: 0.3, drb: 0.3, pss: 0.22, reb: 0.26 },
		aTauMult38: 1.18, aLearn38Mult: 0.58,
	}),
	V3_physA2: makePXKernel({
		bStart: 31, tpExempt: true, bRamp: 2,
		bRhoFloor: { ins: 0.04, dnk: 0.22, ft: 0.14, fg: 0.2, tp: 0.0, oiq: 0.0, diq: 0.06, drb: 0.08, pss: 0.06, reb: 0.08 },
		bRhoShift: { ins: 0.06, dnk: 0.12, ft: 0.08, fg: 0.1, tp: 0.02, oiq: 0.02, diq: 0.06, drb: 0.07, pss: 0.05, reb: 0.05 },
		bPhysShift: { stre: -0.32, spd: -0.82, jmp: -0.82, endu: -0.66 },
		bPhysRamp: { stre: 0.08, spd: 0.2, jmp: 0.2, endu: 0.16 }, bRampCap: 6,
		bPhysCorr: 0.78, bPhysSdMult: 1.38, bPhysDCorr: 0.56, bPhysLink: PL_PHYS, bTauMult: 1.25,
		aPhysSlope: { stre: 1.05, spd: 2.35, jmp: 2.25, endu: 1.95 }, aPhysCap: 10, aPhysSdMult: 1.35,
		aRhoFloor38: 0.22, aRhoSlope: { ins: 0.24, dnk: 0.45, ft: 0.16, fg: 0.22, tp: 0.12, oiq: 0.14, diq: 0.22, drb: 0.22, pss: 0.14, reb: 0.18 },
		aTauMult38: 1.22, aLearn38Mult: 0.48,
	}),
	V3_bal1: makePXKernel({
		yPhysBoost: { endu: 0.14, stre: 0.04 }, yPhysWeights: [0, 0.0, 0.35, 0.85, 1.0, 0.5, 0],
		yEtaBoost: 0.07, yEtaWeights: [0, 0.15, 0.85, 1.0, 0.5, 0],
		yIqBoost: 0.18, yIqWeights: [0, 0.2, 0.8, 1.0, 0.4, 0], ySkillA: 0.0,
		ySigMult: 1.32, ySigWeights: [0, 0.35, 1.0, 0.9, 0.4, 0], rectScaleFrac: 0.98, iqHi: 1.65, yLcapStart: 24, yLcapMult: 1.18,
		ovrRelief: 0.94, reliefFloor: true, reliefStart: 56, reliefSpan: 6,
		mStart: 25, mPhysStart: 29, mPhysRel: true, mPhysRelFloor: 0.35, mTauRel: true, mTauRelFloor: 0.15,
		mTpExempt: true, mRhoFloor: 0.34, mIqRhoFloor: 0.08,
		mRhoShift: { ins: 0.72, dnk: 0.78, ft: 0.56, fg: 0.64, tp: 0.12, oiq: 0.26, diq: 0.36, drb: 0.75, pss: 0.72, reb: 0.64 },
		mTauMult: 2.25, mPhysShift: { stre: -0.18, spd: -0.4, jmp: -0.4, endu: -0.28 }, mPhysSdMult: 1.38,
		bStart: 31, tpExempt: true, bRamp: 2,
		bRhoFloor: { ins: 0.12, dnk: 0.24, ft: 0.16, fg: 0.22, tp: 0.02, oiq: 0.02, diq: 0.1, drb: 0.14, pss: 0.12, reb: 0.1 },
		bRhoShift: { ins: 0.06, dnk: 0.12, ft: 0.08, fg: 0.1, tp: 0.02, oiq: 0.02, diq: 0.06, drb: 0.07, pss: 0.05, reb: 0.05 },
		bPhysShift: { stre: -0.30, spd: -0.78, jmp: -0.78, endu: -0.62 },
		bPhysRamp: { stre: 0.08, spd: 0.2, jmp: 0.2, endu: 0.16 }, bRampCap: 6,
		bPhysCorr: 0.78, bPhysSdMult: 1.38, bPhysDCorr: 0.56, bPhysLink: PL_PHYS, bTauMult: 1.25,
		aPhysSlope: { stre: 1.05, spd: 2.35, jmp: 2.25, endu: 1.95 }, aPhysCap: 10, aPhysSdMult: 1.35,
		aRhoFloor38: 0.22, aRhoSlope: { ins: 0.24, dnk: 0.45, ft: 0.16, fg: 0.22, tp: 0.12, oiq: 0.14, diq: 0.22, drb: 0.22, pss: 0.14, reb: 0.18 },
		aRhoCap: 8, aTauMult38: 1.22, aLearn38Mult: 0.48,
	}),
	V3_bal2: makePXKernel({
		yPhysBoost: { endu: 0.18, stre: 0.05 }, yPhysWeights: [0, 0.0, 0.4, 0.9, 1.0, 0.5, 0],
		yEtaBoost: 0.09, yEtaWeights: [0, 0.2, 0.9, 1.0, 0.5, 0],
		yIqBoost: 0.24, yIqWeights: [0, 0.25, 0.85, 1.0, 0.4, 0], ySkillA: 0.0,
		ySigMult: 1.40, ySigWeights: [0, 0.4, 1.0, 0.9, 0.4, 0], rectScaleFrac: 0.96, iqHi: 1.75, yLcapStart: 24, yLcapMult: 1.22,
		ovrRelief: 0.94, reliefFloor: true, reliefStart: 56, reliefSpan: 6,
		mStart: 25, mPhysStart: 29, mPhysRel: true, mPhysRelFloor: 0.35, mTauRel: true, mTauRelFloor: 0.15,
		mTpExempt: true, mRhoFloor: 0.34, mIqRhoFloor: 0.08,
		mRhoShift: { ins: 0.72, dnk: 0.78, ft: 0.56, fg: 0.64, tp: 0.12, oiq: 0.26, diq: 0.36, drb: 0.75, pss: 0.72, reb: 0.64 },
		mTauMult: 2.15, mPhysShift: { stre: -0.16, spd: -0.36, jmp: -0.36, endu: -0.26 }, mPhysSdMult: 1.35,
		bStart: 31, tpExempt: true, bRamp: 2,
		bRhoFloor: { ins: 0.12, dnk: 0.24, ft: 0.16, fg: 0.22, tp: 0.02, oiq: 0.02, diq: 0.1, drb: 0.14, pss: 0.12, reb: 0.1 },
		bRhoShift: { ins: 0.06, dnk: 0.12, ft: 0.08, fg: 0.1, tp: 0.02, oiq: 0.02, diq: 0.06, drb: 0.07, pss: 0.05, reb: 0.05 },
		bPhysShift: { stre: -0.28, spd: -0.74, jmp: -0.74, endu: -0.58 },
		bPhysRamp: { stre: 0.08, spd: 0.2, jmp: 0.2, endu: 0.16 }, bRampCap: 6,
		bPhysCorr: 0.78, bPhysSdMult: 1.38, bPhysDCorr: 0.56, bPhysLink: PL_PHYS, bTauMult: 1.25,
		aPhysSlope: { stre: 1.05, spd: 2.35, jmp: 2.25, endu: 1.95 }, aPhysCap: 10, aPhysSdMult: 1.35,
		aRhoFloor38: 0.22, aRhoSlope: { ins: 0.24, dnk: 0.45, ft: 0.16, fg: 0.22, tp: 0.12, oiq: 0.14, diq: 0.22, drb: 0.22, pss: 0.14, reb: 0.18 },
		aRhoCap: 8, aTauMult38: 1.22, aLearn38Mult: 0.48,
	}),
	V3_bal3: makePXKernel({
		yPhysBoost: { endu: 0.12, stre: 0.04 }, yPhysWeights: [0, 0.0, 0.25, 0.8, 1.0, 0.5, 0],
		yEtaBoost: 0.06, yEtaWeights: [0, 0.0, 0.8, 1.0, 0.5, 0],
		yIqBoost: 0.16, yIqWeights: [0, 0.0, 0.8, 1.0, 0.4, 0], ySkillA: 0.0,
		ySigMult: 1.28, ySigWeights: [0, 0.25, 1.0, 0.9, 0.4, 0], rectScaleFrac: 1.0, iqHi: 1.6, yLcapStart: 24, yLcapMult: 1.15,
		ovrRelief: 0.94, reliefFloor: true, reliefStart: 56, reliefSpan: 6,
		mStart: 25, mPhysStart: 29, mPhysRel: true, mPhysRelFloor: 0.35, mTauRel: true, mTauRelFloor: 0.15,
		mTpExempt: true, mRhoFloor: 0.34, mIqRhoFloor: 0.08,
		mRhoShift: { ins: 0.68, dnk: 0.72, ft: 0.54, fg: 0.6, tp: 0.1, oiq: 0.24, diq: 0.34, drb: 0.7, pss: 0.68, reb: 0.6 },
		mTauMult: 2.1, mPhysShift: { stre: -0.16, spd: -0.36, jmp: -0.36, endu: -0.25 }, mPhysSdMult: 1.35,
		bStart: 31, tpExempt: true, bRamp: 2,
		bRhoFloor: { ins: 0.12, dnk: 0.24, ft: 0.16, fg: 0.22, tp: 0.02, oiq: 0.02, diq: 0.1, drb: 0.14, pss: 0.12, reb: 0.1 },
		bRhoShift: { ins: 0.06, dnk: 0.12, ft: 0.08, fg: 0.1, tp: 0.02, oiq: 0.02, diq: 0.06, drb: 0.07, pss: 0.05, reb: 0.05 },
		bPhysShift: { stre: -0.30, spd: -0.78, jmp: -0.78, endu: -0.62 },
		bPhysRamp: { stre: 0.08, spd: 0.2, jmp: 0.2, endu: 0.16 }, bRampCap: 6,
		bPhysCorr: 0.78, bPhysSdMult: 1.38, bPhysDCorr: 0.56, bPhysLink: PL_PHYS, bTauMult: 1.25,
		aPhysSlope: { stre: 1.05, spd: 2.35, jmp: 2.25, endu: 1.95 }, aPhysCap: 10, aPhysSdMult: 1.35,
		aRhoFloor38: 0.22, aRhoSlope: { ins: 0.24, dnk: 0.45, ft: 0.16, fg: 0.22, tp: 0.12, oiq: 0.14, diq: 0.22, drb: 0.22, pss: 0.14, reb: 0.18 },
		aRhoCap: 8, aTauMult38: 1.22, aLearn38Mult: 0.48,
	}),
	V3_mod: makePXKernel({
		yPhysBoost: { endu: 0.35, stre: 0.08 }, yPhysWeights: [0, 0.05, 0.45, 0.9, 1.0, 0.5, 0],
		yEtaBoost: 0.16, yIqBoost: 0.5, ySkillA: 0.0,
		ySigMult: 1.65, rectScaleFrac: 0.9, iqHi: 2.0, yLcapStart: 24, yLcapMult: 1.38,
		ovrRelief: 0.85, reliefFloor: true, reliefStart: 55, reliefSpan: 7,
		mStart: 24, mPhysStart: 28, mTpExempt: true, mRhoFloor: 0.32, mIqRhoFloor: 0.08,
		mRhoShift: { ins: 0.65, dnk: 0.7, ft: 0.52, fg: 0.6, tp: 0.12, oiq: 0.26, diq: 0.35, drb: 0.68, pss: 0.65, reb: 0.58 },
		mTauMult: 2.35, mPhysShift: { stre: -0.22, spd: -0.5, jmp: -0.5, endu: -0.35 }, mPhysSdMult: 1.45,
		bStart: 31, tpExempt: true, bRamp: 2,
		bRhoFloor: { ins: 0.12, dnk: 0.24, ft: 0.16, fg: 0.22, tp: 0.02, oiq: 0.02, diq: 0.1, drb: 0.14, pss: 0.12, reb: 0.1 },
		bRhoShift: { ins: 0.06, dnk: 0.12, ft: 0.08, fg: 0.1, tp: 0.02, oiq: 0.02, diq: 0.06, drb: 0.07, pss: 0.05, reb: 0.05 },
		bPhysShift: { stre: -0.32, spd: -0.82, jmp: -0.82, endu: -0.66 },
		bPhysRamp: { stre: 0.08, spd: 0.2, jmp: 0.2, endu: 0.16 }, bRampCap: 6,
		bPhysCorr: 0.78, bPhysSdMult: 1.38, bPhysDCorr: 0.56, bPhysLink: PL_PHYS, bTauMult: 1.25,
		aPhysSlope: { stre: 1.05, spd: 2.35, jmp: 2.25, endu: 1.95 }, aPhysCap: 10, aPhysSdMult: 1.35,
		aRhoFloor38: 0.22, aRhoSlope: { ins: 0.24, dnk: 0.45, ft: 0.16, fg: 0.22, tp: 0.12, oiq: 0.14, diq: 0.22, drb: 0.22, pss: 0.14, reb: 0.18 },
		aTauMult38: 1.22, aLearn38Mult: 0.48,
	}),
	V3_bal1: makePXKernel({
		yPhysBoost: { endu: 0.14, stre: 0.04 }, yPhysWeights: [0, 0.0, 0.35, 0.85, 1.0, 0.5, 0],
		yEtaBoost: 0.07, yEtaWeights: [0, 0.15, 0.85, 1.0, 0.5, 0],
		yIqBoost: 0.18, yIqWeights: [0, 0.2, 0.8, 1.0, 0.4, 0], ySkillA: 0.0,
		ySigMult: 1.32, ySigWeights: [0, 0.35, 1.0, 0.9, 0.4, 0], rectScaleFrac: 0.98, iqHi: 1.65, yLcapStart: 24, yLcapMult: 1.18,
		ovrRelief: 0.94, reliefFloor: true, reliefStart: 56, reliefSpan: 6,
		mStart: 25, mPhysStart: 29, mPhysRel: true, mPhysRelFloor: 0.35, mTauRel: true, mTauRelFloor: 0.15,
		mTpExempt: true, mRhoFloor: 0.34, mIqRhoFloor: 0.08,
		mRhoShift: { ins: 0.72, dnk: 0.78, ft: 0.56, fg: 0.64, tp: 0.12, oiq: 0.26, diq: 0.36, drb: 0.75, pss: 0.72, reb: 0.64 },
		mTauMult: 2.25, mPhysShift: { stre: -0.18, spd: -0.4, jmp: -0.4, endu: -0.28 }, mPhysSdMult: 1.38,
		bStart: 31, tpExempt: true, bRamp: 2,
		bRhoFloor: { ins: 0.12, dnk: 0.24, ft: 0.16, fg: 0.22, tp: 0.02, oiq: 0.02, diq: 0.1, drb: 0.14, pss: 0.12, reb: 0.1 },
		bRhoShift: { ins: 0.06, dnk: 0.12, ft: 0.08, fg: 0.1, tp: 0.02, oiq: 0.02, diq: 0.06, drb: 0.07, pss: 0.05, reb: 0.05 },
		bPhysShift: { stre: -0.30, spd: -0.78, jmp: -0.78, endu: -0.62 },
		bPhysRamp: { stre: 0.08, spd: 0.2, jmp: 0.2, endu: 0.16 }, bRampCap: 6,
		bPhysCorr: 0.78, bPhysSdMult: 1.38, bPhysDCorr: 0.56, bPhysLink: PL_PHYS, bTauMult: 1.25,
		aPhysSlope: { stre: 1.05, spd: 2.35, jmp: 2.25, endu: 1.95 }, aPhysCap: 10, aPhysSdMult: 1.35,
		aRhoFloor38: 0.22, aRhoSlope: { ins: 0.24, dnk: 0.45, ft: 0.16, fg: 0.22, tp: 0.12, oiq: 0.14, diq: 0.22, drb: 0.22, pss: 0.14, reb: 0.18 },
		aRhoCap: 8, aTauMult38: 1.22, aLearn38Mult: 0.48,
	}),
	V3_bal2: makePXKernel({
		yPhysBoost: { endu: 0.18, stre: 0.05 }, yPhysWeights: [0, 0.0, 0.4, 0.9, 1.0, 0.5, 0],
		yEtaBoost: 0.09, yEtaWeights: [0, 0.2, 0.9, 1.0, 0.5, 0],
		yIqBoost: 0.24, yIqWeights: [0, 0.25, 0.85, 1.0, 0.4, 0], ySkillA: 0.0,
		ySigMult: 1.40, ySigWeights: [0, 0.4, 1.0, 0.9, 0.4, 0], rectScaleFrac: 0.96, iqHi: 1.75, yLcapStart: 24, yLcapMult: 1.22,
		ovrRelief: 0.94, reliefFloor: true, reliefStart: 56, reliefSpan: 6,
		mStart: 25, mPhysStart: 29, mPhysRel: true, mPhysRelFloor: 0.35, mTauRel: true, mTauRelFloor: 0.15,
		mTpExempt: true, mRhoFloor: 0.34, mIqRhoFloor: 0.08,
		mRhoShift: { ins: 0.72, dnk: 0.78, ft: 0.56, fg: 0.64, tp: 0.12, oiq: 0.26, diq: 0.36, drb: 0.75, pss: 0.72, reb: 0.64 },
		mTauMult: 2.15, mPhysShift: { stre: -0.16, spd: -0.36, jmp: -0.36, endu: -0.26 }, mPhysSdMult: 1.35,
		bStart: 31, tpExempt: true, bRamp: 2,
		bRhoFloor: { ins: 0.12, dnk: 0.24, ft: 0.16, fg: 0.22, tp: 0.02, oiq: 0.02, diq: 0.1, drb: 0.14, pss: 0.12, reb: 0.1 },
		bRhoShift: { ins: 0.06, dnk: 0.12, ft: 0.08, fg: 0.1, tp: 0.02, oiq: 0.02, diq: 0.06, drb: 0.07, pss: 0.05, reb: 0.05 },
		bPhysShift: { stre: -0.28, spd: -0.74, jmp: -0.74, endu: -0.58 },
		bPhysRamp: { stre: 0.08, spd: 0.2, jmp: 0.2, endu: 0.16 }, bRampCap: 6,
		bPhysCorr: 0.78, bPhysSdMult: 1.38, bPhysDCorr: 0.56, bPhysLink: PL_PHYS, bTauMult: 1.25,
		aPhysSlope: { stre: 1.05, spd: 2.35, jmp: 2.25, endu: 1.95 }, aPhysCap: 10, aPhysSdMult: 1.35,
		aRhoFloor38: 0.22, aRhoSlope: { ins: 0.24, dnk: 0.45, ft: 0.16, fg: 0.22, tp: 0.12, oiq: 0.14, diq: 0.22, drb: 0.22, pss: 0.14, reb: 0.18 },
		aRhoCap: 8, aTauMult38: 1.22, aLearn38Mult: 0.48,
	}),
	V3_bal3: makePXKernel({
		yPhysBoost: { endu: 0.12, stre: 0.04 }, yPhysWeights: [0, 0.0, 0.25, 0.8, 1.0, 0.5, 0],
		yEtaBoost: 0.06, yEtaWeights: [0, 0.0, 0.8, 1.0, 0.5, 0],
		yIqBoost: 0.16, yIqWeights: [0, 0.0, 0.8, 1.0, 0.4, 0], ySkillA: 0.0,
		ySigMult: 1.28, ySigWeights: [0, 0.25, 1.0, 0.9, 0.4, 0], rectScaleFrac: 1.0, iqHi: 1.6, yLcapStart: 24, yLcapMult: 1.15,
		ovrRelief: 0.94, reliefFloor: true, reliefStart: 56, reliefSpan: 6,
		mStart: 25, mPhysStart: 29, mPhysRel: true, mPhysRelFloor: 0.35, mTauRel: true, mTauRelFloor: 0.15,
		mTpExempt: true, mRhoFloor: 0.34, mIqRhoFloor: 0.08,
		mRhoShift: { ins: 0.68, dnk: 0.72, ft: 0.54, fg: 0.6, tp: 0.1, oiq: 0.24, diq: 0.34, drb: 0.7, pss: 0.68, reb: 0.6 },
		mTauMult: 2.1, mPhysShift: { stre: -0.16, spd: -0.36, jmp: -0.36, endu: -0.25 }, mPhysSdMult: 1.35,
		bStart: 31, tpExempt: true, bRamp: 2,
		bRhoFloor: { ins: 0.12, dnk: 0.24, ft: 0.16, fg: 0.22, tp: 0.02, oiq: 0.02, diq: 0.1, drb: 0.14, pss: 0.12, reb: 0.1 },
		bRhoShift: { ins: 0.06, dnk: 0.12, ft: 0.08, fg: 0.1, tp: 0.02, oiq: 0.02, diq: 0.06, drb: 0.07, pss: 0.05, reb: 0.05 },
		bPhysShift: { stre: -0.30, spd: -0.78, jmp: -0.78, endu: -0.62 },
		bPhysRamp: { stre: 0.08, spd: 0.2, jmp: 0.2, endu: 0.16 }, bRampCap: 6,
		bPhysCorr: 0.78, bPhysSdMult: 1.38, bPhysDCorr: 0.56, bPhysLink: PL_PHYS, bTauMult: 1.25,
		aPhysSlope: { stre: 1.05, spd: 2.35, jmp: 2.25, endu: 1.95 }, aPhysCap: 10, aPhysSdMult: 1.35,
		aRhoFloor38: 0.22, aRhoSlope: { ins: 0.24, dnk: 0.45, ft: 0.16, fg: 0.22, tp: 0.12, oiq: 0.14, diq: 0.22, drb: 0.22, pss: 0.14, reb: 0.18 },
		aRhoCap: 8, aTauMult38: 1.22, aLearn38Mult: 0.48,
	}),
	V3_clean2: makePXKernel({
		yPhysBoost: { endu: 0.3, stre: 0.06 }, yPhysWeights: [0, 0.05, 0.45, 0.9, 1.0, 0.5, 0],
		yEtaBoost: 0.18, yIqBoost: 0.4, ySkillA: 0.0,
		ySigMult: 1.7, rectScaleFrac: 0.95, iqHi: 2.0, yLcapStart: 24, yLcapMult: 1.35,
		ovrRelief: 0.88, reliefFloor: true, reliefStart: 55, reliefSpan: 7,
		mStart: 24, mPhysStart: 28, mTpExempt: true, mRhoFloor: 0.4, mIqRhoFloor: 0.1,
		mRhoShift: { ins: 0.9, dnk: 0.95, ft: 0.68, fg: 0.78, tp: 0.16, oiq: 0.34, diq: 0.46, drb: 0.92, pss: 0.88, reb: 0.78 },
		mTauMult: 2.7, mPhysShift: { stre: -0.26, spd: -0.58, jmp: -0.58, endu: -0.42 }, mPhysSdMult: 1.55,
		bStart: 31, tpExempt: true, bRamp: 2,
		bRhoFloor: { ins: 0.12, dnk: 0.24, ft: 0.18, fg: 0.25, tp: 0.03, oiq: 0.02, diq: 0.1, drb: 0.14, pss: 0.12, reb: 0.1 },
		bRhoShift: { ins: 0.07, dnk: 0.12, ft: 0.1, fg: 0.12, tp: 0.03, oiq: 0.02, diq: 0.06, drb: 0.08, pss: 0.06, reb: 0.06 },
		bPhysShift: { stre: -0.34, spd: -0.85, jmp: -0.85, endu: -0.7 },
		bPhysRamp: { stre: 0.08, spd: 0.2, jmp: 0.2, endu: 0.16 }, bRampCap: 6,
		bPhysCorr: 0.78, bPhysSdMult: 1.38, bPhysDCorr: 0.56, bPhysLink: PL_PHYS, bTauMult: 1.25,
		aPhysSlope: { stre: 1.05, spd: 2.4, jmp: 2.3, endu: 2.0 }, aPhysCap: 10, aPhysSdMult: 1.35,
		aRhoFloor38: 0.22, aRhoSlope: { ins: 0.24, dnk: 0.45, ft: 0.18, fg: 0.25, tp: 0.14, oiq: 0.14, diq: 0.22, drb: 0.22, pss: 0.14, reb: 0.18 },
		aTauMult38: 1.22, aLearn38Mult: 0.48,
	}),
	V3_bal1: makePXKernel({
		yPhysBoost: { endu: 0.14, stre: 0.04 }, yPhysWeights: [0, 0.0, 0.35, 0.85, 1.0, 0.5, 0],
		yEtaBoost: 0.07, yEtaWeights: [0, 0.15, 0.85, 1.0, 0.5, 0],
		yIqBoost: 0.18, yIqWeights: [0, 0.2, 0.8, 1.0, 0.4, 0], ySkillA: 0.0,
		ySigMult: 1.32, ySigWeights: [0, 0.35, 1.0, 0.9, 0.4, 0], rectScaleFrac: 0.98, iqHi: 1.65, yLcapStart: 24, yLcapMult: 1.18,
		ovrRelief: 0.94, reliefFloor: true, reliefStart: 56, reliefSpan: 6,
		mStart: 25, mPhysStart: 29, mPhysRel: true, mPhysRelFloor: 0.35, mTauRel: true, mTauRelFloor: 0.15,
		mTpExempt: true, mRhoFloor: 0.34, mIqRhoFloor: 0.08,
		mRhoShift: { ins: 0.72, dnk: 0.78, ft: 0.56, fg: 0.64, tp: 0.12, oiq: 0.26, diq: 0.36, drb: 0.75, pss: 0.72, reb: 0.64 },
		mTauMult: 2.25, mPhysShift: { stre: -0.18, spd: -0.4, jmp: -0.4, endu: -0.28 }, mPhysSdMult: 1.38,
		bStart: 31, tpExempt: true, bRamp: 2,
		bRhoFloor: { ins: 0.12, dnk: 0.24, ft: 0.16, fg: 0.22, tp: 0.02, oiq: 0.02, diq: 0.1, drb: 0.14, pss: 0.12, reb: 0.1 },
		bRhoShift: { ins: 0.06, dnk: 0.12, ft: 0.08, fg: 0.1, tp: 0.02, oiq: 0.02, diq: 0.06, drb: 0.07, pss: 0.05, reb: 0.05 },
		bPhysShift: { stre: -0.30, spd: -0.78, jmp: -0.78, endu: -0.62 },
		bPhysRamp: { stre: 0.08, spd: 0.2, jmp: 0.2, endu: 0.16 }, bRampCap: 6,
		bPhysCorr: 0.78, bPhysSdMult: 1.38, bPhysDCorr: 0.56, bPhysLink: PL_PHYS, bTauMult: 1.25,
		aPhysSlope: { stre: 1.05, spd: 2.35, jmp: 2.25, endu: 1.95 }, aPhysCap: 10, aPhysSdMult: 1.35,
		aRhoFloor38: 0.22, aRhoSlope: { ins: 0.24, dnk: 0.45, ft: 0.16, fg: 0.22, tp: 0.12, oiq: 0.14, diq: 0.22, drb: 0.22, pss: 0.14, reb: 0.18 },
		aRhoCap: 8, aTauMult38: 1.22, aLearn38Mult: 0.48,
	}),
	V3_bal2: makePXKernel({
		yPhysBoost: { endu: 0.18, stre: 0.05 }, yPhysWeights: [0, 0.0, 0.4, 0.9, 1.0, 0.5, 0],
		yEtaBoost: 0.09, yEtaWeights: [0, 0.2, 0.9, 1.0, 0.5, 0],
		yIqBoost: 0.24, yIqWeights: [0, 0.25, 0.85, 1.0, 0.4, 0], ySkillA: 0.0,
		ySigMult: 1.40, ySigWeights: [0, 0.4, 1.0, 0.9, 0.4, 0], rectScaleFrac: 0.96, iqHi: 1.75, yLcapStart: 24, yLcapMult: 1.22,
		ovrRelief: 0.94, reliefFloor: true, reliefStart: 56, reliefSpan: 6,
		mStart: 25, mPhysStart: 29, mPhysRel: true, mPhysRelFloor: 0.35, mTauRel: true, mTauRelFloor: 0.15,
		mTpExempt: true, mRhoFloor: 0.34, mIqRhoFloor: 0.08,
		mRhoShift: { ins: 0.72, dnk: 0.78, ft: 0.56, fg: 0.64, tp: 0.12, oiq: 0.26, diq: 0.36, drb: 0.75, pss: 0.72, reb: 0.64 },
		mTauMult: 2.15, mPhysShift: { stre: -0.16, spd: -0.36, jmp: -0.36, endu: -0.26 }, mPhysSdMult: 1.35,
		bStart: 31, tpExempt: true, bRamp: 2,
		bRhoFloor: { ins: 0.12, dnk: 0.24, ft: 0.16, fg: 0.22, tp: 0.02, oiq: 0.02, diq: 0.1, drb: 0.14, pss: 0.12, reb: 0.1 },
		bRhoShift: { ins: 0.06, dnk: 0.12, ft: 0.08, fg: 0.1, tp: 0.02, oiq: 0.02, diq: 0.06, drb: 0.07, pss: 0.05, reb: 0.05 },
		bPhysShift: { stre: -0.28, spd: -0.74, jmp: -0.74, endu: -0.58 },
		bPhysRamp: { stre: 0.08, spd: 0.2, jmp: 0.2, endu: 0.16 }, bRampCap: 6,
		bPhysCorr: 0.78, bPhysSdMult: 1.38, bPhysDCorr: 0.56, bPhysLink: PL_PHYS, bTauMult: 1.25,
		aPhysSlope: { stre: 1.05, spd: 2.35, jmp: 2.25, endu: 1.95 }, aPhysCap: 10, aPhysSdMult: 1.35,
		aRhoFloor38: 0.22, aRhoSlope: { ins: 0.24, dnk: 0.45, ft: 0.16, fg: 0.22, tp: 0.12, oiq: 0.14, diq: 0.22, drb: 0.22, pss: 0.14, reb: 0.18 },
		aRhoCap: 8, aTauMult38: 1.22, aLearn38Mult: 0.48,
	}),
	V3_bal3: makePXKernel({
		yPhysBoost: { endu: 0.12, stre: 0.04 }, yPhysWeights: [0, 0.0, 0.25, 0.8, 1.0, 0.5, 0],
		yEtaBoost: 0.06, yEtaWeights: [0, 0.0, 0.8, 1.0, 0.5, 0],
		yIqBoost: 0.16, yIqWeights: [0, 0.0, 0.8, 1.0, 0.4, 0], ySkillA: 0.0,
		ySigMult: 1.28, ySigWeights: [0, 0.25, 1.0, 0.9, 0.4, 0], rectScaleFrac: 1.0, iqHi: 1.6, yLcapStart: 24, yLcapMult: 1.15,
		ovrRelief: 0.94, reliefFloor: true, reliefStart: 56, reliefSpan: 6,
		mStart: 25, mPhysStart: 29, mPhysRel: true, mPhysRelFloor: 0.35, mTauRel: true, mTauRelFloor: 0.15,
		mTpExempt: true, mRhoFloor: 0.34, mIqRhoFloor: 0.08,
		mRhoShift: { ins: 0.68, dnk: 0.72, ft: 0.54, fg: 0.6, tp: 0.1, oiq: 0.24, diq: 0.34, drb: 0.7, pss: 0.68, reb: 0.6 },
		mTauMult: 2.1, mPhysShift: { stre: -0.16, spd: -0.36, jmp: -0.36, endu: -0.25 }, mPhysSdMult: 1.35,
		bStart: 31, tpExempt: true, bRamp: 2,
		bRhoFloor: { ins: 0.12, dnk: 0.24, ft: 0.16, fg: 0.22, tp: 0.02, oiq: 0.02, diq: 0.1, drb: 0.14, pss: 0.12, reb: 0.1 },
		bRhoShift: { ins: 0.06, dnk: 0.12, ft: 0.08, fg: 0.1, tp: 0.02, oiq: 0.02, diq: 0.06, drb: 0.07, pss: 0.05, reb: 0.05 },
		bPhysShift: { stre: -0.30, spd: -0.78, jmp: -0.78, endu: -0.62 },
		bPhysRamp: { stre: 0.08, spd: 0.2, jmp: 0.2, endu: 0.16 }, bRampCap: 6,
		bPhysCorr: 0.78, bPhysSdMult: 1.38, bPhysDCorr: 0.56, bPhysLink: PL_PHYS, bTauMult: 1.25,
		aPhysSlope: { stre: 1.05, spd: 2.35, jmp: 2.25, endu: 1.95 }, aPhysCap: 10, aPhysSdMult: 1.35,
		aRhoFloor38: 0.22, aRhoSlope: { ins: 0.24, dnk: 0.45, ft: 0.16, fg: 0.22, tp: 0.12, oiq: 0.14, diq: 0.22, drb: 0.22, pss: 0.14, reb: 0.18 },
		aRhoCap: 8, aTauMult38: 1.22, aLearn38Mult: 0.48,
	}),
	V3_gold1: makePXKernel({
		yPhysBoost: { endu: 0.14, stre: 0.04 }, yPhysWeights: [0, 0.0, 0.35, 0.85, 1.0, 0.5, 0],
		yEtaBoost: 0.08, yEtaWeights: [0, 0.15, 0.85, 1.0, 0.5, 0],
		yIqBoost: 0.20, yIqWeights: [0, 0.2, 0.85, 1.0, 0.4, 0], ySkillA: 0.0,
		ySigMult: 1.36, ySigWeights: [0, 0.3, 1.0, 0.9, 0.4, 0], rectScaleFrac: 0.97, iqHi: 1.72, yLcapStart: 24, yLcapMult: 1.20,
		ovrRelief: 0.95, reliefFloor: true, reliefStart: 56, reliefSpan: 6,
		mStart: 25, mPhysStart: 29, mPhysRel: true, mPhysRelFloor: 0.35, mTauRel: true, mTauRelFloor: 0.15,
		mTpExempt: true, mRhoFloor: 0.34, mIqRhoFloor: 0.08,
		mRhoShift: { ins: 0.68, dnk: 0.72, ft: 0.52, fg: 0.60, tp: 0.11, oiq: 0.24, diq: 0.34, drb: 0.70, pss: 0.68, reb: 0.60 },
		mTauMult: 2.0, mPhysShift: { stre: -0.15, spd: -0.34, jmp: -0.34, endu: -0.24 }, mPhysSdMult: 1.32,
		bStart: 31, tpExempt: true, bRamp: 2,
		bRhoFloor: { ins: 0.12, dnk: 0.24, ft: 0.16, fg: 0.22, tp: 0.02, oiq: 0.02, diq: 0.1, drb: 0.14, pss: 0.12, reb: 0.1 },
		bRhoShift: { ins: 0.06, dnk: 0.12, ft: 0.08, fg: 0.1, tp: 0.02, oiq: 0.02, diq: 0.06, drb: 0.07, pss: 0.05, reb: 0.05 },
		bPhysShift: { stre: -0.28, spd: -0.74, jmp: -0.74, endu: -0.58 },
		bPhysRamp: { stre: 0.08, spd: 0.2, jmp: 0.2, endu: 0.16 }, bRampCap: 6,
		bPhysCorr: 0.78, bPhysSdMult: 1.38, bPhysDCorr: 0.56, bPhysLink: PL_PHYS, bTauMult: 1.25,
		aPhysSlope: { stre: 1.05, spd: 2.35, jmp: 2.25, endu: 1.95 }, aPhysCap: 10, aPhysSdMult: 1.35,
		aRhoFloor38: 0.22, aRhoSlope: { ins: 0.24, dnk: 0.45, ft: 0.16, fg: 0.22, tp: 0.12, oiq: 0.14, diq: 0.22, drb: 0.22, pss: 0.14, reb: 0.18 },
		aRhoCap: 8, aTauMult38: 1.22, aLearn38Mult: 0.48,
	}),
	V3_gold2: makePXKernel({
		yPhysBoost: { endu: 0.16, stre: 0.04 }, yPhysWeights: [0, 0.0, 0.35, 0.85, 1.0, 0.5, 0],
		yEtaBoost: 0.09, yEtaWeights: [0, 0.2, 0.85, 1.0, 0.5, 0],
		yIqBoost: 0.22, yIqWeights: [0, 0.2, 0.85, 1.0, 0.4, 0], ySkillA: 0.0,
		ySigMult: 1.38, ySigWeights: [0, 0.35, 1.0, 0.9, 0.4, 0], rectScaleFrac: 0.96, iqHi: 1.75, yLcapStart: 24, yLcapMult: 1.22,
		ovrRelief: 0.95, reliefFloor: true, reliefStart: 56, reliefSpan: 6,
		mStart: 25, mPhysStart: 29, mPhysRel: true, mPhysRelFloor: 0.35, mTauRel: true, mTauRelFloor: 0.15,
		mTpExempt: true, mRhoFloor: 0.36, mIqRhoFloor: 0.09,
		mRhoShift: { ins: 0.72, dnk: 0.76, ft: 0.56, fg: 0.64, tp: 0.12, oiq: 0.26, diq: 0.36, drb: 0.74, pss: 0.72, reb: 0.64 },
		mTauMult: 2.05, mPhysShift: { stre: -0.15, spd: -0.34, jmp: -0.34, endu: -0.24 }, mPhysSdMult: 1.32,
		bStart: 31, tpExempt: true, bRamp: 2,
		bRhoFloor: { ins: 0.12, dnk: 0.24, ft: 0.16, fg: 0.22, tp: 0.02, oiq: 0.02, diq: 0.1, drb: 0.14, pss: 0.12, reb: 0.1 },
		bRhoShift: { ins: 0.06, dnk: 0.12, ft: 0.08, fg: 0.1, tp: 0.02, oiq: 0.02, diq: 0.06, drb: 0.07, pss: 0.05, reb: 0.05 },
		bPhysShift: { stre: -0.28, spd: -0.74, jmp: -0.74, endu: -0.58 },
		bPhysRamp: { stre: 0.08, spd: 0.2, jmp: 0.2, endu: 0.16 }, bRampCap: 6,
		bPhysCorr: 0.78, bPhysSdMult: 1.38, bPhysDCorr: 0.56, bPhysLink: PL_PHYS, bTauMult: 1.25,
		aPhysSlope: { stre: 1.05, spd: 2.35, jmp: 2.25, endu: 1.95 }, aPhysCap: 10, aPhysSdMult: 1.35,
		aRhoFloor38: 0.22, aRhoSlope: { ins: 0.24, dnk: 0.45, ft: 0.16, fg: 0.22, tp: 0.12, oiq: 0.14, diq: 0.22, drb: 0.22, pss: 0.14, reb: 0.18 },
		aRhoCap: 8, aTauMult38: 1.22, aLearn38Mult: 0.48,
	}),
};

function simLeague(cellName, devFn, seedNum) {
	const cell = fixture[cellName];
	const st = cell.start;
	const rng = makeRng(seedNum);
	const players = cell.opening.map((p) => ({
		pid: p.pid, born: p.born, draftYear: st - 1, pick: 0,
		r: { ...p, ovr: p.ovr, pos: p.pos },
		hist: [{ season: st, age: st - p.born, ovr: p.ovr, pos: p.pos, spd: p.spd, tp: p.tp, oiq: p.oiq, fg: p.fg, ft: p.ft, reb: p.reb, endu: p.endu }],
		maxOvr: p.ovr,
	}));
	const draftByY = {};
	for (const d of cell.draftees) (draftByY[d.draftYear] ??= []).push(d);
	const seasonSummary = [];
	for (let sy = 1; sy < 20; sy++) {
		const season = st + sy;
		for (const d of draftByY[season] ?? []) {
			players.push({
				pid: d.pid, born: d.born, draftYear: d.draftYear, pick: d.pick,
				r: { ...d, ovr: d.ovr, pos: d.pos },
				hist: [{ season, age: season - d.born, ovr: d.ovr, pos: d.pos, spd: d.spd, tp: d.tp, oiq: d.oiq, fg: d.fg, ft: d.ft, reb: d.reb, endu: d.endu }],
				maxOvr: d.ovr,
			});
		}
		const active = [];
		for (const p of players) {
			if (p.retired) continue;
			const age = season - p.born;
			if (p.draftYear < season) {
				devFn(p.r, age, rng);
				p.r.ovr = ovr(p.r);
				p.r.pos = pos(p.r);
				if (p.r.ovr > p.maxOvr) p.maxOvr = p.r.ovr;
				p.hist.push({ season, age, ovr: p.r.ovr, pos: p.r.pos, spd: p.r.spd, tp: p.r.tp, oiq: p.r.oiq, fg: p.r.fg, ft: p.r.ft, reb: p.r.reb, endu: p.r.endu });
			}
			const estPot = p.r.ovr + Math.max(0, 26 - age) * 1.4;
			const isFA = p.r.ovr < 46;
			let ret = false;
			if (age > 33 || (estPot < 40 && isFA && age >= 22)) {
				const estWS = (1 / 85.017) * Math.max(estPot - 37, 0) ** 2;
				const logit = -1.4134 + (1 / 175.19) * Math.max(age - 18, 0) ** 2 - 0.971 * estWS;
				if (1 / (1 + Math.exp(-logit)) > rng.rand()) ret = true;
				if (!ret && age > 33 && p.r.ovr / p.maxOvr < 0.7 && 0.2 + (0.7 - p.r.ovr / p.maxOvr) > rng.rand()) ret = true;
			}
			if (ret) p.retired = true;
			else active.push(p);
		}
		if (sy >= 5) {
			const c50 = active.filter((p) => p.r.ovr >= 50 && p.r.ovr <= 59);
			const c60 = active.filter((p) => p.r.ovr >= 60);
			const c70 = active.filter((p) => p.r.ovr >= 70);
			seasonSummary.push({
				sy, n50: c50.length, n60: c60.length, n70: c70.length,
				n60_u28: c60.filter((p) => season - p.born <= 28).length,
				n60_33p: c60.filter((p) => season - p.born >= 33).length,
				n50_25_30: c50.filter((p) => season - p.born >= 25 && season - p.born <= 30).length,
				n38p_52: active.filter((p) => season - p.born >= 38 && p.r.ovr >= 52).length,
				b60: c60.filter((p) => ["PF", "C", "FC"].includes(p.r.pos.split("-")[0])).length,
				g60: c60.filter((p) => ["PG", "SG", "G"].includes(p.r.pos.split("-")[0])).length,
			});
		}
	}
	const avg = (arr, k) => arr.reduce((s, x) => s + x[k], 0) / arr.length;
	const late = seasonSummary.filter((s) => s.sy >= 14);
	let y21_n = 0, y21_d1 = 0, y22_n = 0, y22_d1 = 0, y22_m3 = 0;
	let s25_n = 0, s25_stay = 0, s25_up60 = 0, s25_dn49 = 0;
	let sd26_s = 0, sd26_s2 = 0, sd26_n = 0, c2_n = 0, c2_6 = 0, c2_8 = 0;
	let l_had50 = 0, l_ge8 = 0, pkSum = 0, pkN = 0, st27_n = 0, st27_ok = 0, spd38_s = 0, spd38_n = 0;
	let d1v = [], d3v = [], fg33s = 0, fg33n = 0, reb33s = 0, oiq33s = 0, spd33s = 0;
	const aD1 = {}, aN = {};
	for (let a = 22; a <= 32; a++) { aD1[a] = 0; aN[a] = 0; }
	for (const p of players) {
		const hs = p.hist;
		if (p.draftYear >= st + 1 && p.draftYear <= st + 8 && p.maxOvr >= 52) {
			let best = hs[0];
			for (const h of hs) if (h.ovr > best.ovr) best = h;
			pkSum += best.age; pkN++;
		}
		if (p.draftYear >= st + 1 && p.draftYear <= st + 8) {
			const n50 = hs.filter((h) => h.ovr >= 50 && h.ovr <= 59).length;
			if (n50 >= 1) { l_had50++; if (n50 >= 8) l_ge8++; }
		}
		for (let i = 0; i < hs.length; i++) {
			const h = hs[i];
			if (i + 1 < hs.length && hs[i + 1].season === h.season + 1) {
				const h1 = hs[i + 1], sy = h.season - st;
				if (sy >= 5 && h.age <= 21 && h.ovr >= 40) { y21_n++; y21_d1 += h1.ovr - h.ovr; }
				if (sy >= 5 && h.age <= 22 && h.ovr >= 40) { y22_n++; y22_d1 += h1.ovr - h.ovr; if (h1.ovr - h.ovr <= -3) y22_m3++; }
				if (sy >= 5 && h.age >= 25 && h.age <= 29 && h.ovr >= 45) { const d = h1.ovr - h.ovr; sd26_n++; sd26_s += d; sd26_s2 += d * d; }
				if (sy >= 5 && sy <= 18 && h.age >= 25 && h.age <= 29 && h.ovr >= 50 && h.ovr <= 59) {
					s25_n++; if (h1.ovr >= 60) s25_up60++; else if (h1.ovr <= 49) s25_dn49++; else s25_stay++;
				}
				if (sy >= 5 && h.age >= 22 && h.age <= 32 && h.ovr >= 25) { aN[h.age]++; aD1[h.age] += h1.ovr - h.ovr; }
				if (h.age >= 38 && h.ovr >= 52) { spd38_s += h.spd; spd38_n++; }
			}
			if (i + 2 < hs.length && hs[i + 2].season === h.season + 2 && h.season - st >= 1 && h.age >= 27 && h.age <= 33 && h.ovr >= 62) {
				c2_n++; if (hs[i + 2].ovr - h.ovr <= -6) c2_6++; if (hs[i + 2].ovr - h.ovr <= -8) c2_8++;
			}
			if (i + 3 < hs.length && hs[i + 3].season === h.season + 3 && h.age >= 29 && h.age <= 35 && h.ovr >= 50) {
				d1v.push(hs[i + 1].ovr - h.ovr); d3v.push(hs[i + 3].ovr - h.ovr);
			}
			if (i + 3 < hs.length && hs[i + 3].season === h.season + 3 && h.age >= 33 && h.age <= 36 && h.ovr >= 54) {
				fg33s += hs[i + 3].fg - h.fg; reb33s += hs[i + 3].reb - h.reb; oiq33s += hs[i + 3].oiq - h.oiq; spd33s += hs[i + 3].spd - h.spd; fg33n++;
			}
			if (i + 4 < hs.length && hs[i + 4].season === h.season + 4 && h.season - st >= 1 && h.age >= 25 && h.age <= 27 && h.ovr >= 63) {
				st27_n++; if (hs[i + 4].ovr >= 60) st27_ok++;
			}
		}
	}
	const vr = (arr) => { const m = arr.reduce((a, b) => a + b, 0) / arr.length; return arr.reduce((a, b) => a + (b - m) ** 2, 0) / arr.length; };
	return {
		n50: avg(seasonSummary, "n50"), n50_25_30: avg(seasonSummary, "n50_25_30"),
		n60: avg(seasonSummary, "n60"), n70: avg(seasonSummary, "n70"),
		late60: avg(late, "n60"), late70: avg(late, "n70"),
		n60_u28: avg(seasonSummary, "n60_u28"), n60_33p: avg(seasonSummary, "n60_33p"),
		n38p_52: avg(seasonSummary, "n38p_52"), spd38: spd38_n ? spd38_s / spd38_n : 0,
		b60: avg(seasonSummary, "b60"), g60: avg(seasonSummary, "g60"),
		y21_d1: y21_d1 / y21_n, y22_d1: y22_d1 / y22_n, y22_m3: y22_m3 / y22_n,
		sd26: Math.sqrt(Math.max(0, sd26_s2 / sd26_n - (sd26_s / sd26_n) ** 2)),
		c2_6: c2_6 / Math.max(1, c2_n), c2_8: c2_8 / Math.max(1, c2_n),
		s25_stay: s25_stay / s25_n, s25_up60: s25_up60 / s25_n, s25_dn49: s25_dn49 / s25_n,
		l_ge8: l_ge8 / Math.max(1, l_had50), pk_age: pkSum / Math.max(1, pkN),
		st27_ok: st27_ok / Math.max(1, st27_n),
		vr3: vr(d3v) / (3 * vr(d1v)),
		d33_fg: fg33n ? fg33s / fg33n : 0, d33_reb: fg33n ? reb33s / fg33n : 0,
		d33_oiq: fg33n ? oiq33s / fg33n : 0, d33_spd: fg33n ? spd33s / fg33n : 0,
		...Object.fromEntries(Object.keys(aD1).map((a) => [`d_${a}`, aD1[a] / Math.max(1, aN[a])])),
	};
}

const cells = ["real_2026_37", "real_2026_73", "rand_2026_37"];
const hdr = "arm        | n50  25-30 | n60  lt60 | n70 lt70 | u28 33+ | 38p spd38 | b60  g60 | y21  y22 m3 | sd26 c6   c8   | st25  up60  dn49 | ge8y pkAge st27 vr3 | 33-36(spd/fg/reb/oiq)";
console.log(hdr);
console.log("-".repeat(hdr.length));
const ageRows = [];
for (const [name, fn] of Object.entries(ARMS)) {
	const res = cells.map((c, idx) => simLeague(c, fn, 1000 + idx * 77));
	const m = {};
	for (const k of Object.keys(res[0])) m[k] = res.reduce((s, r) => s + r[k], 0) / res.length;
	ageRows.push({ name, m });
	console.log(
		`${name.padEnd(10)} | ${m.n50.toFixed(0).padStart(3)} ${m.n50_25_30.toFixed(0).padStart(6)} | ${m.n60.toFixed(1).padStart(4)} ${m.late60.toFixed(1).padStart(4)} | ${m.n70.toFixed(1).padStart(3)} ${m.late70.toFixed(1).padStart(4)} | ${m.n60_u28.toFixed(1).padStart(4)} ${m.n60_33p.toFixed(1).padStart(3)} | ${m.n38p_52.toFixed(1).padStart(3)} ${m.spd38.toFixed(1).padStart(5)} | ${m.b60.toFixed(1).padStart(4)} ${m.g60.toFixed(1).padStart(4)} | ${m.y21_d1.toFixed(2)} ${m.y22_d1.toFixed(2)} ${m.y22_m3.toFixed(2)} | ${m.sd26.toFixed(2)} ${m.c2_6.toFixed(2)} ${m.c2_8.toFixed(3)} | ${m.s25_stay.toFixed(3)} ${m.s25_up60.toFixed(3)} ${m.s25_dn49.toFixed(3)} | ${m.l_ge8.toFixed(2)} ${m.pk_age.toFixed(2)} ${m.st27_ok.toFixed(2)} ${m.vr3.toFixed(2)} | ${m.d33_spd.toFixed(1)}/${m.d33_fg.toFixed(1)}/${m.d33_reb.toFixed(1)}/${m.d33_oiq.toFixed(1)}`,
	);
}
console.log("\nAge-by-age d1 (22..32):");
for (const { name, m } of ageRows) {
	console.log(`${name.padEnd(10)}: ` + [22,23,24,25,26,27,28,29,30,31,32].map((a) => `${a}:${m[`d_${a}`].toFixed(2)}`).join(" "));
}
