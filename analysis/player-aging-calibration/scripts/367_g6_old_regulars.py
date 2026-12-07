"""Growth round 6, study 67: why does the league get older with A?  Regulars aged 35+ (>= 1000 min), seasons
start+5 .. start+9 (real: same calendar seasons <= 2025): share, mean BPM minus league regular mean, mean minutes,
and for the sim their OVR rank within team; plus the retirement age distribution of players who were regulars at 32.
If the sim's 35+ regulars perform worse than real ones while playing as much, rotation (frozen) keeps them on the
floor by OVR; if they perform as well, they are genuinely good enough.
Output: results/g6/old_regulars.csv
"""
import os
import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def summ(d, reg, w):
    rows = []
    rel = d.bpm - d[reg].groupby("cell").bpm.transform("mean")
    o = reg & (d.age >= 35)
    m = reg & d.age.between(29, 32)
    return {"world": w, "share35": o.sum() / reg.sum(), "bpm35_rel": rel[o].mean(), "bpm29_32_rel": rel[m].mean(),
            "min35": d.loc[o, "min"].mean(), "n35": int(o.sum())}


def main():
    s = pd.read_parquet(os.path.join(ROOT, "data/g6_panel.parquet"))
    r = pd.read_parquet(os.path.join(ROOT, "data/nba_player_seasons.parquet"))
    rows = []
    seasons = sorted({st + k for st in (2011, 2016, 2018) for k in range(5, 10) if st + k <= 2025})
    rr = r[r.season.isin(seasons)].copy(); rr["cell"] = rr.season
    sc = (rr.team_games / 82).clip(.5, 1).fillna(1)
    rows.append(summ(rr, rr["min"] >= 1000 * sc, "real"))
    for arm, d in s.groupby("arm"):
        d = d[d.season - d.start >= 5].copy(); d["cell"] = d.start.astype(str) + d.seed.astype(str) + d.season.astype(str)
        rec = summ(d, d["min"] >= 1000, arm)
        # retirement age of players who were regulars at 32
        p32 = d[(d.age == 32) & (d["min"] >= 1000)][["start", "seed", "pid", "retired_year", "born"]].drop_duplicates()
        ra = (p32.retired_year - p32.born).dropna()
        rec["ret_age_reg32_med"] = ra.median(); rec["n_reg32"] = len(p32)
        rows.append(rec)
    T = pd.DataFrame(rows)
    T.to_csv(os.path.join(ROOT, "results/g6/old_regulars.csv"), index=False)
    print(T.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
