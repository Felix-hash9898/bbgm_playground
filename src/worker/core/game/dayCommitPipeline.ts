import type { CacheMutationCheckpoint } from "../../db/Cache.ts";
import { idb } from "../../db/index.ts";
import { beginGameDayNotifications } from "../../util/logEvent.ts";

// In-order pipelining of game-day commits.
//
// A day's writes are queued in one transaction; the next day may then run
// while that transaction commits. Nothing about the queued day reaches the UI
// (results, notifications, status) until it is durable, so everything shown is
// still durable. The day after it is simulated exactly as it would be
// sequentially: same order, same random draws. If the queued commit fails,
// every later in-memory change is rolled back with it and the error is thrown,
// as a sequential failure of that day would.
//
// Between two days, records are captured by a "gap" checkpoint. If nothing is
// written in the gap, the next day adopts it as its own checkpoint. Otherwise
// the queued day is settled first, matching the sequential order in which the
// gap's writes land on durable state.

type Notifications = ReturnType<typeof beginGameDayNotifications>;

type PendingDay = {
	durable: Promise<void>;
	checkpoint: CacheMutationCheckpoint;
	notifications: Notifications;
	gap: CacheMutationCheckpoint;
	gapNotifications: Notifications;
	restoreAfterFailure: () => Promise<void>;
	releaseAutoFlush: () => void;
	resolveBarrier: () => void;
};

let pending: PendingDay | undefined;

export const hasPendingDayCommit = () => pending !== undefined;

export const queuePendingDay = ({
	durable,
	checkpoint,
	notifications,
	restoreAfterFailure,
	releaseAutoFlush,
	gameDaySeason,
}: {
	durable: Promise<void>;
	checkpoint: CacheMutationCheckpoint;
	notifications: Notifications;
	restoreAfterFailure: () => Promise<void>;
	releaseAutoFlush: () => void;
	gameDaySeason: number | undefined;
}) => {
	if (pending) {
		throw new Error("Only one game day commit can be pending");
	}
	const cache = idb.cache;
	checkpoint.seal();
	notifications.seal();
	let resolveBarrier!: () => void;
	cache._pipelineBarrier = new Promise<void>((resolve) => {
		resolveBarrier = resolve;
	});
	const barrier = cache._pipelineBarrier;
	pending = {
		durable,
		checkpoint,
		notifications,
		gap: cache.beginMutationCheckpoint(gameDaySeason),
		gapNotifications: beginGameDayNotifications(),
		restoreAfterFailure,
		releaseAutoFlush,
		resolveBarrier: () => {
			if (cache._pipelineBarrier === barrier) {
				cache._pipelineBarrier = undefined;
			}
			resolveBarrier();
		},
	};
};

const failPending = async (p: PendingDay) => {
	p.checkpoint.rollback();
	p.notifications.rollback();
	idb.cache._restoreFailedInFlight();
	try {
		await p.restoreAfterFailure();
	} finally {
		p.releaseAutoFlush();
		p.resolveBarrier();
	}
};

const succeedPending = async (p: PendingDay) => {
	p.releaseAutoFlush();
	p.resolveBarrier();
	await p.notifications.commit();
};

// The settlement in progress, so a concurrent drain waits for it instead of
// returning while the queued day is still undecided. Its owner reports errors.
let settling: Promise<unknown> | undefined;

const trackSettling = async <T>(run: () => Promise<T>): Promise<T> => {
	const promise = run();
	const tracked = promise.then(
		() => {},
		() => {},
	);
	settling = tracked;
	try {
		return await promise;
	} finally {
		if (settling === tracked) {
			settling = undefined;
		}
	}
};

const waitForSettling = async () => {
	while (settling) {
		await settling;
	}
};

const waitDurable = async (p: PendingDay) => {
	try {
		await p.durable;
		return { ok: true as const };
	} catch (error) {
		return { ok: false as const, error };
	}
};

// Settle the queued day, including the gap after it. Throws the commit error
// after rolling everything back to the last durable state.
export const drainDayCommit = async () => {
	const p = pending;
	if (!p) {
		// Another caller may be settling the queued day right now.
		await waitForSettling();
		return;
	}
	pending = undefined;
	await trackSettling(async () => {
		const outcome = await waitDurable(p);
		if (!outcome.ok) {
			p.gap.rollback();
			p.gapNotifications.rollback();
			await failPending(p);
			throw outcome.error;
		}
		p.gap.commit();
		await succeedPending(p);
		await p.gapNotifications.commit();
	});
};

export type AdoptedGap = {
	checkpoint: CacheMutationCheckpoint;
	notifications: Notifications;
	// Wait for the previous day. On success its notifications are shown. On
	// failure the caller must first roll back its own checkpoint, then call
	// rollbackPrevious.
	settlePrevious: () => Promise<
		{ ok: true } | { ok: false; error: unknown; rollbackPrevious: () => Promise<void> }
	>;
};

// For the next pipelined day: take over the gap checkpoint when nothing was
// written in the gap; otherwise settle the queued day first.
export const adoptPendingGap = async (): Promise<AdoptedGap | undefined> => {
	const p = pending;
	if (!p) {
		return undefined;
	}
	if (p.gap.mutated()) {
		await drainDayCommit();
		return undefined;
	}
	pending = undefined;
	let settled = false;
	return {
		checkpoint: p.gap,
		notifications: p.gapNotifications,
		settlePrevious: async () => {
			if (settled) {
				return { ok: true };
			}
			settled = true;
			return await trackSettling(async () => {
				const outcome = await waitDurable(p);
				if (!outcome.ok) {
					return {
						ok: false as const,
						error: outcome.error,
						rollbackPrevious: () => failPending(p),
					};
				}
				await succeedPending(p);
				return { ok: true as const };
			});
		},
	};
};
