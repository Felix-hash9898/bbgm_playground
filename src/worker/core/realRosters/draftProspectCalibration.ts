import {
	CALIBRATION_CLASSES,
	CALIBRATION_SCHEMA_VERSION,
	CALIBRATION_VERSION,
	COMPACT_CALIBRATION_ROWS,
} from "./draftProspectCalibration.basketball.ts";
import futureDeltaData from "./draftProspectCalibration.2026_2028.json";

export const DRAFT_RATING_KEYS = [
	"hgt",
	"stre",
	"spd",
	"jmp",
	"endu",
	"ins",
	"dnk",
	"ft",
	"fg",
	"tp",
	"diq",
	"oiq",
	"drb",
	"pss",
	"reb",
] as const;

export type DraftRatingKey = (typeof DRAFT_RATING_KEYS)[number];
export type BaseRatings15 = Record<DraftRatingKey, number>;

export type CalibratedProspectEntry = {
	classYear: number;
	name: string;
	ratings: BaseRatings15;
	baseline: BaseRatings15;
	growthBaseline?: BaseRatings15;
	futureDeltas?: Partial<BaseRatings15>;
};

export const FUTURE_DRAFT_CALIBRATION_VERSION = futureDeltaData.version;

export type FutureDraftCalibrationYear = 2026 | 2027 | 2028;

export type FutureDraftCalibrationDelta = Partial<BaseRatings15>;

export type FutureDraftCalibrationEntry = {
	classYear: FutureDraftCalibrationYear;
	baseline: BaseRatings15;
	growthBaseline?: BaseRatings15;
	deltas: FutureDraftCalibrationDelta;
};

const FUTURE_DELTA_MAP = new Map<string, FutureDraftCalibrationEntry>();

for (const year of [2026, 2027, 2028] as const) {
	const classData =
		futureDeltaData.classes[
			String(year) as keyof typeof futureDeltaData.classes
		];
	for (const [srID, deltas] of Object.entries(classData.deltas)) {
		FUTURE_DELTA_MAP.set(srID, {
			classYear: year,
			baseline: classData.baseline[
				srID as keyof typeof classData.baseline
			] as BaseRatings15,
			growthBaseline:
				year === 2026
					? (classData.growthBaseline[
							srID as keyof typeof classData.growthBaseline
						] as BaseRatings15)
					: undefined,
			deltas: deltas as FutureDraftCalibrationDelta,
		});
	}
}

export const getFutureDraftCalibrationDelta = (srID: string | undefined) =>
	srID ? FUTURE_DELTA_MAP.get(srID) : undefined;

export const getFutureDraftCalibrationIds = () => [...FUTURE_DELTA_MAP.keys()];

const tupleToBaseRatings = (vals: readonly number[]): BaseRatings15 => {
	const out = {} as BaseRatings15;
	for (let i = 0; i < DRAFT_RATING_KEYS.length; i++) {
		out[DRAFT_RATING_KEYS[i]!] = vals[i]!;
	}
	return out;
};

const PLAYERS_MAP = new Map<string, CalibratedProspectEntry>();
for (const [
	srID,
	classYear,
	name,
	calVals,
	baseVals,
] of COMPACT_CALIBRATION_ROWS) {
	PLAYERS_MAP.set(srID, {
		classYear,
		name,
		ratings: tupleToBaseRatings(calVals),
		baseline: tupleToBaseRatings(baseVals),
	});
}

export const DRAFT_PROSPECT_CALIBRATION_SCHEMA_VERSION =
	CALIBRATION_SCHEMA_VERSION;
export const DRAFT_PROSPECT_CALIBRATION_VERSION = CALIBRATION_VERSION;
export const DRAFT_PROSPECT_CALIBRATION_CLASSES: readonly number[] =
	CALIBRATION_CLASSES;

// Default true in normal historical leagues; helper setter allows regression/comparison tests to toggle cleanly.
let draftProspectCalibrationEnabled = true;

export const isDraftProspectCalibrationEnabled = () =>
	draftProspectCalibrationEnabled;

export const setDraftProspectCalibrationEnabled = (enabled: boolean) => {
	draftProspectCalibrationEnabled = enabled;
};

export const getCalibratedProspectEntry = (
	srID: string | undefined,
): CalibratedProspectEntry | undefined => {
	if (!srID) {
		return undefined;
	}
	return PLAYERS_MAP.get(srID);
};

export const getCalibratedProspectIds = (): string[] => [...PLAYERS_MAP.keys()];

export const hasSameBaseRatings = (
	a: Partial<Record<DraftRatingKey, number>>,
	b: Partial<Record<DraftRatingKey, number>>,
): boolean => {
	for (const key of DRAFT_RATING_KEYS) {
		if (a[key] !== b[key]) {
			return false;
		}
	}
	return true;
};

/**
 * Overlay calibrated 2018-2025 draft-prospect base ratings onto `ratings`.
 * Returns true if applied (in which case callers should skip `nerfDraftProspect`),
 * while preserving `season`, `fuzz`, `locked`, and all non-base fields.
 */
export const applyDraftProspectCalibration = (
	ratings: Partial<Record<DraftRatingKey, number>>,
	srID: string | undefined,
): boolean => {
	if (!draftProspectCalibrationEnabled) {
		return false;
	}
	const entry = getCalibratedProspectEntry(srID);
	if (!entry) {
		return false;
	}
	for (const key of DRAFT_RATING_KEYS) {
		ratings[key] = entry.ratings[key];
	}
	return true;
};
