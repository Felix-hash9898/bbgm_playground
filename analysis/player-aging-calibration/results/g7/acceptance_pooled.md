# Acceptance check_pooled

| item | measure | value | line | verdict |
|---|---|---|---|---|
| A1 | R7C: max |mean - PD9U| per year, all ratings except veteran ft/tp (28+) | max 0.00 | <= 0.3 | PASS |
| A1 | R8P: max |mean - PD9U| per year, all ratings except veteran ft/tp (28+) | max 0.00 | <= 0.3 | PASS |
| A1 | R8Q: max |mean - PD9U| per year, all ratings except veteran ft/tp (28+) | max 0.00 | <= 0.3 | PASS |
| A2a | largest adjacent-age sd ratio, any rating, 20-38 (spec) | PD9U 1.667 / R7C 1.222 / R8P 1.222 / R8Q 1.222 | <= 1.25 | PD9U:FAIL, R7C:PASS, R8P:PASS, R8Q:PASS |
| A2b | share any technical |d|>=8 at 27 / at 28 | PD9U 3.96 / R7C 1.45 / R8P 1.42 / R8Q 1.38 | 0.75-1.33 | PD9U:FAIL, R7C:FAIL, R8P:FAIL, R8Q:FAIL |
| A3 | stable (same team, healthy, steady minutes) any technical |d|>=8 at 24-27: PD9U 0.378 / R7C 0.297 / R8P 0.291 / R8Q 0.295 | R7C 0.22 / R8P 0.23 / R8Q 0.22 reduction vs PD9U | >= 0.20 | R7C:PASS, R8P:PASS, R8Q:PASS |
| A4 | same-team healthy reversal >=8 then >=8 back, worst rating | PD9U 0.0045 / R7C 0.0041 / R8P 0.0039 / R8Q 0.0028 | <= 0.005 | PD9U:PASS, R7C:PASS, R8P:PASS, R8Q:PASS |
| A4' | audit strict estimator (three seasons, 750+ each, low injury), worst rating | OLD 0.0000 / PD9U 0.0089 / R7C 0.0077 / R8P 0.0047 / R8Q 0.0041 | <= 0.005 | PD9U:FAIL, R7C:FAIL, R8P:PASS, R8Q:PASS |
| A5' | study 701 rating channels (regulars, band-pooled mean): largest |lag-1 / lag-2 autocorrelation|; the physical ratings at 28-31 carry the within-band age trend of the mean | PD9U 0.167 / R7C 0.151 / R8P 0.228 / R8Q 0.234 | report | REPORT |
| A5 | growth draws themselves (direct offseason steps, age-specific mean removed): largest |lag-1 / lag-2 corr| over 14 ratings x 4 age bands | PD9U 0.029 / R7C 0.028 / R8P 0.028 / R8Q 0.029 | <= 0.05 | PD9U:PASS, R7C:PASS, R8P:PASS, R8Q:PASS |
| B1 | PD9U: permanent dispersion z ratio outside .85-1.15 (19/24 inside) | bpm 24-27 0.79; ft_pct 28-31 1.32; ft_pct 32+ 1.50; tpar 28-31 1.20; tpar 32+ 1.26 | PD9U failures enter, passes stay | no regressions |
| B1 | R7C: permanent dispersion z ratio outside .85-1.15 (20/24 inside) | bpm 24-27 0.78; bpm 32+ 1.16; tov36 32+ 1.16; tpar <=23 1.26 | PD9U failures enter, passes stay | REGRESS bpm 32+, tov36 32+, tpar <=23 | entered: ft_pct 28-31, ft_pct 32+, tpar 28-31, tpar 32+ |
| B1 | R8P: permanent dispersion z ratio outside .85-1.15 (22/24 inside) | bpm 32+ 1.25; tpar <=23 1.25 | PD9U failures enter, passes stay | REGRESS bpm 32+, tpar <=23 | entered: bpm 24-27, ft_pct 28-31, ft_pct 32+, tpar 28-31, tpar 32+ |
| B1 | R8Q: permanent dispersion z ratio outside .85-1.15 (22/24 inside) | bpm 24-27 0.79; tpar <=23 1.21 | PD9U failures enter, passes stay | REGRESS tpar <=23 | entered: ft_pct 28-31, ft_pct 32+, tpar 28-31, tpar 32+ |
| B2 | permanent corr ast36~tov36 <=27: NBA 0.70; PD9U 0.17 / R7C 0.15 / R8P 0.14 / R8Q 0.17 | |gap| PD9U 0.53 / R7C 0.54 / R8P 0.55 / R8Q 0.52 | gap < PD9U gap | R7C:FAIL, R8P:FAIL, R8Q:FAIL |
| B2 | permanent corr ast36~tov36 28+: NBA 0.70; PD9U 0.27 / R7C 0.28 / R8P 0.29 / R8Q 0.32 | |gap| PD9U 0.43 / R7C 0.43 / R8P 0.41 / R8Q 0.38 | gap < PD9U gap | R7C:FAIL, R8P:PASS, R8Q:PASS |
| B3 | rank mobility r_given_survival: NBA 0.657; PD9U 0.618 / R7C 0.670 / R8P 0.654 / R8Q 0.646 | |gap| PD9U 0.040 / R7C 0.012 / R8P 0.004 / R8Q 0.012 | <= 0.05 | PD9U:PASS, R7C:PASS, R8P:PASS, R8Q:PASS |
| B3 | rank mobility young_top_decile_kept: NBA 0.500; PD9U 0.544 / R7C 0.504 / R8P 0.543 / R8Q 0.561 | |gap| PD9U 0.044 / R7C 0.004 / R8P 0.043 / R8Q 0.061 | <= 0.05 | PD9U:PASS, R7C:PASS, R8P:PASS, R8Q:FAIL (regress) |
| B3 | rank mobility peak_top_from_below_80pct: NBA 0.300; PD9U 0.261 / R7C 0.360 / R8P 0.234 / R8Q 0.229 | |gap| PD9U 0.039 / R7C 0.060 / R8P 0.066 / R8Q 0.071 | <= 0.05 | PD9U:PASS, R7C:FAIL (regress), R8P:FAIL (regress), R8Q:FAIL (regress) |
| B4 | technical rises >= 8 at 21-27: share keeping >= half after 2 years | OLD 0.951 / PD9U 0.865 / R7C 0.877 / R8P 0.891 / R8Q 0.896 | >= 0.80 | PD9U:PASS, R7C:PASS, R8P:PASS, R8Q:PASS |
| B5 | ever elite (top 5% BPM, 1500+ min) by real pick band: 1-5: NBA 0.107 PD9U 0.156 / R7C 0.147 / R8P 0.129 / R8Q 0.156; 15-30: NBA 0.018 PD9U 0.006 / R7C 0.003 / R8P 0.012 / R8Q 0.007; 31-60: NBA 0.013 PD9U 0.003 / R7C 0.001 / R8P 0.003 / R8Q 0.003; 6-14: NBA 0.051 PD9U 0.056 / R7C 0.048 / R8P 0.051 / R8Q 0.073 | RMS gap OLD 0.053 / PD9U 0.026 / R7C 0.022 / R8P 0.012 / R8Q 0.028 | <= PD9U gap | R7C:PASS, R8P:PASS, R8Q:PASS |
| B5 | top-14 failure (no 1000-min season at k >= 3): 1-5: NBA 0.089 PD9U 0.107 / R7C 0.138 / R8P 0.089 / R8Q 0.129; 6-14: NBA 0.182 PD9U 0.245 / R7C 0.250 / R8P 0.192 / R8Q 0.199 | RMS gap OLD 0.055 / PD9U 0.046 / R7C 0.059 / R8P 0.007 / R8Q 0.031 | <= PD9U gap | R7C:FAIL, R8P:PASS, R8Q:PASS |
| C1 | FT% pp/yr, all pairs >=100 FTA, 29-31: NBA -0.12; PD9U -0.24 / R7C -0.19 / R8P -0.18 / R8Q -0.21 | |gap| PD9U 0.13 / R7C 0.08 / R8P 0.07 / R8Q 0.09 | <= 0.25 | PD9U:PASS, R7C:PASS, R8P:PASS, R8Q:PASS |
| C1 | FT% pp/yr, all pairs >=100 FTA, 32-34: NBA -0.32; PD9U -0.67 / R7C -0.28 / R8P -0.45 / R8Q -0.41 | |gap| PD9U 0.35 / R7C 0.04 / R8P 0.13 / R8Q 0.09 | <= 0.25 | PD9U:FAIL, R7C:PASS, R8P:PASS, R8Q:PASS |
| C1 | FT% pp/yr, all pairs >=100 FTA, 35+: NBA -0.35; PD9U -0.58 / R7C -0.59 / R8P -0.44 / R8Q -0.63 | |gap| PD9U 0.23 / R7C 0.24 / R8P 0.09 / R8Q 0.28 | <= 0.25 | PD9U:PASS, R7C:PASS, R8P:PASS, R8Q:FAIL (regress) |
| C2 | FT 2+2-season blocks (250 FTA) falling >= 5pp, ages (28, 31]: NBA 0.121; PD9U 0.216 / R7C 0.128 / R8P 0.150 / R8Q 0.127 | ratio to NBA PD9U 1.79 / R7C 1.06 / R8P 1.24 / R8Q 1.06 | <= 1.4 | PD9U:FAIL, R7C:PASS, R8P:PASS, R8Q:PASS |
| C2 | FT 2+2-season blocks (250 FTA) falling >= 5pp, ages (31, 34]: NBA 0.094; PD9U 0.202 / R7C 0.158 / R8P 0.139 / R8Q 0.146 | ratio to NBA PD9U 2.15 / R7C 1.69 / R8P 1.49 / R8Q 1.56 | <= 1.4 | PD9U:FAIL, R7C:FAIL, R8P:FAIL, R8Q:FAIL |
| C3 | FT >= .80 shooters at 29-31 still >= .80 four years later: NBA 0.804 | PD9U 0.682 / R7C 0.736 / R8P 0.705 / R8Q 0.723 | >= 0.74 | PD9U:FAIL, R7C:FAIL, R8P:FAIL, R8Q:FAIL |
| C4 | bpm yearly change 32–34 (750+ both): NBA -0.513; OLD -0.532 / PD9U -0.475 / R7C -0.462 / R8P -0.526 / R8Q -0.491 | |gap| PD9U 0.038 / R7C 0.051 / R8P 0.012 / R8Q 0.023 | <= 0.15 | PD9U:PASS, R7C:PASS, R8P:PASS, R8Q:PASS |
| C4 | bpm yearly change 35–37 (750+ both): NBA -0.500; OLD -0.476 / PD9U -0.626 / R7C -0.539 / R8P -0.618 / R8Q -0.602 | |gap| PD9U 0.126 / R7C 0.039 / R8P 0.118 / R8Q 0.102 | <= 0.15 | PD9U:PASS, R7C:PASS, R8P:PASS, R8Q:PASS |
| C4 | mpg yearly change 35–37 (750+ both): NBA -2.682; OLD -3.629 / PD9U -2.568 / R7C -2.601 / R8P -3.000 / R8Q -2.861 | |gap| PD9U 0.114 / R7C 0.081 / R8P 0.317 / R8Q 0.178 | <= 0.6 | PD9U:PASS, R7C:PASS, R8P:PASS, R8Q:PASS |
| C5 | 3PA share yearly change 32–34 (pp): NBA 0.42; OLD -0.78 / PD9U -1.78 / R7C -1.03 / R8P -1.01 / R8Q -1.06 | |gap| PD9U 2.19 / R7C 1.45 / R8P 1.43 / R8Q 1.48 | gap <= PD9U gap | R7C:PASS, R8P:PASS, R8Q:PASS |
| C5 | 3PA share yearly change 35–37 (pp): NBA 1.38; OLD -1.04 / PD9U -2.02 / R7C -1.03 / R8P -1.23 / R8Q -1.06 | |gap| PD9U 3.40 / R7C 2.41 / R8P 2.61 / R8Q 2.44 | gap <= PD9U gap | R7C:PASS, R8P:PASS, R8Q:PASS |
| C6 | physical rating single-year drop >= 7 (worst of spd/jmp/endu/stre) | OLD 0.0707 / PD9U 0.0035 / R7C 0.0031 / R8P 0.0029 / R8Q 0.0036 | <= PD9U | R7C:PASS, R8P:PASS, R8Q:PASS |
| C7 | veterans 33-38 at the opening, same arm, two seeds: mean |technical rating difference| after 5 seasons | OLD 5.00 / PD9U 5.64 / R7C 6.12 / R8P 5.75 / R8Q 5.58 | report (not larger than PD9U) | REPORT |
| D1 | bpm: RMS over age bands of (arm - NBA) mean yearly change, in SE units | OLD 3.51 / PD9U 3.12 / R7C 3.31 / R8P 2.06 / R8Q 1.65 | <= PD9U + 1 | R7C:PASS, R8P:PASS, R8Q:PASS |
| D1 | plays36: RMS over age bands of (arm - NBA) mean yearly change, in SE units | OLD 7.86 / PD9U 6.59 / R7C 7.42 / R8P 6.66 / R8Q 6.80 | <= PD9U + 1 | R7C:PASS, R8P:PASS, R8Q:PASS |
| D1 | tpar: RMS over age bands of (arm - NBA) mean yearly change, in SE units | OLD 10.00 / PD9U 13.43 / R7C 10.41 / R8P 11.01 / R8Q 10.99 | <= PD9U + 1 | R7C:PASS, R8P:PASS, R8Q:PASS |
| D1 | ft_pct: RMS over age bands of (arm - NBA) mean yearly change, in SE units | OLD 2.66 / PD9U 1.70 / R7C 1.72 / R8P 1.19 / R8Q 1.92 | <= PD9U + 1 | R7C:PASS, R8P:PASS, R8Q:PASS |
| D1 | ast36: RMS over age bands of (arm - NBA) mean yearly change, in SE units | OLD 6.01 / PD9U 3.38 / R7C 2.96 / R8P 2.45 / R8Q 1.85 | <= PD9U + 1 | R7C:PASS, R8P:PASS, R8Q:PASS |
| D1 | blk36: RMS over age bands of (arm - NBA) mean yearly change, in SE units | OLD 6.25 / PD9U 2.26 / R7C 2.50 / R8P 2.37 / R8Q 2.74 | <= PD9U + 1 | R7C:PASS, R8P:PASS, R8Q:PASS |
| D1 | mpg: RMS over age bands of (arm - NBA) mean yearly change, in SE units | OLD 8.25 / PD9U 3.33 / R7C 2.79 / R8P 5.27 / R8Q 5.36 | <= PD9U + 1 | R7C:PASS, R8P:FAIL, R8Q:FAIL |
| E1 | first POT at 19-22 exceeded by 29 (survivors) | OLD 0.274 / PD9U 0.243 / R7C 0.224 / R8P 0.249 / R8Q 0.259 | within 0.05 of 0.27 | PD9U:PASS, R7C:PASS, R8P:PASS, R8Q:PASS |
| E2 | corr(rating at 22, rating at 27) fg: OLD 0.82 / PD9U 0.67 / R7C 0.72 / R8P 0.69 / R8Q 0.72; ft: OLD 0.85 / PD9U 0.82 / R7C 0.83 / R8P 0.82 / R8Q 0.82; ins: OLD 0.88 / PD9U 0.77 / R7C 0.79 / R8P 0.79 / R8Q 0.80; oiq: OLD 0.80 / PD9U 0.72 / R7C 0.72 / R8P 0.70 / R8Q 0.69; ovr: OLD 0.64 / PD9U 0.85 / R7C 0.86 / R8P 0.84 / R8Q 0.85; tp: OLD 0.86 / PD9U 0.87 / R7C 0.87 / R8P 0.87 / R8Q 0.87 |  | report | REPORT |
| F | regulars (1000+ min) per league-season by age: 24-26: OLD 79.6 / PD9U 60.0 / R7C 59.0 / R8P 64.9 / R8Q 65.0; 27-30: OLD 85.8 / PD9U 90.0 / R7C 88.4 / R8P 94.4 / R8Q 93.3; 31-34: OLD 42.9 / PD9U 61.8 / R7C 63.0 / R8P 57.5 / R8Q 58.0; 35+: OLD 13.1 / PD9U 22.6 / R7C 24.9 / R8P 20.0 / R8Q 19.8; <=23: OLD 50.2 / PD9U 37.8 / R7C 36.7 / R8P 36.6 / R8Q 36.0 |  | report | REPORT |
| F | minutes share <=22 / 35+ (seasons 6-10): NBA 0.131/0.057; OLD 0.113/0.047; PD9U 0.085/0.080; R7C 0.083/0.087; R8P 0.078/0.069; R8Q 0.076/0.070 |  | report | REPORT |
