import { COMPOSITE_WEIGHTS } from "../../../common/constants.basketball.ts";
import { isSport } from "../../../common/index.ts";
import type { Player } from "../../../common/types.ts";
import type {
	FinishingIdentity,
	PlayerRatings,
} from "../../../common/types.basketball.ts";
import { idb } from "../../db/index.ts";
import { g } from "../../util/index.ts";
import setGameAttributes from "../league/setGameAttributes.ts";
import compositeRating from "../player/compositeRating.ts";
import {
	calculateShotMix,
	prepareBasketballOffense,
	type OpeningZones,
} from "./basketballOffense.ts";

const zones = [
	{ kind: "atRim", composite: "shootingAtRim", slope: 0.41, pseudo: 120 },
	{ kind: "lowPost", composite: "shootingLowPost", slope: 0.32, pseudo: 90 },
	{ kind: "midRange", composite: "shootingMidRange", slope: 0.32, pseudo: 0 },
] as const;
const clip = (value: number) => Math.max(-0.04, Math.min(0.04, value));

export function learnOpeningFinishing(
	players: Player[],
	season: number,
	history?: OpeningZones,
) {
	const own = new Map<number, FinishingIdentity>();
	const available = players.filter(
		(p) => p.real && p.tid >= -1 && p.draft.year < season,
	);
	const inputs = available.map((p) => {
		const r = p.ratings.at(-1)! as PlayerRatings;
		return {
			p,
			mix: calculateShotMix(r),
			skill: zones.map(({ composite }) => {
				const { ratings, weights } = COMPOSITE_WEIGHTS[composite]!;
				return compositeRating(r, ratings, weights, false);
			}),
		};
	});
	if (history) {
		const rows = inputs.flatMap((x) => {
			const h = x.p.tid >= 0 && x.p.srID ? history[x.p.srID] : undefined;
			return h ? [{ ...x, h }] : [];
		});
		if (rows.length >= 150) {
			for (const [i, zone] of zones.slice(0, 2).entries()) {
				const sum = rows.reduce((total, x) => total + x.h[i]!, 0);
				if (sum <= 0) {
					continue;
				}
				const pct = rows.reduce((total, x) => total + x.h[i + 3]!, 0) / sum;
				const mean =
					rows.reduce((total, x) => total + x.h[i]! * x.skill[i]!, 0) / sum;
				for (const { p, h, skill } of rows) {
					const n = h[i]!;
					if (n < 30 || zone.kind === "midRange") {
						continue;
					}
					const residual =
						h[i + 3]! / n - pct - zone.slope * (skill[i]! - mean);
					const mark = own.get(p.pid) ?? {
						season,
						source: "zone",
						atRim: 0,
						lowPost: 0,
					};
					mark[zone.kind] = clip(((0.5 * n) / (n + zone.pseudo)) * residual);
					own.set(p.pid, mark);
				}
			}
		}
	}

	const boxes = inputs.flatMap((x) => {
		let attempts = 0;
		let makes = 0;
		for (const row of x.p.stats) {
			if (
				row.playoffs ||
				(row.season !== season - 1 && row.season !== season - 2)
			) {
				continue;
			}
			const weight = row.season === season - 1 ? 1 : 0.5;
			attempts += weight * ((row.fga ?? 0) - (row.tpa ?? 0));
			makes += weight * ((row.fg ?? 0) - (row.tp ?? 0));
		}
		return attempts > 0 ? [{ ...x, attempts, makes }] : [];
	});
	if (boxes.length >= 150) {
		const sum = boxes.reduce((total, x) => total + x.attempts, 0);
		const pct = boxes.reduce((total, x) => total + x.makes, 0) / sum;
		const means = zones.map(
			(_, i) =>
				boxes.reduce(
					(total, x) => total + x.attempts * x.mix[i]! * x.skill[i]!,
					0,
				) / boxes.reduce((total, x) => total + x.attempts * x.mix[i]!, 0),
		);
		const base = [0.64, 0.41, 0.41];
		const expected = (x: (typeof boxes)[number]) =>
			zones.reduce(
				(total, zone, i) =>
					total +
					x.mix[i]! * (base[i]! + zone.slope * (x.skill[i]! - means[i]!)),
				0,
			);
		const mean =
			boxes.reduce((total, x) => total + x.attempts * expected(x), 0) / sum;
		for (const x of boxes) {
			if (x.attempts < 60 || own.has(x.p.pid)) {
				continue;
			}
			const residual = x.makes / x.attempts - pct - (expected(x) - mean);
			const weight = x.attempts / (x.attempts + 250);
			own.set(x.p.pid, {
				season,
				source: "box",
				atRim: clip(0.5 * weight * residual),
				lowPost: clip(0.4 * weight * residual),
			});
		}
	}
	return own;
}

export default async function prepareBasketballOffenseForSeason({
	realOpening = false,
	playNow = true,
} = {}) {
	if (!isSport("basketball") || (!realOpening && !playNow)) {
		return;
	}
	const season = g.get("season");
	const factor = g.get("threePointTendencyFactor");
	const previous = g.get("basketballOffenseCalibration");
	if (previous?.season === season) {
		return;
	}

	const players = await idb.cache.players.getAll();
	let openingZones: OpeningZones | undefined;
	if (
		!previous &&
		(realOpening ||
			players.some((p) => p.basketballFinishing?.season === season))
	) {
		const { default: data } =
			await import("./openingShotZones.basketball.json");
		openingZones = (data as unknown as Record<string, OpeningZones>)[
			String(season)
		];
	}
	const finishing = realOpening
		? learnOpeningFinishing(players, season, openingZones)
		: undefined;
	const current =
		playNow && factor > 0
			? prepareBasketballOffense(
					players.filter((p) => p.tid >= 0),
					season,
					factor,
					previous?.openingRatio,
					openingZones,
				)
			: undefined;
	const toPut: Player[] = [];
	for (const p of players) {
		const mark = finishing?.get(p.pid);
		const profile = current?.profiles.get(p.pid);
		if (!mark && !profile) {
			continue;
		}
		toPut.push({
			...p,
			basketballFinishing: mark ?? p.basketballFinishing,
			basketballOffense: profile ?? p.basketballOffense,
		});
	}
	await idb.cache.players.putAll(toPut);
	if (current) {
		await setGameAttributes({
			basketballOffenseCalibration: {
				season,
				openingRatio: current.openingRatio,
			},
		});
	}
}
