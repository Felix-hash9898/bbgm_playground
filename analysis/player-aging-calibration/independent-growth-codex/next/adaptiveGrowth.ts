/** The continuous model with slowly changing responses to work and aging. */
import * as continuous from "./continuousGrowth.ts";

export const ratingKeys = continuous.ratingKeys;
export type GrowthRatings = continuous.GrowthRatings;
export type GrowthState = continuous.GrowthState & { practiceResponse?: number; recoveryResponse?: number };
type AdaptiveAblation = "uniform-practice" | "no-entry-conversion" | "uniform-recovery";
export type GrowthAblation = continuous.GrowthAblation | AdaptiveAblation;

const clamp = (n: number, low: number, high: number) => Math.max(low, Math.min(high, n));
const sigmoid = (x: number) => 1 / (1 + Math.exp(-x));
const body = new Set(["spd", "jmp", "endu"]);

function draw(seed: number, channel: number) {
	let x = (seed + Math.imul(channel, 0x9e3779b9)) >>> 0;
	x = Math.imul(x ^ (x >>> 16), 0x21f0aaad);
	x = Math.imul(x ^ (x >>> 15), 0x735a2d97);
	return ((x ^ (x >>> 15)) >>> 0) / 2 ** 32;
}

function response(seed: number, channel: number, prior: number | undefined, persistence: number) {
	const impulse = Math.sqrt(6) * (draw(seed, channel) + draw(seed, channel + 1) - 1);
	return prior === undefined
		? impulse
		: persistence * prior + Math.sqrt(1 - persistence ** 2) * impulse;
}

export function createGrowthState(seed: number): GrowthState {
	return continuous.createGrowthState(seed);
}

export function forkGrowthState(seed: number, observed?: GrowthState): GrowthState {
	const state = continuous.forkGrowthState(seed, observed);
	return observed
		? { ...state, practiceResponse: observed.practiceResponse, recoveryResponse: observed.recoveryResponse }
		: state;
}

function practiceSensitivity(r: GrowthRatings) {
	const size = (.38 * r.hgt + .32 * r.stre + .30 * r.dnk);
	const handling = (.42 * r.drb + .34 * r.pss + .24 * r.oiq);
	const shooting = (.46 * r.tp + .33 * r.fg + .21 * r.ft);
	const awareness = (.52 * r.diq + .30 * r.oiq + .18 * r.reb);
	const defense = (.42 * r.spd + .34 * r.stre + .24 * r.reb);
	const usableTool = Math.max(size, handling, shooting, awareness);
	const opportunity = (backup: number, rating: number) => clamp((backup + 12 - rating) / 29, .15, 1.15);
	return {
		usableTool,
		training: {
			endu: 4.6 * opportunity(.47 * defense + .53 * usableTool, r.endu),
			oiq: 4.7 * opportunity(.42 * handling + .58 * usableTool, r.oiq),
			diq: 4.8 * opportunity(.52 * defense + .48 * awareness, r.diq),
			drb: 2.0 * opportunity(.46 * handling + .54 * r.spd, r.drb),
			pss: 2.2 * opportunity(.54 * handling + .46 * awareness, r.pss),
			reb: 1.5 * opportunity(.61 * size + .39 * awareness, r.reb),
		},
	};
}

export function developRatings(
	ratings: GrowthRatings,
	age: number,
	state: GrowthState,
	coaching = 0,
	yearsPro?: number,
	ablation?: GrowthAblation,
): { ratings: GrowthRatings; state: GrowthState } {
	const baseMode = ablation === "uniform-practice" || ablation === "no-entry-conversion" || ablation === "uniform-recovery"
		? undefined
		: ablation;
	const next = continuous.developRatings(ratings, age, state, coaching, yearsPro, baseMode);
	const practiceResponse = response(state.seed, 30_000 + age * 9, state.practiceResponse, .89);
	const recoveryResponse = response(state.seed, 40_000 + age * 9, state.recoveryResponse, .91);
	const learned = ablation === "uniform-practice" ? 0 : Math.tanh(.88 * practiceResponse);
	const recovery = ablation === "uniform-recovery" ? 0 : Math.tanh(.92 * recoveryResponse);
	const { training, usableTool } = practiceSensitivity(ratings);
	const youth = sigmoid((24.3 - (age - .5)) / 2.0);
	const veteran = sigmoid((age - 30.0) / 2.1);
	const professionalEntry = yearsPro !== undefined && yearsPro >= 1
		? Math.max(0, (2.7 - yearsPro) / 1.7) * sigmoid((20.1 - (age - yearsPro)) / .95)
		: 0;
	const conversion = ablation === "no-entry-conversion" ? 0
		: professionalEntry * sigmoid((usableTool - 55) / 6.5) * (.55 + .45 * learned);

	for (const key of ratingKeys) {
		if (key === "hgt") {
			continue;
		}
		const current = ratings[key] + (state.fraction[key] ?? 0);
		const developed = next.ratings[key] + (next.state.fraction[key] ?? 0);
		const responseToPractice = (training[key as keyof typeof training] ?? 0) * (learned * youth + conversion)
			* (1 + clamp(coaching, -.15, .15));
		const retained = body.has(key) ? Math.max(0, current - developed) * .38 * veteran * recovery : 0;
		const full = clamp(developed + responseToPractice + retained, 0, 100);
		next.ratings[key] = Math.round(full);
		next.state.fraction[key] = full - next.ratings[key];
	}
	return { ratings: next.ratings, state: { ...next.state, practiceResponse, recoveryResponse } };
}
