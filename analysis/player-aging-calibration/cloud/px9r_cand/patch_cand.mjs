import { readFileSync, writeFileSync } from "node:fs";

const arm = process.argv[2];
if (!arm) throw new Error("Usage: patch_cand.mjs <ARM>");

const devSeasonPath = "src/worker/core/player/developSeason.ts";
const px9rPath = "src/worker/core/player/developSeasonPX9r.basketball.ts";

if (arm === "PX9r_MAIN") {
	console.log("PX9r_MAIN: baseline, no edits applied");
	process.exit(0);
}

if (arm === "OLD_MAIN") {
	let ds = readFileSync(devSeasonPath, "utf8");
	const target = "(preDraft ? developSeasonBasketball : developSeasonPX9r)";
	if (!ds.includes(target)) throw new Error("Target not found in developSeason.ts");
	ds = ds.replace(target, "developSeasonBasketball");
	writeFileSync(devSeasonPath, ds);
	console.log("Applied candidate patch: OLD_MAIN");
	process.exit(0);
}

const PL_ARCH = {
	ins: 0.22,
	dnk: 0.34,
	ft: 0.04,
	fg: 0.18,
	tp: 0.04,
	oiq: 0.1,
	diq: 0.22,
	drb: 0.18,
	pss: 0.12,
	reb: 0.22,
};

const PS_VEC = {
	ins: 0.35,
	dnk: 0.45,
	ft: 0.05,
	fg: 0.28,
	tp: 0.05,
	oiq: 0.15,
	diq: 0.3,
	drb: 0.25,
	pss: 0.18,
	reb: 0.3,
};

const PL_TP0 = {
	ins: 0.22,
	dnk: 0.34,
	ft: 0.04,
	fg: 0.18,
	tp: 0,
	oiq: 0.06,
	diq: 0.2,
	drb: 0.18,
	pss: 0.12,
	reb: 0.22,
};

const PS_TP0 = {
	ins: 0.35,
	dnk: 0.45,
	ft: 0.05,
	fg: 0.28,
	tp: 0,
	oiq: 0.08,
	diq: 0.25,
	drb: 0.25,
	pss: 0.18,
	reb: 0.3,
};

const scaleVec = (obj, k) =>
	Object.fromEntries(Object.entries(obj).map(([key, v]) => [key, Number((v * k).toFixed(4))]));

const A_WITH_B = {
	aPhysSlope: { stre: 0.45, spd: 0.95, jmp: 0.9, endu: 0.9 },
	aPhysCap: 8,
	aPhysSdMult: 1.2,
	aRhoFloor38: 0.15,
	aRhoSlope: {
		ins: 0.25, dnk: 0.35, ft: 0.1, fg: 0.2, tp: 0.1, oiq: 0.18, diq: 0.25, drb: 0.25, pss: 0.18, reb: 0.2,
	},
	aRhoCap: 8,
	aTauMult38: 1.15,
	aLearn38Mult: 0.65,
};

const A_REF = {
	aPhysSlope: { stre: 0.55, spd: 1.15, jmp: 1.05, endu: 1.05 },
	aPhysCap: 8,
	aPhysSdMult: 1.25,
	aRhoFloor38: 0.15,
	aRhoSlope: {
		ins: 0.3, dnk: 0.4, ft: 0.12, fg: 0.25, tp: 0.12, oiq: 0.2, diq: 0.28, drb: 0.28, pss: 0.2, reb: 0.24,
	},
	aRhoCap: 8,
	aTauMult38: 1.15,
	aLearn38Mult: 0.6,
};

const A_V2 = {
	aPhysSlope: { stre: 0.6, spd: 1.25, jmp: 1.15, endu: 1.15 },
	aPhysCap: 8,
	aPhysSdMult: 1.25,
	aRhoFloor38: 0.15,
	aRhoSlope: {
		ins: 0.34, dnk: 0.44, ft: 0.14, fg: 0.28, tp: 0.14, oiq: 0.22, diq: 0.3, drb: 0.3, pss: 0.22, reb: 0.26,
	},
	aRhoCap: 8,
	aTauMult38: 1.18,
	aLearn38Mult: 0.58,
};

const DEFAULTS = {
	cStart: 99,
	cPhysShift: null,
	cPhysSdMult: 1,
	cPhysCorr: 0,
	cPhysDCorr: 0,
	cSigmaMult: 1,
	cAShift: 0,
	cRhoFloor: null,
	cRhoShift: 0,
	cTauMult: 1,
	cPhysLinkScalar: 0,
	bStart: 30,
	tpExempt: false,
	bPhysShift: null,
	bPhysSdMult: 1,
	bPhysCorr: 0,
	bPhysDCorr: 0,
	bRhoFloor: null,
	bRhoShift: 0,
	bTauMult: 1,
	bPhysLink: null,
	useFrailty: false,
	persistAr: 0,
	persistPhys: 0,
	persistDCorr: 0,
	persistSkillVec: null,
	aPhysSlope: null,
	aPhysCap: 8,
	aPhysSdMult: 1,
	aRhoFloor38: null,
	aRhoSlope: null,
	aRhoCap: 8,
	aTauMult38: 1,
	aLearn38Mult: 1,
};

const AB_S3_CFG = {
	...DEFAULTS,
	...A_REF,
	bStart: 30,
	bRhoFloor: 0.05,
	bRhoShift: 0.2,
	bPhysShift: { stre: -0.14, spd: -0.36, jmp: -0.3, endu: -0.32 },
	bPhysCorr: 0.75,
	bPhysSdMult: 1.35,
	bPhysDCorr: 0.68,
	bPhysLink: PL_ARCH,
	bTauMult: 1.42,
};

const ARMS = {
	A1_phys: {
		...DEFAULTS,
		aPhysSlope: { stre: 0.8, spd: 1.6, jmp: 1.5, endu: 1.5 },
		aPhysCap: 8,
		aPhysSdMult: 1.35,
	},
	A2_skill: {
		...DEFAULTS,
		aRhoFloor38: 0.3,
		aRhoSlope: {
			ins: 0.55, dnk: 0.6, ft: 0.3, fg: 0.5, tp: 0.3, oiq: 0.45, diq: 0.5, drb: 0.55, pss: 0.45, reb: 0.4,
		},
		aRhoCap: 8,
		aTauMult38: 1.5,
		aLearn38Mult: 0.5,
	},
	A3_combo: {
		...DEFAULTS,
		aPhysSlope: { stre: 0.65, spd: 1.4, jmp: 1.3, endu: 1.3 },
		aPhysCap: 8,
		aPhysSdMult: 1.35,
		aRhoFloor38: 0.1,
		aRhoSlope: {
			ins: 0.45, dnk: 0.55, ft: 0.12, fg: 0.35, tp: 0.12, oiq: 0.25, diq: 0.35, drb: 0.4, pss: 0.25, reb: 0.3,
		},
		aRhoCap: 8,
		aTauMult38: 1.4,
		aLearn38Mult: 0.6,
	},
	B_only: {
		...DEFAULTS,
		bStart: 30,
		bRhoFloor: 0.05,
		bRhoShift: 0.18,
		bPhysShift: { stre: -0.12, spd: -0.32, jmp: -0.28, endu: -0.3 },
		bPhysCorr: 0.75,
		bPhysSdMult: 1.35,
		bPhysDCorr: 0.68,
		bPhysLink: scaleVec(PL_ARCH, 0.95),
		bTauMult: 1.42,
	},
	AB_S1: {
		...DEFAULTS,
		...A_WITH_B,
		bStart: 30,
		bRhoFloor: 0,
		bRhoShift: 0.14,
		bPhysShift: { stre: -0.1, spd: -0.28, jmp: -0.24, endu: -0.25 },
		bPhysCorr: 0.72,
		bPhysSdMult: 1.3,
		bPhysDCorr: 0.65,
		bPhysLink: scaleVec(PL_ARCH, 0.8),
		bTauMult: 1.32,
	},
	AB_S2: {
		...DEFAULTS,
		...A_WITH_B,
		bStart: 30,
		bRhoFloor: 0.05,
		bRhoShift: 0.2,
		bPhysShift: { stre: -0.14, spd: -0.36, jmp: -0.3, endu: -0.32 },
		bPhysCorr: 0.75,
		bPhysSdMult: 1.35,
		bPhysDCorr: 0.68,
		bPhysLink: scaleVec(PL_ARCH, 0.95),
		bTauMult: 1.42,
	},
	AB_P1: {
		...DEFAULTS,
		...A_WITH_B,
		bStart: 31,
		bRhoFloor: 0.03,
		bRhoShift: 0.12,
		bPhysShift: { stre: -0.1, spd: -0.26, jmp: -0.22, endu: -0.24 },
		bPhysCorr: 0.75,
		bPhysSdMult: 1.32,
		bPhysDCorr: 0.55,
		bPhysLink: scaleVec(PL_ARCH, 0.8),
		bTauMult: 1.32,
		persistAr: 0.78,
		persistPhys: 0.8,
		persistDCorr: 0.58,
	},
	AB_S3: AB_S3_CFG,
	AB_P2: {
		...DEFAULTS,
		...A_REF,
		bStart: 31,
		bRhoFloor: 0.03,
		bRhoShift: 0.14,
		bPhysShift: { stre: -0.1, spd: -0.26, jmp: -0.22, endu: -0.24 },
		bPhysCorr: 0.75,
		bPhysSdMult: 1.32,
		bPhysDCorr: 0.65,
		bPhysLink: scaleVec(PL_ARCH, 0.85),
		bTauMult: 1.32,
		useFrailty: true,
		persistAr: 0.78,
		persistPhys: 0.85,
		persistDCorr: 0,
		persistSkillVec: PS_VEC,
	},
	AB_P2_iid: {
		...DEFAULTS,
		...A_REF,
		bStart: 31,
		bRhoFloor: 0.03,
		bRhoShift: 0.14,
		bPhysShift: { stre: -0.1, spd: -0.26, jmp: -0.22, endu: -0.24 },
		bPhysCorr: 0.75,
		bPhysSdMult: 1.32,
		bPhysDCorr: 0.65,
		bPhysLink: scaleVec(PL_ARCH, 0.85),
		bTauMult: 1.32,
		useFrailty: true,
		persistAr: 0,
		persistPhys: 0.85,
		persistDCorr: 0,
		persistSkillVec: PS_VEC,
	},
	AB_S3v2: {
		...DEFAULTS,
		...A_V2,
		bStart: 31,
		tpExempt: true,
		bRhoFloor: 0.03,
		bRhoShift: 0.15,
		bPhysShift: { stre: -0.1, spd: -0.28, jmp: -0.24, endu: -0.26 },
		bPhysCorr: 0.75,
		bPhysSdMult: 1.35,
		bPhysDCorr: 0.68,
		bPhysLink: PL_TP0,
		bTauMult: 1.4,
	},
	AB_P2v2: {
		...DEFAULTS,
		...A_REF,
		bStart: 31,
		tpExempt: true,
		bRhoFloor: 0.02,
		bRhoShift: 0.1,
		bPhysShift: { stre: -0.08, spd: -0.22, jmp: -0.18, endu: -0.2 },
		bPhysCorr: 0.75,
		bPhysSdMult: 1.32,
		bPhysDCorr: 0.65,
		bPhysLink: scaleVec(PL_TP0, 0.85),
		bTauMult: 1.3,
		useFrailty: true,
		persistAr: 0.78,
		persistPhys: 0.8,
		persistDCorr: 0,
		persistSkillVec: PS_TP0,
	},
	ABC_26_bal: {
		...AB_S3_CFG,
		cStart: 26,
		cPhysShift: { stre: -0.35, spd: -0.25, jmp: -0.18, endu: -0.28 },
		cPhysSdMult: 1.4,
		cPhysCorr: 0.65,
		cPhysDCorr: 0.55,
		cSigmaMult: 1.12,
		cAShift: -1,
		cRhoFloor: -0.1,
		cRhoShift: 0.2,
		cTauMult: 1.5,
		cPhysLinkScalar: 0.12,
	},
	V3_physA2: {
		isV3: true,
		bStart: 31, tpExempt: true, bRamp: 2,
		bRhoFloor: { ins: 0.04, dnk: 0.22, ft: 0.14, fg: 0.2, tp: 0.0, oiq: 0.0, diq: 0.06, drb: 0.08, pss: 0.06, reb: 0.08 },
		bRhoShift: { ins: 0.06, dnk: 0.12, ft: 0.08, fg: 0.1, tp: 0.02, oiq: 0.02, diq: 0.06, drb: 0.07, pss: 0.05, reb: 0.05 },
		bPhysShift: { stre: -0.32, spd: -0.82, jmp: -0.82, endu: -0.66 },
		bPhysRamp: { stre: 0.08, spd: 0.2, jmp: 0.2, endu: 0.16 }, bRampCap: 6,
		bPhysCorr: 0.78, bPhysSdMult: 1.38, bPhysDCorr: 0.56,
		bPhysLink: { ins: 0.1, dnk: 0.36, ft: 0.0, fg: 0.06, tp: 0, oiq: 0.0, diq: 0.14, drb: 0.1, pss: 0.06, reb: 0.06 },
		bTauMult: 1.25,
		aPhysSlope: { stre: 1.05, spd: 2.35, jmp: 2.25, endu: 1.95 }, aPhysCap: 10, aPhysSdMult: 1.35,
		aRhoFloor38: 0.22, aRhoSlope: { ins: 0.24, dnk: 0.45, ft: 0.16, fg: 0.22, tp: 0.12, oiq: 0.14, diq: 0.22, drb: 0.22, pss: 0.14, reb: 0.18 },
		aRhoCap: 8, aTauMult38: 1.22, aLearn38Mult: 0.48,
	},
	V3_mod: {
		isV3: true,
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
		bPhysCorr: 0.78, bPhysSdMult: 1.38, bPhysDCorr: 0.56,
		bPhysLink: { ins: 0.1, dnk: 0.36, ft: 0.0, fg: 0.06, tp: 0, oiq: 0.0, diq: 0.14, drb: 0.1, pss: 0.06, reb: 0.06 },
		bTauMult: 1.25,
		aPhysSlope: { stre: 1.05, spd: 2.35, jmp: 2.25, endu: 1.95 }, aPhysCap: 10, aPhysSdMult: 1.35,
		aRhoFloor38: 0.22, aRhoSlope: { ins: 0.24, dnk: 0.45, ft: 0.16, fg: 0.22, tp: 0.12, oiq: 0.14, diq: 0.22, drb: 0.22, pss: 0.14, reb: 0.18 },
		aRhoCap: 8, aTauMult38: 1.22, aLearn38Mult: 0.48,
	},
	V3_clean2: {
		isV3: true,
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
		bPhysCorr: 0.78, bPhysSdMult: 1.38, bPhysDCorr: 0.56,
		bPhysLink: { ins: 0.1, dnk: 0.36, ft: 0.0, fg: 0.06, tp: 0, oiq: 0.0, diq: 0.14, drb: 0.1, pss: 0.06, reb: 0.06 },
		bTauMult: 1.25,
		aPhysSlope: { stre: 1.05, spd: 2.4, jmp: 2.3, endu: 2.0 }, aPhysCap: 10, aPhysSdMult: 1.35,
		aRhoFloor38: 0.22, aRhoSlope: { ins: 0.24, dnk: 0.45, ft: 0.18, fg: 0.25, tp: 0.14, oiq: 0.14, diq: 0.22, drb: 0.22, pss: 0.14, reb: 0.18 },
		aRhoCap: 8, aTauMult38: 1.22, aLearn38Mult: 0.48,
	},
	V3_gold1: {
		isV3: true,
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
		bPhysCorr: 0.78, bPhysSdMult: 1.38, bPhysDCorr: 0.56,
		bPhysLink: { ins: 0.1, dnk: 0.36, ft: 0.0, fg: 0.06, tp: 0, oiq: 0.0, diq: 0.14, drb: 0.1, pss: 0.06, reb: 0.06 },
		bTauMult: 1.25,
		aPhysSlope: { stre: 1.05, spd: 2.35, jmp: 2.25, endu: 1.95 }, aPhysCap: 10, aPhysSdMult: 1.35,
		aRhoFloor38: 0.22, aRhoSlope: { ins: 0.24, dnk: 0.45, ft: 0.16, fg: 0.22, tp: 0.12, oiq: 0.14, diq: 0.22, drb: 0.22, pss: 0.14, reb: 0.18 },
		aRhoCap: 8, aTauMult38: 1.22, aLearn38Mult: 0.48,
	},
	V3_gold2: {
		isV3: true,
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
		bPhysCorr: 0.78, bPhysSdMult: 1.38, bPhysDCorr: 0.56,
		bPhysLink: { ins: 0.1, dnk: 0.36, ft: 0.0, fg: 0.06, tp: 0, oiq: 0.0, diq: 0.14, drb: 0.1, pss: 0.06, reb: 0.06 },
		bTauMult: 1.25,
		aPhysSlope: { stre: 1.05, spd: 2.35, jmp: 2.25, endu: 1.95 }, aPhysCap: 10, aPhysSdMult: 1.35,
		aRhoFloor38: 0.22, aRhoSlope: { ins: 0.24, dnk: 0.45, ft: 0.16, fg: 0.22, tp: 0.12, oiq: 0.14, diq: 0.22, drb: 0.22, pss: 0.14, reb: 0.18 },
		aRhoCap: 8, aTauMult38: 1.22, aLearn38Mult: 0.48,
	},
	Gold2_NoRelRaw: {
		isV3: true,
		yPhysBoost: { endu: 0.16, stre: 0.04 }, yPhysWeights: [0, 0.0, 0.35, 0.85, 1.0, 0.5, 0],
		yEtaBoost: 0.09, yEtaWeights: [0, 0.2, 0.85, 1.0, 0.5, 0],
		yIqBoost: 0.22, yIqWeights: [0, 0.2, 0.85, 1.0, 0.4, 0], ySkillA: 0.0,
		ySigMult: 1.38, ySigWeights: [0, 0.35, 1.0, 0.9, 0.4, 0], rectScaleFrac: 0.96, iqHi: 1.75, yLcapStart: 24, yLcapMult: 1.22,
		ovrRelief: 0.0, reliefFloor: true,
		mStart: 25, mPhysStart: 29, mPhysRel: true, mPhysRelFloor: 0.35, mTauRel: true, mTauRelFloor: 0.15,
		mTpExempt: true, mRhoFloor: 0.36, mIqRhoFloor: 0.09,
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
	},
	Gold2_NoRel58: {
		isV3: true,
		yPhysBoost: { endu: 0.16, stre: 0.04 }, yPhysWeights: [0, 0.0, 0.35, 0.85, 1.0, 0.5, 0],
		yEtaBoost: 0.09, yEtaWeights: [0, 0.2, 0.85, 1.0, 0.5, 0],
		yIqBoost: 0.22, yIqWeights: [0, 0.2, 0.85, 1.0, 0.4, 0], ySkillA: 0.0,
		ySigMult: 1.38, ySigWeights: [0, 0.35, 1.0, 0.9, 0.4, 0], rectScaleFrac: 0.96, iqHi: 1.75, yLcapStart: 24, yLcapMult: 1.22,
		ovrRelief: 0.0, reliefFloor: true, mScale: 0.58, mPhysScale: 0.73,
		mStart: 25, mPhysStart: 29, mPhysRel: true, mPhysRelFloor: 0.35, mTauRel: true, mTauRelFloor: 0.15,
		mTpExempt: true, mRhoFloor: 0.36, mIqRhoFloor: 0.09,
		mRhoShift: { ins: 0.72, dnk: 0.76, ft: 0.56, fg: 0.64, tp: 0.12, oiq: 0.26, diq: 0.36, drb: 0.74, pss: 0.72, reb: 0.64 },
		mTauMult: 1.61, mPhysShift: { stre: -0.15, spd: -0.34, jmp: -0.34, endu: -0.24 }, mPhysSdMult: 1.32,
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
	},
	V3_gold2_sig20: {
		isV3: true,
		yPhysBoost: { endu: 0.16, stre: 0.04 }, yPhysWeights: [0, 0.0, 0.35, 0.85, 1.0, 0.5, 0],
		yEtaBoost: 0.09, yEtaWeights: [0, 0.2, 0.85, 1.0, 0.5, 0],
		yIqBoost: 0.22, yIqWeights: [0, 0.2, 0.85, 1.0, 0.4, 0], ySkillA: 0.0,
		ySigMult: 1.38, ySigWeights: [0, 0.35, 1.0, 0.9, 0.4, 0], rectScaleFrac: 0.96, iqHi: 1.75, yLcapStart: 24, yLcapMult: 1.22,
		ovrRelief: 0.95, reliefFloor: true, sigCenter: 59.0, sigScale: 2.0,
		mStart: 25, mPhysStart: 29, mPhysRel: true, mPhysRelFloor: 0.35, mTauRel: true, mTauRelFloor: 0.15,
		mTpExempt: true, mRhoFloor: 0.36, mIqRhoFloor: 0.09,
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
	},
	V3_gold2_sigW: {
		isV3: true,
		yPhysBoost: { endu: 0.16, stre: 0.04 }, yPhysWeights: [0, 0.0, 0.35, 0.85, 1.0, 0.5, 0],
		yEtaBoost: 0.09, yEtaWeights: [0, 0.2, 0.85, 1.0, 0.5, 0],
		yIqBoost: 0.22, yIqWeights: [0, 0.2, 0.85, 1.0, 0.4, 0], ySkillA: 0.0,
		ySigMult: 1.38, ySigWeights: [0, 0.35, 1.0, 0.9, 0.4, 0], rectScaleFrac: 0.96, iqHi: 1.75, yLcapStart: 24, yLcapMult: 1.22,
		ovrRelief: 0.85, reliefFloor: true, sigCenter: 58.0, sigScale: 2.2,
		mStart: 25, mPhysStart: 29, mPhysRel: true, mPhysRelFloor: 0.35, mTauRel: true, mTauRelFloor: 0.15,
		mTpExempt: true, mRhoFloor: 0.36, mIqRhoFloor: 0.09,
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
	},
};

if (arm === "PX9r_MAIN") {
	console.log("PX9r_MAIN: clean baseline (no patch)");
	process.exit(0);
}
if (!(arm in ARMS)) throw new Error(`Unknown candidate arm: ${arm}`);
const cfg = ARMS[arm];

let s = readFileSync(px9rPath, "utf8");
const cfgLiteral = JSON.stringify(cfg, null, "\t");

if (cfg.isV3) {
	s = s.replace(
		'import limitRating from "./limitRating.ts";',
		'import limitRating from "./limitRating.ts";\nimport ovr from "./ovr.basketball.ts";',
	);
	s = s.replace(
		"const clip3 = (z: number) => (z > 3 ? 3 : z < -3 ? -3 : z);",
		`const interpArr = (x: number, xs: number[], ys: number[]) => {
	if (x <= xs[0]!) return ys[0]!;
	for (let i = 1; i < xs.length; i++) {
		if (x <= xs[i]!) {
			const t = (x - xs[i - 1]!) / (xs[i]! - xs[i - 1]!);
			return ys[i - 1]! + t * (ys[i]! - ys[i - 1]!);
		}
	}
	return ys.at(-1)!;
};
const clip3 = (z: number) => (z > 3 ? 3 : z < -3 ? -3 : z);`,
	);
	const tLoopV3 =
		"for (const key of PHYS_KEYS) {\n\t\tlet m = interp(age, P.phys[key]!.mean);\n\t\tm *= 1 + (m > 0 ? 1 : -1) * ce;\n\t\tconst x =\n\t\t\tratings[key] +\n\t\t\tm +\n\t\t\tinterp(age, P.phys[key]!.sd) * clip3(random.realGauss(0, 1));\n\t\tratings[key] = limitRating(Math.floor(x + Math.random()));\n\t}";
	if (!s.includes(tLoopV3)) throw new Error("V3 PHYS_KEYS target not found");
	s = s.replace(
		tLoopV3,
		`const V3_CFG = ${cfgLiteral} as any;
	const preOvr = ovr({ ...ratings, ...before } as PlayerRatings);
	const ovrRel = V3_CFG.sigCenter !== undefined
		? 1 - (V3_CFG.ovrRelief ?? 0.95) / (1 + Math.exp(-(preOvr - V3_CFG.sigCenter) / (V3_CFG.sigScale ?? 2.0)))
		: (V3_CFG.ovrRelief ? 1 - V3_CFG.ovrRelief * Math.max(0, Math.min(1, (preOvr - (V3_CFG.reliefStart ?? 55)) / (V3_CFG.reliefSpan ?? 7))) : 1);
	const mScaleV3 = V3_CFG.mScale ?? 1.0;
	const mPhysScaleV3 = V3_CFG.mPhysScale ?? 1.0;
	const bStart = V3_CFG.bStart ?? 31;
	const zPhysComm = age >= bStart && ((V3_CFG.bPhysCorr ?? 0) > 0 || (V3_CFG.bPhysDCorr ?? 0) > 0) ? clip3(random.realGauss(0, 1)) : 0;
	for (const key of PHYS_KEYS) {
		let m = interp(age, P.phys[key]!.mean);
		let sd = interp(age, P.phys[key]!.sd);
		if (V3_CFG.yPhysBoost?.[key] && age >= 23 && age <= 27) {
			const w = V3_CFG.yPhysWeights ? interpArr(age, [22, 23, 24, 25, 26, 27, 28], V3_CFG.yPhysWeights) : 0;
			m += V3_CFG.yPhysBoost[key] * w;
		}
		if (V3_CFG.mPhysStart && age >= V3_CFG.mPhysStart && age < bStart) {
			const mpw = (age - V3_CFG.mPhysStart + 1) / Math.max(1, bStart - V3_CFG.mPhysStart);
			const mpRel = V3_CFG.mPhysRel ? (V3_CFG.mPhysRelFloor ?? 0.3) + (1 - (V3_CFG.mPhysRelFloor ?? 0.3)) * ovrRel : 1;
			if (V3_CFG.mPhysShift?.[key]) m += V3_CFG.mPhysShift[key] * mpw * mpRel * mPhysScaleV3;
		}
		if (V3_CFG.mStart && age >= V3_CFG.mStart && age < bStart) {
			const mw = (age - V3_CFG.mStart + 1) / Math.max(1, bStart - V3_CFG.mStart);
			if (!V3_CFG.mPhysStart && V3_CFG.mPhysShift?.[key]) m += V3_CFG.mPhysShift[key] * mw;
			if (V3_CFG.mPhysSdMult) sd *= 1 + (V3_CFG.mPhysSdMult - 1) * mw;
		}
		if (age >= bStart) {
			const bw = Math.min(1, (age - bStart + 1) / (V3_CFG.bRamp ?? 2));
			if (V3_CFG.bPhysShift?.[key]) m += V3_CFG.bPhysShift[key] * bw;
			if (V3_CFG.bPhysRamp?.[key] && age >= 33) m -= V3_CFG.bPhysRamp[key] * Math.min(V3_CFG.bRampCap ?? 6, age - 32);
			if (V3_CFG.bPhysSdMult) sd *= 1 + (V3_CFG.bPhysSdMult - 1) * bw;
		}
		if (age >= 38 && V3_CFG.aPhysSlope?.[key]) {
			const k38 = Math.min(V3_CFG.aPhysCap ?? 10, age - 37);
			m -= V3_CFG.aPhysSlope[key] * k38;
			if (V3_CFG.aPhysSdMult) sd *= V3_CFG.aPhysSdMult;
		}
		m *= 1 + (m > 0 ? 1 : -1) * ce;
		const pc = age >= bStart ? (V3_CFG.bPhysCorr ?? 0) : 0;
		let z = clip3(random.realGauss(0, 1));
		if (pc > 0) z = pc * zPhysComm + Math.sqrt(1 - pc * pc) * z;
		ratings[key] = limitRating(Math.floor(ratings[key] + m + sd * z + Math.random()));
	}`,
	);
	s = s.replace(
		"const eta = interp(age, P.eta);",
		`let eta = interp(age, P.eta);
	if (V3_CFG.yEtaBoost && age >= 23 && age <= 27) {
		eta += V3_CFG.yEtaBoost * interpArr(age, [22, 23, 25, 26, 27, 28], V3_CFG.yEtaWeights ?? [0, 0.7, 1, 0.9, 0.4, 0]);
	}`,
	);
	s = s.replace(
		"const d = clip3(random.realGauss(0, 1));",
		`let d = clip3(random.realGauss(0, 1));
	if (age >= bStart && (V3_CFG.bPhysDCorr ?? 0) > 0) {
		d = -V3_CFG.bPhysDCorr * zPhysComm + Math.sqrt(1 - V3_CFG.bPhysDCorr * V3_CFG.bPhysDCorr) * d;
	}`,
	);
	s = s.replace(
		"P.iq_hi ?? 9,",
		"age >= 23 ? (V3_CFG.iqHi ?? P.iq_hi ?? 9) : (P.iq_hi ?? 9),",
	);
	s = s.replace(
		"const lam = P.spec_learn ? interp(age, P.spec_learn) : 0;",
		`const iqMultV3 = age >= 38 && V3_CFG.aLearn38Mult ? V3_CFG.aLearn38Mult : 1;
	const lam = (P.spec_learn ? interp(age, P.spec_learn) : 0) * iqMultV3;`,
	);
	s = s.replace(
		"const iqShift = P.iq_learn ? interp(age, P.iq_learn) * iqTerm : 0;",
		"const iqShift = (P.iq_learn ? interp(age, P.iq_learn) * iqTerm : 0) * (age >= 38 && V3_CFG.aLearn38Mult ? V3_CFG.aLearn38Mult : 1);",
	);
	const tLPreV3 =
		"interp(age, P.a[key]!) +\n\t\t\t\t\tsh +\n\t\t\t\t\t(P.found_steady ? 0 : shF) +\n\t\t\t\t\tinterp(age, P.sigma[key]!) * e,";
	if (!s.includes(tLPreV3)) throw new Error("V3 L pre target not found");
	s = s.replace(
		tLPreV3,
		`(() => {
						const isIq = key === "oiq" || key === "diq";
						let aVal = interp(age, P.a[key]!);
						let sigVal = interp(age, P.sigma[key]!);
						if (V3_CFG.yIqBoost && isIq && age >= 23 && age <= 27) {
							aVal += V3_CFG.yIqBoost * interpArr(age, [22, 23, 24, 26, 27, 28], V3_CFG.yIqWeights ?? [0, 0.8, 1.0, 0.8, 0.3, 0]);
						}
						if (V3_CFG.ySkillA && !isIq && age >= 23 && age <= 28) {
							aVal += V3_CFG.ySkillA * interpArr(age, [22, 23, 25, 27, 28, 29], [0, 0.6, 1.0, 0.8, 0.3, 0]);
						}
						if (V3_CFG.ySigMult && age >= 23 && age <= 29) {
							const sw = interpArr(age, [22, 24, 26, 28, 29, 30], V3_CFG.ySigWeights ?? [0, 0.8, 1.0, 0.9, 0.5, 0]);
							const kSig = 1 + (V3_CFG.ySigMult - 1) * sw;
							sigVal *= kSig;
							if (V3_CFG.rectScaleFrac && aVal < 0) aVal *= 1 + V3_CFG.rectScaleFrac * (kSig - 1);
						}
						if (age >= 38 && V3_CFG.aLearn38Mult) {
							aVal *= V3_CFG.aLearn38Mult;
							sigVal *= V3_CFG.aLearn38Mult;
						}
						return aVal + sh + (P.found_steady ? 0 : shF) + sigVal * e;
					})(),`,
	);
	s = s.replace(
		"const cap =\n\t\t\t\tinterp(age, P.lcap) *\n\t\t\t\t(key === \"oiq\" || key === \"diq\" ? (P.iq_cap_scale ?? 1.2) : 1);",
		`let cap =
				interp(age, P.lcap) *
				(key === "oiq" || key === "diq" ? (P.iq_cap_scale ?? 1.2) : 1);
			if (V3_CFG.yLcapMult && age >= (V3_CFG.yLcapStart ?? 24) && age <= 27) {
				cap *= V3_CFG.yLcapMult;
			}`,
	);
	const tRV3 =
		"let R =\n\t\t\tMath.max(0, interp(age, P.rho[key]!) + interp(age, P.tau[key]!) * v) *\n\t\t\t(1 - ce);";
	if (!s.includes(tRV3)) throw new Error("V3 R target not found");
	s = s.replace(
		tRV3,
		`const isIqR = key === "oiq" || key === "diq";
		let rhoVal = interp(age, P.rho[key]!);
		let tauVal = interp(age, P.tau[key]!);
		if (V3_CFG.mStart && age >= V3_CFG.mStart && age < bStart) {
			const mw = interpArr(age, [V3_CFG.mStart - 1, V3_CFG.mStart + 1, 27, 29, bStart], [0, 0.5, 1.0, 1.0, 1.0]);
			if (V3_CFG.mRhoFloor !== undefined && key !== "tp") {
				const fl = isIqR ? (V3_CFG.mIqRhoFloor ?? V3_CFG.mRhoFloor) : V3_CFG.mRhoFloor;
				if (rhoVal < fl) rhoVal += mw * (fl - rhoVal) * (V3_CFG.reliefFloor ? ovrRel : 1) * mScaleV3;
			}
			if (V3_CFG.mRhoShift && (!V3_CFG.mTpExempt || key !== "tp")) {
				const shR = typeof V3_CFG.mRhoShift === "object" ? (V3_CFG.mRhoShift[key] ?? 0) : V3_CFG.mRhoShift;
				rhoVal += shR * mw * ovrRel * mScaleV3;
			}
			if (V3_CFG.mTauMult) {
				const tRel = V3_CFG.mTauRel ? (V3_CFG.mTauRelFloor ?? 0.2) + (1 - (V3_CFG.mTauRelFloor ?? 0.2)) * ovrRel : 1;
				tauVal *= 1 + (V3_CFG.mTauMult - 1) * mw * tRel;
			}
		}
		if (age >= bStart) {
			const bw = Math.min(1, (age - bStart + 1) / (V3_CFG.bRamp ?? 2));
			if (V3_CFG.bRhoFloor !== undefined && !(V3_CFG.tpExempt && key === "tp")) {
				const fl = typeof V3_CFG.bRhoFloor === "object" ? (V3_CFG.bRhoFloor[key] ?? 0) : V3_CFG.bRhoFloor;
				if (rhoVal < fl) rhoVal = fl;
			}
			if (V3_CFG.bRhoShift && !(V3_CFG.tpExempt && key === "tp")) {
				const shR = typeof V3_CFG.bRhoShift === "object" ? (V3_CFG.bRhoShift[key] ?? 0) : V3_CFG.bRhoShift;
				rhoVal += shR * bw;
			}
			if (V3_CFG.bTauMult && !(V3_CFG.tpExempt && key === "tp")) {
				tauVal *= 1 + (V3_CFG.bTauMult - 1) * bw;
			}
		}
		if (age >= 38 && V3_CFG.aRhoSlope?.[key]) {
			const k38 = Math.min(V3_CFG.aRhoCap ?? 8, age - 37);
			if (V3_CFG.aRhoFloor38 !== undefined && rhoVal < V3_CFG.aRhoFloor38 && !(V3_CFG.tpExempt && key === "tp")) {
				rhoVal = V3_CFG.aRhoFloor38;
			}
			rhoVal += k38 * V3_CFG.aRhoSlope[key];
			if (V3_CFG.aTauMult38) tauVal *= V3_CFG.aTauMult38;
		}
		let R = Math.max(0, rhoVal + tauVal * v) * (1 - ce);
		if (age >= bStart && V3_CFG.bPhysLink?.[key]) {
			const dpAvg = (ratings.spd - before.spd! + ratings.jmp - before.jmp! + ratings.endu - before.endu!) / 3;
			R += V3_CFG.bPhysLink[key] * Math.max(0, -dpAvg);
		}`,
	);
	writeFileSync(px9rPath, s);
	console.log(`Applied candidate patch: ${arm}`);
	process.exit(0);
}

const tLoop =
	"for (const key of PHYS_KEYS) {\n\t\tlet m = interp(age, P.phys[key]!.mean);\n\t\tm *= 1 + (m > 0 ? 1 : -1) * ce;\n\t\tconst x =\n\t\t\tratings[key] +\n\t\t\tm +\n\t\t\tinterp(age, P.phys[key]!.sd) * clip3(random.realGauss(0, 1));\n\t\tratings[key] = limitRating(Math.floor(x + Math.random()));\n\t}";
if (!s.includes(tLoop)) throw new Error("PHYS_KEYS loop target not found");

const rLoop = `const CAND_CFG = ${cfgLiteral} as const;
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
	}`;
s = s.replace(tLoop, rLoop);

const tD = "const d = clip3(random.realGauss(0, 1));";
if (!s.includes(tD)) throw new Error("d target not found");
const rD = `let d = clip3(random.realGauss(0, 1));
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
	}`;
s = s.replace(tD, rD);

const tLPre =
	"interp(age, P.a[key]!) +\n\t\t\t\t\tsh +\n\t\t\t\t\t(P.found_steady ? 0 : shF) +\n\t\t\t\t\tinterp(age, P.sigma[key]!) * e,";
if (!s.includes(tLPre)) throw new Error("L pre-tanh target not found");
const rLPre = `(interp(age, P.a[key]!) + (inC ? CAND_CFG.cAShift : 0)) +
					sh +
					(P.found_steady ? 0 : shF) +
					(interp(age, P.sigma[key]!) * (inC ? CAND_CFG.cSigmaMult : 1)) * e,`;
s = s.replace(tLPre, rLPre);

const tL = "L = cap * Math.tanh(L / cap);";
if (!s.includes(tL)) throw new Error("L target not found");
const rL = `L = cap * Math.tanh(L / cap);
		if (inA && CAND_CFG.aLearn38Mult !== 1) {
			L *= CAND_CFG.aLearn38Mult;
		}`;
s = s.replace(tL, rL);

const tR =
	"let R =\n\t\t\tMath.max(0, interp(age, P.rho[key]!) + interp(age, P.tau[key]!) * v) *\n\t\t\t(1 - ce);";
if (!s.includes(tR)) throw new Error("R target not found");
const rR = `let rhoVal = interp(age, P.rho[key]!);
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
		}`;
s = s.replace(tR, rR);

writeFileSync(px9rPath, s);
console.log(`Applied candidate patch: ${arm}`);
