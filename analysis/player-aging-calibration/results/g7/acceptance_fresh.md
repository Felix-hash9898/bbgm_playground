# Acceptance check_fresh

| item | measure | value | line | verdict |
|---|---|---|---|---|
| A1 | R8Q: max |mean - PD9U| per year, all ratings except veteran ft/tp (28+) | max 0.00 | <= 0.3 | PASS |
| A1 | R8L: max |mean - PD9U| per year, all ratings except veteran ft/tp (28+) | max 0.00 | <= 0.3 | PASS |
| A2a | largest adjacent-age sd ratio, any rating, 20-38 (spec) | PD9U 1.667 / R8Q 1.222 / R8L 1.222 | <= 1.25 | PD9U:FAIL, R8Q:PASS, R8L:PASS |
| A2b | share any technical |d|>=8 at 27 / at 28 | PD9U 3.67 / R8Q 1.37 / R8L 1.39 | 0.75-1.33 | PD9U:FAIL, R8Q:FAIL, R8L:FAIL |
| A3 | stable (same team, healthy, steady minutes) any technical |d|>=8 at 24-27: PD9U 0.381 / R8Q 0.295 / R8L 0.271 | R8Q 0.22 / R8L 0.29 reduction vs PD9U | >= 0.20 | R8Q:PASS, R8L:PASS |
| A4 | same-team healthy reversal >=8 then >=8 back, worst rating | PD9U 0.0043 / R8Q 0.0028 / R8L 0.0025 | <= 0.005 | PD9U:PASS, R8Q:PASS, R8L:PASS |
| A4' | audit strict estimator (three seasons, 750+ each, low injury), worst rating | OLD 0.0000 / PD9U 0.0112 / R8L 0.0050 / R8Q 0.0051 | <= 0.005 | PD9U:FAIL, R8Q:FAIL, R8L:PASS |
| A5' | study 701 rating channels (regulars, band-pooled mean): largest |lag-1 / lag-2 autocorrelation|; the physical ratings at 28-31 carry the within-band age trend of the mean | PD9U 0.166 / R8Q 0.238 / R8L 0.242 | report | REPORT |
| A5 | growth draws themselves (direct offseason steps, age-specific mean removed): largest |lag-1 / lag-2 corr| over 14 ratings x 4 age bands | PD9U 0.035 / R8L 0.027 / R8Q 0.042 | <= 0.05 | PD9U:PASS, R8Q:PASS, R8L:PASS |
| B1 | PD9U: permanent dispersion z ratio outside .85-1.15 (19/24 inside) | bpm 24-27 0.78; ft_pct 28-31 1.33; ft_pct 32+ 1.42; tpar 32+ 1.26; tpar <=23 1.22 | PD9U failures enter, passes stay | no regressions |
| B1 | R8Q: permanent dispersion z ratio outside .85-1.15 (20/24 inside) | bpm 24-27 0.77; bpm 32+ 1.20; ft_pct 32+ 1.17; tpar <=23 1.20 | PD9U failures enter, passes stay | REGRESS bpm 32+ | entered: ft_pct 28-31, tpar 32+ |
| B1 | R8L: permanent dispersion z ratio outside .85-1.15 (17/24 inside) | ast36 32+ 1.26; bpm 28-31 0.81; bpm 32+ 1.16; bpm <=23 1.17; ft_pct 28-31 1.16; tov36 32+ 1.20; tpar <=23 1.27 | PD9U failures enter, passes stay | REGRESS ast36 32+, bpm 28-31, bpm 32+, bpm <=23, tov36 32+ | entered: bpm 24-27, ft_pct 32+, tpar 32+ |
| B2 | permanent corr ast36~tov36 <=27: NBA 0.70; PD9U 0.14 / R8Q 0.17 / R8L 0.22 | |gap| PD9U 0.56 / R8Q 0.53 / R8L 0.47 | gap < PD9U gap | R8Q:PASS, R8L:PASS |
| B2 | permanent corr ast36~tov36 28+: NBA 0.70; PD9U 0.20 / R8Q 0.27 / R8L 0.30 | |gap| PD9U 0.50 / R8Q 0.43 / R8L 0.40 | gap < PD9U gap | R8Q:PASS, R8L:PASS |
| B3 | rank mobility r_given_survival: NBA 0.657; PD9U 0.616 / R8Q 0.661 / R8L 0.593 | |gap| PD9U 0.041 / R8Q 0.003 / R8L 0.065 | <= 0.05 | PD9U:PASS, R8Q:PASS, R8L:FAIL (regress) |
| B3 | rank mobility young_top_decile_kept: NBA 0.500; PD9U 0.404 / R8Q 0.508 / R8L 0.367 | |gap| PD9U 0.096 / R8Q 0.008 / R8L 0.133 | <= 0.05 | PD9U:FAIL, R8Q:PASS, R8L:FAIL |
| B3 | rank mobility peak_top_from_below_80pct: NBA 0.300; PD9U 0.389 / R8Q 0.304 / R8L 0.398 | |gap| PD9U 0.089 / R8Q 0.004 / R8L 0.098 | <= 0.05 | PD9U:FAIL, R8Q:PASS, R8L:FAIL |
| B3' | rank mobility r_given_survival, powered NBA reference (sim-cell-shaped windows 1994-2014, n >= 23 each): NBA 0.717 (se 0.031); PD9U 0.616 / R8Q 0.661 / R8L 0.593 | z PD9U -2.00 / R8Q -1.38 / R8L -2.75 | |z| <= 2 | PD9U:PASS, R8Q:PASS, R8L:FAIL (regress) |
| B3' | rank mobility young_top_decile_kept, powered NBA reference (sim-cell-shaped windows 1994-2014, n >= 23 each): NBA 0.529 (se 0.047); PD9U 0.404 / R8Q 0.508 / R8L 0.367 | z PD9U -1.90 / R8Q -0.28 / R8L -1.79 | |z| <= 2 | PD9U:PASS, R8Q:PASS, R8L:PASS |
| B3' | rank mobility peak_top_from_below_80pct, powered NBA reference (sim-cell-shaped windows 1994-2014, n >= 23 each): NBA 0.174 (se 0.066); PD9U 0.389 / R8Q 0.304 / R8L 0.398 | z PD9U 2.50 / R8Q 1.60 / R8L 2.11 | |z| <= 2 | PD9U:FAIL, R8Q:PASS, R8L:FAIL |
| B4 | technical rises >= 8 at 21-27: share keeping >= half after 2 years | OLD 0.947 / PD9U 0.863 / R8Q 0.894 / R8L 0.897 | >= 0.80 | PD9U:PASS, R8Q:PASS, R8L:PASS |
| B5 | ever elite (top 5% BPM, 1500+ min) by real pick band: 1-5: NBA 0.107 PD9U 0.143 / R8Q 0.155 / R8L 0.167; 15-30: NBA 0.018 PD9U 0.006 / R8Q 0.008 / R8L 0.010; 31-60: NBA 0.013 PD9U 0.004 / R8Q 0.006 / R8L 0.004; 6-14: NBA 0.051 PD9U 0.034 / R8Q 0.068 / R8L 0.071 | RMS gap OLD 0.035 / PD9U 0.021 / R8Q 0.026 / R8L 0.032 | <= PD9U gap | R8Q:PASS, R8L:FAIL |
| B5 | top-14 failure (no 1000-min season at k >= 3): 1-5: NBA 0.089 PD9U 0.119 / R8Q 0.119 / R8L 0.077; 6-14: NBA 0.182 PD9U 0.199 / R8Q 0.166 / R8L 0.172 | RMS gap OLD 0.052 / PD9U 0.024 / R8Q 0.024 / R8L 0.011 | <= PD9U gap | R8Q:PASS, R8L:PASS |
| B5' | late picks (15-60) ever elite, powered NBA reference 0.014 (draftees 1988-2018, n 1127): OLD 0.025 / PD9U 0.005 / R8Q 0.007 / R8L 0.007 | z OLD 2.25 / PD9U -1.91 / R8Q -1.57 / R8L -1.56 | |z| <= 2 | PD9U:PASS, R8Q:PASS, R8L:PASS |
| B5' | ever elite by pick band ['1-5', '6-14', '15-30', '31-60'], powered NBA reference 0.187,0.050,0.020,0.010; OLD 0.155,0.094,0.047,0.010; PD9U 0.143,0.034,0.006,0.004; R8Q 0.155,0.068,0.008,0.006; R8L 0.167,0.071,0.010,0.004 | max |z| OLD 3.00 / PD9U 1.55 / R8Q 1.34 / R8L 1.13 | max |z| <= 2 | PD9U:PASS, R8Q:PASS, R8L:PASS |
| B5' | top-14 failure by pick band ['1-5', '6-14'], powered NBA reference 0.077,0.216; OLD 0.131,0.242; PD9U 0.119,0.199; R8Q 0.119,0.166; R8L 0.077,0.172 | max |z| OLD 1.80 / PD9U 1.40 / R8Q 1.46 / R8L 1.28 | max |z| <= 2 | PD9U:PASS, R8Q:PASS, R8L:PASS |
| B3'' | same-player rank persistence corr(z-BPM at 21, at 26): NBA 0.632 (se 0.063); PD9U 0.652 / R8Q 0.665 / R8L 0.595 | z PD9U 0.28 / R8Q 0.50 / R8L -0.53 | |z| <= 2 | PD9U:PASS, R8Q:PASS, R8L:PASS |
| B3'' | same-player rank persistence corr(z-BPM at 22, at 27): NBA 0.640 (se 0.040); PD9U 0.610 / R8Q 0.627 / R8L 0.577 | z PD9U -0.65 / R8Q -0.30 / R8L -1.35 | |z| <= 2 | PD9U:PASS, R8Q:PASS, R8L:PASS |
| B3'' | same-player rank persistence corr(z-BPM at 23, at 28): NBA 0.637 (se 0.041); PD9U 0.691 / R8Q 0.695 / R8L 0.695 | z PD9U 1.08 / R8Q 1.31 / R8L 1.25 | |z| <= 2 | PD9U:PASS, R8Q:PASS, R8L:PASS |
| B3'' | same-player rank persistence corr(z-BPM at 25, at 30): NBA 0.686 (se 0.028); PD9U 0.738 / R8Q 0.704 / R8L 0.697 | z PD9U 1.43 / R8Q 0.55 / R8L 0.32 | |z| <= 2 | PD9U:PASS, R8Q:PASS, R8L:PASS |
| B6 | variance of the 1-season change of standardized BPM, age <=23, ratio to NBA (0.422) | OLD 1.09 / PD9U 0.86 / R8Q 0.86 / R8L 0.94 | report | REPORT |
| B6 | variance of the 4-season change of standardized BPM, age <=23, ratio to NBA (0.904) | OLD 1.44 / PD9U 0.79 / R8Q 0.77 / R8L 0.91 | 0.85-1.15 | PD9U:FAIL, R8Q:FAIL, R8L:PASS |
| B6 | variance of the 1-season change of standardized BPM, age 24-27, ratio to NBA (0.405) | OLD 0.88 / PD9U 0.80 / R8Q 0.80 / R8L 0.87 | report | REPORT |
| B6 | variance of the 4-season change of standardized BPM, age 24-27, ratio to NBA (0.679) | OLD 1.06 / PD9U 0.75 / R8Q 0.77 / R8L 0.83 | 0.85-1.15 | PD9U:FAIL, R8Q:FAIL, R8L:FAIL |
| B6 | variance of the 1-season change of standardized BPM, age 28-31, ratio to NBA (0.389) | OLD 0.83 / PD9U 0.78 / R8Q 0.83 / R8L 0.77 | report | REPORT |
| B6 | variance of the 4-season change of standardized BPM, age 28-31, ratio to NBA (0.610) | OLD 1.33 / PD9U 0.80 / R8Q 0.93 / R8L 0.82 | 0.85-1.15 | PD9U:FAIL, R8Q:PASS, R8L:FAIL |
| C1' | FT% pp/yr 29-31, gap in combined standard errors (NBA se 0.15) | z PD9U -0.29 / R8Q -0.92 / R8L -1.09 | |z| <= 2 | PD9U:PASS, R8Q:PASS, R8L:PASS |
| C1 | FT% pp/yr, all pairs >=100 FTA, 29-31: NBA -0.12; PD9U -0.17 / R8Q -0.27 / R8L -0.30 | |gap| PD9U 0.05 / R8Q 0.15 / R8L 0.18 | <= 0.25 | PD9U:PASS, R8Q:PASS, R8L:PASS |
| C1' | FT% pp/yr 32-34, gap in combined standard errors (NBA se 0.20) | z PD9U -1.77 / R8Q -0.59 / R8L -0.17 | |z| <= 2 | PD9U:PASS, R8Q:PASS, R8L:PASS |
| C1 | FT% pp/yr, all pairs >=100 FTA, 32-34: NBA -0.32; PD9U -0.72 / R8Q -0.45 / R8L -0.36 | |gap| PD9U 0.39 / R8Q 0.13 / R8L 0.04 | <= 0.25 | PD9U:FAIL, R8Q:PASS, R8L:PASS |
| C1' | FT% pp/yr 35+, gap in combined standard errors (NBA se 0.25) | z PD9U -0.76 / R8Q 0.18 / R8L 0.51 | |z| <= 2 | PD9U:PASS, R8Q:PASS, R8L:PASS |
| C1 | FT% pp/yr, all pairs >=100 FTA, 35+: NBA -0.35; PD9U -0.57 / R8Q -0.30 / R8L -0.21 | |gap| PD9U 0.21 / R8Q 0.05 / R8L 0.14 | <= 0.25 | PD9U:PASS, R8Q:PASS, R8L:PASS |
| C2 | FT 2+2-season blocks (250 FTA) falling >= 5pp, ages (28, 31]: NBA 0.121; PD9U 0.221 / R8Q 0.139 / R8L 0.128 | ratio to NBA PD9U 1.83 / R8Q 1.16 / R8L 1.06 | <= 1.4 | PD9U:FAIL, R8Q:PASS, R8L:PASS |
| C2 | FT 2+2-season blocks (250 FTA) falling >= 5pp, ages (31, 34]: NBA 0.094; PD9U 0.177 / R8Q 0.116 / R8L 0.123 | ratio to NBA PD9U 1.89 / R8Q 1.23 / R8L 1.31 | <= 1.4 | PD9U:FAIL, R8Q:PASS, R8L:PASS |
| C3 | FT >= .80 shooters at 29-31 still >= .80 four years later: NBA 0.804 | PD9U 0.686 / R8Q 0.725 / R8L 0.748 | >= 0.74 | PD9U:FAIL, R8Q:FAIL, R8L:PASS |
| C4 | bpm yearly change 32–34 (750+ both): NBA -0.513; OLD -0.476 / PD9U -0.436 / R8Q -0.551 / R8L -0.570 | |gap| PD9U 0.077 / R8Q 0.038 / R8L 0.056 | <= 0.15 | PD9U:PASS, R8Q:PASS, R8L:PASS |
| C4 | bpm yearly change 35–37 (750+ both): NBA -0.500; OLD -0.675 / PD9U -0.633 / R8Q -0.651 / R8L -0.544 | |gap| PD9U 0.134 / R8Q 0.151 / R8L 0.045 | <= 0.15 | PD9U:PASS, R8Q:FAIL (regress), R8L:PASS |
| C4 | mpg yearly change 35–37 (750+ both): NBA -2.682; OLD -3.918 / PD9U -2.855 / R8Q -2.813 / R8L -2.947 | |gap| PD9U 0.173 / R8Q 0.131 / R8L 0.265 | <= 0.6 | PD9U:PASS, R8Q:PASS, R8L:PASS |
| C5 | 3PA share yearly change 32–34 (pp): NBA 0.42; OLD -0.82 / PD9U -1.79 / R8Q -1.05 / R8L -1.08 | |gap| PD9U 2.21 / R8Q 1.47 / R8L 1.50 | gap <= PD9U gap | R8Q:PASS, R8L:PASS |
| C5 | 3PA share yearly change 35–37 (pp): NBA 1.38; OLD -1.11 / PD9U -2.01 / R8Q -1.21 / R8L -1.05 | |gap| PD9U 3.39 / R8Q 2.59 / R8L 2.43 | gap <= PD9U gap | R8Q:PASS, R8L:PASS |
| C6 | physical rating single-year drop >= 7 (worst of spd/jmp/endu/stre) | OLD 0.0709 / PD9U 0.0030 / R8Q 0.0028 / R8L 0.0039 | <= PD9U | R8Q:PASS, R8L:PASS |
| C7 | veterans 33-38 at the opening, same arm, two seeds: mean |technical rating difference| after 5 seasons | OLD 3.36 / PD9U 6.12 / R8L 5.16 / R8Q 5.42 | report (not larger than PD9U) | REPORT |
| D1 | bpm: RMS over age bands of (arm - NBA) mean yearly change, in SE units | OLD 3.76 / PD9U 3.30 / R8Q 1.71 / R8L 1.42 | <= PD9U + 1 | R8Q:PASS, R8L:PASS |
| D1 | plays36: RMS over age bands of (arm - NBA) mean yearly change, in SE units | OLD 6.77 / PD9U 6.08 / R8Q 6.20 / R8L 6.09 | <= PD9U + 1 | R8Q:PASS, R8L:PASS |
| D1 | tpar: RMS over age bands of (arm - NBA) mean yearly change, in SE units | OLD 8.27 / PD9U 11.12 / R8Q 9.61 / R8L 9.66 | <= PD9U + 1 | R8Q:PASS, R8L:PASS |
| D1 | ft_pct: RMS over age bands of (arm - NBA) mean yearly change, in SE units | OLD 2.03 / PD9U 1.57 / R8Q 1.98 / R8L 0.92 | <= PD9U + 1 | R8Q:PASS, R8L:PASS |
| D1 | ast36: RMS over age bands of (arm - NBA) mean yearly change, in SE units | OLD 4.98 / PD9U 2.92 / R8Q 1.84 / R8L 1.73 | <= PD9U + 1 | R8Q:PASS, R8L:PASS |
| D1 | blk36: RMS over age bands of (arm - NBA) mean yearly change, in SE units | OLD 5.40 / PD9U 2.16 / R8Q 2.36 / R8L 2.34 | <= PD9U + 1 | R8Q:PASS, R8L:PASS |
| D1 | mpg: RMS over age bands of (arm - NBA) mean yearly change, in SE units | OLD 6.69 / PD9U 2.61 / R8Q 4.10 / R8L 4.43 | <= PD9U + 1 | R8Q:FAIL, R8L:FAIL |
| E1 | first POT at 19-22 exceeded by 29 (survivors) | OLD 0.298 / PD9U 0.258 / R8Q 0.239 / R8L 0.226 | within 0.05 of 0.27 | PD9U:PASS, R8Q:PASS, R8L:PASS |
| E2 | corr(rating at 22, rating at 27) fg: OLD 0.84 / PD9U 0.65 / R8Q 0.71 / R8L 0.71; ft: OLD 0.85 / PD9U 0.82 / R8Q 0.82 / R8L 0.82; ins: OLD 0.88 / PD9U 0.78 / R8Q 0.79 / R8L 0.79; oiq: OLD 0.81 / PD9U 0.72 / R8Q 0.71 / R8L 0.72; ovr: OLD 0.66 / PD9U 0.85 / R8Q 0.85 / R8L 0.80; tp: OLD 0.87 / PD9U 0.86 / R8Q 0.87 / R8L 0.88 |  | report | REPORT |
| F | regulars (1000+ min) per league-season by age: 24-26: OLD 79.4 / PD9U 60.2 / R8Q 65.3 / R8L 63.8; 27-30: OLD 83.9 / PD9U 91.9 / R8Q 95.3 / R8L 93.9; 31-34: OLD 43.8 / PD9U 61.1 / R8Q 57.1 / R8L 58.1; 35+: OLD 13.5 / PD9U 22.0 / R8Q 20.7 / R8L 20.2; <=23: OLD 51.4 / PD9U 37.2 / R8Q 35.1 / R8L 36.1 |  | report | REPORT |
| F | minutes share <=22 / 35+ (seasons 6-10): NBA 0.131/0.057; OLD 0.117/0.047; PD9U 0.082/0.077; R8L 0.077/0.072; R8Q 0.075/0.072 |  | report | REPORT |
