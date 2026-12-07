export const ratingKeys = [
	"hgt", "stre", "spd", "jmp", "endu", "ins", "dnk", "ft", "fg", "tp",
	"oiq", "diq", "drb", "pss", "reb",
] as const;

export type RatingKey = (typeof ratingKeys)[number];
export type GrowthRatings = Record<RatingKey, number>;
type Skill = Exclude<RatingKey, "hgt">;
type Family = "body" | "movement" | "touch" | "creation" | "positioning";
type Curve = readonly [rate: number, midpoint: number, width: number];
type SkillSpec = {
	family: Family;
	learning: Curve;
	decline: Curve;
	variation: number;
};

// Curves give annual rates at rating 50 for a player with average learning and
// retention. Widths control the gradual change; personal timing shifts them.
const skills: Record<Skill, SkillSpec> = {
	stre: { family: "body", learning: [3.25, 23, 2.4], decline: [1.45, 35, 2.8], variation: 0.58 },
	spd: { family: "movement", learning: [0.86, 21, 2.2], decline: [2.35, 32, 2.5], variation: 0.55 },
	jmp: { family: "movement", learning: [1.02, 21, 2.1], decline: [2.05, 31.5, 2.4], variation: 0.61 },
	endu: { family: "body", learning: [3.15, 23, 2.1], decline: [2.20, 33.5, 2.7], variation: 0.75 },
	ins: { family: "creation", learning: [1.85, 23, 2.6], decline: [0.65, 36, 2.9], variation: 0.91 },
	dnk: { family: "movement", learning: [1.25, 22, 2.5], decline: [0.80, 33, 2.9], variation: 0.84 },
	ft: { family: "touch", learning: [0.82, 24, 2.6], decline: [0.52, 35, 2.9], variation: 1.13 },
	fg: { family: "touch", learning: [1.38, 23.5, 2.6], decline: [0.67, 35, 2.8], variation: 0.97 },
	tp: { family: "touch", learning: [1.64, 23.5, 2.8], decline: [0.58, 36, 2.9], variation: 0.98 },
	oiq: { family: "creation", learning: [2.75, 24.1, 2.6], decline: [0.64, 36, 3.1], variation: 0.77 },
	diq: { family: "positioning", learning: [2.12, 24.0, 2.6], decline: [0.68, 36, 3.0], variation: 0.71 },
	drb: { family: "creation", learning: [1.72, 22.5, 2.3], decline: [0.61, 34.5, 2.7], variation: 0.85 },
	pss: { family: "creation", learning: [1.91, 24, 2.5], decline: [0.56, 37, 3.0], variation: 0.77 },
	reb: { family: "positioning", learning: [1.28, 22.5, 2.6], decline: [0.66, 35, 2.7], variation: 0.70 },
};

const familyIndex: Record<Family, number> = {
	body: 1, movement: 2, touch: 3, creation: 4, positioning: 5,
};

const programs = {
	spacing: { tp: 1, fg: 0.26, ft: 0.16, oiq: 0.13 },
	shotmaking: { fg: 1, drb: 0.29, tp: 0.23, ft: 0.15 },
	freeThrows: { ft: 1, fg: 0.19, tp: 0.11 },
	playmaking: { drb: 0.81, pss: 0.76, oiq: 0.56 },
	finishing: { ins: 0.85, dnk: 0.68, stre: 0.26 },
	defense: { diq: 0.87, reb: 0.47, oiq: 0.12 },
} satisfies Record<string, Partial<Record<Skill, number>>>;
type ProgramName = keyof typeof programs;

type Program = {
	name: ProgramName;
	startAge: number;
	duration: number;
	points: number;
};

export type GrowthState = {
	seed: number;
	earlyProgram?: Program;
	// The possibility and timing are stable. The skill is chosen when training
	// begins, using the player's then-current basketball tools.
	lateProgramStart?: number;
	lateProgram?: Program;
	heightGrowthAge?: number;
	heightGrowthPoints: number;
	fraction: Partial<Record<Skill, number>>;
};

const clamp = (n: number, low: number, high: number) => Math.max(low, Math.min(high, n));
const sigmoid = (x: number) => 1 / (1 + Math.exp(-x));

function uniform(seed: number, channel: number) {
	let x = (seed + Math.imul(channel, 0x9e3779b9)) >>> 0;
	x = Math.imul(x ^ (x >>> 16), 0x21f0aaad);
	x = Math.imul(x ^ (x >>> 15), 0x735a2d97);
	return ((x ^ (x >>> 15)) >>> 0) / 0x100000000;
}

// The centered sum of two uniform draws has unit variance and bounded tails.
function deviation(seed: number, channel: number) {
	return Math.sqrt(6) * (uniform(seed, 2 * channel) + uniform(seed, 2 * channel + 1) - 1);
}

function pickProgram(r: GrowthRatings, seed: number, late: boolean): ProgramName {
	const length = (r.hgt - 50) / 30;
	const shootingBase = (r.ft - 48) / 45;
	const handleBase = (r.drb + r.pss - 96) / 75;
	const weights: Record<ProgramName, number> = {
		spacing: Math.max(0.20, (late ? 1.75 : 1.05) + shootingBase - 0.35 * length),
		shotmaking: Math.max(0.20, 0.92 + 0.52 * shootingBase - 0.37 * length),
		freeThrows: clamp(1.22 - r.ft / 95, 0.25, 1.18),
		playmaking: Math.max(0.19, 1.0 + 0.57 * handleBase - 0.21 * length),
		finishing: Math.max(0.16, (late ? 0.53 : 1.18) + 0.76 * length),
		defense: 1.07 + 0.17 * Math.abs(length),
	};
	const names = Object.keys(weights) as ProgramName[];
	let draw = uniform(seed, late ? 77 : 23) * names.reduce((sum, name) => sum + weights[name], 0);
	for (const name of names) {
		draw -= weights[name];
		if (draw < 0) {
			return name;
		}
	}
	return "defense";
}

export function createGrowthState(ratings: GrowthRatings, seed: number): GrowthState {
	const earlyProgram = uniform(seed, 21) < 0.57 ? {
		name: pickProgram(ratings, seed, false),
		startAge: 18.2 + 9.5 * uniform(seed, 22) ** 1.65,
		duration: 2.3 + 1.5 * uniform(seed, 24),
		points: 8 + 9 * uniform(seed, 25),
	} : undefined;
	const lateProgramStart = uniform(seed, 71) < 0.20 ? 27.5 + 9.5 * uniform(seed, 72) ** 1.45 : undefined;
	const grows = uniform(seed, 10) < 0.027;
	const heightDraw = uniform(seed, 12);
	return {
		seed, earlyProgram, lateProgramStart,
		heightGrowthAge: grows ? (uniform(seed, 11) < 0.76 ? 19 : 20) : undefined,
		heightGrowthPoints: heightDraw < 0.01 ? 7 : heightDraw < 0.10 ? 3 : 1,
		fraction: {},
	};
}

function progress(program: Program, age: number) {
	const phase = clamp((age - program.startAge) / program.duration, 0, 1);
	return phase * phase * (3 - 2 * phase);
}

function programGain(program: Program | undefined, key: Skill, age: number) {
	if (!program) {
		return 0;
	}
	const practice: Partial<Record<Skill, number>> = programs[program.name];
	return program.points * (practice[key] ?? 0) * (progress(program, age) - progress(program, age - 1));
}

function seasonLevel(seed: number, age: number, family: number, skill: number) {
	const year = 30_000 + 100 * age;
	return 0.46 * deviation(seed, year + family) + 0.81 * deviation(seed, year + 20 + skill);
}

export function developRatings(
	ratings: GrowthRatings,
	age: number,
	state: GrowthState,
	coachingEffect = 0,
): { ratings: GrowthRatings; state: GrowthState } {
	const { seed, earlyProgram, lateProgramStart } = state;
	let lateProgram = state.lateProgram;
	if (!lateProgram && lateProgramStart !== undefined && age > lateProgramStart && age < lateProgramStart + 3.9) {
		lateProgram = {
			name: pickProgram(ratings, seed, true),
			startAge: lateProgramStart,
			duration: 2.8 + 1.1 * uniform(seed, 73),
			points: 10.5 + 10.5 * uniform(seed, 74),
		};
	}
	const result = { ...ratings };
	if (state.heightGrowthAge === age) {
		result.hgt = clamp(result.hgt + state.heightGrowthPoints, 0, 100);
	}
	const fraction: Partial<Record<Skill, number>> = {};
	const teach = 1 + clamp(coachingEffect, -0.15, 0.15);
	const overallLearning = 0.14 + 1.46 * uniform(seed, 101) ** 0.71;
	const maturationAge = 1.18 * deviation(seed, 102);
	const bodyAge = 1.72 * deviation(seed, 103);
	const bodyLoss = Math.exp(0.25 * deviation(seed, 104) - 0.03125);
	const techLoss = Math.exp(0.35 * deviation(seed, 105) - 0.06125);
	const ageInYear = age - 0.5;
	const variationScale = 0.72 + 0.31 * sigmoid((23.5 - ageInYear) / 2.5);
	for (let i = 1; i < ratingKeys.length; i += 1) {
		const key = ratingKeys[i] as Skill;
		const spec = skills[key];
		const family = familyIndex[spec.family];
		const native = ratings[key];
		const physical = spec.family === "movement" || spec.family === "body";
		const aptitude = overallLearning * Math.exp(0.25 * deviation(seed, 140 + family) +
			0.24 * deviation(seed, 150 + i) - 0.06);
		const [learnRate, learnAge, learnWidth] = spec.learning;
		const [declineRate, declineAge, declineWidth] = spec.decline;
		const headroom = Math.min(1.38, ((100 - native) / 50) ** 0.65);
		const learning = learnRate * sigmoid((learnAge + maturationAge - ageInYear) / learnWidth) * aptitude;
		const agingAge = physical ? bodyAge : deviation(seed, 170 + family);
		const aging = declineRate * (physical ? bodyLoss : techLoss) * Math.sqrt(native / 50) *
			sigmoid((ageInYear - declineAge - agingAge) / declineWidth);
		const project = programGain(earlyProgram, key, age) + programGain(lateProgram, key, age);
		const fluctuation = spec.variation * variationScale *
			(seasonLevel(seed, age, family, i) - seasonLevel(seed, age - 1, family, i));
		const full = clamp(native + (state.fraction[key] ?? 0) + (learning + project) * headroom * teach -
			aging + fluctuation, 0, 100);
		result[key] = Math.round(full);
		fraction[key] = full - result[key];
	}
	return { ratings: result, state: { ...state, lateProgram, fraction } };
}
