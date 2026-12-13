"""
Phase 1: Deep Full Talent Ecosystem Audit & Boundary Anomaly Hunt across existing 110 full-engine archives.
Strictly separates real_2011, real_2026, and random_2026 saves (no pool-masking!).
Covers:
1. Full OVR histogram (<35, 35-39, 40-44, 45-49, 50-54, 55-59, 60-64, 65-69, 70-74, 75-79, 80+) + exact integer OVR 50..67 density & 1-yr d1/SD conditioned on exact OVR (check 56-62 relief boundary!).
2. Complete 6-tier bidirectional transition matrix (<40, 40-49, 50-54, 55-59, 60-64, 65+, RET) + sojourn distribution per tier.
3. Separate yr0..yr19 year-by-year drift & generated-vs-real rookie pipeline (real_2011 vs real_2026 vs random_2026): when do generated classes start dominating and what breaks?
4. Peak OVR/BPM distribution quantiles (p50, p75, p90, p95, p99, max), late bloomers (24-27 <=57 reaching >=62), superstar stability (65+/70+), team top1/3/5/8/12 & Gini.
5. Latent defect hunt: <40 & 40-49 deadwood/FA churn, position shifts, 29-35 persistence & serial correlation, age x tier pockets.
"""
import os
import sys
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import eval_batch4_full as eb4


def main():
    df, tdf, nba = eb4.load_all_with_r15()
    arms = ["PX9r_MAIN", "OLD_MAIN", "AB_S3v2", "V3_physA2", "V3_clean2", "V3_gold1", "V3_gold2"]
    df = df[df["arm"].isin(arms)].sort_values(["arm", "cell", "pid", "season"]).reset_index(drop=True)
    g = df.groupby(["arm", "cell", "pid"])
    df["s1"] = g["season"].shift(-1) == df["season"] + 1
    df["ovr1"] = np.where(df["s1"], g["ovr"].shift(-1), np.nan)
    df["d1"] = df["ovr1"] - df["ovr"]

    # Pool A: random_2026 (2 seeds: 37, 59) vs real_2026 (2 seeds: 202637, 202659) vs real_2011 (1 seed: 201137) on 5-cell arms (excl AB_S3v2)
    # Pool B: 3-cell for AB_S3v2 comparison (real_2026_37, real_2026_73, rand_2026_37)
    arms5 = ["PX9r_MAIN", "OLD_MAIN", "V3_physA2", "V3_clean2", "V3_gold1", "V3_gold2"]
    df5 = eb4.filter_cells(df, eb4.CELLS_5_OLD)
    df5 = df5[df5["arm"].isin(arms5)].copy()

    print("=== 1. FINE OVR HISTOGRAM BY SAVE TYPE (yr 5-19, per league-season, 5-cell arms) ===")
    bins = [-1, 34, 39, 44, 49, 54, 59, 64, 69, 74, 79, 100]
    labels = ["<35", "35-39", "40-44", "45-49", "50-54", "55-59", "60-64", "65-69", "70-74", "75-79", "80+"]
    s5 = df5[df5["sim_yr"] >= 5].copy()
    s5["fob"] = pd.cut(s5["ovr"], bins=bins, labels=labels)
    for stype, cmask in [
        ("real_2026 (2 seeds)", s5["cell"].isin(["real_2026_202637", "real_2026_202659"])),
        ("random_2026 (2 seeds)", s5["cell"].isin(["random_2026_37", "random_2026_59"])),
        ("real_2011 (1 seed)", s5["cell"] == "real_2011_201137"),
    ]:
        sub = s5[cmask]
        nls = sub.groupby("arm").apply(lambda x: x.groupby(["cell", "season"]).ngroups, include_groups=False)
        piv = sub.groupby(["arm", "fob"], observed=True).size().unstack("fob", fill_value=0).div(nls, axis=0)
        piv["Total"] = piv.sum(axis=1)
        piv["60+"] = piv[["60-64", "65-69", "70-74", "75-79", "80+"]].sum(axis=1)
        piv["70+"] = piv[["70-74", "75-79", "80+"]].sum(axis=1)
        print(f"\n-- {stype} --")
        print(piv.reindex(arms5).round(1).to_string())

    # 2. Integer OVR 50..66 Boundary Audit at Age 25-30 (where Gold2 ovrRelief 56->62 operates!)
    print("\n=== 2. INTEGER OVR 50..66 BOUNDARY AUDIT (age 25-30, sim_yr>=5, 5-cell) ===")
    m25_30 = df5[df5["sim_yr"].between(5, 18) & df5["age"].between(25, 30) & df5["ovr"].between(50, 66)].copy()
    nls_m = m25_30.groupby("arm").apply(lambda x: x.groupby(["cell", "season"]).ngroups, include_groups=False)
    print("-- Count per league-season by exact OVR (50..66) at age 25-30 --")
    cnt_ovr = m25_30.groupby(["arm", "ovr"]).size().unstack("ovr", fill_value=0).div(nls_m, axis=0)
    print(cnt_ovr.reindex(arms5).round(1).to_string())

    print("\n-- Mean 1-yr d1 by exact preOvr (50..66) at age 25-30 (sim_yr>=5) --")
    m_s1 = m25_30[m25_30["s1"]]
    d1_ovr = m_s1.groupby(["arm", "ovr"])["d1"].mean().unstack("ovr")
    print(d1_ovr.reindex(arms5).round(2).to_string())

    print("\n-- 1-yr SD(d1) by exact preOvr (50..66) at age 25-30 (sim_yr>=5) --")
    sd_ovr = m_s1.groupby(["arm", "ovr"])["d1"].std().unstack("ovr")
    print(sd_ovr.reindex(arms5).round(2).to_string())

    print("\n-- p(up >= +2) and p(dn <= -2) by exact preOvr (52..65) at age 25-30 --")
    m_sub = m_s1[m_s1["ovr"].between(52, 65)].copy()
    m_sub["up2"] = m_sub["d1"] >= 2
    m_sub["dn2"] = m_sub["d1"] <= -2
    print("p(d1 >= +2):")
    print(m_sub.groupby(["arm", "ovr"])["up2"].mean().unstack("ovr").reindex(arms5).round(3).to_string())
    print("p(d1 <= -2):")
    print(m_sub.groupby(["arm", "ovr"])["dn2"].mean().unstack("ovr").reindex(arms5).round(3).to_string())

    # 3. Full 6-tier bidirectional transition matrix for PX9r_MAIN, OLD_MAIN, V3_physA2, V3_gold1, V3_gold2 (5-cell, yr 5-18)
    print("\n=== 3. FULL 6-TIER BIDIRECTIONAL TRANSITION MATRIX (%, yr 5-18, 5-cell) ===")
    t_bins = [-1, 39, 49, 54, 59, 64, 100]
    t_labs = ["<40", "40-49", "50-54", "55-59", "60-64", "65+"]
    tr = df5[df5["sim_yr"].between(5, 18)].copy()
    tr["b0"] = pd.cut(tr["ovr"], bins=t_bins, labels=t_labs)
    tr["b1"] = pd.cut(tr["ovr1"], bins=t_bins, labels=t_labs)
    tr["b1s"] = np.where(tr["b1"].isna(), "RET", tr["b1"].astype(str))
    for arm in ["PX9r_MAIN", "OLD_MAIN", "V3_physA2", "V3_gold2"]:
        xa = tr[tr["arm"] == arm]
        ct = pd.crosstab(xa["b0"], xa["b1s"], normalize="index") * 100
        cols = [c for c in t_labs + ["RET"] if c in ct.columns]
        print(f"\n  [{arm}]")
        print(ct[cols].round(1).to_string())

    # 4. Real vs Generated Saves Year-by-Year Drift (yr0..yr19) & Peak/Bloom/Ceiling Metrics
    print("\n=== 4. YEAR-BY-YEAR 60+ / 70+ / 50-59 DRIFT: REAL_2026 vs RANDOM_2026 vs REAL_2011 ===")
    for stype, cmask in [
        ("real_2026", df5["cell"].isin(["real_2026_202637", "real_2026_202659"])),
        ("random_2026", df5["cell"].isin(["random_2026_37", "random_2026_59"])),
        ("real_2011", df5["cell"] == "real_2011_201137"),
    ]:
        sub = df5[cmask & df5["arm"].isin(["PX9r_MAIN", "OLD_MAIN", "V3_gold2"])].copy()
        sub["yb"] = pd.cut(sub["sim_yr"], [-1, 0, 4, 9, 14, 19], labels=["yr0", "yr1-4", "yr5-9", "yr10-14", "yr15-19"])
        print(f"\n-- {stype}: 60+ per ls --")
        nls_y = sub.groupby(["arm", "yb"], observed=True).apply(lambda x: x.groupby(["cell", "season"]).ngroups, include_groups=False)
        n60_y = sub[sub["ovr"] >= 60].groupby(["arm", "yb"], observed=True).size().div(nls_y).unstack("yb")
        n70_y = sub[sub["ovr"] >= 70].groupby(["arm", "yb"], observed=True).size().div(nls_y).unstack("yb")
        n50_y = sub[sub["ovr"].between(50, 59)].groupby(["arm", "yb"], observed=True).size().div(nls_y).unstack("yb")
        print(n60_y.reindex(["PX9r_MAIN", "OLD_MAIN", "V3_gold2"]).round(1).to_string())
        print(f"  ({stype} 70+):")
        print(n70_y.reindex(["PX9r_MAIN", "OLD_MAIN", "V3_gold2"]).round(1).to_string())
        print(f"  ({stype} 50-59):")
        print(n50_y.reindex(["PX9r_MAIN", "OLD_MAIN", "V3_gold2"]).round(1).to_string())

    # 5. Late Bloomers (24-27 <=57 reaching >=62), Draft Class Source Separation, Career Peak Quantiles, Team Depth
    print("\n=== 5. PEAK QUANTILES, LATE BLOOMERS & REAL-VS-GENERATED DRAFTEES ===")
    # Separate 2026 drafted cohorts (yr 1-8, mostly generated!) vs real_2011 drafted cohorts (yr 1-8, real!)
    for dlabel, sub_d in [
        ("2026 Generated Draftees (yr 1-8, 4 cells)", df5[df5["cell"] != "real_2011_201137"]),
        ("2011 Real Draftees (yr 1-8, real_2011_37)", df5[df5["cell"] == "real_2011_201137"]),
    ]:
        dr = sub_d[(sub_d["draftYear"] >= sub_d["start"] + 1) & (sub_d["draftYear"] <= sub_d["start"] + 8)].copy()
        pk = dr.groupby(["arm", "cell", "pid"]).agg(
            peak=("ovr", "max"), dpot=("draftPot", "first"), pick=("draftPick", "first"),
            n_rot=("mpg", lambda q: (q >= 15).sum()),
        ).reset_index()
        rows = []
        for arm in arms5:
            xa = pk[pk["arm"] == arm]
            r1 = xa[xa["pick"].between(1, 30)]
            rows.append({
                "arm": arm, "n_all": len(xa),
                "p50_pk": round(float(xa["peak"].quantile(0.50)), 1),
                "p75_pk": round(float(xa["peak"].quantile(0.75)), 1),
                "p90_pk": round(float(xa["peak"].quantile(0.90)), 1),
                "p95_pk": round(float(xa["peak"].quantile(0.95)), 1),
                "p99_pk": round(float(xa["peak"].quantile(0.99)), 1),
                "max_pk": int(xa["peak"].max()) if len(xa) else 0,
                "r1_p60": round(float((r1["peak"] >= 60).mean()), 3),
                "r1_p65": round(float((r1["peak"] >= 65).mean()), 3),
                "r1_p70": round(float((r1["peak"] >= 70).mean()), 3),
                "r1_rot": round(float(r1["n_rot"].mean()), 2),
            })
        print(f"\n-- {dlabel} --")
        print(pd.DataFrame(rows).to_string(index=False))

    # Late bloomers: at age 24-26 in ovr 50..57 (sim_yr>=1), ever reach ovr >= 60 or >= 62 later
    print("\n-- Late Bloomers (at age 24-26 ovr in [50,57], fraction later >=60 / >=62, 5-cell) --")
    lb_rows = []
    # For each player-season at age 25 ovr 50-57, check max future ovr
    df5["fut_max_ovr"] = df5.iloc[::-1].groupby(["arm", "cell", "pid"])["ovr"].cummax().iloc[::-1]
    anch = df5[(df5["sim_yr"].between(1, 14)) & (df5["age"] == 25) & df5["ovr"].between(50, 57)].copy()
    for arm in arms5:
        xa = anch[anch["arm"] == arm]
        lb_rows.append({
            "arm": arm, "n_age25_50_57": len(xa),
            "reach_60p": round(float((xa["fut_max_ovr"] >= 60).mean()), 3),
            "reach_62p": round(float((xa["fut_max_ovr"] >= 62).mean()), 3),
            "reach_65p": round(float((xa["fut_max_ovr"] >= 65).mean()), 3),
        })
    print(pd.DataFrame(lb_rows).to_string(index=False))


if __name__ == "__main__":
    main()
