"""Growth round 6, study 50: unified player-season panel from native 10-season saves (historical openings).

Sources: results/pd8_historical_audit/run_47718883604 (OLD / PD8 x 2011 / 2016 / 2018 x 2 seeds) and any later
results/g6_native/run_*/ directories with the same harness (candidate arms).

Definitions used everywhere in round 6 (one definition, every arm):
- r0 = first ratings row of a season (preseason, after that offseason's development); r1 = last row of the season
  (after in-season injury rating drops).  Development of the growth rule in offseason s->s+1 = r0[s+1] - r1[s].
  Injury drops (r1 - r0 within a season) are kept apart (inj_drop columns) and never counted as growth.
- age = season - born.
- Real draft position (rdpick, overall 1-60) comes from the real NBA record by srID, never from the sim draft;
  the sim's own overall pick (spick) is kept separately.  Players with no real NBA pick are undrafted (rdpick = NaN).
- Stats: regular season only, rows of the same season summed (trades); bpm = minute-weighted obpm + dbpm.
- present = on an NBA roster (tid >= 0) in that season with a ratings row; exits (retired / unsigned) stay in the
  cohort as absent - failure samples are never dropped.
Output: data/g6_panel.parquet
"""
import glob
import gzip
import json
import os

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SK = ["hgt", "stre", "spd", "jmp", "endu", "ins", "dnk", "ft", "fg", "tp", "oiq", "diq", "drb", "pss", "reb"]
ST = ["gp", "gs", "min", "pts", "fg", "fga", "tp", "tpa", "ft", "fta", "orb", "drb", "ast", "tov", "stl", "blk", "pf",
      "fgAtRim", "fgaAtRim", "fgLowPost", "fgaLowPost", "fgMidRange", "fgaMidRange", "ows", "dws", "vorp"]


def cells():
    dirs = sorted(glob.glob(os.path.join(ROOT, "results/pd8_historical_audit/run_*/*__*__*")))
    dirs += sorted(glob.glob(os.path.join(ROOT, "results/g6_native/run_*/*__*__*")))
    return [d for d in dirs if glob.glob(d + "/full__*.json.gz")]


def one(d, real_pick):
    J = json.load(gzip.open(glob.glob(d + "/full__*.json.gz")[0]))
    arm, start, seed = J["arm"], J["start"], J["seed"]
    run = os.path.basename(os.path.dirname(d))
    end = start + J["years"]
    rows = []
    for p in J["players"]:
        by = {}
        for r in p["ratings"]:
            by.setdefault(r["season"], []).append(r)
        st = {}
        for s in p["stats"]:
            if s["season"] < start:
                continue
            a = st.setdefault(s["season"], {k: 0.0 for k in ST + ["bpm_m", "per_m"]})
            for k in ST:
                a[k] += s.get(k, 0) or 0
            a["bpm_m"] += ((s.get("obpm", 0) or 0) + (s.get("dbpm", 0) or 0)) * (s.get("min", 0) or 0)
            a["per_m"] += (s.get("per", 0) or 0) * (s.get("min", 0) or 0)
            a["tid"] = s["tid"]
        inj = {}
        for i in p["injuries"]:
            x = inj.setdefault(i["season"], [0, 0])
            x[0] += i["games"]
            x[1] += i.get("ovrDrop", 0) or 0
        dr = p["draft"]
        spick = (dr["round"] - 1) * 30 + dr["pick"] if dr["round"] and dr["pick"] else np.nan
        for s in range(start, end + 1):
            if s not in by:
                continue
            r0, r1 = by[s][0], by[s][-1]
            row = {"run": run, "arm": arm, "start": start, "seed": seed, "pid": p["pid"], "srID": p["srID"],
                   "real": p["real"], "name": f"{p['firstName']} {p['lastName']}", "born": p["born"], "season": s,
                   "age": s - p["born"], "draft_year": dr["year"], "spick": spick, "rdpick": real_pick.get(p["srID"], np.nan),
                   "retired_year": p["retiredYear"], "ovr0": r0["ovr"], "pot0": r0["pot"], "ovr1": r1["ovr"],
                   "inj_games": inj.get(s, [0, 0])[0], "inj_ovrdrop": inj.get(s, [0, 0])[1]}
            for k in SK:
                row["r0_" + k] = r0[k]
                row["r1_" + k] = r1[k]
            a = st.get(s)
            for k in ST:
                row[k] = a[k] if a else 0.0
            row["bpm"] = a["bpm_m"] / a["min"] if a and a["min"] > 0 else np.nan
            row["per"] = a["per_m"] / a["min"] if a and a["min"] > 0 else np.nan
            row["tid"] = a["tid"] if a else np.nan
            rows.append(row)
    D = pd.DataFrame(rows)
    # present = has minutes or is on a roster: a player with a ratings row in a season after his retirement is not present
    D["present"] = D.retired_year.isna() | (D.season < D.retired_year.fillna(9999))
    return D


def main():
    r = pd.read_parquet(os.path.join(ROOT, "data/nba_player_seasons.parquet"))
    rp = r[(r.draftPick > 0) & (r.draftRound > 0)].drop_duplicates("slug")  # round 0 / pick 0 = undrafted
    real_pick = dict(zip(rp.slug, (rp.draftRound - 1) * 30 + rp.draftPick))
    out = [one(d, real_pick) for d in cells()]
    P = pd.concat(out, ignore_index=True)
    P.to_parquet(os.path.join(ROOT, "data/g6_panel.parquet"))
    print(P.groupby(["run", "arm", "start", "seed"]).size().to_string())


if __name__ == "__main__":
    main()
