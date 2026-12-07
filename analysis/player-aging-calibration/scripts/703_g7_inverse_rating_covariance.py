"""Growth round 7, study 3: which yearly rating-change covariance reproduces real permanent development in the box score?

1. GameSim response J (channel change per rating change): OLS of 3-year channel changes on the 15 rating changes over
   the same window, regulars (>= 1000 min scaled) at both ends, pooled over all sim arms (OLD, PD9U native; PD9, PD9U
   archive). All arms share GameSim; OLD's common shock and PD's independent moves give varied directions.
2. Sim permanent channel covariance per year C_sim (study 702 method), own-rating part J S J' with S = the yearly
   rating-change covariance measured in PD9U, and the rest C_other = C_sim - J S J' (teammates, roles, minutes).
3. Real permanent covariance C_real, rescaled to sim units by the ratio of cross-sectional sds (league-relative match).
4. For a candidate S', predicted C = J S' J' + C_other.  Compare sds and correlations with C_real.
Output: results/g7/inverse_J.csv, results/g7/inverse_fit.csv and printed comparisons. Candidate S' are built in
scripts/pd_g7.py (same module the offline experiments use), so the screening and the experiments share one definition.
"""
import os
import importlib.util
import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, "scripts", file))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


m1 = load("m701", "701_g7_change_persistence.py")
m2 = load("m702", "702_g7_skill_comovement.py")
CH = m2.CH
RK = ["hgt", "stre", "spd", "jmp", "endu", "ins", "dnk", "ft", "fg", "tp", "oiq", "diq", "drb", "pss", "reb"]
BANDS = [("<=27", 0, 27), ("28+", 28, 50)]


def with_ratings(src):
    w = m2.wide(src)
    r = src[src.mp82 >= m2.MINF][["key", "season"] + ["r_" + k for k in RK]]
    return w.merge(r, on=["key", "season"])


def three_year(w):
    b = w[["key", "season"] + CH + ["r_" + k for k in RK]].copy()
    b["season"] -= 3
    j = w.merge(b, on=["key", "season"], suffixes=("", "_h"))
    D = pd.DataFrame({c: j[c + "_h"] - j[c] for c in CH})
    for k in RK:
        D["d_" + k] = j[f"r_{k}_h"] - j["r_" + k]
    D["age"], D["grp"] = j.age.to_numpy() + 1, j.grp.to_numpy()
    return D


def jacobian(D):
    X = np.column_stack([np.ones(len(D))] + [D["d_" + k].to_numpy() for k in RK])
    rows = {}
    for c in CH:
        y = D[c].to_numpy()
        ok = np.isfinite(y) & np.isfinite(X).all(axis=1)
        beta = np.linalg.lstsq(X[ok], y[ok], rcond=None)[0]
        rows[c] = beta[1:]
    return pd.DataFrame(rows, index=RK).T  # channels x ratings


def yearly_rating_cov(sim_arm, lo, hi):
    s = m1.sim_panel()
    s = s[(s.arm == sim_arm) & s.source.eq("direct") & s.age.between(lo, hi)]
    d = s[["age"] + ["d_" + k for k in RK]].dropna()
    d[["d_" + k for k in RK]] = d.groupby("age")[["d_" + k for k in RK]].transform(lambda x: x - x.mean())
    return pd.DataFrame(np.cov(d[["d_" + k for k in RK]].to_numpy().T), index=RK, columns=RK)


def corr(C):
    s = np.sqrt(np.clip(np.diag(C), 1e-12, None))
    return C / np.outer(s, s)


def main():
    real = m1.real_panel()
    real = real[real.season >= 1997]
    sim, hist = m1.sim_panel(), m1.sim_panel("historical_player_years.parquet", "_h")
    D = pd.concat([three_year(with_ratings(sim)), three_year(with_ratings(hist))], ignore_index=True)
    J = jacobian(D)
    J.to_csv(os.path.join(ROOT, "results/g7/inverse_J.csv"))
    pd.set_option("display.width", 250)
    print("GameSim response J (3-year channel change per rating point), pooled sims")
    print(J.round(4).to_string())
    xs = {}
    for src in (real, sim):
        w = m2.wide(src)
        for grp, g in w.groupby("grp"):
            xs[grp] = g.groupby("era")[CH].std().mean()
    scale = xs["PD9U"] / xs["NBA"]
    out = []
    for band, lo, hi in BANDS:
        Creal = m2.perm_cov(m2.changes(m2.wide(real)).pipe(lambda x: x[x.age.between(lo, hi)]))
        Csim = m2.perm_cov(m2.changes(m2.wide(sim[sim.arm == "PD9U"])).pipe(lambda x: x[x.age.between(lo, hi)]))
        Ct = Creal * np.outer(scale, scale)
        S = yearly_rating_cov("PD9U", lo, hi)
        own = J.to_numpy() @ S.to_numpy() @ J.to_numpy().T
        other = Csim.to_numpy() - own
        np.save(os.path.join(ROOT, f"results/g7/inverse_other_{band.replace('<=', 'le').replace('+', 'p')}.npy"), other)
        np.save(os.path.join(ROOT, f"results/g7/inverse_target_{band.replace('<=', 'le').replace('+', 'p')}.npy"), Ct.to_numpy())
        print(f"\n[{band}] per-year permanent sd in sim units: target (real rescaled), PD9U total, PD9U own-rating part")
        t = pd.DataFrame({"target": np.sqrt(np.clip(np.diag(Ct.to_numpy()), 0, None)),
                          "PD9U": np.sqrt(np.clip(np.diag(Csim.to_numpy()), 0, None)),
                          "own": np.sqrt(np.clip(np.diag(own), 0, None)),
                          "other": np.sqrt(np.clip(np.diag(other), 0, None))}, index=CH)
        t["PD9U/target"] = t.PD9U / t.target
        t["own share"] = np.diag(own) / np.diag(Csim.to_numpy())
        print(t.round(3).to_string())
        out.append(t.assign(band=band))
        print("yearly rating-change sd in PD9U:", np.sqrt(np.diag(S)).round(2).tolist())
    pd.concat(out).to_csv(os.path.join(ROOT, "results/g7/inverse_fit.csv"))
    pd.to_pickle({"J": J, "scale": scale}, os.path.join(ROOT, "results/g7/inverse_J.pkl"))


if __name__ == "__main__":
    main()
