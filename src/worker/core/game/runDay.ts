import { isSport } from "../../../common/index.ts";
import { idb } from "../../db/index.ts";
import { g, local, lock } from "../../util/index.ts";
import { beginGameDayNotifications } from "../../util/logEvent.ts";
import {
	adoptPendingGap,
	type AdoptedGap,
	drainDayCommit,
	queuePendingDay,
} from "./dayCommitPipeline.ts";

// Reuse the Cache journal already used by phase changes. Each completed day is
// durable before it is published to the UI; a failed day can be retried in place.
//
// With pipeline, the day's writes are queued and runDay returns before they are
// durable; see dayCommitPipeline.ts. The caller must then call drainDayCommit
// before publishing the day or ending the simulation.
const runDay = async <T>(
	operation: () => Promise<T>,
	statsDay = false,
	overlapCommit?: (baseDone: Promise<unknown>) => Promise<void>,
	pipeline = false,
): Promise<T> => {
	const cache = idb.cache;
	const pipelined = pipeline && statsDay && isSport("basketball");
	let adopted: AdoptedGap | undefined;
	if (pipelined) {
		adopted = await adoptPendingGap();
	} else {
		await drainDayCommit();
	}
	const releaseAutoFlush = cache.pauseAutoFlush();
	let releaseOnExit = true;
	let checkpoint: ReturnType<typeof cache.beginMutationCheckpoint> | undefined;
	let notifications: ReturnType<typeof beginGameDayNotifications> | undefined;
	const stopGameSim = lock.get("stopGameSim");
	const playingUntilEndOfRound = local.playingUntilEndOfRound;
	const restoreLocal = async () => {
		local.playingUntilEndOfRound = playingUntilEndOfRound;
		local.seasonLeaders = undefined;
		local.minFractionDiffs = undefined;
		local.liveSimRatingsStatsPopoverPlayers = undefined;
		try {
			await lock.set("stopGameSim", stopGameSim);
		} catch (cleanupError) {
			console.error("Failed to restore simulation stop flag", cleanupError);
		}
	};
	try {
		if (adopted) {
			checkpoint = adopted.checkpoint;
			notifications = adopted.notifications;
		} else {
			// A timer may already have entered flush before the pause. Drain that
			// transaction before taking snapshots or mutating its referenced records.
			await cache._flushPromise;
			checkpoint = cache.beginMutationCheckpoint(
				statsDay && isSport("basketball") ? g.get("season") : undefined,
			);
			notifications = beginGameDayNotifications();
		}
		const result = await operation();
		if (adopted) {
			// The previous day must be durable before this day's writes are queued.
			const outcome = await adopted.settlePrevious();
			adopted = undefined;
			if (!outcome.ok) {
				checkpoint.rollback();
				notifications.rollback();
				checkpoint = undefined;
				await restoreLocal();
				await outcome.rollbackPrevious();
				throw outcome.error;
			}
		}
		cache._metaUpdatePending = true;
		if (pipelined) {
			const queued = await cache.flush(undefined, {
				checkpointToCommit: checkpoint,
				updateLastPlayed: false,
				overlapCommit,
				deferDurable: true,
			});
			if (queued) {
				queuePendingDay({
					durable: queued.durable,
					checkpoint,
					notifications,
					restoreAfterFailure: restoreLocal,
					releaseAutoFlush,
					gameDaySeason: g.get("season"),
				});
				releaseOnExit = false;
				checkpoint = undefined;
				return result;
			}
		} else {
			await cache.flush(undefined, {
				checkpointToCommit: checkpoint,
				updateLastPlayed: false,
				overlapCommit,
			});
		}
		checkpoint.commit();
		checkpoint = undefined;
		await notifications.commit();
		return result;
	} catch (error) {
		if (checkpoint) {
			checkpoint.rollback();
			notifications?.rollback();
			await restoreLocal();
		}
		if (adopted) {
			// This day failed while the previous one was still committing.
			const outcome = await adopted.settlePrevious();
			if (!outcome.ok) {
				try {
					await outcome.rollbackPrevious();
				} catch (cleanupError) {
					console.error("Failed to roll back the previous game day", cleanupError);
				}
			}
		}
		throw error;
	} finally {
		if (releaseOnExit) {
			releaseAutoFlush();
		}
	}
};

export { drainDayCommit };

export default runDay;
