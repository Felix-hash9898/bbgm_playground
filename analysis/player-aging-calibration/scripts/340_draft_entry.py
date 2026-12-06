"""Study 45: draft entry, real NBA vs generated prospects, measured in box channels (no fitted ratings as truth).

Real: drafted 1995-2019 (picks 1-60), rookie season = draftYear + 1.  Sim: generated players (real == False) drafted in
simulated seasons, rookie season = draft_year + 1; arms OLD / PD5 / PD7 share the identical entry generator (pre-draft
development is fb38275a0 in every arm) and differ only by one post-draft development year.
Per pick band: share of the class with >= 500 rookie minutes, rookie mpg, and among >= 500-min rookies the season z
(league players >= 500 min) of the channels below.  Also: age at draft, height, class-level cross-skill correlation.
Output: results/pd_restart/draft_entry.csv
"""
import os
import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CH = ["bpm", "ts", "use36", "ast36", "tov_r", "stl36", "blk36", "trb36", "ft_pct", "tp_pct", "tpa36", "fta36"]
BANDS = [(1, 5, "1-5"), (6, 14, "6-14"), (15, 30, "15-30"), (31, 60, "31-60")]


def rates(d):
    m = d["min"].clip(lower=1)
    d["use36"] = (d.fga + .44 * d.fta + d.tov) / m * 36
    d["tov_r"] = d.tov / (d.fga + .44 * d.fta + d.tov).clip(lower=1)
    d["trb36"] = (d.orb + d.drb) / m * 36
    d["ft_pct"] = np.where(d.fta >= 40, d.ft / d.fta.clip(lower=1), np.nan)
    d["tp_pct"] = np.where(d.tpa >= 40, d.tp / d.tpa.clip(lower=1), np.nan)
    for c in ["ast36", "stl36", "blk36", "tpa36", "fta36"]:
        d[c] = d[c.replace("36", "")] / m * 36
    d["ts"] = d.pts / (2 * (d.fga + .44 * d.fta)).clip(lower=1)
    d["bpm"] = d.obpm + d.dbpm
    return d


def zs(d, grp):
    reg = d["min"] >= 500
    for c in CH:
        st = d[reg].groupby(grp)[c].agg(["mean", "std"])
        k = d[grp].apply(tuple, axis=1) if isinstance(grp, list) else d[grp]
        d["z_" + c] = (d[c] - k.map(st["mean"])) / k.map(st["std"])
    return d


def band(p):
    for lo, hi, n in BANDS:
        if lo <= p <= hi:
            return n
    return None


def world_real():
    r = pd.read_parquet(os.path.join(ROOT, "data/nba_player_seasons.parquet"))
    r = r[r.season >= 1990].copy()
    r = rates(r)
    r = zs(r, "season")
    r["hgt_in"] = r.height
    r["draftPick"] = (r.draftRound - 1) * 30 + r.draftPick       # source pick is within round
    dr = r[(r.draftYear.between(1995, 2019)) & r.draftPick.between(1, 60)]
    first = dr[dr.season == dr.draftYear + 1].copy()
    # class roster: every drafted player of the class, even with no NBA minutes in the rookie season
    cls = r[(r.draftYear.between(1995, 2019)) & r.draftPick.between(1, 60)].drop_duplicates("slug")[
        ["slug", "draftYear", "draftPick", "bornYear", "height"]].copy()
    cls = cls.merge(first[["slug", "min", "mpg"] + ["z_" + c for c in CH]], on="slug", how="left")
    cls["min"] = cls["min"].fillna(0)
    cls["age_draft"] = cls.draftYear - cls.bornYear
    cls["pick"] = cls.draftPick
    cls["hgt_in"] = cls.height
    return cls


def world_sim(arm):
    s = pd.read_parquet(os.path.join(ROOT, f"data/rd_perf_rd{os.environ.get('PANEL', 'PDQ')}.parquet"))
    s = s[(s.arm == arm) & (s.start != 1998)].copy()
    s = rates(s)
    s = zs(s, ["league", "season"])
    s["opick"] = (s.draft_round - 1) * 30 + s.draft_pick        # BBGM pick is within round
    g = s[(~s.real.astype(bool)) & (s.draft_round.isin([1, 2])) & s.draft_pick.between(1, 30) & (s.draft_year >= s.start)]
    first = g[g.season == g.draft_year + 1].copy()
    first["age_draft"] = first.age - 1
    first["pick"] = first.opick
    # BBGM hgt rating -> inches (heightToRating: 0..100 = 66..93 in)
    first["hgt_in"] = 66 + first.r_hgt * 27 / 100
    return first


def summarise(name, c):
    rows = []
    c = c.copy()
    c["band"] = c.pick.apply(band)
    for b, g in c.groupby("band"):
        q = g[g["min"] >= 500]
        row = {"world": name, "band": b, "n": len(g), "share_500min": (g["min"] >= 500).mean(),
               "mpg_all": (g["mpg"].fillna(0)).mean(), "age_draft": g.age_draft.mean(),
               "hgt_in": g.hgt_in.mean(), "hgt_sd": g.hgt_in.std()}
        for ch in CH:
            row["z_" + ch] = q["z_" + ch].mean()
        rows.append(row)
    return rows


def level_corr(name, c):
    q = c[c["min"] >= 500][["z_ast36", "z_stl36", "z_blk36", "z_trb36", "z_ft_pct", "z_ts", "z_use36"]].dropna()
    R = q.corr().to_numpy()
    iu = np.triu_indices(R.shape[0], 1)
    return {"world": name, "mean_abs_corr": np.abs(R[iu]).mean(), "ast_stl": R[0, 1], "ft_ast": R[4, 0], "use_ts": R[6, 5],
            "stl_blk": R[1, 2], "n": len(q)}


def by_age(name, c):
    q = c[c.pick <= 30]
    out = []
    for a, g in q.groupby(q.age_draft.clip(19, 23)):
        p = g[g["min"] >= 500]
        out.append({"world": name, "age_draft": a, "n": len(g), "share_500": (g["min"] >= 500).mean(),
                    "z_bpm": p.z_bpm.mean(), "z_tov_r": p.z_tov_r.mean(), "z_use36": p.z_use36.mean(), "z_ast36": p.z_ast36.mean(),
                    "z_stl36": p.z_stl36.mean(), "z_trb36": p.z_trb36.mean(), "z_fta36": p.z_fta36.mean()})
    return out


def main():
    W = {"real": world_real()}
    W["real06"] = W["real"][W["real"].draftYear >= 2006]
    for a in os.environ.get("ARMS", "OLD,PD5,PD7").split(","):
        W[a] = world_sim(a)
    T = pd.DataFrame(sum((summarise(k, v) for k, v in W.items()), []))
    T.to_csv(os.path.join(ROOT, f"results/pd_restart/draft_entry{os.environ.get('TAG', '')}.csv"), index=False)
    pd.set_option("display.width", 250)
    pd.set_option("display.max_columns", 40)
    for b in ["1-5", "6-14", "15-30", "31-60"]:
        print("== band", b)
        print(T[T.band == b].set_index("world").drop(columns="band").T.round(3).to_string())
    print("== level cross-skill correlation among >= 500-min rookies")
    print(pd.DataFrame([level_corr(k, v) for k, v in W.items()]).round(3).to_string(index=False))
    print("== first round, by age at draft")
    A = pd.DataFrame(sum((by_age(k, v) for k, v in W.items()), []))
    A.to_csv(os.path.join(ROOT, f"results/pd_restart/draft_entry_age{os.environ.get('TAG', '')}.csv"), index=False)
    print(A.round(3).to_string(index=False))
    print("== age at draft distribution (share)")
    print(pd.DataFrame({k: v.age_draft.clip(18, 24).value_counts(normalize=True).sort_index() for k, v in W.items()}).round(3).to_string())


if __name__ == "__main__":
    main()
