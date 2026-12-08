# Acceptance check_holdout

| item | measure | value | line | verdict |
|---|---|---|---|---|
| A1 | R7A: max |mean - PD9U| per year, all ratings except veteran ft/tp (28+) | max 0.00 | <= 0.3 | PASS |
| A1 | R7C: max |mean - PD9U| per year, all ratings except veteran ft/tp (28+) | max 0.00 | <= 0.3 | PASS |
| A2a | largest adjacent-age sd ratio, any rating, 20-38 (spec) | PD9U 1.667 / R7A 1.222 / R7C 1.222 | <= 1.25 | PD9U:FAIL, R7A:PASS, R7C:PASS |
| A2b | share any technical |d|>=8 at 27 / at 28 | PD9U 4.23 / R7A 1.45 / R7C 1.39 | 0.75-1.33 | PD9U:FAIL, R7A:FAIL, R7C:FAIL |
| A3 | stable (same team, healthy, steady minutes) any technical |d|>=8 at 24-27: PD9U 0.386 / R7A 0.270 / R7C 0.286 | R7A 0.30 / R7C 0.26 reduction vs PD9U | >= 0.20 | R7A:PASS, R7C:PASS |
| A4 | same-team healthy reversal >=8 then >=8 back, worst rating | PD9U 0.0044 / R7A 0.0038 / R7C 0.0037 | <= 0.005 | PD9U:PASS, R7A:PASS, R7C:PASS |
| A4' | audit strict estimator (three seasons, 750+ each, low injury), worst rating | OLD 0.0000 / PD9U 0.0069 / R7A 0.0085 / R7C 0.0068 | <= 0.005 | PD9U:FAIL, R7A:FAIL, R7C:FAIL |
| A5' | study 701 rating channels (regulars, band-pooled mean): largest |lag-1 / lag-2 autocorrelation|; the physical ratings at 28-31 carry the within-band age trend of the mean | PD9U 0.159 / R7A 0.159 / R7C 0.148 | report | REPORT |
| A5 | growth draws themselves (direct offseason steps, age-specific mean removed): largest |lag-1 / lag-2 corr| over 14 ratings x 4 age bands | PD9U 0.036 / R7A 0.033 / R7C 0.044 | <= 0.05 | PD9U:PASS, R7A:PASS, R7C:PASS |
| B1 | PD9U: permanent dispersion z ratio outside .85-1.15 (19/24 inside) | bpm 24-27 0.77; ft_pct 28-31 1.25; ft_pct 32+ 1.45; tpar 28-31 1.21; tpar 32+ 1.29 | PD9U failures enter, passes stay | no regressions |
| B1 | R7A: permanent dispersion z ratio outside .85-1.15 (21/24 inside) | bpm 24-27 0.76; ft_pct 32+ 1.24; tov36 32+ 1.17 | PD9U failures enter, passes stay | REGRESS tov36 32+ | entered: ft_pct 28-31, tpar 28-31, tpar 32+ |
| B1 | R7C: permanent dispersion z ratio outside .85-1.15 (21/24 inside) | bpm 24-27 0.75; tov36 32+ 1.20; tpar <=23 1.22 | PD9U failures enter, passes stay | REGRESS tov36 32+, tpar <=23 | entered: ft_pct 28-31, ft_pct 32+, tpar 28-31, tpar 32+ |
| B2 | permanent corr ast36~tov36 <=27: NBA 0.70; PD9U 0.17 / R7A 0.15 / R7C 0.14 | |gap| PD9U 0.53 / R7A 0.54 / R7C 0.55 | gap < PD9U gap | R7A:FAIL, R7C:FAIL |
| B2 | permanent corr ast36~tov36 28+: NBA 0.70; PD9U 0.28 / R7A 0.29 / R7C 0.28 | |gap| PD9U 0.43 / R7A 0.41 / R7C 0.42 | gap < PD9U gap | R7A:FAIL, R7C:FAIL |
| B3 | rank mobility r_given_survival: NBA 0.657; PD9U 0.650 / R7A 0.607 / R7C 0.654 | |gap| PD9U 0.008 / R7A 0.051 / R7C 0.004 | <= 0.05 | PD9U:PASS, R7A:FAIL (regress), R7C:PASS |
| B3 | rank mobility young_top_decile_kept: NBA 0.500; PD9U 0.583 / R7A 0.539 / R7C 0.497 | |gap| PD9U 0.083 / R7A 0.039 / R7C 0.003 | <= 0.05 | PD9U:FAIL, R7A:PASS, R7C:PASS |
| B3 | rank mobility peak_top_from_below_80pct: NBA 0.300; PD9U 0.200 / R7A 0.200 / R7C 0.331 | |gap| PD9U 0.100 / R7A 0.100 / R7C 0.031 | <= 0.05 | PD9U:FAIL, R7A:FAIL, R7C:PASS |
| B4 | technical rises >= 8 at 21-27: share keeping >= half after 2 years | OLD 0.951 / PD9U 0.864 / R7A 0.874 / R7C 0.876 | >= 0.80 | PD9U:PASS, R7A:PASS, R7C:PASS |
| B5 | ever elite (top 5% BPM, 1500+ min) by real pick band: 1-5: NBA 0.107 PD9U 0.170 / R7A 0.134 / R7C 0.143; 15-30: NBA 0.018 PD9U 0.006 / R7A 0.003 / R7C 0.006; 31-60: NBA 0.013 PD9U 0.002 / R7A 0.006 / R7C 0.000; 6-14: NBA 0.051 PD9U 0.051 / R7A 0.030 / R7C 0.045 | RMS gap OLD 0.056 / PD9U 0.032 / R7A 0.019 / R7C 0.020 | <= PD9U gap | R7A:PASS, R7C:PASS |
| B5 | top-14 failure (no 1000-min season at k >= 3): 1-5: NBA 0.089 PD9U 0.107 / R7A 0.134 / R7C 0.161; 6-14: NBA 0.182 PD9U 0.237 / R7A 0.253 / R7C 0.242 | RMS gap OLD 0.036 / PD9U 0.041 / R7A 0.059 / R7C 0.066 | <= PD9U gap | R7A:FAIL, R7C:FAIL |
| C1 | FT% pp/yr, all pairs >=100 FTA, 29-31: NBA -0.12; PD9U -0.26 / R7A -0.35 / R7C -0.23 | |gap| PD9U 0.15 / R7A 0.23 / R7C 0.11 | <= 0.25 | PD9U:PASS, R7A:PASS, R7C:PASS |
| C1 | FT% pp/yr, all pairs >=100 FTA, 32-34: NBA -0.32; PD9U -0.56 / R7A -0.38 / R7C -0.24 | |gap| PD9U 0.24 / R7A 0.06 / R7C 0.08 | <= 0.25 | PD9U:PASS, R7A:PASS, R7C:PASS |
| C1 | FT% pp/yr, all pairs >=100 FTA, 35+: NBA -0.35; PD9U -0.57 / R7A -0.51 / R7C -0.52 | |gap| PD9U 0.22 / R7A 0.16 / R7C 0.17 | <= 0.25 | PD9U:PASS, R7A:PASS, R7C:PASS |
| C2 | FT 2+2-season blocks (250 FTA) falling >= 5pp, ages (28, 31]: NBA 0.121; PD9U 0.197 / R7A 0.146 / R7C 0.110 | ratio to NBA PD9U 1.64 / R7A 1.21 / R7C 0.92 | <= 1.4 | PD9U:FAIL, R7A:PASS, R7C:PASS |
| C2 | FT 2+2-season blocks (250 FTA) falling >= 5pp, ages (31, 34]: NBA 0.094; PD9U 0.160 / R7A 0.152 / R7C 0.160 | ratio to NBA PD9U 1.71 / R7A 1.63 / R7C 1.71 | <= 1.4 | PD9U:FAIL, R7A:FAIL, R7C:FAIL |
| C3 | FT >= .80 shooters at 29-31 still >= .80 four years later: NBA 0.804 | PD9U 0.700 / R7A 0.679 / R7C 0.733 | >= 0.74 | PD9U:FAIL, R7A:FAIL, R7C:FAIL |
| C4 | bpm yearly change 32–34 (750+ both): NBA -0.513; OLD -0.502 / PD9U -0.454 / R7A -0.484 / R7C -0.453 | |gap| PD9U 0.060 / R7A 0.029 / R7C 0.061 | <= 0.15 | PD9U:PASS, R7A:PASS, R7C:PASS |
| C4 | bpm yearly change 35–37 (750+ both): NBA -0.500; OLD -0.381 / PD9U -0.640 / R7A -0.504 / R7C -0.576 | |gap| PD9U 0.140 / R7A 0.004 / R7C 0.076 | <= 0.15 | PD9U:PASS, R7A:PASS, R7C:PASS |
| C4 | mpg yearly change 35–37 (750+ both): NBA -2.682; OLD -3.424 / PD9U -2.444 / R7A -2.343 / R7C -2.526 | |gap| PD9U 0.238 / R7A 0.339 / R7C 0.156 | <= 0.6 | PD9U:PASS, R7A:PASS, R7C:PASS |
| C5 | 3PA share yearly change 32–34 (pp): NBA 0.42; OLD -0.74 / PD9U -1.75 / R7A -1.27 / R7C -1.02 | |gap| PD9U 2.17 / R7A 1.69 / R7C 1.44 | gap <= PD9U gap | R7A:PASS, R7C:PASS |
| C5 | 3PA share yearly change 35–37 (pp): NBA 1.38; OLD -0.94 / PD9U -1.91 / R7A -1.53 / R7C -0.94 | |gap| PD9U 3.29 / R7A 2.91 / R7C 2.32 | gap <= PD9U gap | R7A:PASS, R7C:PASS |
| C6 | physical rating single-year drop >= 7 (worst of spd/jmp/endu/stre) | OLD 0.0710 / PD9U 0.0040 / R7A 0.0026 / R7C 0.0032 | <= PD9U | R7A:PASS, R7C:PASS |
| C7 | veterans 33-38 at the opening, same arm, two seeds: mean |technical rating difference| after 5 seasons | OLD 5.38 / PD9U 6.16 / R7A 5.06 / R7C 4.66 | report (not larger than PD9U) | REPORT |
| D1 | bpm: RMS over age bands of (arm - NBA) mean yearly change, in SE units | OLD 2.70 / PD9U 2.67 / R7A 2.72 / R7C 2.73 | <= PD9U + 1 | R7A:PASS, R7C:PASS |
| D1 | plays36: RMS over age bands of (arm - NBA) mean yearly change, in SE units | OLD 6.17 / PD9U 5.09 / R7A 5.41 / R7C 5.45 | <= PD9U + 1 | R7A:PASS, R7C:PASS |
| D1 | tpar: RMS over age bands of (arm - NBA) mean yearly change, in SE units | OLD 7.86 / PD9U 10.34 / R7A 8.97 / R7C 8.14 | <= PD9U + 1 | R7A:PASS, R7C:PASS |
| D1 | ft_pct: RMS over age bands of (arm - NBA) mean yearly change, in SE units | OLD 2.30 / PD9U 1.33 / R7A 1.14 / R7C 1.28 | <= PD9U + 1 | R7A:PASS, R7C:PASS |
| D1 | ast36: RMS over age bands of (arm - NBA) mean yearly change, in SE units | OLD 4.85 / PD9U 2.89 / R7A 2.76 / R7C 2.47 | <= PD9U + 1 | R7A:PASS, R7C:PASS |
| D1 | blk36: RMS over age bands of (arm - NBA) mean yearly change, in SE units | OLD 4.91 / PD9U 2.05 / R7A 1.99 / R7C 1.96 | <= PD9U + 1 | R7A:PASS, R7C:PASS |
| D1 | mpg: RMS over age bands of (arm - NBA) mean yearly change, in SE units | OLD 6.41 / PD9U 2.86 / R7A 2.22 / R7C 2.22 | <= PD9U + 1 | R7A:PASS, R7C:PASS |
| E1 | first POT at 19-22 exceeded by 29 (survivors) | OLD 0.278 / PD9U 0.221 / R7A 0.239 / R7C 0.240 | within 0.05 of 0.27 | PD9U:PASS, R7A:PASS, R7C:PASS |
| E2 | corr(rating at 22, rating at 27) fg: OLD 0.82 / PD9U 0.68 / R7A 0.73 / R7C 0.70; ft: OLD 0.85 / PD9U 0.83 / R7A 0.82 / R7C 0.83; ins: OLD 0.88 / PD9U 0.77 / R7A 0.80 / R7C 0.79; oiq: OLD 0.80 / PD9U 0.72 / R7A 0.71 / R7C 0.71; ovr: OLD 0.65 / PD9U 0.86 / R7A 0.86 / R7C 0.85; tp: OLD 0.86 / PD9U 0.87 / R7A 0.87 / R7C 0.87 |  | report | REPORT |
| F | regulars (1000+ min) per league-season by age: 24-26: OLD 79.4 / PD9U 59.6 / R7A 59.1 / R7C 59.5; 27-30: OLD 85.3 / PD9U 89.9 / R7A 88.9 / R7C 88.8; 31-34: OLD 43.1 / PD9U 61.5 / R7A 62.5 / R7C 62.8; 35+: OLD 13.2 / PD9U 23.3 / R7A 24.5 / R7C 25.7; <=23: OLD 51.3 / PD9U 37.4 / R7A 37.8 / R7C 36.3 |  | report | REPORT |
| F | minutes share <=22 / 35+ (seasons 6-10): NBA 0.131/0.057; OLD 0.114/0.047; PD9U 0.084/0.083; R7A 0.082/0.086; R7C 0.083/0.088 |  | report | REPORT |
