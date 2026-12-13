"""
Deep Stratified Micro Career & Counterexample Audit across 80 Existing Archives.
Compares PX9r_MAIN, OLD_MAIN, A3_combo, B_only, AB_S3, AB_S3v2, AB_P2, AB_P2v2 on:
1. Full 15-rating + GameSim box trajectories across Tiers x Positions x Archetypes
2. Paired real-player & generated-prospect career comparisons (exact same pid across arms)
3. Systematic Counterexample Hunt (prime collapses, 38+ zombies, 10yr 50-59 lifers, shooter/skill inversions)
"""
import glob
import gzip
import json
import os
import numpy as np
import pandas as pd

DIRS = ("/tmp/px9r-diag-data", "/tmp/px9r-cand-data", "/tmp/px9r-cand2-data", "/tmp/px9r-cand3-data")
ARMS = ["PX9r_MAIN", "OLD_MAIN", "A3_combo", "B_only", "AB_S3", "AB_S3v2", "AB_P2", "AB_P2v2"]
RATINGS15 = ["hgt", "stre", "spd", "jmp", "endu", "ins", "dnk", "ft", "fg", "tp", "oiq", "diq", "drb", "pss", "reb"]


def load_micro_cells(cells=(("real", 2026, 202637, 20), ("real", 2026, 202673, 20), ("random", 2026, 37, 20))):
    rows = []
    seen = set()
    target_cells = set(cells)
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
            if arm not in ARMS or (mode, start, seed, years) not in target_cells:
                continue
            snap_map = {}
            for pid, tid, amt, exp, inj_g in d["openingMarket"]:
                snap_map[(pid, start)] = (tid, amt)
            for sn in d["snapshots"]:
                for pid, tid, amt, exp, inj_g in sn["market"]:
                    snap_map[(pid, sn["season"])] = (tid, amt)
            for pl in d["players"]:
                st = {}
                for s in pl["stats"]:
                    sy = s["season"]
                    if start <= sy < start + years and not s.get("playoffs"):
                        a = st.setdefault(sy, {
                            "gp": 0, "min": 0.0, "pts": 0.0, "fga": 0.0, "fta": 0.0, "ft": 0.0,
                            "tp": 0.0, "tpa": 0.0, "ast": 0.0, "tov": 0.0, "orb": 0.0, "drb": 0.0,
                            "stl": 0.0, "blk": 0.0, "pf": 0.0, "fgaAtRim": 0.0, "fgaMidRange": 0.0,
                            "obpm_w": 0.0, "dbpm_w": 0.0, "vorp": 0.0,
                        })
                        mn = float(s.get("min", 0) or 0)
                        a["gp"] += int(s.get("gp", 0) or 0)
                        a["min"] += mn
                        for k in ["pts", "fga", "fta", "ft", "tp", "tpa", "ast", "tov", "orb", "drb",
                                  "stl", "blk", "pf", "fgaAtRim", "fgaMidRange", "vorp"]:
                            a[k] += float(s.get(k, 0) or 0)
                        a["obpm_w"] += float(s.get("obpm", 0) or 0) * mn
                        a["dbpm_w"] += float(s.get("dbpm", 0) or 0) * mn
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
                    fga = a["fga"] if a else 0.0
                    fta = a["fta"] if a else 0.0
                    tpa = a["tpa"] if a else 0.0
                    tov = a["tov"] if a else 0.0
                    tsa = fga + 0.44 * fta
                    plays = fga + 0.44 * fta + tov
                    m_safe = mn if mn > 0 else np.nan
                    obpm = (a["obpm_w"] / mn) if mn > 0 else np.nan
                    dbpm = (a["dbpm_w"] / mn) if mn > 0 else np.nan
                    row = {
                        "arm": arm, "mode": mode, "start": start, "seed": seed,
                        "cell": f"{mode}_{start}_{seed}",
                        "pid": pl["pid"], "name": pl.get("name", f"P{pl['pid']}"),
                        "born": pl["born"], "draftYear": pl["draft"]["year"],
                        "draftPick": pl["draft"]["pick"], "draftPot": pl["draft"]["pot"],
                        "retiredYear": pl["retiredYear"],
                        "season": sn_y, "sim_yr": sn_y - start, "age": sn_y - pl["born"],
                        "ovr": rl["ovr"], "pot": rl["pot"], "pos": rl["pos"],
                        "tid_snap": tid_snap, "salary": amt,
                        "gp": gp, "min": mn,
                        "mpg": mn / max(1, gp) if gp > 0 else 0.0,
                        "obpm": obpm, "dbpm": dbpm,
                        "bpm": (obpm + dbpm) if (pd.notna(obpm) and pd.notna(dbpm)) else np.nan,
                        "vorp": a["vorp"] if a else 0.0,
                        "pts36": 36.0 * a["pts"] / m_safe if a else np.nan,
                        "ast36": 36.0 * a["ast"] / m_safe if a else np.nan,
                        "tov100": 100.0 * tov / plays if (a and plays > 0) else np.nan,
                        "ts": a["pts"] / (2.0 * tsa) if (a and tsa > 0) else np.nan,
                        "tp_pct": a["tp"] / tpa if (a and tpa > 0) else np.nan,
                        "tpar": tpa / fga if (a and fga > 0) else np.nan,
                        "rim_share": a["fgaAtRim"] / fga if (a and fga > 0) else np.nan,
                        "mid_share": a["fgaMidRange"] / fga if (a and fga > 0) else np.nan,
                        "stl36": 36.0 * a["stl"] / m_safe if a else np.nan,
                        "blk36": 36.0 * a["blk"] / m_safe if a else np.nan,
                        "reb36": 36.0 * (a["orb"] + a["drb"]) / m_safe if a else np.nan,
                    }
                    for rname in RATINGS15:
                        row[rname] = rl.get(rname, np.nan)
                    rows.append(row)
    df = pd.DataFrame(rows)
    return df.sort_values(["arm", "cell", "pid", "season"]).reset_index(drop=True)


def add_career_meta(df):
    # Compute per-career summary within our 20y window
    g = df.groupby(["arm", "cell", "pid"])
    meta = g.agg(
        min_sim_yr=("sim_yr", "min"),
        max_sim_yr=("sim_yr", "max"),
        entry_age=("age", "min"),
        last_obs_age=("age", "max"),
        peak_ovr=("ovr", "max"),
        n_50_59=("ovr", lambda s: int(((s >= 50) & (s <= 59)).sum())),
        n_60p=("ovr", lambda s: int((s >= 60).sum())),
    ).reset_index()
    rot = df[(df["mpg"] >= 15) & (df["gp"] >= 30)].groupby(["arm", "cell", "pid"])["age"].max().rename("last_rot15_age")
    meta = meta.merge(rot, on=["arm", "cell", "pid"], how="left")
    # Position group
    def pgrp(pos):
        p0 = str(pos).split("-")[0]
        if p0 in ("PG", "SG", "G"):
            return "G"
        if p0 in ("PF", "C", "FC"):
            return "B"
        return "W"
    first_pos = g.first()["pos"].map(pgrp).rename("pgrp")
    meta = meta.merge(first_pos, on=["arm", "cell", "pid"], how="left")
    return df.merge(meta, on=["arm", "cell", "pid"], how="left")


def section_1_paired_real2026_stars_and_tiers(df):
    print("=== 1. PAIRED REAL-2026 COHORT (sim_yr=0 in real_2026_202637, same pid tracked across arms) ===")
    r37 = df[df["cell"] == "real_2026_202637"].copy()
    y0 = r37[r37["sim_yr"] == 0][["arm", "pid", "name", "age", "ovr", "pos"]].drop_duplicates(["arm", "pid"])
    px0 = y0[y0["arm"] == "PX9r_MAIN"].copy()
    px0["tier0"] = pd.cut(px0["ovr"], [0, 49, 57, 64, 69, 99], labels=["<50", "50-57", "58-64", "65-69", "70+"])
    px0["age0_g"] = pd.cut(px0["age"], [17, 23, 27, 31, 35, 50], labels=["<=23", "24-27", "28-31", "32-35", "36+"])

    r37m = r37.merge(px0[["pid", "tier0", "age0_g", "ovr", "age"]].rename(columns={"ovr": "ovr0", "age": "age0"}), on="pid", how="inner")

    # How do age 24-27 / 28-31 / 32-35 tiers fare over yr 4, yr 8, yr 12?
    for ag in ["<=23", "24-27", "28-31", "32-35"]:
        print(f"\n-- Entry Age {ag} in real_2026_202637 by Tier0: Mean OVR & Active(rot15) Fraction at +4y / +8y --")
        rows = []
        sub = r37m[r37m["age0_g"] == ag]
        for t in ["50-57", "58-64", "65-69", "70+"]:
            st = sub[sub["tier0"] == t]
            n_base = st[st["sim_yr"] == 0]["pid"].nunique()
            if n_base < 3:
                continue
            for arm in ["PX9r_MAIN", "OLD_MAIN", "A3_combo", "B_only", "AB_S3v2", "AB_P2v2"]:
                sa = st[st["arm"] == arm]
                s4 = sa[sa["sim_yr"] == 4]
                s8 = sa[sa["sim_yr"] == 8]
                rows.append({
                    "tier0": t, "n0": n_base, "arm": arm,
                    "ovr_y0": round(float(sa[sa["sim_yr"] == 0]["ovr"].mean()), 1),
                    "ovr_y4": round(float(s4["ovr"].mean()), 1) if len(s4) else np.nan,
                    "rot15_y4": round(float(((s4["mpg"] >= 15) & (s4["gp"] >= 30)).sum() / n_base), 2),
                    "bpm_y4": round(float(s4[s4["mpg"] >= 15]["bpm"].mean()), 2) if (s4["mpg"] >= 15).any() else np.nan,
                    "ovr_y8": round(float(s8["ovr"].mean()), 1) if len(s8) else np.nan,
                    "rot15_y8": round(float(((s8["mpg"] >= 15) & (s8["gp"] >= 30)).sum() / n_base), 2),
                    "ge60_y4": int((s4["ovr"] >= 60).sum()),
                    "ge60_y8": int((s8["ovr"] >= 60).sum()),
                })
        print(pd.DataFrame(rows).to_string(index=False))


def section_2_all15_ratings_and_style(df):
    print("\n=== 2. ALL 15 RATINGS & GAMESIM DELTAS BY AGE BAND & ARCHETYPE (3 cells combined) ===")
    # Pair consecutive 3-year non-overlapping windows (t -> t+3) for active players (ovr_t >= 50)
    d = df.copy()
    n3 = d[["arm", "cell", "pid", "season", "ovr", "mpg", "gp"] + RATINGS15 + ["pts36", "ts", "tpar", "rim_share", "mid_share", "ast36", "tov100", "stl36", "blk36", "obpm", "dbpm", "bpm"]].copy()
    n3["season"] = n3["season"] - 3
    m = d.merge(n3, on=["arm", "cell", "pid", "season"], suffixes=("", "_3"))
    m = m[(m["ovr"] >= 54) & (m["sim_yr"] >= 1)].copy()
    m["age_b"] = pd.cut(m["age"], [18, 24, 28, 32, 36, 45], labels=["<=24", "25-28", "29-32", "33-36", "37+"])

    # Classify archetype at time t
    def arch(r):
        if r["pgrp"] == "G":
            return "G-Shooter" if r["tp"] >= r["pss"] else "G-Playmaker"
        if r["pgrp"] == "B":
            return "B-Stretch" if r["tp"] >= 48 else "B-RimBig"
        return "W-3&D" if r["tp"] >= 55 else "W-Slasher"
    m["arch"] = m.apply(arch, axis=1)

    for b in ["29-32", "33-36", "37+"]:
        print(f"\n-- 3-yr Rating Change (t -> t+3, entry OVR>=54) for Age {b} --")
        sb = m[m["age_b"] == b]
        cols = ["ovr"] + ["stre", "spd", "jmp", "endu", "ins", "dnk", "ft", "fg", "tp", "oiq", "diq", "drb", "pss", "reb"]
        res = []
        for arm in ["PX9r_MAIN", "OLD_MAIN", "A3_combo", "B_only", "AB_S3", "AB_S3v2", "AB_P2", "AB_P2v2"]:
            sa = sb[sb["arm"] == arm]
            row = {"arm": arm, "n": len(sa)}
            for c in cols:
                row[c] = round(float((sa[f"{c}_3"] - sa[c]).mean()), 2)
            res.append(row)
        print(pd.DataFrame(res).to_string(index=False))

    print("\n-- 3-yr GameSim Box Change (t -> t+3, mpg>=15 & gp>=30 at both t and t+3) for Age 31-35 by Archetype --")
    g31 = m[m["age"].between(31, 35) & (m["mpg"] >= 15) & (m["gp"] >= 30) & (m["mpg_3"] >= 15) & (m["gp_3"] >= 30)]
    bcols = ["ovr", "tp", "spd", "tpar", "rim_share", "mid_share", "ts", "tov100", "ast36", "stl36", "blk36", "obpm", "dbpm", "bpm", "mpg"]
    for ar in ["G-Playmaker", "G-Shooter", "W-3&D", "W-Slasher", "B-Stretch", "B-RimBig"]:
        print(f"  [Archetype: {ar}]")
        sar = g31[g31["arch"] == ar]
        rows = []
        for arm in ["PX9r_MAIN", "OLD_MAIN", "AB_S3v2", "AB_P2v2"]:
            sa = sar[sar["arm"] == arm]
            row = {"arm": arm, "n": len(sa)}
            for c in bcols:
                val = (sa[f"{c}_3"] - sa[c]).mean()
                row[c] = round(float(val), 3) if c in ("tpar", "rim_share", "mid_share", "ts") else round(float(val), 2)
            rows.append(row)
        print(pd.DataFrame(rows).to_string(index=False))


def section_3_counterexample_hunt(df):
    print("\n=== 3. SYSTEMATIC COUNTEREXAMPLE HUNT (across all 3 cells) ===")
    # A. Prime Collapse: age 27-33 with ovr_t >= 62 dropping >= 8 OVR in 2 years
    d = df.copy()
    n2 = d[["arm", "cell", "pid", "season", "ovr", "spd", "jmp", "tp", "oiq", "bpm", "mpg"]].copy()
    n2["season"] = n2["season"] - 2
    m2 = d.merge(n2, on=["arm", "cell", "pid", "season"], suffixes=("", "_2"))
    m2["d2"] = m2["ovr_2"] - m2["ovr"]

    print("\n-- 3A. Prime/Peak Collapse Rates (ovr_t >= 62 at age 27-33 -> 2yr drop) --")
    pr = m2[m2["age"].between(27, 33) & (m2["ovr"] >= 62) & (m2["sim_yr"] >= 1)]
    c_rows = []
    for arm in ARMS:
        sa = pr[pr["arm"] == arm]
        c_rows.append({
            "arm": arm, "n": len(sa),
            "mean_d2": round(float(sa["d2"].mean()), 2),
            "p_drop6p": round(float((sa["d2"] <= -6).mean()), 3),
            "p_drop8p": round(float((sa["d2"] <= -8).mean()), 3),
            "p_drop10p": round(float((sa["d2"] <= -10).mean()), 3),
            "worst_d2": int(sa["d2"].min()) if len(sa) else 0,
        })
    print(pd.DataFrame(c_rows).to_string(index=False))

    # Print worst AB_P2v2 / AB_S3v2 prime collapses vs PX9r_MAIN & OLD_MAIN
    for arm in ["AB_P2v2", "AB_S3v2", "OLD_MAIN"]:
        bad = pr[(pr["arm"] == arm) & (pr["d2"] <= -9)].sort_values("d2").head(5)
        print(f"  Worst {arm} age 27-33 2yr collapses:")
        for _, r in bad.iterrows():
            print(f"    {r['cell']} {r['name']} (pid={r['pid']}): age {int(r['age'])}->{int(r['age'])+2}, OVR {int(r['ovr'])}->{int(r['ovr_2'])} (d={int(r['d2'])}), spd {int(r['spd'])}->{int(r['spd_2'])}, jmp {int(r['jmp'])}->{int(r['jmp_2'])}, tp {int(r['tp'])}->{int(r['tp_2'])}, bpm {r['bpm']:.1f}->{r['bpm_2']:.1f}")

    # B. Geriatric Zombies (age >= 38, mpg >= 20, gp >= 30)
    print("\n-- 3B. Geriatric Rotation / Starter Cases (age >= 38, sim_yr >= 5, gp >= 30) --")
    g38 = df[(df["age"] >= 38) & (df["sim_yr"] >= 5) & (df["gp"] >= 30)].copy()
    z_rows = []
    for arm in ARMS:
        sa = g38[g38["arm"] == arm]
        z_rows.append({
            "arm": arm,
            "rot15_38p": int((sa["mpg"] >= 15).sum()),
            "start24_38p": int((sa["mpg"] >= 24).sum()),
            "ovr60_38p": int((sa["ovr"] >= 60).sum()),
            "max_age_rot15": int(sa[sa["mpg"] >= 15]["age"].max()) if (sa["mpg"] >= 15).any() else 0,
            "mean_spd_rot15": round(float(sa[sa["mpg"] >= 15]["spd"].mean()), 1) if (sa["mpg"] >= 15).any() else np.nan,
            "mean_oiq_rot15": round(float(sa[sa["mpg"] >= 15]["oiq"].mean()), 1) if (sa["mpg"] >= 15).any() else np.nan,
        })
    print(pd.DataFrame(z_rows).to_string(index=False))

    for arm in ["AB_P2v2", "AB_S3v2"]:
        ex38 = g38[(g38["arm"] == arm) & (g38["mpg"] >= 24)].sort_values(["age", "ovr"], ascending=False).head(5)
        print(f"  Remaining {arm} 38+ starters (mpg>=24):")
        for _, r in ex38.iterrows():
            print(f"    {r['cell']} {r['name']} (pid={r['pid']}, {r['pos']}): age {int(r['age'])}, OVR {int(r['ovr'])}, mpg {r['mpg']:.1f}, bpm {r['bpm']:.1f}, spd {int(r['spd'])}, jmp {int(r['jmp'])}, tp {int(r['tp'])}, oiq {int(r['oiq'])}, diq {int(r['diq'])}")

    # C. Stuck 50-59 Lifers (sim_yr >= 1 entry in 50-59, or draftees peaking 50-59 with n_50_59 >= 9)
    print("\n-- 3C. 50-59 Tenured Lifers (entry sim_yr 1..8, observed >= 10 yrs): count with n_50_59 >= 8 and >= 10 --")
    co = df[(df["min_sim_yr"].between(1, 8)) & (df["max_sim_yr"] >= 18)].drop_duplicates(["arm", "cell", "pid"])
    l_rows = []
    for arm in ARMS:
        sa = co[co["arm"] == arm]
        had50 = sa[sa["n_50_59"] >= 1]
        l_rows.append({
            "arm": arm, "n_had50": len(had50),
            "n_ge8y": int((had50["n_50_59"] >= 8).sum()),
            "pct_ge8y": round(float((had50["n_50_59"] >= 8).mean()), 3) if len(had50) else 0,
            "n_ge10y": int((had50["n_50_59"] >= 10).sum()),
            "pct_ge10y": round(float((had50["n_50_59"] >= 10).mean()), 3) if len(had50) else 0,
            "never_60_ge8y": int(((had50["n_50_59"] >= 8) & (had50["n_60p"] == 0)).sum()),
        })
    print(pd.DataFrame(l_rows).to_string(index=False))

    # D. Paired concrete trajectories of 4 archetypes in real_2026_37 & random_2026_37
    print("\n=== 4. CONCRETE PAIRED TRAJECTORIES (same pid across PX9r_MAIN vs AB_S3v2 vs AB_P2v2 vs OLD_MAIN) ===")
    # Pick 1 young rising star, 1 28-30 prime star, 1 23yo 54 OVR stuck 50-59 role player, 1 athletic slasher vs 3PT shooter
    r37 = df[df["cell"] == "real_2026_202637"]
    px_y0 = r37[(r37["arm"] == "PX9r_MAIN") & (r37["sim_yr"] == 0)]
    picks = []
    # Pick top star age 25-27, prime star age 29-31, 3pt wing age 27-29, role player age 23-24 ovr 52-55
    for label, cond in [
        ("YoungStar_25_27", px_y0["age"].between(25, 27) & (px_y0["ovr"] >= 68)),
        ("PrimeStar_29_31", px_y0["age"].between(29, 31) & (px_y0["ovr"] >= 66)),
        ("MidRole_23_25", px_y0["age"].between(23, 25) & px_y0["ovr"].between(52, 55)),
        ("Vet_32_34", px_y0["age"].between(32, 34) & (px_y0["ovr"] >= 60)),
    ]:
        cands = px_y0[cond].sort_values("ovr", ascending=False)
        if len(cands):
            picks.append((label, int(cands.iloc[0]["pid"]), cands.iloc[0]["name"]))
    for label, pid, name in picks:
        print(f"\n  [{label}: {name} (pid={pid})]")
        for arm in ["PX9r_MAIN", "AB_S3v2", "AB_P2v2", "OLD_MAIN"]:
            tr = r37[(r37["arm"] == arm) & (r37["pid"] == pid)].sort_values("age")
            pts = []
            for _, r in tr.iterrows():
                if int(r["sim_yr"]) % 2 == 0 or int(r["age"]) >= 36:
                    pts.append(f"{int(r['age'])}:{int(r['ovr'])}({r['mpg']:.0f}m,tp{int(r['tp'])},sp{int(r['spd'])},iq{int(r['oiq'])})")
            print(f"    {arm:10s}: " + " -> ".join(pts))


if __name__ == "__main__":
    df = load_micro_cells()
    print(f"Loaded micro cells: {len(df)} player-seasons.")
    df = add_career_meta(df)
    section_1_paired_real2026_stars_and_tiers(df)
    section_2_all15_ratings_and_style(df)
    section_3_counterexample_hunt(df)
