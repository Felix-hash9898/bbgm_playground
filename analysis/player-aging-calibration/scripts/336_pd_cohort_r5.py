# PD study 35b: fixed cohorts (script 314) for OLD, PD1, PD4, PD5; outputs *_r4.
"""PD restart, study 10: fixed-cohort accounting (no survivor selection), arms OLD / PD1 / OLDE1 / PD1E1.

Cohorts per league (18-year starts 2021, 2024, 2008; identical seeds across arms):
  init   every player rostered at the opening (real players), by age at the start;
  draft  every generated player drafted in seasons start .. start+8, by overall-pick band.
Each member is followed every season whether he plays, sits unsigned or has retired:
  status  R rostered (tid >= 0 in that season's market snapshot), F free agent, X retired / gone;
  ovr     the season's ratings row (free agents keep developing; after retirement the last value is carried as ovr_last);
  rot     >= 500 regular-season minutes that season.
Exit analysis: player-seasons rostered at k with outcome = not rostered at k+1, by age and by ability relative to
the league-season (percentile of OVR among rostered players). The exit rules are the same code in every arm, so
  hazard(age, rel) per arm  -> if similar, retention differences come from the ability distribution (growth);
  counterfactual exits     = each arm's player-seasons under OLD's binned hazard.
Output: results/pd_restart/cohort_*.csv
"""
import glob
import gzip
import json
import os
import sys

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUNS = {"OLD": "47479971348", "PD8": "47624678103", "PD8G4": "47625019812", "PD8G5": "47630261967", "OLDG1": "47630261967"}
OUT = os.path.join(ROOT, "results/pd_restart")


def load_cell(path, arm):
    d = json.load(gzip.open(path))
    start = d["start"]
    league = f"{arm}/{start}/{d['seed']}"
    status = {start: {m[0]: m[1] for m in d["openingMarket"]}}
    for s in d["snapshots"]:
        status[s["season"]] = {m[0]: m[1] for m in s["market"]}
    seasons = sorted(status)
    rows = []
    for p in d["players"]:
        rat = {r["season"]: r["ovr"] for r in p["ratings"]}
        mins = {}
        for s in p["stats"]:
            mins[s["season"]] = mins.get(s["season"], 0) + s["min"]
        tid0 = status[start].get(p["pid"])
        init = tid0 is not None and tid0 >= 0
        gen = not p["real"] and p["srID"] is None
        dr = p["draft"]
        drafted = gen and start <= dr["year"] <= start + 8
        if not (init or drafted):
            continue
        k0 = start if init else dr["year"] + 1
        last = None
        for s in seasons:
            if s < k0:
                continue
            t = status[s].get(p["pid"])
            st = "R" if t is not None and t >= 0 else ("F" if t == -1 else "X")
            o = rat.get(s)
            if o is not None and st != "X":
                last = o
            rows.append({"league": league, "arm": arm, "start": start, "pid": p["pid"],
                         "cohort": "init" if init else "draft", "k": s - k0, "season": s, "age": s - p["born"],
                         "age0": k0 - p["born"], "status": st, "ovr": o if st != "X" else np.nan, "ovr_last": last,
                         "rot": mins.get(s, 0) >= 500, "min": mins.get(s, 0),
                         "round": dr["round"], "pick": dr["pick"], "retiredYear": p["retiredYear"]})
    return rows


def build():
    rows = []
    for arm, run in RUNS.items():
        for f in sorted(glob.glob(os.path.join(ROOT, f"results/pd_restart/run_{run}/cells/{arm}__*/full__*.json.gz"))):
            if "__1998__" in f:
                continue
            rows += load_cell(f, arm)
    D = pd.DataFrame(rows)
    # ability relative to the league-season: OVR percentile among all rostered players of that league-season (any cohort)
    return D


def league_rel(arm_runs):
    """OVR percentile among every rostered player (not only the cohorts), per league-season."""
    out = []
    for arm, run in arm_runs.items():
        for f in sorted(glob.glob(os.path.join(ROOT, f"results/pd_restart/run_{run}/cells/{arm}__*/full__*.json.gz"))):
            if "__1998__" in f:
                continue
            d = json.load(gzip.open(f))
            league = f"{arm}/{d['start']}/{d['seed']}"
            mk = {d["start"]: d["openingMarket"]}
            for s in d["snapshots"]:
                mk[s["season"]] = s["market"]
            rat = {p["pid"]: {r["season"]: r["ovr"] for r in p["ratings"]} for p in d["players"]}
            born = {p["pid"]: p["born"] for p in d["players"]}
            for s, m in mk.items():
                for pid, tid, *_ in m:
                    if tid >= 0 and s in rat.get(pid, {}):
                        out.append((league, s, pid, rat[pid][s], s - born[pid]))
    L = pd.DataFrame(out, columns=["league", "season", "pid", "ovr_l", "age_l"])
    L["rel"] = L.groupby(["league", "season"]).ovr_l.rank(pct=True)
    return L


def main():
    D = build()
    L = league_rel(RUNS)
    D = D.merge(L[["league", "season", "pid", "rel"]], on=["league", "season", "pid"], how="left")
    D.to_parquet(os.path.join(ROOT, "data/pd_cohort_r5.parquet"))
    pd.set_option("display.width", 260)
    pd.set_option("display.max_rows", 400)
    arms = ["OLD", "PD8", "PD8G4", "PD8G5", "OLDG1"]
    # A: initial cohort by starting age
    I = D[D.cohort == "init"].copy()
    I["ageg"] = pd.cut(I.age0, [0, 24, 29, 33, 50], labels=["<=24", "25-29", "30-33", "34+"])
    A = I[I.k.isin([0, 2, 4, 6, 8, 10])].groupby(["ageg", "k", "arm"]).agg(
        n=("pid", "size"), rostered=("status", lambda s: (s == "R").mean()), retired=("status", lambda s: (s == "X").mean()),
        rot=("rot", "mean"), ovr_alive=("ovr", "mean"), ovr_last=("ovr_last", "mean")).reset_index()
    A.to_csv(os.path.join(OUT, "cohort_init_r5.csv"), index=False)
    print("== initial rosters, by age at start")
    print(A.pivot_table(index=["ageg", "k"], columns="arm", values=["rostered", "rot", "ovr_last"]).reindex(
        columns=arms, level=1).round(2).to_string())
    # B: draft cohorts by band
    G = D[D.cohort == "draft"].copy()
    ov = np.where(G["round"] >= 1, (G["round"] - 1) * 30 + G["pick"], 999)
    G["band"] = pd.cut(ov, [0, 5, 14, 30, 60, 10_000], labels=["1-5", "6-14", "15-30", "31-60", "undr"])
    B = G[G.k.isin([0, 1, 2, 3, 4, 6, 8])].groupby(["band", "k", "arm"]).agg(
        n=("pid", "size"), rostered=("status", lambda s: (s == "R").mean()), rot=("rot", "mean"),
        ovr_last=("ovr_last", "mean"), ovr_sd=("ovr_last", "std"), rel=("rel", "mean"),
        p90=("ovr_last", lambda x: x.quantile(.9))).reset_index()
    B.to_csv(os.path.join(OUT, "cohort_draft_r5.csv"), index=False)
    print("== generated draft cohorts (k = seasons after the draft; ovr_last carries the value at exit)")
    print(B.pivot_table(index=["band", "k"], columns="arm", values=["rostered", "rot", "ovr_last", "ovr_sd"]).reindex(
        columns=arms, level=1).round(2).to_string())
    # C: exit hazard by age and relative ability, all cohorts, rostered at k
    D = D.sort_values(["league", "pid", "k"])
    D["next"] = D.groupby(["league", "pid"]).status.shift(-1)
    H = D[(D.status == "R") & D.next.notna() & D.rel.notna()].copy()
    H["exit"] = H.next != "R"
    H["ab"] = pd.cut(H.age, [0, 24, 28, 31, 33, 35, 50], labels=["<=24", "25-28", "29-31", "32-33", "34-35", "36+"])
    H["rb"] = pd.cut(H.rel, [0, .2, .4, .6, .8, 1], labels=["q1", "q2", "q3", "q4", "q5"])
    T = H.groupby(["arm", "ab", "rb"]).exit.agg(["mean", "size"]).reset_index()
    T.to_csv(os.path.join(OUT, "cohort_hazard_r5.csv"), index=False)
    print("== exit hazard given age band x relative-ability quintile")
    print(T.pivot_table(index=["ab", "rb"], columns="arm", values="mean").reindex(columns=arms).round(3).to_string())
    old = T[T.arm == "OLD"].set_index(["ab", "rb"])["mean"]
    rows = []
    for arm in arms:
        x = H[H.arm == arm]
        cf = old.reindex(pd.MultiIndex.from_frame(x[["ab", "rb"]])).to_numpy()
        for ab, g in x.groupby("ab"):
            m = (x.ab == ab).to_numpy()
            rows.append({"arm": arm, "age": ab, "n": int(m.sum()), "exit_actual": float(x.exit[m].mean()),
                         "exit_under_OLD_rules": float(np.nanmean(cf[m])),
                         "share_q5": float((g.rb == "q5").mean()), "share_q1": float((g.rb == "q1").mean()),
                         "rel_mean": float(g.rel.mean())})
    C = pd.DataFrame(rows)
    C.to_csv(os.path.join(OUT, "cohort_exit_cf_r5.csv"), index=False)
    print("== exits: actual vs the arm's own (age, relative ability) mix under OLD's hazard table")
    print(C.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
