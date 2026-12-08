"""Growth round 7, study 18: where does the sim league's age structure diverge from the NBA, and when?

(a) League minutes share by age group and regulars (>= 1000 minutes, 82-game scale) by age group, by sim season
    index (season - opening), every arm vs the real NBA in the same calendar seasons (same openings).
    Index 0 is the opening season: historical ratings, frozen rotation, no Growth step yet applied to it.
(b) Same real draftees (draft year D in [start-1, start+3]): minutes per 82 games at career season k = 0..5
    (0 when not in the league or no games), real vs sim, and BPM / ovr of those with >= 500 minutes.
usage: G7_PANELS=<parquet>[:<parquet>...] 718_g7_age_structure.py   (default: development + held-out panels)
Output: results/g7/age_structure.csv, results/g7/draftee_minutes.csv
"""
import importlib.util
import os

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("m701", os.path.join(ROOT, "scripts/701_g7_change_persistence.py"))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
ARMS = os.environ.get("G7_ARMS", "OLD,PD9U,R7C").split(",")
PANELS = os.environ.get("G7_PANELS", ":".join(os.path.join(ROOT, f"results/g7/{f}") for f in
                                               ("native_player_years_g7.parquet", "holdout_player_years.parquet"))).split(":")
BANDS = [0, 22, 25, 29, 33, 50]
LAB = ["<=22", "23-25", "26-29", "30-33", "34+"]


def load_sim():
    out = []
    for p in PANELS:
        os.environ["G7_PANEL"] = p
        os.environ["G7_NATIVE"] = "1"
        s = m.sim_panel()
        out.append(s[s.arm.isin(ARMS)])
    return pd.concat(out, ignore_index=True)


def shares(d, keys):
    d = d.assign(band=pd.cut(d.age, BANDS, labels=LAB))
    tot = d.groupby(keys)["min"].transform("sum")
    d["w"] = d["min"] / tot
    share = d.groupby(keys + ["band"], observed=True).w.sum().unstack("band")
    reg = d[d.mp82 >= 1000].groupby(keys + ["band"], observed=True).size().unstack("band")
    lg_teams = d.groupby(keys).team_games.max()  # not used for scaling; NBA and sim both 30 teams in these years
    return share, reg


def main():
    real, sim = m.real_panel(), load_sim()
    cells = sim[["start", "seed"]].drop_duplicates()
    rows = []
    # (a) by season index
    s_share, s_reg = shares(sim, ["arm", "start", "seed", "season"])
    r_share, r_reg = shares(real, ["season"])
    for (arm, start, seed, season), v in s_share.iterrows():
        idx = season - start
        if season > 2025:
            rv, rr = None, None
        else:
            rv, rr = r_share.loc[season], r_reg.loc[season]
        for b in LAB:
            rows.append({"arm": arm, "start": start, "seed": seed, "idx": idx, "band": b,
                         "share": v.get(b, 0.0), "regs": s_reg.loc[(arm, start, seed, season)].get(b, 0),
                         "nba_share": None if rv is None else rv.get(b, 0.0),
                         "nba_regs": None if rr is None else rr.get(b, 0)})
    A = pd.DataFrame(rows)
    A.to_csv(os.path.join(ROOT, "results/g7/age_structure.csv"), index=False)
    A["idxb"] = pd.cut(A.idx, [-1, 0, 2, 5, 10], labels=["0", "1-2", "3-5", "6-10"])
    pd.set_option("display.width", 250)
    print("== minutes share by age group, by sim season index (mean over cells); NBA = same calendar seasons")
    t = A.pivot_table(index=["band", "idxb"], columns="arm", values="share", observed=True)
    t["NBA"] = A[A.arm == ARMS[0]].pivot_table(index=["band", "idxb"], values="nba_share", observed=True)
    print((100 * t).round(1).to_string())
    print("\n== regulars (>= 1000 min) per league-season by age group")
    t = A.pivot_table(index=["band", "idxb"], columns="arm", values="regs", observed=True)
    t["NBA"] = A[A.arm == ARMS[0]].pivot_table(index=["band", "idxb"], values="nba_regs", observed=True)
    print(t.round(1).to_string())
    # (b) same real draftees, career season k
    rows = []
    rr = real.set_index(["slug", "season"])
    for (arm, start, seed), g in sim[sim.real.fillna(False).astype(bool)].groupby(["arm", "start", "seed"]):
        coh = g[g.draft_year.between(start - 1, start + 3)]
        last = g.season.max()
        for slug, p in coh.groupby("slug"):
            D = int(p.draft_year.iloc[0])
            ps = p.set_index("season")
            for k in range(0, 6):
                yr = D + 1 + k
                if yr > last or yr > 2025 or yr < start:
                    continue
                sv = ps.loc[yr] if yr in ps.index else None
                rv = rr.loc[(slug, yr)] if (slug, yr) in rr.index else None
                pick = int(p.pick.iloc[0]) if pd.notna(p.pick.iloc[0]) else 99
                for world, v in ((arm, sv), ("NBA@" + arm, rv)):
                    mp = 0.0 if v is None or pd.isna(v.get("mp82")) else float(v["mp82"])
                    rows.append({"world": world, "arm": arm, "start": start, "seed": seed, "slug": slug, "k": k,
                                 "pick": pick, "mp82": mp,
                                 "bpm": float(v["bpm"]) if v is not None and mp >= 500 else np.nan,
                                 "ovr": float(v["ovr"]) if (v is not None and "ovr" in v and world == arm) else np.nan})
    B = pd.DataFrame(rows)
    B.to_csv(os.path.join(ROOT, "results/g7/draftee_minutes.csv"), index=False)
    B["pb"] = pd.cut(B.pick, [0, 5, 14, 30, 99], labels=["1-5", "6-14", "15-30", "31+/undrafted"])
    print("\n== same real draftees: minutes per 82 games (0 if absent) by career season k; NBA@arm = the same players, "
          "real careers, counted once per sim cell")
    t = B.pivot_table(index="k", columns="world", values="mp82").round(0)
    print(t.to_string())
    print("\n== same, by pick band, k = 1 and k = 4")
    t = B[B.k.isin([1, 4])].pivot_table(index=["pb", "k"], columns="world", values="mp82", observed=True).round(0)
    print(t.to_string())
    print("\n== same real draftees with >= 500 min: mean BPM by k (sim BPM in its own units)")
    print(B.pivot_table(index="k", columns="world", values="bpm").round(2).to_string())
    print("\n== sim ovr of the same draftees by k (all present)")
    print(B[B.world.isin(ARMS)].pivot_table(index="k", columns="world", values="ovr").round(1).to_string())


if __name__ == "__main__":
    main()
