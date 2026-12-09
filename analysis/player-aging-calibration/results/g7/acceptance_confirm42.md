# Acceptance check_all21

| item | measure | value | line | verdict |
|---|---|---|---|---|
| A1 | R8L: max |mean - PD9U| per year, all ratings except veteran ft/tp (28+) | max 0.00 | <= 0.3 | PASS |
| A1 | R8N: max |mean - PD9U| per year, all ratings except veteran ft/tp (28+) | max 2.10 | <= 0.3 | FAIL |
| A2a | largest adjacent-age sd ratio, any rating, 20-38 (spec) | PD9U 1.667 / R8L 1.222 / R8N 1.200 | <= 1.25 | PD9U:FAIL, R8L:PASS, R8N:PASS |
| A2b | share any technical |d|>=8 at 27 / at 28 | PD9U 3.89 / R8L 1.34 / R8N 1.31 | 0.75-1.33 | PD9U:FAIL, R8L:FAIL, R8N:PASS |
| A3 | stable (same team, healthy, steady minutes) any technical |d|>=8 at 24-27: PD9U 0.380 / R8L 0.269 / R8N 0.305 | R8L 0.29 / R8N 0.20 reduction vs PD9U | >= 0.20 | R8L:PASS, R8N:FAIL |
| A4 | same-team healthy reversal >=8 then >=8 back, worst rating | PD9U 0.0048 / R8L 0.0034 / R8N 0.0030 | <= 0.005 | PD9U:PASS, R8L:PASS, R8N:PASS |
| A4' | audit strict estimator (three seasons, 750+ each, low injury), worst rating | OLD 0.0000 / PD9U 0.0098 / R8L 0.0039 / R8N 0.0031 | <= 0.005 | PD9U:FAIL, R8L:PASS, R8N:PASS |
| A5' | study 701 rating channels (regulars, band-pooled mean): largest |lag-1 / lag-2 autocorrelation|; the physical ratings at 28-31 carry the within-band age trend of the mean | PD9U 0.160 / R8L 0.245 / R8N 0.243 | report | REPORT |
| A5 | growth draws themselves (direct offseason steps, age-specific mean removed): largest |lag-1 / lag-2 corr| over 14 ratings x 4 age bands | PD9U 0.015 / R8L 0.032 / R8N 0.026 | <= 0.05 | PD9U:PASS, R8L:PASS, R8N:PASS |
| B1 | PD9U: permanent dispersion z ratio outside .85-1.15 (18/24 inside) | bpm 24-27 0.78; ft_pct 28-31 1.34; ft_pct 32+ 1.49; tpar 28-31 1.19; tpar 32+ 1.25; tpar <=23 1.18 | PD9U failures enter, passes stay | no regressions |
| B1 | R8L: permanent dispersion z ratio outside .85-1.15 (20/24 inside) | ast36 32+ 1.18; plays36 32+ 1.16; tov36 32+ 1.19; tpar <=23 1.23 | PD9U failures enter, passes stay | REGRESS ast36 32+, plays36 32+, tov36 32+ | entered: bpm 24-27, ft_pct 28-31, ft_pct 32+, tpar 28-31, tpar 32+ |
| B1 | R8N: permanent dispersion z ratio outside .85-1.15 (22/24 inside) | ft_pct 32+ 1.16; tpar <=23 1.22 | PD9U failures enter, passes stay | no regressions | entered: bpm 24-27, ft_pct 28-31, tpar 28-31, tpar 32+ |
| B2 | permanent corr ast36~tov36 <=27: NBA 0.70; PD9U 0.14 / R8L 0.21 / R8N 0.14 | |gap| PD9U 0.55 / R8L 0.49 / R8N 0.56 | gap < PD9U gap | R8L:PASS, R8N:FAIL |
| B2 | permanent corr ast36~tov36 28+: NBA 0.70; PD9U 0.26 / R8L 0.28 / R8N 0.26 | |gap| PD9U 0.45 / R8L 0.42 / R8N 0.44 | gap < PD9U gap | R8L:PASS, R8N:FAIL |
| B3 | rank mobility r_given_survival: NBA 0.657; PD9U 0.634 / R8L 0.582 / R8N 0.603 | |gap| PD9U 0.024 / R8L 0.076 / R8N 0.054 | <= 0.05 | PD9U:PASS, R8L:FAIL (regress), R8N:FAIL (regress) |
| B3 | rank mobility young_top_decile_kept: NBA 0.500; PD9U 0.471 / R8L 0.506 / R8N 0.491 | |gap| PD9U 0.029 / R8L 0.006 / R8N 0.009 | <= 0.05 | PD9U:PASS, R8L:PASS, R8N:PASS |
| B3 | rank mobility peak_top_from_below_80pct: NBA 0.300; PD9U 0.284 / R8L 0.353 / R8N 0.324 | |gap| PD9U 0.016 / R8L 0.053 / R8N 0.024 | <= 0.05 | PD9U:PASS, R8L:FAIL (regress), R8N:PASS |
| B3' | rank mobility r_given_survival, powered NBA reference (sim-cell-shaped windows 1994-2014, n >= 23 each): NBA 0.717 (se 0.031); PD9U 0.634 / R8L 0.582 / R8N 0.603 | z PD9U -2.30 / R8L -3.53 / R8N -2.79 | |z| <= 2 | PD9U:FAIL, R8L:FAIL, R8N:FAIL |
| B3' | rank mobility young_top_decile_kept, powered NBA reference (sim-cell-shaped windows 1994-2014, n >= 23 each): NBA 0.529 (se 0.047); PD9U 0.471 / R8L 0.506 / R8N 0.491 | z PD9U -0.92 / R8L -0.36 / R8N -0.54 | |z| <= 2 | PD9U:PASS, R8L:PASS, R8N:PASS |
| B3' | rank mobility peak_top_from_below_80pct, powered NBA reference (sim-cell-shaped windows 1994-2014, n >= 23 each): NBA 0.174 (se 0.066); PD9U 0.284 / R8L 0.353 / R8N 0.324 | z PD9U 1.41 / R8L 2.29 / R8N 1.89 | |z| <= 2 | PD9U:PASS, R8L:FAIL (regress), R8N:PASS |
| B4 | technical rises >= 8 at 21-27: share keeping >= half after 2 years | OLD 0.950 / PD9U 0.863 / R8L 0.895 / R8N 0.916 | >= 0.80 | PD9U:PASS, R8L:PASS, R8N:PASS |
| B5 | ever elite (top 5% BPM, 1500+ min) by real pick band: 1-5: NBA 0.107 PD9U 0.142 / R8L 0.171 / R8N 0.161; 15-30: NBA 0.018 PD9U 0.006 / R8L 0.012 / R8N 0.011; 31-60: NBA 0.013 PD9U 0.005 / R8L 0.005 / R8N 0.006; 6-14: NBA 0.051 PD9U 0.048 / R8L 0.067 / R8N 0.076 | RMS gap OLD 0.053 / PD9U 0.019 / R8L 0.033 / R8N 0.030 | <= PD9U gap | R8L:FAIL, R8N:FAIL |
| B5 | top-14 failure (no 1000-min season at k >= 3): 1-5: NBA 0.089 PD9U 0.114 / R8L 0.119 / R8N 0.108; 6-14: NBA 0.182 PD9U 0.236 / R8L 0.198 / R8N 0.198 | RMS gap OLD 0.049 / PD9U 0.042 / R8L 0.024 / R8N 0.018 | <= PD9U gap | R8L:PASS, R8N:PASS |
| B5' | late picks (15-60) ever elite, powered NBA reference 0.014 (draftees 1988-2018, n 1127): OLD 0.021 / PD9U 0.005 / R8L 0.008 / R8N 0.008 | z OLD 1.69 / PD9U -2.32 / R8L -1.63 / R8N -1.63 | |z| <= 2 | PD9U:FAIL, R8L:PASS, R8N:PASS |
| B5' | ever elite by pick band ['1-5', '6-14', '15-30', '31-60'], powered NBA reference 0.187,0.050,0.020,0.010; OLD 0.201,0.097,0.037,0.009; PD9U 0.142,0.048,0.006,0.005; R8L 0.171,0.067,0.012,0.005; R8N 0.161,0.076,0.011,0.006 | max |z| OLD 3.27 / PD9U 1.96 / R8L 1.30 / R8N 1.78 | max |z| <= 2 | PD9U:PASS, R8L:PASS, R8N:PASS |
| B5' | top-14 failure by pick band ['1-5', '6-14'], powered NBA reference 0.077,0.216; OLD 0.119,0.244; PD9U 0.114,0.236; R8L 0.119,0.198; R8N 0.108,0.198 | max |z| OLD 1.76 / PD9U 1.54 / R8L 1.76 / R8N 1.32 | max |z| <= 2 | PD9U:PASS, R8L:PASS, R8N:PASS |
| B3'' | same-player rank persistence corr(z-BPM at 21, at 26): NBA 0.632 (se 0.063); PD9U 0.682 / R8L 0.613 / R8N 0.649 | z PD9U 0.79 / R8L -0.29 / R8N 0.26 | |z| <= 2 | PD9U:PASS, R8L:PASS, R8N:PASS |
| B3'' | same-player rank persistence corr(z-BPM at 22, at 27): NBA 0.640 (se 0.042); PD9U 0.605 / R8L 0.605 / R8N 0.601 | z PD9U -0.78 / R8L -0.79 / R8N -0.87 | |z| <= 2 | PD9U:PASS, R8L:PASS, R8N:PASS |
| B3'' | same-player rank persistence corr(z-BPM at 23, at 28): NBA 0.637 (se 0.042); PD9U 0.702 / R8L 0.676 / R8N 0.646 | z PD9U 1.51 / R8L 0.91 / R8N 0.21 | |z| <= 2 | PD9U:PASS, R8L:PASS, R8N:PASS |
| B3'' | same-player rank persistence corr(z-BPM at 25, at 30): NBA 0.686 (se 0.029); PD9U 0.717 / R8L 0.695 / R8N 0.671 | z PD9U 0.98 / R8L 0.31 / R8N -0.46 | |z| <= 2 | PD9U:PASS, R8L:PASS, R8N:PASS |
| B6 | variance of the 1-season change of standardized BPM, age <=23, ratio to NBA (0.422) | OLD 1.12 / PD9U 0.87 / R8L 0.93 / R8N 0.96 | report | REPORT |
| B6 | variance of the 4-season change of standardized BPM, age <=23, ratio to NBA (0.904) | OLD 1.37 / PD9U 0.75 / R8L 0.88 / R8N 0.89 | 0.85-1.15 | PD9U:FAIL, R8L:PASS, R8N:PASS |
| B6 | variance of the 1-season change of standardized BPM, age 24-27, ratio to NBA (0.405) | OLD 0.89 / PD9U 0.81 / R8L 0.86 / R8N 0.90 | report | REPORT |
| B6 | variance of the 4-season change of standardized BPM, age 24-27, ratio to NBA (0.679) | OLD 1.07 / PD9U 0.77 / R8L 0.84 / R8N 0.88 | 0.85-1.15 | PD9U:FAIL, R8L:FAIL, R8N:PASS |
| B6 | variance of the 1-season change of standardized BPM, age 28-31, ratio to NBA (0.389) | OLD 0.82 / PD9U 0.78 / R8L 0.81 / R8N 0.85 | report | REPORT |
| B6 | variance of the 4-season change of standardized BPM, age 28-31, ratio to NBA (0.610) | OLD 1.26 / PD9U 0.82 / R8L 0.87 / R8N 0.86 | 0.85-1.15 | PD9U:FAIL, R8L:PASS, R8N:PASS |
| C1' | FT% pp/yr 29-31, gap in combined standard errors (NBA se 0.15) | z PD9U -0.54 / R8L -0.71 / R8N -0.84 | |z| <= 2 | PD9U:PASS, R8L:PASS, R8N:PASS |
| C1 | FT% pp/yr, all pairs >=100 FTA, 29-31: NBA -0.12; PD9U -0.20 / R8L -0.23 / R8N -0.25 | |gap| PD9U 0.08 / R8L 0.11 / R8N 0.13 | <= 0.25 | PD9U:PASS, R8L:PASS, R8N:PASS |
| C1' | FT% pp/yr 32-34, gap in combined standard errors (NBA se 0.20) | z PD9U -1.82 / R8L -0.41 / R8N -0.55 | |z| <= 2 | PD9U:PASS, R8L:PASS, R8N:PASS |
| C1 | FT% pp/yr, all pairs >=100 FTA, 32-34: NBA -0.32; PD9U -0.70 / R8L -0.41 / R8N -0.44 | |gap| PD9U 0.37 / R8L 0.08 / R8N 0.11 | <= 0.25 | PD9U:FAIL, R8L:PASS, R8N:PASS |
| C1' | FT% pp/yr 35+, gap in combined standard errors (NBA se 0.25) | z PD9U -0.97 / R8L -0.35 / R8N -0.38 | |z| <= 2 | PD9U:PASS, R8L:PASS, R8N:PASS |
| C1 | FT% pp/yr, all pairs >=100 FTA, 35+: NBA -0.35; PD9U -0.60 / R8L -0.44 / R8N -0.45 | |gap| PD9U 0.25 / R8L 0.09 / R8N 0.10 | <= 0.25 | PD9U:PASS, R8L:PASS, R8N:PASS |
| C2 | FT 2+2-season blocks (250 FTA) falling >= 5pp, ages (28, 31]: NBA 0.121; PD9U 0.213 / R8L 0.144 / R8N 0.145 | ratio to NBA PD9U 1.76 / R8L 1.20 / R8N 1.20 | <= 1.4 | PD9U:FAIL, R8L:PASS, R8N:PASS |
| C2 | FT 2+2-season blocks (250 FTA) falling >= 5pp, ages (31, 34]: NBA 0.094; PD9U 0.181 / R8L 0.151 / R8N 0.155 | ratio to NBA PD9U 1.93 / R8L 1.61 / R8N 1.65 | <= 1.4 | PD9U:FAIL, R8L:FAIL, R8N:FAIL |
| C3 | FT >= .80 shooters at 29-31 still >= .80 four years later: NBA 0.804 | PD9U 0.675 / R8L 0.739 / R8N 0.736 | >= 0.74 | PD9U:FAIL, R8L:FAIL, R8N:FAIL |
| C4 | bpm yearly change 32–34 (750+ both): NBA -0.513; OLD -0.497 / PD9U -0.504 / R8L -0.528 / R8N -0.529 | |gap| PD9U 0.010 / R8L 0.015 / R8N 0.016 | <= 0.15 | PD9U:PASS, R8L:PASS, R8N:PASS |
| C4 | bpm yearly change 35–37 (750+ both): NBA -0.500; OLD -0.588 / PD9U -0.527 / R8L -0.714 / R8N -0.685 | |gap| PD9U 0.027 / R8L 0.214 / R8N 0.186 | <= 0.15 | PD9U:PASS, R8L:FAIL (regress), R8N:FAIL (regress) |
| C4 | mpg yearly change 35–37 (750+ both): NBA -2.682; OLD -3.844 / PD9U -2.721 / R8L -2.786 / R8N -2.789 | |gap| PD9U 0.039 / R8L 0.104 / R8N 0.106 | <= 0.6 | PD9U:PASS, R8L:PASS, R8N:PASS |
| C5 | 3PA share yearly change 32–34 (pp): NBA 0.42; OLD -0.87 / PD9U -1.73 / R8L -1.19 / R8N -1.14 | |gap| PD9U 2.15 / R8L 1.61 / R8N 1.56 | gap <= PD9U gap | R8L:PASS, R8N:PASS |
| C5 | 3PA share yearly change 35–37 (pp): NBA 1.38; OLD -1.32 / PD9U -1.97 / R8L -1.19 / R8N -1.24 | |gap| PD9U 3.35 / R8L 2.57 / R8N 2.62 | gap <= PD9U gap | R8L:PASS, R8N:PASS |
| C6 | physical rating single-year drop >= 7 (worst of spd/jmp/endu/stre) | OLD 0.0703 / PD9U 0.0033 / R8L 0.0035 / R8N 0.0037 | <= PD9U | R8L:PASS, R8N:PASS |
| C7 | veterans 33-38 at the opening, same arm, two seeds: mean |technical rating difference| after 5 seasons | OLD 3.69 / PD9U 5.65 / R8L 5.79 / R8N 5.69 | report (not larger than PD9U) | REPORT |
| D1 | bpm: RMS over age bands of (arm - NBA) mean yearly change, in SE units | OLD 4.22 / PD9U 3.34 / R8L 1.96 / R8N 1.84 | <= PD9U + 1 | R8L:PASS, R8N:PASS |
| D1 | plays36: RMS over age bands of (arm - NBA) mean yearly change, in SE units | OLD 8.52 / PD9U 7.03 / R8L 7.26 / R8N 5.20 | <= PD9U + 1 | R8L:PASS, R8N:PASS |
| D1 | tpar: RMS over age bands of (arm - NBA) mean yearly change, in SE units | OLD 10.55 / PD9U 13.68 / R8L 11.80 / R8N 11.70 | <= PD9U + 1 | R8L:PASS, R8N:PASS |
| D1 | ft_pct: RMS over age bands of (arm - NBA) mean yearly change, in SE units | OLD 2.61 / PD9U 2.14 / R8L 1.85 / R8N 1.71 | <= PD9U + 1 | R8L:PASS, R8N:PASS |
| D1 | ast36: RMS over age bands of (arm - NBA) mean yearly change, in SE units | OLD 6.92 / PD9U 3.67 / R8L 2.06 / R8N 2.49 | <= PD9U + 1 | R8L:PASS, R8N:PASS |
| D1 | blk36: RMS over age bands of (arm - NBA) mean yearly change, in SE units | OLD 6.66 / PD9U 2.54 / R8L 2.83 / R8N 2.53 | <= PD9U + 1 | R8L:PASS, R8N:PASS |
| D1 | mpg: RMS over age bands of (arm - NBA) mean yearly change, in SE units | OLD 9.70 / PD9U 3.78 / R8L 5.58 / R8N 5.91 | <= PD9U + 1 | R8L:FAIL, R8N:FAIL |
| E1 | first POT at 19-22 exceeded by 29 (survivors) | OLD 0.286 / PD9U 0.236 / R8L 0.242 / R8N 0.245 | within 0.05 of 0.27 | PD9U:PASS, R8L:PASS, R8N:PASS |
| E2 | corr(rating at 22, rating at 27) fg: OLD 0.83 / PD9U 0.67 / R8L 0.71 / R8N 0.71; ft: OLD 0.86 / PD9U 0.82 / R8L 0.82 / R8N 0.82; ins: OLD 0.88 / PD9U 0.77 / R8L 0.80 / R8N 0.80; oiq: OLD 0.81 / PD9U 0.72 / R8L 0.71 / R8N 0.67; ovr: OLD 0.66 / PD9U 0.85 / R8L 0.80 / R8N 0.79; tp: OLD 0.87 / PD9U 0.87 / R8L 0.87 / R8N 0.87 |  | report | REPORT |
| F | regulars (1000+ min) per league-season by age: 24-26: OLD 79.6 / PD9U 59.8 / R8L 64.0 / R8N 64.7; 27-30: OLD 85.5 / PD9U 90.9 / R8L 95.3 / R8N 92.9; 31-34: OLD 43.3 / PD9U 61.7 / R8L 57.9 / R8N 58.0; 35+: OLD 13.1 / PD9U 22.5 / R8L 20.0 / R8N 21.1; <=23: OLD 50.1 / PD9U 37.5 / R8L 35.4 / R8N 35.8 |  | report | REPORT |
| F | minutes share <=22 / 35+ (seasons 6-10): NBA 0.131/0.057; OLD 0.111/0.047; PD9U 0.083/0.080; R8L 0.075/0.069; R8N 0.079/0.074 |  | report | REPORT |
