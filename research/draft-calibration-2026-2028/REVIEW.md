# 2026–2028 Draft Calibration: independent review

## Source freeze

- Research source: `Felix-hash9898/bbgm-research-archive`, commit `358dfaf71b48c80260d9c6b658bd07c4de640cbf`.
- Current candidate version: `2026-2028-v0.2-delta1`; source candidate v0.2 remains **not frozen**.
- Local source exports: 2026 draft-class export `BBGM_draft_class_League_13_2026-2.json` (Dec 12 snapshot), 2027 and 2028 draft-class exports, and `BBGM_League_13_2027_regular_season_22-10.json.gz` (season 2027, after the 2026 cohort acquired a second ratings row).
- The complete source `baseline/`, v0.2 candidate, patch, identity, evidence, and validation files are retained beside this review. Original source exports were read only.

## Identity and source audit

The v0.2 patches contain 70, 51, and 38 identities in 2026, 2027, and 2028. All patch `srID`s match the corresponding baseline exports and each baseline `draft.year`; there are no cross-class duplicate IDs or zero-delta patch entries. The generator now fails on unmatched IDs, wrong-year matches, and duplicate IDs. Every patch identity has a nonzero delta (398, 170, and 124 attribute changes). The 2026 export has 71 players, so one player has no calibration patch. The separate 2026 actual-draft profile file has cross-year and unresolved identities; none of those profiles are automatically imported or treated as an approved identity.

The archived source manifest itself says the source audit was incomplete and original native extraction was pending. The per-class v0.2 records also state that no native GameSim, PX9r, or native import acceptance had been run. They include legacy growth approximations and provisional boards, which are not substitutes for engine results.

## Growth-aware overlay

League 13’s 2027 export has a 2026 and a 2027 ratings row for its 2026 cohort. The runtime data stores both the original 2026 baseline and the observed 2027 post-growth ratings for every 2026 prospect with a nonzero candidate delta. Preview and Apply require the first row and the current second row to match those source values, the exact season sequence, the correct `draft.year`, and a 2027 league season. Any different current row is skipped as manually changed or unverified. Apply adds only the candidate's per-attribute delta to the already-grown row, clamps to the native 0–100 rating bounds, and does not call Growth. It recomputes ratings-derived attributes through the native `develop` and `updateValues` path. The current Playground source routes growth through `developSeasonPX9r.basketball.ts` (`growth-g9-final-20261210`); this review preserves the observed export rows and does not replay G9.

In the same League 13 export, the 2027 and 2028 candidates have one row matching their own class-year baseline; they are staged only when that exact one-row state is present. Their development status is not inferred from the approximate future-growth experiments in the source archive.

The calibration is exposed only as a separately selected Danger Zone version, with its own game-attribute backup key. The existing 2018–2025 version and its 2018–2025 native draft-day hook remain independent. Future candidates are not added to global native draft-day ratings.

The accepted 2018–2025 release used controlled multi-seed GameSim, a paired 10-season league test, cohort/distribution gates, and review of role/rotation and composite effects. It rejected prior versions for fringe-player inflation and unproven rating changes that distorted shooting, turnovers, and physical archetypes. Those gates carry forward here; current v0.2 aggregate OVR lifts and approximate legacy-growth projections cannot satisfy them.

## Implementation and checks

- Preview, Apply, Rollback, saved-version state, and idempotency are version-scoped.
- Matching is by `srID`; existing PID, team, contract, stats, draft history, and non-rating fields are retained. Post-Apply changes cause rollback to skip that player unless the existing explicit force option is used.
- `draftProspectCalibration.integration.test.ts`: 15 tests pass, including 2026 post-growth delta overlay, refusal of a changed 2026 growth row, exact 2027/2028 baselines, independent metadata, repeat-Apply, and Rollback preservation.
- `draftCalibration.copy.acceptance.test.ts`: one test passes on a small fixture of three actual League 13 export players (2026 post-Growth row, 2027 baseline, 2028 baseline), including Apply and Rollback.
- ESLint passes on all five changed TS/TSX files.
- A read-only preview of a temporary copy of the full League 13 2027 export found 159 ready candidates: 70 with verified 2026 growth rows and 89 on exact one-row 2027/2028 baselines. Full-file copy Apply exceeded the Mac's 2 GB Node heap during native derived-value work; representative Apply/Rollback succeeded on the three-player source-derived copy fixture, so full-copy Apply/Rollback is not claimed as accepted.
- Full TypeScript checking exceeded the same local Node heap limit. No native GameSim, Growth G9 replay, rotation, talent-distribution, league-wide multi-year, or long-term impact simulation is complete. The available GitHub connector can read repository files and Actions results but has no workflow-dispatch operation; Git network access failed DNS resolution and the authorized deliverable is a local commit, so no cloud run was started. These are release gates, not evidence of pass.

## Decision

This is a source-traceable, growth-safe **candidate integration**, not an approved global calibration. It may be Previewed on League 13 or applied to a disposable copy for review. Do not describe it as native-simulation validated or frozen until cloud GameSim/Growth G9 runs, full copied-save Apply/Rollback, and long-term league checks pass. No source or active save was directly Applied.
