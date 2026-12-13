# 2026–2028 Draft Calibration: independent review

## Source freeze

- Research source: `Felix-hash9898/bbgm-research-archive`, commit `358dfaf71b48c80260d9c6b658bd07c4de640cbf`.
- Current candidate version: `2026-2028-v0.2-delta1`; source candidate v0.2 remains **not frozen**.
- Local source exports: 2026 draft-class export `BBGM_draft_class_League_13_2026-2.json` (Dec 12 snapshot), 2027 and 2028 draft-class exports, and `BBGM_League_13_2027_regular_season_22-10.json.gz` (season 2027, after the 2026 cohort acquired a second ratings row).
- The complete source `baseline/`, v0.2 candidate, patch, identity, evidence, and validation files are retained beside this review. Original source exports were read only.
- The 2027 season export is save version 70, starting season 2019, regular season phase. Its filesystem modification time is Dec 12, 2026 at 23:59:53.972 ET; the save contains no internal export timestamp. The original gzip and the disposable copy used for acceptance had matching SHA-256 `26c0250106e5cbffa19fdf08bbdccb738bcbb7eaed5281a6a43667e35ccce630` before and after the test.

## Identity and source audit

The v0.2 patches contain 70, 51, and 38 identities in 2026, 2027, and 2028. All patch `srID`s match the corresponding baseline exports and each baseline `draft.year`; there are no cross-class duplicate IDs or zero-delta patch entries. The generator now fails on unmatched IDs, wrong-year matches, and duplicate IDs. Every patch identity has a nonzero delta (398, 170, and 124 attribute changes). The 2026 export has 71 players, so one player has no calibration patch. The separate 2026 actual-draft profile file has cross-year and unresolved identities; none of those profiles are automatically imported or treated as an approved identity.

The archived source manifest itself says the source audit was incomplete and original native extraction was pending. The per-class v0.2 records also state that no native GameSim, PX9r, or native import acceptance had been run. They include legacy growth approximations and provisional boards, which are not substitutes for engine results.

## Growth-aware overlay

League 13’s 2027 export has a 2026 and a 2027 ratings row for its 2026 cohort. The runtime data stores both the original 2026 baseline and the observed 2027 post-growth ratings for every 2026 prospect with a nonzero candidate delta. Preview and Apply require the first row and the current second row to match those source values, the exact season sequence, the correct `draft.year`, and a 2027 league season. Any different current row is skipped as manually changed or unverified. Apply adds only the candidate's per-attribute delta to the already-grown row, clamps to the native 0–100 rating bounds, and does not call Growth. It recomputes ratings-derived attributes through the native `develop` and `updateValues` path. The current Playground source routes growth through `developSeasonPX9r.basketball.ts` (`growth-g9-final-20261210`); this review preserves the observed export rows and does not replay G9.

The full export contains 1,823 players and all 159 candidate identities: 70 players with `draft.year=2026`, two ratings rows for seasons 2026/2027, and active team assignments; 51 players with `draft.year=2027` and one 2027 row; and 38 players with `draft.year=2028` and one 2028 row. The 2027/2028 candidates remain undrafted. The exact runtime baseline checks matched all three groups.

An independent full-cohort audit caught and fixed an integration defect: the first implementation initialized the 2026 target row from the original draft-day ratings, which reset unadjusted attributes that had changed during Growth G9. The overlay now starts from the verified current 2027 ratings row and adds each selected delta to that row. The 159-player acceptance asserts all 15 attributes against that rule, including unchanged attributes.

In the same League 13 export, the 2027 and 2028 candidates have one row matching their own class-year baseline; they are staged only when that exact one-row state is present. Their development status is not inferred from the approximate future-growth experiments in the source archive.

The calibration is exposed only as a separately selected Danger Zone version, with its own game-attribute backup key. The existing 2018–2025 version and its 2018–2025 native draft-day hook remain independent. Future candidates are not added to global native draft-day ratings.

The accepted 2018–2025 release used controlled multi-seed GameSim, a paired 10-season league test, cohort/distribution gates, and review of role/rotation and composite effects. It rejected prior versions for fringe-player inflation and unproven rating changes that distorted shooting, turnovers, and physical archetypes. Those gates carry forward here; current v0.2 aggregate OVR lifts and approximate legacy-growth projections cannot satisfy them.

## Implementation and checks

- Preview, Apply, Rollback, saved-version state, and idempotency are version-scoped.
- Matching is by `srID`; existing PID, team, contract, stats, awards, injuries, salaries, and draft identity are retained. Native derived values are recomputed where the player is still undrafted. Post-Apply changes cause rollback to skip that player unless the existing explicit force option is used.
- Apply and Rollback stage a shallow player copy containing a copied ratings array/current row and draft-derived fields. Large read-only stats and injury histories are shared while staging; the operation still commits the complete batch only after every candidate has been recomputed.
- `draftProspectCalibration.integration.test.ts`: 15 tests pass, including 2026 post-growth delta overlay, refusal of a changed 2026 growth row, exact 2027/2028 baselines, independent metadata, repeat-Apply, and Rollback preservation.
- `draftCalibration.copy.acceptance.test.ts`: three tests pass. The source-derived 159-player cohort verifies Preview, Apply, all 15 base attributes, protected metadata, repeat-Apply, and Rollback. An opt-in run against the full League 13 copy also passed: 1,823 save players, 159/159 ready, 159 applied, repeat Apply 0, and 159 rolled back. Results are retained in `validation/league13-copy-acceptance.json`; the source archive was never written.
- `native-rating-audit.test.ts`: current engine formulas were run for all 159 nonzero-delta players. Within those edited subsets, OVR means changed 42.66→46.31 (2026, +3.66), 36.96→38.96 (2027, +2.00), and 37.21→38.95 (2028, +1.74). There were 19/6/7 players with native OVR increases of at least 5, and 16/12/10 calculated position changes. The 2026 OVR figures use the observed post-Growth row; these are edited-player subsets, not full-cohort means.
- The accepted 2018–2025 modified-player baseline averaged +1.14 OVR, with +5-or-more OVR changes on 56/703 players (8.0%). Current future edited subsets are higher: +5-or-more on 19/70 (27.1%), 6/51 (11.8%), and 7/38 (18.4%). Class stages and evidence frames differ, so this is a warning gate rather than an automatic rating correction. It confirms v0.2 is not distribution-validated.
- Notable native-formula outliers need source review before freezing: `dp_2028_nikola_kusturica` rises 26→47 OVR and changes calculated position SG→F; `dp_2026_morez_johnson_jr` rises 39→53; `dp_2027_tyran_stokes` rises 41→55. The v0.2 evidence does not establish that these are wrong, but the scale and sparse-source caveats mean this smoke audit cannot approve them.
- `native-gamesim-smoke.test.ts`: 36 paired native games across one real candidate per class, three fixed seeds, fixed-minutes and native auto-rotation modes. The Aday Mara sample is +9 OVR after calibration; the other representatives gain +2 OVR each. Three-game production deltas vary by seed, so the smoke does not establish class-wide player or team effects. Results are retained in `validation/native-gamesim-smoke.json`.
- `future-gamesim-cohort.test.ts`: a paired 30-team controlled GameSim harness for all 159 modified prospects, both fixed and native auto rotation. Its local one-round/one-seed smoke passed and detected different rotation effects by mode. It is explicitly not the planned 8-round, two-seed Actions run; current metrics are too noisy for calibration decisions.
- `future-league-readiness.test.ts`: native 2027 roster preflight passes with 30 active teams, 567 players, and 159/159 candidates ready (70 verified post-G9 overlays and 89 exact future baselines). It does not advance the league or establish long-term impact. The validation report is `analysis/draft-class-calibration-2026-2028/validation/future-league-readiness.json`.
- `developSeasonPX9r.basketball.test.ts`: 4 current G9 routing, determinism, and regrowth tests pass. These protect the Growth G9 implementation; they do not replay the League 13 cohort or replace long-run growth calibration.
- ESLint passes on all six changed TS/TSX files; the analysis smoke scripts live under an existing ESLint-ignored research path.
- Full TypeScript checking exceeded the local Node heap limit. No Actions cohort GameSim, G9 multi-season replay, full class talent-distribution assessment, paired 10-season league simulation, or long-term impact result is complete. The GitHub API currently reports zero workflow runs on the research archive branch; the available connector is read-only for workflow dispatch, local `gh` credentials are invalid, and direct Git network access previously failed DNS. These remain release gates, not evidence of pass.

## Decision

This is a source-traceable, growth-safe **candidate integration**, not an approved global calibration. It may be Previewed on League 13 or applied to a disposable copy for review. The full copied-save Apply/Rollback gate now passes. Do not describe it as native-simulation validated or frozen until cloud cohort GameSim, Growth G9 multi-season, and long-term league checks pass. No source or active save was directly Applied.

## In-game review

On a duplicated save, open **Tools → Danger Zone → 2026-2028 Draft Class Calibration (v0.2 candidate)** and use **Preview Calibration** first. Confirm the version and eligible rows match the save state before choosing **Apply Calibration**. The UI stores an independent future-calibration backup; **Rollback Calibration** restores rows that have not been manually changed since Apply. This candidate is not included in global native draft-day ratings. Do not Apply it to the only copy of a save while the full GameSim and long-term gates remain open.
