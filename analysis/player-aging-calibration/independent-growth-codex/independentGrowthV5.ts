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
	spd: { family: "movement", learning: [1.03, 21.5, 2.2], decline: [2.95, 30.6, 2.65], variation: 0.55 },
	jmp: { family: "movement", learning: [1.17, 21.5, 2.1], decline: [2.65, 30.3, 2.55], variation: 0.61 },
	endu: { family: "body", learning: [5.05, 23.5, 2.1], decline: [2.95, 31.0, 2.65], variation: 0.75 },
	ins: { family: "creation", learning: [1.90, 22.5, 2.25], decline: [1.80, 31.25, 2.9], variation: 0.91 },
	dnk: { family: "movement", learning: [1.60, 22.5, 2.5], decline: [2.15, 30.75, 2.7], variation: 0.84 },
	ft: { family: "touch", learning: [0.92, 24, 2.6], decline: [0.52, 35, 2.9], variation: 2.60 },
	fg: { family: "touch", learning: [1.38, 23.5, 2.3], decline: [1.02, 34.2, 2.8], variation: 0.97 },
	tp: { family: "touch", learning: [1.80, 23.5, 2.5], decline: [0.83, 34.9, 3.0], variation: 0.98 },
	oiq: { family: "creation", learning: [3.55, 23.9, 2.25], decline: [0.64, 36, 3.1], variation: 0.77 },
	diq: { family: "positioning", learning: [3.00, 23.5, 2.3], decline: [0.82, 35.4, 3.0], variation: 0.71 },
	drb: { family: "creation", learning: [1.72, 22.5, 2.3], decline: [0.61, 34.5, 2.7], variation: 0.85 },
	pss: { family: "creation", learning: [1.91, 24, 2.5], decline: [0.56, 37, 3.0], variation: 0.77 },
	reb: { family: "positioning", learning: [1.28, 22.5, 2.6], decline: [0.66, 35, 2.7], variation: 0.70 },
};

const familyIndex: Record<Family, number> = {
	body: 1, movement: 2, touch: 3, creation: 4, positioning: 5,
};

const programs = {
	spacing: { tp: 1, fg: 0.32, ft: 0.10, oiq: 0.20, drb: 0.14 },
	shotmaking: { fg: 1, drb: 0.44, ins: 0.27, tp: 0.32, ft: 0.09 },
	playmaking: { drb: 0.90, pss: 0.76, oiq: 0.59, ins: 0.25, fg: 0.21 },
	finishing: { ins: 0.92, dnk: 0.79, stre: 0.20, drb: 0.23 },
	defense: { diq: 0.87, reb: 0.47, oiq: 0.12 },
} satisfies Record<string, Partial<Record<Skill, number>>>;
type ProgramName = keyof typeof programs;

type TechniqueChange = {
	startAge: number;
	duration: number;
	points: number;
};
type Program = TechniqueChange & { name: ProgramName };
type CreationChange = TechniqueChange & { interior: number };

// Film reads and professional conditioning can improve sooner after entry.
// These gains use the athlete's professional year, not their draft position.
const entryTraining: Partial<Record<Skill, readonly [rate: number, readiness: number, range: number]>> = {
	endu: [5.9, 56, 23], oiq: [4.5, 57, 22], diq: [3.8, 55, 22],
	stre: [1.25, 61, 23], drb: [1.1, 70, 23], pss: [0.85, 60, 21],
};

const perimeterRole: Partial<Record<Skill, number>> = {
	fg: 0.95, drb: 0.96, tp: 0.50, oiq: 0.42, pss: 0.28, ins: 0.40, dnk: 0.39,
};
const interiorRole: Partial<Record<Skill, number>> = {
	ins: 0.98, dnk: 0.94, fg: 0.32, drb: 0.38, oiq: 0.30, tp: 0.23, pss: 0.17,
};

export type GrowthState = {
	seed: number;
	earlyProgram?: Program;
	// The possibility and timing are stable. The skill is chosen when training
	// begins, using the player's then-current basketball tools.
	lateProgramStart?: number;
	lateProgram?: Program;
	earlyFreeThrows?: TechniqueChange;
	lateFreeThrows?: TechniqueChange;
	creationChange?: CreationChange;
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
	const credibleNewRange = Math.max(0, shootingBase) * clamp((63 - r.tp) / 20, 0, 1);
	const weights: Record<ProgramName, number> = {
		spacing: Math.max(0.20, (late ? 1.85 + 2.9 * credibleNewRange : 1.12) + shootingBase - 0.17 * length),
		shotmaking: Math.max(0.20, 0.92 + 0.52 * shootingBase - 0.37 * length),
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
	const size = 12 + 14 * uniform(seed, 25) + (uniform(seed, 26) < 0.28 ? 14 : 0);
	const earlyProgram = uniform(seed, 21) < 0.83 ? {
		name: pickProgram(ratings, seed, false),
		startAge: 17.8 + 9.5 * uniform(seed, 22) ** 1.55,
		duration: 2.4 + size / 11 + 0.65 * uniform(seed, 24),
		points: size,
	} : undefined;
	const lateProgramStart = uniform(seed, 71) < 0.27 ? 27.2 + 9.3 * uniform(seed, 72) ** 1.45 : undefined;
	const earlyFreeThrows = uniform(seed, 81) < 0.44 ? {
		startAge: 18.2 + 8.8 * uniform(seed, 82),
		duration: 3.1 + 1.4 * uniform(seed, 83),
		points: (uniform(seed, 84) < 0.72 ? 1 : -1) * (9 + 11 * uniform(seed, 85)),
	} : undefined;
	const lateFreeThrows = uniform(seed, 88) < 0.52 ? {
		startAge: 26.3 + 12 * uniform(seed, 89),
		duration: 3.0 + 1.6 * uniform(seed, 90),
		points: (uniform(seed, 91) < 0.50 ? 1 : -1) * (9 + 9 * uniform(seed, 92)),
	} : undefined;
	const grows = uniform(seed, 10) < 0.027;
	const heightDraw = uniform(seed, 12);
	const creationDraw = uniform(seed, 96);
	const points = creationDraw < 0.33 ? 33 + 21 * uniform(seed, 97) : -(19 + 17 * uniform(seed, 97));
	const creationChange = creationDraw < 0.60 ? {
		startAge: 19.1 + 5.5 * uniform(seed, 98),
		duration: 3.85 + 1.20 * uniform(seed, 99),
		points,
		interior: clamp((ratings.hgt - 38) / 42, 0, 1),
	} : undefined;
	return {
		seed, earlyProgram, lateProgramStart, earlyFreeThrows, lateFreeThrows, creationChange,
		heightGrowthAge: grows ? (uniform(seed, 11) < 0.76 ? 19 : 20) : undefined,
		heightGrowthPoints: heightDraw < 0.01 ? 7 : heightDraw < 0.10 ? 3 : 1,
		fraction: {},
	};
}

function progress(program: TechniqueChange, age: number) {
	const phase = clamp((age - program.startAge) / program.duration, 0, 1);
	return phase * phase * (3 - 2 * phase);
}

function techniqueChange(program: TechniqueChange | undefined, age: number) {
	return program ? program.points * (progress(program, age) - progress(program, age - 1)) : 0;
}

function programGain(program: Program | undefined, key: Skill, age: number) {
	if (!program) {
		return 0;
	}
	const practice: Partial<Record<Skill, number>> = programs[program.name];
	return (practice[key] ?? 0) * techniqueChange(program, age);
}

function creationGain(change: CreationChange | undefined, key: Skill, annualChange: number) {
	if (!change) {
		return 0;
	}
	return annualChange * ((1 - change.interior) * (perimeterRole[key] ?? 0) +
		change.interior * (interiorRole[key] ?? 0));
}

function seasonLevel(seed: number, age: number, family: number, skill: number) {
	const year = 30_000 + 100 * age;
	return 0.46 * deviation(seed, year + family) + 0.81 * deviation(seed, year + 20 + skill);
}

function chooseLateProgram(ratings: GrowthRatings, seed: number, startAge: number): Program {
	// Existing touch can carry over to a longer shot, particularly for a scorer
	// who has little range yet. Most veterans keep their existing role.
	const touch = 0.65 * ratings.ft + 0.35 * ratings.fg;
	const touchBase = clamp((touch - 47) / 20, 0, 1);
	const roomForRange = clamp((49 - ratings.tp) / 17, 0, 1);
	if (uniform(seed, 78) < 0.77 * touchBase * roomForRange) {
		const points = 24 + 8 * uniform(seed, 74);
		return {
			name: "spacing", startAge,
			duration: 1.5 * points / 7.15 + 0.65 * uniform(seed, 73),
			points,
		};
	}
	return {
		name: pickProgram(ratings, seed, true), startAge,
		duration: 3.4 + 1.5 * uniform(seed, 73),
		points: 14 + 13 * uniform(seed, 74),
	};
}

function veteranPractice(ratings: GrowthRatings, ageInYear: number): Partial<Record<Skill, number>> {
	const availableYears = sigmoid((ageInYear - 30.1) / 1.65) * sigmoid((39 - ageInYear) / 2.1);
	// Established scoring tools support a narrower job as athleticism falls.
	const postFootwork = 0.45 * ratings.ins + 0.30 * ratings.oiq + 0.25 * ratings.stre;
	const repeatableShot = 0.55 * ratings.tp + 0.28 * ratings.ft + 0.17 * ratings.oiq;
	const postPractice = availableYears * clamp((postFootwork - 47) / 22, 0, 1);
	const shotPractice = availableYears * clamp((repeatableShot - 48) / 20, 0, 1);
	return {
		ins: 2.30 * postPractice,
		fg: 0.70 * shotPractice,
		tp: 1.65 * shotPractice,
		oiq: 0.32 * Math.max(postPractice, shotPractice),
	};
}

export function developRatings(
	ratings: GrowthRatings,
	age: number,
	state: GrowthState,
	coachingEffect = 0,
	professionalYear?: number,
): { ratings: GrowthRatings; state: GrowthState } {
	const { seed, earlyProgram, lateProgramStart } = state;
	let lateProgram = state.lateProgram;
	if (!lateProgram && lateProgramStart !== undefined && age > lateProgramStart && age < lateProgramStart + 4.9) {
		lateProgram = chooseLateProgram(ratings, seed, lateProgramStart);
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
	const establishedSkillPractice = veteranPractice(ratings, ageInYear);
	const variationScale = 0.72 + 0.31 * sigmoid((23.5 - ageInYear) / 2.5);
	const proAdjustment = professionalYear !== undefined && professionalYear >= 1 ?
		Math.max(0, 1 - (professionalYear - 1) / 2.85) * sigmoid((26.6 - ageInYear) / 1.9) : 0;
	const creationProgress = techniqueChange(state.creationChange, age);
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
		const entry = entryTraining[key];
		const professionalLearning = entry ? entry[0] * proAdjustment * clamp((entry[1] - native) / entry[2], 0, 1.32) *
			(0.48 + 0.52 * Math.min(1.7, aptitude)) : 0;
		const agingAge = physical ? bodyAge : deviation(seed, 170 + family);
		const aging = declineRate * (physical ? bodyLoss : techLoss) * Math.sqrt(native / 50) *
			sigmoid((ageInYear - declineAge - agingAge) / declineWidth);
		const project = programGain(earlyProgram, key, age) + programGain(lateProgram, key, age) +
			creationGain(state.creationChange, key, creationProgress);
		const gained = Math.min(project, 8.6) * headroom * teach;
		const gainedOrLost = project >= 0 ? gained : Math.max(project, -6.5) * Math.sqrt(native / 50);
		const freeThrows = key === "ft" ? techniqueChange(state.earlyFreeThrows, age) +
			techniqueChange(state.lateFreeThrows, age) : 0;
		const touchAdjustment = freeThrows >= 0 ? freeThrows * headroom * teach : freeThrows * Math.sqrt(native / 50);
		const fluctuation = spec.variation * variationScale *
			(seasonLevel(seed, age, family, i) - seasonLevel(seed, age - 1, family, i));
		const skillLearning = learning + professionalLearning + (establishedSkillPractice[key] ?? 0);
		const full = clamp(native + (state.fraction[key] ?? 0) + skillLearning * headroom * teach +
			gainedOrLost - aging + touchAdjustment + fluctuation, 0, 100);
		result[key] = Math.round(full);
		fraction[key] = full - result[key];
	}
	return { ratings: result, state: { ...state, lateProgram, fraction } };
}
