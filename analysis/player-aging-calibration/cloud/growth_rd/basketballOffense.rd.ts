import {
	COMPOSITE_WEIGHTS,
	RATINGS,
} from "../../../common/constants.basketball.ts";
import type { Player } from "../../../common/types.ts";
import type {
	BasketballOffense,
	FinishingIdentity,
	PlayerRatings,
	RatingKey,
	ShotMix,
} from "../../../common/types.basketball.ts";
import compositeRating from "../player/compositeRating.ts";
import calibration from "./offenseCalibration.basketball.json";
import { realGauss } from "../../../common/random.ts";
import growthSpec from "../player/growthRD.basketball.json";

// Growth R&D tendency layer (research only, swapped in by CI). For arms whose spec has an "offense" block, each
// player's three-point preference (logit) and shooting-foul multiplier (log) get, on top of the history-anchored
// production value: a permanent innovation (absorbed into next season's history), a one-season transient that is
// removed from next season's history-based value, and reversion toward the rating-implied level. Arms without the
// block run the production code path unchanged (no extra random draws).
type OffenseRD = { p3: number; t3: number; k3: number; pF: number; tF: number; kF: number };
const rd = (growthSpec as { offense?: OffenseRD }).offense;
type RDState = { e3: number; eF: number };
let lastEF = 0;

export type ZoneHistory = [number, number, number, number, number, number];
export type OpeningZones = Record<string, ZoneHistory>;

const bound = (x: number, low: number, high: number) =>
	Math.min(high, Math.max(low, x));
const logit = (x: number) => {
	const p = bound(x, 0.004, 0.97);
	return Math.log(p / (1 - p));
};
const dot = (coef: number[], x: number[]) =>
	coef.reduce((sum, value, i) => sum + value * x[i]!, 0);
const choose3 = (q: number) =>
	(calibration.three.drawOddsRatio * q) /
	(1 - q + calibration.three.drawOddsRatio * q);

function standardThreeChoice(ratings: PlayerRatings) {
	const weights = COMPOSITE_WEIGHTS.shootingThreePointer!;
	let skill = compositeRating(ratings, weights.ratings, weights.weights, false);
	if (skill > 0.55) {
		skill = 0.55 + (skill - 0.55) * (0.3 / 0.45);
	}
	const adjusted =
		skill < 0.35
			? skill * (0.1 / 0.35)
			: skill < 0.45
				? 0.1 + (skill - 0.35) * (0.35 / 0.1)
				: skill;
	return 0.67 * adjusted;
}

function threePrior(ratings: PlayerRatings) {
	const model = calibration.three;
	const x = model.features.map(
		(key, i) => ratings[key as RatingKey] / 100 - model.center[i]!,
	);
	const low = 1 / (1 + Math.exp(-(model.low[0]! + dot(model.low.slice(1), x))));
	const positive = bound(model.average + dot(model.positive, x), 0.1, 0.93);
	return Math.min(
		low * model.lowMean + (1 - low) * positive,
		2 * standardThreeChoice(ratings),
	);
}

function threePreference(
	player: Player,
	ratings: PlayerRatings,
	season: number,
	factor: number,
) {
	const model = calibration.three;
	const prior = threePrior(ratings) * factor;
	let attempts = model.pseudoAttempts;
	let threes = attempts * prior;
	let decisions = attempts;
	let threeChoices = attempts * choose3(prior);
	let foundChoices = false;
	for (const lag of [1, 2]) {
		const weight = lag === 1 ? 1 : model.previousWeight;
		const rows = player.stats.filter(
			(row) => !row.playoffs && row.season === season - lag,
		);
		for (const row of rows) {
			attempts += weight * (row.fga ?? 0);
			threes += weight * (row.tpa ?? 0);
		}
		const n = rows.reduce((sum, row) => sum + (row.chN ?? 0), 0);
		const ch3 = rows.reduce((sum, row) => sum + (row.ch3 ?? 0), 0);
		if (n > 0 && ch3 >= 0 && ch3 <= n) {
			foundChoices = true;
			decisions += weight * n;
			threeChoices += weight * ch3;
		} else {
			const fga = rows.reduce((sum, row) => sum + (row.fga ?? 0), 0);
			const tpa = rows.reduce((sum, row) => sum + (row.tpa ?? 0), 0);
			if (fga > 0) {
				decisions += weight * fga;
				threeChoices += weight * fga * choose3(tpa / fga);
			}
		}
	}
	return (
		Math.min(
			0.97,
			foundChoices ? threeChoices / decisions : choose3(threes / attempts),
		) / factor
	);
}

const vector = (ratings: PlayerRatings) => [
	1,
	...RATINGS.map((key) => ratings[key] / 100),
];
export function calculateShotMix(
	ratings: PlayerRatings,
	eraShift = 0,
): ShotMix {
	const x = vector(ratings);
	const model = calibration.mix;
	const post = Math.exp(dot(model.post, x) + model.eraPost * eraShift);
	const mid = Math.exp(dot(model.mid, x) + model.eraMid * eraShift);
	const total = 1 + post + mid;
	return [1 / total, post / total, mid / total];
}

function preserveMidrange(
	mix: ShotMix,
	history: readonly number[] | undefined,
): ShotMix {
	if (!history) {
		return mix;
	}
	const n = history[0]! + history[1]! + history[2]!;
	const observed = history[2]! / Math.max(1, n);
	const [rim, post, mid] = mix;
	if (n < 150 || observed < 0.38 || observed <= mid) {
		return mix;
	}
	const adjusted = mid + (n / (n + 300)) * (observed - mid);
	const scale = (1 - adjusted) / (rim + post);
	return [rim * scale, post * scale, adjusted];
}

function respond(
	three: number,
	skillChange: number,
	roleChange: number,
	oldShare: number,
	oldAttempts: number,
	tp: number,
) {
	const shock =
		0.4 * bound(skillChange, -0.9, 0.9) -
		0.32 * (Math.abs(roleChange) < 0.04 ? 0 : bound(roleChange, -0.55, 0.55));
	const expected = 1 / (1 + Math.exp(-(logit(three) + shock)));
	const down = oldShare >= 0.45 ? -0.045 : -0.08;
	const up =
		oldShare <= 0.08 && (skillChange < 0.4 || tp < 50)
			? 0.015
			: oldShare >= 0.45
				? 0.045
				: 0.08;
	return bound(
		three +
			bound(
				(expected - bound(three, 0.004, 0.97)) * Math.min(1, oldAttempts / 250),
				down,
				up,
			),
		0,
		0.97,
	);
}

/** The cohort and completed-season stats are frozen before the first game. */
export function prepareBasketballOffense(
	players: Player[],
	season: number,
	factor: number,
	openingRatio?: number,
	openingZones?: OpeningZones,
) {
	const byTeam = new Map<
		number,
		{ pid: number; ovr: number; usage: number }[]
	>();
	for (const p of players) {
		const ratings = p.ratings.at(-1)! as PlayerRatings;
		const { ratings: keys, weights } = COMPOSITE_WEIGHTS.usage!;
		const roster = byTeam.get(p.tid) ?? [];
		roster.push({
			pid: p.pid,
			ovr: ratings.ovr,
			usage: compositeRating(ratings, keys, weights, false) ** 1.9,
		});
		byTeam.set(p.tid, roster);
	}
	const role = new Map<number, number>();
	for (const team of byTeam.values()) {
		const rotation = team
			.sort((a, b) => b.ovr - a.ovr || a.pid - b.pid)
			.slice(0, 8);
		const mean =
			rotation.reduce((sum, p) => sum + p.usage, 0) / rotation.length;
		for (const p of team) {
			role.set(p.pid, p.usage / Math.max(0.001, mean));
		}
	}
	const modern = factor >= 0.8;
	const eraShift = Math.log(factor);
	let production = 0;
	let calibrated = 0;
	const profiles = new Map<number, BasketballOffense>();
	const foulFactors = new Map<number, number>();
	let attemptsAll = 0;
	let foulsWeighted = 0;
	for (const p of players) {
		const ratings = p.ratings.at(-1)! as PlayerRatings;
		const prior = p.stats.filter(
			(row) => !row.playoffs && row.season === season - 1,
		);
		const fga = prior.reduce((sum, row) => sum + (row.fga ?? 0), 0);
		const fta = prior.reduce((sum, row) => sum + (row.fta ?? 0), 0);
		const plays = prior.reduce(
			(sum, row) =>
				sum + (row.fga ?? 0) + 0.44 * (row.fta ?? 0) + (row.tov ?? 0),
			0,
		);
		const standard = standardThreeChoice(ratings);
		const style = {
			skill: logit(standard),
			role: role.get(p.pid)!,
			tid: p.tid,
		};
		let three = threePreference(p, ratings, season, factor);
		const before =
			p.basketballOffense?.season === season - 1
				? p.basketballOffense.style
				: undefined;
		if (before && fga >= 40) {
			const tpa = prior.reduce((sum, row) => sum + (row.tpa ?? 0), 0);
			three =
				respond(
					three * factor,
					style.skill - before.skill,
					Math.log(Math.max(0.001, style.role) / Math.max(0.001, before.role)),
					tpa / fga,
					fga,
					ratings.tp,
				) / factor;
		}
		let rdState: RDState | undefined;
		if (rd) {
			const last = (before ? (p.basketballOffense as { rd?: RDState }).rd : undefined) ?? { e3: 0, eF: 0 };
			const typical = logit(threePrior(ratings) * factor);
			let x = logit(three * factor) - last.e3;
			x = x - rd.k3 * (x - typical) + (rd.p3 > 0 ? rd.p3 * realGauss(0, 1) : 0);
			const e3 = rd.t3 > 0 ? rd.t3 * realGauss(0, 1) : 0;
			three = Math.min(0.97, 1 / (1 + Math.exp(-(x + e3)))) / factor;
			rdState = { e3, eF: 0 };
			lastEF = last.eF;
		}
		if (prior.some((row) => (row.min ?? 0) > 0)) {
			production += plays * standard;
			calibrated += plays * three;
		}
		const profile: BasketballOffense = { season, three, style };
		if (rdState) {
			(profile as { rd?: RDState }).rd = rdState;
		}
		if (modern) {
			const withZones = prior.filter((row) => row.fgaAtRim !== undefined);
			const history =
				withZones.length > 0
					? ["fgaAtRim", "fgaLowPost", "fgaMidRange"].map((key) =>
							withZones.reduce((sum, row) => sum + (row[key] ?? 0), 0),
						)
					: p.srID
						? openingZones?.[p.srID]
						: undefined;
			profile.mix = preserveMidrange(
				calculateShotMix(ratings, eraShift),
				history,
			);
			profile.make = {
				atRim: 0.046 + 0.08 * eraShift,
				lowPost: 0.049,
				midRange: -0.058,
			};
			if (fga > 0) {
				const expected = Math.max(
					0.05,
					dot(calibration.fouls, vector(ratings)),
				);
				let multiplier = bound(
					(fta + 300 * expected) / (fga + 300) / expected,
					0.4,
					2.5,
				);
				if (rd && rdState) {
					let y = Math.log(multiplier) - lastEF;
					y = y - rd.kF * y + (rd.pF > 0 ? rd.pF * realGauss(0, 1) : 0);
					const eF = rd.tF > 0 ? rd.tF * realGauss(0, 1) : 0;
					multiplier = bound(Math.exp(y + eF), 0.4, 2.5);
					rdState.eF = eF;
				}
				foulFactors.set(p.pid, multiplier);
				attemptsAll += fga;
				foulsWeighted += fga * multiplier;
			}
		}
		profiles.set(p.pid, profile);
	}
	const currentRatio = calibrated > 0 ? production / calibrated : 1;
	const scale = openingRatio === undefined ? 1 : currentRatio * openingRatio;
	const learned = attemptsAll > 0 ? foulsWeighted / attemptsAll : 1;
	for (const [pid, profile] of profiles) {
		profile.three = Math.min(0.97 / factor, profile.three * scale);
		if (modern) {
			const own = foulFactors.get(pid);
			profile.shootingFoul =
				Math.exp(-0.655 * eraShift) * (own === undefined ? 1 : own / learned);
		}
	}
	return {
		profiles,
		openingRatio: openingRatio ?? (currentRatio > 0 ? 1 / currentRatio : 1),
	};
}

export function getCarriedFinishing(
	identity: FinishingIdentity | undefined,
	season: number,
) {
	if (!identity || season < identity.season) {
		return undefined;
	}
	const carry = 0.95 ** (season - identity.season);
	return { atRim: identity.atRim * carry, lowPost: identity.lowPost * carry };
}
