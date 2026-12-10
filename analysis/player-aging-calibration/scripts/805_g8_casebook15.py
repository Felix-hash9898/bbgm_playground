"""Growth G8, study 805: full 15-ability careers of the 30 audited case players (player_paths/cases), every world of
their opening, for the arms in G8_CASE15_ARMS (default OLD,PX8k), with the real NBA box line beside them.
One markdown page per player: per world, season by season all 15 ratings (after that season's Growth), 82-game
minutes, BPM, 3PA share, FT% (100+ FTA) and the pure-Growth change of the season in a compact form.
usage: 805_g8_casebook15.py OUT_DIR PANEL...
"""
import os
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
AB = ["hgt", "stre", "spd", "jmp", "endu", "ins", "dnk", "ft", "fg", "tp", "oiq", "diq", "drb", "pss", "reb"]
ARMS = os.environ.get("G8_CASE15_ARMS", "OLD,PX8k").split(",")
CELLS = {(y, y * 100 + s) for y in (2011, 2016, 2018) for s in (11, 29, 47, 63, 71, 89)}


def main(out_dir, paths):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    cases = sorted(f[:-3] for f in os.listdir(ROOT / "results/pd9u_independent/player_paths/cases") if re.match(r"\d{4}-", f))
    slugs = {c[5:] for c in cases}
    cols = (["arm", "start", "seed", "slug", "season", "age", "mp82", "bpm", "tpa", "fga", "ft", "fta", "ovr", "pot",
             "last_team", "prior_damage"] + [f"r_{k}" for k in AB] + [f"d_{k}" for k in AB])
    parts = []
    for p in paths:
        t = pd.read_parquet(p, columns=cols, filters=[("arm", "in", ARMS), ("slug", "in", sorted(slugs))])
        parts.append(t[pd.Series(list(zip(t.start, t.seed)), index=t.index).isin(CELLS)])
    s = pd.concat(parts, ignore_index=True).drop_duplicates(["arm", "start", "seed", "slug", "season"])
    real = pd.read_parquet(ROOT / "data/nba_player_seasons.parquet")
    real = real[real.slug.isin(slugs)].groupby(["slug", "season"], as_index=False).agg(
        age=("age", "first"), min=("min", "sum"), bpm=("bpm", "mean"), tpa=("tpa", "sum"), fga=("fga", "sum"),
        ft=("ft", "sum"), fta=("fta", "sum"), name=("name", "first"), team_games=("team_games", "max"))
    index = ["# Full 15-ability careers of the 30 audited case players (study 805)\n",
             f"Arms: {', '.join(ARMS)}; worlds: seeds 11 29 47 63 71 89 of each opening. Ratings are after that season's "
             "Growth; `d` lists the pure-Growth changes of 3+ points that season (`!` = permanent injury damage).\n"]
    for case in cases:
        start, slug = int(case[:4]), case[5:]
        g = s[(s.slug == slug) & (s.start == start)]
        rr = real[(real.slug == slug) & real.season.between(start, start + 9)]
        name = rr.name.iloc[0] if len(rr) else slug
        lines = [f"# {name} ({slug}), {start} opening\n", "## NBA\n",
                 "| season | age | min | BPM | 3PAr | FT% |", "|---|---|---|---|---|---|"]
        for _, r in rr.iterrows():
            ftp = f"{r.ft / r.fta:.3f}" if r.fta >= 100 else "."
            tpar = f"{r.tpa / r.fga:.2f}" if r.fga > 0 else "."
            lines.append(f"| {r.season} | {r.age} | {r['min']:.0f} | {r.bpm:+.1f} | {tpar} | {ftp} |")
        for arm in ARMS:
            for seed, w in g[g.arm == arm].groupby("seed"):
                w = w.sort_values("season")
                lines += [f"\n## {arm} {seed}\n", "| season | age | " + " | ".join(AB) + " | ovr | pot | mp82 | BPM | 3PAr | FT% | d |",
                          "|" + "---|" * (len(AB) + 9)]
                for _, r in w.iterrows():
                    if pd.isna(r.r_oiq):
                        continue
                    rat = " | ".join(f"{r[f'r_{k}']:.0f}" for k in AB)
                    ftp = f"{r.ft / r.fta:.3f}" if r.fta >= 100 else "."
                    tpar = f"{r.tpa / r.fga:.2f}" if r.fga > 0 else "."
                    ch = " ".join(f"{k}{r[f'd_{k}']:+.0f}" for k in AB if pd.notna(r[f"d_{k}"]) and abs(r[f"d_{k}"]) >= 3)
                    if r.prior_damage:
                        ch = "! " + ch
                    bpm = f"{r.bpm:+.1f}" if r.mp82 >= 250 else "."
                    lines.append(f"| {r.season} | {r.age:.0f} | {rat} | {r.ovr:.0f} | {r.pot:.0f} | {r.mp82:.0f} | {bpm} | {tpar} | {ftp} | {ch} |")
        (out / f"{case}.md").write_text("\n".join(lines) + "\n")
        index.append(f"- [{name} {start}]({case}.md)")
    (out / "INDEX.md").write_text("\n".join(index) + "\n")
    print(out, len(cases))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:])
