import { coachingEffect } from "../../../common/budgetLevels.ts";
import { realGauss, uniform } from "../../../common/random.ts";
import type {
	PlayerRatings,
	RatingKey,
} from "../../../common/types.basketball.ts";
import spec from "./growthCalibration.basketball.json";

type Key = Exclude<RatingKey, "hgt">;
type Table = { edges: number[]; vals: number[] };

const groups = Object.values(spec.groups) as Key[][];
const groupOf = Object.fromEntries(
	groups.flatMap((keys, index) => keys.map((key) => [key, index])),
) as Record<Key, number>;
const widen: Partial<Record<Key, number>> = spec.widen;
const offsets: Record<Key, Record<string, number>> = spec.off;

const KEYS: Key[] = [
	"stre",
	"spd",
	"jmp",
	"endu",
	"ins",
	"dnk",
	"ft",
	"fg",
	"tp",
	"oiq",
	"diq",
	"drb",
	"pss",
	"reb",
];
const look = (t: Table, age: number) => {
	for (let i = 0; i < t.edges.length; i++) {
		if (age <= t.edges[i]!) {
			return t.vals[i]!;
		}
	}
	return t.vals.at(-1)!;
};
const BASE: Table = {
	edges: [21, 25, 28, 31, 35, 40, 43],
	vals: [2, 1, 0, -1, -2, -3, -4, -5],
};
const PS: Table = { edges: [28, 31, 35], vals: [0, 0.5, 1.5, 2] };
const PIQ: Table = {
	edges: [21, 23, 28, 31, 35, 40],
	vals: [4, 3, 0, 1, 2, 2.5, 2],
};
const PATH: Table = {
	edges: [27, 28, 30, 32, 35, 38, 40],
	vals: [0, -0.5, -1.5, -1.5, -2.0, -2.5, -3.5, -7.0],
};
const MODS: Record<Key, Table> = {
	stre: { edges: [25, 32, 36], vals: [1, 1.5, 0.5, 0] },
	spd: PATH,
	jmp: PATH,
	endu: { edges: [31, 33, 36, 41], vals: [0, -1, -2, -4, -8] },
	dnk: { edges: [28], vals: [0, 0.5] },
	ins: PS,
	ft: PS,
	fg: PS,
	tp: PS,
	oiq: PIQ,
	diq: PIQ,
	drb: PS,
	pss: PS,
	reb: PS,
};
const LIMITS: Record<Key, [number, number] | "iq"> = {
	stre: [-8, 12],
	spd: [-12, 2],
	jmp: [-12, 2],
	endu: [-11, 19],
	dnk: [-3, 13],
	ins: [-3, 13],
	ft: [-3, 13],
	fg: [-3, 13],
	tp: [-3, 13],
	oiq: "iq",
	diq: "iq",
	drb: [-2, 5],
	pss: [-2, 5],
	reb: [-2, 5],
};
const clip3 = (z: number) => (z > 3 ? 3 : z < -3 ? -3 : z);
const bound = (x: number, lo: number, hi: number) =>
	x < lo ? lo : x > hi ? hi : x;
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
	let base = look(BASE, age) + spec.lam * sd * clip3(realGauss(0, 1));
	base *= 1 + (base > 0 ? 1 : -1) * coachingEffect(coachingLevel);
	const group = groups.map(() => spec.sg * sd * clip3(realGauss(0, 1)));
	const a = Math.max(18, Math.min(44, Math.round(age)));
	for (const key of KEYS) {
		let mod = look(MODS[key], age);
		if (key === "endu" && age <= 23) {
			mod = uniform(0, 9);
		}
		const lim = LIMITS[key];
		let [lo, hi] =
			lim === "iq" ? (age >= 24 ? [-3, 9] : [-3, 7 + 5 * (24 - age)]) : lim;
		lo -= widen[key] ?? 0;
		const idio = spec.si * sd * clip3(realGauss(0, 1));
		const off = offsets[key][String(a)] ?? 0;
		const d =
			(base + mod) * uniform(0.4, 1.4) + group[groupOf[key]]! + idio + off;
		ratings[key] = limitRating(ratings[key] + bound(d, lo, hi));
	}
};

export default developSeason;
