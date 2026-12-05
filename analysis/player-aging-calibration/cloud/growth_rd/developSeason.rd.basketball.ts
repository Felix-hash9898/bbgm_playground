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
// Optional blocks (later arms; absent for S1-S7, whose path below is unchanged):
//  young: {develop age: 14-vector} extra mean shift, also accumulated on the ratings row (rdCum) so the prospect
//         entry calibration can re-time it (calibrateProspects.rd.basketball.ts);
//  tc:    two-component growth. The row keeps a float latent (rdLat) and the shown values it last wrote (rdShown).
//         latent += m + young + sqrt(1 - f) L z + coaching; shown = floor(latent + sqrt(f / 2) L z'), z' fresh each
//         season (a one-season transient). Changes made elsewhere (injuries, entry calibration) are absorbed into the
//         latent. On the first call the latent is the shown rating (+.5 for the floor); no start transient.
//         Optional fp: {develop age: transient fraction} for the four physical ratings (stre spd jmp endu) in place of f.
//         Optional fv: {develop age: 14-vector of transient fractions}, one per rating; overrides f and fp.
type TC = {
	f: Record<string, number>;
	m: Record<string, number[]>;
	fp?: Record<string, number>;
	fv?: Record<string, number[]>;
};
const PHYSICAL = new Set<string>(["stre", "spd", "jmp", "endu"]);
const tc = (spec as { tc?: TC }).tc;
const young = (spec as { young?: Record<string, number[]> }).young;
type RDRow = PlayerRatings & { rdLat?: number[]; rdShown?: number[]; rdCum?: number[] };
const lower = (L: number[][], z: number[], i: number) => {
	let t = 0;
	for (let j = 0; j <= i; j++) {
		t += L[i]![j]! * z[j]!;
	}
	return t;
};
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
	const r = ratings as RDRow;
	const ys = young?.[String(a)];
	if (ys) {
		const cum = r.rdCum && r.rdCum.length === KEYS.length ? r.rdCum : KEYS.map(() => 0);
		r.rdCum = cum.map((c, i) => c + ys[i]!);
	}
	if (tc) {
		let lat = r.rdLat;
		if (!lat || lat.length !== KEYS.length || !r.rdShown || r.rdShown.length !== KEYS.length) {
			// the given ratings are taken as they are: no transient in them, so no first-season regression
			lat = KEYS.map((key) => ratings[key] + 0.5);
		} else {
			const shownBefore = r.rdShown;
			lat = lat.map((x, i) => x + ratings[KEYS[i]!] - shownBefore[i]!);
		}
		const zt = KEYS.map(() => clip3(realGauss(0, 1)));
		const fa = tc.f[String(a)]!;
		const fpa = tc.fp?.[String(a)];
		const fva = tc.fv?.[String(a)];
		const m = tc.m[String(a)]!;
		const nextLat: number[] = [];
		const shown: number[] = [];
		KEYS.forEach((key, i) => {
			const fi = fva ? fva[i]! : fpa !== undefined && PHYSICAL.has(key) ? fpa : fa;
			const sp = Math.sqrt(1 - fi);
			const st = Math.sqrt(fi / 2);
			let x =
				lat![i]! +
				m[i]! +
				(ys ? ys[i]! : 0) +
				sp * lower(row.L, z, i) +
				coach * uniform(0.4, 1.4);
			x = x > 105 ? 105 : x < -5 ? -5 : x;
			nextLat.push(x);
			ratings[key] = limitRating(x + st * lower(row.L, zt, i));
			shown.push(ratings[key]);
		});
		r.rdLat = nextLat;
		r.rdShown = shown;
		return;
	}
	KEYS.forEach((key, i) => {
		const Li = row.L[i]!;
		let d = row.mu[i]!;
		for (let j = 0; j <= i; j++) {
			d += Li[j]! * z[j]!;
		}
		d += coach * uniform(0.4, 1.4);
		if (ys) {
			d += ys[i]!;
		}
		ratings[key] = limitRating(ratings[key] + d);
	});
};

export default developSeason;
