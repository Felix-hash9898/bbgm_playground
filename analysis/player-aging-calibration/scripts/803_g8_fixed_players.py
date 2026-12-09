"""Growth G8, study 803: fixed-player growth-only comparison (no games, no retirement) on the real starting ratings of
the 2018 opening (seed 201811, OLD arm), OLD vs R8L vs PX variants.  usage: 803_g8_fixed_players.py SCRIPTS_DIR PANEL NAME..."""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

S = Path(sys.argv[1])
sys.path.insert(0, str(S))
import bbgm_dev  # noqa: E402
import importlib.util  # noqa: E402

spec_px = importlib.util.spec_from_file_location("px", S / "800_g8_px.py")
px = importlib.util.module_from_spec(spec_px)
spec_px.loader.exec_module(px)
KEYS = bbgm_dev.KEYS
WV = np.array([.0777, .123, .051, .0632, .0126, .0286, .0202, .01, .0726, .133, .159, .059, .062, .01])
CENT = np.array([50.2, 50.8, 48.7, 39.9, 42.4, 49.5, 47.0, 47.0, 47.1, 46.8, 46.7, 54.8, 51.3, 51.4])


def ovr(h, R):
    r = .159 * (h - 47.5) + (R - CENT) @ WV + 48.5
    f = np.select([r >= 68, r >= 50, r >= 42, r >= 31], [8, 4 + (r - 50) * (4 / 18), -5 + (r - 42) * (9 / 8), -5 - (42 - r) * (5 / 11)], -10)
    return np.clip(np.round(r + f), 0, 100)


def pd_step(spec, R, age, rng):
    n = len(R)
    L = np.array([r + [0.0] * (14 - len(r)) for r in spec["L"]])
    m = np.stack([np.interp(age, spec["knots"], spec["mean"][k]) for k in spec["keys"]], 1)
    s = np.stack([np.interp(age, spec["knots"], spec["sd"][k]) for k in spec["keys"]], 1)
    e = np.clip(rng.standard_normal((n, 14)), -3, 3) @ L.T
    lam = np.interp(age, spec["knots"], spec["lam"])[:, None]
    e = np.sqrt(1 - lam ** 2) * e + lam * np.clip(rng.standard_normal((n, 1)), -3, 3)
    return np.clip(np.floor(R + m + s * e + rng.uniform(0, 1, R.shape)), 0, 100)


def old_step(R, age, rng):
    D = {k: R[:, i] for i, k in enumerate(KEYS)}
    out = bbgm_dev.develop_season(D, age, rng, "playground")
    return np.stack([out[k] for k in KEYS], 1)


panel = pd.read_parquet(sys.argv[2], columns=["arm", "start", "seed", "pid", "season", "age", "r_hgt"] + [f"r_{k}" for k in KEYS],
                        filters=[("arm", "==", "OLD"), ("start", "==", 2018), ("seed", "==", 201811)])
first = panel.sort_values("season").groupby("pid").first().dropna()
first = first[first.age.between(19, 31)]
R0 = first[[f"r_{k}" for k in KEYS]].to_numpy(float)
H = first.r_hgt.to_numpy(float)
A0 = first.age.to_numpy(float)
R8L = json.loads((S.parent / "cloud/pd/R8L.json").read_text())
models = {"OLD": old_step, "R8L": lambda R, a, g: pd_step(R8L, R, a, g)}
for nm in sys.argv[3:]:
    sp = px.build(nm, **px.VARIANTS[nm])
    models[nm] = (lambda sp: lambda R, a, g: px.step(sp, R, a, g))(sp)
REP = 6
YEARS = 8
rows = []
for nm, f in models.items():
    for rep in range(REP):
        rng = np.random.default_rng(100 + rep)
        R = R0.copy()
        path = [R.copy()]
        for y in range(1, YEARS + 1):
            R = f(R, A0 + y, rng)
            path.append(R.copy())
        P = np.stack(path)  # years+1, n, 14
        O = np.stack([ovr(H, P[t]) for t in range(YEARS + 1)])
        d1 = np.diff(P, axis=0)  # yearly changes
        sk = [KEYS.index(k) for k in px.SKILLS]
        for lo, hi in ((19, 21), (22, 24), (25, 27), (28, 31)):
            sel = (A0 >= lo) & (A0 <= hi)
            o4 = O[4, sel] - O[0, sel]
            r = {"model": nm, "rep": rep, "band": f"{lo}-{hi}", "n": sel.sum(),
                 "ovr4_mean": o4.mean(), "ovr4_sd": o4.std(), "ovr4_q90": np.quantile(o4, .9), "ovr4_q10": np.quantile(o4, .1),
                 "ovr8_mean": (O[8, sel] - O[0, sel]).mean(), "ovr8_sd": (O[8, sel] - O[0, sel]).std(),
                 # any skill falls 5+ in one year within the first 4 years (reliability)
                 "skill_drop5": (d1[:4][:, sel][:, :, sk] <= -5).any(axis=(0, 2)).mean(),
                 "skill_drop3x2": ((P[4, sel][:, sk] - P[0, sel][:, sk]) <= -6).any(axis=1).mean(),
                 # identity: sd across a player's skills of their 4-year change, net of his mean skill change
                 "profile_div": np.std((P[4, sel][:, sk] - P[0, sel][:, sk]) - (P[4, sel][:, sk] - P[0, sel][:, sk]).mean(1, keepdims=True), axis=1).mean(),
                 "phys_drop4": (d1[:4][:, sel][:, :, :4] <= -4).any(axis=(0, 2)).mean(),
                 "rise6": (o4 >= 6).mean(), "fall6": (o4 <= -6).mean(),
                 # the better players of the band (top quarter of starting OVR): rise 3+ within 4 years
                 "top_rise3": (o4[O[0, sel] >= np.quantile(O[0, sel], .75)] >= 3).mean(),
                 "max_iq_jump": np.max(d1[:, sel][:, :, [KEYS.index("oiq"), KEYS.index("diq")]], axis=(0, 2)).mean(),
                 "o8_q99": np.quantile(O[8, sel] - O[0, sel], .99), "ovr80": (O[8, sel] >= 80).mean() * 100,
                 "jump_p99": np.quantile(d1[:, sel][:, :, sk].max(axis=(0, 2)), .99),
                 "jump15": (d1[:, sel][:, :, sk] >= 15).any(axis=(0, 2)).mean(),
                 "iq_jump12": (d1[:4][:, sel][:, :, [KEYS.index("oiq"), KEYS.index("diq")]] >= 12).any(axis=(0, 2)).mean()}
            rows.append(r)
    # ovr >= 70 count after 4 and 8 years (no entrants, no exits)
T = pd.DataFrame(rows).groupby(["band", "model"]).mean(numeric_only=True).drop(columns="rep").round(3)
pd.set_option("display.width", 250)
COLS = [c for c in sys.argv[0:0]] or None
print(T[[c for c in ["ovr4_sd", "ovr4_q10", "ovr8_sd", "o8_q99", "ovr80", "jump_p99", "jump15", "skill_drop5", "profile_div", "rise6", "top_rise3"] if c in T]].to_string())
