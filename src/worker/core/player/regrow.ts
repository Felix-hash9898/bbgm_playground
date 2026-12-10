import { PHASE, PLAYER, RATINGS } from "../../../common/index.ts";
import type { MinimalPlayerRatings, Player } from "../../../common/types.ts";
import { idb } from "../../db/index.ts";
import { g, helpers, local, lock, logEvent } from "../../util/index.ts";
import develop from "./develop.ts";
import limitRating from "./limitRating.ts";
import updateValues from "./updateValues.ts";
import setGameAttributes from "../league/setGameAttributes.ts";

/** League-wide successful Regrows allowed per season. */
export const MAX_REGROWS_PER_SEASON = 2;

export const getRegrowUsesLeft = () => {
	const uses = g.get("regrowUses");
	const used = uses?.season === g.get("season") ? uses.count : 0;
	return Math.max(0, MAX_REGROWS_PER_SEASON - used);
};

/**
 * Why this player's growth cannot be redone, or undefined if it can.
 * Eligible: an active player whose yearly growth happened this season with
 * its inputs recorded (see newPhasePreseason), and whose ratings are not
 * locked. That covers every phase from the preseason to free agency.
 */
export const getRegrowIneligibleReason = (
	p: Pick<Player, "tid" | "growthBaseline" | "ratings">,
): string | undefined => {
	if (p.tid === PLAYER.RETIRED) {
		return "Retired players cannot regrow.";
	}
	if (p.tid === PLAYER.UNDRAFTED) {
		return "Draft prospects have no yearly growth yet.";
	}
	const baseline = p.growthBaseline;
	if (baseline?.season !== g.get("season")) {
		return "This player had no yearly growth this season to redo. That is the case for players who joined the league after the preseason, and for growth that happened before Regrow was available.";
	}
	const row = p.ratings[baseline.ratingsIndex];
	if (!row || row.season !== baseline.season) {
		return "This player's ratings history no longer matches this season's growth.";
	}
	if (
		baseline.ratings.locked ||
		p.ratings.slice(baseline.ratingsIndex).some((r) => r.locked)
	) {
		return "This player's ratings are locked.";
	}
	return undefined;
};

/**
 * Redo this season's yearly growth for one player.
 *
 * The growth row is rebuilt from the recorded baseline (the prior ratings
 * with this season's scouting fuzz, the same age and the same coaching level)
 * and the current growth algorithm (player.develop) runs on it again. Later
 * rows from this season are in-season injuries: each keeps its own ratings
 * losses on top of the new growth. Nothing else about the player changes, and
 * no other player is touched.
 */
export const regrowRatings = async (
	p: Player<MinimalPlayerRatings>,
): Promise<{
	before: { ovr: number; pot: number };
	after: { ovr: number; pot: number };
}> => {
	const reason = getRegrowIneligibleReason(p);
	if (reason !== undefined) {
		throw new Error(reason);
	}
	const baseline = p.growthBaseline!;
	const start = baseline.ratingsIndex;
	const oldRows = p.ratings.slice(start);
	const before = { ovr: oldRows.at(-1)!.ovr, pot: oldRows.at(-1)!.pot };

	const temp = {
		born: { loc: p.born.loc, year: baseline.bornYear },
		draft: helpers.deepCopy(p.draft),
		pos: p.pos,
		ratings: [...p.ratings.slice(0, start), helpers.deepCopy(baseline.ratings)],
		tid: p.tid,
		weight: baseline.weight,
		srID: p.srID,
	};
	await develop(temp, 1, false, baseline.coachingLevel);

	// Re-apply each in-season injury's ratings losses to the new growth
	for (let i = 1; i < oldRows.length; i++) {
		const oldPrev = oldRows[i - 1]!;
		const old = oldRows[i]!;
		const prev = temp.ratings.at(-1)!;
		const row: MinimalPlayerRatings = {
			...helpers.deepCopy(prev),
			season: old.season,
			fuzz: old.fuzz,
			injuryIndex: old.injuryIndex,
		};
		for (const key of RATINGS as string[]) {
			const delta = (old as any)[key] - (oldPrev as any)[key];
			if (Number.isFinite(delta) && delta !== 0) {
				(row as any)[key] = limitRating((prev as any)[key] + delta);
			}
		}
		temp.ratings.push(row);
		await develop(temp, 0);

		// Same rule as an injury: pot can't go up
		if (row.pot > prev.pot) {
			row.pot = prev.pot;
		}
		if (row.pots && prev.pots) {
			for (const pos of Object.keys(row.pots)) {
				if (row.pots[pos] > prev.pots[pos]) {
					row.pots[pos] = prev.pots[pos];
				}
			}
		}
	}

	p.ratings = temp.ratings as typeof p.ratings;
	p.weight = temp.weight;
	await updateValues(p);

	const last = p.ratings.at(-1)!;
	return { before, after: { ovr: last.ovr, pot: last.pot } };
};

export const assertCanRegrowNow = () => {
	if (!g.get("godMode")) {
		throw new Error("Regrow requires God Mode.");
	}
	if (lock.get("gameSim") || lock.get("newPhase")) {
		throw new Error("Wait until the current simulation or phase change ends.");
	}
	if (g.get("phase") < PHASE.PRESEASON) {
		throw new Error("Regrow is not available during this phase.");
	}
	if (getRegrowUsesLeft() <= 0) {
		throw new Error(
			`Regrow has been used ${MAX_REGROWS_PER_SEASON} times this season.`,
		);
	}
};

/** Regrow one player and count the use; both are saved together. */
const regrow = async (pid: number) => {
	assertCanRegrowNow();
	const p = await idb.cache.players.get(pid);
	if (!p) {
		throw new Error("Player not found.");
	}

	const result = await regrowRatings(p);
	await idb.cache.players.put(p);

	const season = g.get("season");
	const uses = g.get("regrowUses");
	await setGameAttributes({
		regrowUses: {
			season,
			count: (uses?.season === season ? uses.count : 0) + 1,
		},
	});

	// Other players' values depend on the league ovr distribution only
	// slightly; refresh it lazily like other God Mode edits.
	local.playerOvrMeanStdStale = true;

	logEvent({
		type: "info",
		text: `God Mode Regrow: <a href="${helpers.leagueUrl([
			"player",
			p.pid,
		])}">${p.firstName} ${p.lastName}</a> redid this season's growth (ovr ${result.before.ovr} → ${result.after.ovr}, pot ${result.before.pot} → ${result.after.pot}).`,
		pids: [p.pid],
		tids: [p.tid],
		showNotification: false,
		saveToDb: true,
	});

	return { ...result, usesLeft: getRegrowUsesLeft() };
};

export default regrow;
