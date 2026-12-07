"""Growth round 7, study 11: native acceptance checks on ratings, veterans, GM experience and league ecology.

Input: results/g7/native_player_years_g7.parquet (audit OLD / PD9U rows plus the R7 candidate rows, script 710).
Rating-level (direct in-league growth rows; 'stable' = same team before and after, >= 750 minutes scaled to 82 games
in both seasons, one team each season, no in-season rating damage the season before):
  A2/A3 share of player-years with any technical |delta| >= 8 by develop age, and 27 vs 28;
  A4 consecutive reversals (>= 8 then >= 8 the other way, both stable), per creation rating;
  C6 one-year physical drops >= 7 (spd, jmp, stre, endu).
Veterans (consecutive seasons, both >= 1000 minutes scaled): 3PA share and 3P% (>= 100 3PA both) yearly change at
31+, BPM yearly change at 31+, minutes per game change at 35-37 (all players with a next season).
GM experience: POT check (players 19-22 with a first POT; share whose OVR later exceeds it by age 29 among those
observed at 26+); corr of rating at 22 and 27 for the same player.
Ecology (reported only): regulars (>= 1000 minutes scaled) per league-season by age group, seasons 5-10.
Output: results/g7/native_checks.csv (long format) and a printed summary.
"""
import os
import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TECH = ["ins", "dnk", "ft", "fg", "tp", "oiq", "diq", "drb", "pss", "reb"]
PHYS = ["spd", "jmp", "stre", "endu"]
CREATION = ["ins", "dnk", "fg", "drb", "oiq", "tp", "ft"]


def load():
    d = pd.read_parquet(os.environ.get("G7_PANEL") or os.path.join(ROOT, "results/g7/native_player_years_g7.parquet"))
    d["cell"] = d.arm + "/" + d.start.astype(str) + "/" + d.seed.astype(str)
    d["key"] = d.cell + "/" + d.pid.astype(str)
    return d


def with_prev(d, cols):
    p = d[["key", "season"] + cols].copy()
    p["season"] += 1
    return d.merge(p, on=["key", "season"], how="left", suffixes=("", "_prev"))


def rating_checks(d):
    rows = []
    g = d[d.source.eq("direct")].copy()
    g = with_prev(g, ["mp82", "n_teams", "last_team", "inseason_damage"])
    g["stable"] = (g.mp82.ge(750) & g.mp82_prev.ge(750) & g.n_teams.eq(1) & g.n_teams_prev.eq(1)
                   & g.team_pre.eq(g.last_team_prev) & g.inseason_damage_prev.eq(False))
    g["any8"] = (g[["d_" + k for k in TECH]].abs() >= 8).any(axis=1)
    for arm, x in g.groupby("arm"):
        for lo, hi in [(19, 22), (23, 23), (24, 27), (27, 27), (28, 28), (29, 31), (32, 35), (36, 40)]:
            for lab, y in (("all", x), ("stable", x[x.stable])):
                z = y[y.age.between(lo, hi)]
                rows.append({"arm": arm, "check": f"any8_{lab}", "group": f"{lo}-{hi}", "n": len(z), "value": z.any8.mean()})
        for k in PHYS:
            z = x[x.age.ge(28)]
            rows.append({"arm": arm, "check": "phys_drop7", "group": k, "n": len(z), "value": (z["d_" + k] <= -7).mean()})
        # consecutive reversals among stable pairs
        n = x[["key", "season", "stable"] + ["d_" + k for k in CREATION]].copy()
        nx = n.copy()
        nx["season"] -= 1
        j = n.merge(nx, on=["key", "season"], suffixes=("", "_next"))
        j = j[j.stable & j.stable_next]
        for k in CREATION:
            a, b = j["d_" + k], j[f"d_{k}_next"]
            rev = (a.abs() >= 8) & (b.abs() >= 8) & (a * b < 0)
            rows.append({"arm": arm, "check": "reversal_stable", "group": k, "n": len(j), "value": rev.mean()})
    return rows


def veteran_checks(d):
    rows = []
    x = with_prev(d, ["mp82", "tpa", "fga", "tp", "bpm", "mpg", "gp"])
    x = x[x.season.gt(x.start)]
    both = x.mp82.ge(1000) & x.mp82_prev.ge(1000)
    for arm, y in x.groupby("arm"):
        v = y[both.loc[y.index] & y.age.ge(32)]
        tpar = v.tpa / v.fga.where(v.fga > 0) - v.tpa_prev / v.fga_prev.where(v.fga_prev > 0)
        rows.append({"arm": arm, "check": "vet_tpar_change", "group": "32+", "n": tpar.notna().sum(), "value": tpar.mean()})
        w = v[v.tpa.ge(100) & v.tpa_prev.ge(100)]
        rows.append({"arm": arm, "check": "vet_3p_pct_change", "group": "32+", "n": len(w),
                     "value": (w.tp / w.tpa - w.tp_prev / w.tpa_prev).mean()})
        rows.append({"arm": arm, "check": "vet_bpm_change", "group": "32+", "n": len(v), "value": (v.bpm - v.bpm_prev).mean()})
        m = y[y.age.between(35, 37) & y.gp.gt(0) & y.gp_prev.gt(0)]
        rows.append({"arm": arm, "check": "mpg_change", "group": "35-37", "n": len(m), "value": (m.mpg - m.mpg_prev).mean()})
    return rows


def gm_checks(d):
    rows = []
    for arm, x in d.groupby("arm"):
        first = x[x.age.between(19, 22) & x.pot.notna()].sort_values("season").groupby("key").first()
        later = x[x.age.le(29)].groupby("key").ovr.max()
        seen = x.groupby("key").age.max()
        k = first.index[seen.reindex(first.index).ge(26)]
        exceeded = later.reindex(k) > first.loc[k, "pot"]
        rows.append({"arm": arm, "check": "pot_exceeded_by29", "group": "first POT 19-22", "n": len(k), "value": exceeded.mean()})
        a22 = x[x.age.eq(22)].set_index("key")
        a27 = x[x.age.eq(27)].set_index("key")
        common = a22.index.intersection(a27.index)
        for r in ["ovr", "fg", "tp", "ins", "oiq", "ft"]:
            col = r if r == "ovr" else "r_" + r
            rows.append({"arm": arm, "check": "corr_22_27", "group": r, "n": len(common),
                         "value": a22.loc[common, col].corr(a27.loc[common, col])})
    return rows


def ecology(d):
    rows = []
    x = d[(d.season - d.start).between(5, 10) & d.mp82.ge(1000)]
    bins = pd.cut(x.age, [0, 23, 26, 30, 34, 60], labels=["<=23", "24-26", "27-30", "31-34", "35+"])
    per = x.groupby([x.arm, x.cell, x.season, bins], observed=True).size().groupby(level=[0, 3], observed=True).mean()
    for (arm, b), v in per.items():
        rows.append({"arm": arm, "check": "regulars_per_league_season", "group": str(b), "n": 0, "value": v})
    return rows


def real_rows():
    import importlib.util
    spec = importlib.util.spec_from_file_location("m701", os.path.join(ROOT, "scripts/701_g7_change_persistence.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    r = m.real_panel()
    r = r[r.season.between(2001, 2025)].copy()
    r["arm"], r["start"], r["key"] = "NBA", 0, r.slug
    return r


def main():
    d = load()
    T = pd.DataFrame(rating_checks(d) + veteran_checks(d) + veteran_checks(real_rows()) + gm_checks(d) + ecology(d))
    T.to_csv(os.path.join(ROOT, "results/g7/native_checks" + os.environ.get("G7_SUFFIX", "") + ".csv"), index=False)
    pd.set_option("display.width", 250)
    pd.set_option("display.max_rows", 300)
    print(T.pivot_table(index=["check", "group"], columns="arm", values="value").round(4).to_string())
    print(T[T.check.isin(["any8_stable", "reversal_stable"])].pivot_table(index=["check", "group"], columns="arm", values="n").to_string())


if __name__ == "__main__":
    main()
