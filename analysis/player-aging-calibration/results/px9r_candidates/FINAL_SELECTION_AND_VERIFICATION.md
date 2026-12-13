# PX9r Growth Final Verification & Candidate Selection (`AB_S3` vs `AB_P2` & `v2`)

**Isolated Research Branch**: `research/px9r-cand-20261213` (`src/` implements final selected candidate `AB_P2v2`; `main` @ `cd8737edb` is 100% untouched)  
**Total Cloud Archives Verified**: **80 full-engine multi-season simulations** across Runs `49126972243` (20/20), `49133902183` (20/20), `49136905595` (20/20), and `49141179901` (20/20)

---

## 1. Final Candidate Selection: **`AB_P2v2`** (Primary) vs **`AB_S3v2`** (Stateless Alternative)

After running the G9/Study-814 GameSim evaluation, censoring-free cohort survival, noise-separated persistence, GM economy audit, and the exact mean-matched persistence ablation (`AB_P2` vs `AB_P2_iid`), **we select `AB_P2v2` as the final recommended candidate**, with **`AB_S3v2`** retained as the zero-state alternative (Stage C `ABC_26_bal` remains on hold).

### Why `AB_P2v2` Wins Over `AB_P2`, `AB_S3`, and `AB_S3v2`

1. **Exact Persistence Ablation Proved Independent Value of Persistent State (`AB_P2` vs `AB_P2_iid`)**:
   - Across **6 strictly paired 20-season cells (`90` league-seasons)** where `AB_P2` (`persistAr = 0.78`) and `AB_P2_iid` (`persistAr = 0.0`, i.i.d. stationary `eps`) matched single-year mean (`-1.623` vs `-1.638 OVR/yr`) and SD (`1.955` vs `1.943`):
     - **`70+` Talent Ceiling (`yr 10–19`)**: `AB_P2 = 7.47` vs `AB_P2_iid = 6.18` (**+20.9% more `70+` superstars**), `n_60p = 88.1` vs `83.9`.
     - **Cohort Survival Alignment (`S34`)**: `AB_P2 = 0.501` vs `AB_P2_iid = 0.475` (closer to NBA `0.534`), with coherent decline streaks (`P(d2<=-2 | d1<=-3 at 31–35) = 0.621` vs `0.601`, `PX9r 0.374`) and higher `BPM` persistence (`vr3_bpm = 0.706` vs `0.683`).
     - **Mid-Tier Clearing**: `AB_P2` still achieves lower `n_50_59` (`254.3` vs `258.0`) while supporting a stronger star ceiling.
2. **Surgical `v2` Fixes Resolved Both Counter-Evidence Findings from `AB_S3`/`AB_P2`**:
   - **Audit Finding 1 (`tp` 3PT shift)**: Applying `bRhoShift` / `bRhoFloor` to `tp` at ages `30–37` in `AB_S3`/`AB_P2` pushed 4-yr veteran `tpar` down (`-0.009` / `-0.011`) against NBA (`+0.017`) and `PX9r` (`-0.001`). Exempting `tp` at `30–37` (`AB_S3v2` / `AB_P2v2`) restored `tpar` (`0.000` in `AB_S3v2`, `-0.005` in `AB_P2v2`) and reduced `RMS_nonUsage` (`2.96 -> 2.86` in `AB_S3v2`, `2.98 -> 2.91` in `AB_P2v2`).
   - **Audit Finding 2 (`30–34` slope & `70+` ceiling)**: Softening age 31–34 slightly (`bPhysShift: [-0.08, -0.22, -0.18, -0.20]`, `bRhoShift: 0.10`) lifted `AB_P2v2`:
     - Censoring-free `S34` from `0.498 -> 0.520` (NBA `0.534`, `mean = 33.83, p50 = 34.0` vs NBA `33.97, 34.0`), while keeping `S40 = 0.053` and `S42 = 0.002` (NBA `0.046 / 0.005`).
     - `24–27` star survival at age 31 (`st31`) from `0.98/0.91 -> 1.00/0.98` (100% `PX9r` parity!).
     - `70+` ceiling (`yr 10–19`) to `4.77` (`max_ovr = 76.70`, `best_vorp = 12.60`) vs `PX9r 4.97 / 74.57` (`AB_S3v2`: `4.17 / 75.67`, `AB_S3`: `3.70 / 74.37`).
     - `pot_r` credibility to `0.750` (vs `PX9r 0.719`, `AB_S3v2 0.725`).

---

## 2. G9 / Study-814 GameSim Box-Score & Veteran Play-Style Verification

Across matched 20-season archives (`real 2026` × 2 seeds + `random 2026`, `mp82 >= 750` in `t` & `t+1`, league-relative yearly change vs NBA 1995–2024):

| Metric | NBA | `PX9r_MAIN` | `AB_S3` | **`AB_S3v2`** | `AB_P2` | **`AB_P2v2`** |
|---|---|---|---|---|---|---|
| `RMS_all` (21 channels × 19–38) | — | 3.39 | 3.31 | **3.28** | 3.31 | **3.29** |
| `RMS_nonUsage` | — | 2.82 | 2.96 | **2.86** | 2.98 | 2.91 |
| `RMS_vet_29_38` / `32_38` | — | 2.74 / 2.55 | 2.64 / 2.46 | **2.54 / 2.37** | **2.53 / 2.36** | 2.60 / 2.42 |
| `bpm` yearly (`32-34` / `35-38`) | `-0.455 / -0.574` | `-0.312 / -0.342` | `-0.452 / -0.694` | **`-0.465 / -0.517`** | `-0.444 / -0.580` | `-0.387 / -0.586` |
| `min_g` yearly (`32-34` / `35-38`) | `-1.563 / -2.471` | `-1.144 / -1.500` | `-1.838 / -2.557` | **`-1.733 / -2.368`** | `-1.798 / -2.755` | `-1.759 / -2.598` |
| `4-yr` (`30–33 -> +4`) `tpar` | `+0.017` | `-0.001` | `-0.009` | **`0.000`** | `-0.011` | **`-0.005`** |
| `4-yr` `obpm` / `min_g` | `-1.583 / -6.477` | `-0.602 / -4.267` | `-1.197 / -6.474` | `-1.032 / -6.205` | `-1.262 / -6.455` | `-1.124 / -6.182` |
| `4-yr` `ast36` / `fts100` | `-0.270 / -1.606` | `-0.467 / +0.241` | `-0.750 / -0.065` | `-0.749 / -0.197` | `-0.686 / -0.440` | `-0.688 / -0.171` |

- **Turnovers (`tov100`) & Defense (`dbpm`, `stl36`, `blk36`)**: Neither `AB_P2v2` nor `AB_S3v2` reproduces `PX8k`'s doubled `tov100` spike (`35-38` yearly `+0.033` / `-0.059` vs `PX9r +0.014`); position-specific aging (Study 816) naturally preserves Guard assist fade vs Big retention and Guard/Big `dbpm` divergence.
- **`19–25` Box-Score Note**: On matched cells, `<=24` ratings (`d1_ovr: 2.90 vs 2.85`, `d1_tp: 0.95 vs 0.91`, `d1_oiq: 3.66 vs 3.61`) are unchanged; `RMS_young_19_25` moves (`2.73 -> 3.02–3.16`) purely because veteran decline frees rotation slots so **+23% more 19–22 young players** pass the `750+` min threshold.

---

## 3. Corrected Survival, Persistence & GM Economy Metrics

### 3A. Persistence Ablation (`6 paired 20y cells`, `90` league-seasons each)

| Arm | `d30_37_m / sd` | `n_50_59` | `n_60p` | `n_70p_L` | `n38_15` / `n40_20` | `S34 / S36 / S38 / S40` | `vr3_ovr` | `vr3_bpm` | `p_rep_bad` | `st35` |
|---|---|---|---|---|---|---|---|---|---|---|
| `PX9r_MAIN` | `-0.857 / 1.028` | 289.1 | 101.6 | 9.17 | 25.5 / 12.0 | .611 / .455 / .316 / .207 | 1.091 | 0.516 | 0.374 | .863 / .466 |
| `AB_S3` | `-1.655 / 2.001` | 254.0 | 83.9 | 6.52 | 7.1 / 1.2 | .497 / .311 / .148 / .049 | 1.430 | 0.728 | 0.581 | .745 / .332 |
| **`AB_P2`** | `-1.623 / 1.955` | 254.3 | **88.1** | **7.47** | 7.2 / 1.4 | **.501** / .301 / .152 / .050 | 1.554 | **0.706** | **0.621** | .739 / .306 |
| `AB_P2_iid` | `-1.638 / 1.943` | 258.0 | 83.9 | 6.18 | 7.0 / 1.3 | .475 / .309 / .153 / .049 | 1.560 | 0.683 | 0.601 | .747 / .307 |

### 3B. Matched 3-Seed (`202637`, `202673`, `random 37`) `V1` vs `V2` + Censoring-Free Survival & GM Economy

| Metric | NBA | `PX9r_MAIN` | `AB_S3` | `AB_S3v2` | `AB_P2` | **`AB_P2v2`** |
|---|---|---|---|---|---|---|
| `n_38p_15` / `n_40p_20` / `n_42p_20` | `4.1 / 0.4 / 0.0` | `28.4 / 13.8 / 6.8` | `7.9 / 1.3 / 0.1` | `9.4 / 1.8 / 0.3` | `8.0 / 1.6 / 0.2` | **`8.1 / 1.5 / 0.2`** |
| Fixed-Cohort `S34 / S36 / S38 / S40 / S42` | `.534 / .309 / .140 / .046 / .005` | `.632 / .483 / .352 / .241 / .146` | `.526 / .351 / .169 / .058 / .004` | `.540 / .357 / .208 / .064 / .013` | `.498 / .334 / .183 / .059 / .006` | **`.520 / .353 / .187 / .053 / .002`** |
| `n_50_59` (±SE) / `exit_50` | — | `281.0 ± 4.2 / .098` | `243.8 ± 2.6 / .155` | `254.2 ± 6.5 / .144` | `247.4 ± 7.5 / .151` | **`248.6 ± 7.1 / .145`** |
| `n_60p` / `n_70p` / `max_ovr` | — | `91.1 / 4.97 / 74.57` | `75.0 / 3.70 / 74.37` | `82.1 / 4.17 / 75.67` | `79.7 / 4.60 / 74.73` | **`78.6 / 4.77 / 76.70`** |
| `top8_ovr` / `fa_50p` / `c15m_vet_dead` | — | `58.86 / 8.3 / 0.001` | `57.82 / 2.2 / 0.017` | `58.20 / 4.4 / 0.017` | `58.08 / 3.5 / 0.017` | **`58.05 / 2.8 / 0.017`** |
| `st31` / `st35` / `st37` | `.795 / .419 / .274` (rot) | `.97/.98 / .96/.62 / .83/.43` | `.96/.85 / .93/.37 / .69/.17` | `.99/.94 / .89/.46 / .76/.30` | `.98/.91 / .89/.39 / .68/.18` | **`1.00/.98 / .96/.42 / .74/.12`** |
| `pot_r` / `vr3_ovr` / `cd13_ovr` / `c2yr_ovr` | — | `.719 / 1.075 / .093 / .155` | `.739 / 1.398 / .044 / .101` | `.725 / 1.497 / .042 / .112` | `.734 / 1.575 / .078 / .153` | **`.750 / 1.499 / .082 / .152`** |

- **GM Economy**: `PX9r_MAIN` leaves `42.2%` of `$15M+` contracts on `33+` veterans with nearly zero downside (`0.1%` fall `<54 OVR`) and `8.3` `50+` FAs per league-season in matched cells (`18.3` across all 20y); `AB_P2v2` cuts `50+` FA supply to `2.8` while restoring realistic veteran contract aging risk (`1.7%` `<54 OVR`), keeping team `top8_ovr` healthy (`58.05` vs `58.86`).

---

## 4. Engineering Invariants & Branch Status

- **`regrow.test.ts` (5/5 passed)**, **`developSeasonPX9r.basketball.test.ts` (4/4 passed)**, and **`cand_invariants.test.ts` (3/3 passed)** all verified directly under **`AB_P2v2`**:
  - Zero state/RNG/curve changes for `age <= 30` (`agingFrailty === undefined`, bit-for-bit identical `<=30` and `monteCarloPot`).
  - Legacy save compatibility verified (33-yr-old without `agingFrailty` initializes cleanly without error/NaN).
  - `regrowRatings` verified deterministic on age-32 veteran without mutating `growthBaseline`.
- **Research branch `research/px9r-cand-20261213`**: `AB_P2v2` is applied cleanly in `src/worker/core/player/developSeasonPX9r.basketball.ts` + optional `agingFrailty?: number` in `src/common/types.basketball.ts`. `main` remains completely untouched, awaiting user review and integration authorization.
