"""Growth round 8, study 21: compact career view of named real players, every seed of their opening, real vs arms.
Each cell: season BPM (minutes in hundreds) from the opening; real = the player's real career in the same seasons.
usage: G7_PANEL=<parquet> G7_ARMS=R7C,R8P 721_g7_career_view.py slug:start [...]
"""
import os
import sys

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PANEL = os.environ.get("G7_PANEL", os.path.join(ROOT, "results/g7/pooled_player_years.parquet"))
ARMS = os.environ.get("G7_ARMS", "R7C,R8P").split(",")


def cell(r):
    if r is None or r["min"] < 100:
        return "  .  "
    return f"{r.bpm:+.1f}({r['min'] / 100:.0f})"


def main():
    sim = pd.read_parquet(PANEL, columns=["arm", "start", "seed", "slug", "season", "age", "min", "bpm", "ovr"])
    real = pd.read_parquet(os.path.join(ROOT, "data/nba_player_seasons.parquet"), columns=["slug", "season", "age", "min", "bpm"])
    real = real.groupby(["slug", "season"], as_index=False).agg(age=("age", "first"), min=("min", "sum"), bpm=("bpm", "mean"))
    for arg in sys.argv[1:]:
        slug, start = arg.split(":")
        start = int(start)
        seasons = list(range(start, start + 11))
        rr = real[real.slug == slug].set_index("season")
        s = sim[(sim.slug == slug) & (sim.start == start)]
        if s.empty:
            continue
        age0 = int(s.age.iloc[0] - (s.season.iloc[0] - start))
        print(f"\n### {slug} ({start} opening, age {age0} at opening); BPM(minutes/100) per season")
        print("| world | " + " | ".join(str(x) for x in seasons) + " |")
        print("|---" * (len(seasons) + 1) + "|")
        print("| NBA | " + " | ".join(cell(rr.loc[x]) if x in rr.index else "  .  " for x in seasons) + " |")
        for arm in ARMS:
            for seed, g in s[s.arm == arm].groupby("seed"):
                g = g.set_index("season")
                print(f"| {arm} {seed} | " + " | ".join(cell(g.loc[x]) if x in g.index else "  .  " for x in seasons) + " |")


if __name__ == "__main__":
    main()
