# Acceptance check_pooled

| item | measure | value | line | verdict |
|---|---|---|---|---|
| A1 | R8Q: max |mean - PD9U| per year, all ratings except veteran ft/tp (28+) | max 0.00 | <= 0.3 | PASS |
| A1 | R8L: max |mean - PD9U| per year, all ratings except veteran ft/tp (28+) | max 0.00 | <= 0.3 | PASS |
| A2a | largest adjacent-age sd ratio, any rating, 20-38 (spec) | PD9U 1.667 / R8Q 1.222 / R8L 1.222 | <= 1.25 | PD9U:FAIL, R8Q:PASS, R8L:PASS |
| A2b | share any technical |d|>=8 at 27 / at 28 | PD9U 3.96 / R8Q 1.38 / R8L 1.40 | 0.75-1.33 | PD9U:FAIL, R8Q:FAIL, R8L:FAIL |
| A3 | stable (same team, healthy, steady minutes) any technical |d|>=8 at 24-27: PD9U 0.378 / R8Q 0.295 / R8L 0.267 | R8Q 0.22 / R8L 0.29 reduction vs PD9U | >= 0.20 | R8Q:PASS, R8L:PASS |
| A4 | same-team healthy reversal >=8 then >=8 back, worst rating | PD9U 0.0045 / R8Q 0.0028 / R8L 0.0038 | <= 0.005 | PD9U:PASS, R8Q:PASS, R8L:PASS |
| A4' | audit strict estimator (three seasons, 750+ each, low injury), worst rating | OLD 0.0000 / PD9U 0.0089 / R8L 0.0059 / R8Q 0.0041 | <= 0.005 | PD9U:FAIL, R8Q:PASS, R8L:FAIL |
| A5' | study 701 rating channels (regulars, band-pooled mean): largest |lag-1 / lag-2 autocorrelation|; the physical ratings at 28-31 carry the within-band age trend of the mean | PD9U 0.167 / R8Q 0.234 / R8L 0.244 | report | REPORT |
| A5 | growth draws themselves (direct offseason steps, age-specific mean removed): largest |lag-1 / lag-2 corr| over 14 ratings x 4 age bands | PD9U 0.029 / R8L 0.031 / R8Q 0.029 | <= 0.05 | PD9U:PASS, R8Q:PASS, R8L:PASS |
| B1 | PD9U: permanent dispersion z ratio outside .85-1.15 (19/24 inside) | bpm 24-27 0.79; ft_pct 28-31 1.32; ft_pct 32+ 1.50; tpar 28-31 1.20; tpar 32+ 1.26 | PD9U failures enter, passes stay | no regressions |
| B1 | R8Q: permanent dispersion z ratio outside .85-1.15 (22/24 inside) | bpm 24-27 0.79; tpar <=23 1.21 | PD9U failures enter, passes stay | REGRESS tpar <=23 | entered: ft_pct 28-31, ft_pct 32+, tpar 28-31, tpar 32+ |
| B1 | R8L: permanent dispersion z ratio outside .85-1.15 (20/24 inside) | ast36 32+ 1.22; ft_pct 28-31 1.17; ft_pct 32+ 1.17; tpar <=23 1.24 | PD9U failures enter, passes stay | REGRESS ast36 32+, tpar <=23 | entered: bpm 24-27, tpar 28-31, tpar 32+ |
| B2 | permanent corr ast36~tov36 <=27: NBA 0.70; PD9U 0.17 / R8Q 0.17 / R8L 0.22 | |gap| PD9U 0.53 / R8Q 0.52 / R8L 0.47 | gap < PD9U gap | R8Q:FAIL, R8L:PASS |
| B2 | permanent corr ast36~tov36 28+: NBA 0.70; PD9U 0.27 / R8Q 0.32 / R8L 0.31 | |gap| PD9U 0.43 / R8Q 0.38 / R8L 0.39 | gap < PD9U gap | R8Q:PASS, R8L:PASS |
| B3 | rank mobility r_given_survival: NBA 0.657; PD9U 0.618 / R8Q 0.646 / R8L 0.651 | |gap| PD9U 0.040 / R8Q 0.012 / R8L 0.007 | <= 0.05 | PD9U:PASS, R8Q:PASS, R8L:PASS |
| B3 | rank mobility young_top_decile_kept: NBA 0.500; PD9U 0.544 / R8Q 0.561 / R8L 0.525 | |gap| PD9U 0.044 / R8Q 0.061 / R8L 0.025 | <= 0.05 | PD9U:PASS, R8Q:FAIL (regress), R8L:PASS |
| B3 | rank mobility peak_top_from_below_80pct: NBA 0.300; PD9U 0.261 / R8Q 0.229 / R8L 0.298 | |gap| PD9U 0.039 / R8Q 0.071 / R8L 0.002 | <= 0.05 | PD9U:PASS, R8Q:FAIL (regress), R8L:PASS |
| B3' | rank mobility r_given_survival, powered NBA reference (sim-cell-shaped windows 1994-2014, n >= 23 each): NBA 0.717 (se 0.031); PD9U 0.618 / R8Q 0.646 / R8L 0.651 | z PD9U -2.16 / R8Q -1.64 / R8L -1.42 | |z| <= 2 | PD9U:FAIL, R8Q:PASS, R8L:PASS |
| B3' | rank mobility young_top_decile_kept, powered NBA reference (sim-cell-shaped windows 1994-2014, n >= 23 each): NBA 0.529 (se 0.047); PD9U 0.544 / R8Q 0.561 / R8L 0.525 | z PD9U 0.20 / R8Q 0.40 / R8L -0.05 | |z| <= 2 | PD9U:PASS, R8Q:PASS, R8L:PASS |
| B3' | rank mobility peak_top_from_below_80pct, powered NBA reference (sim-cell-shaped windows 1994-2014, n >= 23 each): NBA 0.174 (se 0.066); PD9U 0.261 / R8Q 0.229 / R8L 0.298 | z PD9U 1.09 / R8Q 0.69 / R8L 1.31 | |z| <= 2 | PD9U:PASS, R8Q:PASS, R8L:PASS |
| B4 | technical rises >= 8 at 21-27: share keeping >= half after 2 years | OLD 0.951 / PD9U 0.865 / R8Q 0.896 / R8L 0.897 | >= 0.80 | PD9U:PASS, R8Q:PASS, R8L:PASS |
| B5 | ever elite (top 5% BPM, 1500+ min) by real pick band: 1-5: NBA 0.107 PD9U 0.156 / R8Q 0.156 / R8L 0.184; 15-30: NBA 0.018 PD9U 0.006 / R8Q 0.007 / R8L 0.012; 31-60: NBA 0.013 PD9U 0.003 / R8Q 0.003 / R8L 0.003; 6-14: NBA 0.051 PD9U 0.056 / R8Q 0.073 / R8L 0.063 | RMS gap OLD 0.053 / PD9U 0.026 / R8Q 0.028 / R8L 0.039 | <= PD9U gap | R8Q:PASS, R8L:FAIL |
| B5 | top-14 failure (no 1000-min season at k >= 3): 1-5: NBA 0.089 PD9U 0.107 / R8Q 0.129 / R8L 0.117; 6-14: NBA 0.182 PD9U 0.245 / R8Q 0.199 / R8L 0.189 | RMS gap OLD 0.055 / PD9U 0.046 / R8Q 0.031 / R8L 0.020 | <= PD9U gap | R8Q:PASS, R8L:PASS |
| B5' | late picks (15-60) ever elite, powered NBA reference 0.014 (draftees 1988-2018, n 1127): OLD 0.020 / PD9U 0.004 / R8Q 0.005 / R8L 0.007 | z OLD 1.29 / PD9U -2.17 / R8Q -2.02 / R8L -1.63 | |z| <= 2 | PD9U:FAIL, R8Q:FAIL, R8L:PASS |
| B5' | ever elite by pick band ['1-5', '6-14', '15-30', '31-60'], powered NBA reference 0.187,0.050,0.020,0.010; OLD 0.202,0.093,0.033,0.010; PD9U 0.156,0.056,0.006,0.003; R8Q 0.156,0.073,0.007,0.003; R8L 0.184,0.063,0.012,0.003 | max |z| OLD 2.52 / PD9U 1.65 / R8Q 1.48 / R8L 1.42 | max |z| <= 2 | PD9U:PASS, R8Q:PASS, R8L:PASS |
| B5' | top-14 failure by pick band ['1-5', '6-14'], powered NBA reference 0.077,0.216; OLD 0.108,0.258; PD9U 0.107,0.245; R8Q 0.129,0.199; R8L 0.117,0.189 | max |z| OLD 1.30 / PD9U 1.06 / R8Q 1.86 / R8L 1.40 | max |z| <= 2 | PD9U:PASS, R8Q:PASS, R8L:PASS |
| B6 | variance of the 1-season change of standardized BPM, age <=23, ratio to NBA (0.422) | OLD 1.14 / PD9U 0.86 / R8Q 0.88 / R8L 0.94 | report | REPORT |
| B6 | variance of the 4-season change of standardized BPM, age <=23, ratio to NBA (0.904) | OLD 1.32 / PD9U 0.73 / R8Q 0.77 / R8L 0.85 | 0.85-1.15 | PD9U:FAIL, R8Q:FAIL, R8L:PASS |
| B6 | variance of the 1-season change of standardized BPM, age 24-27, ratio to NBA (0.405) | OLD 0.89 / PD9U 0.79 / R8Q 0.79 / R8L 0.85 | report | REPORT |
| B6 | variance of the 4-season change of standardized BPM, age 24-27, ratio to NBA (0.679) | OLD 1.06 / PD9U 0.78 / R8Q 0.77 / R8L 0.86 | 0.85-1.15 | PD9U:FAIL, R8Q:FAIL, R8L:PASS |
| B6 | variance of the 1-season change of standardized BPM, age 28-31, ratio to NBA (0.389) | OLD 0.80 / PD9U 0.77 / R8Q 0.80 / R8L 0.82 | report | REPORT |
| B6 | variance of the 4-season change of standardized BPM, age 28-31, ratio to NBA (0.610) | OLD 1.21 / PD9U 0.81 / R8Q 0.83 / R8L 0.89 | 0.85-1.15 | PD9U:FAIL, R8Q:FAIL, R8L:PASS |
| C1' | FT% pp/yr 29-31, gap in combined standard errors (NBA se 0.15) | z PD9U -0.76 / R8Q -0.56 / R8L -0.59 | |z| <= 2 | PD9U:PASS, R8Q:PASS, R8L:PASS |
| C1 | FT% pp/yr, all pairs >=100 FTA, 29-31: NBA -0.12; PD9U -0.24 / R8Q -0.21 / R8L -0.21 | |gap| PD9U 0.13 / R8Q 0.09 / R8L 0.10 | <= 0.25 | PD9U:PASS, R8Q:PASS, R8L:PASS |
| C1' | FT% pp/yr 32-34, gap in combined standard errors (NBA se 0.20) | z PD9U -1.60 / R8Q -0.40 / R8L -0.35 | |z| <= 2 | PD9U:PASS, R8Q:PASS, R8L:PASS |
| C1 | FT% pp/yr, all pairs >=100 FTA, 32-34: NBA -0.32; PD9U -0.67 / R8Q -0.41 / R8L -0.40 | |gap| PD9U 0.35 / R8Q 0.09 / R8L 0.08 | <= 0.25 | PD9U:FAIL, R8Q:PASS, R8L:PASS |
| C1' | FT% pp/yr 35+, gap in combined standard errors (NBA se 0.25) | z PD9U -0.83 / R8Q -1.01 / R8L -0.52 | |z| <= 2 | PD9U:PASS, R8Q:PASS, R8L:PASS |
| C1 | FT% pp/yr, all pairs >=100 FTA, 35+: NBA -0.35; PD9U -0.58 / R8Q -0.63 / R8L -0.50 | |gap| PD9U 0.23 / R8Q 0.28 / R8L 0.14 | <= 0.25 | PD9U:PASS, R8Q:FAIL (regress), R8L:PASS |
| C2 | FT 2+2-season blocks (250 FTA) falling >= 5pp, ages (28, 31]: NBA 0.121; PD9U 0.216 / R8Q 0.127 / R8L 0.138 | ratio to NBA PD9U 1.79 / R8Q 1.06 / R8L 1.14 | <= 1.4 | PD9U:FAIL, R8Q:PASS, R8L:PASS |
| C2 | FT 2+2-season blocks (250 FTA) falling >= 5pp, ages (31, 34]: NBA 0.094; PD9U 0.202 / R8Q 0.146 / R8L 0.146 | ratio to NBA PD9U 2.15 / R8Q 1.56 / R8L 1.56 | <= 1.4 | PD9U:FAIL, R8Q:FAIL, R8L:FAIL |
| C3 | FT >= .80 shooters at 29-31 still >= .80 four years later: NBA 0.804 | PD9U 0.682 / R8Q 0.723 / R8L 0.743 | >= 0.74 | PD9U:FAIL, R8Q:FAIL, R8L:PASS |
| C4 | bpm yearly change 32–34 (750+ both): NBA -0.513; OLD -0.532 / PD9U -0.475 / R8Q -0.491 / R8L -0.574 | |gap| PD9U 0.038 / R8Q 0.023 / R8L 0.061 | <= 0.15 | PD9U:PASS, R8Q:PASS, R8L:PASS |
| C4 | bpm yearly change 35–37 (750+ both): NBA -0.500; OLD -0.476 / PD9U -0.626 / R8Q -0.602 / R8L -0.553 | |gap| PD9U 0.126 / R8Q 0.102 / R8L 0.054 | <= 0.15 | PD9U:PASS, R8Q:PASS, R8L:PASS |
| C4 | mpg yearly change 35–37 (750+ both): NBA -2.682; OLD -3.629 / PD9U -2.568 / R8Q -2.861 / R8L -3.030 | |gap| PD9U 0.114 / R8Q 0.178 / R8L 0.348 | <= 0.6 | PD9U:PASS, R8Q:PASS, R8L:PASS |
| C5 | 3PA share yearly change 32–34 (pp): NBA 0.42; OLD -0.78 / PD9U -1.78 / R8Q -1.06 / R8L -1.14 | |gap| PD9U 2.19 / R8Q 1.48 / R8L 1.56 | gap <= PD9U gap | R8Q:PASS, R8L:PASS |
| C5 | 3PA share yearly change 35–37 (pp): NBA 1.38; OLD -1.04 / PD9U -2.02 / R8Q -1.06 / R8L -1.24 | |gap| PD9U 3.40 / R8Q 2.44 / R8L 2.62 | gap <= PD9U gap | R8Q:PASS, R8L:PASS |
| C6 | physical rating single-year drop >= 7 (worst of spd/jmp/endu/stre) | OLD 0.0707 / PD9U 0.0035 / R8Q 0.0036 / R8L 0.0033 | <= PD9U | R8Q:PASS, R8L:PASS |
| C7 | veterans 33-38 at the opening, same arm, two seeds: mean |technical rating difference| after 5 seasons | OLD 5.00 / PD9U 5.64 / R8L 5.31 / R8Q 5.58 | report (not larger than PD9U) | REPORT |
| D1 | bpm: RMS over age bands of (arm - NBA) mean yearly change, in SE units | OLD 3.35 / PD9U 3.01 / R8Q 1.58 / R8L 1.28 | <= PD9U + 1 | R8Q:PASS, R8L:PASS |
| D1 | plays36: RMS over age bands of (arm - NBA) mean yearly change, in SE units | OLD 7.38 / PD9U 6.19 / R8Q 6.38 / R8L 6.67 | <= PD9U + 1 | R8Q:PASS, R8L:PASS |
| D1 | tpar: RMS over age bands of (arm - NBA) mean yearly change, in SE units | OLD 9.17 / PD9U 12.33 / R8Q 10.11 / R8L 10.37 | <= PD9U + 1 | R8Q:PASS, R8L:PASS |
| D1 | ft_pct: RMS over age bands of (arm - NBA) mean yearly change, in SE units | OLD 2.52 / PD9U 1.59 / R8Q 1.82 / R8L 1.26 | <= PD9U + 1 | R8Q:PASS, R8L:PASS |
| D1 | ast36: RMS over age bands of (arm - NBA) mean yearly change, in SE units | OLD 5.75 / PD9U 3.23 / R8Q 1.77 / R8L 2.04 | <= PD9U + 1 | R8Q:PASS, R8L:PASS |
| D1 | blk36: RMS over age bands of (arm - NBA) mean yearly change, in SE units | OLD 5.90 / PD9U 2.14 / R8Q 2.58 / R8L 2.54 | <= PD9U + 1 | R8Q:PASS, R8L:PASS |
| D1 | mpg: RMS over age bands of (arm - NBA) mean yearly change, in SE units | OLD 7.79 / PD9U 3.15 / R8Q 5.09 / R8L 4.99 | <= PD9U + 1 | R8Q:FAIL, R8L:FAIL |
| E1 | first POT at 19-22 exceeded by 29 (survivors) | OLD 0.274 / PD9U 0.243 / R8Q 0.259 / R8L 0.204 | within 0.05 of 0.27 | PD9U:PASS, R8Q:PASS, R8L:FAIL (regress) |
| E2 | corr(rating at 22, rating at 27) fg: OLD 0.82 / PD9U 0.67 / R8Q 0.72 / R8L 0.71; ft: OLD 0.85 / PD9U 0.82 / R8Q 0.82 / R8L 0.82; ins: OLD 0.88 / PD9U 0.77 / R8Q 0.80 / R8L 0.80; oiq: OLD 0.80 / PD9U 0.72 / R8Q 0.69 / R8L 0.70; ovr: OLD 0.64 / PD9U 0.85 / R8Q 0.85 / R8L 0.79; tp: OLD 0.86 / PD9U 0.87 / R8Q 0.87 / R8L 0.87 |  | report | REPORT |
| F | regulars (1000+ min) per league-season by age: 24-26: OLD 79.6 / PD9U 60.0 / R8Q 65.0 / R8L 64.6; 27-30: OLD 85.8 / PD9U 90.0 / R8Q 93.3 / R8L 95.2; 31-34: OLD 42.9 / PD9U 61.8 / R8Q 58.0 / R8L 58.1; 35+: OLD 13.1 / PD9U 22.6 / R8Q 19.8 / R8L 20.0; <=23: OLD 50.2 / PD9U 37.8 / R8Q 36.0 / R8L 35.4 |  | report | REPORT |
| F | minutes share <=22 / 35+ (seasons 6-10): NBA 0.131/0.057; OLD 0.113/0.047; PD9U 0.085/0.080; R8L 0.075/0.070; R8Q 0.076/0.070 |  | report | REPORT |
