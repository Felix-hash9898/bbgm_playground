"""PD study 27: lasting-variance increments (study 317 part B, same definitions) for PD1 / PD2 / PD3 vs real.
Out-of-sample check of PD2's common shock and PD3's young jmp/reb sd: does lasting box variance move toward real?
Output: results/pd_restart/horizon_var_PDU.csv (horizon_var.csv from study 317 is left untouched)."""
import importlib.util, os
import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
s = importlib.util.spec_from_file_location("k", os.path.join(ROOT, "scripts/317_pd_kappa_iv.py"))
K = importlib.util.module_from_spec(s); s.loader.exec_module(K)
VARS = ["bpm", "ovr", "blk36", "trb36", "stl36", "ast36", "ft_pct", "pts36", "use36", "ts"]


def main():
    real = K.worlds()["real"]
    W = {"real": real}
    p = pd.read_parquet(os.path.join(ROOT, "data/rd_perf_rdPDU.parquet"))
    for arm in ["PD1", "PD2", "PD3", "PD3m", "PD4"]:
        x = K.A.add_rates(p[p.arm == arm])
        x["key"] = x.league + "/" + x.pid.astype(str)
        x["season"] = x.season + x.league.map({l: i * 1000 for i, l in enumerate(sorted(x.league.unique()))})
        W[arm] = x
    rows = []
    for w, d in W.items():
        cols = [c for c in VARS if c in d]
        d = K.standardise(d, cols)
        zc = [f"z_{c}" for c in cols]
        for h in range(1, 6):
            T = K.lagged(d, zc, h).reset_index()
            for lo, hi, lab in K.BANDS:
                t = T[T.age.between(lo, hi)]
                for c in zc:
                    dd = (t[f"{c}_{h}"] - t[c]).dropna()
                    dd = dd - dd.groupby(t.loc[dd.index, "age"]).transform("mean")
                    rows.append({"world": w, "band": lab, "var": c[2:], "h": h, "v": dd.var(), "n": len(dd)})
    H = pd.DataFrame(rows)
    H.to_csv(os.path.join(ROOT, "results/pd_restart/horizon_var_PDU.csv"), index=False)
    v1 = H[H.h == 1].set_index(["world", "band", "var"]).v
    H["inc"] = (H.v - v1.reindex(pd.MultiIndex.from_frame(H[["world", "band", "var"]])).to_numpy()) / (H.h - 1).replace(0, np.nan)
    x = H[H.h >= 2].groupby(["var", "band", "world"]).inc.mean().unstack("world")[["real", "PD1", "PD2", "PD3", "PD3m", "PD4"]]
    pd.set_option("display.width", 200)
    print("lasting variance per extra year, mean over h = 2..5 (z units^2)")
    print(x.round(3).to_string())


if __name__ == "__main__":
    main()
