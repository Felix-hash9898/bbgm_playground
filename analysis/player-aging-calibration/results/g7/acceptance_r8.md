# Acceptance check_r8

| item | measure | value | line | verdict |
|---|---|---|---|---|
| A1 | R7C: max |mean - PD9U| per year, all ratings except veteran ft/tp (28+) | max 0.00 | <= 0.3 | PASS |
| A1 | R8E: max |mean - PD9U| per year, all ratings except veteran ft/tp (28+) | max 0.00 | <= 0.3 | PASS |
| A2a | largest adjacent-age sd ratio, any rating, 20-38 (spec) | PD9U 1.667 / R7C 1.222 / R8E 1.222 | <= 1.25 | PD9U:FAIL, R7C:PASS, R8E:PASS |
| A2b | share any technical |d|>=8 at 27 / at 28 | PD9U 3.72 / R7C 1.52 / R8E 1.40 | 0.75-1.33 | PD9U:FAIL, R7C:FAIL, R8E:FAIL |
| A3 | stable (same team, healthy, steady minutes) any technical |d|>=8 at 24-27: PD9U 0.371 / R7C 0.308 / R8E 0.289 | R7C 0.17 / R8E 0.22 reduction vs PD9U | >= 0.20 | R7C:FAIL, R8E:PASS |
| A4 | same-team healthy reversal >=8 then >=8 back, worst rating | PD9U 0.0045 / R7C 0.0045 / R8E 0.0029 | <= 0.005 | PD9U:PASS, R7C:PASS, R8E:PASS |
| A4' | audit strict estimator (three seasons, 750+ each, low injury), worst rating | OLD 0.0000 / PD9U 0.0109 / R7C 0.0085 / R8E 0.0042 | <= 0.005 | PD9U:FAIL, R7C:FAIL, R8E:PASS |
| A5' | study 701 rating channels (regulars, band-pooled mean): largest |lag-1 / lag-2 autocorrelation|; the physical ratings at 28-31 carry the within-band age trend of the mean | PD9U 0.174 / R7C 0.153 / R8E 0.222 | report | REPORT |
| A5 | growth draws themselves (direct offseason steps, age-specific mean removed): largest |lag-1 / lag-2 corr| over 14 ratings x 4 age bands | PD9U 0.038 / R7C 0.033 / R8E 0.042 | <= 0.05 | PD9U:PASS, R7C:PASS, R8E:PASS |
| B1 | PD9U: permanent dispersion z ratio outside .85-1.15 (18/24 inside) | bpm 24-27 0.81; ft_pct 28-31 1.39; ft_pct 32+ 1.54; tpar 28-31 1.19; tpar 32+ 1.23; tpar <=23 1.17 | PD9U failures enter, passes stay | no regressions |
| B1 | R7C: permanent dispersion z ratio outside .85-1.15 (18/24 inside) | ast36 32+ 1.24; bpm 24-27 0.82; bpm 32+ 1.21; ft_pct 28-31 1.15; ft_pct 32+ 1.20; tpar <=23 1.30 | PD9U failures enter, passes stay | REGRESS ast36 32+, bpm 32+ | entered: tpar 28-31, tpar 32+ |
| B1 | R8E: permanent dispersion z ratio outside .85-1.15 (19/24 inside) | ast36 32+ 1.26; bpm 24-27 0.82; ft_pct 32+ 1.22; plays36 32+ 1.22; tov36 32+ 1.27 | PD9U failures enter, passes stay | REGRESS ast36 32+, plays36 32+, tov36 32+ | entered: ft_pct 28-31, tpar 28-31, tpar 32+, tpar <=23 |
| B2 | permanent corr ast36~tov36 <=27: NBA 0.70; PD9U 0.16 / R7C 0.16 / R8E 0.13 | |gap| PD9U 0.53 / R7C 0.53 / R8E 0.56 | gap < PD9U gap | R7C:FAIL, R8E:FAIL |
| B2 | permanent corr ast36~tov36 28+: NBA 0.70; PD9U 0.27 / R7C 0.27 / R8E 0.31 | |gap| PD9U 0.44 / R7C 0.43 / R8E 0.39 | gap < PD9U gap | R7C:FAIL, R8E:PASS |
| B3 | rank mobility r_given_survival: NBA 0.657; PD9U 0.586 / R7C 0.686 / R8E 0.669 | |gap| PD9U 0.072 / R7C 0.028 / R8E 0.011 | <= 0.05 | PD9U:FAIL, R7C:PASS, R8E:PASS |
| B3 | rank mobility young_top_decile_kept: NBA 0.500; PD9U 0.506 / R7C 0.511 / R8E 0.531 | |gap| PD9U 0.006 / R7C 0.011 / R8E 0.031 | <= 0.05 | PD9U:PASS, R7C:PASS, R8E:PASS |
| B3 | rank mobility peak_top_from_below_80pct: NBA 0.300; PD9U 0.322 / R7C 0.389 / R8E 0.311 | |gap| PD9U 0.022 / R7C 0.089 / R8E 0.011 | <= 0.05 | PD9U:PASS, R7C:FAIL (regress), R8E:PASS |
| B4 | technical rises >= 8 at 21-27: share keeping >= half after 2 years | OLD 0.951 / PD9U 0.866 / R7C 0.877 / R8E 0.888 | >= 0.80 | PD9U:PASS, R7C:PASS, R8E:PASS |
| B5 | ever elite (top 5% BPM, 1500+ min) by real pick band: 1-5: NBA 0.107 PD9U 0.143 / R7C 0.152 / R8E 0.143; 15-30: NBA 0.017 PD9U 0.006 / R7C 0.000 / R8E 0.003; 31-60: NBA 0.013 PD9U 0.004 / R7C 0.002 / R8E 0.009; 6-14: NBA 0.051 PD9U 0.061 / R7C 0.051 / R8E 0.086 | RMS gap OLD 0.052 / PD9U 0.020 / R7C 0.025 / R8E 0.026 | <= PD9U gap | R7C:PASS, R8E:PASS |
| B5 | top-14 failure (no 1000-min season at k >= 3): 1-5: NBA 0.089 PD9U 0.107 / R7C 0.116 / R8E 0.098; 6-14: NBA 0.182 PD9U 0.253 / R7C 0.258 / R8E 0.182 | RMS gap OLD 0.074 / PD9U 0.052 / R7C 0.057 / R8E 0.006 | <= PD9U gap | R7C:PASS, R8E:PASS |
| C1 | FT% pp/yr, all pairs >=100 FTA, 29-31: NBA -0.12; PD9U -0.22 / R7C -0.16 / R8E -0.32 | |gap| PD9U 0.10 / R7C 0.04 / R8E 0.20 | <= 0.25 | PD9U:PASS, R7C:PASS, R8E:PASS |
| C1 | FT% pp/yr, all pairs >=100 FTA, 32-34: NBA -0.32; PD9U -0.78 / R7C -0.33 / R8E -0.40 | |gap| PD9U 0.46 / R7C 0.00 / R8E 0.07 | <= 0.25 | PD9U:FAIL, R7C:PASS, R8E:PASS |
| C1 | FT% pp/yr, all pairs >=100 FTA, 35+: NBA -0.35; PD9U -0.59 / R7C -0.66 / R8E -0.43 | |gap| PD9U 0.24 / R7C 0.30 / R8E 0.08 | <= 0.25 | PD9U:PASS, R7C:FAIL (regress), R8E:PASS |
| C2 | FT 2+2-season blocks (250 FTA) falling >= 5pp, ages (28, 31]: NBA 0.121; PD9U 0.234 / R7C 0.145 / R8E 0.132 | ratio to NBA PD9U 1.94 / R7C 1.20 / R8E 1.10 | <= 1.4 | PD9U:FAIL, R7C:PASS, R8E:PASS |
| C2 | FT 2+2-season blocks (250 FTA) falling >= 5pp, ages (31, 34]: NBA 0.094; PD9U 0.249 / R7C 0.156 / R8E 0.138 | ratio to NBA PD9U 2.66 / R7C 1.67 / R8E 1.47 | <= 1.4 | PD9U:FAIL, R7C:FAIL, R8E:FAIL |
| C3 | FT >= .80 shooters at 29-31 still >= .80 four years later: NBA 0.804 | PD9U 0.662 / R7C 0.739 / R8E 0.714 | >= 0.74 | PD9U:FAIL, R7C:FAIL, R8E:FAIL |
| C4 | bpm yearly change 32–34 (750+ both): NBA -0.513; OLD -0.562 / PD9U -0.497 / R7C -0.472 / R8E -0.528 | |gap| PD9U 0.016 / R7C 0.041 / R8E 0.015 | <= 0.15 | PD9U:PASS, R7C:PASS, R8E:PASS |
| C4 | bpm yearly change 35–37 (750+ both): NBA -0.500; OLD -0.563 / PD9U -0.612 / R7C -0.502 / R8E -0.699 | |gap| PD9U 0.112 / R7C 0.002 / R8E 0.199 | <= 0.15 | PD9U:PASS, R7C:PASS, R8E:FAIL (regress) |
| C4 | mpg yearly change 35–37 (750+ both): NBA -2.682; OLD -3.815 / PD9U -2.692 / R7C -2.677 / R8E -2.877 | |gap| PD9U 0.010 / R7C 0.005 / R8E 0.195 | <= 0.6 | PD9U:PASS, R7C:PASS, R8E:PASS |
| C5 | 3PA share yearly change 32–34 (pp): NBA 0.42; OLD -0.82 / PD9U -1.80 / R7C -1.03 / R8E -1.18 | |gap| PD9U 2.22 / R7C 1.45 / R8E 1.60 | gap <= PD9U gap | R7C:PASS, R8E:PASS |
| C5 | 3PA share yearly change 35–37 (pp): NBA 1.38; OLD -1.14 / PD9U -2.14 / R7C -1.12 / R8E -1.12 | |gap| PD9U 3.52 / R7C 2.50 / R8E 2.50 | gap <= PD9U gap | R7C:PASS, R8E:PASS |
| C6 | physical rating single-year drop >= 7 (worst of spd/jmp/endu/stre) | OLD 0.0704 / PD9U 0.0030 / R7C 0.0031 / R8E 0.0035 | <= PD9U | R7C:PASS, R8E:PASS |
| C7 | veterans 33-38 at the opening, same arm, two seeds: mean |technical rating difference| after 5 seasons | OLD 5.00 / PD9U 5.64 / R7C 6.12 / R8E 5.33 | report (not larger than PD9U) | REPORT |
| D1 | bpm: RMS over age bands of (arm - NBA) mean yearly change, in SE units | OLD 2.72 / PD9U 2.09 / R7C 2.35 / R8E 1.58 | <= PD9U + 1 | R7C:PASS, R8E:PASS |
| D1 | plays36: RMS over age bands of (arm - NBA) mean yearly change, in SE units | OLD 5.98 / PD9U 5.11 / R7C 6.05 / R8E 6.28 | <= PD9U + 1 | R7C:PASS, R8E:FAIL |
| D1 | tpar: RMS over age bands of (arm - NBA) mean yearly change, in SE units | OLD 7.82 / PD9U 10.75 / R7C 8.19 / R8E 8.69 | <= PD9U + 1 | R7C:PASS, R8E:PASS |
| D1 | ft_pct: RMS over age bands of (arm - NBA) mean yearly change, in SE units | OLD 1.87 / PD9U 1.39 / R7C 1.49 / R8E 1.04 | <= PD9U + 1 | R7C:PASS, R8E:PASS |
| D1 | ast36: RMS over age bands of (arm - NBA) mean yearly change, in SE units | OLD 4.48 / PD9U 2.37 / R7C 2.17 / R8E 1.91 | <= PD9U + 1 | R7C:PASS, R8E:PASS |
| D1 | blk36: RMS over age bands of (arm - NBA) mean yearly change, in SE units | OLD 4.86 / PD9U 1.66 / R7C 1.94 / R8E 1.84 | <= PD9U + 1 | R7C:PASS, R8E:PASS |
| D1 | mpg: RMS over age bands of (arm - NBA) mean yearly change, in SE units | OLD 6.13 / PD9U 2.25 / R7C 2.06 / R8E 3.62 | <= PD9U + 1 | R7C:PASS, R8E:FAIL |
| E1 | first POT at 19-22 exceeded by 29 (survivors) | OLD 0.269 / PD9U 0.266 / R7C 0.207 / R8E 0.498 | within 0.05 of 0.27 | PD9U:PASS, R7C:FAIL (regress), R8E:FAIL (regress) |
| E2 | corr(rating at 22, rating at 27) fg: OLD 0.81 / PD9U 0.67 / R7C 0.73 / R8E 0.70; ft: OLD 0.85 / PD9U 0.82 / R7C 0.83 / R8E 0.82; ins: OLD 0.87 / PD9U 0.76 / R7C 0.79 / R8E 0.80; oiq: OLD 0.80 / PD9U 0.72 / R7C 0.72 / R8E 0.70; ovr: OLD 0.63 / PD9U 0.85 / R7C 0.86 / R8E 0.84; tp: OLD 0.85 / PD9U 0.87 / R7C 0.88 / R8E 0.86 |  | report | REPORT |
| F | regulars (1000+ min) per league-season by age: 24-26: OLD 79.9 / PD9U 60.3 / R7C 58.6 / R8E 65.0; 27-30: OLD 86.2 / PD9U 90.1 / R7C 88.0 / R8E 93.6; 31-34: OLD 42.8 / PD9U 62.0 / R7C 63.1 / R8E 58.1; 35+: OLD 13.0 / PD9U 22.0 / R7C 24.1 / R8E 19.4; <=23: OLD 49.1 / PD9U 38.1 / R7C 37.1 / R8E 36.7 |  | report | REPORT |
| F | minutes share <=22 / 35+ (seasons 6-10): NBA 0.131/0.057; OLD 0.112/0.047; PD9U 0.085/0.076; R7C 0.083/0.085; R8E 0.077/0.068 |  | report | REPORT |
