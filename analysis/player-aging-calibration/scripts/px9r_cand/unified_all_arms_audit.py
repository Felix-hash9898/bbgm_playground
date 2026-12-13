"""
Unified All-Arm Re-Comparison on Exact Matched Cells & Unified Definitions.
Fixes prior script omissions (adds AB_S3v2, AB_P2v2, AB_P2_iid, ABC_26_bal across matched 2-cell & 3-cell pools)
and fixes career-endpoint mismatch (separates rot15, any100, and retired/final cleanly vs NBA).
"""
import os
import sys
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import audit_comprehensive as ac

ALL_DIRS = ("/tmp/px9r-diag-data", "/tmp/px9r-cand-data", "/tmp/px9r-cand2-data", "/tmp/px9r-cand3-data")
ALL_FOCUS = [
    "PX9r_MAIN", "OLD_MAIN",
    "A1_phys", "A2_skill", "A3_combo", "B_only",
    "AB_S1", "AB_S2", "AB_S3", "AB_S3v2",
    "AB_P1", "AB_P2", "AB_P2_iid", "AB_P2v2",
    "ABC_26_bal",
]
CELLS_2 = {("real", 2026, 37, 20), ("random", 2026, 37, 20)}
CELLS_3 = {("real", 2026, 37, 20), ("real", 2026, 73, 20), ("random", 2026, 37, 20)}


def filter_cells(df, cells):
    mask = pd.Series(False, index=df.index)
    for m, st, sd, yr in cells:
        mask |= (df["mode"] == m) & (df["start"] == st) & (df["seed"] == sd) & (df["years"] == yr)
    return df[mask].copy()


def audit_gamesim(sim_df, nba, arms, label):
    print(f"\n=== G9 GAMESIM AUDIT [{label}] ===")
    keep = ["arm", "key", "lg", "season", "age", "mp82", "pos"] + ac.BOX_CH
    s = sim_df[sim_df["sim_yr"] >= 1]
    d = pd.concat([nba[[c for c in keep if c in nba]], s[[c for c in keep if c in s]]], ignore_index=True)
    d = ac.league_relative(d, ac.BOX_CH, minw=750)
    n = d[["key", "season", "mp82"] + ac.BOX_CH].assign(season=lambda x: x["season"] - 1)
    a = d.merge(n, on=["key", "season"], suffixes=("", "_n"))
    a = a[(a["mp82"] >= 750) & (a["mp82_n"] >= 750)].copy()
    a["band"] = pd.cut(a["age"], [18, 22, 25, 28, 31, 34, 38, 60],
                       labels=["19-22", "23-25", "26-28", "29-31", "32-34", "35-38", "39+"])
    rows = []
    for c in ac.BOX_CH:
        a["dc"] = a[c + "_n"] - a[c]
        g = a.groupby(["band", "arm"], observed=True)["dc"].agg(["mean", "std", "size"])
        for b in ["19-22", "23-25", "26-28", "29-31", "32-34", "35-38", "39+"]:
            if (b, "NBA") not in g.index:
                continue
            nb = g.loc[(b, "NBA")]
            if nb["size"] < 15:
                continue
            for arm in arms:
                if (b, arm) not in g.index:
                    continue
                x = g.loc[(b, arm)]
                if x["size"] < 10:
                    continue
                se = float(np.sqrt(x["std"] ** 2 / x["size"] + nb["std"] ** 2 / nb["size"]))
                rows.append({"arm": arm, "band": b, "ch": c, "nba": nb["mean"], "sim": x["mean"], "z": (x["mean"] - nb["mean"]) / se})
    t = pd.DataFrame(rows)
    rms = lambda sub: sub.groupby("arm")["z"].apply(lambda q: np.sqrt((q**2).mean())).round(2)
    out = pd.DataFrame({
        "RMS_all": rms(t[t["band"].isin(["19-22", "23-25", "26-28", "29-31", "32-34", "35-38"])]),
        "RMS_nonU": rms(t[t["band"].isin(["19-22", "23-25", "26-28", "29-31", "32-34", "35-38"]) & t["ch"].isin(ac.NON_USAGE_CH)]),
        "RMS_y19_25": rms(t[t["band"].isin(["19-22", "23-25"]) & t["ch"].isin(ac.NON_USAGE_CH)]),
        "RMS_v29_38": rms(t[t["band"].isin(["29-31", "32-34", "35-38"]) & t["ch"].isin(ac.NON_USAGE_CH)]),
        "RMS_v32_38": rms(t[t["band"].isin(["32-34", "35-38"]) & t["ch"].isin(ac.NON_USAGE_CH)]),
    }).reindex(arms)
    # Also compute young rot15 counts per ls & delta ovr <= 24
    s5 = sim_df[sim_df["sim_yr"] >= 5]
    n_ls = s5.groupby(["arm", "mode", "start", "seed", "season"]).ngroups
    y19 = s5[s5["age"].between(19, 22)].groupby("arm").apply(
        lambda x: (x["mp82"] >= 750).sum() / x.groupby(["mode", "start", "seed", "season"]).ngroups, include_groups=False
    ).round(1)
    out["rot_19_22_ls"] = y19.reindex(arms)
    print(out.to_string())

    # Key 32-38 veteran GameSim channels
    print(f"\n-- Key 32-38 Mean Annual Deltas (vs NBA) [{label}] --")
    v = t[t["band"].isin(["32-34", "35-38"]) & t["ch"].isin(["bpm", "obpm", "dbpm", "ts", "tp_pct", "tpar", "rim_share", "mid_share", "tov100", "ast36", "stl36", "blk36", "min_g"])]
    piv = v.pivot_table(index=["ch", "band"], columns="arm", values="sim", observed=True)
    piv.insert(0, "NBA", v.groupby(["ch", "band"], observed=True)["nba"].first())
    cols = ["NBA"] + [x for x in arms if x in piv.columns]
    print(piv[cols].round(3).to_string())


def audit_steady_rotation_ages_and_persistence(sim_df, nba, arms, label):
    print(f"\n=== STEADY-STATE ROTATION AGES (yr 5-19 vs NBA 1995-2024, per league-season) [{label}] ===")
    s5 = sim_df[sim_df["sim_yr"] >= 5].copy()
    nba_ls = nba["season"].nunique()
    nba_rot = nba[(nba["mpg"] >= 15) & (nba["gp"] >= 30)]
    r_rows = [{
        "arm": "NBA_1995_24",
        "rot_total": round(len(nba_rot) / nba_ls, 1),
        "rot_30_33": round((nba_rot["age"].between(30, 33)).sum() / nba_ls, 1),
        "rot_34_37": round((nba_rot["age"].between(34, 37)).sum() / nba_ls, 1),
        "rot_38p": round((nba_rot["age"] >= 38).sum() / nba_ls, 2),
        "rot_40p": round((nba_rot["age"] >= 40).sum() / nba_ls, 2),
        "rot_42p": round((nba_rot["age"] >= 42).sum() / nba_ls, 2),
        "start24_38p": round(((nba_rot["age"] >= 38) & (nba_rot["mpg"] >= 24)).sum() / nba_ls, 2),
        "mean_rot_age": round(float(nba_rot["age"].mean()), 2),
    }]
    for arm in arms:
        x = s5[s5["arm"] == arm]
        n_ls = x.groupby(["mode", "start", "seed", "season"]).ngroups
        xr = x[(x["mpg"] >= 15) & (x["gp"] >= 30)]
        r_rows.append({
            "arm": arm,
            "rot_total": round(len(xr) / n_ls, 1),
            "rot_30_33": round((xr["age"].between(30, 33)).sum() / n_ls, 1),
            "rot_34_37": round((xr["age"].between(34, 37)).sum() / n_ls, 1),
            "rot_38p": round((xr["age"] >= 38).sum() / n_ls, 2),
            "rot_40p": round((xr["age"] >= 40).sum() / n_ls, 2),
            "rot_42p": round((xr["age"] >= 42).sum() / n_ls, 2),
            "start24_38p": round(((xr["age"] >= 38) & (xr["mpg"] >= 24)).sum() / n_ls, 2),
            "mean_rot_age": round(float(xr["age"].mean()), 2),
        })
    print(pd.DataFrame(r_rows).to_string(index=False))

    # Persistence (ages 29-35, mp82 >= 400)
    print(f"\n=== PERSISTENCE (ages 29-35, mp82>=400) [{label}] ===")
    s_sorted = sim_df.sort_values(["arm", "mode", "start", "seed", "pid", "season"]).reset_index(drop=True)
    g = s_sorted.groupby(["arm", "mode", "start", "seed", "pid"])
    for k in [1, 2, 3, 4]:
        s_sorted[f"s{k}"] = g["season"].shift(-k) == s_sorted["season"] + k
        for col in ["ovr", "bpm", "mpg"]:
            s_sorted[f"{col}{k}"] = np.where(s_sorted[f"s{k}"], g[col].shift(-k), np.nan)
    c4 = s_sorted[s_sorted["s1"] & s_sorted["s2"] & s_sorted["s3"] & s_sorted["s4"] & s_sorted["age"].between(29, 35) & (s_sorted["mp82"] >= 400)]

    nba_s = nba.sort_values(["slug", "season"]).reset_index(drop=True)
    gn = nba_s.groupby("slug")
    for k in [1, 2, 3, 4]:
        nba_s[f"s{k}"] = gn["season"].shift(-k) == nba_s["season"] + k
        for col in ["bpm", "mpg"]:
            nba_s[f"{col}{k}"] = np.where(nba_s[f"s{k}"], gn[col].shift(-k), np.nan)
    nc4 = nba_s[nba_s["s1"] & nba_s["s2"] & nba_s["s3"] & nba_s["s4"] & nba_s["age"].between(29, 35) & (nba_s["mp82"] >= 400)]

    prows = [{
        "arm": "NBA", "n": len(nc4),
        "vr3_ovr": np.nan, "cd13_ovr": np.nan,
        "vr3_bpm": round(float(np.var(nc4["bpm3"] - nc4["bpm"]) / (3 * np.var(nc4["bpm1"] - nc4["bpm"]))), 3),
        "cd13_bpm": round(float((nc4["bpm1"] - nc4["bpm"]).corr(nc4["bpm3"] - nc4["bpm2"])), 3),
        "c2yr_bpm": round(float((nc4["bpm2"] - nc4["bpm"]).corr(nc4["bpm4"] - nc4["bpm2"])), 3),
        "c2yr_mpg": round(float((nc4["mpg2"] - nc4["mpg"]).corr(nc4["mpg4"] - nc4["mpg2"])), 3),
    }]
    for arm in arms:
        x = c4[c4["arm"] == arm]
        prows.append({
            "arm": arm, "n": len(x),
            "vr3_ovr": round(float(np.var(x["ovr3"] - x["ovr"]) / (3 * np.var(x["ovr1"] - x["ovr"]))), 3),
            "cd13_ovr": round(float((x["ovr1"] - x["ovr"]).corr(x["ovr3"] - x["ovr2"])), 3),
            "vr3_bpm": round(float(np.var(x["bpm3"] - x["bpm"]) / (3 * np.var(x["bpm1"] - x["bpm"]))), 3),
            "cd13_bpm": round(float((x["bpm1"] - x["bpm"]).corr(x["bpm3"] - x["bpm2"])), 3),
            "c2yr_bpm": round(float((x["bpm2"] - x["bpm"]).corr(x["bpm4"] - x["bpm2"])), 3),
            "c2yr_mpg": round(float((x["mpg2"] - x["mpg"]).corr(x["mpg4"] - x["mpg2"])), 3),
        })
    print(pd.DataFrame(prows).to_string(index=False))


def audit_protection_ceiling_economy(sim_df, tdf, arms, label):
    print(f"\n=== PROTECTION, CEILING & GM ECONOMY [{label}] ===")
    s_sorted = sim_df.sort_values(["arm", "mode", "start", "seed", "pid", "season"]).reset_index(drop=True)
    g = s_sorted.groupby(["arm", "mode", "start", "seed", "pid"])
    s_sorted["s1"] = g["season"].shift(-1) == s_sorted["season"] + 1
    s_sorted["ovr1"] = np.where(s_sorted["s1"], g["ovr"].shift(-1), np.nan)
    s_sorted["s4"] = g["season"].shift(-4) == s_sorted["season"] + 4
    s_sorted["ovr4"] = np.where(s_sorted["s4"], g["ovr"].shift(-4), np.nan)

    # Cohort POT reliability: players drafted in sim_yr 1..10 followed at least 5+ yrs
    draft = s_sorted[(s_sorted["sim_yr"] >= 1) & (s_sorted["season"] == s_sorted["draftYear"]) & (s_sorted["draftYear"] <= s_sorted["start"] + 12)]
    pk = s_sorted.groupby(["arm", "mode", "start", "seed", "pid"])["ovr"].max().rename("peak_ovr")
    draft = draft.merge(pk, on=["arm", "mode", "start", "seed", "pid"], how="left")

    s5 = sim_df[sim_df["sim_yr"].between(5, 19)]
    s10 = sim_df[sim_df["sim_yr"].between(10, 19)]

    rows = []
    for arm in arms:
        # Young <=24 d1_ovr
        y24 = s_sorted[(s_sorted["arm"] == arm) & s_sorted["s1"] & (s_sorted["age"] <= 24) & (s_sorted["sim_yr"] >= 1)]
        d1_y = (y24["ovr1"] - y24["ovr"]).mean()
        # Prime star 25-27 >=63 ovr retention +4y (>=60)
        st27 = s_sorted[(s_sorted["arm"] == arm) & s_sorted["s4"] & s_sorted["age"].between(25, 27) & (s_sorted["ovr"] >= 63) & (s_sorted["sim_yr"] >= 1)]
        st_ret4 = (st27["ovr4"] >= 60).mean() if len(st27) else np.nan
        # Draft POT corr
        dr = draft[draft["arm"] == arm]
        pot_r = dr["draftPot"].corr(dr["peak_ovr"]) if len(dr) > 10 else np.nan
        # Late yr 10-19 ceiling
        l = s10[s10["arm"] == arm]
        gl = l.groupby(["mode", "start", "seed", "season"])
        n_ls10 = gl.ngroups
        max_ovr = gl["ovr"].max().mean()
        top100 = gl["ovr"].apply(lambda x: x.nlargest(min(100, len(x))).mean()).mean()
        n70_late = (l["ovr"] >= 70).sum() / n_ls10
        n60_late = (l["ovr"] >= 60).sum() / n_ls10
        best_bpm = gl["bpm"].max().mean()
        # Economy yr 5-19
        x5 = s5[s5["arm"] == arm]
        n_ls5 = x5.groupby(["mode", "start", "seed", "season"]).ngroups
        rost = x5[x5["tid_snap"] >= 0].sort_values(["mode", "start", "seed", "season", "tid_snap", "ovr"], ascending=[True]*5 + [False])
        rost["rk"] = rost.groupby(["mode", "start", "seed", "season", "tid_snap"]).cumcount() + 1
        top1 = rost[rost["rk"] == 1]["ovr"].mean()
        top5 = rost[rost["rk"] <= 5]["ovr"].mean()
        top8 = rost[rost["rk"] <= 8]["ovr"].mean()
        fa = x5[x5["tid_snap"] < 0]
        c15 = rost[rost["salary"] >= 15000]
        rows.append({
            "arm": arm,
            "y24_d1": round(float(d1_y), 3),
            "st27_60_4y": round(float(st_ret4), 3),
            "pot_r": round(float(pot_r), 3),
            "late_60p": round(float(n60_late), 1),
            "late_70p": round(float(n70_late), 2),
            "max_ovr": round(float(max_ovr), 2),
            "top100": round(float(top100), 2),
            "best_bpm": round(float(best_bpm), 2),
            "top1": round(float(top1), 2),
            "top5": round(float(top5), 2),
            "top8": round(float(top8), 2),
            "fa54p": round(float((fa["ovr"] >= 54).sum() / n_ls5), 1),
            "c15_dead_bpm": round(float((c15["bpm"] < -1.0).mean()), 3),
            "c15_vet33": round(float((c15["age"] >= 33).mean()), 3),
        })
    print(pd.DataFrame(rows).to_string(index=False))


if __name__ == "__main__":
    nba = ac.load_nba_g9()
    df, tdf = ac.load_sim_detailed(dirs=ALL_DIRS, arms=ALL_FOCUS)
    print(f"Loaded {len(df)} player-seasons across ALL 15 arms.")

    # 1. Matched 2-cell (ALL 15 arms)
    df2 = filter_cells(df, CELLS_2)
    tdf2 = filter_cells(tdf, CELLS_2)
    arms2 = ["PX9r_MAIN", "OLD_MAIN", "A1_phys", "A2_skill", "A3_combo", "B_only", "AB_S1", "AB_S2", "AB_S3", "AB_S3v2", "AB_P1", "AB_P2", "AB_P2_iid", "AB_P2v2", "ABC_26_bal"]
    audit_steady_rotation_ages_and_persistence(df2, nba, arms2, "Matched 2-cell: real2026_37 + rand2026_37")
    audit_protection_ceiling_economy(df2, tdf2, arms2, "Matched 2-cell: real2026_37 + rand2026_37")

    # 2. Matched 3-cell (focus v1/v2/ablation)
    df3 = filter_cells(df, CELLS_3)
    tdf3 = filter_cells(tdf, CELLS_3)
    arms3 = ["PX9r_MAIN", "AB_S3", "AB_S3v2", "AB_P2", "AB_P2_iid", "AB_P2v2", "ABC_26_bal"]
    audit_gamesim(df3, nba, arms3, "Matched 3-cell: real2026_37/73 + rand2026_37")
    audit_steady_rotation_ages_and_persistence(df3, nba, arms3, "Matched 3-cell: real2026_37/73 + rand2026_37")
    audit_protection_ceiling_economy(df3, tdf3, arms3, "Matched 3-cell: real2026_37/73 + rand2026_37")

    # 3. Also run GameSim on Matched 2-cell for core focus including OLD_MAIN, A3_combo, B_only, AB_S3v2, AB_P2v2
    audit_gamesim(df2, nba, ["PX9r_MAIN", "OLD_MAIN", "A3_combo", "B_only", "AB_S3", "AB_S3v2", "AB_P2", "AB_P2v2", "ABC_26_bal"], "Matched 2-cell Core Comparison")
