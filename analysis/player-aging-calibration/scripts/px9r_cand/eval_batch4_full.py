"""
Comprehensive Batch 4 Full-Engine Evaluation (V3_physA2, V3_mod, V3_clean2 vs PX9r_MAIN, OLD_MAIN, AB_S3v2, AB_P2v2).
Evaluates on EXACT matched cell pools (3-cell, 5-cell with OLD_MAIN, 6-cell with V3 + PX9r + real_2011) + per-archive outputs.
"""
import glob
import gzip
import json
import os
import sys
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import audit_comprehensive as ac

ALL_DIRS = ("/tmp/px9r-diag-data", "/tmp/px9r-cand-data", "/tmp/px9r-cand2-data", "/tmp/px9r-cand3-data", "/tmp/px9r-cand4-data", "/tmp/px9r-cand5-data", "/tmp/px9r-cand6-data")
ARMS = ["PX9r_MAIN", "OLD_MAIN", "AB_S3v2", "AB_P2v2", "V3_physA2", "V3_mod", "V3_clean2", "V3_gold1", "V3_gold2", "Gold2_NoRelRaw", "Gold2_NoRel58", "V3_gold2_sig20", "V3_gold2_sigW"]
RATINGS15 = ["hgt", "stre", "spd", "jmp", "endu", "ins", "dnk", "ft", "fg", "tp", "oiq", "diq", "drb", "pss", "reb"]

CELLS_3 = {("real", 2026, 202637, 20), ("real", 2026, 202673, 20), ("random", 2026, 37, 20)}
CELLS_5_OLD = {("real", 2026, 202637, 20), ("real", 2026, 202659, 20), ("random", 2026, 37, 20), ("random", 2026, 59, 20), ("real", 2011, 201137, 20)}
CELLS_6_V3 = CELLS_5_OLD | {("real", 2026, 202673, 20)}


def filter_cells(df, cells):
    mask = pd.Series(False, index=df.index)
    for m, st, sd, yr in cells:
        mask |= (df["mode"] == m) & (df["start"] == st) & (df["seed"] == sd) & (df["years"] == yr)
    return df[mask].copy()


def load_all_with_r15():
    # Reuse audit_comprehensive loader for all 21 GameSim channels + market/teamSeasons, then merge extra 8 ratings cleanly if needed
    nba = ac.load_nba_g9()
    p_rows, t_rows = [], []
    seen = set()
    all_cells = CELLS_3 | CELLS_6_V3 | {("real", 2026, 202691, 20), ("random", 2026, 91, 20)}
    for ddir in ALL_DIRS:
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
            if arm not in ARMS or (mode, start, seed, years) not in all_cells:
                continue
            snap_map = {(pid, start): (tid, amt, exp) for pid, tid, amt, exp, _ in d["openingMarket"]}
            for sn in d["snapshots"]:
                for pid, tid, amt, exp, _ in sn["market"]:
                    snap_map[(pid, sn["season"])] = (tid, amt, exp)
            tg_map = {}
            for ts in d["teamSeasons"]:
                if ts.get("playoffs"):
                    continue
                s = ts["season"]
                if start <= s < start + years:
                    w, l = ts.get("won", 0), ts.get("lost", 0)
                    tg_map[(s, ts["tid"])] = max(1, w + l)
                    t_rows.append({"arm": arm, "cell": f"{mode}_{start}_{seed}", "mode": mode, "start": start, "seed": seed, "years": years, "season": s, "sim_yr": s - start, "tid": ts["tid"], "won": w, "lost": l, "wpct": w / max(1, w + l)})
            for pl in d["players"]:
                st = {}
                for s in pl["stats"]:
                    sy = s["season"]
                    if start <= sy < start + years and not s.get("playoffs"):
                        a = st.setdefault(sy, {
                            "gp": 0, "min": 0.0, "pts": 0.0, "fga": 0.0, "fta": 0.0, "ft": 0.0,
                            "tp": 0.0, "tpa": 0.0, "ast": 0.0, "tov": 0.0, "orb": 0.0, "drb": 0.0,
                            "stl": 0.0, "blk": 0.0, "pf": 0.0, "fgAtRim": 0.0, "fgaAtRim": 0.0,
                            "fgMidRange": 0.0, "fgaMidRange": 0.0, "fgaLowPost": 0.0,
                            "obpm_w": 0.0, "dbpm_w": 0.0, "vorp": 0.0, "last_tid": s.get("tid", -1),
                        })
                        mn = float(s.get("min", 0) or 0)
                        a["gp"] += int(s.get("gp", 0) or 0)
                        a["min"] += mn
                        for k in ["pts", "fga", "fta", "ft", "tp", "tpa", "ast", "tov", "orb", "drb",
                                  "stl", "blk", "pf", "fgAtRim", "fgaAtRim", "fgMidRange", "fgaMidRange", "fgaLowPost", "vorp"]:
                            a[k] += float(s.get(k, 0) or 0)
                        a["obpm_w"] += float(s.get("obpm", 0) or 0) * mn
                        a["dbpm_w"] += float(s.get("dbpm", 0) or 0) * mn
                        a["last_tid"] = s.get("tid", a["last_tid"])
                by_s = {}
                for r in pl["ratings"]:
                    if start <= r["season"] < start + years:
                        by_s.setdefault(r["season"], []).append(r)
                for sn_y, rlist in by_s.items():
                    rl = rlist[-1]
                    tid_snap, amt, exp = snap_map.get((pl["pid"], sn_y), (None, 0, sn_y))
                    a = st.get(sn_y)
                    gp = a["gp"] if a else 0
                    mn = a["min"] if a else 0.0
                    tg = tg_map.get((sn_y, a["last_tid"] if a else -1), 82)
                    mp82 = mn * 82.0 / max(1, tg)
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
                        "arm": arm, "mode": mode, "start": start, "seed": seed, "years": years,
                        "cell": f"{mode}_{start}_{seed}",
                        "pid": pl["pid"], "name": pl.get("name", f"P{pl['pid']}"), "born": pl["born"],
                        "draftYear": pl["draft"]["year"], "draftPick": pl["draft"]["pick"], "draftPot": pl["draft"]["pot"],
                        "retiredYear": pl["retiredYear"], "season": sn_y, "sim_yr": sn_y - start,
                        "age": sn_y - pl["born"], "ovr": rl["ovr"], "pot": rl["pot"], "pos": rl["pos"],
                        "tid_snap": tid_snap, "salary": amt, "gp": gp, "min": mn, "mp82": mp82,
                        "min_g": mn / max(1, gp) if gp > 0 else 0.0,
                        "mpg": mn / max(1, gp) if gp > 0 else 0.0,
                        "obpm": obpm, "dbpm": dbpm,
                        "bpm": (obpm + dbpm) if (pd.notna(obpm) and pd.notna(dbpm)) else np.nan,
                        "vorp": a["vorp"] if a else 0.0,
                        "pts36": 36.0 * a["pts"] / m_safe if a else np.nan,
                        "ast36": 36.0 * a["ast"] / m_safe if a else np.nan,
                        "tov36": 36.0 * tov / m_safe if a else np.nan,
                        "tov100": 100.0 * tov / plays if (a and plays > 0) else np.nan,
                        "orb36": 36.0 * a["orb"] / m_safe if a else np.nan,
                        "drb36": 36.0 * a["drb"] / m_safe if a else np.nan,
                        "stl36": 36.0 * a["stl"] / m_safe if a else np.nan,
                        "blk36": 36.0 * a["blk"] / m_safe if a else np.nan,
                        "pf36": 36.0 * a["pf"] / m_safe if a else np.nan,
                        "ts": a["pts"] / (2.0 * tsa) if (a and tsa > 0) else np.nan,
                        "fts100": 100.0 * a["ft"] / fta if (a and fta > 0) else np.nan,
                        "tp_pct": a["tp"] / tpa if (a and tpa > 0) else np.nan,
                        "tpar": tpa / fga if (a and fga > 0) else np.nan,
                        "ftr": fta / fga if (a and fga > 0) else np.nan,
                        "plays36": 36.0 * plays / m_safe if a else np.nan,
                        "rim_share": a["fgaAtRim"] / fga if (a and fga > 0) else np.nan,
                        "mid_share": a["fgaMidRange"] / fga if (a and fga > 0) else np.nan,
                    }
                    for rk in RATINGS15:
                        row[rk] = rl.get(rk, np.nan)
                    p_rows.append(row)
    df = pd.DataFrame(p_rows)
    tdf = pd.DataFrame(t_rows)
    df["key"] = df["arm"] + "_" + df["cell"] + "_" + df["pid"].astype(str)
    df["lg"] = df["arm"] + "_" + df["cell"] + "_" + df["season"].astype(str)
    return df.sort_values(["arm", "cell", "pid", "season"]).reset_index(drop=True), tdf, nba


def run_suite(df, tdf, nba, cells, arms, label):
    sub = filter_cells(df, cells)
    sub = sub[sub["arm"].isin(arms)].copy()
    tsub = filter_cells(tdf, cells)
    tsub = tsub[tsub["arm"].isin(arms)].copy()
    print(f"\n======================================================================")
    print(f"POOL: {label} | arms={arms} | rows={len(sub)}")
    print(f"======================================================================")

    # 1. Full OVR histogram + yr15-19 2026 drift + Age x OVR
    s5 = sub[sub["sim_yr"] >= 5].copy()
    s5["ob"] = pd.cut(s5["ovr"], [-1, 39, 49, 54, 59, 64, 69, 74, 79, 100],
                      labels=["<40", "40-49", "50-54", "55-59", "60-64", "65-69", "70-74", "75-79", "80+"])
    nls = s5.groupby("arm").apply(lambda x: x.groupby(["cell", "season"]).ngroups, include_groups=False)
    piv = s5.groupby(["arm", "ob"], observed=True).size().unstack("ob", fill_value=0).div(nls, axis=0)
    piv["50-59"] = piv["50-54"] + piv["55-59"]
    piv["60+"] = piv["60-64"] + piv["65-69"] + piv["70-74"] + piv["75-79"] + piv["80+"]
    piv["70+"] = piv["70-74"] + piv["75-79"] + piv["80+"]
    print("-- 1A. Full OVR Histogram (yr 5-19, per ls) --")
    print(piv.reindex(arms).round(1).to_string())

    # Per-cell n_50_59 and n_60p (check consistency across real2026, rand2026, real2011)
    print("\n-- 1B. Per-Cell Consistency (n_50_59 / n_60p / n_70p, yr 5-19) --")
    gcell = s5.groupby(["arm", "cell"]).agg(
        ls=("season", "nunique"),
        n50=("ovr", lambda s: ((s >= 50) & (s <= 59)).sum()),
        n60=("ovr", lambda s: (s >= 60).sum()),
        n70=("ovr", lambda s: (s >= 70).sum()),
    ).reset_index()
    for c in ["n50", "n60", "n70"]:
        gcell[c] = (gcell[c] / gcell["ls"]).round(1)
    print(gcell.pivot(index="arm", columns="cell", values="n60").reindex(arms).to_string())
    print("  (n50 per cell):")
    print(gcell.pivot(index="arm", columns="cell", values="n50").reindex(arms).to_string())

    # Regime drift on 2026 sims only (yr 5-9 vs yr 10-14 vs yr 15-19)
    s26 = sub[(sub["start"] == 2026)].copy()
    if len(s26):
        s26["yb"] = pd.cut(s26["sim_yr"], [-1, 4, 9, 14, 19], labels=["yr0-4", "yr5-9", "yr10-14", "yr15-19"])
        print("\n-- 1C. 2026-Class Regime Drift (n_50_59 / n_60p / n_70p by 5-yr bin) --")
        dr = []
        for (arm, yb), x in s26.groupby(["arm", "yb"], observed=True):
            n = x.groupby(["cell", "season"]).ngroups
            dr.append({"arm": arm, "yb": yb, "n50": round((x["ovr"].between(50, 59)).sum() / n, 1), "n60": round((x["ovr"] >= 60).sum() / n, 1), "n70": round((x["ovr"] >= 70).sum() / n, 1)})
        dfr = pd.DataFrame(dr)
        print(dfr.pivot(index="arm", columns="yb", values="n60").reindex(arms).to_string())

    # 2. Age x 60+ & 50-59 + 50-59 transitions + sojourn + G/W/B balance
    s5["ag"] = pd.cut(s5["age"], [0, 22, 24, 28, 30, 33, 37, 99], labels=["<=22", "23-24", "25-28", "29-30", "31-33", "34-37", "38+"])
    print("\n-- 2A. 60+ Count by Age Band (yr 5-19, per ls) --")
    print(s5[s5["ovr"] >= 60].groupby(["arm", "ag"], observed=True).size().unstack("ag", fill_value=0).div(nls, axis=0).reindex(arms).round(1).to_string())
    print("-- 2B. 50-59 Count by Age Band (yr 5-19, per ls) --")
    print(s5[s5["ovr"].between(50, 59)].groupby(["arm", "ag"], observed=True).size().unstack("ag", fill_value=0).div(nls, axis=0).reindex(arms).round(1).to_string())

    # 3. Position Balance (G/W/B) & Team Ecology & Economy
    def pgrp(pos):
        p0 = str(pos).split("-")[0]
        return "G" if p0 in ("PG", "SG", "G") else ("B" if p0 in ("PF", "C", "FC") else "W")
    s5["pg"] = s5["pos"].map(pgrp)
    print("\n-- 3. Position 60+ Balance, Peak Age, Economy & Competitive Ecology --")
    t5 = tsub[tsub["sim_yr"] >= 5]
    eco = []
    # Drafted peak age (yr 1..7)
    drp = sub[(sub["draftYear"] >= sub["start"] + 1) & (sub["draftYear"] <= sub["start"] + 7)]
    for arm in arms:
        x = s5[s5["arm"] == arm]
        n = nls[arm]
        tx = t5[t5["arm"] == arm]
        gt = tx.groupby(["cell", "season"])
        rost = x[x["tid_snap"] >= 0].sort_values(["cell", "season", "tid_snap", "ovr"], ascending=[True]*3 + [False])
        rost["rk"] = rost.groupby(["cell", "season", "tid_snap"]).cumcount() + 1
        fa = x[x["tid_snap"] < 0]
        c15 = rost[rost["salary"] >= 15000]
        # Peak BPM age among drafted rot15
        da = drp[drp["arm"] == arm]
        rids = da[(da["mpg"] >= 15) & (da["gp"] >= 30)][["cell", "pid"]].drop_duplicates()
        dar = da.merge(rids, on=["cell", "pid"])
        darm = dar[(dar["mpg"] >= 15) & (dar["gp"] >= 30)]
        pk_bpm = darm.sort_values(["bpm", "age"], ascending=[False, True]).groupby(["cell", "pid"]).first()["age"].mean() if len(darm) else np.nan
        pk_ovr = dar.sort_values(["ovr", "age"], ascending=[False, True]).groupby(["cell", "pid"]).first()["age"].mean() if len(dar) else np.nan
        eco.append({
            "arm": arm,
            "G60": round(((x["ovr"] >= 60) & (x["pg"] == "G")).sum() / n, 1),
            "W60": round(((x["ovr"] >= 60) & (x["pg"] == "W")).sum() / n, 1),
            "B60": round(((x["ovr"] >= 60) & (x["pg"] == "B")).sum() / n, 1),
            "pk_ovr": round(float(pk_ovr), 2), "pk_bpm": round(float(pk_bpm), 2),
            "top1": round(float(rost[rost["rk"] == 1]["ovr"].mean()), 2),
            "top5": round(float(rost[rost["rk"] <= 5]["ovr"].mean()), 2),
            "top8": round(float(rost[rost["rk"] <= 8]["ovr"].mean()), 2),
            "fa54p": round(float((fa["ovr"] >= 54).sum() / n), 1),
            "c15_dead": round(float((c15["bpm"] < -1.0).mean()), 3),
            "wpct_sd": round(float(gt["wpct"].std().mean()), 3),
            "n_60w": round(float((tx["won"] >= 60).sum() / gt.ngroups), 2),
        })
    print(pd.DataFrame(eco).to_string(index=False))

    # 4. Call unified_all_arms functions for GameSim, Steady Rotation Ages, Persistence, Protection + Transitions
    import unified_all_arms_audit as ua
    ua.audit_gamesim(sub, nba, arms, label)
    ua.audit_steady_rotation_ages_and_persistence(sub, nba, arms, label)
    ua.audit_protection_ceiling_economy(sub, tsub, arms, label)

    # 5. Young <=22 crash check, 25-29 mobility, 27-33 collapse, 38+ speed, 50-59 >=8y lifers, 33-36 15-rating deltas
    print(f"\n-- 5. SAFETY, LIFERS & 33-36 15-RATING DELTAS [{label}] --")
    g = sub.groupby(["arm", "cell", "pid"])
    sub["s1"] = g["season"].shift(-1) == sub["season"] + 1
    sub["ovr1"] = np.where(sub["s1"], g["ovr"].shift(-1), np.nan)
    sub["s2"] = g["season"].shift(-2) == sub["season"] + 2
    sub["ovr2"] = np.where(sub["s2"], g["ovr"].shift(-2), np.nan)
    sub["s3"] = g["season"].shift(-3) == sub["season"] + 3
    for rk in ["ovr", "spd", "jmp", "endu", "ins", "fg", "tp", "oiq", "diq", "drb", "pss", "reb"]:
        sub[f"{rk}3"] = np.where(sub["s3"], g[rk].shift(-3), np.nan)
    # Lifers: drafted sim_yr 1..8
    drl = sub[(sub["draftYear"] >= sub["start"] + 1) & (sub["draftYear"] <= sub["start"] + 8)]
    lstats = drl.groupby(["arm", "cell", "pid"]).agg(n50=("ovr", lambda s: ((s >= 50) & (s <= 59)).sum())).reset_index()

    srows = []
    for arm in arms:
        xa = sub[sub["arm"] == arm]
        y22 = xa[(xa["sim_yr"] >= 5) & (xa["age"] <= 22) & (xa["ovr"] >= 40) & xa["s1"]]
        m25 = xa[xa["sim_yr"].between(5, 18) & xa["age"].between(25, 29) & xa["ovr"].between(50, 59) & xa["s1"]]
        c27 = xa[(xa["sim_yr"] >= 1) & xa["age"].between(27, 33) & (xa["ovr"] >= 62) & xa["s2"]]
        r38 = xa[(xa["sim_yr"] >= 5) & (xa["age"] >= 38) & (xa["mpg"] >= 15) & (xa["gp"] >= 30)]
        la = lstats[(lstats["arm"] == arm) & (lstats["n50"] >= 1)]
        d33 = xa[xa["s3"] & xa["age"].between(33, 36) & (xa["ovr"] >= 54)]
        srows.append({
            "arm": arm,
            "y22_d1": round(float((y22["ovr1"] - y22["ovr"]).mean()), 2),
            "y22_m3": round(float(((y22["ovr1"] - y22["ovr"]) <= -3).mean()), 3),
            "st25": round(float(m25["ovr1"].between(50, 59).mean()), 3),
            "up60_25": round(float((m25["ovr1"] >= 60).mean()), 3),
            "dn49_25": round(float((m25["ovr1"] <= 49).mean()), 3),
            "ge8y_50": round(float((la["n50"] >= 8).mean()), 3) if len(la) else np.nan,
            "c2_6p": round(float(((c27["ovr2"] - c27["ovr"]) <= -6).mean()), 3),
            "c2_8p": round(float(((c27["ovr2"] - c27["ovr"]) <= -8).mean()), 3),
            "spd38": round(float(r38["spd"].mean()), 1) if len(r38) else np.nan,
            "d33_spd": round(float((d33["spd3"] - d33["spd"]).mean()), 1),
            "d33_fg": round(float((d33["fg3"] - d33["fg"]).mean()), 1),
            "d33_tp": round(float((d33["tp3"] - d33["tp"]).mean()), 1),
            "d33_oiq": round(float((d33["oiq3"] - d33["oiq"]).mean()), 1),
            "d33_reb": round(float((d33["reb3"] - d33["reb"]).mean()), 1),
        })
    print(pd.DataFrame(srows).to_string(index=False))


if __name__ == "__main__":
    df, tdf, nba = load_all_with_r15()
    # Pool 1: Matched 5-cell with OLD_MAIN (real2026_37/59 + rand2026_37/59 + real2011_37)
    run_suite(df, tdf, nba, CELLS_5_OLD, ["PX9r_MAIN", "OLD_MAIN", "V3_physA2", "V3_mod", "V3_clean2", "V3_gold1", "V3_gold2"], "Matched 5-cell (incl OLD_MAIN & real2011)")
    # Pool 2: Matched 3-cell with AB_S3v2 & AB_P2v2 (real2026_37/73 + rand2026_37)
    run_suite(df, tdf, nba, CELLS_3, ["PX9r_MAIN", "AB_S3v2", "AB_P2v2", "V3_physA2", "V3_mod", "V3_clean2", "V3_gold1", "V3_gold2"], "Matched 3-cell (incl AB_S3v2 & AB_P2v2)")
