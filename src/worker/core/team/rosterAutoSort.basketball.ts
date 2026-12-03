import { idb } from "../../db/index.ts";
import { g, local } from "../../util/index.ts";
import updateOvrMeanStd from "../player/updateOvrMeanStd.ts";
import { updateValuesSync } from "../player/updateValues.ts";
import { computeAllValues } from "../player/value.ts";
import type Cache from "../../db/Cache.ts";
import type { CapturedLeagueContext } from "../capturedContext.ts";

/**
 * Given a list of players sorted by ability, find the starters.
 *
 *
 * @param  {[type]} players [description]
 * @param {Array.<string>} p Array positions of players on roster, sorted by value already.
 * @return {Array.<number>} Indexes of the starters from the input array. If this is of length < 5, then satisfactory starters couldn't be found and any players should be used to fill in the starting lineup.
 */
export const findStarters = (positions: string[]): number[] => {
	const starters: number[] = []; // Will be less than 5 in length if that's all it takes to meet requirements

	let numG = 0;
	let numFC = 0;
	let numC = 0;

	for (const [i, pos] of positions.entries()) {
		if (starters.length === 5 || (numG >= 2 && numFC >= 2)) {
			break;
		}

		// Make sure we can get 2 G and 2 F/C
		if (
			5 - starters.length >
				(2 - numG > 0 ? 2 - numG : 0) + (2 - numFC > 0 ? 2 - numFC : 0) ||
			(numG < 2 && pos.includes("G")) ||
			(numFC < 2 && (pos.includes("F") || (pos === "C" && numC === 0)))
		) {
			starters.push(i);
			numG += pos.includes("G") ? 1 : 0;
			numFC += pos.includes("F") || pos === "C" ? 1 : 0;
			numC += pos === "C" ? 1 : 0;
		}
	}

	// Fill in after meeting requirements, but still not too many Cs!
	for (const [i, pos] of positions.entries()) {
		if (starters.length === 5) {
			break;
		}

		if (starters.includes(i)) {
			continue;
		}

		if (numC >= 1 && pos === "c") {
			continue;
		}

		starters.push(i);
		numC += pos === "C" ? 1 : 0;
	}

	return starters;
};

export const getRosterOrderByPid = (
	players: {
		pid: number;
		valueNoPot: number;
		valueNoPotFuzz: number;
		ratings: {
			pos: string;
		};
	}[],
	tid: number,
	fuzzUser: boolean,
	userTid = g.get("userTid"),
) => {
	// Fuzz only for user's team
	if (fuzzUser && tid === userTid) {
		players.sort((a, b) => b.valueNoPotFuzz - a.valueNoPotFuzz);
	} else {
		players.sort((a, b) => b.valueNoPot - a.valueNoPot);
	}

	// Shuffle array so that position conditions are met - 2 G and 2 F/C in starting lineup, at most one pure C
	const positions = players.map((p) => p.ratings.pos);
	const starters = findStarters(positions);
	const newPlayers = starters.map((i) => players[i]!);

	for (const [i, p] of players.entries()) {
		if (!starters.includes(i)) {
			newPlayers.push(p);
		}
	}

	const rosterOrders = new Map();

	for (const [i, p] of newPlayers.entries()) {
		rosterOrders.set(p.pid, i);
	}

	return rosterOrders;
};

/**
 * Sort a team's roster based on player ratings and stats.
 *
 * @memberOf core.team
 * @param {number} tid Team ID.
 * @return {Promise}
 */
type RosterSortCacheEntry = {
	season: number;
	isUserTeam: boolean;
	teamVersion: number;
	ovrMean: number;
	ovrStd: number;
	pids: number[];
	pos: string[];
	val: number[];
	rosterOrder: number[];
};

const rosterSortCache = new WeakMap<Cache, Map<number, RosterSortCacheEntry>>();

const rosterAutoSort = async (
	tid: number,
	onlyNewPlayers?: boolean,
	posOrContext?: string | CapturedLeagueContext,
	context?: CapturedLeagueContext,
) => {
	const capturedContext =
		context ?? (typeof posOrContext === "object" ? posOrContext : undefined);
	if (onlyNewPlayers) {
		// This option is just for football currently
		return;
	}

	// Get roster and sort by value (no potential included)
	const cache = capturedContext?.cache ?? idb.cache;
	const season = capturedContext?.season ?? g.get("season");
	const ovrMeanStd = capturedContext?.ovrMeanStd ?? local;
	if (ovrMeanStd.playerOvrMeanStdStale) {
		await updateOvrMeanStd(cache, ovrMeanStd);
	}
	const userTid = capturedContext?.userTid ?? g.get("userTid");
	const isUserTeam = tid === userTid;
	const teamVersion =
		typeof (cache as any)._teamRosterVersion?.get === "function"
			? ((cache as any)._teamRosterVersion.get(tid) ?? 0)
			: -1;
	let byTid = rosterSortCache.get(cache);
	// Never return before refreshing values: the original updates every
	// player's value fields in place on each call, and later writes persist them.
	const cached = byTid?.get(tid);
	const repeatSeason = capturedContext
		? capturedContext.repeatSeason
		: Object.hasOwn(g, "repeatSeason")
			? g.get("repeatSeason")
			: undefined;
	const playersFromCache = await cache.players.indexGetAll("playersByTid", tid);

	const valueOptions = capturedContext
		? {
				captured: true as const,
				repeatSeason,
				season,
			}
		: {
				captured: true as const,
				repeatSeason,
				season: undefined,
			};

	for (let i = 0; i < playersFromCache.length; i++) {
		updateValuesSync(playersFromCache[i]!, ovrMeanStd, valueOptions);
	}

	const n = playersFromCache.length;
	const players = new Array<{
		pid: number;
		valueNoPot: number;
		valueNoPotFuzz: number;
		ratings: { pos: string };
	}>(n);

	let cacheHit =
		cached !== undefined &&
		cached.season === season &&
		cached.isUserTeam === isUserTeam &&
		cached.pids.length === n;

	for (let i = 0; i < n; i++) {
		const p = playersFromCache[i]!;
		const rLast = p.ratings.at(-1)!;
		const ratings =
			rLast.season === season
				? rLast
				: (p.ratings.find((rating) => rating.season === season) ?? rLast);
		const pos = ratings.pos;
		const val = isUserTeam ? p.valueNoPotFuzz : p.valueNoPot;
		if (
			cacheHit &&
			(cached!.pids[i] !== p.pid ||
				cached!.pos[i] !== pos ||
				cached!.val[i] !== val ||
				cached!.rosterOrder[i] !== p.rosterOrder)
		) {
			cacheHit = false;
		}
		players[i] = {
			pid: p.pid,
			valueNoPot: p.valueNoPot,
			valueNoPotFuzz: p.valueNoPotFuzz,
			ratings: { pos },
		};
	}

	if (cacheHit) {
		if (teamVersion !== -1 && cached !== undefined) {
			cached.teamVersion = teamVersion;
			cached.ovrMean = ovrMeanStd.playerOvrMean;
			cached.ovrStd = ovrMeanStd.playerOvrStd;
		}
		return;
	}

	const rosterOrders = getRosterOrderByPid(
		players,
		tid,
		true,
		userTid,
	);

	// Update rosterOrder
	const nextPids = new Array<number>(n);
	const nextPos = new Array<string>(n);
	const nextVal = new Array<number>(n);
	const nextOrder = new Array<number>(n);
	for (let i = 0; i < n; i++) {
		const p = playersFromCache[i]!;
		const rosterOrder = rosterOrders.get(p.pid);

		// Only write to DB if this actually changes
		if (rosterOrder !== undefined && rosterOrder !== p.rosterOrder) {
			p.rosterOrder = rosterOrder;
			await cache.players.put(p);
		}
		nextPids[i] = p.pid;
		nextPos[i] = players[i]!.ratings.pos;
		nextVal[i] = isUserTeam ? p.valueNoPotFuzz : p.valueNoPot;
		nextOrder[i] = p.rosterOrder;
	}

	const nextTeamVersion =
		typeof (cache as any)._teamRosterVersion?.get === "function"
			? ((cache as any)._teamRosterVersion.get(tid) ?? 0)
			: -1;
	if (byTid === undefined) {
		byTid = new Map();
		rosterSortCache.set(cache, byTid);
	}
	byTid.set(tid, {
		season,
		isUserTeam,
		teamVersion: nextTeamVersion,
		ovrMean: ovrMeanStd.playerOvrMean,
		ovrStd: ovrMeanStd.playerOvrStd,
		pids: nextPids,
		pos: nextPos,
		val: nextVal,
		rosterOrder: nextOrder,
	});
};

export const hasCleanRosterSort = (
	tid: number,
	cache: Cache = idb.cache,
	season: number = g.get("season"),
	ovrMeanStd: Parameters<typeof updateOvrMeanStd>[1] = local,
): boolean => {
	if (ovrMeanStd.playerOvrMeanStdStale) {
		return false;
	}
	const userTid = g.get("userTid");
	const isUserTeam = tid === userTid;
	const teamVersion =
		typeof (cache as any)._teamRosterVersion?.get === "function"
			? ((cache as any)._teamRosterVersion.get(tid) ?? 0)
			: -1;
	if (teamVersion === -1) {
		return false;
	}
	const cached = rosterSortCache.get(cache)?.get(tid);
	return (
		cached !== undefined &&
		cached.teamVersion === teamVersion &&
		cached.ovrMean === ovrMeanStd.playerOvrMean &&
		cached.ovrStd === ovrMeanStd.playerOvrStd &&
		cached.season === season &&
		cached.isUserTeam === isUserTeam
	);
};

export const isTeamRosterOrderClean = async (tid: number): Promise<boolean> => {
	const cache = idb.cache;
	const season = g.get("season");
	const ovrMeanStd = local;
	if (hasCleanRosterSort(tid, cache, season, ovrMeanStd)) {
		return true;
	}
	if (ovrMeanStd.playerOvrMeanStdStale) {
		return false;
	}
	const userTid = g.get("userTid");
	const repeatSeason = Object.hasOwn(g, "repeatSeason")
		? g.get("repeatSeason")
		: undefined;
	const skipPotential = repeatSeason?.type === "players";
	const playersFromCache = await cache.players.indexGetAll("playersByTid", tid);
	const n = playersFromCache.length;
	const players = new Array<{
		pid: number;
		valueNoPot: number;
		valueNoPotFuzz: number;
		ratings: { pos: string };
	}>(n);
	for (let i = 0; i < n; i++) {
		const p = playersFromCache[i]!;
		const rLast = p.ratings.at(-1)!;
		const ratings =
			rLast.season === season
				? rLast
				: (p.ratings.find((rating) => rating.season === season) ?? rLast);
		// Same inputs as the uncaptured rosterAutoSort path (latest ratings row).
		const computed = computeAllValues(p, {
			ovrMean: ovrMeanStd.playerOvrMean,
			ovrStd: ovrMeanStd.playerOvrStd,
			season: undefined,
			skipPotential,
		});
		players[i] = {
			pid: p.pid,
			valueNoPot: computed.valueNoPot,
			valueNoPotFuzz: computed.valueNoPotFuzz,
			ratings: { pos: ratings.pos },
		};
	}
	const rosterOrders = getRosterOrderByPid(players, tid, true, userTid);
	for (let i = 0; i < n; i++) {
		const p = playersFromCache[i]!;
		const rosterOrder = rosterOrders.get(p.pid);
		if (rosterOrder !== undefined && rosterOrder !== p.rosterOrder) {
			return false;
		}
	}
	return true;
};

export default rosterAutoSort;
