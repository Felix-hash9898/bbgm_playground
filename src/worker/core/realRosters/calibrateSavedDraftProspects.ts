import defaultGameAttributes from "../../../common/defaultGameAttributes.ts";
import { isSport, PLAYER, unwrapGameAttribute } from "../../../common/index.ts";
import type {
	GameAttributesLeague,
	MinimalPlayerRatings,
} from "../../../common/types.ts";
import type Cache from "../../db/Cache.ts";
import { idb } from "../../db/index.ts";
import { g, helpers, lock } from "../../util/index.ts";
import type { CapturedOvrMeanStd } from "../capturedContext.ts";
import develop from "../player/develop.ts";
import ovr from "../player/ovr.ts";
import pos from "../player/pos.ts";
import skills from "../player/skills.ts";
import updateOvrMeanStd from "../player/updateOvrMeanStd.ts";
import updateValues from "../player/updateValues.ts";
import {
	type BaseRatings15,
	type CalibratedProspectEntry,
	DRAFT_PROSPECT_CALIBRATION_VERSION,
	DRAFT_RATING_KEYS,
	getCalibratedProspectEntry,
	getCalibratedProspectIds,
	getFutureDraftCalibrationDelta,
	getFutureDraftCalibrationIds,
	FUTURE_DRAFT_CALIBRATION_VERSION,
	hasSameBaseRatings,
} from "./draftProspectCalibration.ts";
import loadDataBasketball, { type Basketball } from "./loadData.basketball.ts";
import nerfDraftProspect from "./nerfDraftProspect.ts";
import setDraftProspectRatingsBasedOnDraftPosition from "./setDraftProspectRatingsBasedOnDraftPosition.ts";

export const CALIBRATION_META_KEY = "draftProspectCalibration";
export const FUTURE_CALIBRATION_META_KEY = "draftProspectCalibration2026_2028";

export type CalibrationBaselineReason =
	| "exact_baseline"
	| "legacy_nerfed_baseline"
	| "legacy_un_nerfed_baseline"
	| "draft_mode_baseline"
	| "force_manual";

export type ProspectCalibrationStatus =
	| "ready"
	| "skipped_already_calibrated"
	| "skipped_locked"
	| "skipped_manual"
	| "skipped_drafted";

export type RollbackConflictReason =
	| "missing_pid"
	| "srID_mismatch"
	| "ratings_row_mismatch"
	| "post_calibration_modified"
	| "invalid_backup_entry";

export type RollbackConflict = {
	pid: number;
	srID: string;
	name: string;
	reason: RollbackConflictReason;
	details?: string;
};

export type RatingDiffEntry = {
	key: (typeof DRAFT_RATING_KEYS)[number];
	before: number;
	after: number;
	delta: number;
};

export type ProspectCalibrationPreviewItem = {
	pid: number;
	srID: string;
	name: string;
	draftYear: number;
	classYear: number;
	status: ProspectCalibrationStatus;
	reason: string;
	oldOvr: number;
	newOvr: number;
	oldPot: number;
	oldSkills: string[];
	newSkills: string[];
	oldPos: string;
	newPos: string;
	computedPos: string;
	fuzz: number;
	diffs: RatingDiffEntry[];
};

export type CalibrationBackupEntry = {
	pid: number;
	srID: string;
	ratingsIndex: number;
	season: number;
	classYear: number;
	fuzz: number;
	baseRatings: BaseRatings15;
	ovr: number;
	pot: number;
	skills: string[];
	pos: string;
	playerPos?: string;
	draft: {
		ovr?: number;
		pot?: number;
		skills: string[];
	};
	values: {
		value: number;
		valueNoPot: number;
		valueFuzz: number;
		valueNoPotFuzz: number;
	};
	// Snapshot of calibrated values written by apply, used to detect post-calibration manual edits on rollback.
	appliedBaseRatings: BaseRatings15;
	appliedOvr: number;
	appliedPot: number;
	appliedSkills: string[];
	appliedPos: string;
	appliedPlayerPos?: string;
	appliedDraft: {
		ovr?: number;
		pot?: number;
		skills: string[];
	};
};

export type StoredCalibrationState = {
	archiveToken: string;
	leagueFingerprint: string;
	lid?: number;
	appliedVersion: string;
	appliedAt: string;
	realDraftRatings: "rookie" | "draft";
	backups: Record<string, CalibrationBackupEntry>;
};

export type CalibrationSummary = {
	calibrationVersion: string;
	leagueSeason: number;
	realDraftRatings: "rookie" | "draft";
	alreadyAppliedVersion?: string;
	totalPlayersInSave: number;
	matchedProspects: number;
	ready: number;
	readyByReason: Record<string, number>;
	skippedAlreadyCalibrated: number;
	skippedLocked: number;
	skippedManual: number;
	skippedDrafted: number;
	hasRollbackBackup: boolean;
	backupCount: number;
};

export type CalibrationPreviewResult = {
	summary: CalibrationSummary;
	items: ProspectCalibrationPreviewItem[];
};

export type CalibrationApplyResult = {
	summary: CalibrationSummary;
	updatedCount: number;
	updatedPids: number[];
	skippedPids: {
		locked: number[];
		manual: number[];
		alreadyCalibrated: number[];
	};
	rollbackManifest: StoredCalibrationState | undefined;
};

export type CalibrationRollbackResult = {
	restoredCount: number;
	restoredPids: number[];
	skippedDraftedPids: number[];
	skippedLockedPids: number[];
	skippedManualPids: number[];
	skippedMismatchedPids: number[];
	conflicts: RollbackConflict[];
	remainingBackupCount: number;
};

export type CalibrationOptions = {
	calibrationVersion?:
		| typeof DRAFT_PROSPECT_CALIBRATION_VERSION
		| typeof FUTURE_DRAFT_CALIBRATION_VERSION;
	forceOverwriteManual?: boolean;
	forceRollbackLocked?: boolean;
	forceRollbackModified?: boolean;
	maxSampleItems?: number;
	basketballData?: Basketball;
};

const getCalibrationMetaKey = (options?: CalibrationOptions) =>
	options?.calibrationVersion === FUTURE_DRAFT_CALIBRATION_VERSION
		? FUTURE_CALIBRATION_META_KEY
		: CALIBRATION_META_KEY;

const getProspectIds = (options?: CalibrationOptions) =>
	options?.calibrationVersion === FUTURE_DRAFT_CALIBRATION_VERSION
		? getFutureDraftCalibrationIds()
		: getCalibratedProspectIds();

const getProspectEntry = (
	srID: string | undefined,
	options?: CalibrationOptions,
) => {
	if (options?.calibrationVersion === FUTURE_DRAFT_CALIBRATION_VERSION) {
		const future = getFutureDraftCalibrationDelta(srID);
		if (!future) {
			return undefined;
		}
		const ratings = { ...future.baseline };
		for (const [key, delta] of Object.entries(future.deltas) as [
			(typeof DRAFT_RATING_KEYS)[number],
			number,
		][]) {
			ratings[key] = helpers.bound(ratings[key] + delta, 0, 100);
		}
		return {
			classYear: future.classYear,
			name: srID ?? "",
			ratings,
			baseline: future.baseline,
			growthBaseline: future.growthBaseline,
			futureDeltas: future.deltas,
		};
	}
	return getCalibratedProspectEntry(srID);
};

export type LeagueFileLike = {
	version?: number;
	startingSeason?: number;
	gameAttributes?:
		| Record<string, unknown>
		| Array<{ key: string; value: unknown }>;
	teams?: Array<{
		disabled?: boolean;
		tid?: number;
		srID?: string;
		abbrev?: string;
		name?: string;
		seasons?: Array<{ pop?: number }>;
	}>;
	players: any[];
};

type CapturedIdbContext = {
	lid: number;
	cache: Cache;
	leagueDB: typeof idb.league;
	season: number;
	phase: number;
};

const calibrationMutationQueues = new WeakMap<Cache, Promise<void>>();

const enqueueCalibrationMutation = async <T>(
	cache: Cache,
	operation: () => Promise<T>,
): Promise<T> => {
	const previous = calibrationMutationQueues.get(cache) ?? Promise.resolve();
	const current = previous.catch(() => {}).then(operation);
	const queued = current.then(
		() => {},
		() => {},
	);
	calibrationMutationQueues.set(cache, queued);
	try {
		return await current;
	} finally {
		if (calibrationMutationQueues.get(cache) === queued) {
			calibrationMutationQueues.delete(cache);
		}
	}
};

const assertLocksClear = () => {
	if (lock.get("gameSim")) {
		throw new Error(
			"Cannot run draft prospect calibration while game simulation is in progress.",
		);
	}
	if (lock.get("newPhase")) {
		throw new Error(
			"Cannot run draft prospect calibration during a season/phase transition.",
		);
	}
	if (lock.get("drafting")) {
		throw new Error(
			"Cannot run draft prospect calibration while a draft is in progress.",
		);
	}
};

const captureIdbContext = (): CapturedIdbContext => {
	if (!idb.cache || !idb.league || !Object.hasOwn(g, "lid")) {
		throw new Error("No active league database is currently loaded.");
	}
	const lid = g.get("lid");
	if (lid === undefined) {
		throw new Error("No active league ID is currently loaded.");
	}
	if (idb.cache._status !== "full") {
		throw new Error("League cache is not fully loaded yet.");
	}
	assertLocksClear();
	return {
		lid,
		cache: idb.cache,
		leagueDB: idb.league,
		season: g.get("season"),
		phase: g.get("phase"),
	};
};

const assertIdbContextStillValid = (ctx: CapturedIdbContext) => {
	if (
		idb.cache !== ctx.cache ||
		idb.league !== ctx.leagueDB ||
		!Object.hasOwn(g, "lid") ||
		g.get("lid") !== ctx.lid
	) {
		throw new Error(
			"Aborted draft prospect calibration: active league changed mid-operation.",
		);
	}
	if (g.get("season") !== ctx.season || g.get("phase") !== ctx.phase) {
		throw new Error(
			"Aborted draft prospect calibration: league season or phase changed mid-operation.",
		);
	}
	assertLocksClear();
};

const generateArchiveToken = (): string => {
	if (typeof globalThis.crypto?.randomUUID === "function") {
		return globalThis.crypto.randomUUID();
	}
	return `${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}`;
};

const fnv1a64 = (input: string): string => {
	let h1 = 0xcbf29ce484222325n;
	const prime = 0x100000001b3n;
	const mask = 0xffffffffffffffffn;
	for (let i = 0; i < input.length; i++) {
		h1 ^= BigInt(input.charCodeAt(i));
		h1 = (h1 * prime) & mask;
	}
	return h1.toString(16).padStart(16, "0");
};

const computeLeagueFingerprint = (
	startingSeason: number,
	teams: Array<{
		tid?: number;
		srID?: string;
		abbrev?: string;
		name?: string;
		seasons?: Array<{ pop?: number }>;
	}>,
	players: any[],
): string => {
	const teamParts = teams
		.map(
			(t) =>
				`${t.tid ?? ""}:${t.srID ?? t.abbrev ?? ""}:${t.name ?? ""}:${t.seasons?.[0]?.pop ?? ""}`,
		)
		.sort();

	// Use attributes invariant across calibration apply/rollback (pid, srID, bornYear, fuzz).
	const playerAnchors = [...players]
		.filter((p) => typeof p.pid === "number")
		.sort((a, b) => a.pid - b.pid)
		.slice(0, 64)
		.map((p) => {
			const r0 = p.ratings?.[0];
			const fuzzStr =
				typeof r0?.fuzz === "number" ? r0.fuzz.toFixed(6) : "none";
			return `${p.pid}:${p.srID ?? ""}:${p.born?.year ?? ""}:${fuzzStr}`;
		});

	return fnv1a64(
		JSON.stringify({
			startingSeason,
			teams: teamParts,
			anchors: playerAnchors,
		}),
	);
};

const pickBaseRatings = (
	r: Partial<Record<(typeof DRAFT_RATING_KEYS)[number], number>>,
): BaseRatings15 => {
	const out = {} as BaseRatings15;
	for (const key of DRAFT_RATING_KEYS) {
		out[key] = Math.round(r[key] ?? 0);
	}
	return out;
};

// Calibration changes only one ratings row, draft-derived fields, and top-level
// values. Keep large read-only histories (stats, injuries, transactions) shared
// while staging; this avoids duplicating years of save history for every match.
const cloneProspectForCalibration = (p: any, ratingsIndex: number) => {
	const ratings = [...p.ratings];
	ratings[ratingsIndex] = { ...ratings[ratingsIndex] };
	return {
		...p,
		ratings,
		draft: p.draft
			? {
					...p.draft,
					skills: [...(p.draft.skills ?? [])],
				}
			: p.draft,
	};
};

const stringArrayEquals = (
	a: readonly string[] | undefined,
	b: readonly string[] | undefined,
): boolean => {
	const aa = a ?? [];
	const bb = b ?? [];
	if (aa.length !== bb.length) {
		return false;
	}
	for (let i = 0; i < aa.length; i++) {
		if (aa[i] !== bb[i]) {
			return false;
		}
	}
	return true;
};

const computeUniformNonHgtShift = (
	current: Partial<Record<(typeof DRAFT_RATING_KEYS)[number], number>>,
	baseline: BaseRatings15,
): number | undefined => {
	if (current.hgt !== baseline.hgt) {
		return undefined;
	}
	let inferredDelta: number | undefined;
	for (const key of DRAFT_RATING_KEYS) {
		if (key === "hgt") {
			continue;
		}
		const val = current[key];
		if (typeof val !== "number") {
			return undefined;
		}
		const base = baseline[key];
		if (val > 0 && val < 100) {
			const delta = val - base;
			if (inferredDelta === undefined) {
				inferredDelta = delta;
			} else if (inferredDelta !== delta) {
				return undefined;
			}
		}
	}
	if (inferredDelta === undefined || Math.abs(inferredDelta) > 25) {
		return undefined;
	}
	for (const key of DRAFT_RATING_KEYS) {
		if (key === "hgt") {
			continue;
		}
		const expected = helpers.bound(baseline[key] + inferredDelta, 0, 100);
		if (current[key] !== expected) {
			return undefined;
		}
	}
	return inferredDelta;
};

const resolveTargetAndBaseline = (
	p: any,
	r: any,
	entry: CalibratedProspectEntry,
	realDraftRatings: "rookie" | "draft",
	bios?: Basketball["bios"],
) => {
	const bio = p.srID && bios ? bios[p.srID] : undefined;
	const age =
		(r.season ?? p.draft?.year ?? entry.classYear) - (p.born?.year ?? 2000);
	const draftBio =
		bio ??
		(p.draft?.round > 0
			? { draftRound: p.draft.round, draftPick: p.draft.pick }
			: undefined);

	const targetRatings: BaseRatings15 = entry.futureDeltas
		? pickBaseRatings(r)
		: { ...entry.ratings };
	if (entry.futureDeltas) {
		for (const [key, delta] of Object.entries(entry.futureDeltas) as [
			(typeof DRAFT_RATING_KEYS)[number],
			number,
		][]) {
			targetRatings[key] = helpers.bound((r[key] ?? 0) + delta, 0, 100);
		}
		return {
			targetRatings,
			expectedBaseline: { ...entry.baseline },
			bio: undefined,
		};
	}
	if (realDraftRatings === "draft" && draftBio) {
		setDraftProspectRatingsBasedOnDraftPosition(targetRatings, age, draftBio);
	}

	const expectedBaseline: BaseRatings15 = { ...entry.baseline };
	if (realDraftRatings === "draft" && draftBio) {
		setDraftProspectRatingsBasedOnDraftPosition(
			expectedBaseline,
			age,
			draftBio,
		);
	}

	return { targetRatings, expectedBaseline, bio };
};

const classifyProspect = (
	p: any,
	r: any,
	entry: CalibratedProspectEntry,
	realDraftRatings: "rookie" | "draft",
	bios: Basketball["bios"] | undefined,
	options?: CalibrationOptions,
	storedState?: StoredCalibrationState,
): {
	status: ProspectCalibrationStatus;
	reason: string;
	targetRatings: BaseRatings15;
} => {
	const { targetRatings, expectedBaseline } = resolveTargetAndBaseline(
		p,
		r,
		entry,
		realDraftRatings,
		bios,
	);
	if (entry.futureDeltas) {
		const backup = storedState?.backups[String(p.pid)];
		if (backup) {
			return hasSameBaseRatings(r, backup.appliedBaseRatings)
				? {
						status: "skipped_already_calibrated",
						reason: "future_overlay_backup",
						targetRatings,
					}
				: {
						status: "skipped_manual",
						reason: "future_overlay_post_apply_edit",
						targetRatings,
					};
		}
		if (r.locked) {
			return {
				status: "skipped_locked",
				reason: "ratings_locked",
				targetRatings,
			};
		}
		const first = p.ratings?.[0];
		const baselineVerified =
			first && hasSameBaseRatings(first, expectedBaseline);
		const draftYearVerified = p.draft?.year === entry.classYear;
		const historyVerified =
			draftYearVerified &&
			(entry.classYear === 2026
				? baselineVerified &&
					entry.growthBaseline !== undefined &&
					p.ratings?.length === 2 &&
					p.ratings[1]?.season === 2027 &&
					r.season === 2027 &&
					hasSameBaseRatings(r, entry.growthBaseline)
				: baselineVerified &&
					p.ratings?.length === 1 &&
					r.season === entry.classYear);
		if (!historyVerified) {
			return {
				status: "skipped_manual",
				reason: "future_baseline_or_growth_history_mismatch",
				targetRatings,
			};
		}
		return {
			status: hasSameBaseRatings(r, targetRatings)
				? "skipped_already_calibrated"
				: "ready",
			reason:
				entry.classYear === 2026
					? "verified_growth_delta_overlay"
					: "exact_future_baseline",
			targetRatings,
		};
	}

	if (hasSameBaseRatings(r, targetRatings)) {
		return {
			status: "skipped_already_calibrated",
			reason: "matches_calibrated_target",
			targetRatings,
		};
	}

	if (r.locked) {
		return {
			status: "skipped_locked",
			reason: "ratings_locked",
			targetRatings,
		};
	}

	if (hasSameBaseRatings(r, expectedBaseline)) {
		return {
			status: "ready",
			reason:
				realDraftRatings === "draft" ? "draft_mode_baseline" : "exact_baseline",
			targetRatings,
		};
	}

	// Only accept exact legacy nerfDraftProspect delta on classYear 2025 draftRatingsAlreadySet boundary cases.
	if (realDraftRatings === "rookie" && entry.classYear === 2025) {
		const legacyNerfed: BaseRatings15 = { ...entry.baseline };
		nerfDraftProspect(legacyNerfed);
		if (hasSameBaseRatings(r, legacyNerfed)) {
			return {
				status: "ready",
				reason: "legacy_nerfed_baseline",
				targetRatings,
			};
		}

		const legacyUnNerfed: BaseRatings15 = {
			...entry.baseline,
			endu: helpers.bound(entry.baseline.endu + 5, 0, 100),
			diq: helpers.bound(entry.baseline.diq + 4, 0, 100),
			oiq: helpers.bound(entry.baseline.oiq + 4, 0, 100),
		};
		if (hasSameBaseRatings(r, legacyUnNerfed)) {
			return {
				status: "ready",
				reason: "legacy_un_nerfed_baseline",
				targetRatings,
			};
		}
	}

	if (options?.forceOverwriteManual) {
		return {
			status: "ready",
			reason: "force_manual",
			targetRatings,
		};
	}

	const uniformShift = computeUniformNonHgtShift(r, entry.baseline);
	return {
		status: "skipped_manual",
		reason:
			uniformShift !== undefined && uniformShift !== 0
				? "uniform_shift_unverified"
				: "manual_ratings_modified",
		targetRatings,
	};
};

const computeDiffs = (
	current: Partial<Record<(typeof DRAFT_RATING_KEYS)[number], number>>,
	target: BaseRatings15,
): RatingDiffEntry[] => {
	const diffs: RatingDiffEntry[] = [];
	for (const key of DRAFT_RATING_KEYS) {
		const before = Math.round(current[key] ?? 0);
		const after = target[key];
		if (before !== after) {
			diffs.push({ key, before, after, delta: after - before });
		}
	}
	return diffs;
};

const createBackupEntry = (
	beforePlayer: any,
	beforeRatings: any,
	afterPlayer: any,
	afterRatings: any,
	ratingsIndex: number,
	classYear: number,
): CalibrationBackupEntry => ({
	pid: beforePlayer.pid,
	srID: beforePlayer.srID,
	ratingsIndex,
	season: beforeRatings.season,
	classYear,
	fuzz: beforeRatings.fuzz ?? 0,
	baseRatings: pickBaseRatings(beforeRatings),
	ovr: beforeRatings.ovr,
	pot: beforeRatings.pot,
	skills: Array.isArray(beforeRatings.skills) ? [...beforeRatings.skills] : [],
	pos: beforeRatings.pos,
	playerPos:
		typeof beforePlayer.pos === "string" ? beforePlayer.pos : undefined,
	draft: {
		ovr: beforePlayer.draft?.ovr,
		pot: beforePlayer.draft?.pot,
		skills: Array.isArray(beforePlayer.draft?.skills)
			? [...beforePlayer.draft.skills]
			: [],
	},
	values: {
		value: beforePlayer.value ?? 0,
		valueNoPot: beforePlayer.valueNoPot ?? 0,
		valueFuzz: beforePlayer.valueFuzz ?? 0,
		valueNoPotFuzz: beforePlayer.valueNoPotFuzz ?? 0,
	},
	appliedBaseRatings: pickBaseRatings(afterRatings),
	appliedOvr: afterRatings.ovr,
	appliedPot: afterRatings.pot,
	appliedSkills: Array.isArray(afterRatings.skills)
		? [...afterRatings.skills]
		: [],
	appliedPos: afterRatings.pos,
	appliedPlayerPos:
		typeof afterPlayer.pos === "string" ? afterPlayer.pos : undefined,
	appliedDraft: {
		ovr: afterPlayer.draft?.ovr,
		pot: afterPlayer.draft?.pot,
		skills: Array.isArray(afterPlayer.draft?.skills)
			? [...afterPlayer.draft.skills]
			: [],
	},
});

const readGameAttrFromObject = (
	ga: LeagueFileLike["gameAttributes"],
	key: string,
): unknown => {
	if (!ga) {
		return undefined;
	}
	if (Array.isArray(ga)) {
		return ga.find((row) => row.key === key)?.value;
	}
	return ga[key];
};

const writeGameAttrOnObject = (
	ga: LeagueFileLike["gameAttributes"] | undefined,
	key: string,
	value: unknown,
): Record<string, unknown> | Array<{ key: string; value: unknown }> => {
	if (Array.isArray(ga)) {
		const idx = ga.findIndex((row) => row.key === key);
		if (value === undefined) {
			if (idx >= 0) {
				ga.splice(idx, 1);
			}
		} else if (idx >= 0) {
			ga[idx] = { key, value };
		} else {
			ga.push({ key, value });
		}
		return ga;
	}
	const target = ga ?? {};
	if (value === undefined) {
		delete target[key];
	} else {
		target[key] = value;
	}
	return target;
};

const unwrapFromLeagueObj = <K extends keyof GameAttributesLeague>(
	leagueObj: LeagueFileLike,
	key: K,
): GameAttributesLeague[K] => {
	const raw = readGameAttrFromObject(leagueObj.gameAttributes, key);
	const rawWithDefault = raw !== undefined ? raw : defaultGameAttributes[key];
	return unwrapGameAttribute({ [key]: rawWithDefault } as any, key);
};

const withLeagueObjGlobals = async <T>(
	leagueObj: LeagueFileLike,
	fn: () => Promise<T>,
): Promise<T> => {
	const savedEntries = new Map<string, { existed: boolean; value: unknown }>();
	const backupKey = (key: string) => {
		if (!savedEntries.has(key)) {
			savedEntries.set(key, {
				existed: Object.hasOwn(g, key),
				value: (g as any)[key],
			});
		}
	};

	const season = Number(unwrapFromLeagueObj(leagueObj, "season") ?? 2018);
	const numActiveTeams = Array.isArray(leagueObj.teams)
		? leagueObj.teams.filter((t) => !t.disabled).length
		: Number(unwrapFromLeagueObj(leagueObj, "numActiveTeams") ?? 30);

	const attrsToSet: Partial<Record<keyof GameAttributesLeague, unknown>> = {
		season,
		phase: unwrapFromLeagueObj(leagueObj, "phase") ?? 0,
		repeatSeason: unwrapFromLeagueObj(leagueObj, "repeatSeason") ?? {
			type: "none",
		},
		numActiveTeams,
		rpdPot: unwrapFromLeagueObj(leagueObj, "rpdPot") ?? false,
		realPlayerDeterminism:
			unwrapFromLeagueObj(leagueObj, "realPlayerDeterminism") ?? 0,
		realDraftRatings:
			unwrapFromLeagueObj(leagueObj, "realDraftRatings") ?? "rookie",
	};

	for (const [k, v] of Object.entries(attrsToSet)) {
		backupKey(k);
		(g as any)[k] = v;
	}

	try {
		return await fn();
	} finally {
		for (const [k, prev] of savedEntries.entries()) {
			if (prev.existed) {
				(g as any)[k] = prev.value;
			} else {
				delete (g as any)[k];
			}
		}
	}
};

type StorageAdapter = {
	getAllPlayers: () => Promise<any[]>;
	getTeams: () => Promise<any[]>;
	getStartingSeason: () => number;
	getLid: () => number | undefined;
	getState: () => Promise<StoredCalibrationState | undefined>;
	commitPlayersAndState: (
		stagedPlayers: any[],
		state: StoredCalibrationState | undefined,
		preCommitOriginals: any[],
		preCommitState: StoredCalibrationState | undefined,
	) => Promise<void>;
	assertContextValid?: () => void;
	getLeagueSeason: () => number;
	getRealDraftRatings: () => "rookie" | "draft";
	getOvrMeanStd: () => CapturedOvrMeanStd | undefined;
	getCacheForValues: () => any;
};

const summarizePlayers = (
	players: any[],
	state: StoredCalibrationState | undefined,
	realDraftRatings: "rookie" | "draft",
	leagueSeason: number,
	bios: Basketball["bios"] | undefined,
	options?: CalibrationOptions,
): CalibrationPreviewResult => {
	const targetSet = new Set(getProspectIds(options));
	const readyByReason: Record<string, number> = {};
	const items: ProspectCalibrationPreviewItem[] = [];

	let matchedProspects = 0;
	let ready = 0;
	let skippedAlreadyCalibrated = 0;
	let skippedLocked = 0;
	let skippedManual = 0;
	let skippedDrafted = 0;

	for (const p of players) {
		if (!p.real || !p.srID || !targetSet.has(p.srID)) {
			continue;
		}
		const entry = getProspectEntry(p.srID, options);
		if (!entry) {
			continue;
		}
		if (p.tid !== PLAYER.UNDRAFTED && !entry.futureDeltas) {
			skippedDrafted += 1;
			continue;
		}
		const r = p.ratings?.at(-1);
		if (!r) {
			continue;
		}

		matchedProspects += 1;
		const { status, reason, targetRatings } = classifyProspect(
			p,
			r,
			entry,
			realDraftRatings,
			bios,
			options,
			state,
		);

		if (status === "ready") {
			ready += 1;
			readyByReason[reason] = (readyByReason[reason] ?? 0) + 1;
		} else if (status === "skipped_already_calibrated") {
			skippedAlreadyCalibrated += 1;
		} else if (status === "skipped_locked") {
			skippedLocked += 1;
		} else if (status === "skipped_manual") {
			skippedManual += 1;
		}

		const simRatings: MinimalPlayerRatings = { ...r, ...targetRatings };
		const newOvr = ovr(simRatings);
		const newSkills = skills(simRatings);
		const computedPos = pos(simRatings);
		const newPos = typeof p.pos === "string" ? p.pos : computedPos;

		items.push({
			pid: p.pid,
			srID: p.srID,
			name: p.name ?? entry.name,
			draftYear: p.draft?.year ?? entry.classYear,
			classYear: entry.classYear,
			status,
			reason,
			oldOvr: r.ovr,
			newOvr,
			oldPot: r.pot,
			oldSkills: Array.isArray(r.skills) ? [...r.skills] : [],
			newSkills,
			oldPos: r.pos,
			newPos,
			computedPos,
			fuzz: r.fuzz ?? 0,
			diffs: computeDiffs(r, targetRatings),
		});
	}

	const maxItems = options?.maxSampleItems;
	const sortedItems = items.sort(
		(a, b) =>
			a.draftYear - b.draftYear ||
			Math.abs(b.newOvr - b.oldOvr) - Math.abs(a.newOvr - a.oldOvr),
	);

	return {
		summary: {
			calibrationVersion:
				options?.calibrationVersion ?? DRAFT_PROSPECT_CALIBRATION_VERSION,
			leagueSeason,
			realDraftRatings,
			alreadyAppliedVersion: state?.appliedVersion,
			totalPlayersInSave: players.length,
			matchedProspects,
			ready,
			readyByReason,
			skippedAlreadyCalibrated,
			skippedLocked,
			skippedManual,
			skippedDrafted,
			hasRollbackBackup:
				state !== undefined && Object.keys(state.backups).length > 0,
			backupCount: state ? Object.keys(state.backups).length : 0,
		},
		items:
			maxItems !== undefined ? sortedItems.slice(0, maxItems) : sortedItems,
	};
};

const runPreviewCore = async (
	adapter: StorageAdapter,
	options?: CalibrationOptions,
): Promise<CalibrationPreviewResult> => {
	if (!isSport("basketball")) {
		throw new Error(
			"Draft prospect calibration is only supported for basketball.",
		);
	}
	const players = await adapter.getAllPlayers();
	const state = await adapter.getState();
	const realDraftRatings = adapter.getRealDraftRatings();
	const leagueSeason = adapter.getLeagueSeason();

	let bios = options?.basketballData?.bios;
	if (realDraftRatings === "draft" && !bios) {
		bios = (await loadDataBasketball()).bios;
	}

	return summarizePlayers(
		players,
		state,
		realDraftRatings,
		leagueSeason,
		bios,
		options,
	);
};

const runApplyCore = async (
	adapter: StorageAdapter,
	options?: CalibrationOptions,
): Promise<CalibrationApplyResult> => {
	if (!isSport("basketball")) {
		throw new Error(
			"Draft prospect calibration is only supported for basketball.",
		);
	}
	adapter.assertContextValid?.();

	const targetSet = new Set(getProspectIds(options));
	const players = await adapter.getAllPlayers();
	const teams = await adapter.getTeams();
	const startingSeason = adapter.getStartingSeason();
	const currentFingerprint = computeLeagueFingerprint(
		startingSeason,
		teams,
		players,
	);
	const currentLid = adapter.getLid();
	const realDraftRatings = adapter.getRealDraftRatings();
	const leagueSeason = adapter.getLeagueSeason();

	let bios = options?.basketballData?.bios;
	if (realDraftRatings === "draft" && !bios) {
		bios = (await loadDataBasketball()).bios;
	}
	adapter.assertContextValid?.();

	const existingState = await adapter.getState();
	const backups: Record<string, CalibrationBackupEntry> = existingState
		? helpers.deepCopy(existingState.backups)
		: {};

	const updatedPids: number[] = [];
	const skippedPids = {
		locked: [] as number[],
		manual: [] as number[],
		alreadyCalibrated: [] as number[],
	};

	const ovrMeanStd = adapter.getOvrMeanStd();
	const cache = adapter.getCacheForValues();

	const stagedUpdates: { original: any; updated: any }[] = [];

	// Stage all recomputations on cloned copies BEFORE any live state mutation.
	for (const p of players) {
		adapter.assertContextValid?.();

		if (!p.real || !p.srID || !targetSet.has(p.srID)) {
			continue;
		}
		const entry = getProspectEntry(p.srID, options);
		if (!entry || (p.tid !== PLAYER.UNDRAFTED && !entry.futureDeltas)) {
			continue;
		}
		const rIdx = (p.ratings?.length ?? 0) - 1;
		if (rIdx < 0) {
			continue;
		}
		const r = p.ratings[rIdx];

		const { status, targetRatings } = classifyProspect(
			p,
			r,
			entry,
			realDraftRatings,
			bios,
			options,
			existingState,
		);

		if (status === "skipped_locked") {
			skippedPids.locked.push(p.pid);
			continue;
		}
		if (status === "skipped_manual") {
			skippedPids.manual.push(p.pid);
			continue;
		}
		if (status === "skipped_already_calibrated") {
			skippedPids.alreadyCalibrated.push(p.pid);
			continue;
		}

		const staged = cloneProspectForCalibration(p, rIdx);
		const stagedR = staged.ratings[rIdx];
		for (const key of DRAFT_RATING_KEYS) {
			stagedR[key] = targetRatings[key];
		}

		await develop(staged, 0);
		if (ovrMeanStd) {
			await updateValues(staged, cache, { ovrMeanStd });
		} else {
			await updateValues(staged, cache);
		}

		const pidKey = String(p.pid);
		if (!backups[pidKey]) {
			backups[pidKey] = createBackupEntry(
				p,
				r,
				staged,
				stagedR,
				rIdx,
				entry.classYear,
			);
		}

		stagedUpdates.push({ original: p, updated: staged });
		updatedPids.push(p.pid);
	}

	adapter.assertContextValid?.();

	let savedState: StoredCalibrationState | undefined = existingState;
	if (stagedUpdates.length > 0) {
		savedState = {
			archiveToken: existingState?.archiveToken ?? generateArchiveToken(),
			leagueFingerprint: existingState?.leagueFingerprint ?? currentFingerprint,
			lid: existingState?.lid ?? currentLid,
			appliedVersion:
				options?.calibrationVersion ?? DRAFT_PROSPECT_CALIBRATION_VERSION,
			appliedAt: existingState?.appliedAt ?? new Date().toISOString(),
			realDraftRatings,
			backups,
		};
		await adapter.commitPlayersAndState(
			stagedUpdates.map((item) => item.updated),
			savedState,
			stagedUpdates.map((item) => item.original),
			existingState,
		);
	}

	const finalPlayers = await adapter.getAllPlayers();
	const preview = summarizePlayers(
		finalPlayers,
		savedState,
		realDraftRatings,
		leagueSeason,
		bios,
		options,
	);
	return {
		summary: preview.summary,
		updatedCount: updatedPids.length,
		updatedPids,
		skippedPids,
		rollbackManifest: savedState ? helpers.deepCopy(savedState) : undefined,
	};
};

const validateRollbackOwnership = (
	existingState: StoredCalibrationState | undefined,
	manifest: StoredCalibrationState | undefined,
	currentFingerprint: string,
	currentLid: number | undefined,
): StoredCalibrationState | undefined => {
	if (manifest !== undefined) {
		if (!existingState) {
			throw new Error(
				"Rollback rejected: supplied manifest does not belong to this uncalibrated save.",
			);
		}
		if (
			!manifest.archiveToken ||
			manifest.archiveToken !== existingState.archiveToken
		) {
			throw new Error(
				"Rollback rejected: supplied manifest archiveToken does not match this save.",
			);
		}
		if (
			manifest.leagueFingerprint &&
			manifest.leagueFingerprint !== currentFingerprint
		) {
			throw new Error(
				"Rollback rejected: supplied manifest league fingerprint does not match this save.",
			);
		}
		if (
			manifest.lid !== undefined &&
			currentLid !== undefined &&
			manifest.lid !== currentLid
		) {
			throw new Error(
				"Rollback rejected: supplied manifest belongs to a different league ID.",
			);
		}
	}

	const stateToUse = manifest ?? existingState;
	if (!stateToUse) {
		return undefined;
	}

	if (
		stateToUse.leagueFingerprint &&
		stateToUse.leagueFingerprint !== currentFingerprint
	) {
		throw new Error(
			"Rollback rejected: stored calibration backup belongs to a different save archive.",
		);
	}
	if (
		stateToUse.lid !== undefined &&
		currentLid !== undefined &&
		stateToUse.lid !== currentLid
	) {
		throw new Error(
			"Rollback rejected: stored calibration backup belongs to a different league ID.",
		);
	}

	return stateToUse;
};

const detectPostCalibrationEdits = (
	p: any,
	r: any,
	entry: CalibrationBackupEntry,
): string | undefined => {
	if (!entry.appliedBaseRatings) {
		return "missing_applied_snapshot";
	}
	if (!hasSameBaseRatings(r, entry.appliedBaseRatings)) {
		const changed = DRAFT_RATING_KEYS.filter(
			(k) => r[k] !== entry.appliedBaseRatings[k],
		);
		return `base_ratings_edited:${changed.join(",")}`;
	}
	if (r.ovr !== entry.appliedOvr) {
		return `ovr_edited:${entry.appliedOvr}->${r.ovr}`;
	}
	if (r.pot !== entry.appliedPot) {
		return `pot_edited:${entry.appliedPot}->${r.pot}`;
	}
	if (r.pos !== entry.appliedPos || p.pos !== entry.appliedPlayerPos) {
		return "pos_edited";
	}
	if (!stringArrayEquals(r.skills, entry.appliedSkills)) {
		return "skills_edited";
	}
	if (
		p.draft?.ovr !== entry.appliedDraft?.ovr ||
		p.draft?.pot !== entry.appliedDraft?.pot ||
		!stringArrayEquals(p.draft?.skills, entry.appliedDraft?.skills)
	) {
		return "draft_metadata_edited";
	}
	return undefined;
};

const runRollbackCore = async (
	adapter: StorageAdapter,
	manifest?: StoredCalibrationState,
	options?: CalibrationOptions,
): Promise<CalibrationRollbackResult> => {
	if (!isSport("basketball")) {
		throw new Error(
			"Draft prospect calibration is only supported for basketball.",
		);
	}
	adapter.assertContextValid?.();

	const players = await adapter.getAllPlayers();
	const teams = await adapter.getTeams();
	const startingSeason = adapter.getStartingSeason();
	const currentFingerprint = computeLeagueFingerprint(
		startingSeason,
		teams,
		players,
	);
	const currentLid = adapter.getLid();
	const existingState = await adapter.getState();

	const stateToUse = validateRollbackOwnership(
		existingState,
		manifest,
		currentFingerprint,
		currentLid,
	);

	if (!stateToUse || Object.keys(stateToUse.backups).length === 0) {
		return {
			restoredCount: 0,
			restoredPids: [],
			skippedDraftedPids: [],
			skippedLockedPids: [],
			skippedManualPids: [],
			skippedMismatchedPids: [],
			conflicts: [],
			remainingBackupCount: 0,
		};
	}

	const byPid = new Map<number, any>();
	for (const p of players) {
		byPid.set(p.pid, p);
	}

	const restoredPids: number[] = [];
	const skippedDraftedPids: number[] = [];
	const skippedLockedPids: number[] = [];
	const skippedManualPids: number[] = [];
	const skippedMismatchedPids: number[] = [];
	const conflicts: RollbackConflict[] = [];
	const remainingBackups: Record<string, CalibrationBackupEntry> =
		helpers.deepCopy(existingState?.backups ?? stateToUse.backups);

	const ovrMeanStd = adapter.getOvrMeanStd();
	const cache = adapter.getCacheForValues();
	const stagedRestores: { original: any; restored: any }[] = [];

	for (const [pidKey, entry] of Object.entries(stateToUse.backups)) {
		adapter.assertContextValid?.();

		const p = byPid.get(entry.pid);
		if (!p) {
			skippedMismatchedPids.push(entry.pid);
			conflicts.push({
				pid: entry.pid,
				srID: entry.srID,
				name: entry.srID,
				reason: "missing_pid",
				details: `PID ${entry.pid} no longer exists in save`,
			});
			continue;
		}
		if (p.srID !== entry.srID) {
			skippedMismatchedPids.push(entry.pid);
			conflicts.push({
				pid: entry.pid,
				srID: entry.srID,
				name: p.name ?? entry.srID,
				reason: "srID_mismatch",
				details: `Expected srID "${entry.srID}" but found "${p.srID}"`,
			});
			continue;
		}
		// Never silently fall back to p.ratings.at(-1): require exact row index & season match.
		const r = Array.isArray(p.ratings)
			? p.ratings[entry.ratingsIndex]
			: undefined;
		if (!r || r.season !== entry.season) {
			skippedMismatchedPids.push(entry.pid);
			conflicts.push({
				pid: entry.pid,
				srID: entry.srID,
				name: p.name ?? entry.srID,
				reason: "ratings_row_mismatch",
				details: `Expected ratings[${entry.ratingsIndex}].season=${entry.season}, found ${r ? r.season : "missing"}`,
			});
			continue;
		}
		if (p.tid !== PLAYER.UNDRAFTED && entry.classYear < 2026) {
			skippedDraftedPids.push(p.pid);
			continue;
		}
		if (r.locked && !options?.forceRollbackLocked) {
			skippedLockedPids.push(p.pid);
			continue;
		}

		const manualEditDetail = detectPostCalibrationEdits(p, r, entry);
		if (manualEditDetail && !options?.forceRollbackModified) {
			skippedManualPids.push(p.pid);
			conflicts.push({
				pid: p.pid,
				srID: p.srID,
				name: p.name ?? entry.srID,
				reason:
					manualEditDetail === "missing_applied_snapshot"
						? "invalid_backup_entry"
						: "post_calibration_modified",
				details: manualEditDetail,
			});
			continue;
		}

		const restored = cloneProspectForCalibration(p, entry.ratingsIndex);
		const restoredR = restored.ratings[entry.ratingsIndex];
		for (const key of DRAFT_RATING_KEYS) {
			restoredR[key] = entry.baseRatings[key];
		}
		restoredR.ovr = entry.ovr;
		restoredR.pot = entry.pot;
		restoredR.skills = [...entry.skills];
		restoredR.pos = entry.pos;
		if (entry.playerPos !== undefined) {
			restored.pos = entry.playerPos;
		} else {
			delete restored.pos;
		}
		if (restored.draft) {
			if (entry.draft.ovr !== undefined) {
				restored.draft.ovr = entry.draft.ovr;
			}
			if (entry.draft.pot !== undefined) {
				restored.draft.pot = entry.draft.pot;
			}
			restored.draft.skills = [...entry.draft.skills];
		}

		if ((restoredR.fuzz ?? 0) === entry.fuzz) {
			restored.value = entry.values.value;
			restored.valueNoPot = entry.values.valueNoPot;
			restored.valueFuzz = entry.values.valueFuzz;
			restored.valueNoPotFuzz = entry.values.valueNoPotFuzz;
		} else if (ovrMeanStd) {
			await updateValues(restored, cache, { ovrMeanStd });
		} else {
			await updateValues(restored, cache);
		}

		stagedRestores.push({ original: p, restored });
		restoredPids.push(p.pid);
		delete remainingBackups[pidKey];
	}

	adapter.assertContextValid?.();

	const remainingCount = Object.keys(remainingBackups).length;
	if (stagedRestores.length > 0) {
		const nextState: StoredCalibrationState | undefined =
			remainingCount === 0
				? undefined
				: {
						...stateToUse,
						backups: remainingBackups,
					};
		await adapter.commitPlayersAndState(
			stagedRestores.map((item) => item.restored),
			nextState,
			stagedRestores.map((item) => item.original),
			existingState,
		);
	}

	return {
		restoredCount: restoredPids.length,
		restoredPids,
		skippedDraftedPids,
		skippedLockedPids,
		skippedManualPids,
		skippedMismatchedPids,
		conflicts,
		remainingBackupCount: remainingCount,
	};
};

const createIdbAdapter = (
	ctx: CapturedIdbContext,
	options?: CalibrationOptions,
): StorageAdapter => {
	const metaKey = getCalibrationMetaKey(options);
	let cachedTeams: any[] | undefined;
	return {
		getAllPlayers: () => ctx.cache.players.getAll(),
		getTeams: async () => {
			if (!cachedTeams) {
				cachedTeams = await ctx.cache.teams.getAll();
			}
			return cachedTeams;
		},
		getStartingSeason: () =>
			Object.hasOwn(g, "startingSeason")
				? (g.get("startingSeason") ?? ctx.season)
				: ctx.season,
		getLid: () => ctx.lid,
		getState: async () => {
			const row = await ctx.cache.gameAttributes.get(metaKey);
			return row?.value as StoredCalibrationState | undefined;
		},
		assertContextValid: () => assertIdbContextStillValid(ctx),
		commitPlayersAndState: async (
			stagedPlayers,
			nextState,
			preCommitOriginals,
			preCommitState,
		) => {
			assertIdbContextStillValid(ctx);
			const releaseAutoFlush = ctx.cache.pauseAutoFlush();
			let mutationStarted = false;
			try {
				mutationStarted = true;
				if (stagedPlayers.length > 0) {
					await ctx.cache.players.putAll(stagedPlayers);
				}
				if (nextState === undefined) {
					await ctx.cache.gameAttributes.delete(metaKey);
					delete (g as any)[metaKey];
				} else {
					await ctx.cache.gameAttributes.put({
						key: metaKey,
						value: nextState,
					});
					g.setWithoutSavingToDB(metaKey as any, nextState as any);
				}

				await ctx.cache.flush(["players", "gameAttributes"], {
					league: ctx.leagueDB,
					updateLastPlayed: false,
				});
			} catch (error) {
				if (
					mutationStarted &&
					idb.cache === ctx.cache &&
					idb.league === ctx.leagueDB
				) {
					try {
						if (preCommitOriginals.length > 0) {
							await ctx.cache.players.putAll(preCommitOriginals);
						}
						if (preCommitState === undefined) {
							await ctx.cache.gameAttributes.delete(metaKey);
							delete (g as any)[metaKey];
						} else {
							await ctx.cache.gameAttributes.put({
								key: metaKey,
								value: preCommitState,
							});
							g.setWithoutSavingToDB(metaKey as any, preCommitState as any);
						}
						await ctx.cache.flush(["players", "gameAttributes"], {
							league: ctx.leagueDB,
							updateLastPlayed: false,
						});
					} catch {
						// Best-effort cache/DB restoration; original error still surfaces.
					}
				}
				throw error;
			} finally {
				releaseAutoFlush();
			}
		},
		getLeagueSeason: () => ctx.season,
		getRealDraftRatings: () => g.get("realDraftRatings") ?? "rookie",
		getOvrMeanStd: () => undefined,
		getCacheForValues: () => ctx.cache,
	};
};

const createLeagueObjectAdapter = (
	leagueObj: LeagueFileLike,
	options?: CalibrationOptions,
): StorageAdapter => {
	const metaKey = getCalibrationMetaKey(options);
	const fakeCache: any = {
		players: {
			indexGetAll: async (_index: string, range: [number, number]) => {
				const [lo, hi] = range;
				return leagueObj.players.filter(
					(p) => typeof p.tid === "number" && p.tid >= lo && p.tid <= hi,
				);
			},
		},
	};
	const ovrMeanStd: CapturedOvrMeanStd = {
		playerOvrMean: 50,
		playerOvrStd: 10,
		playerOvrMeanStdStale: true,
	};

	let primed = false;
	return {
		getAllPlayers: async () => {
			if (!primed) {
				await updateOvrMeanStd(fakeCache, ovrMeanStd);
				primed = true;
			}
			return leagueObj.players;
		},
		getTeams: async () => leagueObj.teams ?? [],
		getStartingSeason: () =>
			Number(
				leagueObj.startingSeason ??
					unwrapFromLeagueObj(leagueObj, "startingSeason") ??
					unwrapFromLeagueObj(leagueObj, "season") ??
					2018,
			),
		getLid: () => undefined,
		getState: async () =>
			readGameAttrFromObject(leagueObj.gameAttributes, metaKey) as
				| StoredCalibrationState
				| undefined,
		commitPlayersAndState: async (
			stagedPlayers,
			nextState,
			preCommitOriginals,
			preCommitState,
		) => {
			const originalRefs = new Map<number, { idx: number; snapshot: any }>();
			for (let i = 0; i < leagueObj.players.length; i++) {
				const pid = leagueObj.players[i]?.pid;
				if (typeof pid === "number") {
					originalRefs.set(pid, {
						idx: i,
						snapshot: preCommitOriginals.find((o) => o.pid === pid),
					});
				}
			}
			try {
				for (const updated of stagedPlayers) {
					const found = originalRefs.get(updated.pid);
					if (found) {
						const target = leagueObj.players[found.idx];
						for (const key of Object.keys(target)) {
							if (!Object.hasOwn(updated, key)) {
								delete target[key];
							}
						}
						Object.assign(target, updated);
					}
				}
				leagueObj.gameAttributes = writeGameAttrOnObject(
					leagueObj.gameAttributes,
					metaKey,
					nextState,
				);
			} catch (error) {
				for (const [, found] of originalRefs) {
					if (found.snapshot) {
						const target = leagueObj.players[found.idx];
						for (const key of Object.keys(target)) {
							if (!Object.hasOwn(found.snapshot, key)) {
								delete target[key];
							}
						}
						Object.assign(target, found.snapshot);
					}
				}
				leagueObj.gameAttributes = writeGameAttrOnObject(
					leagueObj.gameAttributes,
					metaKey,
					preCommitState,
				);
				throw error;
			}
		},
		getLeagueSeason: () =>
			Number(
				unwrapFromLeagueObj(leagueObj, "season") ??
					leagueObj.startingSeason ??
					2018,
			),
		getRealDraftRatings: () =>
			(unwrapFromLeagueObj(leagueObj, "realDraftRatings") as
				| "rookie"
				| "draft") ?? "rookie",
		getOvrMeanStd: () => ovrMeanStd,
		getCacheForValues: () => fakeCache,
	};
};

// --- Live IndexedDB league APIs (Worker & UI) ---

export const previewSavedDraftProspectCalibrationInLeague = async (
	options?: CalibrationOptions,
) => {
	const ctx = captureIdbContext();
	return runPreviewCore(createIdbAdapter(ctx, options), options);
};

export const applySavedDraftProspectCalibrationInLeague = async (
	options?: CalibrationOptions,
) => {
	const ctx = captureIdbContext();
	return enqueueCalibrationMutation(ctx.cache, () => {
		assertIdbContextStillValid(ctx);
		return runApplyCore(createIdbAdapter(ctx, options), options);
	});
};

export const rollbackSavedDraftProspectCalibrationInLeague = async (
	manifest?: StoredCalibrationState,
	options?: CalibrationOptions,
) => {
	const ctx = captureIdbContext();
	return enqueueCalibrationMutation(ctx.cache, () => {
		assertIdbContextStillValid(ctx);
		return runRollbackCore(createIdbAdapter(ctx, options), manifest, options);
	});
};

// --- In-memory / exported LeagueFile APIs (CLI tools & save migration) ---

export const previewLeagueObjectDraftCalibration = (
	leagueObj: LeagueFileLike,
	options?: CalibrationOptions,
) =>
	withLeagueObjGlobals(leagueObj, () =>
		runPreviewCore(createLeagueObjectAdapter(leagueObj, options), options),
	);

export const applyLeagueObjectDraftCalibration = (
	leagueObj: LeagueFileLike,
	options?: CalibrationOptions,
) =>
	withLeagueObjGlobals(leagueObj, () =>
		runApplyCore(createLeagueObjectAdapter(leagueObj, options), options),
	);

export const rollbackLeagueObjectDraftCalibration = (
	leagueObj: LeagueFileLike,
	manifest?: StoredCalibrationState,
	options?: CalibrationOptions,
) =>
	withLeagueObjGlobals(leagueObj, () =>
		runRollbackCore(
			createLeagueObjectAdapter(leagueObj, options),
			manifest,
			options,
		),
	);
