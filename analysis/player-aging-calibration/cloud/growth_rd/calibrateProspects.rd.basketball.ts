import { DEFAULT_LEVEL } from "../../../common/budgetLevels.ts";
import { PLAYER } from "../../../common/constants.ts";
import type { Player, PlayerWithoutKey } from "../../../common/types.ts";
import type { PlayerRatings } from "../../../common/types.basketball.ts";
import { idb } from "../../db/index.ts";
import develop from "../player/develop.ts";
import limitRating from "../player/limitRating.ts";
import updateValues from "../player/updateValues.ts";
import growthSpec from "../player/growthRD.basketball.json";

// Growth R&D (research only, swapped in by CI for arms with a "young" block): re-time the young composition. At draft
// entry each generated prospect's ratings get minus (the young shift already applied before entry, tracked on the row
// as rdCum) minus (the shift still to come from the next develop age through 24), so by 24 its ratings match the arm
// without the young block while its entry composition and its in-league path carry the shift.
const rdYoung = (growthSpec as { young?: Record<string, number[]> }).young;
const rdKeys = (growthSpec as { keys?: string[] }).keys ?? [];
const rdOffset = (ratings: PlayerRatings & { rdCum?: number[] }, entryAge: number) => {
	if (!rdYoung) {
		return;
	}
	const cum = ratings.rdCum && ratings.rdCum.length === rdKeys.length ? ratings.rdCum : rdKeys.map(() => 0);
	rdKeys.forEach((key, i) => {
		let future = 0;
		for (let a = entryAge + 1; a <= 24; a++) {
			future += rdYoung[String(a)]?.[i] ?? 0;
		}
		const k = key as keyof PlayerRatings;
		(ratings as Record<string, number>)[k] = limitRating((ratings[k] as number) - cum[i]! - future + 0.5);
	});
	ratings.rdCum = rdKeys.map(() => 0);
};

// Growth R&D (research only, arms with a "quality" block): a common quality factor at draft entry. Within each generated
// class, every prospect's skill composite (the OVR formula's linear part without height) moves away from the class mean
// by (k - 1) times its deviation, added equally to all fourteen non-height ratings, so the class's composite spread grows
// by k while each prospect's composition (and height) is kept. Real draft classes never pass through here.
const rdQualityK = (growthSpec as { quality?: { k: number } }).quality?.k;
const qualityWeights: Partial<Record<keyof PlayerRatings, number>> = {
	stre: 0.0777,
	spd: 0.123,
	jmp: 0.051,
	endu: 0.0632,
	ins: 0.0126,
	dnk: 0.0286,
	ft: 0.0202,
	tp: 0.0726,
	oiq: 0.133,
	diq: 0.159,
	drb: 0.059,
	pss: 0.062,
	fg: 0.01,
	reb: 0.01,
};
const qualityKeys = Object.keys(qualityWeights) as (keyof PlayerRatings)[];
const qualitySlope = qualityKeys.reduce((sum, key) => sum + qualityWeights[key]!, 0);
const rdQuality = (ratingsList: PlayerRatings[]) => {
	if (rdQualityK === undefined || ratingsList.length < 2) {
		return;
	}
	const composite = ratingsList.map((ratings) =>
		qualityKeys.reduce((sum, key) => sum + qualityWeights[key]! * (ratings[key] as number), 0),
	);
	const mean = composite.reduce((sum, value) => sum + value, 0) / composite.length;
	ratingsList.forEach((ratings, i) => {
		const delta = ((rdQualityK - 1) * (composite[i]! - mean)) / qualitySlope;
		for (const key of qualityKeys) {
			(ratings as Record<string, number>)[key] = limitRating((ratings[key] as number) + delta + 0.5);
		}
	});
};

const trained = [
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
	"stre",
	"endu",
] as const;
const pointsByAge = [2, 4, 3, 3];
const profile: Partial<PlayerRatings> = {
	stre: -4,
	ins: 8,
	dnk: 10,
	ft: 5,
	fg: 10,
	tp: 4,
	oiq: 6,
	diq: 2,
	drb: -3,
	pss: -2,
	reb: 8,
};

export async function calibrateGeneratedProspects<P extends PlayerWithoutKey>(
	players: P[],
	refresh: (p: P) => Promise<unknown>,
) {
	for (const p of players) {
		const ratings = p.ratings.at(-1)! as PlayerRatings;
		const age = Math.max(19, Math.min(22, p.draft.year - p.born.year));
		const points = pointsByAge[age - 19]!;
		for (const key of trained) {
			ratings[key] = limitRating(ratings[key] + points + (profile[key] ?? 0));
		}
	}
	rdQuality(players.map((p) => p.ratings.at(-1)! as PlayerRatings));
	for (const p of players) {
		rdOffset(p.ratings.at(-1)! as PlayerRatings, p.draft.year - p.born.year);
		await refresh(p);
	}
}

export async function calibrateOpeningProspects(season: number) {
	const players = await idb.cache.players.indexGetAll(
		"playersByTid",
		PLAYER.UNDRAFTED,
	);
	const classes = new Map<number, Player[]>();
	for (const p of players) {
		const year = p.draft.year;
		if (
			!p.real ||
			year < Math.max(2026, season + 1) ||
			p.ratings.at(-1)?.locked
		) {
			continue;
		}
		const list = classes.get(year) ?? [];
		list.push(p);
		classes.set(year, list);
	}
	for (const [, list] of [...classes].sort(([a], [b]) => a - b)) {
		const best = list
			.map((p) => p.ratings.at(-1)!.ovr)
			.sort((a, b) => b - a)
			.slice(0, 40);
		if (best.length < 40) {
			continue;
		}
		const lift = Math.max(
			0,
			Math.min(
				4,
				Math.round(
					44 - best.reduce((sum, value) => sum + value, 0) / best.length,
				),
			),
		);
		if (lift === 0) {
			continue;
		}
		for (const p of list) {
			const ratings = p.ratings.at(-1)! as PlayerRatings;
			for (const key of [...trained, "spd", "jmp"] as const) {
				ratings[key] = limitRating(ratings[key] + lift);
			}
			await develop(p, 0, false, DEFAULT_LEVEL);
			await updateValues(p);
			await idb.cache.players.put(p);
		}
	}
}
