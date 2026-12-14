"""
Export clean frozen archive CSV/JSON artifacts for V3_gold2_sigW into:
  analysis/player-aging-calibration/results/px9r_candidates/frozen_v3_gold2_sigW/
Directly computed from all 130 local full-engine 20-season .json.gz archives.
"""
import glob
import gzip
import json
import os
import sys
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import eval_batch4_full as eb4
import eval_batch6_complete as eb6

OUT_DIR = "/tmp/bbgm-px9r-cand-20261213/analysis/player-aging-calibration/results/px9r_candidates/frozen_v3_gold2_sigW"


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    df, tdf, nba = eb4.load_all_with_r15()
    df = df.sort_values(["arm", "cell", "pid", "season"]).reset_index(drop=True)
    g = df.groupby(["arm", "cell", "pid"])
    df["s1"] = g["season"].shift(-1) == df["season"] + 1
    df["ovr1"] = np.where(df["s1"], g["ovr"].shift(-1), np.nan)
    df["d1"] = df["ovr1"] - df["ovr"]
    for k in range(1, 5):
        df[f"o{k}"] = np.where(g["season"].shift(-k) == df["season"] + k, g["ovr"].shift(-k), np.nan)
    df["min4"] = df[["o1", "o2", "o3", "o4"]].min(axis=1)

    # 1. Inventory of ALL 130 local .json.gz archives across batches
    inv = []
    for ddir in eb4.ALL_DIRS:
        bname = os.path.basename(ddir)
        for p in sorted(glob.glob(f"{ddir}/*/full__*.json.gz")):
            bn = os.path.basename(p)
            with gzip.open(p, "rt") as fh:
                d = json.load(fh)
            inv.append({
                "batch": bname, "file": bn, "arm": d["arm"], "mode": d["mode"],
                "start": d["start"], "seed": d["seed"], "years": d["years"],
                "n_players": len(d["players"]),
            })
    inv_df = pd.DataFrame(inv).sort_values(["batch", "arm", "mode", "start", "seed"])
    inv_df.to_csv(f"{OUT_DIR}/experiment_archive_inventory.csv", index=False)

    # 2. Full OVR Tier Stats (separated by save class & 5-cell combined, yr 5-19)
    bins = [-1, 34, 39, 44, 49, 54, 59, 64, 69, 74, 79, 100]
    labels = ["<35", "35-39", "40-44", "45-49", "50-54", "55-59", "60-64", "65-69", "70-74", "75-79", "80+"]
    cells5 = {("real", 2026, 202637, 20), ("real", 2026, 202691, 20), ("random", 2026, 37, 20), ("random", 2026, 91, 20), ("real", 2011, 201137, 20)}
    arms4 = ["PX9r_MAIN", "V3_gold2", "V3_gold2_sig20", "V3_gold2_sigW"]
    s5 = eb4.filter_cells(df, cells5)
    s5 = s5[(s5["sim_yr"] >= 5) & s5["arm"].isin(arms4)].copy()
    s5["fob"] = pd.cut(s5["ovr"], bins=bins, labels=labels)

    tier_frames = []
    for stype, mask in [
        ("real_2026_2cells", s5["cell"].isin(["real_2026_202637", "real_2026_202691"])),
        ("random_2026_2cells", s5["cell"].isin(["random_2026_37", "random_2026_91"])),
        ("real_2011_1cell", s5["cell"] == "real_2011_201137"),
        ("combined_5cells", pd.Series(True, index=s5.index)),
    ]:
        sub = s5[mask]
        nls = sub.groupby("arm").apply(lambda x: x.groupby(["cell", "season"]).ngroups, include_groups=False)
        piv = sub.groupby(["arm", "fob"], observed=True).size().unstack("fob", fill_value=0).div(nls, axis=0).reindex(arms4)
        piv["<40"] = piv["<35"] + piv["35-39"]
        piv["40-49"] = piv["40-44"] + piv["45-49"]
        piv["50-59"] = piv["50-54"] + piv["55-59"]
        piv["60-69"] = piv["60-64"] + piv["65-69"]
        piv["60+"] = piv["60-69"] + piv["70-74"] + piv["75-79"] + piv["80+"]
        piv["70+"] = piv["70-74"] + piv["75-79"] + piv["80+"]
        piv["Total"] = piv[labels].sum(axis=1)
        piv = piv.reset_index()
        piv.insert(0, "save_group", stype)
        tier_frames.append(piv.round(2))
    # Also include OLD_MAIN & Gold2_NoRel58 on Ablation 3-cell
    arms_ab3 = ["PX9r_MAIN", "OLD_MAIN", "Gold2_NoRel58", "V3_gold2", "V3_gold2_sig20", "V3_gold2_sigW"]
    sab3 = eb4.filter_cells(df, eb6.CELLS_ABL3)
    sab3 = sab3[(sab3["sim_yr"] >= 5) & sab3["arm"].isin(arms_ab3)].copy()
    sab3["fob"] = pd.cut(sab3["ovr"], bins=bins, labels=labels)
    nls_ab = sab3.groupby("arm").apply(lambda x: x.groupby(["cell", "season"]).ngroups, include_groups=False)
    piv_ab = sab3.groupby(["arm", "fob"], observed=True).size().unstack("fob", fill_value=0).div(nls_ab, axis=0).reindex(arms_ab3)
    piv_ab["<40"] = piv_ab["<35"] + piv_ab["35-39"]
    piv_ab["40-49"] = piv_ab["40-44"] + piv_ab["45-49"]
    piv_ab["50-59"] = piv_ab["50-54"] + piv_ab["55-59"]
    piv_ab["60-69"] = piv_ab["60-64"] + piv_ab["65-69"]
    piv_ab["60+"] = piv_ab["60-69"] + piv_ab["70-74"] + piv_ab["75-79"] + piv_ab["80+"]
    piv_ab["70+"] = piv_ab["70-74"] + piv_ab["75-79"] + piv_ab["80+"]
    piv_ab["Total"] = piv_ab[labels].sum(axis=1)
    piv_ab = piv_ab.reset_index()
    piv_ab.insert(0, "save_group", "ablation_3cells")
    tier_frames.append(piv_ab.round(2))
    pd.concat(tier_frames, ignore_index=True).to_csv(f"{OUT_DIR}/full_ovr_tier_stats.csv", index=False)

    # 3. Per-archive results across ALL 8 cells x tested arms
    cells_all = [
        ("real", 2026, 202637, 20), ("real", 2026, 202659, 20), ("real", 2026, 202673, 20), ("real", 2026, 202691, 20),
        ("random", 2026, 37, 20), ("random", 2026, 59, 20), ("random", 2026, 91, 20), ("real", 2011, 201137, 20),
    ]
    arms_show = ["PX9r_MAIN", "OLD_MAIN", "AB_S3v2", "V3_physA2", "V3_clean2", "V3_gold1", "V3_gold2", "Gold2_NoRelRaw", "Gold2_NoRel58", "V3_gold2_sig20", "V3_gold2_sigW"]
    pa_rows = []
    for mode, st, sd, yr in cells_all:
        cell = f"{mode}_{st}_{sd}"
        for arm in arms_show:
            xa = df[(df["cell"] == cell) & (df["arm"] == arm)]
            if len(xa) == 0:
                continue
            x5 = xa[xa["sim_yr"] >= 5]
            n = x5["season"].nunique()
            rot = x5[(x5["mpg"] >= 15) & (x5["gp"] >= 30)]
            y15 = x5[x5["sim_yr"] >= 15]
            n15 = y15["season"].nunique()
            tx = tdf[(tdf["cell"] == cell) & (tdf["arm"] == arm) & (tdf["sim_yr"] >= 5)]
            b63 = xa[(xa["sim_yr"] >= 1) & xa["age"].between(25, 27) & (xa["ovr"] >= 63)].dropna(subset=["min4"])
            co = xa[(xa["draftYear"] >= xa["start"] + 1) & (xa["draftYear"] <= xa["start"] + 8)]
            n50c = co.groupby("pid")["ovr"].apply(lambda s: s.between(50, 59).sum())
            n50c = n50c[n50c >= 1]
            m25 = xa[xa["sim_yr"].between(5, 18) & xa["age"].between(25, 29) & xa["ovr"].between(50, 59) & xa["s1"]]
            pa_rows.append({
                "cell": cell, "mode": mode, "start": st, "seed": sd, "arm": arm,
                "n_lt40": round((x5["ovr"] < 40).sum() / n, 1),
                "n_40_49": round(x5["ovr"].between(40, 49).sum() / n, 1),
                "n_50_59": round(x5["ovr"].between(50, 59).sum() / n, 1),
                "n_60p": round((x5["ovr"] >= 60).sum() / n, 1),
                "n_70p": round((x5["ovr"] >= 70).sum() / n, 1),
                "yr15_19_60p": round((y15["ovr"] >= 60).sum() / n15, 1) if n15 else np.nan,
                "rot_38p": round((rot["age"] >= 38).sum() / n, 2),
                "rot_40p": round((rot["age"] >= 40).sum() / n, 2),
                "st63_60": round(float((b63["min4"] >= 60).mean()), 3) if len(b63) else np.nan,
                "st25": round(float(m25["ovr1"].between(50, 59).mean()), 3) if len(m25) else np.nan,
                "ge8y_50": round(float((n50c >= 8).mean()), 3) if len(n50c) else np.nan,
                "wp_sd": round(float(tx.groupby("season")["wpct"].std().mean()), 3) if len(tx) else np.nan,
            })
    pd.DataFrame(pa_rows).to_csv(f"{OUT_DIR}/per_archive_results.csv", index=False)

    # 4. Exact V3_gold2_sigW frozen config JSON matching patch_cand.mjs Batch 6 verbatim
    sigw_cfg = {
        "name": "V3_gold2_sigW",
        "baseline": "PX9r_MAIN (growth-g9-final-20261210)",
        "batch_validated": "Batch 6 (run 49177078148, 2026-12-13)",
        "params": {
            "yPhysBoost": {"endu": 0.16, "stre": 0.04},
            "yPhysWeights": [0, 0.0, 0.35, 0.85, 1.0, 0.5, 0],
            "yEtaBoost": 0.09,
            "yEtaWeights": [0, 0.2, 0.85, 1.0, 0.5, 0],
            "yIqBoost": 0.22,
            "yIqWeights": [0, 0.2, 0.85, 1.0, 0.4, 0],
            "ySigMult": 1.38,
            "ySigWeights": [0, 0.35, 1.0, 0.9, 0.4, 0],
            "rectScaleFrac": 0.96,
            "iqHi": 1.75,
            "yLcapStart": 24,
            "yLcapMult": 1.22,
            "ovrRelief": 0.85,
            "reliefFloor": True,
            "sigCenter": 58.0,
            "sigScale": 2.2,
            "mStart": 25,
            "mPhysStart": 29,
            "mPhysRel": True,
            "mPhysRelFloor": 0.35,
            "mTauRel": True,
            "mTauRelFloor": 0.15,
            "mTpExempt": True,
            "mRhoFloor": 0.36,
            "mIqRhoFloor": 0.09,
            "mRhoShift": {"ins": 0.72, "dnk": 0.76, "ft": 0.56, "fg": 0.64, "tp": 0.12, "oiq": 0.26, "diq": 0.36, "drb": 0.74, "pss": 0.72, "reb": 0.64},
            "mTauMult": 2.05,
            "mPhysShift": {"stre": -0.15, "spd": -0.34, "jmp": -0.34, "endu": -0.24},
            "mPhysSdMult": 1.32,
            "bStart": 31,
            "tpExempt": True,
            "bRamp": 2,
            "bRhoFloor": {"ins": 0.12, "dnk": 0.24, "ft": 0.16, "fg": 0.22, "tp": 0.02, "oiq": 0.02, "diq": 0.1, "drb": 0.14, "pss": 0.12, "reb": 0.1},
            "bRhoShift": {"ins": 0.06, "dnk": 0.12, "ft": 0.08, "fg": 0.1, "tp": 0.02, "oiq": 0.02, "diq": 0.06, "drb": 0.07, "pss": 0.05, "reb": 0.05},
            "bPhysShift": {"stre": -0.28, "spd": -0.74, "jmp": -0.74, "endu": -0.58},
            "bPhysRamp": {"stre": 0.08, "spd": 0.2, "jmp": 0.2, "endu": 0.16},
            "bRampCap": 6,
            "bPhysCorr": 0.78,
            "bPhysSdMult": 1.38,
            "bPhysDCorr": 0.56,
            "bPhysLink": {"ins": 0.1, "dnk": 0.36, "ft": 0.0, "fg": 0.06, "tp": 0, "oiq": 0.0, "diq": 0.14, "drb": 0.1, "pss": 0.06, "reb": 0.06},
            "bTauMult": 1.25,
            "aPhysSlope": {"stre": 1.05, "spd": 2.35, "jmp": 2.25, "endu": 1.95},
            "aPhysCap": 10,
            "aPhysSdMult": 1.35,
            "aRhoFloor38": 0.22,
            "aRhoSlope": {"ins": 0.24, "dnk": 0.45, "ft": 0.16, "fg": 0.22, "tp": 0.12, "oiq": 0.14, "diq": 0.22, "drb": 0.22, "pss": 0.14, "reb": 0.18},
            "aRhoCap": 8,
            "aTauMult38": 1.22,
            "aLearn38Mult": 0.48,
        },
    }
    with open(f"{OUT_DIR}/v3_gold2_sigW_config.json", "w") as fh:
        json.dump(sigw_cfg, fh, indent=2)

    print("Exported frozen CSV/JSON artifacts:", sorted(os.listdir(OUT_DIR)))
    print("Total inventory archives:", len(inv_df))


if __name__ == "__main__":
    main()
