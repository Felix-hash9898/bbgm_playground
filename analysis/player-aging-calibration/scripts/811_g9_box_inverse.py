"""Growth G9, study 811: what the NBA's box age curves ask of each skill's yearly mean change, through GameSim.

usage: 811_g9_box_inverse.py OUT_DIR BOX_GAPS_CSV PANEL...   (env G9_J_ARMS: arms whose growth draws identify J;
                                                               G9_TARGET_ARM: the arm whose gaps are inverted)
1. J: causal effect of +1 point of each rating's growth draw on the next season's change of each box channel
   (both seasons 500+ minutes per 82 games, ages 20-36), with age x arm fixed effects and the pre-growth ratings as
   controls (the draws are random given age and ratings; PX draws depend on ratings, hence the controls).
   Box channels are league-relative, as in study 810.
2. Inverse, per age band: the change of the 10 skills' yearly means dm (points per year) that closes the arm's
   box gap g = NBA - arm, min sum_c ((J_c . dm - g_c) / se_c)^2 + lam |dm|^2, with physical ratings fixed (their
   path is verified and kept). A common shift of all ages cannot be seen in league-relative curves, so the solution
   is reported as it comes and also centred (minute-weighted mean over bands 0): the shape is the NBA's message.
Writes OUT_DIR/jacobian.csv and OUT_DIR/inverse.csv; prints both.
"""
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

AB = ["hgt", "stre", "spd", "jmp", "endu", "ins", "dnk", "ft", "fg", "tp", "oiq", "diq", "drb", "pss", "reb"]
SK = ["ins", "dnk", "ft", "fg", "tp", "oiq", "diq", "drb", "pss", "reb"]
GR = AB[1:]
CH = ["ast36", "tov100", "drb36", "orb36", "stl36", "blk36", "pf36", "fts100", "tp_pct", "tpar", "ftr", "rim_share",
      "mid_share", "ts", "plays36"]
J_ARMS = os.environ.get("G9_J_ARMS", "PD9U,R8L,PX8d,PX8h,PX8k,PX8kY").split(",")
TARGET = os.environ.get("G9_TARGET_ARM", "PX8k")
BL = ["19-22", "23-25", "26-28", "29-31", "32-34", "35-38"]


def main(out_dir, gaps_csv, paths):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    cols = (["arm", "start", "seed", "pid", "season", "age", "mp82", "min", "pf", "prior_damage"] + [c for c in CH if c != "pf36"]
            + [f"d_{k}" for k in GR] + [f"pre_{k}" for k in AB])
    parts = []
    for p in paths:
        names = set(pq.read_schema(p).names)
        parts.append(pd.read_parquet(p, columns=[c for c in cols if c in names], filters=[("arm", "in", J_ARMS)]))
    s = pd.concat(parts, ignore_index=True).drop_duplicates(["arm", "start", "seed", "pid", "season"])
    s["pf36"] = 36 * s.pf / s["min"].where(s["min"] > 0)
    s["lg"] = s.arm + "_" + s.start.astype(str) + "_" + s.seed.astype(str) + "_" + s.season.astype(str)
    for c in CH:
        q = s[(s.mp82 >= 750) & s[c].notna()]
        m = q.groupby("lg").apply(lambda g: np.average(g[c], weights=g.mp82), include_groups=False)
        s[c] = s[c] - s.lg.map(m)
    key = ["arm", "start", "seed", "pid"]
    prev = s[key + ["season", "mp82"] + CH].assign(season=lambda x: x.season + 1)
    a = s.merge(prev, on=key + ["season"], suffixes=("", "_p"))
    a = a[(a.mp82 >= 500) & (a.mp82_p >= 500) & a.d_oiq.notna() & a.age.between(20, 36)
          & ((a.prior_damage == 0) | a.prior_damage.isna())]
    X = a[[f"d_{k}" for k in GR]].to_numpy(float)
    C = a[[f"pre_{k}" for k in AB]].to_numpy(float) / 10
    F = pd.get_dummies(a.age.astype(int).astype(str) + a.arm, drop_first=True).to_numpy(float)
    Xf = np.column_stack([X, C, F, np.ones(len(a))])
    P = np.linalg.pinv(Xf.T @ Xf)
    rows, ses = {}, {}
    for c in CH:
        y = (a[c] - a[c + "_p"]).to_numpy(float)
        ok = np.isfinite(y)
        Xo = Xf[ok]
        Po = np.linalg.pinv(Xo.T @ Xo)
        b = Po @ Xo.T @ y[ok]
        res = y[ok] - Xo @ b
        s2 = (res ** 2).sum() / (ok.sum() - Xo.shape[1])
        rows[c] = pd.Series(b[:len(GR)], index=GR)
        ses[c] = pd.Series(np.sqrt(np.diag(s2 * Po))[:len(GR)], index=GR)
    J, Jse = pd.DataFrame(rows), pd.DataFrame(ses)
    pd.concat({"J": J, "se": Jse}, axis=1).to_csv(out / "jacobian.csv")
    pd.set_option("display.width", 250)
    pd.set_option("display.max_columns", 40)
    print("n =", len(a), "arms", a.arm.value_counts().to_dict())
    print("\n== J: box change per +1 growth-draw point (league-relative)\n" + J.round(4).to_string())
    print("\n== |J / se|\n" + (J / Jse).abs().round(1).to_string())
    # inverse
    g = pd.read_csv(gaps_csv)
    g = g[g.arm == TARGET]
    lam = float(os.environ.get("G9_LAMBDA", "0.5"))
    res = []
    for b in BL:
        x = g[(g.band == b) & g.ch.isin(CH)].set_index("ch")
        if x.empty:
            continue
        chs = [c for c in CH if c in x.index]
        A = J.loc[SK, chs].T.to_numpy() / x.loc[chs, "se"].to_numpy()[:, None]
        y = ((x.loc[chs, "nba"] - x.loc[chs, "sim"]) / x.loc[chs, "se"]).to_numpy()
        dm = np.linalg.solve(A.T @ A + lam * np.eye(len(SK)), A.T @ y)
        fit = A @ dm
        res.append(dict(band=b, **{k: v for k, v in zip(SK, dm)}, rms_before=float(np.sqrt((y ** 2).mean())),
                        rms_after=float(np.sqrt(((y - fit) ** 2).mean())), n_band=int(x.n.iloc[0])))
    R = pd.DataFrame(res).set_index("band")
    w = R.n_band / R.n_band.sum()
    Rc = R[SK] - (R[SK].mul(w, axis=0)).sum()
    R.to_csv(out / "inverse.csv")
    Rc.to_csv(out / "inverse_centred.csv")
    print(f"\n== inverse for {TARGET}: skill mean change per year that closes the box gaps (lam {lam})\n" + R.round(2).to_string())
    print("\n== centred (minute-weighted over bands = 0)\n" + Rc.round(2).to_string())


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3:])
