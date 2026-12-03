import { computeAllValues } from "./value.ts";
import type {
	GameAttributesLeague,
	MinimalPlayerRatings,
	Player,
	PlayerWithoutKey,
} from "../../../common/types.ts";
import { g, local } from "../../util/index.ts";
import updateOvrMeanStd from "./updateOvrMeanStd.ts";
import type Cache from "../../db/Cache.ts";
import { idb } from "../../db/index.ts";

type UpdateValuesOptions = {
	captured?: boolean;
	ovrMeanStd?: Parameters<typeof updateOvrMeanStd>[1];
	repeatSeason?: GameAttributesLeague["repeatSeason"];
	season?: number;
};

type CachedValueEntry = {
	ovrMean: number;
	ovrStd: number;
	season: number | undefined;
	ratingsSeason: number | undefined;
	skipPotential: boolean;
	ratingsLen: number;
	ratingObj: MinimalPlayerRatings;
	ovr: number;
	pot: number;
	fuzz: number;
	pos: string;
	statsLen: number;
	lastStat: Player["stats"][number] | undefined;
	lastStatPlayoffs: boolean | undefined;
	ps1: Player["stats"][number] | undefined;
	ps1Min: number | undefined;
	ps1Per: number | undefined;
	ps1HasPer: boolean;
	ps2: Player["stats"][number] | undefined;
	ps2Min: number | undefined;
	ps2Per: number | undefined;
	ps2HasPer: boolean;
	draftYear: number;
	bornYear: number;
	valueNoPot: number;
	valueNoPotFuzz: number;
	value: number;
	valueFuzz: number;
};

const playerValuesCache = new WeakMap<object, CachedValueEntry>();

export const updateValuesSync = (
	p: Player<MinimalPlayerRatings> | PlayerWithoutKey<MinimalPlayerRatings>,
	ovrMeanStd: Parameters<typeof updateOvrMeanStd>[1] = local,
	options?: {
		repeatSeason?: GameAttributesLeague["repeatSeason"];
		season?: number;
		captured?: boolean;
	},
) => {
	const repeatSeason = options?.captured
		? options.repeatSeason
		: Object.hasOwn(g, "repeatSeason")
			? g.get("repeatSeason")
			: undefined;
	const skipPotential = repeatSeason?.type === "players";
	const ovrMean = ovrMeanStd.playerOvrMean;
	const ovrStd = ovrMeanStd.playerOvrStd;
	const optSeason = options?.captured ? options.season : undefined;
	const effectiveSeason = skipPotential ? optSeason : (optSeason ?? g.get("season"));

	const cached = playerValuesCache.get(p);
	if (cached !== undefined) {
		const ratingsLen = p.ratings.length;
		const statsLen = p.stats.length;
		const lastStat = statsLen > 0 ? p.stats[statsLen - 1] : undefined;
		const r = cached.ratingObj;
		const ps1 = cached.ps1;
		const ps2 = cached.ps2;
		if (
			cached.ovrMean === ovrMean &&
			cached.ovrStd === ovrStd &&
			cached.season === effectiveSeason &&
			cached.ratingsSeason === optSeason &&
			cached.skipPotential === skipPotential &&
			cached.ratingsLen === ratingsLen &&
			(ratingsLen === 0 || p.ratings[ratingsLen - 1] === r || p.ratings.includes(r)) &&
			r.ovr === cached.ovr &&
			r.pot === cached.pot &&
			r.fuzz === cached.fuzz &&
			r.pos === cached.pos &&
			cached.statsLen === statsLen &&
			lastStat === cached.lastStat &&
			lastStat?.playoffs === cached.lastStatPlayoffs &&
			(ps1 === undefined ||
				(ps1.min === cached.ps1Min &&
					ps1.per === cached.ps1Per &&
					Object.hasOwn(ps1, "per") === cached.ps1HasPer &&
					!ps1.playoffs)) &&
			(ps2 === undefined ||
				(ps2.min === cached.ps2Min &&
					ps2.per === cached.ps2Per &&
					Object.hasOwn(ps2, "per") === cached.ps2HasPer &&
					!ps2.playoffs)) &&
			p.draft.year === cached.draftYear &&
			p.born.year === cached.bornYear
		) {
			p.valueNoPot = cached.valueNoPot;
			p.valueNoPotFuzz = cached.valueNoPotFuzz;
			p.value = cached.value;
			p.valueFuzz = cached.valueFuzz;
			return;
		}
	}

	// Match value(): the ratings row is chosen by the captured season only;
	// otherwise the latest row (a season can hold several rows after injuries).
	// Age still uses the current season when none is captured.
	const res = computeAllValues(p, {
		ovrMean,
		ovrStd,
		season: optSeason,
		skipPotential,
	});
	p.valueNoPot = res.valueNoPot;
	p.valueNoPotFuzz = res.valueNoPotFuzz;
	p.value = res.value;
	p.valueFuzz = res.valueFuzz;

	const lastStat = p.stats.at(-1);
	playerValuesCache.set(p, {
		ovrMean,
		ovrStd,
		season: effectiveSeason,
		ratingsSeason: optSeason,
		skipPotential,
		ratingsLen: p.ratings.length,
		ratingObj: res.ratingObj,
		ovr: res.ratingObj.ovr,
		pot: res.ratingObj.pot,
		fuzz: res.ratingObj.fuzz,
		pos: res.ratingObj.pos,
		statsLen: p.stats.length,
		lastStat,
		lastStatPlayoffs: lastStat?.playoffs,
		ps1: res.ps1,
		ps1Min: res.ps1?.min,
		ps1Per: res.ps1?.per,
		ps1HasPer: res.ps1 !== undefined && Object.hasOwn(res.ps1, "per"),
		ps2: res.ps2,
		ps2Min: res.ps2?.min,
		ps2Per: res.ps2?.per,
		ps2HasPer: res.ps2 !== undefined && Object.hasOwn(res.ps2, "per"),
		draftYear: p.draft.year,
		bornYear: p.born.year,
		valueNoPot: res.valueNoPot,
		valueNoPotFuzz: res.valueNoPotFuzz,
		value: res.value,
		valueFuzz: res.valueFuzz,
	});
};

const updateValues = async (
	p: Player<MinimalPlayerRatings> | PlayerWithoutKey<MinimalPlayerRatings>,
	cache: Cache = idb.cache,
	options?: UpdateValuesOptions,
) => {
	const ovrMeanStd = options?.ovrMeanStd ?? local;
	if (ovrMeanStd.playerOvrMeanStdStale) {
		await updateOvrMeanStd(cache, ovrMeanStd);
	}
	updateValuesSync(p, ovrMeanStd, options);
};

export default updateValues;
