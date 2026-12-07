"""Growth round 7, study 15: side-by-side readout of the audit's findings for OLD, PD9U and each R7 candidate.

Reads results/g7/audit_replay/<X>/ (study 714). Every number uses the independent audit's own estimator, on the same
six development cells (OLD and NBA rows come from the PD9U pair; the OLD rows of other pairs are identical runs).
Output: results/g7/replay_summary.md (markdown tables) and printed.
"""
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
REP = ROOT / os.environ.get("G7_REPLAY_OUT", "results/g7/audit_replay")


def md(df, index=True):
    """Minimal markdown table (no tabulate dependency)."""
    d = df.reset_index() if index else df
    cols = [" / ".join(map(str, c)) if isinstance(c, tuple) else str(c) for c in d.columns]
    rows = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    for r in d.itertuples(index=False):
        rows.append("| " + " | ".join("" if (isinstance(v, float) and v != v) else str(v) for v in r) + " |")
    return "\n".join(rows)


def load(name, arms):
    parts = []
    for x in arms:
        f = REP / x / name
        if not f.exists():
            continue
        t = pd.read_csv(f, low_memory=False)
        keep = t.arm.isin([x] + (["OLD", "NBA"] if x == "PD9U" else []))
        parts.append(t[keep])
    return pd.concat(parts, ignore_index=True)


def order(cols, arms):
    pref = ["NBA", "OLD"] + arms
    return [c for c in pref if c in cols] + [c for c in cols if c not in pref]


def table(df, index, value, arms, fmt="{:.3f}"):
    p = df.pivot_table(index=index, columns="arm", values=value, aggfunc="mean", observed=True)
    p = p[order(list(p.columns), arms)]
    return md(p.map(lambda v: "" if pd.isna(v) else fmt.format(v)))


def main(arms):
    out = ["# R7 audit replay: OLD vs PD9U vs candidates (audit estimators, development cells)\n"]
    # P1 technical big moves by age (ins/dnk/fg/drb, low-injury transitions)
    t = load("native_technical_by_age.csv", arms)
    t = t[t.age.between(21, 34)]
    out += ["\n## P1a  share with any of ins/dnk/fg/drb |change| >= 8, low reported injury, by age\n",
            table(t, "age", "rate", arms)]
    # strict reversals
    r = load("healthy_same_team_reversal_counts.csv", arms)
    r["txt"] = r.reversals.astype(int).astype(str) + "/" + r.n.astype(int).astype(str)
    p = r.pivot_table(index="skill", columns="arm", values="txt", aggfunc="first")
    out += ["\n## P1b  strict same-team reversals at 24-27 (>= 8 then >= 8 back)\n", md(p[order(list(p.columns), arms)])]
    # follow-through of large falls at 24-27
    e = load("episode_followthrough.csv", arms)
    e = e[e.age_band.eq("24–27") & e.skill.isin(["ins", "dnk", "fg", "drb", "tp", "ft", "oiq"])]
    for col in ("events", "retains_half_in_2yr", "erased_after_2yr"):
        out += [f"\n## P1c  large single moves at 24-27: {col}\n",
                table(e, ["skill", "direction"], col, arms, "{:.0f}" if col == "events" else "{:.3f}")]
    # one-year dominated 4-year moves
    w = load("native_ability_windows.csv", arms)
    w = w[(w.horizon == 4) & w.skill.isin(["ins", "dnk", "fg", "drb", "tp", "ft", "oiq", "pss"]) & w.age_band.isin(["21–23", "24–27", "28–31"])].copy()
    w["one_year_share"] = w.one_year_count / w.n_large.where(w.n_large > 0)
    out += ["\n## P1d  4-year windows: sd of net change\n", table(w, ["age_band", "skill"], "sd", arms, "{:.2f}"),
            "\n## P1e  4-year windows: gain10 + loss10 (share with |net| >= 10)\n",
            table(w.assign(big=w.gain10 + w.loss10), ["age_band", "skill"], "big", arms),
            "\n## P1f  4-year |net| >= 10 windows dominated by one year (>= 70% of the net)\n",
            table(w, ["age_band", "skill"], "one_year_share", arms)]
    # P2 veteran FT
    f = load("native_veteran_free_throw_path.csv", arms)
    f = f[(f.attempts_each == 250) & f["sample"].isin(["all", "low_injury_vs_nba"]) & f.age_band.isin(["(25, 28]", "(28, 31]", "(31, 34]", "(34, 37]"])]
    out += ["\n## P2a  veteran FT: share of 2+2-season windows falling >= 5pp (250+ FTA per block)\n",
            table(f, ["sample", "age_band"], "at_least_5pp_fall", arms),
            "\n## P2b  veteran FT: mean league-adjusted change over the window (pp)\n",
            table(f.assign(v=100 * f.mean_adj), ["sample", "age_band"], "v", arms, "{:.2f}"),
            "\n## P2c  veteran FT: n windows\n", table(f, ["sample", "age_band"], "n", arms, "{:.0f}")]
    # three-point role
    tr = load("three_point_role_diagnostics.csv", arms)
    h1 = tr[(tr.horizon == 1) & tr.stratum.eq("all")].copy()
    agg = h1.groupby(["arm", "age_band"]).apply(lambda z: np.average(z.mean_rel_tpar, weights=z.n), include_groups=False).rename("v").reset_index()
    out += ["\n## 3a  3PA share, one-year change relative to the league (pp/yr), regulars (750+ both)\n",
            table(agg.assign(v=100 * agg.v), "age_band", "v", arms, "{:.2f}")]
    h3 = tr[(tr.horizon == 3) & tr.stratum.eq("same_team") & tr.age_band.isin(["29–31", "32–34", "35–37"])]
    out += ["\n## 3b  3PA share, three-year change, same team (pp), by period\n",
            table(h3.assign(v=100 * h3.mean_rel_tpar), ["age_band", "period"], "v", arms, "{:.1f}"),
            "\n## 3c  rating-only branch change over three years (tp path alone, pp)\n",
            table(h3.assign(v=100 * h3.rating_only_delta_branch), ["age_band", "period"], "v", arms, "{:.1f}")]
    dcp = load("three_point_decomposition.csv", arms)
    out += ["\n## 3d  young (19-23) three-year change: corr(possessions used, 3PA share)\n",
            table(dcp.assign(world="all"), "world", "r_use_tpar", arms)]
    # rookies and careers
    c = load("five_season_careers.csv", arms)
    k = c[c.cohort.eq("historical_draft") & c.origin.eq(c.start + 1)].copy()
    k["never750"] = k.rot_years.eq(0)
    k["nba_never750"] = k.nba_rot_years.eq(0)
    g = k.groupby(["arm", "start"]).agg(mp5=("actual_mp5", "mean"), nba_mp5=("nba_mp5", "mean"),
                                       never750=("never750", "mean"), nba_never750=("nba_never750", "mean"),
                                       rot_years=("rot_years", "mean"), nba_rot=("nba_rot_years", "mean"), n=("pid", "size")).reset_index()
    nba = g.groupby("start")[["nba_mp5", "nba_never750", "nba_rot"]].first().reset_index().assign(arm="NBA")
    nba = nba.rename(columns={"nba_mp5": "mp5", "nba_never750": "never750", "nba_rot": "rot_years"})
    gg = pd.concat([g, nba], ignore_index=True)
    out += ["\n## R1  first real draft class: mean minutes over five seasons (82-game scale)\n",
            table(gg, "start", "mp5", arms, "{:.0f}"),
            "\n## R2  first real draft class: share never reaching 750 minutes in five seasons\n",
            table(gg, "start", "never750", arms),
            "\n## R3  first real draft class: mean rotation seasons (750+) in five\n",
            table(gg, "start", "rot_years", arms, "{:.2f}")]
    h = load("career_horizons.csv", arms)
    hz = h[h.start_age.eq("(17, 23]") & ((h.horizon == 10) | ((h.start == 2018) & (h.horizon == 8)))]
    hz = hz[~((hz.start == 2018) & (hz.horizon == 10))]
    hz = hz[hz.arm.ne("NBA") | hz.compared_with.eq("OLD")]
    out += ["\n## R4  opening players <= 23 with 500+ minutes: still 750+ at the last season (10; 2018: 8)\n",
            table(hz, "start", "last_rotation", arms)]
    b = load("box_age_changes.csv", arms)
    b1 = b[(b.mp82_min == 750) & b.metric.isin(["bpm", "mpg", "plays36", "ft_pct", "tpar", "ast36", "blk36"])]
    out += ["\n## B1  consecutive seasons (750+ both): sd of yearly change\n",
            table(b1, ["metric", "age_band"], "sd_change", arms),
            "\n## B2  consecutive seasons (750+ both): mean yearly change (league-adjusted rates)\n",
            table(b1, ["metric", "age_band"], "mean_change", arms)]
    pc = load("potential_check.csv", arms)
    out += ["\n## G1  POT check (exceeded by 29, survivors)\n", table(pc, ["band", "through_29"], "exceeded", arms)]
    ve = load("veteran_exit_check.csv", arms)
    ve = ve[ve.mp82 == 1000]
    out += ["\n## G2  veterans with 1000+: no appearance next season\n", table(ve, "age", "no_appearance_next", arms),
            "\n## G3  veterans with 1000+: under 750 next season\n", table(ve, "age", "under_750_next", arms)]
    lc = load("league_context.csv", arms)
    lc = lc[lc.season >= lc.groupby("league").season.transform("min") + 5]
    out += ["\n## L1  minutes share by age (seasons 6-10 of each league)\n",
            table(lc.melt(id_vars=["arm"], value_vars=["min_share_age22", "min_share_age35"]).rename(columns={"variable": "share"}),
                  "share", "value", arms)]
    rm = load("rank_mobility.csv", arms)
    out += ["\n## L2  rank mobility\n", table(rm.melt(id_vars=["arm"], value_vars=["r_given_survival", "young_top_decile_kept", "peak_top_from_below_80pct"]).rename(columns={"variable": "m"}), "m", "value", arms)]
    pp = load("native_four_year_playing_paths.csv", arms)
    pp = pp[pp.age_band.isin(["21–23", "24–27", "28–31", "32–35"]) & pp["sample"].eq("500_all") & pp.metric.isin(["possessions_ended36", "mid36", "fta36", "ast36", "three36", "bpm"])]
    out += ["\n## S1  same player, two 2-season blocks three years apart: sd of change (500+ minutes)\n",
            table(pp, ["metric", "age_band"], "sd", arms, "{:.2f}")]
    text = "\n".join(out) + "\n"
    (ROOT / ("results/g7/replay_summary" + os.environ.get("G7_SUFFIX", "") + ".md")).write_text(text)
    print(text)


if __name__ == "__main__":
    main(sys.argv[1:] or ["PD9U", "R7A", "R7B"])
