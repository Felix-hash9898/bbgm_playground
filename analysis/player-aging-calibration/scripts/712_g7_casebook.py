"""Growth round 7, study 12: same player, same opening and seed, PD9U vs R7A vs R7B (and OLD) - career paths.

For the 30 players of the independent audit's casebook (player_paths/cases) and both development seeds of their
opening, one markdown file per player: per season age, team, minutes, BPM, FT%, 3PA share, and the ratings
ins dnk fg tp ft oiq diq drb pss reb spd jmp, with the largest single-year technical move and the count of
|delta| >= 8 technical moves under each arm. Also a summary table over all 30 x 2 paths.
Output: results/g7/casebook/<start>-<slug>.md and results/g7/casebook/SUMMARY.md
"""
import os
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
CASES = ROOT / "results/pd9u_independent/player_paths/cases"
OUT = ROOT / ("results/g7/casebook" + os.environ.get("G7_SUFFIX", ""))
SHOW = ["ins", "dnk", "fg", "tp", "ft", "oiq", "diq", "drb", "pss", "reb", "spd", "jmp"]
TECH = ["ins", "dnk", "ft", "fg", "tp", "oiq", "diq", "drb", "pss", "reb"]
ARMS = os.environ.get("G7_ARMS", "OLD,PD9U,R7A,R7B").split(",")


def md(df, index=True):
    """Minimal markdown table (no tabulate dependency)."""
    d = df.reset_index() if index else df
    cols = [" / ".join(map(str, c)) if isinstance(c, tuple) else str(c) for c in d.columns]
    rows = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    for r in d.itertuples(index=False):
        rows.append("| " + " | ".join("" if (isinstance(v, float) and v != v) else str(v) for v in r) + " |")
    return "\n".join(rows)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    d = pd.read_parquet(os.environ.get("G7_PANEL") or ROOT / "results/g7/native_player_years_g7.parquet")
    d = d[d.arm.isin(ARMS)]
    d = d[d.real.fillna(False).astype(bool)] if "real" in d else d
    summary = []
    for f in sorted(CASES.glob("20*.md")):
        start, slug = f.stem.split("-", 1)
        start = int(start)
        lines = [f"# {slug} ({start} opening)\n"]
        for seed in sorted(d.loc[d.start == start, "seed"].unique()):
            lines.append(f"\n## seed {seed}\n")
            for arm in ARMS:
                x = d[(d.arm == arm) & (d.start == start) & (d.seed == seed) & (d.slug == slug)].sort_values("season")
                if x.empty:
                    continue
                name = x.name.iloc[0]
                t = x[["season", "age", "last_team", "min", "bpm", "ft_pct", "tpar"] + ["r_" + k for k in SHOW]].copy()
                t.columns = ["season", "age", "team", "min", "bpm", "ft%", "3PAr"] + SHOW
                for c in ("bpm", "ft%", "3PAr"):
                    t[c] = t[c].round(2 if c == "bpm" else 3)
                t["min"] = t["min"].round(0)
                g = x[x.source.eq("direct")]
                big = int((g[["d_" + k for k in TECH]].abs() >= 8).sum().sum())
                mx = g[["d_" + k for k in TECH]].abs().max().max() if len(g) else np.nan
                ft_path = x.r_ft.dropna()
                summary.append({"case": f"{start}-{slug}", "seed": seed, "arm": arm, "name": name, "seasons": len(x),
                                "direct_steps": len(g), "moves_ge8": big, "max_move": mx,
                                "ft_change": ft_path.iloc[-1] - ft_path.iloc[0] if len(ft_path) else np.nan,
                                "fg_change": x.r_fg.dropna().iloc[-1] - x.r_fg.dropna().iloc[0] if x.r_fg.notna().any() else np.nan})
                lines.append(f"\n### {arm}: {name} - direct growth steps {len(g)}, technical moves >= 8: {big}, largest {mx}\n\n")
                lines.append(md(t, index=False) + "\n")
        (OUT / f"{start}-{slug}.md").write_text("".join(lines))
    S = pd.DataFrame(summary)
    S.to_csv(OUT / "summary.csv", index=False)
    agg = S.groupby("arm")[["moves_ge8", "max_move", "ft_change", "fg_change"]].agg(["mean", "median"]).round(2)
    (OUT / "SUMMARY.md").write_text("# Casebook summary (30 audit players x every seed of their opening)\n\n" + md(agg) + "\n")
    print(agg.to_string())


if __name__ == "__main__":
    main()
