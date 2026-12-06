"""Study 46b: how real top players look at the draft stage, vs generated players (box only, no fitted ratings).

Top player = career peak of 3-season minutes-weighted BPM (seasons >= 500 min) in the top 5 % of the drafted cohort
(real: drafted 1990-2012, careers complete enough; sim: generated players drafted in years 1-8 of 18-year leagues).
For top players vs the rest: draft-pick distribution, age at draft, height, rookie-season z channels.
Output: results/pd_restart/top_talent_entry.csv
"""
import os
import importlib.util
import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
s = importlib.util.spec_from_file_location("e", os.path.join(ROOT, "scripts/340_draft_entry.py"))
E = importlib.util.module_from_spec(s)
s.loader.exec_module(E)


def peak3(d, key):
    d = d[d["min"] >= 500].sort_values([key, "season"])
    d = d.assign(wb=d.bpm * d["min"])
    g = d.groupby(key)
    roll = (g.wb.rolling(3, min_periods=2).sum() / g["min"].rolling(3, min_periods=2).sum()).reset_index(level=0, drop=True)
    d["roll"] = roll
    return d.groupby(key).roll.max()


def real():
    r = pd.read_parquet(os.path.join(ROOT, "data/nba_player_seasons.parquet"))
    r = E.rates(r[r.season >= 1985].copy())
    r = E.zs(r, "season")
    r["draftPick"] = (r.draftRound - 1) * 30 + r.draftPick       # source pick is within round
    pk = peak3(r, "slug")
    c = r[r.draftYear.between(1990, 2012) & r.draftPick.between(1, 60)].drop_duplicates("slug")[["slug", "draftYear", "draftPick", "bornYear", "height"]]
    first = r[r.season == r.draftYear + 1][["slug", "min"] + ["z_" + x for x in E.CH]]
    c = c.merge(first, on="slug", how="left")
    c["peak"] = c.slug.map(pk)
    c["pick"], c["age_draft"], c["hgt_in"] = c.draftPick, c.draftYear - c.bornYear, c.height
    return c


def sim(arm):
    s_ = pd.read_parquet(os.path.join(ROOT, "data/rd_perf_rdPDQ.parquet"))
    s_ = s_[(s_.arm == arm) & (s_.start != 1998)].copy()
    s_ = E.rates(s_)
    s_ = E.zs(s_, ["league", "season"])
    s_["key"] = s_.league + "/" + s_.pid.astype(str)
    pk = peak3(s_, "key")
    g = s_[(~s_.real.astype(bool)) & s_.draft_round.isin([1, 2]) & s_.draft_pick.between(1, 30) & (s_.draft_year - s_.start).between(1, 8)]
    c = g.sort_values("season").drop_duplicates("key").copy()
    first = g[g.season == g.draft_year + 1].set_index("key")
    for x in ["min"] + ["z_" + y for y in E.CH]:
        c[x] = c.key.map(first[x])
    c["peak"] = c.key.map(pk)
    c["pick"] = (c.draft_round - 1) * 30 + c.draft_pick
    c["age_draft"] = c.draft_year - (c.season - c.age)
    c["hgt_in"] = 66 + c.r_hgt * 27 / 100
    return c


def summarise(name, c):
    thr = c.peak.quantile(.95)
    c = c.assign(top=c.peak >= thr)
    rows = []
    for t, g in c.groupby("top"):
        row = {"world": name, "top": t, "n": len(g), "peak_thr": thr, "pick_1_5": (g.pick <= 5).mean(), "pick_6_14": g.pick.between(6, 14).mean(),
               "pick_15_30": g.pick.between(15, 30).mean(), "pick_31_60": (g.pick > 30).mean(), "age_draft": g.age_draft.mean(),
               "age19_20": (g.age_draft <= 20).mean(), "hgt_in": g.hgt_in.mean(), "rookie_500": (g["min"].fillna(0) >= 500).mean()}
        q = g[g["min"].fillna(0) >= 500]
        for x in ["z_bpm", "z_use36", "z_tov_r", "z_ast36", "z_stl36", "z_blk36", "z_trb36", "z_fta36", "z_ts"]:
            row[x] = q[x].mean()
        rows.append(row)
    return rows


def main():
    W = {"real": real(), "OLD": sim("OLD"), "PD7": sim("PD7")}
    T = pd.DataFrame(sum((summarise(k, v) for k, v in W.items()), []))
    T.to_csv(os.path.join(ROOT, "results/pd_restart/top_talent_entry.csv"), index=False)
    pd.set_option("display.width", 250)
    print(T.set_index(["world", "top"]).T.round(3).to_string())


if __name__ == "__main__":
    main()
