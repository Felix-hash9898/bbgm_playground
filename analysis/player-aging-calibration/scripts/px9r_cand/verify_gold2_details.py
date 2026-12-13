"""
Final Deep Verification for V3_gold1 & V3_gold2 vs PX9r_MAIN, OLD_MAIN, AB_S3v2:
1. Per-archive consistency table across all 6 paired cells.
2. 50-59 OVR entry/exit/sojourn breakdown (who enters from <50 vs drops from 60+; exits to 60+, <50, or retired).
3. Study 816 G/W/B balance (<60, 60+, 70+) & 15-rating growth/decline at ages 22-25 and 29-32.
4. Diverse paired micro careers with GameSim box-score evolution (mpg, pts36, tpar, rim_share, tp_pct, bpm, ratings).
"""
import os
import sys
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import eval_batch4_full as eb4


def pgrp(pos):
    p0 = str(pos).split("-")[0]
    return "G" if p0 in ("PG", "SG", "G") else ("B" if p0 in ("PF", "C", "FC") else "W")


def main():
    df, tdf, nba = eb4.load_all_with_r15()
    df["pg"] = df["pos"].map(pgrp)
    arms_all = ["PX9r_MAIN", "OLD_MAIN", "AB_S3v2", "V3_physA2", "V3_clean2", "V3_gold1", "V3_gold2"]
    sub = df[df["arm"].isin(arms_all)].copy()
    sub = sub.sort_values(["arm", "cell", "pid", "season"]).reset_index(drop=True)

    # 1. Per-archive summary across ALL 6 cells (yr 5-19)
    print("=== 1. PER-ARCHIVE CONSISTENCY (yr 5-19, per league-season) ===")
    s5 = sub[sub["sim_yr"] >= 5].copy()
    cells_order = ["real_2026_202637", "real_2026_202659", "real_2026_202673", "random_2026_37", "random_2026_59", "real_2011_201137"]
    pa_rows = []
    for cell in cells_order:
        for arm in ["PX9r_MAIN", "OLD_MAIN", "AB_S3v2", "V3_clean2", "V3_gold1", "V3_gold2"]:
            x = s5[(s5["cell"] == cell) & (s5["arm"] == arm)]
            if len(x) == 0:
                continue
            n = x["season"].nunique()
            rot = x[(x["mpg"] >= 15) & (x["gp"] >= 30)]
            tx = tdf[(tdf["cell"] == cell) & (tdf["arm"] == arm) & (tdf["sim_yr"] >= 5)]
            wp_sd = tx.groupby("season")["wpct"].std().mean() if len(tx) else np.nan
            pa_rows.append({
                "cell": cell, "arm": arm,
                "n50": round((x["ovr"].between(50, 59)).sum() / n, 1),
                "n60": round((x["ovr"] >= 60).sum() / n, 1),
                "n70": round((x["ovr"] >= 70).sum() / n, 1),
                "rot38": round((rot["age"] >= 38).sum() / n, 2),
                "rot40": round((rot["age"] >= 40).sum() / n, 2),
                "wp_sd": round(float(wp_sd), 3),
            })
    print(pd.DataFrame(pa_rows).to_string(index=False))

    # 2. 50-59 Flows & Sojourn (yr 5-18 -> +1, Matched 5-cell & 3-cell)
    print("\n=== 2. 50-59 FLOWS & SOJOURN DURATION (5-cell excl AB_S3v2) ===")
    s5_flow = eb4.filter_cells(sub, eb4.CELLS_5_OLD).copy()
    g = s5_flow.groupby(["arm", "cell", "pid"])
    s5_flow["next_s"] = g["season"].shift(-1)
    s5_flow["next_ovr"] = np.where(s5_flow["next_s"] == s5_flow["season"] + 1, g["ovr"].shift(-1), np.nan)
    f_rows = []
    for arm in ["PX9r_MAIN", "OLD_MAIN", "V3_physA2", "V3_clean2", "V3_gold1", "V3_gold2"]:
        xa = s5_flow[(s5_flow["arm"] == arm) & s5_flow["sim_yr"].between(5, 18)]
        nls = xa.groupby(["cell", "season"]).ngroups
        in50 = xa[xa["ovr"].between(50, 59)]
        out_stay = (in50["next_ovr"].between(50, 59)).mean()
        out_up60 = (in50["next_ovr"] >= 60).mean()
        out_dn49 = (in50["next_ovr"] <= 49).mean()
        out_ret = in50["next_ovr"].isna().mean()
        # Entrants into 50-59 next year from non-50-59
        not50 = xa[xa["next_ovr"].between(50, 59) & (~xa["ovr"].between(50, 59))]
        ent_u50 = (not50["ovr"] <= 49).sum() / nls
        ent_60p = (not50["ovr"] >= 60).sum() / nls
        # Cohorts yr 1..8 mean years in 50-59 (among those reaching >=50 OVR >=1 yr)
        co = s5_flow[(s5_flow["arm"] == arm) & (s5_flow["draftYear"] >= s5_flow["start"] + 1) & (s5_flow["draftYear"] <= s5_flow["start"] + 8)]
        c50 = co.groupby(["cell", "pid"]).agg(n50=("ovr", lambda q: q.between(50, 59).sum()), peak=("ovr", "max"))
        c50 = c50[c50["n50"] >= 1]
        f_rows.append({
            "arm": arm,
            "ent_from_<50/ls": round(ent_u50, 1), "ent_from_60+/ls": round(ent_60p, 1),
            "stay50": round(float(out_stay), 3), "to60+": round(float(out_up60), 3),
            "to<50": round(float(out_dn49), 3), "toRet": round(float(out_ret), 3),
            "sojourn_mean": round(float(c50["n50"].mean()), 2),
            "sojourn_med": round(float(c50["n50"].median()), 1),
            "ge8y_frac": round(float((c50["n50"] >= 8).mean()), 3),
        })
    print(pd.DataFrame(f_rows).to_string(index=False))

    # 3. Study 816 G/W/B Balance & Age 22-25 / 29-32 15-Rating Deltas (5-cell + 3-cell for AB_S3v2)
    print("\n=== 3. STUDY 816 POSITION BALANCE (<60, 60+, 70+ per ls, yr 5-19) & YOUNG/PRIME RATING DELTAS ===")
    s5_5 = eb4.filter_cells(s5, eb4.CELLS_5_OLD)
    p_rows = []
    for arm in ["PX9r_MAIN", "OLD_MAIN", "V3_physA2", "V3_clean2", "V3_gold1", "V3_gold2"]:
        x = s5_5[s5_5["arm"] == arm]
        n = x.groupby(["cell", "season"]).ngroups
        r = {"arm": arm}
        for tname, mask in [("<60", x["ovr"] < 60), ("60+", x["ovr"] >= 60), ("70+", x["ovr"] >= 70)]:
            for pg in ("G", "W", "B"):
                r[f"{pg}_{tname}"] = round((mask & (x["pg"] == pg)).sum() / n, 1)
        p_rows.append(r)
    print(pd.DataFrame(p_rows).to_string(index=False))

    print("\n-- 2-yr Rating Deltas at Age 22-24 (young >=45) and Age 29-31 (prime >=54), 5-cell --")
    s5_flow["s2"] = g["season"].shift(-2) == s5_flow["season"] + 2
    for rk in ["ovr", "spd", "endu", "ins", "fg", "tp", "oiq", "diq", "drb", "pss", "reb"]:
        s5_flow[f"{rk}_2"] = np.where(s5_flow["s2"], g[rk].shift(-2), np.nan)
    for tag, mask in [("Age 22-24 (ovr>=45)", s5_flow["age"].between(22, 24) & (s5_flow["ovr"] >= 45)),
                      ("Age 29-31 (ovr>=54)", s5_flow["age"].between(29, 31) & (s5_flow["ovr"] >= 54))]:
        print(f"  [{tag}]")
        rows = []
        for arm in ["PX9r_MAIN", "OLD_MAIN", "V3_physA2", "V3_clean2", "V3_gold1", "V3_gold2"]:
            xa = s5_flow[(s5_flow["arm"] == arm) & s5_flow["s2"] & (s5_flow["sim_yr"] >= 1) & mask]
            d = {"arm": arm, "n": len(xa)}
            for rk in ["ovr", "spd", "endu", "ins", "fg", "tp", "oiq", "diq", "drb", "pss", "reb"]:
                d[rk] = round(float((xa[f"{rk}_2"] - xa[rk]).mean()), 2)
            rows.append(d)
        print(pd.DataFrame(rows).to_string(index=False))

    # 4. Rich Box-Score + Rating Paired Career Stories (real_2026_202637 + random_2026_37)
    print("\n=== 4. RICH PAIRED MICRO CAREERS (RATINGS + BOX SCORE STATS) ===")
    # Pick 4 distinct archetypes from real_2026_202637:
    # A guard/wing shooter/creator, a pure athletic big, a lottery 2026/2027 draftee (young -> peak -> decline), and a mid-tier 25-29 lifer test
    r37 = sub[(sub["cell"] == "real_2026_202637") & sub["arm"].isin(["PX9r_MAIN", "AB_S3v2", "V3_gold2", "OLD_MAIN"])].copy()
    # Find an actual sim_yr=1..3 top-10 draftee who played 10+ yrs in V3_gold2 & PX9r_MAIN
    d_cands = r37[(r37["arm"] == "V3_gold2") & r37["draftYear"].between(2027, 2029) & r37["draftPick"].between(1, 10)]
    top_draft_pid = int(d_cands.groupby("pid")["ovr"].max().idxmax())
    # Find a 3pt-heavy wing/guard aged 28-31 in 2026
    w37 = r37[(r37["arm"] == "PX9r_MAIN") & (r37["sim_yr"] == 0) & r37["age"].between(28, 31) & (r37["ovr"] >= 62) & (r37["tp"] >= 70)]
    shooter_pid = int(w37.sort_values("tp", ascending=False).iloc[0]["pid"])
    # Find an athletic rim-running / rebounding big aged 24-27 in 2026
    b37 = r37[(r37["arm"] == "PX9r_MAIN") & (r37["sim_yr"] == 0) & r37["age"].between(24, 27) & (r37["pg"] == "B") & (r37["ovr"] >= 60) & (r37["tp"] <= 45)]
    big_pid = int(b37.sort_values("ovr", ascending=False).iloc[0]["pid"])
    # Find a 52-57 OVR age 25-27 mid-tier player who stays stagnated in PX9r
    m37 = r37[(r37["arm"] == "PX9r_MAIN") & (r37["sim_yr"] == 0) & r37["age"].between(25, 27) & r37["ovr"].between(53, 56)]
    mid_pid = int(m37.sort_values(["ovr", "tp"], ascending=False).iloc[2]["pid"])

    for label, pid in [("TopDraftee", top_draft_pid), ("VetShooter", shooter_pid), ("AthleticBig", big_pid), ("MidTierRole", mid_pid)]:
        print(f"\n--- [{label} pid={pid}] ---")
        for arm in ["PX9r_MAIN", "AB_S3v2", "V3_gold2", "OLD_MAIN"]:
            tr = r37[(r37["arm"] == arm) & (r37["pid"] == pid)].sort_values("age")
            if len(tr) == 0:
                continue
            nm = tr.iloc[0]["name"]
            pk = int(tr.iloc[0]["draftPick"])
            pos0 = tr.iloc[0]["pos"]
            print(f"  {arm:10s} ({nm}, {pos0}, pick={pk}):")
            for _, r in tr.iterrows():
                if int(r["sim_yr"]) % 2 == 0 or int(r["age"]) in (26, 30, 34, 38, 39, 40):
                    bpm_s = f"{r['bpm']:+.1f}" if pd.notna(r["bpm"]) else "  nan"
                    p36 = f"{r['pts36']:.1f}" if pd.notna(r["pts36"]) else " nan"
                    tpa = f"{r['tpar']:.2f}" if pd.notna(r["tpar"]) else " nan"
                    rim = f"{r['rim_share']:.2f}" if pd.notna(r["rim_share"]) else " nan"
                    print(f"    age={int(r['age']):2d} OVR={int(r['ovr']):2d} POT={int(r['pot']):2d} mpg={r['mpg']:4.1f} gp={int(r['gp']):2d} bpm={bpm_s} pts36={p36} tpar={tpa} rim={rim} | sp={int(r['spd']):2d} jp={int(r['jmp']):2d} en={int(r['endu']):2d} fg={int(r['fg']):2d} tp={int(r['tp']):2d} oq={int(r['oiq']):2d} dq={int(r['diq']):2d} rb={int(r['reb']):2d}")


if __name__ == "__main__":
    main()
