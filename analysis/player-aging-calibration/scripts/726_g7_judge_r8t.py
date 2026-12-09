"""Preregistered R8T checks (EVIDENCE section 17.3) on the 21-cell panel: diq box channels and veteran assists, by arm."""
import sys
import numpy as np
import pandas as pd
P = sys.argv[1]
s = pd.read_parquet(P, columns=["arm", "start", "seed", "pid", "season", "age", "min", "stl", "dbpm", "ast36", "mpg"])
s = s[s.arm.isin(["PD9U", "R8Q", "R8L", "R8T", "R8U", "R8W", "R8Y", "R8Z", "R8N"])].copy(); s["lg"] = s.arm + s.start.astype(str) + "_" + s.seed.astype(str); s["key"] = s.lg + "_" + s.pid.astype(str)
s["stl36"] = 36 * s.stl / s["min"]
big = s[s["min"] >= 1000]
for c in ("stl36", "dbpm", "ast36"):
    s[c + "_r"] = s[c] - s.set_index(["lg", "season"]).index.map(big.groupby(["lg", "season"])[c].mean()).values
print("cells:", s.groupby("arm").lg.nunique().to_dict())
n = s[["key", "season", "min", "stl36_r", "dbpm_r", "ast36_r", "mpg"]].assign(season=lambda x: x.season - 1)
a = s.merge(n, on=["key", "season"], suffixes=("", "_n")); a750 = a[(a["min"] >= 750) & (a.min_n >= 750)]
nba = {"stl36": {"(18, 22]": .012, "(22, 25]": .000, "(25, 28]": -.017}, "dbpm": {"(18, 22]": .124, "(22, 25]": .032, "(25, 28]": -.016}}
for c in ("stl36", "dbpm"):
    t = a750.assign(d=a750[c + "_r_n"] - a750[c + "_r"]).groupby(["arm", pd.cut(a750.age, [18, 22, 25, 28])], observed=True).d.mean().unstack(0)
    t.index = t.index.astype(str); t["NBA"] = pd.Series(nba[c]); print(c, "yearly league-relative change"); print(t.round(3).to_string())
rng = np.random.default_rng(3)
for h in (1, 4):
    n = s[["key", "season", "min", "ast36_r"]].assign(season=lambda x: x.season - h)
    b = s.merge(n, on=["key", "season"], suffixes=("", "_n")); b = b[(b["min"] >= 1000) & (b.min_n >= 1000) & (b.age >= 32)]
    out = {}
    for arm, x in b.groupby("arm"):
        da = (x.ast36_r_n - x.ast36_r).to_numpy(); idx = x.groupby("lg").indices; cl = list(idx)
        bs = [da[np.concatenate([idx[c] for c in rng.choice(cl, len(cl))])].var() for _ in range(200)]
        out[arm] = f"{da.var():.3f} ({np.std(bs):.3f})"
    print(f"32+ ast36 change variance h={h}:", out)
y = a[(a.age.between(19, 22)) & (a.mpg > 0) & (a.mpg_n > 0) & (a["min"] >= 500)]
print("19-22 mpg yearly change (500+ min base):", y.assign(d=y.mpg_n - y.mpg).groupby("arm").d.mean().round(2).to_dict())
