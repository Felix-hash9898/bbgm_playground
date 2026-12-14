"""
Final Clean Verification Script on Existing Full-Engine Archives (130 archives):
1. Strict Separation: real_2026 vs random_2026 vs real_2011 (all 8 cells for PX9r vs V3_gold2; 5 cells incl Sig20 & SigW).
2. Team Talent Distribution (top1/3/5/8/12, 60+ concentration across 30 teams, 55w/60w/<25w parity).
3. <40 and 40-49 Sub-Tier Breakdown (rostered vs FA vs >33 retiring) to verify zero deadwood regression.
4. Draft Hit Rates SEPARATED for Generated Rookies (2026 saves) vs Real Rookies (2011 save) across pick tiers #1-5..#31-60.
5. Serial persistence at 25-29 (prime mobility) & 29-35 (veteran decline).
"""
import os
import sys
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import eval_batch4_full as eb4


def main():
    df, tdf, nba = eb4.load_all_with_r15()
    df = df.sort_values(["arm", "cell", "pid", "season"]).reset_index(drop=True)
    g = df.groupby(["arm", "cell", "pid"])
    df["d1"] = np.where(g["season"].shift(-1) == df["season"] + 1, g["ovr"].shift(-1) - df["ovr"], np.nan)
    df["d2"] = np.where(g["season"].shift(-2) == df["season"] + 2, g["ovr"].shift(-2) - df["ovr"], np.nan)
    df["d3"] = np.where(g["season"].shift(-3) == df["season"] + 3, g["ovr"].shift(-3) - df["ovr"], np.nan)
    df["d1_next"] = np.where((g["season"].shift(-1) == df["season"] + 1) & (g["season"].shift(-2) == df["season"] + 2),
                             g["ovr"].shift(-2) - g["ovr"].shift(-1), np.nan)

    # 1. Strict Real vs Random Save Separation (5 matched cells for PX9r, V3_gold2, sig20, sigW + 8 cells for PX9r vs V3_gold2)
    print("=== 1. STRICT REAL vs GENERATED SEPARATION (yr 5-19, per ls) ===")
    cells_5 = {("real", 2026, 202637, 20), ("real", 2026, 202691, 20), ("random", 2026, 37, 20), ("random", 2026, 91, 20), ("real", 2011, 201137, 20)}
    arms4 = ["PX9r_MAIN", "V3_gold2", "V3_gold2_sig20", "V3_gold2_sigW"]
    s5 = eb4.filter_cells(df, cells_5)
    s5 = s5[(s5["sim_yr"] >= 5) & s5["arm"].isin(arms4)].copy()
    for stype, mask in [
        ("REAL_2026 (2 cells: 37, 91)", s5["cell"].isin(["real_2026_202637", "real_2026_202691"])),
        ("RANDOM_2026 (2 cells: 37, 91)", s5["cell"].isin(["random_2026_37", "random_2026_91"])),
        ("REAL_2011 (1 cell: 201137)", s5["cell"] == "real_2011_201137"),
    ]:
        sub = s5[mask]
        nls = sub.groupby("arm").apply(lambda x: x.groupby(["cell", "season"]).ngroups, include_groups=False)
        rows = []
        for arm in arms4:
            xa = sub[sub["arm"] == arm]
            n = nls[arm]
            rot = xa[(xa["mpg"] >= 15) & (xa["gp"] >= 30)]
            rost = xa[xa["tid_snap"] >= 0]
            fa = xa[xa["tid_snap"] < 0]
            rows.append({
                "arm": arm,
                "<40": round((xa["ovr"] < 40).sum() / n, 1),
                "40-49": round(xa["ovr"].between(40, 49).sum() / n, 1),
                "50-59": round(xa["ovr"].between(50, 59).sum() / n, 1),
                "60-69": round(xa["ovr"].between(60, 69).sum() / n, 1),
                "70-79": round(xa["ovr"].between(70, 79).sum() / n, 1),
                "80+": round((xa["ovr"] >= 80).sum() / n, 2),
                "rot38p": round((rot["age"] >= 38).sum() / n, 2),
                "rot40p": round((rot["age"] >= 40).sum() / n, 2),
                "rost_40_49": round(rost["ovr"].between(40, 49).sum() / n, 1),
                "fa_40_49": round(fa["ovr"].between(40, 49).sum() / n, 1),
                "fa_50p": round((fa["ovr"] >= 50).sum() / n, 1),
            })
        print(f"\n-- {stype} --")
        print(pd.DataFrame(rows).to_string(index=False))

    # 8-cell full comparison PX9r_MAIN vs V3_gold2 separated by real_2026 (4 seeds) vs random_2026 (3 seeds) vs real_2011 (1 seed)
    print("\n=== 1B. ALL-8-CELL SUMMARY: PX9r_MAIN vs V3_gold2 BY SAVE CLASS ===")
    s8 = df[(df["sim_yr"] >= 5) & df["arm"].isin(["PX9r_MAIN", "V3_gold2"]) & (df["years"] == 20)].copy()
    for stype, mask in [
        ("ALL 4 real_2026 seeds (37,59,73,91)", s8["cell"].isin(["real_2026_202637", "real_2026_202659", "real_2026_202673", "real_2026_202691"])),
        ("ALL 3 random_2026 seeds (37,59,91)", s8["cell"].isin(["random_2026_37", "random_2026_59", "random_2026_91"])),
        ("real_2011 (201137)", s8["cell"] == "real_2011_201137"),
    ]:
        sub = s8[mask]
        nls = sub.groupby("arm").apply(lambda x: x.groupby(["cell", "season"]).ngroups, include_groups=False)
        rows = []
        for arm in ["PX9r_MAIN", "V3_gold2"]:
            xa = sub[sub["arm"] == arm]
            n = nls[arm]
            rot = xa[(xa["mpg"] >= 15) & (xa["gp"] >= 30)]
            y15 = xa[xa["sim_yr"] >= 15]
            n15 = y15.groupby(["cell", "season"]).ngroups
            rows.append({
                "arm": arm, "ls": n,
                "n50": round(xa["ovr"].between(50, 59).sum() / n, 1),
                "n60p": round((xa["ovr"] >= 60).sum() / n, 1),
                "n70p": round((xa["ovr"] >= 70).sum() / n, 1),
                "yr15_19_60p": round((y15["ovr"] >= 60).sum() / n15, 1),
                "yr15_19_70p": round((y15["ovr"] >= 70).sum() / n15, 1),
                "rot38p": round((rot["age"] >= 38).sum() / n, 2),
                "rot40p": round((rot["age"] >= 40).sum() / n, 2),
            })
        print(f"-- {stype} --")
        print(pd.DataFrame(rows).to_string(index=False))

    # 2. Team Talent Distribution & Competitive Ecology (5-cell incl PX9r, Gold2, sig20, sigW)
    print("\n=== 2. TEAM TALENT DISTRIBUTION & ECOLOGY (5 matched cells, yr 5-19) ===")
    t5 = eb4.filter_cells(tdf, cells_5)
    t5 = t5[(t5["sim_yr"] >= 5) & t5["arm"].isin(arms4)].copy()
    ec_rows = []
    for arm in arms4:
        xa = s5[(s5["arm"] == arm) & (s5["tid_snap"] >= 0)].sort_values(["cell", "season", "tid_snap", "ovr"], ascending=[True]*3 + [False])
        xa["rk"] = xa.groupby(["cell", "season", "tid_snap"]).cumcount() + 1
        # Count of 60+ per team-season (incl 0s across 30 teams)
        tx = t5[t5["arm"] == arm]
        c60_t = xa[xa["ovr"] >= 60].groupby(["cell", "season", "tid_snap"]).size().reindex(
            pd.MultiIndex.from_frame(tx[["cell", "season", "tid"]]), fill_value=0
        )
        gt = tx.groupby(["cell", "season"])
        # 16th ranked team wpct (playoff cut / parity)
        ec_rows.append({
            "arm": arm,
            "top1": round(float(xa[xa["rk"] == 1]["ovr"].mean()), 2),
            "top3": round(float(xa[xa["rk"] <= 3]["ovr"].mean()), 2),
            "top5": round(float(xa[xa["rk"] <= 5]["ovr"].mean()), 2),
            "top8": round(float(xa[xa["rk"] <= 8]["ovr"].mean()), 2),
            "top12": round(float(xa[xa["rk"] <= 12]["ovr"].mean()), 2),
            "team60_mean": round(float(c60_t.mean()), 2),
            "team60_sd": round(float(c60_t.std()), 2),
            "wpct_sd": round(float(gt["wpct"].std().mean()), 3),
            "n_55w": round(float((tx["won"] >= 55).sum() / gt.ngroups), 2),
            "n_60w": round(float((tx["won"] >= 60).sum() / gt.ngroups), 2),
            "n_lt25w": round(float((tx["won"] < 25).sum() / gt.ngroups), 2),
        })
    print(pd.DataFrame(ec_rows).to_string(index=False))

    # 3. Draft Hit Rates SEPARATED: Generated Rookies (yr 1-8, 2026 cells) vs Real Rookies (yr 1-8, 2011 cell)
    print("\n=== 3. DRAFT HIT RATES SEPARATED: GENERATED (2026) vs REAL (2011) (5-cell, yr 1-8 drafts) ===")
    d5 = eb4.filter_cells(df, cells_5)
    d5 = d5[d5["arm"].isin(arms4) & (d5["draftYear"] >= d5["start"] + 1) & (d5["draftYear"] <= d5["start"] + 8)].copy()
    for dtag, dmask in [
        ("GENERATED ROOKIES (real26_37/91 + rand26_37/91)", d5["cell"] != "real_2011_201137"),
        ("REAL HISTORICAL ROOKIES (real_2011_37)", d5["cell"] == "real_2011_201137"),
    ]:
        sub = d5[dmask]
        pk = sub.groupby(["arm", "cell", "pid"]).agg(
            pick=("draftPick", "first"), dpot=("draftPot", "first"), peak=("ovr", "max"),
            n60=("ovr", lambda q: (q >= 60).sum()), n_rot=("mpg", lambda q: (q >= 15).sum()),
        ).reset_index()
        pk = pk[pk["pick"].between(1, 60)].copy()
        pk["tier"] = pd.cut(pk["pick"], [0, 5, 14, 30, 60], labels=["#1-5", "#6-14", "#15-30", "#31-60"])
        print(f"\n-- {dtag} --")
        print(pk.groupby(["tier", "arm"], observed=True).agg(
            n=("pid", "count"), dpot=("dpot", "mean"), peak=("peak", "mean"),
            p60=("peak", lambda q: (q >= 60).mean()), p65=("peak", lambda q: (q >= 65).mean()),
            p70=("peak", lambda q: (q >= 70).mean()), yrs60=("n60", "mean"), rot=("n_rot", "mean"),
        ).round(2).to_string())

    # 4. Serial Growth Persistence across 25-29 (prime) and 29-35 (veteran)
    print("\n=== 4. SERIAL PERSISTENCE (25-29 & 29-35, 5 matched cells) ===")
    d5s = eb4.filter_cells(df, cells_5)
    d5s = d5s[d5s["arm"].isin(arms4) & (d5s["sim_yr"] >= 5)].copy()
    p_rows = []
    for arm in arms4:
        xa = d5s[d5s["arm"] == arm]
        m25 = xa[xa["age"].between(25, 29) & (xa["ovr"] >= 45)].dropna(subset=["d1", "d2", "d1_next"])
        m29 = xa[xa["age"].between(29, 35) & (xa["ovr"] >= 50)].dropna(subset=["d1", "d3", "d1_next"])
        vr2_25 = m25["d2"].var() / (2 * m25["d1"].var()) if len(m25) else np.nan
        vr3_29 = m29["d3"].var() / (3 * m29["d1"].var()) if len(m29) else np.nan
        c12_25 = m25["d1"].corr(m25["d1_next"])
        c12_29 = m29["d1"].corr(m29["d1_next"])
        p_rows.append({
            "arm": arm,
            "vr2_25_29": round(float(vr2_25), 3), "corr12_25_29": round(float(c12_25), 3),
            "vr3_29_35": round(float(vr3_29), 3), "corr12_29_35": round(float(c12_29), 3),
        })
    print(pd.DataFrame(p_rows).to_string(index=False))


if __name__ == "__main__":
    main()
