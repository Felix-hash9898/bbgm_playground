import { readFileSync } from "node:fs";
import { expect, test } from "vitest";
import type { Player } from "../../../common/types.ts";
import type { PlayerRatings } from "../../../common/types.basketball.ts";
import developSeason from "../player/developSeason.basketball.ts";
import {
	prepareBasketballOffense,
	type OpeningZones,
} from "./basketballOffense.ts";
import { learnOpeningFinishing } from "./prepareBasketballOffense.ts";
import openingZones from "./openingShotZones.basketball.json";

function rng(seed: number) {
	let state = seed;
	return () => {
		state = (state + 0x6d2b79f5) | 0;
		let mix = Math.imul(state ^ (state >>> 15), state | 1);
		mix ^= mix + Math.imul(mix ^ (mix >>> 7), mix | 61);
		return ((mix ^ (mix >>> 14)) >>> 0) / 4294967296;
	};
}

const fixturePath = process.env.GROWTH_FINAL_REFERENCE;
interface Reference {
	growth: {
		before: PlayerRatings;
		after: PlayerRatings;
		age: number;
		level: number;
		seed: number;
		next: number;
	}[];
	offense: {
		opening: number;
		factor: number;
		before: Player[];
		phases: {
			season: number;
			inputs: Player[];
			output: {
				pid: number;
				three: number;
				mix?: [number, number, number];
				make: (number | null)[];
				foul?: number;
				style: { skill: number; role: number; tid: number };
			}[];
			marks: [
				number,
				{ season: number; source: string; atRim: number; lowPost: number },
			][];
		}[];
	}[];
}

const fixture = () =>
	JSON.parse(readFileSync(fixturePath!, "utf8")) as Reference;

test.runIf(Boolean(fixturePath))(
	"matches 51 frozen growth steps including the next RNG call",
	() => {
		const original = Math.random;
		try {
			for (const { before, after, age, level, seed, next } of fixture()
				.growth) {
				Math.random = rng(seed);
				developSeason(before, age, level);
				expect(before).toEqual(after);
				expect(Math.random()).toEqual(next);
			}
		} finally {
			Math.random = original;
		}
	},
);

test.runIf(Boolean(fixturePath))(
	"matches frozen shooting profiles, opening identity, and next season’s role response across eras",
	() => {
		for (const { opening, factor, before, phases } of fixture().offense) {
			const history = (openingZones as unknown as Record<string, OpeningZones>)[
				String(opening)
			];
			const initial = new Map(before.map((p) => [p.pid, p]));
			const marks = learnOpeningFinishing(before, opening, history);
			expect(marks.size, `marks in ${opening}`).toBe(phases[0]!.marks.length);
			for (const [pid, mark] of phases[0]!.marks) {
				const actual = marks.get(pid)!;
				expect(actual, `${opening}/${pid}`).toBeDefined();
				expect(actual.source).toBe(mark.source);
				expect(actual.atRim).toBeCloseTo(mark.atRim, 12);
				expect(actual.lowPost).toBeCloseTo(mark.lowPost, 12);
			}
			let prior: ReturnType<typeof prepareBasketballOffense> | undefined;
			for (const { season, inputs, output } of phases) {
				const players = inputs.map((p) => ({
					...initial.get(p.pid)!,
					...p,
					basketballOffense: prior?.profiles.get(p.pid),
				}));
				const current = prepareBasketballOffense(
					players,
					season,
					factor,
					prior?.openingRatio,
					season === opening ? history : undefined,
				);
				for (const expected of output) {
					const received = current.profiles.get(expected.pid)!;
					expect(received.three, `${season}/${expected.pid}`).toBeCloseTo(
						expected.three,
						12,
					);
					expect(received.style.skill).toBeCloseTo(expected.style.skill, 12);
					expect(received.style.role).toBeCloseTo(expected.style.role, 12);
					expect(received.style.tid).toEqual(expected.style.tid);
					if (expected.mix) {
						for (const [i, value] of expected.mix.entries()) {
							expect(received.mix?.[i]).toBeCloseTo(value, 12);
						}
						const model = received.make!;
						for (const [i, value] of [
							model.atRim,
							model.lowPost,
							model.midRange,
						].entries()) {
							expect(value).toBeCloseTo(expected.make[i]!, 12);
						}
						expect(received.shootingFoul).toBeCloseTo(expected.foul!, 12);
					} else {
						expect(received.mix).toBeUndefined();
						expect(received.make).toBeUndefined();
						expect(received.shootingFoul).toBeUndefined();
					}
				}
				prior = current;
			}
		}
	},
);
