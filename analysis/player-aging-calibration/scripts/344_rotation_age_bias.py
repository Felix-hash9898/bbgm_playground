"""Study 47: does the frozen rotation favour veterans at equal productivity?  (diagnostic, no change to rotation)

(a) Mean season-z BPM of players with >= 500 min, by age: if a world's rotation needs young players to be better than
    veterans to give them minutes, its young regulars have higher BPM and its old regulars lower BPM than real.
(b) Minutes at equal productivity: among players with >= 200 min, regress minutes on BPM-z bins and age bands
    (season-z, league-season fixed effects absorbed by z); report the age-band minutes gap at equal BPM vs ages 25-29.
Output: results/pd_restart/rotation_age_bias.csv
"""
import os
import importlib.util
import numpy as np
import pandas as pd
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
s = importlib.util.spec_from_file_location("e", os.path.join(ROOT, "scripts/340_draft_entry.py")); E = importlib.util.module_from_spec(s); s.loader.exec_module(E)
BANDS = [0, 22, 24, 29, 32, 34, 50]
LAB = ["<=22", "23-24", "25-29", "30-32", "33-34", "35+"]


def prep_real():
    r = pd.read_parquet(os.path.join(ROOT, "data/nba_player_seasons.parquet"))
    r = E.rates(r[r.season >= 2000].copy()); r = E.zs(r, "season"); r["grp"] = r.season.astype(str)
    return r


def prep_sim(arm):
    d = pd.read_parquet(os.path.join(ROOT, "data/rd_perf_rdPDO.parquet"))
    d = d[(d.arm == arm) & (d.start != 1998) & ((d.season - d.start) >= 8)].copy()
    d = E.rates(d); d = E.zs(d, ["league", "season"]); d["grp"] = d.league + d.season.astype(str)
    return d


def analyse(name, d):
    d = d.copy()
    d["ab"] = pd.cut(d.age, BANDS, labels=LAB)
    reg = d[d["min"] >= 500]
    a = reg.groupby("ab").z_bpm.mean()
    q = d[(d["min"] >= 200) & d.z_bpm.between(-3, 3)].copy()
    q["bb"] = pd.cut(q.z_bpm, [-3, -1, -.5, 0, .5, 1, 3])
    q["mshare"] = q["min"] / q.groupby("grp")["min"].transform("max")
    cell = q.groupby(["bb", "ab"]).mshare.mean().unstack()
    w = q.groupby("bb").size() / len(q)
    gap = {b: float(((cell[b] - cell["25-29"]) * w).sum()) for b in LAB}
    return [{"world": name, "age": b, "bpm_z_regulars": a.get(b, np.nan), "minutes_gap_equal_bpm": gap[b]} for b in LAB]


def main():
    W = {"real": prep_real()}
    for arm in ["OLD", "PD8", "PD8G4"]:
        W[arm] = prep_sim(arm)
    T = pd.DataFrame(sum((analyse(k, v) for k, v in W.items()), []))
    T.to_csv(os.path.join(ROOT, "results/pd_restart/rotation_age_bias.csv"), index=False)
    pd.set_option("display.width", 200)
    print("(a) mean season-z BPM of >= 500-min players, by age")
    print(T.pivot(index="age", columns="world", values="bpm_z_regulars").reindex(LAB)[["real", "OLD", "PD8", "PD8G4"]].round(2).to_string())
    print("(b) minutes (share of the league-season max) at equal BPM, gap vs 25-29")
    print(T.pivot(index="age", columns="world", values="minutes_gap_equal_bpm").reindex(LAB)[["real", "OLD", "PD8", "PD8G4"]].round(3).to_string())


if __name__ == "__main__":
    main()
