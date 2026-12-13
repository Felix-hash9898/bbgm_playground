import { readFileSync, writeFileSync } from "node:fs";

const arm = process.argv[2];
if (!arm) throw new Error("Usage: patch_probe.mjs <ARM>");

const devSeasonPath = "src/worker/core/player/developSeason.ts";
const px9rPath = "src/worker/core/player/developSeasonPX9r.basketball.ts";
const retirePath = "src/worker/core/player/shouldRetire.ts";

if (arm === "PX9r_MAIN") {
	console.log("PX9r_MAIN: no changes applied");
	process.exit(0);
}

if (arm === "OLD_MAIN") {
	let s = readFileSync(devSeasonPath, "utf8");
	const target = "(preDraft ? developSeasonBasketball : developSeasonPX9r)";
	if (!s.includes(target)) throw new Error("Target not found in developSeason.ts");
	s = s.replace(target, "developSeasonBasketball");
	writeFileSync(devSeasonPath, s);
	console.log("Applied OLD_MAIN");
} else if (arm === "PROBE_25_29_OLD") {
	let s = readFileSync(devSeasonPath, "utf8");
	const target = "(preDraft ? developSeasonBasketball : developSeasonPX9r)";
	if (!s.includes(target)) throw new Error("Target not found in developSeason.ts");
	s = s.replace(
		target,
		"((preDraft || (age >= 25 && age <= 29)) ? developSeasonBasketball : developSeasonPX9r)",
	);
	writeFileSync(devSeasonPath, s);
	console.log("Applied PROBE_25_29_OLD");
} else if (arm === "PROBE_38_ACCEL") {
	let s = readFileSync(px9rPath, "utf8");
	const t1 = "m *= 1 + (m > 0 ? 1 : -1) * ce;";
	const r1 = `if (age >= 38) {
			const k38 = age - 37;
			m -= key === "stre" ? 0.6 * Math.min(4, k38) : key === "endu" ? 1.0 * Math.min(5, k38) : 1.2 * Math.min(6, k38);
		}
		m *= 1 + (m > 0 ? 1 : -1) * ce;`;
	if (!s.includes(t1)) throw new Error("t1 not found in PX9r");
	s = s.replace(t1, r1);

	const t2 = "let R =\n\t\t\tMath.max(0, interp(age, P.rho[key]!) + interp(age, P.tau[key]!) * v) *\n\t\t\t(1 - ce);";
	const r2 = `let rhoVal = interp(age, P.rho[key]!);
		let tauVal = interp(age, P.tau[key]!);
		if (age >= 38) {
			const k38 = Math.min(5, age - 37);
			rhoVal += 0.35 * k38;
			tauVal *= 1.4;
		}
		let R = Math.max(0, rhoVal + tauVal * v) * (1 - ce);`;
	if (!s.includes(t2)) throw new Error("t2 not found in PX9r");
	s = s.replace(t2, r2);
	writeFileSync(px9rPath, s);
	console.log("Applied PROBE_38_ACCEL");
} else if (arm === "PROBE_RETIRE_38") {
	let s = readFileSync(retirePath, "utf8");
	const t1 = "const odds = Math.exp(logit);";
	const r1 = `const adjLogit = age >= 37 ? logit + 0.85 * (age - 36) : logit;
			const odds = Math.exp(adjLogit);`;
	if (!s.includes(t1)) throw new Error("t1 not found in shouldRetire.ts");
	s = s.replace(t1, r1);
	writeFileSync(retirePath, s);
	console.log("Applied PROBE_RETIRE_38");
} else if (arm === "PROBE_CLIFF_30P") {
	let s = readFileSync(px9rPath, "utf8");
	const t1 = "for (const key of PHYS_KEYS) {";
	const r1 = `const isCliff30 = age >= 30 && Math.random() < 0.08;
	const cliffPhys = age >= 30 ? (isCliff30 ? -3.5 : 0.3043) : 0;
	const cliffSkill = age >= 30 ? (isCliff30 ? -3.0 : 0.2609) : 0;
	for (const key of PHYS_KEYS) {`;
	if (!s.includes(t1)) throw new Error("t1 not found in PX9r");
	s = s.replace(t1, r1);

	const t2 = "const x =\n\t\t\tratings[key] +\n\t\t\tm +\n\t\t\tinterp(age, P.phys[key]!.sd) * clip3(random.realGauss(0, 1));";
	const r2 = `const x =
			ratings[key] +
			m +
			cliffPhys +
			interp(age, P.phys[key]!.sd) * clip3(random.realGauss(0, 1));`;
	if (!s.includes(t2)) throw new Error("t2 not found in PX9r");
	s = s.replace(t2, r2);

	const t3 = "ratings[key] = limitRating(\n\t\t\tMath.floor(ratings[key] + L - R + Math.random()),\n\t\t);";
	const r3 = "ratings[key] = limitRating(Math.floor(ratings[key] + L - R + cliffSkill + Math.random()));";
	if (!s.includes(t3)) throw new Error("t3 not found in PX9r");
	s = s.replace(t3, r3);
	writeFileSync(px9rPath, s);
	console.log("Applied PROBE_CLIFF_30P");
} else {
	throw new Error(`Unknown arm: ${arm}`);
}
