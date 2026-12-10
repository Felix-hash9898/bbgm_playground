# 2018–2025 Draft Class Calibration & Integration (`2018-2025-v1`)

## Overview
- **Version:** `2018-2025-v1` (frozen after controlled GameSim + multi-seed 10-season league validation)
- **Scope:** All 918 real NBA draft prospects across the 2018–2025 classes (`[106, 138, 101, 141, 99, 109, 110, 114]`)
- **Adjustment Footprint:** 703 players calibrated (1,934 attribute changes); 215 players unchanged (`v1 == original`)

Key V2/V3 distortions corrected before freezing `2018-2025-v1`:
1. **Fringe / Limited-Evidence Inflation:** Prevented indiscriminate `+diq` / `+pss` / `+drb` / `+oiq` bumps on low-OVR non-first-rounders and capped the inflated `2021` low-minute `45–48` cluster, preventing 266 -> 547 doubling of `>=40 OVR` prospects.
2. **Engine Composite Protection:** Preserved `shootingMidRange` floors against extreme `-fg` drops, constrained `fg`/`oiq`/`ins`/`pss` shifts that distorted `turnovers` composites, reverted unproven `+tp` boosts on `< 2.0 3PA/36` prospects, and moderated extreme `endu` cuts.
3. **Physical / Archetype Fixes Kept:** Preserved genuine physical/archetype fixes (e.g., `williro04`, `robinmi01`, `diallha01`, `edeyza01`, `holmgch01`, `thompam01`, `thompau01`, `castlst01`, `dilliro01`).

## Simulation Validation Summary

### Controlled GameSim (`original` vs `v2` vs `v3_candidate` vs `final`, 60 games × 2 seeds)
| Arm | `rot >= 12m` | `rot >= 18m` | Mean MPG | Team PPG | TS% | 3PAr | MidR |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `original` | 140 | 100 | 4.23 | 103.4 | 53.36% | 28.0% | 21.2% |
| `v2` | 205 | 143 | 6.30 | 103.2 | 53.21% | 28.1% | 20.8% |
| `v3_candidate` | 205 | 144 | 6.35 | 102.9 | 53.07% | 28.1% | 20.8% |
| `final (2018-2025-v1)` | 165 | 121 | 5.07 | 103.1 | 53.14% | 27.9% | 20.9% |

### Full 10-Season League Simulation (`2018 -> 2028 preseason`, 8 consecutive classes drafted)
- **`RPD = 0` (3 paired seeds: `201801, 201802, 201803`, Season 2028 means):**
  - `original`: Active mean `52.37` (`>=55`: 290.7, `>=65`: 65.0) | FA mean `40.85` (`>=45`: 47.3, `>=50`: 15.0) | Macro PPG `107.67`, TS `54.15%`
  - `v2`: Active mean `54.44` (`>=55`: 335.0, `>=65`: 96.3) | FA mean `44.86` (`>=45`: 94.0, `>=50`: 48.7) | Macro PPG `108.56`, TS `54.52%`
  - `v3_candidate`: Active mean `54.21` (`>=55`: 334.7, `>=65`: 95.3) | FA mean `45.16` (`>=45`: 87.3, `>=50`: 48.3) | Macro PPG `108.30`, TS `54.39%`
  - `final (2018-2025-v1)`: Active mean `53.22` (`>=55`: 312.3, `>=65`: 78.0) | FA mean `40.88` (`>=45`: 50.7, `>=50`: 16.0) | Macro PPG `107.98`, TS `54.23%`
- **`RPD = 0.5` (2 paired seeds: `201801, 201802`, Season 2028 means):**
  - `original`: Active mean `49.70` (`>=55`: 205.0, `>=65`: 28.5) | FA mean `38.75` (`>=45`: 23.0, `>=50`: 6.5) | Macro PPG `106.43`, TS `53.63%`
  - `final (2018-2025-v1)`: Active mean `49.58` (`>=55`: 205.0, `>=65`: 30.0) | FA mean `38.15` (`>=45`: 19.0, `>=50`: 2.5) | Macro PPG `106.60`, TS `53.66%`

## Permanent Game Integration
- **Versioned Overlay Layer:**
  - `src/worker/core/realRosters/draftProspectCalibration.basketball.json`
  - `src/worker/core/realRosters/draftProspectCalibration.basketball.ts`
  - `src/worker/core/realRosters/draftProspectCalibration.ts`
- **Entry Points Hooked:**
  - `formatPlayerFactory.ts` (covers `getDraftProspects`, new historical leagues, `addDraftProspects`, `updateRandomDebutsForever`, `initRandomDebutsForRandomPlayersLeague`, and `importPlayersGetReal` draft prospects): overlays calibrated 15 base ratings and skips `nerfDraftProspect` (preserving `realDraftRatings === "draft"` scaling afterward).
  - `getLeague.ts`: Random Debuts initial prospect re-hydration (`randomDebuts: true`) and post-draft same-season rookie / delayed-entrant initialization (`applyRookieContractAndFixRatings` for `phase > PHASE.DRAFT`).
- **Isolation Guarantees:** `data/real-player-data.basketball.json`, historical NBA season ratings, RPD targets (`developSeason.ts`), GameSim, aging/growth mechanics, non-2018–2025 classes, and `tools/update-real-player-data.mjs` are untouched. Future official RPD updates will not overwrite the overlay.

## Existing-Save Batch Calibration & Rollback

### Core Features (`src/worker/core/realRosters/calibrateSavedDraftProspects.ts`)
- **Target Matching:** Only updates `tid === PLAYER.UNDRAFTED` real prospects matching `2018-2025-v1` (drafted/signed/retired and non-target players stay untouched).
- **Preserved State:** Keeps `pid`, `born.year`, `stats`, `awards`, `injuries`, `draft.year` / draft ownership, and existing scouting `fuzz` intact.
- **Native Recomputation:** Calls BBGM's native `develop(p, 0)` (`ovr`, `monteCarloPot`, `skills`, `pos`, `draft.ovr`/`pot`/`skills`) and `updateValues(p)` (`value`, `valueNoPot`, `valueFuzz`, `valueNoPotFuzz`).
- **Safety Controls:** Skips `locked` ratings and manually modified prospects (recognizes exact baselines, legacy pre-2025 nerfed rows like `hinsobl01`/`jonesda06`, `"draft"`-mode position shifts, and uniform RPD shifts), supports read-only preview, idempotent re-runs, and lossless in-save rollback.

### Option 1: In-Game UI
Open **Tools -> Danger Zone -> 2018-2025 Draft Class Calibration**:
1. Click **Preview Calibration** to inspect ready / already-calibrated / locked / manually modified counts.
2. Click **Apply Calibration** to update eligible undrafted prospects in place (stores rollback backup in `gameAttributes.draftProspectCalibration`).
3. Click **Rollback Calibration** to restore pre-calibration ratings, derived fields, values, and draft metadata for undrafted prospects.

### Option 2: CLI Tool on Copied Archives (`.json` / `.json.gz`)
Always run on a **copy** of your save (never modify unique archives in `real_saves/` directly):
```bash
# Preview only (read-only)
node tools/calibrate-draft-save.mjs --mode preview --input /path/to/save_copy.json.gz

# Apply calibration into a new file and save an external rollback manifest
node tools/calibrate-draft-save.mjs --mode apply --input /path/to/save_copy.json.gz --out /path/to/save_copy.calibrated.json.gz --manifest /path/to/save_copy.rollback.json

# Roll back from the calibrated file (reads internal backup or optional --manifest)
node tools/calibrate-draft-save.mjs --mode rollback --input /path/to/save_copy.calibrated.json.gz --out /path/to/save_copy.restored.json.gz
```

## Standalone Deliverables (`analysis/draft-class-calibration/deliverables/`)
- `draft_classes/2018.json` .. `draft_classes/2025.json`: 8 standalone UTF-8 (no BOM) draft-class JSONs with native BBGM derived fields recomputed, ready to upload via **Draft Scouting -> Upload Draft Class** (`handleUploadedDraftClass`).
- `calibration_changelog_2018_2025.csv`: Per-player diff log (`orig_ovr`, `v2_ovr`, `v3_ovr`, `final_ovr`, modified attributes, evidence tags, and audit reasons).
- `calibration_summary.json`: Class-by-class player counts and OVR distributions.
