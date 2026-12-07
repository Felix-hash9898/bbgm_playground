"""Growth round 7, study 13: permanent development dispersion in league-relative units, every native arm vs NBA (B1).

Reads results/g7/change_persistence[_native].csv from study 701 (run with G7_NATIVE=1 for the R7 arms).
  perm_var  = least-squares slope of Var_true(h) = h * VR_h * Var_true(1) over h = 1..4  (random walk part)
  xsd       = mean over league-seasons of the within-season sd among regulars (study 701 values(), >= 1000 minutes
              scaled), NBA restricted to 2001-2025
  z ratio   = (perm_sd_arm / perm_sd_NBA) / (xsd_arm / xsd_NBA)
Acceptance B1: z ratio within .85-1.15 for bpm, plays36 (usage), ast36, tov36, ft_pct, tpar by age band.
Output: results/g7/permanent_z[_native].csv
"""
import os
import importlib.util

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("m701", os.path.join(ROOT, "scripts/701_g7_change_persistence.py"))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
SUF = os.environ.get("G7_SUFFIX", "_native" if os.environ.get("G7_NATIVE") else "")
CHANNELS = ["bpm", "plays36", "ast36", "tov36", "ft_pct", "tpar", "drb36", "orb36", "blk36", "stl36", "rim_share",
            "mid_share", "ftr", "tp_pct"]


def perm(r):
    V = r.var_true
    pts = [(1, V)] + [(h, h * r[f"VR{h}"] * V) for h in (2, 3, 4) if pd.notna(r.get(f"VR{h}"))]
    if len(pts) < 3:
        return np.nan
    x, y = np.array(pts).T
    return np.polyfit(x, y, 1)[0]


def main():
    T = pd.read_csv(os.path.join(ROOT, f"results/g7/change_persistence{SUF}.csv"))
    b = T[~T.channel.str.startswith("rating_")].copy()
    b["perm_sd"] = np.sqrt(b.apply(perm, axis=1).clip(lower=0))
    real, sim = m.real_panel(), m.sim_panel()
    hist = m.sim_panel("historical_player_years.parquet", "_h")  # archived PD9 / PD9U pairs (study 701 includes them)
    real = real[real.season >= 2001]
    rows = []
    for name in CHANNELS:
        for src in (real, sim, hist):
            v = m.values(src, name)
            if v is None:
                continue
            v = v.merge(src[["key", "season", "era"]], on=["key", "season"])
            for g, s in v.groupby(["grp", "era"]).p.std().groupby("grp").mean().items():
                rows.append({"channel": name, "grp": g, "xsd": s})
    X = pd.DataFrame(rows).pivot_table(index="channel", columns="grp", values="xsd")
    q = b[b.channel.isin(CHANNELS)].pivot_table(index=["channel", "band"], columns="grp", values="perm_sd")
    out = []
    for g in [c for c in q.columns if c != "NBA" and c in X]:
        raw = q[g] / q.NBA
        scale = (X[g] / X.NBA).reindex(q.index.get_level_values(0)).to_numpy()
        for (ch, band), r, z in zip(q.index, raw, raw / scale):
            out.append({"grp": g, "channel": ch, "band": band, "raw_ratio": r, "z_ratio": z,
                        "xsd_ratio": float((X[g] / X.NBA)[ch])})
    O = pd.DataFrame(out)
    O.to_csv(os.path.join(ROOT, f"results/g7/permanent_z{SUF}.csv"), index=False)
    pd.set_option("display.width", 250)
    pd.set_option("display.max_rows", 200)
    print("cross-sectional sd among regulars, arm / NBA:")
    print(X.div(X.NBA, axis=0).round(3).to_string())
    print("\npermanent sd in league-relative units, arm / NBA (B1 window .85-1.15):")
    print(O.pivot_table(index=["channel", "band"], columns="grp", values="z_ratio").round(2).to_string())


if __name__ == "__main__":
    main()
