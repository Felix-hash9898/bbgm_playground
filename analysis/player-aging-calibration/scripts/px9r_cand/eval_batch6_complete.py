"""
Comprehensive Batch 6 Evaluation:
1) Controlled ovrRelief Ablations (Gold2 vs NoRelRaw vs NoRel58 vs Sig20 vs SigW vs PX9r vs OLD).
2) Boundary Audit (50..66 integer OVR stratification, 6061/5859 ratio, superstar 65+ stability, late bloomers).
3) Unseen Holdout Seeds (real_2026_202691 & random_2026_91) explicitly separated (real vs generated).
4) Per-archive consistency across ALL 8 paired cells + rich full-career inspections on holdouts.
"""
import os
import sys
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import audit_comprehensive as ac
import eval_batch4_full as eb4
import unified_all_arms_audit as ua


CELLS_ABL3 = {("real", 2026, 202637, 20), ("random", 2026, 37, 20), ("real", 2011, 201137, 20)}
CELLS_NOREL2 = {("real", 2026, 202637, 20), ("random", 2026, 37, 20)}
CELLS_HOLD2 = {("real", 2026, 202691, 20), ("random", 2026, 91, 20)}
CELLS_5_ALL = CELLS_ABL3 | CELLS_HOLD2


def audit_ovr_boundary_and_bloom(df, cells, arms, label):
    sub = eb4.filter_cells(df, cells)
    sub = sub[sub["arm"].isin(arms)].sort_values(["arm", "cell", "pid", "season"]).reset_index(drop=True)
    g = sub.groupby(["arm", "cell", "pid"])
    sub["s1"] = g["season"].shift(-1) == sub["season"] + 1
    sub["ovr1"] = np.where(sub["s1"], g["ovr"].shift(-1), np.nan)
    sub["d1"] = sub["ovr1"] - sub["ovr"]
    for k in range(1, 5):
        sub[f"o{k}"] = np.where(g["season"].shift(-k) == sub["season"] + k, g["ovr"].shift(-k), np.nan)
    sub["min4"] = sub[["o1", "o2", "o3", "o4"]].min(axis=1)
    sub["fut_max"] = sub.iloc[::-1].groupby(["arm", "cell", "pid"])["ovr"].cummax().iloc[::-1]

    print(f"\n=== BOUNDARY (50..65), LATE BLOOMERS & STAR STABILITY [{label}] ===")
    m = sub[sub["sim_yr"].between(5, 18) & sub["age"].between(25, 30) & sub["ovr"].between(53, 65)].copy()
    nls = m.groupby("arm").apply(lambda x: x.groupby(["cell", "season"]).ngroups, include_groups=False)
    cnt = m.groupby(["arm", "ovr"]).size().unstack("ovr", fill_value=0).div(nls, axis=0).reindex(arms)
    ms1 = m[m["s1"]]
    d1m = ms1.groupby(["arm", "ovr"])["d1"].mean().unstack("ovr").reindex(arms)
    print("-- Exact OVR Count / ls (53..65, age 25-30) --")
    print(cnt.round(1).to_string())
    print("-- Mean 1-yr d1 by exact preOvr (53..65, age 25-30) --")
    print(d1m.round(2).to_string())

    rows = []
    for arm in arms:
        xa = sub[sub["arm"] == arm]
        # 6061 / 5859 count ratio in 25-30
        c5859 = cnt.loc[arm, 58] + cnt.loc[arm, 59] if arm in cnt.index else np.nan
        c6061 = cnt.loc[arm, 60] + cnt.loc[arm, 61] if arm in cnt.index else np.nan
        # Star stability: 25-27 >=63 staying >=60, >=65 staying >=62
        b63 = xa[(xa["sim_yr"] >= 1) & xa["age"].between(25, 27) & (xa["ovr"] >= 63)].dropna(subset=["min4"])
        b65 = xa[(xa["sim_yr"] >= 1) & xa["age"].between(25, 27) & (xa["ovr"] >= 65)].dropna(subset=["min4"])
        # Late bloomers: age 25 ovr 50..57
        lb = xa[xa["sim_yr"].between(1, 14) & (xa["age"] == 25) & xa["ovr"].between(50, 57)]
        # 50-59 lifers (yr 1-8 cohorts)
        co = xa[(xa["draftYear"] >= xa["start"] + 1) & (xa["draftYear"] <= xa["start"] + 8)]
        n50c = co.groupby(["cell", "pid"])["ovr"].apply(lambda s: s.between(50, 59).sum())
        n50c = n50c[n50c >= 1]
        # 25-29 mobility
        m25 = xa[xa["sim_yr"].between(5, 18) & xa["age"].between(25, 29) & xa["ovr"].between(50, 59) & xa["s1"]]
        rows.append({
            "arm": arm,
            "6061/5859": round(float(c6061 / c5859), 3) if c5859 > 0 else np.nan,
            "st63_60": round(float((b63["min4"] >= 60).mean()), 3) if len(b63) else np.nan,
            "n63": len(b63),
            "st65_62": round(float((b65["min4"] >= 62).mean()), 3) if len(b65) else np.nan,
            "n65": len(b65),
            "lb_60": round(float((lb["fut_max"] >= 60).mean()), 3) if len(lb) else np.nan,
            "lb_62": round(float((lb["fut_max"] >= 62).mean()), 3) if len(lb) else np.nan,
            "lb_65": round(float((lb["fut_max"] >= 65).mean()), 3) if len(lb) else np.nan,
            "st25": round(float(m25["ovr1"].between(50, 59).mean()), 3),
            "up60_25": round(float((m25["ovr1"] >= 60).mean()), 3),
            "dn49_25": round(float((m25["ovr1"] <= 49).mean()), 3),
            "ge8y_50": round(float((n50c >= 8).mean()), 3) if len(n50c) else np.nan,
        })
    print(pd.DataFrame(rows).to_string(index=False))


def audit_per_cell_and_careers(df, tdf, nba):
    print("\n=== ALL-8-CELL PER-ARCHIVE CONSISTENCY (yr 5-19, per ls) ===")
    cells_all = [
        ("real", 2026, 202637, 20), ("real", 2026, 202659, 20), ("real", 2026, 202673, 20), ("real", 2026, 202691, 20),
        ("random", 2026, 37, 20), ("random", 2026, 59, 20), ("random", 2026, 91, 20), ("real", 2011, 201137, 20),
    ]
    arms_show = ["PX9r_MAIN", "OLD_MAIN", "V3_gold2", "Gold2_NoRelRaw", "Gold2_NoRel58", "V3_gold2_sig20", "V3_gold2_sigW"]
    rows = []
    for mode, st, sd, yr in cells_all:
        cell = f"{mode}_{st}_{sd}"
        for arm in arms_show:
            x = df[(df["cell"] == cell) & (df["arm"] == arm) & (df["sim_yr"] >= 5)]
            if len(x) == 0:
                continue
            n = x["season"].nunique()
            rot = x[(x["mpg"] >= 15) & (x["gp"] >= 30)]
            tx = tdf[(tdf["cell"] == cell) & (tdf["arm"] == arm) & (tdf["sim_yr"] >= 5)]
            rows.append({
                "cell": cell, "arm": arm,
                "n40_49": round((x["ovr"].between(40, 49)).sum() / n, 1),
                "n50_59": round((x["ovr"].between(50, 59)).sum() / n, 1),
                "n60p": round((x["ovr"] >= 60).sum() / n, 1),
                "n70p": round((x["ovr"] >= 70).sum() / n, 1),
                "rot38": round((rot["age"] >= 38).sum() / n, 2),
                "rot40": round((rot["age"] >= 40).sum() / n, 2),
                "wp_sd": round(float(tx.groupby("season")["wpct"].std().mean()), 3) if len(tx) else np.nan,
            })
    print(pd.DataFrame(rows).to_string(index=False))

    # Holdout Micro Careers on unseen real_2026_202691 & random_2026_91
    print("\n=== HOLDOUT FULL CAREERS (real_2026_202691 & random_2026_91) ===")
    for cell in ["real_2026_202691", "random_2026_91"]:
        sub = df[(df["cell"] == cell) & df["arm"].isin(["PX9r_MAIN", "V3_gold2", "V3_gold2_sig20", "V3_gold2_sigW"])].copy()
        # Pick 1 borderline 56-60 age 24-26 player in PX9r sim_yr=1..3, and 1 62-67 star age 26-29, and 1 1st-rd draftee yr 1..4
        s_init = sub[(sub["arm"] == "PX9r_MAIN") & (sub["sim_yr"] == 0)]
        p_border = int(s_init[s_init["age"].between(24, 26) & s_init["ovr"].between(56, 59)].sort_values("ovr", ascending=False).iloc[0]["pid"])
        p_star = int(s_init[s_init["age"].between(26, 28) & s_init["ovr"].between(63, 70)].sort_values("ovr", ascending=False).iloc[0]["pid"])
        d_cands = sub[(sub["arm"] == "V3_gold2_sig20") & sub["draftYear"].between(2027, 2029) & sub["draftPick"].between(1, 14)]
        p_draft = int(d_cands.groupby("pid")["ovr"].max().idxmax())
        for tag, pid in [("Borderline_56_59", p_border), ("PrimeStar_63p", p_star), ("HoldoutDraftee", p_draft)]:
            print(f"\n  [{cell} | {tag} pid={pid}]")
            for arm in ["PX9r_MAIN", "V3_gold2", "V3_gold2_sig20", "V3_gold2_sigW"]:
                tr = sub[(sub["arm"] == arm) & (sub["pid"] == pid)].sort_values("age")
                if len(tr) == 0:
                    continue
                pts = [f"{int(r['age'])}:{int(r['ovr'])}({r['mpg']:.0f}m,b{r['bpm']:+.0f})" if pd.notna(r["bpm"]) else f"{int(r['age'])}:{int(r['ovr'])}(0m)"
                       for _, r in tr.iterrows() if int(r["sim_yr"]) % 2 == 0 or int(r["age"]) >= 36]
                print(f"    {arm:14s}: " + " -> ".join(pts))


def main():
    df, tdf, nba = eb4.load_all_with_r15()
    # 1. Ablation Pool (3 cells incl real_2026_37, rand_2026_37, real_2011_37)
    arms_abl3 = ["PX9r_MAIN", "OLD_MAIN", "V3_gold2", "Gold2_NoRel58", "V3_gold2_sig20", "V3_gold2_sigW"]
    eb4.run_suite(df, tdf, nba, CELLS_ABL3, arms_abl3, "Ablation 3-cell (real26_37 + rand26_37 + real11_37)")
    audit_ovr_boundary_and_bloom(df, CELLS_ABL3, arms_abl3, "Ablation 3-cell")

    # 2. 2-cell incl Gold2_NoRelRaw (real26_37 + rand26_37)
    arms_nr2 = ["PX9r_MAIN", "OLD_MAIN", "V3_gold2", "Gold2_NoRelRaw", "Gold2_NoRel58", "V3_gold2_sig20", "V3_gold2_sigW"]
    audit_ovr_boundary_and_bloom(df, CELLS_NOREL2, arms_nr2, "NoRelRaw 2-cell (real26_37 + rand26_37)")

    # 3. Unseen Holdout Pool — SEPARATED Real vs Generated!
    for hlabel, hcells, harims in [
        ("Holdout REAL_2026_202691 ONLY", {("real", 2026, 202691, 20)}, ["PX9r_MAIN", "V3_gold2", "V3_gold2_sig20", "V3_gold2_sigW"]),
        ("Holdout RANDOM_2026_91 ONLY", {("random", 2026, 91, 20)}, ["PX9r_MAIN", "V3_gold2", "Gold2_NoRel58", "V3_gold2_sig20", "V3_gold2_sigW"]),
        ("5-Cell Combined (3 core + 2 holdouts)", CELLS_5_ALL, ["PX9r_MAIN", "V3_gold2", "V3_gold2_sig20", "V3_gold2_sigW"]),
    ]:
        eb4.run_suite(df, tdf, nba, hcells, harims, hlabel)
        audit_ovr_boundary_and_bloom(df, hcells, harims, hlabel)

    # 4. Per-cell & holdout micro careers
    audit_per_cell_and_careers(df, tdf, nba)


if __name__ == "__main__":
    main()
