"""PD study 34: (A) does game experience drive skill learning?  (B) do veterans compensate physical decline with skill?
(C) do better players decline more slowly (Vaci et al. 2019)?

A  Real young (age <= 23 at t): FT% change t -> t+2 (clean, role-free skill) regressed on minutes at t, controlling for
   FT% at t-1 (instrument-free level control), age, draft pick band.  FT attempts >= 60 at t and t+2.
   Also 3P% (attempts >= 100).  A positive minutes coefficient = experience-driven learning.  Simulated worlds have no
   minutes channel in growth (null).
B  Veterans 30-36: lasting (slope in h) covariance between an athletic index (z stl36 + z blk36 + z ftr) and a skill
   index (z ft_pct + z ntov + z astpu) changes, real vs OLD / PD1 / PD3m.  Compensation = negative correlation (athletic
   down, skill up) beyond the simulated (GameSim-only) baseline.
C  Veterans: BPM z change from 29-30 to 32-33 by anchor BPM z quintile, survivors (>= 500 min) and presence rate,
   real vs simulated; and FT% change (clean) by FT level.
Output: results/pd_restart/experience_compensation.csv (B/C), printed tables.
"""
import os
import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def rates(d):
    d = d.copy()
    m = d["min"].clip(lower=1)
    d["ft_pct"] = np.where(d.fta >= 60, d.ft / d.fta.clip(lower=1), np.nan)
    d["tp_pct"] = np.where(d.tpa >= 100, d.tp / d.tpa.clip(lower=1), np.nan)
    d["ntov"] = -d.tov / (d.fga + .44 * d.fta + d.tov).clip(lower=1)
    use = (d.fga + .44 * d.fta + d.tov)
    d["astpu"] = d.ast / (use + d.ast).clip(lower=1)
    d["stl36"] = d.stl / m * 36
    d["blk36"] = d.blk / m * 36
    d["ftr"] = d.fta / d.fga.clip(lower=1)
    return d


def worlds():
    r = pd.read_parquet(os.path.join(ROOT, "data/nba_player_seasons.parquet"))
    r = rates(r[r.season >= 1985])
    r["key"], r["pick"] = r.slug, r.draftPick
    W = {"real": r}
    s = pd.read_parquet(os.path.join(ROOT, "data/rd_perf_rdPDU.parquet"))
    for arm in ["OLD", "PD1", "PD3m", "PD4"]:
        x = rates(s[s.arm == arm])
        x["bpm"] = x.obpm + x.dbpm
        x["key"] = x.league + "/" + x.pid.astype(str)
        x["season"] = x.season + x.league.map({l: i * 1000 for i, l in enumerate(sorted(x.league.unique()))})
        x["pick"] = np.where(x.draft_round == 1, x.draft_pick, np.where(x.draft_round == 2, 30 + x.draft_pick, 70))
        W[arm] = x
    return W


def part_a(W):
    print("== A. young skill change t->t+2 on minutes at t (per 1000 min), controlling level(t-1), age, pick band")
    for w, d in W.items():
        a = d.set_index(["key", "season"])
        for c in ["ft_pct", "tp_pct"]:
            f = a[[c]].copy(); f.index = pd.MultiIndex.from_arrays([f.index.get_level_values(0), f.index.get_level_values(1) - 2])
            p = a[[c]].copy(); p.index = pd.MultiIndex.from_arrays([p.index.get_level_values(0), p.index.get_level_values(1) + 1])
            j = a[[c, "min", "age", "pick"]].join(f, rsuffix="_f").join(p, rsuffix="_p").dropna()
            j = j[(j.age <= 23) & (j["min"] >= 200)]
            y = (j[c + "_f"] - j[c]).to_numpy()
            X = np.column_stack([np.ones(len(j)), j["min"] / 1000, j[c + "_p"], pd.get_dummies(j.age.clip(19, 23)).to_numpy(float)[:, 1:],
                                 pd.get_dummies(pd.cut(j.pick.fillna(70), [0, 5, 14, 30, 60, 99])).to_numpy(float)[:, 1:]])
            b, *_ = np.linalg.lstsq(X, y, rcond=None)
            res = y - X @ b
            cov = np.linalg.pinv(X.T @ X) * res.var()
            sd_y = np.nanstd(y)
            print(f"  {w:5s} {c}: n={len(j)}  minutes coef {b[1]:+.4f} ± {np.sqrt(cov[1, 1]):.4f} per 1000 min "
                  f"(= {b[1] / sd_y:+.3f} sd of the change)")


def lasting_cov(d, A, B, lo, hi):
    reg = d["min"] >= 800
    for c in set(A + B):
        mu = d[reg].groupby("season")[c].mean()
        d["z_" + c] = (d[c] - d.season.map(mu)) / d.loc[reg, c].std()
    x = d[reg].set_index(["key", "season"])
    x["ath"] = x[["z_" + c for c in A]].mean(1, skipna=False)
    x["skl"] = x[["z_" + c for c in B]].mean(1, skipna=True)
    x = x[["ath", "skl", "age"]]
    C = []
    for h in range(1, 6):
        y = x[["ath", "skl"]].copy()
        y.index = pd.MultiIndex.from_arrays([y.index.get_level_values(0), y.index.get_level_values(1) - h])
        j = x.join(y, rsuffix="_h", how="inner")
        j = j[j.age.between(lo, hi)]
        da, db = (j.ath_h - j.ath), (j.skl_h - j.skl)
        ok = da.notna() & db.notna()
        da, db = da[ok] - da[ok].mean(), db[ok] - db[ok].mean()
        C.append((np.mean(da * da), np.mean(db * db), np.mean(da * db), len(da)))
    C = np.array(C)
    hs = np.arange(1, 6)
    sa, sb, sab = (np.polyfit(hs, C[:, i], 1)[0] for i in range(3))
    return sab / np.sqrt(max(sa, 1e-9) * max(sb, 1e-9)), int(C[0, 3])


def part_b(W):
    rows = []
    rng = np.random.default_rng(5)
    print("== B. veterans 30-36: lasting corr of athletic-index change with skill-index change (negative = compensation)")
    for w, d in W.items():
        r, n = lasting_cov(d.copy(), ["stl36", "blk36", "ftr"], ["ft_pct", "ntov", "astpu"], 30, 36)
        keys = d.key.unique()
        bs = [lasting_cov(d[d.key.isin(rng.choice(keys, len(keys) // 2, replace=False))].copy(), ["stl36", "blk36", "ftr"],
                          ["ft_pct", "ntov", "astpu"], 30, 36)[0] for _ in range(20)]
        rows.append({"part": "B", "world": w, "value": r, "se": np.std(bs) / np.sqrt(2), "n": n})
        print(f"  {w:5s} r = {r:+.3f} ± {np.std(bs) / np.sqrt(2):.3f} (n pairs h=1: {n})")
    return rows


def part_c(W):
    rows = []
    print("== C. veterans: change 29-30 -> 32-33 by anchor quintile (survivors >= 500 min) and presence")
    for w, d in W.items():
        reg = d[d["min"] >= 500].copy()
        st = reg.groupby("season").bpm.agg(["mean", "std"])
        reg["z"] = (reg.bpm - reg.season.map(st["mean"])) / reg.season.map(st["std"])
        a = reg[reg.age.between(29, 30)].sort_values("season").drop_duplicates("key").set_index("key")
        b = reg[reg.age.between(32, 33)].groupby("key").z.mean()
        a = a[a.season <= (a.season.max() - 4 if w == "real" else a.season.max())]
        a["q"] = pd.qcut(a.z.rank(method="first"), 5, labels=False)
        a["dz"] = b.reindex(a.index) - a.z
        a["present"] = a.index.isin(b.index)
        g = a.groupby("q").agg(dz=("dz", "mean"), present=("present", "mean"), n=("z", "size"))
        print(f"  {w}: " + "  ".join(f"q{q}: dz {r.dz:+.2f} pres {r.present:.2f}" for q, r in g.iterrows()))
        for q, r in g.iterrows():
            rows.append({"part": "C", "world": w, "q": q, "dz": r.dz, "present": r.present, "n": r.n})
    return rows


if __name__ == "__main__":
    W = worlds()
    part_a(W)
    R = part_b(W) + part_c(W)
    pd.DataFrame(R).to_csv(os.path.join(ROOT, "results/pd_restart/experience_compensation.csv"), index=False)
