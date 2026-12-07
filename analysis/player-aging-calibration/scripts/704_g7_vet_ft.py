"""Growth round 7, study 4: how fast do veterans lose free-throw touch? Two estimators, survivorship checked, real vs sims.

R6 (study 355) used consecutive-season pairs and found PD8 close to real; the independent audit used 2-season blocks
over a 5-season span and found PD9U falling 3-4x faster than real. Both are computed here on the same data:
  A. consecutive pairs: FT%_{t+1} - FT%_t, both seasons >= F attempts, league-season mean removed;
  B. blocks: (FT%_{t+3,t+4} - FT%_{t,t+1}) / 3 (about three growth years), both blocks >= 2F attempts;
  C. survivorship: estimator A split by how many more seasons the player stays (>= 3 vs fewer);
  D. retention of good shooters: among players at 29-31 with >= 200 FTA and FT% >= .80, the share still >= .80 and
     the mean change at age +4 (>= 100 FTA then), and the same for <.70 shooters.
Ages are the age of the later season (A) or of the first growth year (B).
Output: results/g7/vet_ft.csv
"""
import os
import importlib.util
import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("m701", os.path.join(ROOT, "scripts/701_g7_change_persistence.py"))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
BANDS = [("26-28", 26, 28), ("29-31", 29, 31), ("32-34", 32, 34), ("35+", 35, 45)]


def prep(d):
    d = d[(d.fta > 0)].copy()
    lg = d.groupby("era")[["ft", "fta"]].transform("sum")
    d["adj"] = d.ft / d.fta - lg.ft / lg.fta
    d["raw"] = d.ft / d.fta
    last = d.groupby("key").season.transform("max")
    d["left"] = last - d.season  # seasons remaining in the record after this one
    return d[["grp", "key", "season", "age", "ft", "fta", "adj", "raw", "left", "r_ft"] if "r_ft" in d else
             ["grp", "key", "season", "age", "ft", "fta", "adj", "raw", "left"]]


def shift(d, k, cols):
    w = d[["key", "season"] + cols].copy()
    w["season"] -= k
    return w.rename(columns={c: f"{c}{k}" for c in cols})


def main():
    real = m.real_panel()
    real = real[real.season.between(1990, 2025)]
    sim = m.sim_panel()
    out = []
    for src in (real, sim):
        d = prep(src)
        cols = ["ft", "fta", "adj", "raw"] + (["r_ft"] if "r_ft" in d else [])
        for grp, g in d.groupby("grp"):
            last_season = g.season.max()
            a = g.merge(shift(g, 1, cols), on=["key", "season"])
            for F in (100, 200):
                x = a[(a.fta >= F) & (a.fta1 >= F)]
                for name, lo, hi in BANDS:
                    y = x[(x.age + 1).between(lo, hi)]
                    ch = y.adj1 - y.adj
                    row = {"grp": grp, "est": f"A_pairs_{F}", "band": name, "n": len(y), "mean_pp": 100 * ch.mean(),
                           "se_pp": 100 * ch.std() / np.sqrt(max(len(y), 1))}
                    if "r_ft1" in y:
                        row["rating_mean"] = (y.r_ft1 - y.r_ft).mean()
                    out.append(row)
                    if F == 100:
                        early = y.season <= last_season - 4
                        for lab, mask in (("stays3+", y.left.ge(4) & early), ("exits<3", y.left.lt(3) & early)):
                            z = y[mask]
                            c2 = z.adj1 - z.adj
                            out.append({"grp": grp, "est": f"C_{lab}", "band": name, "n": len(z),
                                        "mean_pp": 100 * c2.mean(), "se_pp": 100 * c2.std() / np.sqrt(max(len(z), 1))})
            b = g
            for k in (1, 3, 4):
                b = b.merge(shift(g, k, cols), on=["key", "season"])
            for F in (100, 125):
                e_t, l_t = b.fta + b.fta1, b.fta3 + b.fta4
                x = b[(e_t >= 2 * F) & (l_t >= 2 * F)].copy()
                early = (x.ft + x.ft1) / (x.fta + x.fta1) - ((x.raw - x.adj) * x.fta + (x.raw1 - x.adj1) * x.fta1) / (x.fta + x.fta1)
                late = (x.ft3 + x.ft4) / (x.fta3 + x.fta4) - ((x.raw3 - x.adj3) * x.fta3 + (x.raw4 - x.adj4) * x.fta4) / (x.fta3 + x.fta4)
                x["ch"] = late - early
                for name, lo, hi in BANDS:
                    y = x[(x.age + 1).between(lo, hi)]
                    out.append({"grp": grp, "est": f"B_blocks_{2 * F}", "band": name, "n": len(y),
                                "mean_pp": 100 * y.ch.mean() / 3, "se_pp": 100 * y.ch.std() / 3 / np.sqrt(max(len(y), 1)),
                                "share_5pp_fall": (y.ch <= -.05).mean()})
            # D. retention of good and poor shooters over four years
            q = g.merge(shift(g, 4, cols), on=["key", "season"])
            base = q[q.age.between(29, 31) & q.fta.ge(200) & q.fta4.ge(100)]
            for lab, mask in ((">=.80", base.raw >= .80), ("<.70", base.raw < .70)):
                z = base[mask]
                out.append({"grp": grp, "est": f"D_retention{lab}", "band": "29-31 -> +4", "n": len(z),
                            "mean_pp": 100 * (z.adj4 - z.adj).mean(),
                            "share_still": ((z.raw4 >= .80) if lab == ">=.80" else (z.raw4 < .70)).mean()})
    T = pd.DataFrame(out)
    T.to_csv(os.path.join(ROOT, "results/g7/vet_ft" + os.environ.get("G7_SUFFIX", "_native" if os.environ.get("G7_NATIVE") else "") + ".csv"), index=False)
    pd.set_option("display.width", 250)
    pd.set_option("display.max_rows", 200)
    T["v"] = T.mean_pp.round(2).astype(str) + " (" + T.se_pp.round(2).astype(str) + ") n" + T.n.astype(str)
    print(T.pivot_table(index=["est", "band"], columns="grp", values="v", aggfunc="first").to_string())
    print(T[T.est.str.startswith("B_")].pivot_table(index=["est", "band"], columns="grp", values="share_5pp_fall").round(3).to_string())
    print(T[T.est.str.startswith("D_")][["grp", "est", "n", "mean_pp", "share_still"]].round(3).to_string(index=False))
    print(T[T.est.str.startswith("A_")].pivot_table(index=["est", "band"], columns="grp", values="rating_mean").round(2).to_string())


if __name__ == "__main__":
    main()
