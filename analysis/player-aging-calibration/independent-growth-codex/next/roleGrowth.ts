import * as adaptive from "./adaptiveGrowth.ts";

export const ratingKeys = adaptive.ratingKeys;
export type GrowthRatings = adaptive.GrowthRatings;
type Response = { drive: number; shooting: number };
export type GrowthState = adaptive.GrowthState & { scoringResponse?: Response };
type RoleAblation = "no-scoring-response" | "no-newcomer-fit" | "no-late-role-shift";
export type GrowthAblation = adaptive.GrowthAblation | RoleAblation;
type Skill = Exclude<keyof GrowthRatings, "hgt">;

const clamp = (value: number, min: number, max: number) => Math.max(min, Math.min(value, max));
const sigmoid = (x: number) => 1 / (1 + Math.exp(-x));

function uniform(seed: number, channel: number) {
	let x = (seed + Math.imul(channel, 0x9e3779b9)) >>> 0;
	x = Math.imul(x ^ (x >>> 16), 0x21f0aaad);
	x = Math.imul(x ^ (x >>> 15), 0x735a2d97);
	return ((x ^ (x >>> 15)) >>> 0) / 2 ** 32;
}

function seasonalWork(seed: number, channel: number, earlier?: number) {
	const shock = Math.sqrt(6) * (uniform(seed, channel) + uniform(seed, channel + 1) - 1);
	return earlier === undefined ? shock : .84 * earlier + Math.sqrt(1 - .84 ** 2) * shock;
}

export function createGrowthState(seed: number): GrowthState {
	return adaptive.createGrowthState(seed);
}

export function forkGrowthState(seed: number, observed?: GrowthState): GrowthState {
	const state = adaptive.forkGrowthState(seed, observed);
	return observed?.scoringResponse ? { ...state, scoringResponse: { ...observed.scoringResponse } } : state;
}

function scoringWork(r: GrowthRatings, age: number, response: Response) {
	const stage = sigmoid((age - 19.6) / 1.6) * sigmoid((27.2 - age) / 1.45);
	const attackTools = .38 * r.dnk + .32 * r.ins + .17 * r.spd + .13 * r.drb;
	const touch = .42 * r.fg + .32 * r.tp + .26 * r.ft;
	const drive = stage * (.68 + .54 * sigmoid((attackTools - 48) / 9)) * (.92 + 8.8 * Math.tanh(.90 * response.drive));
	const shoot = stage * (.68 + .54 * sigmoid((touch - 49) / 9)) * (.85 + 8.1 * Math.tanh(.90 * response.shooting));
	return {
		ins: .94 * drive,
		dnk: .70 * drive,
		drb: .39 * drive,
		oiq: .14 * drive + .12 * shoot,
		fg: .24 * drive + .72 * shoot,
		tp: .91 * shoot,
	};
}

function newcomerFit(r: GrowthRatings, age: number, professionalYear: number | undefined, practice: number) {
	if (professionalYear === undefined || professionalYear < 1 || professionalYear >= 3) {
		return {};
	}
	const perimeter = .50 * r.tp + .28 * r.fg + .22 * r.ft;
	const finishing = .31 * r.hgt + .33 * r.dnk + .21 * r.stre + .15 * r.ins;
	const playmaking = .42 * r.drb + .42 * r.pss + .16 * r.oiq;
	const protecting = .46 * r.diq + .31 * r.spd + .23 * r.reb;
	const tool = Math.max(perimeter, finishing, playmaking, protecting);
	const timing = (3 - professionalYear) / 2 * sigmoid((20.6 - (age - professionalYear)) / .85);
	const conversion = timing * sigmoid((tool - 56) / 6) * sigmoid((practice - .18) / .41);
	const room = (support: number) => clamp((tool + 9 - support) / 25, 0, 1);
	return {
		endu: 5.2 * conversion * room(r.endu),
		oiq: 5.4 * conversion * room(r.oiq),
		diq: 6.2 * conversion * room(r.diq),
		stre: 2.0 * conversion * room(r.stre),
	};
}

function loseCreation(
	r: GrowthRatings,
	age: number,
	state: GrowthState,
	next: { ratings: GrowthRatings; state: GrowthState },
) {
	const decline = (key: Skill) => Math.max(0,
		r[key] + (state.fraction[key] ?? 0) - next.ratings[key] - (next.state.fraction[key] ?? 0));
	const bodyLoss = .46 * decline("spd") + .28 * decline("jmp") + .26 * decline("endu");
	const phase = sigmoid((age - 32.1) / 1.9)
		* sigmoid((.54 * r.ins + .27 * r.dnk + .19 * r.drb - 44) / 9);
	const load = phase * clamp(bodyLoss / 1.65, 0, 2);
	return { ins: -2.6 * load, dnk: -1.5 * load, drb: -1.15 * load, fg: -.73 * load };
}

export function developRatings(
	ratings: GrowthRatings,
	age: number,
	state: GrowthState,
	coaching = 0,
	yearsPro?: number,
	ablation?: GrowthAblation,
): { ratings: GrowthRatings; state: GrowthState } {
	const base = ablation === "no-scoring-response" || ablation === "no-newcomer-fit" || ablation === "no-late-role-shift"
		? undefined
		: ablation;
	const next = adaptive.developRatings(ratings, age, state, coaching, yearsPro, base);
	const scoringResponse = {
		drive: seasonalWork(state.seed, 52_000 + age * 9, state.scoringResponse?.drive),
		shooting: seasonalWork(state.seed, 52_003 + age * 9, state.scoringResponse?.shooting),
	};
	const work: Partial<Record<Skill, number>> = ablation === "no-scoring-response"
		? {} : scoringWork(ratings, age, scoringResponse);
	const early: Partial<Record<Skill, number>> = ablation === "no-newcomer-fit"
		? {} : newcomerFit(ratings, age, yearsPro, next.state.practiceResponse ?? 0);
	const later: Partial<Record<Skill, number>> = ablation === "no-late-role-shift"
		? {} : loseCreation(ratings, age, state, next);
	const coachingScale = 1 + clamp(coaching, -.15, .15);

	for (const key of ratingKeys) {
		if (key === "hgt") {
			continue;
		}
		const rating = ratings[key];
		const before = next.ratings[key] + (next.state.fraction[key] ?? 0);
		const added = work[key] ?? 0;
		const room = added > 0 ? clamp((100 - rating) / 55, 0, 1.2) : clamp(rating / 40, 0, 1);
		const after = clamp(before + (added * room + (early[key] ?? 0)) * coachingScale + (later[key] ?? 0), 0, 100);
		next.ratings[key] = Math.round(after);
		next.state.fraction[key] = after - next.ratings[key];
	}
	return { ratings: next.ratings, state: { ...next.state, scoringResponse } };
}
