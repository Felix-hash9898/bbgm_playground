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
};

if (!(arm in ARMS)) throw new Error(`Unknown candidate arm: ${arm}`);
const cfg = ARMS[arm];

let s = readFileSync(px9rPath, "utf8");
const cfgLiteral = JSON.stringify(cfg, null, "\t");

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
