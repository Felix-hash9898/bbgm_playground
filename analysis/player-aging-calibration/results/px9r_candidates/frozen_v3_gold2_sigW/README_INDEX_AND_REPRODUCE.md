# PX9r Growth Freeze Package: `V3_gold2_sigW`

- **Frozen Candidate**: `V3_gold2_sigW` (Smooth Sigmoid OVR Relief, `sigCenter=58.0, sigScale=2.2, ovrRelief=0.85`)
- **Production Rollback Baseline**: `PX9r_MAIN` (`growth-g9-final-20261210` formula preserved as `developPXBaseline` in `src/worker/core/player/developSeasonPX9r.basketball.ts`)
- **Research Branch**: `research/px9r-cand-20261213` (`/tmp/bbgm-px9r-cand-20261213`)
- **Commit Structure**:
  1. **Archive Pack Commit**: Freezes reports, CSVs, JSON config, experiment index, and reproduction scripts under `analysis/player-aging-calibration/`.
  2. **Standalone Rollback-able Growth Integration Commit**: Modifies ONLY `src/worker/core/player/developSeasonPX9r.basketball.ts` and `src/worker/core/player/developSeasonPX9r.basketball.test.ts` (zero changes to `Draft`, `OVR`, `Retirement`, `GameSim`, UI, or existing saves; reversible with a single `git revert` or toggling `USE_V3_GOLD2_SIGW = false`).

---

## 1. Archive Contents

| Artifact | Purpose | Path |
|---|---|---|
| Final Decision & `ovrRelief` Report | Full ablation (`Gold2` vs `NoRelRaw` vs `NoRel58` vs `sig20` vs `sigW`), holdout seeds, GO verdict | [OVRR_AND_ECOSYSTEM_FINAL_REPORT.md](../OVRR_AND_ECOSYSTEM_FINAL_REPORT.md) |
| Global V3 Diagnosis & Selection Report | Macro/micro/Box-Score evolution from `AB_S3v2` to `V3_gold1`/`V3_gold2` | [GLOBAL_V3_FINAL_REPORT.md](../GLOBAL_V3_FINAL_REPORT.md) |
| Candidate R&D Report (A/B/P) | Earlier Batch 1–3 history & persistence ablation | [RESULTS_CANDIDATES.md](../RESULTS_CANDIDATES.md) |
| Legacy Summary | Earlier `AB_P2v2` selection memo (superseded by Global V3) | [FINAL_SELECTION_AND_VERIFICATION.md](../FINAL_SELECTION_AND_VERIFICATION.md) |
| Frozen Config JSON | Exact parameter literal for `V3_gold2_sigW` | [v3_gold2_sigW_config.json](v3_gold2_sigW_config.json) |
| Full OVR Tier Stats CSV | `<35..80+` fine buckets separated by save group (`real_2026`, `random_2026`, `real_2011`, `combined_5cells`, `ablation_3cells`) | [full_ovr_tier_stats.csv](full_ovr_tier_stats.csv) |
| Per-Archive Results CSV | All 8 cells × tested arms (`n_lt40..n_70p`, `yr15_19_60p`, `rot_38p`, `rot_40p`, `st63_60`, `st25`, `ge8y_50`, `wp_sd`) | [per_archive_results.csv](per_archive_results.csv) |
| Experiment Inventory CSV | Manifest of all **130** 20-season `.json.gz` archives across Batches 1–6 | [experiment_archive_inventory.csv](experiment_archive_inventory.csv) |

---

## 2. Cloud Experiment Index (`Felix-hash9898/bbgm_playground`)

| Batch | Workflow File | Scope | Archives |
|---|---|---|---:|
| Diag | `.github/workflows/px9r-diag.yml` | Baselines `PX9r_MAIN`, `OLD_MAIN` across real/random seeds (`2026`, `2011`, FD) | 20 |
| Cand 1–3 | `.github/workflows/px9r-cand-batch{1,2,3}.yml` | `A1–A3`, `B_only`, `AB_S1–S3v2`, `AB_P1–P2v2`, `ABC_26_bal`, `AB_P2_iid` (20 each) | 60 |
| Cand 4 | `.github/workflows/px9r-cand-batch4.yml` | Global V3 Batch 4 (`V3_physA2`, `V3_mod`, `V3_clean2` × 6 cells) | 18 |
| Cand 5 | `.github/workflows/px9r-cand-batch5.yml` | V3 Gold Polish (`V3_gold1`, `V3_gold2` × 6 cells) | 12 |
| Cand 6 | `.github/workflows/px9r-cand-batch6.yml` | `ovrRelief` Ablations (`NoRelRaw`, `NoRel58`, `sig20`, `sigW`) + Unseen Holdouts (`202691`, `91`) | 20 |
| **Total** | | **Locally archived full 20-season `.json.gz` leagues** | **130** |

---

## 3. Reproduction Methods

### A. Formal Typecheck, Build, & Unit/Save/POT/Regrow Verification
```bash
node --run pre-test
node --run lint-ts
node --run build
npx eslint src/worker/core/player/developSeasonPX9r.basketball.ts src/worker/core/player/developSeasonPX9r.basketball.test.ts
node node_modules/vitest/vitest.mjs run --project basketball --maxWorkers=1 --no-file-parallelism src/worker/core/player/developSeasonPX9r.basketball.test.ts
node node_modules/vitest/vitest.mjs run --project basketball --maxWorkers=1 --no-file-parallelism src/worker/core/player/regrow.test.ts
```

### B. Bit-for-Bit Batch 6 Parity Verification
```bash
# Compares integrated developSeasonPX9r.basketball.ts vs patch_cand.mjs V3_gold2_sigW output
node --experimental-strip-types analysis/player-aging-calibration/scripts/px9r_cand/verify_patch_parity.mjs
```

### C. Fast Trajectory Screening (`144` leagues in ~10s) & Full-Engine Cloud Analysis
```bash
# Fast trajectory ablation (requires /tmp/px9r-cand-fixture.json)
node --experimental-strip-types analysis/player-aging-calibration/scripts/px9r_cand/screen_ovr_relief.mjs

# Re-run Batch 6 + Holdout full evaluation & frozen CSV exports (requires downloaded /tmp/px9r-*-data/*.json.gz)
/path/to/venv/bin/python analysis/player-aging-calibration/scripts/px9r_cand/eval_batch6_complete.py
/path/to/venv/bin/python analysis/player-aging-calibration/scripts/px9r_cand/export_frozen_archives.py
```

### D. Instant Rollback Procedure
- **Commit-level rollback**: `git revert <integration_commit_sha>` cleanly restores `developSeasonPX9r.basketball.ts` to `PX9r_MAIN` without touching any other module or archive.
- **In-file baseline retention**: `developPXBaseline` inside `src/worker/core/player/developSeasonPX9r.basketball.ts` preserves the original `PX9r` (`growth-g9-final-20261210`) function unchanged, and can be switched immediately by setting `USE_V3_GOLD2_SIGW = false`.
