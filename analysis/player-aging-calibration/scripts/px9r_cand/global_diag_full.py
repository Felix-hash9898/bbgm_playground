"""
Global Diagnosis Script (Phase 1 of Growth R&D):
Audits ALL ages, ALL OVR tiers (<40..80+), ALL positions (PG/SG/SF/PF/C), ALL 15 ratings,
draft classes (yr0 vs generated), peak age/height, 19-24 young rotation & development,
bidirectional tier flows, and team competitive ecology across existing 80 archives + NBA.
"""
import glob
import gzip
import json
import os
import numpy as np
import pandas as pd

DIRS = ("/tmp/px9r-diag-data", "/tmp/px9r-cand-data", "/tmp/px9r-cand2-data", "/tmp/px9r-cand3-data")
NBA_PATH = "/tmp/claude-501/s/334024525060/scratchpad/px9r-audit/analysis/player-aging-calibration/data/nba_player_seasons.parquet"
RATINGS15 = ["hgt", "stre", "spd", "jmp", "endu", "ins", "dnk", "ft", "fg", "tp", "oiq", "diq", "drb", "pss", "reb"]
FOCUS_ARMS = ["PX9r_MAIN", "OLD_MAIN", "A3_combo", "B_only", "AB_S3", "AB_S3v2", "AB_P2", "AB_P2v2"]

CELLS_2 = {("real", 2026, 202637, 20), ("random", 2026, 37, 20)}
CELLS_3 = {("real", 2026, 202637, 20), ("real", 2026, 202673, 20), ("random", 2026, 37, 20)}


def load_global():
    p_rows, t_rows = [], []
    seen = set()
    target = CELLS_2 | CELLS_3 | {("real", 2011, 201137, 20)}
    for ddir in DIRS:
        if not os.path.exists(ddir):
            continue
        for p in sorted(glob.glob(f"{ddir}/*/full__*.json.gz")):
            bn = os.path.basename(p)
            if bn in seen:
                continue
            seen.add(bn)
            with gzip.open(p, "rt") as fh:
                d = json.load(fh)
            arm, mode, start, seed, years = d["arm"], d["mode"], d["start"], d["seed"], d["years"]
            if arm not in FOCUS_ARMS or (mode, start, seed, years) not in target:
                continue
            cell = f"{mode}_{start}_{seed}"
            snap_map = {}
            for pid, tid, amt, exp, inj_g in d["openingMarket"]:
                snap_map[(pid, start)] = (tid, amt)
            for sn in d["snapshots"]:
                for pid, tid, amt, exp, inj_g in sn["market"]:
                    snap_map[(pid, sn["season"])] = (tid, amt)
            for ts in d["teamSeasons"]:
                if ts.get("playoffs"):
                    continue
                s = ts["season"]
                if start <= s < start + years:
                    w, l = ts.get("won", 0), ts.get("lost", 0)
                    t_rows.append({
                        "arm": arm, "cell": cell, "season": s, "sim_yr": s - start,
                        "tid": ts["tid"], "won": w, "lost": l, "wpct": w / max(1, w + l),
                    })
            for pl in d["players"]:
                st = {}
                for s in pl["stats"]:
                    sy = s["season"]
                    if start <= sy < start + years and not s.get("playoffs"):
                        a = st.setdefault(sy, {"gp": 0, "min": 0.0, "obpm_w": 0.0, "dbpm_w": 0.0, "vorp": 0.0})
                        mn = float(s.get("min", 0) or 0)
                        a["gp"] += int(s.get("gp", 0) or 0)
                        a["min"] += mn
                        a["obpm_w"] += float(s.get("obpm", 0) or 0) * mn
                        a["dbpm_w"] += float(s.get("dbpm", 0) or 0) * mn
                        a["vorp"] += float(s.get("vorp", 0) or 0)
                by_s = {}
                for r in pl["ratings"]:
                    if start <= r["season"] < start + years:
                        by_s.setdefault(r["season"], []).append(r)
                for sn_y, rlist in by_s.items():
                    rl = rlist[-1]
                    tid_snap, amt = snap_map.get((pl["pid"], sn_y), (None, 0))
                    a = st.get(sn_y)
                    gp = a["gp"] if a else 0
                    mn = a["min"] if a else 0.0
                    bpm = ((a["obpm_w"] + a["dbpm_w"]) / mn) if mn > 0 else np.nan
                    row = {
                        "arm": arm, "cell": cell, "mode": mode, "start": start, "seed": seed,
                        "pid": pl["pid"], "born": pl["born"],
                        "draftYear": pl["draft"]["year"], "draftPick": pl["draft"]["pick"], "draftPot": pl["draft"]["pot"],
                        "retiredYear": pl["retiredYear"],
                        "season": sn_y, "sim_yr": sn_y - start, "age": sn_y - pl["born"],
                        "ovr": rl["ovr"], "pot": rl["pot"], "pos": rl["pos"],
                        "tid_snap": tid_snap, "salary": amt,
                        "gp": gp, "min": mn, "mpg": mn / max(1, gp) if gp > 0 else 0.0,
                        "bpm": bpm, "vorp": a["vorp"] if a else 0.0,
                    }
                    for rk in RATINGS15:
                        row[rk] = rl.get(rk, np.nan)
                    p_rows.append(row)
    return pd.DataFrame(p_rows).sort_values(["arm", "cell", "pid", "season"]).reset_index(drop=True), pd.DataFrame(t_rows)


def sec1_full_ovr_and_peak_tiers(df):
    print("=== 1. FULL OVR HISTOGRAM (<40..80+) ON MATCHED 2-CELL (yr 5-19, per ls) & DRIFT ===")
    c2 = df[df["cell"].isin(["real_2026_202637", "random_2026_37"]) & (df["sim_yr"] >= 5)].copy()
    c2["ob"] = pd.cut(c2["ovr"], [-1, 39, 49, 54, 59, 64, 69, 74, 79, 100],
                      labels=["<40", "40-49", "50-54", "55-59", "60-64", "65-69", "70-74", "75-79", "80+"])
    nls = c2.groupby("arm").apply(lambda x: x.groupby(["cell", "season"]).ngroups, include_groups=False)
    piv = c2.groupby(["arm", "ob"], observed=True).size().unstack("ob", fill_value=0).div(nls, axis=0)
    piv["50-59"] = piv["50-54"] + piv["55-59"]
    piv["60-69"] = piv["60-64"] + piv["65-69"]
    piv["70+"] = piv["70-74"] + piv["75-79"] + piv["80+"]
    piv["75+"] = piv["75-79"] + piv["80+"]
    print(piv.reindex(["PX9r_MAIN", "OLD_MAIN", "A3_combo", "B_only", "AB_S3", "AB_S3v2", "AB_P2", "AB_P2v2"]).round(2).to_string())

    # Compare yr0 vs yr5-9 vs yr15-19 on real_2026_202637
    r37 = df[df["cell"] == "real_2026_202637"].copy()
    r37["ob"] = pd.cut(r37["ovr"], [-1, 39, 49, 59, 69, 74, 100], labels=["<40", "40-49", "50-59", "60-69", "70-74", "75+"])
    r37["yb"] = np.where(r37["sim_yr"] == 0, "yr0", np.where(r37["sim_yr"] <= 9, "yr5-9", np.where(r37["sim_yr"] >= 15, "yr15-19", "other")))
    sub = r37[r37["yb"].isin(["yr0", "yr5-9", "yr15-19"]) & r37["arm"].isin(["PX9r_MAIN", "OLD_MAIN", "AB_S3v2", "AB_P2v2"])]
    nls_r = sub.groupby(["arm", "yb"]).apply(lambda x: x["season"].nunique(), include_groups=False)
    pr = sub.groupby(["arm", "yb", "ob"], observed=True).size().unstack("ob", fill_value=0).div(nls_r, axis=0)
    print("\n-- real_2026_202637 Regime Drift (yr0 vs yr5-9 vs yr15-19) --")
    print(pr.round(1).to_string())


def sec2_young_and_draft_pipeline(df, nba):
    print("\n=== 2. YOUNG DEVELOPMENT (<=24), ROTATION ENTRY & DRAFT PROSPECT PIPELINE ===")
    c2 = df[df["cell"].isin(["real_2026_202637", "random_2026_37"])].copy()
    s5 = c2[c2["sim_yr"] >= 5]
    nba15 = nba[nba["season"].between(2015, 2024)].copy()

    # Compare rotation (mpg>=15 & gp>=30) and active (min>=100) by age band vs NBA 2015-2024
    bands = [(18, 20, "19-20"), (21, 22, "21-22"), (23, 24, "23-24"), (25, 27, "25-27"), (28, 30, "28-30"), (31, 33, "31-33"), (34, 37, "34-37"), (38, 60, "38+")]
    rows = []
    nls_n = nba15["season"].nunique()
    for lo, hi, lbl in bands:
        x = nba15[nba15["age"].between(lo, hi)]
        rows.append({
            "arm": "NBA_2015_24", "band": lbl,
            "rot15": round(((x["mpg"] >= 15) & (x["gp"] >= 30)).sum() / nls_n, 1),
            "start24": round(((x["mpg"] >= 24) & (x["gp"] >= 30)).sum() / nls_n, 1),
            "star_bpm2": round(((x["bpm"] >= 2.0) & (x["min"] >= 750)).sum() / nls_n, 1),
        })
    for arm in ["PX9r_MAIN", "OLD_MAIN", "AB_S3v2", "AB_P2v2"]:
        sa = s5[s5["arm"] == arm]
        nls = sa.groupby(["cell", "season"]).ngroups
        for lo, hi, lbl in bands:
            x = sa[sa["age"].between(lo, hi)]
            rows.append({
                "arm": arm, "band": lbl,
                "rot15": round(((x["mpg"] >= 15) & (x["gp"] >= 30)).sum() / nls, 1),
                "start24": round(((x["mpg"] >= 24) & (x["gp"] >= 30)).sum() / nls, 1),
                "star_bpm2": round(((x["bpm"] >= 2.0) & (x["min"] >= 750)).sum() / nls, 1),
            })
    p = pd.DataFrame(rows)
    print("-- Rotation (mpg>=15, gp>=30) per league-season by Age Band --")
    print(p.pivot(index="band", columns="arm", values="rot15").reindex([b[2] for b in bands])[["NBA_2015_24", "PX9r_MAIN", "OLD_MAIN", "AB_S3v2", "AB_P2v2"]].to_string())
    print("-- Starters (mpg>=24, gp>=30) per league-season by Age Band --")
    print(p.pivot(index="band", columns="arm", values="start24").reindex([b[2] for b in bands])[["NBA_2015_24", "PX9r_MAIN", "OLD_MAIN", "AB_S3v2", "AB_P2v2"]].to_string())
    print("-- Impact Stars (bpm>=2.0 & min>=750) per league-season by Age Band --")
    print(p.pivot(index="band", columns="arm", values="star_bpm2").reindex([b[2] for b in bands])[["NBA_2015_24", "PX9r_MAIN", "OLD_MAIN", "AB_S3v2", "AB_P2v2"]].to_string())

    # Check drafted prospect initial OVR/age distribution & 4-year growth by draft age (19 vs 20 vs 21 vs 22)
    print("\n-- Generated Draft Classes (sim_yr 1..10, real2026_37 vs random_2026_37 vs real2011_37) at DraftYear vs +4y (PX9r vs OLD) --")
    dr = df[(df["draftYear"] >= df["start"] + 1) & (df["draftYear"] <= df["start"] + 10) & (df["arm"].isin(["PX9r_MAIN", "OLD_MAIN"]))].copy()
    d0 = dr[dr["season"] == dr["draftYear"]].copy()
    d4 = dr[dr["season"] == dr["draftYear"] + 4][["arm", "cell", "pid", "ovr", "mpg"]].rename(columns={"ovr": "ovr4", "mpg": "mpg4"})
    dm = d0.merge(d4, on=["arm", "cell", "pid"], how="left")
    dm["d4"] = dm["ovr4"] - dm["ovr"]
    print(dm[dm["draftPick"].between(1, 60)].groupby(["cell", "arm", "age"]).agg(
        n=("pid", "count"), ovr0=("ovr", "mean"), pot0=("pot", "mean"), ovr4=("ovr4", "mean"),
        d4=("d4", "mean"), rot4=("mpg4", lambda s: (s >= 15).mean()), p60_4=("ovr4", lambda s: (s >= 60).mean()),
    ).round(2).to_string())


def sec3_peak_age_and_positions(df, nba):
    print("\n=== 3. PEAK AGE, POSITION BALANCE & 15-RATING SATURATION / DRIFT (2-cell) ===")
    c2 = df[df["cell"].isin(["real_2026_202637", "random_2026_37"])].copy()
    # Position balance (PG, SG, SF, PF, C) over time & across OVR tiers
    s_yr0 = c2[(c2["arm"] == "PX9r_MAIN") & (c2["sim_yr"] == 0) & (c2["ovr"] >= 50)]
    s_late = c2[(c2["sim_yr"] >= 10) & (c2["ovr"] >= 50)]
    print("-- Position Share (%) among OVR>=50 players: yr0 vs yr10-19 --")
    print("yr0 (real/rand):", (s_yr0.groupby("cell")["pos"].value_counts(normalize=True) * 100).round(1).unstack("pos").to_string())
    pos_l = (s_late.groupby("arm")["pos"].value_counts(normalize=True) * 100).round(1).unstack("pos").reindex(["PX9r_MAIN", "OLD_MAIN", "AB_S3v2", "AB_P2v2"])
    print("yr10-19 by arm:\n", pos_l.to_string())

    # Mean OVR & 60+ share by position group (G/W/B) in yr 10-19
    def pgrp(p):
        p0 = str(p).split("-")[0]
        return "G" if p0 in ("PG", "SG", "G") else ("B" if p0 in ("PF", "C", "FC") else "W")
    c2["pg"] = c2["pos"].map(pgrp)
    sl2 = c2[(c2["sim_yr"] >= 10) & (c2["ovr"] >= 50)]
    print("-- Mean OVR & 60+ Count by Pos Group (yr10-19, per ls) --")
    nls = sl2.groupby("arm").apply(lambda x: x.groupby(["cell", "season"]).ngroups, include_groups=False)
    for arm in ["PX9r_MAIN", "OLD_MAIN", "AB_S3v2", "AB_P2v2"]:
        sa = sl2[sl2["arm"] == arm]
        n = nls[arm]
        g = sa.groupby("pg").agg(mean_ovr=("ovr", "mean"), n50p=("ovr", "count"), n60p=("ovr", lambda s: (s >= 60).sum()))
        g["n50p"] /= n
        g["n60p"] /= n
        print(f"  {arm:10s}: " + " | ".join(f"{idx}:ovr={r['mean_ovr']:.1f},50+={r['n50p']:.1f},60+={r['n60p']:.1f}" for idx, r in g.iterrows()))

    # Peak Age & Career Length for drafted cohorts (draftYear start+1 .. start+7) followed >= 12 yrs
    print("\n-- Peak Age (Career Max OVR & Career Max BPM among rot15 players drafted yr 1-7) vs NBA --")
    dr = c2[(c2["draftYear"] >= c2["start"] + 1) & (c2["draftYear"] <= c2["start"] + 7)].copy()
    pk_rows = []
    # NBA 1995-2008 rookies (entered <=23, rot15 at least 1 yr)
    nba_r = nba[nba["season"].between(1995, 2008)].copy()
    nb_ent = nba_r.groupby("slug").agg(min_age=("age", "min"), min_s=("season", "min"))
    nb_slugs = nb_ent[nb_ent["min_age"] <= 23].index
    nb_c = nba[(nba["slug"].isin(nb_slugs)) & (nba["mpg"] >= 15) & (nba["gp"] >= 30)].copy()
    nb_pk = nb_c.sort_values("bpm", ascending=False).groupby("slug").first()
    nb_pk_v = nb_c.sort_values("vorp", ascending=False).groupby("slug").first()
    nb_st = nb_pk[nb_pk["bpm"] >= 2.0]
    pk_rows.append({
        "arm": "NBA_1995_08_rot", "n_rot": len(nb_pk),
        "pk_ovr_age": np.nan, "pk_bpm_age": round(float(nb_pk["age"].mean()), 2),
        "pk_vorp_age": round(float(nb_pk_v["age"].mean()), 2),
        "star_pk_age": round(float(nb_st["age"].mean()), 2), "n_star": len(nb_st),
    })
    for arm in ["PX9r_MAIN", "OLD_MAIN", "AB_S3v2", "AB_P2v2"]:
        sa = dr[dr["arm"] == arm]
        rot_ids = sa[(sa["mpg"] >= 15) & (sa["gp"] >= 30)][["cell", "pid"]].drop_duplicates()
        sar = sa.merge(rot_ids, on=["cell", "pid"])
        pk_o = sar.sort_values(["ovr", "age"], ascending=[False, True]).groupby(["cell", "pid"]).first()
        sar_m = sar[(sar["mpg"] >= 15) & (sar["gp"] >= 30)]
        pk_b = sar_m.sort_values(["bpm", "age"], ascending=[False, True]).groupby(["cell", "pid"]).first()
        pk_v = sar_m.sort_values(["vorp", "age"], ascending=[False, True]).groupby(["cell", "pid"]).first()
        st = pk_o[pk_o["ovr"] >= 60]
        pk_rows.append({
            "arm": arm, "n_rot": len(pk_o),
            "pk_ovr_age": round(float(pk_o["age"].mean()), 2),
            "pk_bpm_age": round(float(pk_b["age"].mean()), 2),
            "pk_vorp_age": round(float(pk_v["age"].mean()), 2),
            "star_pk_age": round(float(st["age"].mean()), 2), "n_star": len(st),
        })
    print(pd.DataFrame(pk_rows).to_string(index=False))

    # 15-Rating Mean & Ceiling/Floor Saturation by Age (yr 5-19)
    print("\n-- 15 Ratings Mean at Age 21, 27, 33, 39 (active ovr>=50, yr5-19, 2-cell) --")
    s5 = c2[(c2["sim_yr"] >= 5) & (c2["ovr"] >= 50) & (c2["arm"].isin(["PX9r_MAIN", "OLD_MAIN", "AB_S3v2", "AB_P2v2"]))]
    for age in [21, 27, 33, 39]:
        sa = s5[s5["age"] == age]
        print(f"Age {age} (n_px={len(sa[sa['arm']=='PX9r_MAIN'])}):")
        print(sa.groupby("arm")[["ovr"] + RATINGS15].mean().reindex(["PX9r_MAIN", "OLD_MAIN", "AB_S3v2", "AB_P2v2"]).round(1).to_string())


def sec4_team_competitive_ecology(df, tdf):
    print("\n=== 4. TEAM COMPETITIVE ECOLOGY (yr 5-19, matched 2-cell) ===")
    t2 = tdf[tdf["cell"].isin(["real_2026_202637", "random_2026_37"]) & (tdf["sim_yr"] >= 5)].copy()
    rows = []
    for arm in ["PX9r_MAIN", "OLD_MAIN", "A3_combo", "B_only", "AB_S3", "AB_S3v2", "AB_P2", "AB_P2v2"]:
        x = t2[t2["arm"] == arm]
        g = x.groupby(["cell", "season"])
        rows.append({
            "arm": arm,
            "wpct_sd": round(float(g["wpct"].std().mean()), 3),
            "top_w": round(float(g["won"].max().mean()), 1),
            "bot_w": round(float(g["won"].min().mean()), 1),
            "n_55w": round(float((x["won"] >= 55).sum() / g.ngroups), 2),
            "n_60w": round(float((x["won"] >= 60).sum() / g.ngroups), 2),
            "n_lt25w": round(float((x["won"] < 25).sum() / g.ngroups), 2),
        })
    print(pd.DataFrame(rows).to_string(index=False))

    # Bidirectional flows across ALL tiers (<40, 40-49, 50-54, 55-59, 60-64, 65+)
    print("\n-- Bidirectional Annual Transition Matrix Across OVR Tiers (yr 5-18, matched 2-cell) --")
    c2 = df[df["cell"].isin(["real_2026_202637", "random_2026_37"])].sort_values(["arm", "cell", "pid", "season"]).copy()
    g = c2.groupby(["arm", "cell", "pid"])
    c2["s1"] = g["season"].shift(-1) == c2["season"] + 1
    c2["ovr1"] = np.where(c2["s1"], g["ovr"].shift(-1), np.nan)
    c2 = c2[c2["sim_yr"].between(5, 18)].copy()
    c2["b0"] = pd.cut(c2["ovr"], [-1, 39, 49, 54, 59, 64, 100], labels=["<40", "40-49", "50-54", "55-59", "60-64", "65+"])
    c2["b1"] = np.where(c2["s1"], pd.cut(c2["ovr1"], [-1, 39, 49, 54, 59, 64, 100], labels=["<40", "40-49", "50-54", "55-59", "60-64", "65+"]).astype(str), "RET")
    for arm in ["PX9r_MAIN", "OLD_MAIN", "AB_S3v2", "AB_P2v2"]:
        sa = c2[c2["arm"] == arm]
        ct = pd.crosstab(sa["b0"], sa["b1"], normalize="index")
        cols = [c for c in ["<40", "40-49", "50-54", "55-59", "60-64", "65+", "RET"] if c in ct.columns]
        print(f"  [{arm}]")
        print((ct[cols] * 100).round(1).to_string())


if __name__ == "__main__":
    nba = pd.read_parquet(NBA_PATH)
    df, tdf = load_global()
    print(f"Loaded global dataset: {len(df)} player-seasons, {len(tdf)} team-seasons.")
    sec1_full_ovr_and_peak_tiers(df)
    sec2_young_and_draft_pipeline(df, nba)
    sec3_peak_age_and_positions(df, nba)
    sec4_team_competitive_ecology(df, tdf)
