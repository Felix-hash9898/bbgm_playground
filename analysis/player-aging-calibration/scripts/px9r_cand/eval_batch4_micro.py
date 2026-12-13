"""
Batch 4 Micro Career, Draft Pick, Archetype & Counterexample Audit:
Compares PX9r_MAIN, OLD_MAIN, AB_S3v2, AB_P2v2, V3_physA2, V3_mod, V3_clean2 on 3 paired 2026 cells.
"""
import glob
import gzip
import json
import os
import numpy as np
import pandas as pd

DIRS = ("/tmp/px9r-diag-data", "/tmp/px9r-cand-data", "/tmp/px9r-cand2-data", "/tmp/px9r-cand3-data", "/tmp/px9r-cand4-data", "/tmp/px9r-cand5-data")
ARMS = ["PX9r_MAIN", "OLD_MAIN", "AB_S3v2", "AB_P2v2", "V3_physA2", "V3_mod", "V3_clean2", "V3_gold1", "V3_gold2"]
CELLS = {("real", 2026, 202637, 20), ("real", 2026, 202673, 20), ("random", 2026, 37, 20)}
R15 = ["hgt", "stre", "spd", "jmp", "endu", "ins", "dnk", "ft", "fg", "tp", "oiq", "diq", "drb", "pss", "reb"]


def load_micro():
    rows = []
    seen = set()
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
            if arm not in ARMS or (mode, start, seed, years) not in CELLS:
                continue
            cell = f"{mode}_{start}_{seed}"
            for pl in d["players"]:
                st = {}
                for s in pl["stats"]:
                    sy = s["season"]
                    if start <= sy < start + years and not s.get("playoffs"):
                        a = st.setdefault(sy, {"gp": 0, "min": 0.0, "obpm_w": 0.0, "dbpm_w": 0.0, "ast": 0.0, "tov": 0.0, "fga": 0.0, "fta": 0.0, "tpa": 0.0, "fgaAtRim": 0.0, "pts": 0.0})
                        mn = float(s.get("min", 0) or 0)
                        a["gp"] += int(s.get("gp", 0) or 0)
                        a["min"] += mn
                        for k in ["ast", "tov", "fga", "fta", "tpa", "fgaAtRim", "pts"]:
                            a[k] += float(s.get(k, 0) or 0)
                        a["obpm_w"] += float(s.get("obpm", 0) or 0) * mn
                        a["dbpm_w"] += float(s.get("dbpm", 0) or 0) * mn
                by_s = {}
                for r in pl["ratings"]:
                    if start <= r["season"] < start + years:
                        by_s.setdefault(r["season"], []).append(r)
                for sn_y, rlist in by_s.items():
                    rl = rlist[-1]
                    a = st.get(sn_y)
                    gp = a["gp"] if a else 0
                    mn = a["min"] if a else 0.0
                    bpm = ((a["obpm_w"] + a["dbpm_w"]) / mn) if mn > 0 else np.nan
                    row = {
                        "arm": arm, "cell": cell, "start": start, "pid": pl["pid"], "name": pl.get("name", f"P{pl['pid']}"),
                        "born": pl["born"], "draftYear": pl["draft"]["year"], "draftPick": pl["draft"]["pick"], "draftPot": pl["draft"]["pot"],
                        "retiredYear": pl["retiredYear"], "season": sn_y, "sim_yr": sn_y - start, "age": sn_y - pl["born"],
                        "ovr": rl["ovr"], "pot": rl["pot"], "pos": rl["pos"],
                        "gp": gp, "min": mn, "mpg": mn / max(1, gp) if gp > 0 else 0.0, "bpm": bpm,
                        "ast36": 36.0 * a["ast"] / mn if mn > 0 else np.nan,
                        "tpar": a["tpa"] / a["fga"] if (a and a["fga"] > 0) else np.nan,
                        "rim_share": a["fgaAtRim"] / a["fga"] if (a and a["fga"] > 0) else np.nan,
                    }
                    for k in R15:
                        row[k] = rl.get(k, np.nan)
                    rows.append(row)
    return pd.DataFrame(rows).sort_values(["arm", "cell", "pid", "season"]).reset_index(drop=True)


def main():
    df = load_micro()
    print(f"Loaded Batch 4 micro: {len(df)} rows.")
    c2 = df[df["cell"].isin(["real_2026_202637", "random_2026_37"])].copy()

    # 1. Draft pick tiers (real_2026_37 + rand_2026_37, drafted yr 1-8)
    print("\n=== 1. DRAFT PICK TIERS (yr 1-8, real2026_37 + rand2026_37) ===")
    dr = c2[(c2["draftYear"] >= c2["start"] + 1) & (c2["draftYear"] <= c2["start"] + 8)].copy()
    pk = dr.groupby(["arm", "cell", "pid"]).agg(
        pick=("draftPick", "first"), dpot=("draftPot", "first"), peak=("ovr", "max"),
        n60=("ovr", lambda s: (s >= 60).sum()), n50=("ovr", lambda s: s.between(50, 59).sum()),
        rot=("mpg", lambda s: (s >= 15).sum()),
    ).reset_index()
    pk = pk[pk["pick"].between(1, 60)].copy()
    pk["tier"] = pd.cut(pk["pick"], [0, 5, 14, 30, 60], labels=["#1-5", "#6-14", "#15-30", "#31-60"])
    print(pk.groupby(["tier", "arm"], observed=True).agg(
        n=("pid", "count"), dpot=("dpot", "mean"), peak=("peak", "mean"),
        p60=("peak", lambda s: (s >= 60).mean()), p65=("peak", lambda s: (s >= 65).mean()),
        p70=("peak", lambda s: (s >= 70).mean()), yrs60=("n60", "mean"), yrs50=("n50", "mean"), rot=("rot", "mean"),
    ).round(2).to_string())

    # 2. Age-band Rotation (mpg>=15, gp>=30) across all 3 cells (note OLD only on 2 cells)
    print("\n=== 2. ROTATION (mpg>=15, gp>=30) BY AGE BAND (2-cell incl OLD_MAIN, yr 5-19) ===")
    s5 = c2[c2["sim_yr"] >= 5].copy()
    s5["ab"] = pd.cut(s5["age"], [18, 20, 22, 24, 27, 30, 33, 37, 60], labels=["19-20", "21-22", "23-24", "25-27", "28-30", "31-33", "34-37", "38+"])
    nls = s5.groupby("arm").apply(lambda x: x.groupby(["cell", "season"]).ngroups, include_groups=False)
    rot = s5[(s5["mpg"] >= 15) & (s5["gp"] >= 30)]
    print(rot.groupby(["arm", "ab"], observed=True).size().unstack("ab", fill_value=0).div(nls, axis=0).reindex(ARMS).round(1).to_string())

    # 3. 15-Rating Mean at Age 33 & Age 39 (2-cell, yr 5-19, ovr>=50) + 33-36 paired 3-yr deltas (3-cell, except OLD 2-cell)
    print("\n=== 3. 3-YR RATING DELTAS AT AGE 33-36 (ovr>=54) ===")
    n3 = df[["arm", "cell", "pid", "season", "ovr"] + R15].assign(season=lambda x: x["season"] - 3)
    m3 = df.merge(n3, on=["arm", "cell", "pid", "season"], suffixes=("", "_3"))
    d33 = m3[m3["age"].between(33, 36) & (m3["ovr"] >= 54) & (m3["sim_yr"] >= 1)]
    r_rows = []
    for arm in ARMS:
        sa = d33[d33["arm"] == arm]
        row = {"arm": arm, "n": len(sa)}
        for k in ["ovr", "stre", "spd", "jmp", "endu", "ins", "dnk", "ft", "fg", "tp", "oiq", "diq", "drb", "pss", "reb"]:
            row[k] = round(float((sa[f"{k}_3"] - sa[k]).mean()), 2)
        r_rows.append(row)
    print(pd.DataFrame(r_rows).to_string(index=False))

    # 4. Counterexample Hunt (3-cell, except OLD 2-cell)
    print("\n=== 4. COUNTEREXAMPLE HUNT (prime collapses & 38+ zombies) ===")
    n2 = df[["arm", "cell", "pid", "season", "ovr", "spd", "jmp", "tp", "bpm"]].assign(season=lambda x: x["season"] - 2)
    m2 = df.merge(n2, on=["arm", "cell", "pid", "season"], suffixes=("", "_2"))
    m2["d2"] = m2["ovr_2"] - m2["ovr"]
    pr = m2[m2["age"].between(27, 33) & (m2["ovr"] >= 62) & (m2["sim_yr"] >= 1)]
    for arm in ARMS:
        sa = pr[pr["arm"] == arm]
        print(f"  27-33 >=62 2y drop [{arm:9s}]: n={len(sa):4d}, mean={sa['d2'].mean():.2f}, p<=-6={(sa['d2']<=-6).mean():.3f}, p<=-8={(sa['d2']<=-8).mean():.3f}, min={int(sa['d2'].min())}")
    g38 = df[(df["age"] >= 38) & (df["sim_yr"] >= 5) & (df["gp"] >= 30)]
    for arm in ARMS:
        sa = g38[g38["arm"] == arm]
        r15 = sa[sa["mpg"] >= 15]
        s24 = sa[sa["mpg"] >= 24]
        print(f"  38+ rot15/start24 [{arm:9s}]: rot15={len(r15):4d}, start24={len(s24):3d}, 60+={int((sa['ovr']>=60).sum()):3d}, max_age_rot15={int(r15['age'].max()) if len(r15) else 0}, spd_m={r15['spd'].mean():.1f}, oiq_m={r15['oiq'].mean():.1f}")
    for arm in ["V3_gold1", "V3_gold2", "V3_clean2"]:
        ex = g38[(g38["arm"] == arm) & (g38["mpg"] >= 24)].sort_values(["age", "ovr"], ascending=False).head(4)
        print(f"  Sample {arm} 38+ starters:")
        for _, r in ex.iterrows():
            print(f"    {r['cell']} {r['name']} ({r['pos']}): age {int(r['age'])}, OVR {int(r['ovr'])}, mpg {r['mpg']:.1f}, bpm {r['bpm']:.1f}, spd {int(r['spd'])}, oiq {int(r['oiq'])}, tp {int(r['tp'])}")

    # 5. Concrete Paired Real-2026 Trajectories (same pid across PX9r, AB_S3v2, AB_P2v2, V3_clean2, OLD)
    print("\n=== 5. PAIRED REAL-2026 TRAJECTORIES (real_2026_202637) ===")
    r37 = df[df["cell"] == "real_2026_202637"]
    for label, pid in [("YoungStar_25", 168), ("PrimeStar_31", 395), ("MidRole_25", 485), ("Vet_32", 15)]:
        print(f"\n  [{label} pid={pid}]")
        for arm in ["PX9r_MAIN", "AB_S3v2", "AB_P2v2", "V3_gold1", "V3_gold2", "V3_clean2", "OLD_MAIN"]:
            tr = r37[(r37["arm"] == arm) & (r37["pid"] == pid)].sort_values("age")
            pts = [f"{int(r['age'])}:{int(r['ovr'])}({r['mpg']:.0f}m,sp{int(r['spd'])},iq{int(r['oiq'])},tp{int(r['tp'])})"
                   for _, r in tr.iterrows() if int(r["sim_yr"]) % 2 == 0 or int(r["age"]) >= 36]
            print(f"    {arm:10s}: " + " -> ".join(pts))


if __name__ == "__main__":
    main()
