"""PD study 24: draft-cohort development paths, real NBA (drafts 1985-2014) vs simulated arms (generated draftees).

Per drafted player: k = season - draft year - 1.  BPM z = league-season z among >= 500-min players (pooled sd per
world).  Outcomes:
  growth   BPM z change k1 -> k4 among players >= 500 min at both (survivors; same rule in every world)
  failure  first-rounders with < 500 min at k4 and k6 (out of the league or out of the rotation)
  breakout BPM z rises >= 1.0 from k1 to the best of k3..k5 (>= 500 min at k1 and at that season), share of k1 players
By overall pick band and by age at draft (19-20, 21, 22, 23+).
Output: results/pd_restart/draft_paths.csv
"""
import os
import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def band(rnd, pick):
    ov = np.where(rnd >= 1, (rnd - 1) * 30 + pick, 999)
    return pd.cut(ov, [0, 5, 14, 30, 60, 10_000], labels=["1-5", "6-14", "15-30", "31-60", "undr"])


def load():
    r = pd.read_parquet(os.path.join(ROOT, "data/nba_player_seasons.parquet"))
    r = r[r.season >= 1986].copy()
    r["key"] = r.slug
    r["dy"], r["dr"], r["dp"] = r.draftYear, r.draftRound.fillna(0), r.draftPick.fillna(0)
    r["dage"] = r.draftYear - r.bornYear
    W = {"real": r[r.draftYear.between(1985, 2014)]}
    s = pd.read_parquet(os.path.join(ROOT, "data/rd_perf_rdPDT.parquet"))
    for arm in ["OLD", "PD1", "PD1k0", "PD2", "PD3", "PD3m", "PD4", "PD5"]:
        x = s[(s.arm == arm) & (~s.real.astype(bool))].copy()
        x["key"] = x.league + "/" + x.pid.astype(str)
        x["dy"], x["dr"], x["dp"] = x.draft_year, x.draft_round.fillna(0), x.draft_pick.fillna(0)
        x["dage"] = x.age - (x.season - x.draft_year)
        last = x.groupby("league").season.transform("max")
        x = x[x.draft_year <= last - 8]
        W[arm] = x
    return W


def main():
    rows = []
    for w, d in load().items():
        reg = d["min"] >= 500
        lg = d.league if "league" in d else pd.Series("real", index=d.index)
        grp = [lg, d.season]
        mu = d[reg].groupby([lg[reg], d.season[reg]]).bpm.mean()
        d["bz"] = (d.bpm - pd.Series(list(zip(lg, d.season)), index=d.index).map(mu)) / d.loc[reg, "bpm"].std()
        d["k"] = d.season - d.dy - 1
        p = d.drop_duplicates("key")[["key", "dr", "dp", "dage"]].copy()
        p["band"] = band(p.dr.to_numpy(), p.dp.to_numpy())
        p["ageg"] = pd.cut(p.dage, [0, 20, 21, 22, 40], labels=["19-20", "21", "22", "23+"])
        piv_m = d.pivot_table(index="key", columns="k", values="min", aggfunc="sum")
        piv_b = d.pivot_table(index="key", columns="k", values="bz", aggfunc="first")
        def col(piv, k):
            return piv[k].reindex(p.key).to_numpy() if k in piv else np.full(len(p), np.nan)
        m1, m4, m6 = [np.nan_to_num(col(piv_m, k)) for k in (1, 4, 6)]
        b1, b4 = col(piv_b, 1), col(piv_b, 4)
        best = np.nanmax(np.column_stack([np.where(np.nan_to_num(col(piv_m, k)) >= 500, col(piv_b, k), np.nan) for k in (3, 4, 5)]), axis=1)
        p["growth"] = np.where((m1 >= 500) & (m4 >= 500), b4 - b1, np.nan)
        p["k1"] = m1 >= 500
        p["breakout"] = np.where(m1 >= 500, (best - b1) >= 1.0, np.nan)
        p["failure"] = np.where(p.dr == 1, (m4 < 500) & (m6 < 500), np.nan)
        for by in ["band", "ageg"]:
            for g, x in p.groupby(by, observed=True):
                rows.append({"world": w, "by": by, "group": g, "n": len(x), "growth_k1_k4": x.growth.mean(),
                             "growth_sd": x.growth.std(), "breakout_share": x.breakout.mean(),
                             "failure_1st_round": x.failure.mean(), "k1_rotation": x.k1.mean()})
    R = pd.DataFrame(rows)
    R.to_csv(os.path.join(ROOT, "results/pd_restart/draft_paths.csv"), index=False)
    pd.set_option("display.width", 220)
    for by in ["band", "ageg"]:
        print(R[R.by == by].pivot_table(index="group", columns="world", values=["growth_k1_k4", "growth_sd", "breakout_share", "failure_1st_round", "k1_rotation"]).round(3).to_string())


if __name__ == "__main__":
    main()
