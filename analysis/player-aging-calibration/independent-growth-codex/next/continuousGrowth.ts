export const ratingKeys = [
	"hgt", "stre", "spd", "jmp", "endu", "ins", "dnk", "ft", "fg", "tp",
	"oiq", "diq", "drb", "pss", "reb",
] as const;

type Skill = Exclude<(typeof ratingKeys)[number], "hgt">;
export type GrowthRatings = Record<(typeof ratingKeys)[number], number>;
type FractionalSkills = Partial<Record<Skill, number>>;
type Loadings = readonly [movement: number, reads: number, touch: number, range: number, creation: number, contact: number];
type LifeCurve = readonly [rate: number, midpoint: number, width: number];
type SkillSpec = {
	learning: LifeCurve;
	aging: LifeCurve;
	innovation: readonly [young: number, mature: number];
	levelNoise: number;
	affinity: Loadings;
};

// Affinities describe overlap in the actions behind a skill. How much each
// action is shared changes with the athlete, age and previously realized work.
const specs: Record<Skill, SkillSpec> = {
	stre: { learning: [2.9, 22.6, 2.25], aging: [1.45, 35.6, 2.9], innovation: [1.05, 0.32], levelNoise: 0.46, affinity: [.62, 0, 0, 0, 0, .53] },
	spd: { learning: [0.95, 21.1, 2], aging: [2.65, 31.4, 2.65], innovation: [0.61, 0.40], levelNoise: 0.43, affinity: [.82, .04, 0, 0, 0, -.09] },
	jmp: { learning: [1.18, 21.2, 2.1], aging: [2.60, 31.0, 2.7], innovation: [0.67, 0.44], levelNoise: 0.49, affinity: [.84, 0, 0, 0, 0, .12] },
	endu: { learning: [4.15, 22.8, 2.15], aging: [2.75, 32.5, 2.85], innovation: [1.62, 0.60], levelNoise: 0.66, affinity: [.68, .09, 0, 0, 0, .20] },
	ins: { learning: [1.45, 22.3, 2.15], aging: [1.65, 32.5, 3.0], innovation: [3.85, 0.67], levelNoise: 0.72, affinity: [.07, .18, .12, -.52, .19, .78] },
	dnk: { learning: [1.45, 22.45, 2.25], aging: [2.20, 31.75, 2.65], innovation: [3.20, 0.67], levelNoise: 0.72, affinity: [.48, .07, .02, -.48, .12, .56] },
	ft: { learning: [0.82, 24.0, 2.35], aging: [0.60, 35.5, 2.8], innovation: [1.88, 1.32], levelNoise: 2.05, affinity: [0, 0, .44, .02, 0, 0] },
	fg: { learning: [1.32, 23.2, 2.2], aging: [0.88, 34.8, 2.8], innovation: [3.50, 0.76], levelNoise: 0.84, affinity: [.01, .12, .42, .26, .30, .03] },
	tp: { learning: [1.48, 23.35, 2.4], aging: [0.72, 35.45, 2.8], innovation: [3.38, 0.91], levelNoise: 0.80, affinity: [0, .08, .24, .81, .03, 0] },
	oiq: { learning: [2.96, 23.1, 2.1], aging: [0.59, 36.7, 3.2], innovation: [2.01, 0.47], levelNoise: 0.64, affinity: [0, .64, .03, .05, .40, .10] },
	diq: { learning: [2.78, 22.9, 2.2], aging: [0.70, 36, 3.0], innovation: [1.44, 0.41], levelNoise: 0.60, affinity: [.14, .68, 0, 0, -.02, .29] },
	drb: { learning: [1.53, 22.8, 2.25], aging: [0.62, 34.75, 2.7], innovation: [3.44, 0.69], levelNoise: 0.71, affinity: [.13, .22, .09, .03, .78, .04] },
	pss: { learning: [1.51, 23.2, 2.25], aging: [0.48, 36.6, 2.9], innovation: [2.64, 0.64], levelNoise: 0.70, affinity: [0, .41, .03, .01, .69, .04] },
	reb: { learning: [1.08, 22.45, 2.4], aging: [0.67, 35.6, 3], innovation: [1.40, 0.47], levelNoise: 0.59, affinity: [.19, .29, 0, -.16, -.09, .62] },
};

export type GrowthState = {
	seed: number;
	momentum: FractionalSkills;
	levelError: FractionalSkills;
	fraction: FractionalSkills;
};

export type GrowthAblation = "memoryless" | "constant-covariance" | "no-veteran-transfer";

const clamp = (n: number, low: number, high: number) => Math.max(low, Math.min(high, n));
const sigmoid = (x: number) => 1 / (1 + Math.exp(-x));

function uniform(seed: number, channel: number) {
	let x = (seed + Math.imul(channel, 0x9e3779b9)) >>> 0;
	x = Math.imul(x ^ (x >>> 16), 0x21f0aaad);
	x = Math.imul(x ^ (x >>> 15), 0x735a2d97);
	return ((x ^ (x >>> 15)) >>> 0) / 0x100000000;
}

function innovation(seed: number, channel: number) {
	return Math.sqrt(6) * (uniform(seed, 2 * channel) + uniform(seed, 2 * channel + 1) - 1);
}

export function createGrowthState(seed: number): GrowthState {
	return { seed, momentum: {}, levelError: {}, fraction: {} };
}

// The forecast conditions on already realized state. A new stream draws all
// future changes, and a forecast cannot update the actual career.
export function forkGrowthState(seed: number, observed?: GrowthState): GrowthState {
	return observed
		? { seed, momentum: { ...observed.momentum }, levelError: { ...observed.levelError }, fraction: { ...observed.fraction } }
		: createGrowthState(seed);
}

function toolContext(r: GrowthRatings, age: number, history: FractionalSkills) {
	const movement = (r.spd + r.jmp + r.endu) / 3;
	const contact = .34 * r.hgt + .25 * r.stre + .24 * r.ins + .17 * r.reb;
	const touch = .47 * r.ft + .34 * r.fg + .19 * r.tp;
	const reads = .46 * r.oiq + .31 * r.diq + .23 * r.pss;
	const creation = .40 * r.drb + .32 * r.pss + .28 * r.oiq;
	const youth = sigmoid((24.0 - age) / 1.8);
	const veteran = sigmoid((age - 29.8) / 2.4) * sigmoid((41 - age) / 2.8);
	const loadings: Loadings = [
		.77 + .38 * sigmoid((movement - 51) / 9) + .19 * youth,
		.74 + .31 * sigmoid((reads - 48) / 9) + .24 * veteran,
		.74 + .49 * sigmoid((touch - 51) / 9),
		.73 + .60 * sigmoid((touch - r.ins + 4) / 13) + .27 * veteran,
		.72 + .52 * sigmoid((creation - 51) / 9) + .11 * Math.tanh((history.drb ?? 0) / 2),
		.73 + .66 * sigmoid((contact - 52) / 9) - .14 * veteran,
	];
	return { movement, contact, touch, reads, creation, youth, veteran, loadings };
}

function professionalPractice(r: GrowthRatings, c: ReturnType<typeof toolContext>, age: number, yearsPro?: number) {
	if (yearsPro === undefined || yearsPro < 1 || yearsPro >= 5) {
		return {};
	}
	const acclimation = sigmoid((26.8 - age) / 2.4) * Math.max(0, (4.4 - yearsPro) / 3.4);
	const shortfall = (rating: number, comparableTool: number) => clamp((comparableTool - rating + 9) / 25, 0, 1);
	const playable = sigmoid((Math.max(c.creation, c.contact, c.touch) - 48) / 7.5);
	// Early practice helps turn an existing tool into a usable NBA role.
	// The offered load depends on the individual gaps and baseline tools.
	const conditioning = shortfall(r.endu, .48 * r.stre + .28 * r.spd + .24 * r.jmp);
	const offense = shortfall(r.oiq, .52 * c.creation + .48 * Math.max(c.touch, c.contact));
	const defense = shortfall(r.diq, .48 * c.contact + .31 * c.movement + .21 * c.reads);
	const support = (0.46 + 0.54 * playable) * acclimation;
	return {
		endu: support * 6.5 * conditioning,
		oiq: support * 5.6 * offense,
		diq: support * 5.7 * defense,
		pss: support * 2.0 * shortfall(r.pss, .55 * c.creation + .45 * c.reads),
		drb: support * 1.6 * shortfall(r.drb, .62 * c.creation + .38 * c.movement),
		reb: support * 1.5 * shortfall(r.reb, .54 * c.contact + .46 * c.reads),
	} satisfies FractionalSkills;
}

function veteranTransfer(r: GrowthRatings, c: ReturnType<typeof toolContext>): FractionalSkills {
	const range = c.veteran * sigmoid((c.touch - 49) / 7.7);
	const footing = c.veteran * sigmoid((c.contact - 52) / 8.0) * sigmoid((c.reads - 49) / 8.5);
	const reads = c.veteran * sigmoid((c.reads - 51) / 8.5);
	const roomForRange = sigmoid((.65 * r.ft + .35 * r.fg - r.tp + 8) / 11);
	return {
		tp: range * (0.85 + 2.25 * roomForRange),
		fg: range * 0.49,
		ins: 1.69 * footing,
		oiq: 0.70 * Math.max(reads, range, footing),
		diq: 0.76 * reads,
		pss: 0.66 * reads * sigmoid((c.creation - 49) / 9),
		reb: 0.60 * footing,
	};
}

function correlatedInnovation(
	shared: Loadings,
	loadings: Loadings,
	affinity: Loadings,
	independent: number,
) {
	let total = independent * .71;
	let variance = .71 ** 2;
	for (let i = 0; i < shared.length; i++) {
		const weighted = loadings[i]! * affinity[i]!;
		total += weighted * shared[i]!;
		variance += weighted * weighted;
	}
	return total / Math.sqrt(variance);
}

export function developRatings(
	ratings: GrowthRatings,
	age: number,
	state: GrowthState,
	coachingEffect = 0,
	yearsPro?: number,
	ablation?: GrowthAblation,
): { ratings: GrowthRatings; state: GrowthState } {
	const ageInYear = age - 0.5;
	const c = toolContext(ratings, ageInYear, ablation === "memoryless" ? {} : state.momentum);
	const pro: FractionalSkills = professionalPractice(ratings, c, ageInYear, yearsPro);
	const late = ablation === "no-veteran-transfer" ? {} : veteranTransfer(ratings, c);
	const teaching = 1 + clamp(coachingEffect, -.15, .15);
	const index = age * 112;
	const common = (channel: number) => innovation(state.seed, index + channel);
	const shared: Loadings = [common(0), common(1), common(2), common(3), common(4), common(5)];
	const covariance: Loadings = ablation === "constant-covariance" ? [1, 1, 1, 1, 1, 1] : c.loadings;
	const learned = c.youth * .25 + .55;
	const result = { ...ratings };
	const next = createGrowthState(state.seed);
	const heightOdds = age === 18 ? .032 : age === 19 ? .022 : age === 20 ? .010 : 0;
	if (heightOdds > 0 && uniform(state.seed, index + 94) < heightOdds) {
		const tail = uniform(state.seed, index + 95);
		result.hgt = clamp(ratings.hgt + (tail < .012 ? 6 : tail < .12 ? 3 : 1), 0, 100);
	}

	for (let i = 1; i < ratingKeys.length; i++) {
		const key = ratingKeys[i] as Skill;
		const spec = specs[key];
		const rating = ratings[key];
		const headroom = Math.min(1.32, ((100 - rating) / 50) ** .68);
		const [learn, learnMid, learnWidth] = spec.learning;
		const [decay, decayMid, decayWidth] = spec.aging;
		const durability = key === "spd" || key === "jmp" || key === "endu"
			? .84 + .31 * sigmoid((52 - ratings.endu) / 9)
			: 1;
		const aging = decay * durability * Math.sqrt(rating / 50) * sigmoid((ageInYear - decayMid) / decayWidth);
		const regular = learn * sigmoid((learnMid - ageInYear) / learnWidth);
		const expected = (regular + (pro[key] ?? 0) + (late[key] ?? 0)) * headroom * teaching - aging;
		const [youngRate, matureRate] = spec.innovation;
		const scale = (matureRate + (youngRate - matureRate) * c.youth) * (.83 + .17 * headroom);
		const shock = correlatedInnovation(shared, covariance, spec.affinity, innovation(state.seed, index + 12 + i));
		const memory = ablation === "memoryless" ? 0 : learned;
		const pressure = memory * (state.momentum[key] ?? 0) + scale * Math.sqrt(1 - memory ** 2) * shock;
		const drift = clamp(pressure, -7, 8);
		const noise = spec.levelNoise * innovation(state.seed, index + 40 + i);
		const techNoise = noise - (state.levelError[key] ?? 0);
		const previous = rating + (state.fraction[key] ?? 0);
		const updated = clamp(previous + expected + drift + techNoise, 0, 100);
		result[key] = Math.round(updated);
		next.fraction[key] = updated - result[key];
		next.levelError[key] = noise;
		// A clipped rating stores only the change that could be realized.
		next.momentum[key] = updated === 100 || updated === 0
			? clamp(updated - previous - expected - techNoise, Math.min(0, drift), Math.max(0, drift))
			: drift;
	}
	return { ratings: result, state: next };
}
