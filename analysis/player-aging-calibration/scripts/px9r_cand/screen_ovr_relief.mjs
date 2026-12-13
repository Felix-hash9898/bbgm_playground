import { readFileSync } from "node:fs";
import ovr from "../../../../src/worker/core/player/ovr.basketball.ts";
import pos from "../../../../src/worker/core/player/pos.basketball.ts";
import limitRating from "../../../../src/worker/core/player/limitRating.ts";

const spec = JSON.parse(
	readFileSync("/tmp/bbgm-px9r-cand-20261213/src/worker/core/player/growthPD.basketball.json", "utf8"),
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
		let u = 0, v = 0;
		while (u === 0) u = rand();
		while (v === 0) v = rand();
		const mag = Math.sqrt(-2 * Math.log(u));
		spare = mag * Math.sin(2 * Math.PI * v);
		return mag * Math.cos(2 * Math.PI * v);
	};
	return { rand, gauss };
}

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

function computeRel(preOvr, cfg) {
	if (cfg.sigCenter !== undefined) {
		const amp = cfg.ovrRelief ?? 0.95;
		const z = (preOvr - cfg.sigCenter) / (cfg.sigScale ?? 2.0);
		const sig = 1 / (1 + Math.exp(-z));
		return 1 - amp * sig;
	}
	if (cfg.ovrRelief) {
		return 1 - cfg.ovrRelief * Math.max(0, Math.min(1, (preOvr - (cfg.reliefStart ?? 56)) / (cfg.reliefSpan ?? 6)));
	}
	return 1;
}

const GOLD2_BASE = {
	yPhysBoost: { endu: 0.16, stre: 0.04 }, yPhysWeights: [0, 0.0, 0.35, 0.85, 1.0, 0.5, 0],
	yEtaBoost: 0.09, yEtaWeights: [0, 0.2, 0.85, 1.0, 0.5, 0],
	yIqBoost: 0.22, yIqWeights: [0, 0.2, 0.85, 1.0, 0.4, 0],
	ySigMult: 1.38, ySigWeights: [0, 0.35, 1.0, 0.9, 0.4, 0], rectScaleFrac: 0.96, iqHi: 1.75, yLcapStart: 24, yLcapMult: 1.22,
	mStart: 25, mPhysStart: 29, mPhysRel: true, mPhysRelFloor: 0.35, mTauRel: true, mTauRelFloor: 0.15,
	mTpExempt: true, mRhoFloor: 0.36, mIqRhoFloor: 0.09, reliefFloor: true,
	mRhoShift: { ins: 0.72, dnk: 0.76, ft: 0.56, fg: 0.64, tp: 0.12, oiq: 0.26, diq: 0.36, drb: 0.74, pss: 0.72, reb: 0.64 },
	mTauMult: 2.05, mPhysShift: { stre: -0.15, spd: -0.34, jmp: -0.34, endu: -0.24 }, mPhysSdMult: 1.32,
	bStart: 31, tpExempt: true, bRamp: 2,
	bRhoFloor: { ins: 0.12, dnk: 0.24, ft: 0.16, fg: 0.22, tp: 0.02, oiq: 0.02, diq: 0.1, drb: 0.14, pss: 0.12, reb: 0.1 },
	bRhoShift: { ins: 0.06, dnk: 0.12, ft: 0.08, fg: 0.1, tp: 0.02, oiq: 0.02, diq: 0.06, drb: 0.07, pss: 0.05, reb: 0.05 },
	bPhysShift: { stre: -0.28, spd: -0.74, jmp: -0.74, endu: -0.58 },
	bPhysRamp: { stre: 0.08, spd: 0.2, jmp: 0.2, endu: 0.16 }, bRampCap: 6,
	bPhysCorr: 0.78, bPhysSdMult: 1.38, bPhysDCorr: 0.56,
	bPhysLink: { ins: 0.1, dnk: 0.36, ft: 0.0, fg: 0.06, tp: 0, oiq: 0.0, diq: 0.14, drb: 0.1, pss: 0.06, reb: 0.06 },
	bTauMult: 1.25,
	aPhysSlope: { stre: 1.05, spd: 2.35, jmp: 2.25, endu: 1.95 }, aPhysCap: 10, aPhysSdMult: 1.35,
	aRhoFloor38: 0.22, aRhoSlope: { ins: 0.24, dnk: 0.45, ft: 0.16, fg: 0.22, tp: 0.12, oiq: 0.14, diq: 0.22, drb: 0.22, pss: 0.14, reb: 0.18 },
	aRhoCap: 8, aTauMult38: 1.22, aLearn38Mult: 0.48,
};

function makeKernel(ovrCfg = {}) {
	const cfg = { ...GOLD2_BASE, ...ovrCfg };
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
		const rel = computeRel(preOvr, cfg);
		const mScale = cfg.mScale ?? 1.0;
		const mPhysScale = cfg.mPhysScale ?? 1.0;

		const physG = clip3(rng.gauss());
		const physC = age >= cfg.bStart ? cfg.bPhysCorr : 0;
		for (const k of PHYS_KEYS) {
			let m = interpKnots(age, knots, spec.phys[k].mean);
			let sd = interpKnots(age, knots, spec.phys[k].sd);
			if (cfg.yPhysBoost?.[k] && age >= 23 && age <= 27) {
				m += cfg.yPhysBoost[k] * interpKnots(age, [22, 23, 24, 25, 26, 27, 28], cfg.yPhysWeights);
			}
			if (cfg.mPhysStart && age >= cfg.mPhysStart && age < cfg.bStart) {
				const mpw = (age - cfg.mPhysStart + 1) / Math.max(1, cfg.bStart - cfg.mPhysStart);
				const mpRel = cfg.mPhysRel ? (cfg.mPhysRelFloor ?? 0.35) + (1 - (cfg.mPhysRelFloor ?? 0.35)) * rel : 1;
				if (cfg.mPhysShift?.[k]) m += cfg.mPhysShift[k] * mpw * mpRel * mPhysScale;
			}
			if (cfg.mStart && age >= cfg.mStart && age < cfg.bStart) {
				const mw = (age - cfg.mStart + 1) / Math.max(1, cfg.bStart - cfg.mStart);
				if (cfg.mPhysSdMult) sd *= 1 + (cfg.mPhysSdMult - 1) * mw;
			}
			if (age >= cfg.bStart) {
				const bw = Math.min(1, (age - cfg.bStart + 1) / cfg.bRamp);
				m += cfg.bPhysShift[k] * bw;
				if (age >= 33) m -= cfg.bPhysRamp[k] * Math.min(cfg.bRampCap, age - 32);
				sd *= 1 + (cfg.bPhysSdMult - 1) * bw;
			}
			if (age >= 38) {
				const d37 = Math.min(cfg.aPhysCap, age - 37);
				m -= cfg.aPhysSlope[k] * d37;
				sd *= cfg.aPhysSdMult;
			}
			const z = physC > 0 ? physC * physG + Math.sqrt(1 - physC * physC) * clip3(rng.gauss()) : clip3(rng.gauss());
			ratings[k] = limitRating(Math.floor(ratings[k] + m + sd * z + rng.rand()));
		}

		let eta = interpKnots(age, knots, spec.eta);
		if (age >= 23 && age <= 27) eta += cfg.yEtaBoost * interpKnots(age, [22, 23, 25, 26, 27, 28], cfg.yEtaWeights);
		const gam = interpKnots(age, knots, spec.gam);
		const mu = interpKnots(age, knots, spec.mu);
		const mc = spec.mclip ?? 2.5;
		const M = Math.exp(eta * Math.min(mc, Math.max(-mc, rng.gauss())) - (eta * eta) / 2);
		const dRaw = clip3(rng.gauss());
		const d = age >= cfg.bStart ? -cfg.bPhysDCorr * physG + Math.sqrt(1 - cfg.bPhysDCorr ** 2) * dRaw : dRaw;
		const g = [];
		for (let i = 0; i < spec.ngroups; i++) g.push(clip3(rng.gauss()));
		const kap = interpKnots(age, knots, spec.kappa);
		const cc = clip3(rng.gauss());
		const iqHi = age >= 23 ? cfg.iqHi : (spec.iq_hi ?? 1.25);
		const iqTerm = Math.min(iqHi, Math.max(-(spec.iq_lo ?? 1.5), ((before.oiq + before.diq) / 2 - (spec.iq_ref ?? 50)) / 10));
		const iqMult = age >= 38 ? cfg.aLearn38Mult : 1;
		const iqShift = interpKnots(age, knots, spec.iq_learn) * iqTerm * iqMult;
		const nonIq = spec.skills.filter((k) => k !== "oiq" && k !== "diq");
		const own = nonIq.reduce((s, k) => s + before[k], 0) / nonIq.length;
		const lam = interpKnots(age, knots, spec.spec_learn) * iqMult;
		const sc = spec.spec_clip ?? 1.5;

		spec.skills.forEach((key, j) => {
			const isIq = key === "oiq" || key === "diq";
			const sh = isIq ? 0 : iqShift + lam * Math.min(sc, Math.max(-sc, (before[key] - own) / 10));
			const e = kap * cc + gam * g[spec.group[j]] + Math.sqrt(1 - gam * gam - kap * kap) * clip3(rng.gauss());
			let aVal = interpKnots(age, knots, spec.a[key]);
			let sigVal = interpKnots(age, knots, spec.sigma[key]);
			if (isIq && age >= 23 && age <= 27) aVal += cfg.yIqBoost * interpKnots(age, [22, 23, 24, 26, 27, 28], cfg.yIqWeights);
			if (age >= 23 && age <= 29) {
				const sw = interpKnots(age, [22, 24, 26, 28, 29, 30], cfg.ySigWeights);
				const kSig = 1 + (cfg.ySigMult - 1) * sw;
				sigVal *= kSig;
				if (aVal < 0) aVal *= 1 + cfg.rectScaleFrac * (kSig - 1);
			}
			if (age >= 38) { aVal *= cfg.aLearn38Mult; sigVal *= cfg.aLearn38Mult; }
			let L = Math.max(0, aVal + sh + sigVal * e) * M;
			let cap = interpKnots(age, knots, spec.lcap) * (isIq ? 1.2 : 1);
			if (age >= cfg.yLcapStart && age <= 27) cap *= cfg.yLcapMult;
			L = cap * Math.tanh(L / cap);

			const v = mu * d + Math.sqrt(1 - mu * mu) * clip3(rng.gauss());
			let rho = interpKnots(age, knots, spec.rho[key]);
			let tau = interpKnots(age, knots, spec.tau[key]);

			if (cfg.mStart && age >= cfg.mStart && age < cfg.bStart) {
				const mw = interpKnots(age, [cfg.mStart - 1, cfg.mStart + 1, 27, 29, cfg.bStart], [0, 0.5, 1.0, 1.0, 1.0]);
				if (key !== "tp") {
					const fl = isIq ? cfg.mIqRhoFloor : cfg.mRhoFloor;
					if (rho < fl) rho = rho + mw * (fl - rho) * (cfg.reliefFloor ? rel : 1) * mScale;
				}
				if (key !== "tp") {
					rho += (cfg.mRhoShift[key] ?? 0) * mw * rel * mScale;
				}
				const tRel = cfg.mTauRel ? (cfg.mTauRelFloor ?? 0.15) + (1 - (cfg.mTauRelFloor ?? 0.15)) * rel : 1;
				tau *= 1 + (cfg.mTauMult - 1) * mw * tRel;
			}
			if (age >= cfg.bStart) {
				const bw = Math.min(1, (age - cfg.bStart + 1) / cfg.bRamp);
				if (key !== "tp" && rho < (cfg.bRhoFloor[key] ?? 0)) rho = cfg.bRhoFloor[key];
				if (key !== "tp") rho += (cfg.bRhoShift[key] ?? 0) * bw;
				if (key !== "tp") tau *= 1 + (cfg.bTauMult - 1) * bw;
			}
			if (age >= 38) {
				const d37 = Math.min(cfg.aRhoCap, age - 37);
				if (key !== "tp" && rho < cfg.aRhoFloor38) rho = cfg.aRhoFloor38;
				rho += cfg.aRhoSlope[key] * d37;
				tau *= cfg.aTauMult38;
			}
			let R = Math.max(0, rho + tau * v);
			if (age >= cfg.bStart && cfg.bPhysLink[key]) {
				const dp = (ratings.spd - before.spd + ratings.jmp - before.jmp + ratings.endu - before.endu) / 3;
				R += cfg.bPhysLink[key] * Math.max(0, -dp);
			}
			ratings[key] = limitRating(Math.floor(ratings[key] + L - R + rng.rand()));
		});
	};
}

// Empirical mean rel in Gold2_orig for age 25-30 over all vs >=50 players: ~0.68 overall, ~0.58 over 50+
const ARMS = {
	PX9r_base: (() => {
		const k = spec.knots;
		return function(ratings, age, rng) {
			if (age <= 21) { const hr = rng.rand(); if (hr > 0.99 && age <= 20 && ratings.hgt <= 99) ratings.hgt += 1; if (hr > 0.999 && ratings.hgt <= 99) ratings.hgt += 1; }
			const before = {}; for (const x of R15) before[x] = ratings[x];
			for (const p of PHYS_KEYS) ratings[p] = limitRating(Math.floor(ratings[p] + interpKnots(age, k, spec.phys[p].mean) + interpKnots(age, k, spec.phys[p].sd) * clip3(rng.gauss()) + rng.rand()));
			const eta = interpKnots(age, k, spec.eta), gam = interpKnots(age, k, spec.gam), mu = interpKnots(age, k, spec.mu);
			const M = Math.exp(eta * Math.min(2.5, Math.max(-2.5, rng.gauss())) - eta * eta / 2);
			const d = clip3(rng.gauss()), g = []; for (let i = 0; i < spec.ngroups; i++) g.push(clip3(rng.gauss()));
			const kap = interpKnots(age, k, spec.kappa), cc = clip3(rng.gauss());
			const iqTerm = Math.min(spec.iq_hi ?? 9, Math.max(-(spec.iq_lo ?? 1.5), ((before.oiq + before.diq)/2 - (spec.iq_ref ?? 50))/10));
			const iqShift = interpKnots(age, k, spec.iq_learn) * iqTerm;
			const nonIq = spec.skills.filter(s => s !== "oiq" && s !== "diq");
			const own = nonIq.reduce((a, b) => a + before[b], 0) / nonIq.length;
			const lam = interpKnots(age, k, spec.spec_learn);
			spec.skills.forEach((key, j) => {
				const isIq = key === "oiq" || key === "diq";
				const sh = isIq ? 0 : iqShift + lam * Math.min(spec.spec_clip ?? 1.5, Math.max(-(spec.spec_clip ?? 1.5), (before[key] - own)/10));
				const e = kap * cc + gam * g[spec.group[j]] + Math.sqrt(1 - gam*gam - kap*kap) * clip3(rng.gauss());
				let L = Math.max(0, interpKnots(age, k, spec.a[key]) + sh + interpKnots(age, k, spec.sigma[key]) * e) * M;
				const cap = interpKnots(age, k, spec.lcap) * (isIq ? 1.2 : 1);
				L = cap * Math.tanh(L / cap);
				const v = mu * d + Math.sqrt(1 - mu*mu) * clip3(rng.gauss());
				const R = Math.max(0, interpKnots(age, k, spec.rho[key]) + interpKnots(age, k, spec.tau[key]) * v);
				ratings[key] = limitRating(Math.floor(ratings[key] + L - R + rng.rand()));
			});
		};
	})(),
	Gold2_orig: makeKernel({ ovrRelief: 0.95, reliefStart: 56, reliefSpan: 6 }),
	NoRel_raw:  makeKernel({ ovrRelief: 0.0 }),
	NoRel_m75:  makeKernel({ ovrRelief: 0.0, mScale: 0.75, mTauMult: 1.78, mPhysScale: 0.84 }),
	NoRel_m58:  makeKernel({ ovrRelief: 0.0, mScale: 0.58, mTauMult: 1.61, mPhysScale: 0.73 }),
	NoRel_m42:  makeKernel({ ovrRelief: 0.0, mScale: 0.42, mTauMult: 1.44, mPhysScale: 0.62 }),
	Sig_match:  makeKernel({ sigCenter: 59.0, sigScale: 1.5, ovrRelief: 0.95 }),
	Sig_c585s17:makeKernel({ sigCenter: 58.5, sigScale: 1.7, ovrRelief: 0.94 }),
	Sig_s18:    makeKernel({ sigCenter: 58.8, sigScale: 1.8, ovrRelief: 0.95 }),
	Sig_s20:    makeKernel({ sigCenter: 59.0, sigScale: 2.0, ovrRelief: 0.95 }),
	Sig_wide25: makeKernel({ sigCenter: 59.0, sigScale: 2.5, ovrRelief: 0.95 }),
	Sig_c58w22: makeKernel({ sigCenter: 58.0, sigScale: 2.2, ovrRelief: 0.85 }),
	Sig_noPRel: makeKernel({ sigCenter: 59.0, sigScale: 1.8, ovrRelief: 0.92, mPhysRel: false, mTauRel: true, mTauRelFloor: 0.25 }),
};

function simLeague(cellName, devFn, seedNum) {
	const cell = fixture[cellName];
	const st = cell.start;
	const rng = makeRng(seedNum);
	const players = cell.opening.map((p) => ({
		pid: p.pid, born: p.born, draftYear: st - 1, pick: 0,
		r: { ...p, ovr: p.ovr, pos: p.pos },
		hist: [{ season: st, age: st - p.born, ovr: p.ovr }], maxOvr: p.ovr,
	}));
	const draftByY = {};
	for (const d of cell.draftees) (draftByY[d.draftYear] ??= []).push(d);
	const ss = [];
	for (let sy = 1; sy < 20; sy++) {
		const season = st + sy;
		for (const d of draftByY[season] ?? []) {
			players.push({ pid: d.pid, born: d.born, draftYear: d.draftYear, pick: d.pick, r: { ...d, ovr: d.ovr, pos: d.pos }, hist: [{ season, age: season - d.born, ovr: d.ovr }], maxOvr: d.ovr });
		}
		const active = [];
		for (const p of players) {
			if (p.retired) continue;
			const age = season - p.born;
			if (p.draftYear < season) {
				devFn(p.r, age, rng);
				p.r.ovr = ovr(p.r); p.r.pos = pos(p.r);
				if (p.r.ovr > p.maxOvr) p.maxOvr = p.r.ovr;
				p.hist.push({ season, age, ovr: p.r.ovr });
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
			ss.push({ sy, n50: c50.length, n60: c60.length, n70: c70.length, n38p: active.filter((p) => season - p.born >= 38 && p.r.ovr >= 52).length });
		}
	}
	const avg = (arr, k) => arr.reduce((s, x) => s + x[k], 0) / arr.length;
	const late = ss.filter((s) => s.sy >= 14);
	let s25n = 0, s25s = 0, s25u = 0, s25d = 0, st27n = 0, st27ok = 0, st65n = 0, st65ok = 0, l50 = 0, l8 = 0, lbn = 0, lb60 = 0, lb62 = 0, c2n = 0, c26 = 0, c28 = 0;
	const byO = {}; for (let o = 53; o <= 64; o++) byO[o] = [0, 0, 0];
	const d1v = [], d3v = [], v21 = [], v22 = [];
	for (const p of players) {
		const hs = p.hist;
		if (p.draftYear >= st + 1 && p.draftYear <= st + 8) {
			const n50 = hs.filter((h) => h.ovr >= 50 && h.ovr <= 59).length;
			if (n50 >= 1) { l50++; if (n50 >= 8) l8++; }
		}
		let futMax = 0;
		for (let i = hs.length - 1; i >= 0; i--) {
			if (hs[i].ovr > futMax) futMax = hs[i].ovr;
			hs[i].fmax = futMax;
		}
		for (let i = 0; i < hs.length; i++) {
			const h = hs[i], sy = h.season - st;
			if (sy >= 1 && sy <= 14 && h.age === 25 && h.ovr >= 50 && h.ovr <= 57) {
				lbn++; if (h.fmax >= 60) lb60++; if (h.fmax >= 62) lb62++;
			}
			if (i + 1 < hs.length && hs[i + 1].season === h.season + 1) {
				const h1 = hs[i + 1];
				if (sy >= 5 && sy <= 18 && h.age >= 25 && h.age <= 29 && h.ovr >= 50 && h.ovr <= 59) {
					s25n++; if (h1.ovr >= 60) s25u++; else if (h1.ovr <= 49) s25d++; else s25s++;
				}
				if (sy >= 5 && h.age >= 25 && h.age <= 30 && h.ovr >= 53 && h.ovr <= 64) {
					byO[h.ovr][0]++; byO[h.ovr][1] += h1.ovr - h.ovr; if (h1.ovr - h.ovr <= -2) byO[h.ovr][2]++;
				}
			}
			if (i + 2 < hs.length && hs[i + 2].season === h.season + 2 && sy >= 1 && h.age >= 27 && h.age <= 33 && h.ovr >= 62) {
				c2n++; if (hs[i + 2].ovr - h.ovr <= -6) c26++; if (hs[i + 2].ovr - h.ovr <= -8) c28++;
			}
			if (i + 2 < hs.length && hs[i + 2].season === h.season + 2 && sy >= 5 && h.age >= 25 && h.age <= 28 && h.ovr >= 50) {
				v21.push(hs[i + 1].ovr - h.ovr); v22.push(hs[i + 2].ovr - h.ovr);
			}
			if (i + 3 < hs.length && hs[i + 3].season === h.season + 3 && h.age >= 29 && h.age <= 35 && h.ovr >= 50) {
				d1v.push(hs[i + 1].ovr - h.ovr); d3v.push(hs[i + 3].ovr - h.ovr);
			}
			if (i + 4 < hs.length && hs[i + 4].season === h.season + 4 && sy >= 1 && h.age >= 25 && h.age <= 27) {
				let min4 = 999; for (let k = 1; k <= 4; k++) if (hs[i + k].ovr < min4) min4 = hs[i + k].ovr;
				if (h.ovr >= 63) { st27n++; if (min4 >= 60) st27ok++; }
				if (h.ovr >= 65) { st65n++; if (min4 >= 62) st65ok++; }
			}
		}
	}
	const vr = (a) => { const m = a.reduce((x, y) => x + y, 0) / a.length; return a.reduce((x, y) => x + (y - m) ** 2, 0) / a.length; };
	return {
		n50: avg(ss, "n50"), n60: avg(ss, "n60"), lt60: avg(late, "n60"), n70: avg(ss, "n70"), lt70: avg(late, "n70"), n38p: avg(ss, "n38p"),
		st25: s25s / s25n, up60: s25u / s25n, dn49: s25d / s25n, ge8y: l8 / l50,
		st27_60: st27ok / Math.max(1, st27n), st27_65: st65ok / Math.max(1, st65n),
		c6: c26 / Math.max(1, c2n), c8: c28 / Math.max(1, c2n),
		lb60: lb60 / Math.max(1, lbn), lb62: lb62 / Math.max(1, lbn),
		vr3: vr(d3v) / (3 * vr(d1v)), vr2_25: vr(v22) / (2 * vr(v21)),
		d54: byO[54][1]/byO[54][0], d56: byO[56][1]/byO[56][0], d58: byO[58][1]/byO[58][0], d60: byO[60][1]/byO[60][0], d61: byO[61][1]/byO[61][0], d62: byO[62][1]/byO[62][0], d63: byO[63][1]/byO[63][0],
		c5859: byO[58][0] + byO[59][0], c6061: byO[60][0] + byO[61][0],
	};
}

const cells = ["real_2026_37", "real_2026_73", "rand_2026_37"];
const seeds = [2000, 3100, 4200, 5300];
const hdr = "arm        | n50  n60 lt60 n70 lt70 38p | st25  up60  dn49 ge8y | st63  st65  c6    c8   | lb60  lb62  | vr25 vr3  | d54   d56   d58   d60   d61   d62   d63  | 6061/5859";
console.log(hdr);
console.log("-".repeat(hdr.length));
for (const [name, fn] of Object.entries(ARMS)) {
	const res = [];
	for (const sd of seeds) for (let i = 0; i < cells.length; i++) res.push(simLeague(cells[i], fn, sd + i * 97));
	const m = {}; for (const k of Object.keys(res[0])) m[k] = res.reduce((s, r) => s + r[k], 0) / res.length;
	const ratio = m.c6061 / m.c5859;
	console.log(
		`${name.padEnd(10)} | ${m.n50.toFixed(0).padStart(3)} ${m.n60.toFixed(1).padStart(4)} ${m.lt60.toFixed(1).padStart(4)} ${m.n70.toFixed(1).padStart(3)} ${m.lt70.toFixed(1).padStart(4)} ${m.n38p.toFixed(1).padStart(3)} | ${m.st25.toFixed(3)} ${m.up60.toFixed(3)} ${m.dn49.toFixed(3)} ${m.ge8y.toFixed(2)} | ${m.st27_60.toFixed(3)} ${m.st27_65.toFixed(3)} ${m.c6.toFixed(3)} ${m.c8.toFixed(3)} | ${m.lb60.toFixed(3)} ${m.lb62.toFixed(3)} | ${m.vr2_25.toFixed(2)} ${m.vr3.toFixed(2)} | ${m.d54.toFixed(2).padStart(5)} ${m.d56.toFixed(2).padStart(5)} ${m.d58.toFixed(2).padStart(5)} ${m.d60.toFixed(2).padStart(5)} ${m.d61.toFixed(2).padStart(5)} ${m.d62.toFixed(2).padStart(5)} ${m.d63.toFixed(2).padStart(5)} | ${ratio.toFixed(3)}`,
	);
}
