# BBGM 2028 Draft Class Calibration — v0.2 candidate

Research date: 2026-12-13 ET. Based on the three original user draft exports, the historical 2018–2025 frozen calibration benchmark, and previously inspected Playground rating/legacy growth formulas. This is research data, not a live-save patch or a frozen production calibration.

## Files

- `2028.candidate.json`: original 70 identities, updated 38 players / 124 ratings. All birth years, seasons, years, IDs, position and other metadata preserved. OVR recalculated. Modified rows' POT and skill labels (including draft cache) intentionally omitted to avoid carrying stale derived values. **Native regeneration and import acceptance are required before use.**
- `patch.json`, `all-player-deltas.json`: absolute targets and full original/candidate/delta arrays. Apply only against a verified matching baseline; never blindly replace grown ratings in an existing save.
- `player_audit.json`, `attribute_audit.csv`: 70 player-level research decisions and 1,050 attribute-level records, source URLs, and approximate composite deltas. A retained field is not independently validated; an adjusted field is a scouting/model judgment rather than a measured NBA attribute. JD Palm remains identity-unverified. The sparse-sample evidence is deliberately retained as a limitation.
- `top30_profiles.json`: independent current-ability estimates for one published 2028 board's first 30 names. Some identities match other classes; some had previously been profiled in 2027. Not an importable roster, no automatic create/move, and not a consensus board or final eligibility determination. Youth scouting-only estimates are low confidence. Do not duplicate identities or mix these arrays into an existing class without reconciliation.
- `identity_and_missing.json`: name-normalized match across the three original exports for all 109 board names captured. 21 in 2028, 12 cross-year, 76 missing from these exports (not necessarily absent from every save or game database). Of 76 missing, 21 top-30 profiles exist and 55 have no rating profile here. Birth-year discrepancies and eligibility flags require confirmation; they are not applied. Board rankings are a snapshot and do not predict actual draft order.
- `validation.json`: original OVR reproduced exactly for all 70; candidate/previous metrics; 500 paired independent Python approximations of one/two more legacy growth seasons, default coach 34/RPD 0. These are hypothetical additional seasons, NOT confirmation of actual growth stage. Growth not written to ratings. No native GameSim, native import, PX9r or multi-year league acceptance was performed.
- `baseline_2026.json`, `baseline_2027.json`, `baseline_2028.json`: original source exports for reproducibility. `decisions.tsv`, `top30.tsv`, `board_extra.txt`, `build_2028.py`, `engine_formula.py`: reproducible audit/build inputs and formula approximation.

## Interpretation and limitations

Current original-class mean OVR 36.50 -> 37.44; OVR>=40 unchanged at 32; top 10 42.3 -> 45.0. Historical average change +0.87, but historical distributions are draft-day, not guaranteed to share current 2028 development stage. The separate top30 is not the original 70-player population. Do not force current ratings toward a historical draft-day quantile. Legacy one/two-step test is a sensitivity analysis using the original export birth years; rating floors and age modifications approximated from previously inspected code. No POT assigned from draft rank; the future development path must be tested with the native engine before freezing.

Rebuild: `python build_2028.py` (Python standard library only). Do not modify original sources/live save.
