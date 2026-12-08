"""Growth round 8, study 22: every audited case player (30) in every cell of his opening, real vs arms.
Per world line: min-weighted BPM in sim seasons 0-2 / 3-5 / 6-9, best season BPM (>=1000 min), seasons >= 1000 min,
total minutes (thousands), ovr at season 0/3/6/9 (sim), and the three largest technical rating changes season 0 -> last.
usage: G7_PANEL=<parquet> G7_ARMS=OLD,PD9U,R8Q 722_g7_casebook_review.py  (writes results/g7/casebook_review.md)
"""
import os
import re

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PANEL = os.environ.get("G7_PANEL", os.path.join(ROOT, "results/g7/pooled_player_years.parquet"))
ARMS = os.environ.get("G7_ARMS", "OLD,PD9U,R8Q").split(",")
OUT = os.environ.get("G7_OUT", os.path.join(ROOT, "results/g7/casebook_review.md"))
TECH = ["ins", "dnk", "ft", "fg", "tp", "oiq", "diq", "drb", "pss", "reb", "spd", "jmp", "stre", "endu"]


def phases(g, start):
    out = []
    for lo, hi in ((0, 2), (3, 5), (6, 9)):
        x = g[(g.season - start).between(lo, hi) & (g["min"] > 0)]
        out.append(f"{np.average(x.bpm, weights=x['min']):+5.1f}" if x["min"].sum() >= 500 else "   . ")
    big = g[g["min"] >= 1000]
    best = f"{big.bpm.max():+5.1f}" if len(big) else "   . "
    return out + [best, f"{len(big):2d}", f"{g['min'].sum() / 1000:4.1f}"]


def main():
    cases = sorted(f[:-3] for f in os.listdir(os.path.join(ROOT, "results/pd9u_independent/player_paths/cases")) if re.match(r"\d{4}-", f))
    cols = ["arm", "start", "seed", "slug", "season", "age", "min", "bpm", "ovr", "pot", "tid" if False else "last_team"] + [f"r_{k}" for k in TECH]
    sim = pd.read_parquet(PANEL, columns=cols)
    sim = sim[sim.arm.isin(ARMS)]
    real = pd.read_parquet(os.path.join(ROOT, "data/nba_player_seasons.parquet"), columns=["slug", "season", "age", "min", "bpm", "name"])
    real = real.groupby(["slug", "season"], as_index=False).agg(age=("age", "first"), min=("min", "sum"), bpm=("bpm", "mean"), name=("name", "first"))
    lines = ["# Casebook review: all audited case players, all cells of their opening\n",
             "BPM phases are min-weighted over sim seasons 0-2 / 3-5 / 6-9 from the opening (needs 500+ min). best = best season BPM with 1000+ min; "
             "n1k = seasons with 1000+ min; kmin = total minutes / 1000; ovr at seasons 0/3/6/9; changes = three largest rating changes season 0 -> last season present.\n"]
    for case in cases:
        start, slug = int(case[:4]), case[5:]
        rr = real[(real.slug == slug) & real.season.between(start, start + 9)]
        s = sim[(sim.slug == slug) & (sim.start == start)]
        if s.empty:
            continue
        name = real[real.slug == slug].name.iloc[0] if (real.slug == slug).any() else slug
        age0 = int(s.age.iloc[0] - (s.season.iloc[0] - start))
        lines += [f"\n## {name} ({slug}), {start} opening, age {age0}\n", "| world | 0-2 | 3-5 | 6-9 | best | n1k | kmin | ovr 0/3/6/9 | largest changes |", "|---|---|---|---|---|---|---|---|---|"]
        lines.append("| NBA | " + " | ".join(phases(rr, start)) + " | | |")
        for arm in ARMS:
            for seed, g in s[s.arm == arm].groupby("seed"):
                g = g.sort_values("season")
                ov = "/".join(f"{g[g.season == start + k].ovr.iloc[0]:.0f}" if (g.season == start + k).any() and g[g.season == start + k].ovr.notna().iloc[0] else "." for k in (0, 3, 6, 9))
                rated = g[g.r_oiq.notna()]
                first, last = rated.iloc[0], rated.iloc[-1]
                ch = pd.Series({k: last[f"r_{k}"] - first[f"r_{k}"] for k in TECH})
                ch = ch.reindex(ch.abs().sort_values(ascending=False).index[:3])
                chs = " ".join(f"{k}{v:+.0f}" for k, v in ch.items())
                lines.append(f"| {arm} {seed} | " + " | ".join(phases(g, start)) + f" | {ov} | {chs} (to {int(last.age)}) |")
    open(OUT, "w").write("\n".join(lines) + "\n")
    print(OUT, len(cases))


if __name__ == "__main__":
    main()
