"""
Targeted diagnostic on Batch 4 (V3_physA2, V3_mod, V3_clean2 vs PX9r_MAIN, OLD_MAIN, AB_S3v2):
1) Per-channel G9 GameSim z-scores for 19-22, 23-25, 26-28 (identify exact driver of RMS_y19_25).
2) Age-by-age (19..30) 1-yr OVR & key rating deltas (mean, sd, p0, >=+3, <=-3) + real_2011 drilldown.
3) Failure decomposition of st27_60_4y (25-27 >=63 dropping <60 within 4 yrs).
4) Censoring-free career endpoints (rot15, any100, ret_or_fin) & G/W/B Study 816 parity.
"""
import os
import sys
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import audit_comprehensive as ac
import eval_batch4_full as eb4
import unified_all_arms_audit as ua


def main():
    df, tdf, nba = eb4.load_all_with_r15()

    # Pool 5-cell with OLD_MAIN, plus 3-cell with AB_S3v2
    sub5 = eb4.filter_cells(df, eb4.CELLS_5_OLD)
    arms5 = ["PX9r_MAIN", "OLD_MAIN", "V3_physA2", "V3_mod", "V3_clean2", "V3_gold1", "V3_gold2"]

    # 1. GameSim channel breakdown for 19-22, 23-25, 26-28
    print("=== 1. GAMESIM PER-CHANNEL Z-SCORES (19-22, 23-25, 26-28; 5-cell incl OLD) ===")
    keep = ["arm", "key", "lg", "season", "age", "mp82", "pos"] + ac.BOX_CH
    s = sub5[sub5["sim_yr"] >= 1]
    d = pd.concat([nba[[c for c in keep if c in nba]], s[[c for c in keep if c in s]]], ignore_index=True)
    d = ac.league_relative(d, ac.BOX_CH, minw=750)
    n = d[["key", "season", "mp82"] + ac.BOX_CH].assign(season=lambda x: x["season"] - 1)
    a = d.merge(n, on=["key", "season"], suffixes=("", "_n"))
    a = a[(a["mp82"] >= 750) & (a["mp82_n"] >= 750)].copy()
    a["band"] = pd.cut(a["age"], [18, 22, 25, 28, 31, 34, 38, 60],
                       labels=["19-22", "23-25", "26-28", "29-31", "32-34", "35-38", "39+"])
    rows = []
    for c in ac.NON_USAGE_CH:
        a["dc"] = a[c + "_n"] - a[c]
        g = a.groupby(["band", "arm"], observed=True)["dc"].agg(["mean", "std", "size"])
        for b in ["19-22", "23-25", "26-28"]:
            nb = g.loc[(b, "NBA")]
            for arm in arms5:
                if (b, arm) not in g.index:
                    continue
                x = g.loc[(b, arm)]
                se = float(np.sqrt(x["std"] ** 2 / x["size"] + nb["std"] ** 2 / nb["size"]))
                rows.append({"arm": arm, "band": b, "ch": c, "nba": nb["mean"], "sim": x["mean"], "z": (x["mean"] - nb["mean"]) / se})
    t = pd.DataFrame(rows)
    for b in ["19-22", "23-25", "26-28"]:
        print(f"\n-- Band {b} (RMS per arm) --")
        tb = t[t["band"] == b]
        print(tb.groupby("arm")["z"].apply(lambda q: round(float(np.sqrt((q**2).mean())), 2)).reindex(arms5).to_dict())
        piv_z = tb.pivot(index="ch", columns="arm", values="z")[arms5].round(2)
        piv_m = tb.pivot(index="ch", columns="arm", values="sim")[arms5].round(3)
        piv_m.insert(0, "NBA", tb.groupby("ch")["nba"].first().round(3))
        print("z-scores (sorted by abs V3_clean2):")
        order = piv_z["V3_clean2"].abs().sort_values(ascending=False).index
        out = piv_z.loc[order].copy()
        out["NBA_d"] = piv_m.loc[order, "NBA"]
        out["PX9r_d"] = piv_m.loc[order, "PX9r_MAIN"]
        out["V3c2_d"] = piv_m.loc[order, "V3_clean2"]
        print(out.to_string())

    # 2. Age-by-age (19..30) 1-yr OVR delta distribution (5-cell, sim_yr>=1)
    print("\n=== 2. AGE-BY-AGE 1-YR OVR DELTA (ages 19..30, non-U >=25 OVR, sim_yr>=1, 5-cell) ===")
    g = sub5.groupby(["arm", "cell", "pid"])
    sub5["s1"] = g["season"].shift(-1) == sub5["season"] + 1
    sub5["d1"] = np.where(sub5["s1"], g["ovr"].shift(-1) - sub5["ovr"], np.nan)
    sub5["d1_spd"] = np.where(sub5["s1"], g["spd"].shift(-1) - sub5["spd"], np.nan)
    sub5["d1_oiq"] = np.where(sub5["s1"], g["oiq"].shift(-1) - sub5["oiq"], np.nan)
    d1df = sub5[sub5["s1"] & sub5["age"].between(19, 30) & (sub5["ovr"] >= 25)].copy()
    ag_rows = []
    for age in range(19, 31):
        for arm in arms5:
            x = d1df[(d1df["age"] == age) & (d1df["arm"] == arm)]
            if len(x) == 0:
                continue
            ag_rows.append({
                "age": age, "arm": arm, "n": len(x),
                "ovr": round(float(x["ovr"].mean()), 1),
                "d1": round(float(x["d1"].mean()), 2),
                "sd": round(float(x["d1"].std()), 2),
                "p0": round(float((x["d1"] == 0).mean()), 3),
                "p_ge3": round(float((x["d1"] >= 3).mean()), 3),
                "p_lem3": round(float((x["d1"] <= -3).mean()), 3),
                "d_spd": round(float(x["d1_spd"].mean()), 2),
                "d_oiq": round(float(x["d1_oiq"].mean()), 2),
            })
    adf = pd.DataFrame(ag_rows)
    print(adf.pivot(index="age", columns="arm", values="d1")[arms5].to_string())
    print("\n-- SD of 1-yr d1 by age --")
    print(adf.pivot(index="age", columns="arm", values="sd")[arms5].to_string())
    print("\n-- p(d1==0) by age --")
    print(adf.pivot(index="age", columns="arm", values="p0")[arms5].to_string())

    # real_2011 vs 2026 draftees peak & 60+
    print("\n=== 2B. REAL_2011_201137 vs REAL_2026_202637: 60+ BY AGE BAND (yr 5-19) ===")
    s5c = sub5[(sub5["sim_yr"] >= 5) & sub5["cell"].isin(["real_2011_201137", "real_2026_202637"])].copy()
    s5c["ab"] = pd.cut(s5c["age"], [0, 22, 25, 29, 33, 99], labels=["<=22", "23-25", "26-29", "30-33", "34+"])
    nls_c = s5c.groupby(["cell", "arm"]).apply(lambda x: x["season"].nunique(), include_groups=False)
    piv_c = s5c[s5c["ovr"] >= 60].groupby(["cell", "arm", "ab"], observed=True).size().unstack("ab", fill_value=0).div(nls_c, axis=0)
    print(piv_c.round(1).to_string())

    # 3. Decompose st27_60_4y failures (on 3-cell so AB_S3v2 is included too, and 5-cell for V3)
    print("\n=== 3. DECOMPOSE st27_60_4y FAILURES (age 25-27, ovr>=63, sim_yr>=1, 3-cell incl AB_S3v2) ===")
    sub3 = eb4.filter_cells(df, eb4.CELLS_3).copy()
    for arm in ["PX9r_MAIN", "OLD_MAIN", "AB_S3v2", "V3_mod", "V3_clean2", "V3_gold1", "V3_gold2"]:
        pool = df[df["arm"] == arm]
        if arm == "OLD_MAIN":
            pool = sub5[sub5["arm"] == arm]
        elif arm == "AB_S3v2":
            pool = sub3[sub3["arm"] == arm]
        else:
            pool = sub5[sub5["arm"] == arm]
        pool = pool.sort_values(["cell", "pid", "season"]).copy()
        gp = pool.groupby(["cell", "pid"])
        # Check min ovr over t+1..t+4
        st_rows = []
        for k in range(1, 5):
            pool[f"o{k}"] = np.where(gp["season"].shift(-k) == pool["season"] + k, gp["ovr"].shift(-k), np.nan)
        base = pool[(pool["sim_yr"] >= 1) & pool["age"].between(25, 27) & (pool["ovr"] >= 63)].copy()
        base["min4"] = base[["o1", "o2", "o3", "o4"]].min(axis=1)
        base = base.dropna(subset=["min4"])
        fails = base[base["min4"] < 60]
        # Track at which offset (k=1..4) they dropped <60
        first_k = []
        for _, r in fails.iterrows():
            for k in range(1, 5):
                if r[f"o{k}"] < 60:
                    first_k.append((r["age"], r["age"] + k, r["ovr"], r[f"o{k}"], k))
                    break
        print(f"  {arm:10s}: n={len(base)}, fail<60={len(fails)} ({len(fails)/max(1,len(base)):.3f}) | mean start_ovr(fails)={fails['ovr'].mean():.1f}, min4={fails['min4'].mean():.1f} | age@fail dist={pd.Series([x[1] for x in first_k]).value_counts().sort_index().to_dict()}")

    # 4. Censoring-free Career Endpoints (3-cell: real2026_37, real2026_73, rand2026_37)
    print("\n=== 4. CENSORING-FREE CAREER ENDPOINTS (3-cell, yr 1-8 cohorts, min100>=2) ===")
    arms3 = ["PX9r_MAIN", "AB_S3v2", "AB_P2v2", "V3_physA2", "V3_mod", "V3_clean2", "V3_gold1", "V3_gold2"]
    s3 = eb4.filter_cells(df, eb4.CELLS_3).copy()
    ua.audit_protection_ceiling_economy(s3, eb4.filter_cells(tdf, eb4.CELLS_3), arms3, "3-cell")
    # Also compute exact rot15/any100/ret_or_fin from s3
    c3 = s3[(s3["draftYear"] >= s3["start"] + 1) & (s3["draftYear"] <= s3["start"] + 8)].copy()
    end_rows = []
    for arm in arms3:
        xa = c3[c3["arm"] == arm]
        # players with >=2 seasons with min>=100
        g_m = xa[xa["min"] >= 100].groupby(["cell", "pid"])
        cnt = g_m.size()
        elig = cnt[cnt >= 2].index
        if len(elig) == 0:
            continue
        x_e = xa.set_index(["cell", "pid"]).loc[elig].reset_index()
        x_m = x_e[x_e["min"] >= 100]
        x_r = x_e[(x_e["mpg"] >= 15) & (x_e["gp"] >= 30)]
        last_any = x_m.groupby(["cell", "pid"]).agg(last_age=("age", "max"), last_ovr=("ovr", "last"), retired=("retiredYear", "first"), n_any=("season", "count")).reset_index()
        last_rot = x_r.groupby(["cell", "pid"]).agg(rot_last=("age", "max"), n_rot=("season", "count")).reset_index()
        last_all = x_e.groupby(["cell", "pid"]).agg(fin_age=("age", "max"), fin_ovr=("ovr", "last"), retired=("retiredYear", "first"), peak=("ovr", "max")).reset_index()
        m = last_all.merge(last_any[["cell", "pid", "last_age", "last_ovr", "n_any"]], on=["cell", "pid"], how="left").merge(last_rot, on=["cell", "pid"], how="left")
        ret_m = m[m["retired"].notna()]
        end_rows.append({
            "arm": arm, "n_any2": len(m), "ret_frac": round(float(m["retired"].notna().mean()), 3),
            "rot_last_age": round(float(m["rot_last"].mean()), 2), "n_rot_yrs": round(float(m["n_rot"].mean()), 2),
            "any_last_age": round(float(m["last_age"].mean()), 2), "n_any_yrs": round(float(m["n_any"].mean()), 2),
            "ret_age_only": round(float(ret_m["fin_age"].mean()), 2), "fin_ovr_ret": round(float(ret_m["fin_ovr"].mean()), 1),
            "fin_ovr_all": round(float(m["fin_ovr"].mean()), 1),
        })
    print(pd.DataFrame(end_rows).to_string(index=False))


if __name__ == "__main__":
    main()
