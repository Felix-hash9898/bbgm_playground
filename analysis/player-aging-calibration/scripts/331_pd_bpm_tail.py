"""PD study 31: is the long-run star decline a basketball problem or only an OVR-label problem?
Box-score talent dispersion per league-season, scale-free of OVR: among >= 1000-min players, sd of BPM, number of
players with BPM >= 4 / >= 6 per 30 teams, best BPM per team (mean), top-30 BPM mean.  Real NBA 1990+ seasons with
30-ish teams scaled to 30 teams; simulated leagues by year since start (OLD, PD1, PD3m).
Also rank mobility: corr(BPM z at 21-22, best BPM z at 26-28) and P(top decile at 26-28 | decile at 21-22).
Output: results/pd_restart/bpm_tail.csv, bpm_mobility.csv
"""
import os
import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ARMS = ["OLD", "PD5", "PD8", "PD8G1", "PD8G3", "PD8G4"]


def tail(g, nteams):
    q = g[g["min"] >= 1000]
    f = 30 / nteams
    return pd.Series({"bpm_sd": q.bpm.std(), "n_bpm4": (q.bpm >= 4).sum() * f, "n_bpm6": (q.bpm >= 6).sum() * f,
                      "top30_bpm": q.bpm.nlargest(int(round(nteams))).mean(), "p90_bpm": q.bpm.quantile(.9)})


def mobility(d, w):
    reg = d[d["min"] >= 500].copy()
    st = reg.groupby("season").bpm.agg(["mean", "std"])
    reg["z"] = (reg.bpm - reg.season.map(st["mean"])) / reg.season.map(st["std"])
    a = reg[reg.age.between(21, 22)].groupby("key").z.mean()
    b = reg[reg.age.between(26, 28)].groupby("key").z.max()
    j = pd.concat([a, b], axis=1, keys=["young", "peak"]).dropna()
    j["dy"] = pd.qcut(j.young.rank(method="first"), 10, labels=False)
    top = j.peak >= j.peak.quantile(.9)
    out = {"world": w, "n": len(j), "corr": j.young.corr(j.peak),
           "p_top_given_top_decile": top[j.dy == 9].mean(), "p_top_given_dec7_8": top[j.dy.isin([7, 8])].mean(),
           "p_top_given_below_median": top[j.dy <= 4].mean(), "share_top_from_below_dec8": (j.dy[top] <= 7).mean()}
    return out


def main():
    r = pd.read_parquet(os.path.join(ROOT, "data/nba_player_seasons.parquet"))
    r = r[r.season >= 1990]
    nt = r.groupby("season").last_team.nunique()
    rows = []
    for s, g in r.groupby("season"):
        n = nt[s] if nt is not None else 30
        rows.append({"world": "real", "k": s, **tail(g, n)})
    p = pd.read_parquet(os.path.join(ROOT, "data/rd_perf_rdPDO.parquet"))
    p = p[p.arm.isin(ARMS) & (p.start != 1998)].copy()
    p["bpm"] = p.obpm + p.dbpm
    p["k"] = p.season - p.start
    for (arm, lg, k), g in p.groupby(["arm", "league", "k"]):
        rows.append({"world": arm, "k": k, **tail(g, g.tid[g.tid >= 0].nunique())})
    T = pd.DataFrame(rows)
    T.to_csv(os.path.join(ROOT, "results/pd_restart/bpm_tail.csv"), index=False)
    pd.set_option("display.width", 200)
    print("real NBA by era (per 30 teams):")
    print(T[T.world == "real"].assign(era=lambda x: (x.k // 5) * 5).groupby("era")[["bpm_sd", "n_bpm4", "n_bpm6", "top30_bpm", "p90_bpm"]].mean().round(2).to_string())
    print("simulated by year since start:")
    s = T[T.world != "real"].copy()
    s["kb"] = pd.cut(s.k, [-1, 0, 3, 7, 11, 14, 17], labels=["0", "1-3", "4-7", "8-11", "12-14", "15-17"])
    print(s.pivot_table(index="kb", columns="world", values=["bpm_sd", "n_bpm4", "n_bpm6", "top30_bpm"]).round(2).to_string())
    r["key"] = r.slug
    M = [mobility(r[r.season >= 1985].copy(), "real")]
    for arm in ARMS:
        x = p[p.arm == arm].copy()
        x["key"] = x.league + "/" + x.pid.astype(str)
        x["season"] = x.season + x.league.map({l: i * 1000 for i, l in enumerate(sorted(x.league.unique()))})
        M.append(mobility(x, arm))
    M = pd.DataFrame(M)
    M.to_csv(os.path.join(ROOT, "results/pd_restart/bpm_mobility.csv"), index=False)
    print(M.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
