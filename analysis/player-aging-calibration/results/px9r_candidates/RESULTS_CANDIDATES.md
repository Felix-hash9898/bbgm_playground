# PX9r Growth Candidate R&D Report (Stages A, B, A+B, and C)

**Research Branch**: `research/px9r-cand-20261213` (isolated from untouched `main` @ `cd8737edb`)  
**Cloud Runs**: Phase 1 (`49126972243`, 20/20), Batch 1 (`49133902183`, 20/20), Batch 2 (`49136905595`, 20/20) — **60 total full-engine multi-season archives (864,336 player-seasons)**

---

## 1. Executive Summary & Recommended Candidates

We tested isolated candidate growth mechanisms in strict sequence (**A: Age 38+ -> B: Age 30–38 -> A+B -> C: Age 25–29 liquidity**) against `PX9r_MAIN`, `OLD_MAIN`, and unified NBA (1995–2025) benchmarks across `real 2011` (20y holdout), `fd 2018` (Fantasy Draft 10y holdout), `real 2018` (10y), `real 2026` (20y × 3 seeds), and `random 2026` (20y × 2 seeds).

### Top Candidates (Strictly Ranked)

| Rank | Candidate | Scope & Mechanism | Strengths | Trade-offs |
|---|---|---|---|---|
| **1 (Primary Rec, Persistent A+B)** | **`AB_P2`** | `<=30`: **0% changed** (`agingFrailty` undefined). `31+`: AR(1) `0.78` asymmetric frailty (`fPos=max(0,f)`) on physical + non-shooting skills. `30+`: correlated physical (`0.75`), `z_phys↔d` (`0.65`), archetype `phys_link`, `rho_floor=0.03`, `tau×1.32`. `38+`: combined physical & skill ramp. | Best 30–37 retention (`ret3=0.682` in `2026`, NBA `~0.60–0.65`), highest multi-year trajectory persistence (`VR3=1.69` `2026` / `1.91` `random`), best 31-yr star preservation (`rot_31=0.946, bpm2_31=0.651` vs `PX9r 0.962/0.638`), exact NBA veteran `>=40` exit rate (`v_p40=0.044` vs NBA `0.044`), shooter longevity edge (`+5.2 pp`), cuts `50–59` bloat (`-23.2` paired across 5 cells) without touching `<=30`. | Adds optional `agingFrailty?: number` on `PlayerRatings` (verified save-compatible, `monteCarloPot`-neutral, `regrow`-deterministic). |
| **2 (Zero-State Rec, Stateless A+B)** | **`AB_S3`** | `<=29`: **0% changed** (bit-for-bit identical opening & MC POT). `30+`: correlated physical (`0.75`), `phys_d_corr=0.68`, archetype `phys_link`, `rho_floor=0.05`, `rho+0.20`, `tau×1.42`, physical shift. `38+`: combined physical & archetype-aware skill ramp. | Zero new player state or schema changes. Paired across 5 cells: `n_38p_15` `-14.66±3.77`, `n_40p_20` `-8.30±2.61`, `n_42p_20` `-4.34±1.49`, `n_50_59` `-28.18±6.66`, `exit_50` `+0.054±0.004`, `pot_r=0.753` (`+0.014` vs PX9r). | Slightly lower multi-year trajectory persistence than `AB_P2` (`VR3=1.52` vs `1.63` mean) and slightly more 31-yr star spread (`bpm2_31=0.608`). |
| **3 (Optional with Stage C)** | **`ABC_26_bal`** | `<=25`: **0% changed**. `AB_S3` + minimal `26–29` liquidity (physical corr/sd + `a-1.0, sigma×1.12, rho+0.20, tau×1.50`). | Largest `50–59` cut (`-42.74±7.62` paired; `227.6±2.0` in `2026` vs `OLD 221.3`), reduces `25–29` flat `<=±1 OVR` rate (`0.846 -> 0.724`) with only `2.0%` `drop>=4` (vs `OLD 16.2%`), zero draft POT drift (`51.37` vs `51.51`). | Thins the `60+` talent tier (`-27.56±2.99` paired; `n_60p=64.1` in `2026` vs `AB_P2 79.4`, `AB_S3 77.7`, `PX9r 91.7`). Therefore **not** recommended over `AB_P2` / `AB_S3` unless `25–29` turnover is explicitly prioritized over `60+` depth. |

---

## 2. Phase 1 Completion & Unified NBA Benchmarks

1. **Completed #20 Diagnostic Run**: Downloaded missing `diag__real__PROBE_CLIFF_30P__2026__202637` (`full__real__2026__PROBE_CLIFF_30P__202637.json.gz`), confirming across both `real 2026` and `random 2026` that mean-compensated cliff heterogeneity (`PROBE_CLIFF_30P`) **worsens** veteran survival (`38+15m+`: `28.9 -> 32.8` in `random`, `27.3 -> 29.1` in `real`; `40+20m+`: `14.7 -> 17.7` / `14.1` vs `PX9r`) due to survivor-selection drift from the `+0.3` upward compensation.
2. **Unified NBA Benchmarks (`nba_player_seasons.parquet`)**:
   - **Per-season 30-team counts (2005–2024)**: `n_38p_m15 = 4.10`, `n_38p_m25 = 1.40`, `n_40p_m20 = 0.40`, `n_42p_m20 = 0.00`; minute shares `sh_u22 = 0.108`, `sh_34p = 0.085`, `sh_38p = 0.012`.
   - **Veteran retirement age (reached `mpg>=15, gp>=30` at age `>=28`, `n=799`, 1995–2023)**: mean `33.88`, median `34.0`, p90 `38.0`, `P(>=38) = 0.138`, `P(>=40) = 0.044`.
   - **Starter (`mpg>=25, gp>=40`) retention (1995–2021)**: `+1 yr mpg>=20` (`25-29: 0.854`, `30-32: 0.813`, `33-35: 0.794`, `36-37: 0.745`, `38+: 0.615`); `+3 yr mpg>=15` (`25-29: 0.818`, `30-32: 0.674`, `33-35: 0.596`, `36-37: 0.400`, `38+: 0.103`).
   - **Guards/Wings `34-37` `+3 yr` retention by 3PT reliance**: `GW_High3PT (tpar>=0.30) = 0.514` vs `GW_Low3PT (<0.12) = 0.406` (`+10.8 pp` shooter edge).
   - **24–27 Star (`bpm>=2.5, mpg>=25, gp>=40`) survival (`n=117`)**: age 31 (`rot20=0.795, bpm>=2=0.350`), age 35 (`0.419 / 0.205`), age 37 (`0.274 / 0.111`).

---

## 3. Stage-by-Stage Mechanism Findings (Cloud Verified)

### Stage A — Age 38+ Decline (`A1_phys`, `A2_skill`, `A3_combo`)
- **`A1_phys`** (physical-only acceleration at 38+): cuts `40+20m+` from `12.8–14.7` to `3.9–5.0` (`42+`: `0.4–0.7`), but hits a `hgt + oiq/diq + tp` plateau leaving `14.3–18.1` `38+15m+` players with `0` athleticism and high IQ.
- **`A2_skill`** (skill-only adjustment at 38+): weaker (`40+20m+ = 5.6–7.5`, `42+ = 1.7–2.1`) because physical speed/jump/endurance remain capped at age-40 values.
- **`A3_combo`** (physical + archetype-preserving skill adjustment at 38+): best standalone Stage A (`40+20m+ = 2.7–3.1`, `42+ = 0.3–0.6`), preserves `32-36` shooter longevity advantage (`High3PT 0.737` vs `Low3PT 0.632`), and leaves `50–59` bloat largely intact (`263.3–275.9`).

### Stage B — Age 30–38 Decline (`B_only`, `AB_S*`, `AB_P*`)
- Fast trajectory screening across all 5 mechanisms (`B1` mean, `B2` joint physical shocks, `B3` physical-skill linkage, `B4` uncompensated asymmetric downside via `rho_floor + wider tau`, `B5` persistent frailty) proved two critical facts:
  1. **Symmetric persistent frailty backfires** (`B5_pers_sym`): giving `50%` of 30+ players negative frailty acts as anti-aging armor, inflating `38_54` (`16.5 -> 25.3` in trajectory screen) and `40+` (`5.2 -> 9.6`). **Asymmetric frailty (`fPos = max(0, f)`)** eliminates super-survivors while preserving multi-year trajectory coherence (`VR3 = 1.83–1.94`).
  2. **Uncompensated `phys_link` + `rho >= 0` + wider `tau` + joint physical shocks (`AB_S2`/`AB_S3`)** simultaneously resolves `30–37` slow decline, `30–37` narrow variance (`SD 1.0 -> 1.8–2.1`), and **cuts `30+` `50–59` bloat by ~30–40 players** (`~70–80%` of the total `50–59` excess in `2026`!) without touching `<=29`.
  3. **Refinement `AB_P1 -> AB_P2`**: in `AB_P1`, coupling `fPos` uniformly into `d` compressed the shooter longevity edge (`High3PT 0.565` vs `Low3PT 0.550`). Routing `fPos` through physical aging + a skill-specific vector (`persistSkillVec` hitting `dnk/ins/diq/reb` harder than `tp/ft/oiq`) restored `High3PT 0.574` vs `Low3PT 0.522` while lifting `bpm2_31` to `0.651`!

### Stage C — Age 25–29 Liquidity (`ABC_26_bal`)
- After `A+B`, `25–29` `50–59` players still showed `84%` moving `<=±1 OVR/yr` and `5.4–5.5 yr` sojourn in `50–59` (vs `OLD 4.3–4.4 yr`), motivating an investigation of minimal Stage C (`26–29` only, `<=25` 100% untouched).
- Crucially, naive `sigma` widening inflates `monteCarloPot` (`+1.0 to +1.8 OVR`) because `L = max(0, a + sh + sigma*e)` is left-truncated. Shifting `a` (`-1.0`) alongside `sigma×1.12`, `tau×1.50`, `rho+0.20`, and mild physical flattening kept incoming draft POT at `51.37` (vs `PX9r 51.51`), cut `25–29` `flat1` (`0.84 -> 0.72`), kept `drop>=4` at `2.0%` (vs `OLD 16.2%`), and pushed `2026` `n_50_59` down to `227.6±2.0` (`OLD 221.3`), **at the trade-off of lowering `n_60p` from `77.7–79.4` (`AB_S3`/`AB_P2`) to `64.1`**.

---

## 4. Candidate Leaderboard (Full-Engine Paired & Multi-Seed Summary)

### Table 4A: `real 2026` (20y, yr 5–19, matched `n_seeds = 2–3`) & `random 2026` (20y, yr 5–19)

| Mode | Arm | `n_seeds` | `38+15m` | `40+20m` | `42+20m` | `v_ret_m` | `v_p40` | `ret3_30_37` | `n_50_59` (±SE) | `n_50_30p` | `exit_50` | `n_60p` | `sh_u22` | `sh_34p` | `vr3` | `pot_r` | `wpct_sd` |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| **NBA** | Reference | 20y | **4.1** | **0.4** | **0.0** | **33.88** | **0.044** | **~0.60–0.65** | — | — | — | — | **0.108** | **0.085** | — | — | — |
| `real 2026` | `PX9r_MAIN` | 3 | 27.6 | 12.8 | 6.1 | 34.86 | 0.154 | 0.825 | 279.6 ± 3.9 | 140.1 | 0.106 | 91.7 | 0.045 | 0.262 | 1.16 | 0.720 | 0.131 |
| `real 2026` | `OLD_MAIN` | 2 | 7.4 | 1.6 | 0.1 | 33.29 | 0.055 | 0.648 | 221.3 ± 2.6 | 83.3 | 0.277 | 101.2 | 0.077 | 0.138 | 1.24 | 0.586 | 0.154 |
| `real 2026` | `A1_phys` | 1 | 14.3 | 3.9 | 0.4 | 34.77 | 0.105 | 0.797 | 272.1 | 129.9 | 0.116 | 94.0 | 0.047 | 0.218 | 1.41 | 0.727 | 0.115 |
| `real 2026` | `A2_skill` | 1 | 17.7 | 5.6 | 1.7 | 34.60 | 0.118 | 0.779 | 268.9 | 126.0 | 0.116 | 99.3 | 0.052 | 0.221 | 1.43 | 0.734 | 0.119 |
| `real 2026` | `A3_combo` | 1 | 15.0 | 2.7 | 0.3 | 34.74 | 0.104 | 0.804 | 263.3 | 127.7 | 0.122 | 86.9 | 0.051 | 0.225 | 1.63 | 0.744 | 0.124 |
| `real 2026` | `B_only` | 1 | 11.9 | 4.5 | 1.8 | 33.48 | 0.072 | 0.684 | 250.7 | 105.0 | 0.150 | 79.2 | 0.052 | 0.163 | 1.34 | 0.723 | 0.128 |
| `real 2026` | `AB_S1` | 1 | 10.0 | 1.3 | 0.0 | 33.77 | 0.063 | 0.718 | 253.5 | 107.1 | 0.148 | 83.7 | 0.052 | 0.173 | 1.41 | 0.759 | 0.126 |
| `real 2026` | `AB_S2` | 2 | 8.2 | 1.3 | 0.1 | 33.39 | 0.050 | 0.690 | 235.6 ± 9.4 | 96.1 | 0.164 | 78.5 | 0.060 | 0.153 | 1.39 | 0.752 | 0.127 |
| `real 2026` | **`AB_S3`** | 2 | 7.6 | 1.0 | 0.0 | 33.49 | 0.046 | 0.684 | 241.8 ± 2.8 | 99.9 | 0.157 | 77.7 | 0.056 | 0.155 | 1.52 | 0.746 | 0.129 |
| `real 2026` | `AB_P1` | 2 | 7.6 | 1.4 | 0.2 | 33.48 | 0.045 | 0.654 | 238.2 ± 0.2 | 98.4 | 0.159 | 72.7 | 0.060 | 0.149 | 1.70 | 0.728 | 0.127 |
| `real 2026` | **`AB_P2`** | 2 | **7.5** | **1.1** | **0.1** | **33.67** | **0.044** | **0.682** | **240.1 ± 3.1** | **101.3** | **0.155** | **79.4** | **0.056** | **0.159** | **1.69** | **0.744** | **0.134** |
| `real 2026` | `ABC_26_bal` | 2 | 8.0 | 1.5 | 0.1 | 33.51 | 0.056 | 0.681 | 227.6 ± 2.0 | 88.1 | 0.170 | 64.1 | 0.065 | 0.150 | 1.48 | 0.756 | 0.124 |
| `real 2011` | `PX9r_MAIN` | 1 | 12.3 | 4.0 | 1.1 | 33.14 | 0.062 | 0.760 | 333.7 | 121.7 | 0.081 | 151.9 | 0.074 | 0.145 | 1.08 | 0.771 | 0.124 |
| `real 2011` | `AB_P2` | 1 | 2.4 | 0.3 | 0.1 | 32.63 | 0.008 | 0.582 | 310.2 | 106.7 | 0.134 | 134.3 | 0.087 | 0.088 | 1.49 | 0.764 | 0.133 |
| `real 2011` | `AB_S3` | 1 | 2.7 | 0.3 | 0.0 | 32.56 | 0.020 | 0.589 | 308.0 | 102.1 | 0.137 | 132.9 | 0.085 | 0.090 | 1.48 | 0.777 | 0.119 |
| `fd 2018` | `PX9r_MAIN` | 1 | 3.8 | 0.8 | 0.4 | 32.21 | 0.000 | 0.624 | 334.4 | 108.6 | 0.102 | 165.6 | 0.091 | 0.087 | 1.17 | 0.766 | 0.112 |
| `fd 2018` | `AB_P2` | 1 | 1.0 | 0.0 | 0.0 | 31.90 | 0.000 | 0.491 | 342.8 | 96.6 | 0.127 | 140.8 | 0.100 | 0.050 | 1.37 | 0.769 | 0.104 |
| `fd 2018` | `AB_S3` | 1 | 1.6 | 0.4 | 0.0 | 31.93 | 0.006 | 0.533 | 330.8 | 95.0 | 0.144 | 138.2 | 0.102 | 0.062 | 1.42 | 0.772 | 0.115 |
| `random` | `PX9r_MAIN` | 2 | 28.9 | 14.7 | 7.9 | 35.09 | 0.165 | 0.793 | 280.9 ± 3.3 | 135.1 | 0.087 | 91.3 | 0.050 | 0.249 | 1.23 | 0.714 | 0.123 |
| `random` | `OLD_MAIN` | 2 | 9.7 | 3.0 | 0.9 | 33.61 | 0.071 | 0.648 | 215.7 ± 5.3 | 78.2 | 0.276 | 103.1 | 0.090 | 0.134 | 1.40 | 0.577 | 0.149 |
| `random` | **`AB_S3`** | 1 | 8.5 | 1.9 | 0.2 | 33.70 | 0.057 | 0.670 | 247.9 | 98.4 | 0.151 | 69.8 | 0.066 | 0.148 | 1.65 | 0.725 | 0.140 |
| `random` | **`AB_P2`** | 1 | 9.1 | 2.5 | 0.3 | 33.57 | 0.064 | 0.666 | 262.0 | 106.1 | 0.143 | 80.4 | 0.057 | 0.141 | 1.91 | 0.714 | 0.136 |
| `random` | `ABC_26_bal` | 1 | 10.1 | 2.2 | 0.4 | 33.84 | 0.058 | 0.702 | 225.4 | 88.5 | 0.176 | 74.0 | 0.064 | 0.156 | 1.67 | 0.739 | 0.138 |

### Table 4B: Independent Holdouts (`real 2011` 20y & `fd 2018` Fantasy Draft 10y) + Paired 5-Cell Delta ± SE vs `PX9r_MAIN`

| Metric | `AB_S3` (5-cell Δ ± SE) | `AB_P2` (5-cell Δ ± SE) | `ABC_26_bal` (5-cell Δ ± SE) |
|---|---|---|---|
| `n_38p_15` | `-14.66 ± 3.77` (`20.28 -> 5.62`) | `-14.78 ± 3.64` (`20.28 -> 5.50`) | `-13.96 ± 3.77` (`20.28 -> 6.32`) |
| `n_40p_20` | `-8.30 ± 2.61` (`9.24 -> 0.94`) | `-8.24 ± 2.50` (`9.24 -> 1.00`) | `-8.08 ± 2.49` (`9.24 -> 1.16`) |
| `n_42p_20` | `-4.34 ± 1.49` (`4.40 -> 0.06`) | `-4.30 ± 1.49` (`4.40 -> 0.10`) | `-4.28 ± 1.46` (`4.40 -> 0.12`) |
| `ret3_30_37` | `-0.134 ± 0.013` (`0.766 -> 0.632`) | `-0.146 ± 0.008` (`0.766 -> 0.621`) | `-0.118 ± 0.020` (`0.766 -> 0.648`) |
| `n_50_59` | `-28.18 ± 6.66` (`302.2 -> 274.0`) | `-23.16 ± 9.24` (`302.2 -> 279.1`) | `-42.74 ± 7.62` (`302.2 -> 259.5`) |
| `exit_50` | `+0.054 ± 0.004` (`0.095 -> 0.149`) | `+0.048 ± 0.006` (`0.095 -> 0.143`) | `+0.069 ± 0.009` (`0.095 -> 0.164`) |
| `n_60p` | `-18.90 ± 3.43` (`118.1 -> 99.2`) | `-15.30 ± 2.76` (`118.1 -> 102.8`) | `-27.56 ± 2.99` (`118.1 -> 90.6`) |
| `sh_u22` / `sh_34p` | `+0.013 / -0.080` | `+0.011 / -0.083` | `+0.017 / -0.082` |
| `vr3` (persistence) | `+0.368 ± 0.033` (`1.15 -> 1.52`) | `+0.480 ± 0.089` (`1.15 -> 1.63`) | `+0.334 ± 0.040` (`1.15 -> 1.48`) |
| `pot_r` (POT cred.) | `+0.014 ± 0.008` (`0.739 -> 0.753`) | `+0.008 ± 0.007` (`0.739 -> 0.747`) | `+0.012 ± 0.015` (`0.739 -> 0.751`) |

---

## 5. Strict Protection & Engineering Invariants

1. **Opening Parity & RNG Consumption**: On `real 2026` seed `202637` (`sim_yr == 0`), `AB_S3` and `AB_P2` are **bit-for-bit identical** to `PX9r_MAIN` (`n=802, mean_ovr=45.743, mean_pot=50.287, n50_59=202, n60p=90`). `ABC_26_bal` differs by only `+0.021` on opening `pot` (`50.308`), and incoming draft classes match `PX9r_MAIN` (`51.37–51.60` vs `51.51`, `OLD 56.02`).
2. **Age `<=24` & Young High-POT Protection**: `d24_m` (`2.89–2.99` in `2026`/`random`), `19–21 pot>=68` 4-yr `p_hit65` (`AB_P2 0.479, AB_S3 0.470, ABC_26_bal 0.506` vs `PX9r 0.468`, `OLD 0.357`), and `p_bust_neg` (`0.000–0.004` vs `OLD 0.131`) show zero regression.
3. **24–27 `BPM>=2.5` Star Survival**: `PX9r_MAIN` (`31: .962/.638 | 35: .863/.466 | 37: .692/.308`), `OLD_MAIN` (`.868/.497 | .597/.258 | .315/.132`), **`AB_P2` (`.946/.651 | .727/.273 | .457/.155`)**, **`AB_S3` (`.923/.608 | .734/.336 | .486/.150`)**.
4. **Rookie Rotation Minutes, Draft Value & Skill Individuality (5 paired cells)**:
   - Lottery picks (`pick 1–14`, years 1–3) gain playing time as aging veterans step back: `PX9r_MAIN` (`8.71 mpg`, `p_rot20=0.188`) -> **`AB_P2`** (`9.73 mpg`, `p_rot20=0.218`), **`AB_S3`** (`9.90 mpg`, `p_rot20=0.226`), **`ABC_26_bal`** (`10.35 mpg`, `p_rot20=0.241`).
   - Draft pick / POT value preservation: `corr(pick, peak)` = `-0.332` (`PX9r`) vs `-0.338` (`AB_P2`), `-0.332` (`AB_S3`), `-0.345` (`ABC_26_bal`); `corr(draftPot, peak)` = `0.718` vs `0.723` / `0.716` / `0.725`.
   - Within-player cross-attribute individuality SD (25–29 starters): `12.61` (`PX9r`) vs `12.53` (`AB_P2`), `12.54` (`AB_S3`), `12.59` (`ABC_26_bal`).
5. **Save Compatibility, `monteCarloPot`, and `Regrow`**: Verified by Vitest (`developSeasonPX9r.basketball.test.ts` 4/4 under `AB_P2`, `AB_S3`, `ABC_26_bal`; `regrow.test.ts` 5/5 under `AB_P2`; `cand_invariants.test.ts` 3/3 under `AB_P2`), plus cloud `agingFrailty` check (`age 30: 0 non-null`, `age 31: mean=0.022, std=1.025`).

---

## 6. Representative 2026 Careers (`real 2026`, seed `202637`)

- **Nikola Jokić (`1995`)**: `PX9r` played 31 MPG at **49** (`54 OVR`); `AB_S3` (`35:76 -> 38:68 -> 41:62 -> ret 43`); `AB_P2` (`35:70 -> 38:60 -> 40:53 -> ret 42`).
- **Giannis Antetokounmpo (`1994`)**: `PX9r` played 32 MPG at **46** (`59 OVR`); `AB_S3` (`35:69 -> 37:62 -> 40:53 -> ret 40`); `AB_P2` (`35:70 -> 37:63 -> 39:54 -> ret 39`).
- **Anthony Edwards (`2001`)**: `PX9r` 22 MPG at **44** (`56 OVR`), `OLD` crashed at **34**; `AB_S3` (`27:72 -> 31:68 -> 35:61 -> ret 38`); `AB_P2` (`27:70 -> 31:66 -> 35:60 -> 38:56 -> ret 40`).
- **Victor Wembanyama (`2004`)**: `PX9r` `61 OVR` at 42; `AB_S3` (`27:75 -> 31:72 -> 35:64 -> 39:59 -> ret 41`); `AB_P2` (`27:71 -> 31:71 -> 35:65 -> 38:62 -> ret 39`).
- **Stephen Curry (`1988`)**: `PX9r` retired **47**; `AB_S3` & `AB_P2` retired **42** (`40:61–63 -> 41:55–59 -> ret 42`).

---

## 7. Recommended Adoption Scope (Awaiting User Approval)

1. **Primary recommendation (`AB_P2`)**: Adopt **`AB_P2`** into `developSeasonPX9r.basketball.ts` + `growthPD.basketball.json` + optional `agingFrailty?: number` on `PlayerRatings` (`src/common/types.basketball.ts`). Keep `<=30` completely identical to `PX9r_MAIN`, and leave `shouldRetire.ts`, `ovr.basketball.ts`, GameSim, and draft generation untouched.
2. **Simpler stateless alternative (`AB_S3`)**: If avoiding any new persistent `PlayerRatings` field is preferred, adopt **`AB_S3`** (`<=29` 100% identical to `PX9r_MAIN`, zero state changes).
3. **Do not enable Stage C (`ABC_26_bal`) by default**: Only reconsider if playtesting still finds `25–29` 50–59 movement too sticky after experiencing `AB_P2` / `AB_S3` and accepts the `-15` `60+` star-tier trade-off.
