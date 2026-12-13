"""
Comprehensive G9-Parity GameSim, Play-Style, Corrected Survival/Persistence,
GM Economy (Depth/FA/Contracts), and Regression/Ceiling/Ecology Audit.
Runs on existing 60 full-engine archives + NBA reference parquets.
"""
import glob
import gzip
import json
import os
import sys
import numpy as np
import pandas as pd

NBA_DIR = "/tmp/claude-501/s/334024525060/scratchpad/px9r-audit/analysis/player-aging-calibration/data"
DIRS = ("/tmp/px9r-diag-data", "/tmp/px9r-cand-data", "/tmp/px9r-cand2-data", "/tmp/px9r-cand3-data")
FOCUS_ARMS = ["PX9r_MAIN", "OLD_MAIN", "A3_combo", "B_only", "AB_S3", "AB_S3v2", "AB_P2", "AB_P2_iid", "AB_P2v2", "ABC_26_bal"]

BOX_CH = [
    "bpm", "obpm", "dbpm", "pts36", "ast36", "tov36", "tov100",
    "drb36", "orb36", "stl36", "blk36", "pf36", "ts", "fts100",
    "tp_pct", "tpar", "ftr", "plays36", "rim_share", "mid_share", "min_g",
]
NON_USAGE_CH = [c for c in BOX_CH if c not in ("pts36", "plays36", "min_g")]


def load_nba_g9():
    nba = pd.read_parquet(f"{NBA_DIR}/nba_player_seasons.parquet").copy()
    sz_curr = pd.read_parquet(f"{NBA_DIR}/nba_shot_zones.parquet")
    sz_hist = pd.read_parquet(f"{NBA_DIR}/nba_shot_zones_hist.parquet")
    sz = pd.concat([sz_hist, sz_curr], ignore_index=True).drop_duplicates(["slug", "season"])
    sz = sz[["slug", "season", "fga", "fga_rim", "fga_mid"]].rename(columns={"fga": "sz_fga"})
    nba = nba.merge(sz, on=["slug", "season"], how="left")

    m = nba["min"].where(nba["min"] > 0)
    plays = nba["fga"] + 0.44 * nba["fta"] + nba["tov"]
    nba["mp82"] = nba["min"] * 82.0 / nba["team_games"].where(nba["team_games"] > 0, 82.0)
    nba["min_g"] = nba["mpg"]
    nba["plays36"] = 36.0 * plays / m
    nba["tov100"] = 100.0 * nba["tov"] / plays.where(plays > 0)
    nba["fts100"] = 100.0 * nba["ft_pct"]
    nba["rim_share"] = nba["fga_rim"] / nba["sz_fga"].where(nba["sz_fga"] > 0)
    nba["mid_share"] = nba["fga_mid"] / nba["sz_fga"].where(nba["sz_fga"] > 0)
    nba["pf36"] = 36.0 * nba["pf"] / m
    nba["arm"] = "NBA"
    nba["key"] = nba["slug"].astype(str)
    nba["lg"] = "NBA_" + nba["season"].astype(str)
    # Use 1995-2024 modern era
    nba = nba[nba["season"].between(1995, 2024)].copy()
    return nba


def load_sim_detailed(dirs=DIRS, arms=FOCUS_ARMS):
    p_rows = []
    t_rows = []
    seen = set()
    for ddir in dirs:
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
            if arm not in arms:
                continue
            snap_map = {}
            for pid, tid, amt, exp, inj_g in d["openingMarket"]:
                snap_map[(pid, start)] = (tid, amt, exp)
            for sn in d["snapshots"]:
                cap = sn.get("cap", 140000)
                for pid, tid, amt, exp, inj_g in sn["market"]:
                    snap_map[(pid, sn["season"])] = (tid, amt, exp)
            # team games per season from teamSeasons
            tg_map = {}
            for ts in d["teamSeasons"]:
                if ts.get("playoffs"):
                    continue
                s = ts["season"]
                if start <= s < start + years:
                    w, l = ts.get("won", 0), ts.get("lost", 0)
                    tg_map[(s, ts["tid"])] = max(1, w + l)
                    t_rows.append({
                        "arm": arm, "mode": mode, "start": start, "seed": seed, "years": years,
                        "season": s, "sim_yr": s - start, "tid": ts["tid"],
                        "won": w, "lost": l, "wpct": w / max(1, w + l),
                    })
            for pl in d["players"]:
                st = {}
                for s in pl["stats"]:
                    sn_y = s["season"]
                    if start <= sn_y < start + years and not s.get("playoffs"):
                        a = st.setdefault(sn_y, {
                            "gp": 0, "min": 0.0, "pts": 0.0, "fga": 0.0, "fta": 0.0, "ft": 0.0,
                            "tp": 0.0, "tpa": 0.0, "ast": 0.0, "tov": 0.0, "orb": 0.0, "drb": 0.0,
                            "stl": 0.0, "blk": 0.0, "pf": 0.0, "fgAtRim": 0.0, "fgaAtRim": 0.0,
                            "fgMidRange": 0.0, "fgaMidRange": 0.0, "fgaLowPost": 0.0,
                            "obpm_w": 0.0, "dbpm_w": 0.0, "vorp": 0.0, "per_w": 0.0, "last_tid": s.get("tid", -1),
                        })
                        mn = float(s.get("min", 0) or 0)
                        a["gp"] += int(s.get("gp", 0) or 0)
                        a["min"] += mn
                        for k in ["pts", "fga", "fta", "ft", "tp", "tpa", "ast", "tov", "orb", "drb",
                                  "stl", "blk", "pf", "fgAtRim", "fgaAtRim", "fgMidRange", "fgaMidRange", "fgaLowPost", "vorp"]:
                            a[k] += float(s.get(k, 0) or 0)
                        a["obpm_w"] += float(s.get("obpm", 0) or 0) * mn
                        a["dbpm_w"] += float(s.get("dbpm", 0) or 0) * mn
                        a["per_w"] += float(s.get("per", 0) or 0) * mn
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
                    p_rows.append({
                        "arm": arm, "mode": mode, "start": start, "seed": seed, "years": years,
                        "pid": pl["pid"], "draftYear": pl["draft"]["year"], "draftPick": pl["draft"]["pick"],
                        "draftPot": pl["draft"]["pot"], "season": sn_y, "sim_yr": sn_y - start,
                        "age": sn_y - pl["born"], "retiredYear": pl["retiredYear"],
                        "ovr": rl["ovr"], "pot": rl["pot"], "pos": rl["pos"],
                        "tid_snap": tid_snap, "salary": amt, "contract_exp": exp,
                        "gp": gp, "min": mn, "mp82": mp82,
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
                        "tp": rl["tp"], "oiq": rl["oiq"], "diq": rl["diq"], "spd": rl["spd"],
                        "jmp": rl["jmp"], "endu": rl["endu"], "stre": rl["stre"],
                    })
    df = pd.DataFrame(p_rows)
    tdf = pd.DataFrame(t_rows)
    df["key"] = df["arm"] + "_" + df["mode"] + "_" + df["start"].astype(str) + "_" + df["seed"].astype(str) + "_" + df["pid"].astype(str)
    df["lg"] = df["arm"] + "_" + df["mode"] + "_" + df["start"].astype(str) + "_" + df["seed"].astype(str) + "_" + df["season"].astype(str)
    return df, tdf


def league_relative(d, ch, minw=750):
    d = d.copy()
    for c in ch:
        q = d[(d["mp82"] >= minw) & d[c].notna()]
        m = q.groupby("lg").apply(lambda g: np.average(g[c], weights=g["mp82"]), include_groups=False)
        d[c] = d[c] - d["lg"].map(m)
    return d


def run_part1_gamesim(df, nba):
    # Use 20y simulations (real 2011, real 2026, random 2026) for clean steady-state + veteran transitions
    sim20 = df[(df["years"] == 20) & (df["sim_yr"] >= 1)].copy()
    keep = ["arm", "key", "lg", "season", "age", "mp82", "pos"] + BOX_CH
    d = pd.concat([nba[[c for c in keep if c in nba]], sim20[[c for c in keep if c in sim20]]], ignore_index=True)
    d = league_relative(d, BOX_CH, minw=750)

    n = d[["key", "season", "mp82"] + BOX_CH].assign(season=lambda x: x["season"] - 1)
    a = d.merge(n, on=["key", "season"], suffixes=("", "_n"))
    a = a[(a["mp82"] >= 750) & (a["mp82_n"] >= 750)].copy()

    a["band"] = pd.cut(a["age"], [18, 22, 25, 28, 31, 34, 38, 60],
                       labels=["19-22", "23-25", "26-28", "29-31", "32-34", "35-38", "39+"])
    rows = []
    for c in BOX_CH:
        a["dc"] = a[c + "_n"] - a[c]
        g = a.groupby(["band", "arm"], observed=True)["dc"].agg(["mean", "std", "size"])
        for b in ["19-22", "23-25", "26-28", "29-31", "32-34", "35-38", "39+"]:
            if (b, "NBA") not in g.index:
                continue
            nb = g.loc[(b, "NBA")]
            if nb["size"] < 20:
                continue
            for arm in FOCUS_ARMS:
                if (b, arm) not in g.index:
                    continue
                x = g.loc[(b, arm)]
                if x["size"] < 15:
                    continue
                se = float(np.sqrt(x["std"] ** 2 / x["size"] + nb["std"] ** 2 / nb["size"]))
                rows.append({
                    "arm": arm, "band": b, "ch": c,
                    "nba": nb["mean"], "sim": x["mean"], "se": se,
                    "z": (x["mean"] - nb["mean"]) / se, "n": int(x["size"]),
                })
    t = pd.DataFrame(rows)
    print("=== 1A. G9 BOX-SCORE GAPS: RMS Z vs NBA BY AGE BAND ===")
    rms_all = t[t["band"].isin(["19-22", "23-25", "26-28", "29-31", "32-34", "35-38"])].groupby("arm")["z"].apply(lambda q: np.sqrt((q**2).mean())).round(2)
    rms_nu = t[t["band"].isin(["19-22", "23-25", "26-28", "29-31", "32-34", "35-38"]) & t["ch"].isin(NON_USAGE_CH)].groupby("arm")["z"].apply(lambda q: np.sqrt((q**2).mean())).round(2)
    rms_vet = t[t["band"].isin(["29-31", "32-34", "35-38"]) & t["ch"].isin(NON_USAGE_CH)].groupby("arm")["z"].apply(lambda q: np.sqrt((q**2).mean())).round(2)
    rms_32p = t[t["band"].isin(["32-34", "35-38"]) & t["ch"].isin(NON_USAGE_CH)].groupby("arm")["z"].apply(lambda q: np.sqrt((q**2).mean())).round(2)
    rms_y = t[t["band"].isin(["19-22", "23-25"]) & t["ch"].isin(NON_USAGE_CH)].groupby("arm")["z"].apply(lambda q: np.sqrt((q**2).mean())).round(2)
    print(pd.DataFrame({"RMS_all": rms_all, "RMS_nonUsage": rms_nu, "RMS_young_19_25": rms_y, "RMS_vet_29_38": rms_vet, "RMS_vet_32_38": rms_32p}).reindex(FOCUS_ARMS).to_string())

    print("\n=== 1B. VETERAN PLAY-STYLE, EFFICIENCY, TOV & DEFENSE (MEAN YEARLY CHANGE, 32-38 BAND) ===")
    v32 = t[t["band"].isin(["32-34", "35-38"])]
    piv = v32.pivot_table(index=["ch", "band"], columns="arm", values="sim", observed=True)
    piv.insert(0, "NBA", v32.groupby(["ch", "band"], observed=True)["nba"].first())
    key_ch = ["bpm", "obpm", "dbpm", "ts", "fts100", "tp_pct", "tpar", "rim_share", "mid_share", "tov100", "ast36", "stl36", "blk36", "pf36", "drb36", "min_g"]
    print(piv.loc[piv.index.get_level_values(0).isin(key_ch), ["NBA"] + [arm for arm in FOCUS_ARMS if arm in piv.columns]].round(3).to_string())

    # 1C. 5-year veteran trajectory (age 30-32 -> +4..5 yrs, matching G9 Section 1.3)
    print("\n=== 1C. VETERAN 4-YR BOX SHIFT (AGE 30-33, mp82>=750 at t -> active mp82>=300 at t+4) ===")
    n4 = d[["key", "season", "mp82"] + BOX_CH].assign(season=lambda x: x["season"] - 4)
    a4 = d.merge(n4, on=["key", "season"], suffixes=("", "_n4"))
    a4 = a4[a4["age"].between(30, 33) & (a4["mp82"] >= 750) & (a4["mp82_n4"] >= 300)].copy()
    ch4 = ["tpar", "rim_share", "mid_share", "tov100", "ts", "fts100", "ast36", "stl36", "blk36", "obpm", "dbpm", "min_g"]
    res4 = []
    for arm in ["NBA"] + FOCUS_ARMS:
        s = a4[a4["arm"] == arm]
        row = {"arm": arm, "n": len(s)}
        for c in ch4:
            row[c] = round(float((s[c + "_n4"] - s[c]).mean()), 3)
        res4.append(row)
    print(pd.DataFrame(res4).to_string(index=False))

    # 1D. Position-specific aging curves at 32-38 (Study 816 parity check)
    print("\n=== 1D. STUDY 816 POSITION-SPECIFIC 32-38 DELTA (pos_mean - band_allpos_mean) ===")
    def pgrp(pos):
        p0 = pos.astype(str).str.split("-").str[0]
        return np.where(p0.isin(["PG", "SG", "G"]), "G", np.where(p0.isin(["PF", "C", "FC"]), "B", "W"))
    a32 = a[a["band"].isin(["32-34", "35-38"])].copy()
    a32["pg"] = pgrp(a32["pos"])
    for c in ["ast36", "blk36", "stl36", "tpar", "tov100", "dbpm"]:
        a32["dc"] = a32[c + "_n"] - a32[c]
        bm = a32.groupby("arm")["dc"].mean()
        pm = a32.groupby(["arm", "pg"])["dc"].mean().unstack("pg")
        spec = pm.sub(bm, axis=0).reindex(["NBA", "PX9r_MAIN", "OLD_MAIN", "AB_S3", "AB_S3v2", "AB_P2", "AB_P2v2"])
        print(f"-- {c} --\n" + spec.round(3).to_string())


def run_part2_censoring_and_economy(df, tdf, nba):
    # 2A. Censoring-free cohort survival & unified endpoints (cohort age 27-30, mpg>=15, gp>=30, sim_yr 0..2 in 20y)
    print("\n=== 2A. UNIFIED CENSORING-FREE FIXED-COHORT ENDPOINTS (age 27-30 rot15 at sim_yr 0..2 vs NBA 1995-2005) ===")
    s20 = df[(df["years"] == 20) & df["mode"].isin(["real", "random"]) & (df["start"] == 2026) & (df["seed"].isin([37, 202637]))].copy()
    coh = s20[s20["sim_yr"].between(0, 2) & s20["age"].between(27, 30) & (s20["mpg"] >= 15) & (s20["gp"] >= 30)].sort_values("season").groupby(["mode", "start", "seed", "arm", "pid"]).first().reset_index()
    nba_c = nba[nba["season"].between(1995, 2005) & nba["age"].between(27, 30) & (nba["mpg"] >= 15) & (nba["gp"] >= 30)].sort_values("season").groupby("slug").first().reset_index()

    nba_rot = nba[(nba["mpg"] >= 15) & (nba["gp"] >= 30)].groupby("slug")["age"].max()
    nba_any = nba[nba["min"] >= 100].groupby("slug")["age"].max()
    nba_fin = nba.groupby("slug")["age"].max()
    nba_c["rot15_age"] = nba_c["slug"].map(nba_rot).fillna(nba_c["age"])
    nba_c["any100_age"] = nba_c["slug"].map(nba_any).fillna(nba_c["age"])
    nba_c["fin_age"] = nba_c["slug"].map(nba_fin).fillna(nba_c["age"])

    s_rot = s20[(s20["mpg"] >= 15) & (s20["gp"] >= 30)].groupby(["mode", "start", "seed", "arm", "pid"])["age"].max()
    s_any = s20[s20["min"] >= 100].groupby(["mode", "start", "seed", "arm", "pid"])["age"].max()
    s_max = s20.groupby(["mode", "start", "seed", "arm", "pid"])["age"].max()
    coh = coh.set_index(["mode", "start", "seed", "arm", "pid"])
    coh["rot15_age"] = s_rot.reindex(coh.index).fillna(coh["age"])
    coh["any100_age"] = s_any.reindex(coh.index).fillna(coh["age"])
    coh["max_obs_age"] = s_max.reindex(coh.index)
    coh = coh.reset_index()
    coh["ret_or_fin"] = np.where(coh["retiredYear"] < coh["start"] + coh["years"], coh["max_obs_age"] + 1, coh["max_obs_age"])

    surv_rows = [{
        "arm": "NBA (1995-05)", "n": len(nba_c),
        "rot15_m": round(float(nba_c["rot15_age"].mean()), 2),
        "any100_m": round(float(nba_c["any100_age"].mean()), 2),
        "ret_or_fin": round(float(nba_c["fin_age"].mean()), 2),
        "S34_r": round(float((nba_c["rot15_age"] >= 34).mean()), 3),
        "S36_r": round(float((nba_c["rot15_age"] >= 36).mean()), 3),
        "S38_r": round(float((nba_c["rot15_age"] >= 38).mean()), 3),
        "S40_r": round(float((nba_c["rot15_age"] >= 40).mean()), 3),
        "S42_r": round(float((nba_c["rot15_age"] >= 42).mean()), 3),
    }]
    for arm in FOCUS_ARMS:
        sub = coh[coh["arm"] == arm]
        fa = sub["rot15_age"]
        surv_rows.append({
            "arm": arm, "n": len(fa),
            "rot15_m": round(float(fa.mean()), 2),
            "any100_m": round(float(sub["any100_age"].mean()), 2),
            "ret_or_fin": round(float(sub["ret_or_fin"].mean()), 2),
            "S34_r": round(float((fa >= 34).mean()), 3), "S36_r": round(float((fa >= 36).mean()), 3),
            "S38_r": round(float((fa >= 38).mean()), 3), "S40_r": round(float((fa >= 40).mean()), 3), "S42_r": round(float((fa >= 42).mean()), 3),
        })
    print(pd.DataFrame(surv_rows).to_string(index=False))
    s20 = df[df["years"] == 20].copy()

    # 2B. Noise-corrected multi-year persistence (OVR, BPM, MPG) across ages 30-37
    print("\n=== 2B. PERSISTENCE (NON-OVERLAPPING 1-YR LAG2 CORR & 2-YR CORR + VR3, AGES 29-36) ===")
    s20s = s20.sort_values(["mode", "start", "seed", "arm", "pid", "season"]).reset_index(drop=True)
    g = s20s.groupby(["mode", "start", "seed", "arm", "pid"])
    for k in [1, 2, 3, 4]:
        s20s[f"s{k}"] = g["season"].shift(-k) == s20s["season"] + k
        for col in ["ovr", "bpm", "mpg"]:
            s20s[f"{col}{k}"] = np.where(s20s[f"s{k}"], g[col].shift(-k), np.nan)
    c4 = s20s[s20s["s1"] & s20s["s2"] & s20s["s3"] & s20s["s4"] & s20s["age"].between(29, 35) & (s20s["mp82"] >= 400)]

    nba_s = nba.sort_values(["slug", "season"]).reset_index(drop=True)
    gn = nba_s.groupby("slug")
    for k in [1, 2, 3, 4]:
        nba_s[f"s{k}"] = gn["season"].shift(-k) == nba_s["season"] + k
        for col in ["bpm", "mpg"]:
            nba_s[f"{col}{k}"] = np.where(nba_s[f"s{k}"], gn[col].shift(-k), np.nan)
    nc4 = nba_s[nba_s["s1"] & nba_s["s2"] & nba_s["s3"] & nba_s["s4"] & nba_s["age"].between(29, 35) & (nba_s["mp82"] >= 400)]

    prows = [{
        "arm": "NBA", "n": len(nc4),
        "vr3_ovr": np.nan, "cd13_ovr": np.nan, "c2yr_ovr": np.nan,
        "vr3_bpm": round(float(np.var(nc4["bpm3"] - nc4["bpm"]) / (3 * np.var(nc4["bpm1"] - nc4["bpm"]))), 3),
        "cd13_bpm": round(float((nc4["bpm1"] - nc4["bpm"]).corr(nc4["bpm3"] - nc4["bpm2"])), 3),
        "c2yr_bpm": round(float((nc4["bpm2"] - nc4["bpm"]).corr(nc4["bpm4"] - nc4["bpm2"])), 3),
        "c2yr_mpg": round(float((nc4["mpg2"] - nc4["mpg"]).corr(nc4["mpg4"] - nc4["mpg2"])), 3),
    }]
    for arm in FOCUS_ARMS:
        x = c4[c4["arm"] == arm]
        prows.append({
            "arm": arm, "n": len(x),
            "vr3_ovr": round(float(np.var(x["ovr3"] - x["ovr"]) / (3 * np.var(x["ovr1"] - x["ovr"]))), 3),
            "cd13_ovr": round(float((x["ovr1"] - x["ovr"]).corr(x["ovr3"] - x["ovr2"])), 3),
            "c2yr_ovr": round(float((x["ovr2"] - x["ovr"]).corr(x["ovr4"] - x["ovr2"])), 3),
            "vr3_bpm": round(float(np.var(x["bpm3"] - x["bpm"]) / (3 * np.var(x["bpm1"] - x["bpm"]))), 3),
            "cd13_bpm": round(float((x["bpm1"] - x["bpm"]).corr(x["bpm3"] - x["bpm2"])), 3),
            "c2yr_bpm": round(float((x["bpm2"] - x["bpm"]).corr(x["bpm4"] - x["bpm2"])), 3),
            "c2yr_mpg": round(float((x["mpg2"] - x["mpg"]).corr(x["mpg4"] - x["mpg2"])), 3),
        })
    print(pd.DataFrame(prows).to_string(index=False))

    # 2C. Disentangled 50-59 Exit Channels & GM Economy (Roster Depth, FA Supply, Contracts)
    print("\n=== 2C. DISENTANGLED 50-59 EXITS (matched 20y yr 5-18) ===")
    m50 = s20s[s20s["sim_yr"].between(5, 18) & s20s["ovr"].between(50, 59)].copy()
    m50["to_up60"] = m50["s1"] & (m50["ovr1"] >= 60)
    m50["to_dn49"] = m50["s1"] & (m50["ovr1"] <= 49)
    m50["to_ret"] = ~m50["s1"]
    m50["stay_50"] = m50["s1"] & m50["ovr1"].between(50, 59)
    print(m50.groupby("arm")[["stay_50", "to_dn49", "to_up60", "to_ret"]].mean().reindex(FOCUS_ARMS).round(3).to_string())

    print("\n=== 2D. GM ECONOMY: TEAM ROSTER DEPTH, FREE AGENT SUPPLY & CONTRACT VALUE (20y yr 5-19) ===")
    ss = s20[s20["sim_yr"].between(5, 19)].copy()
    econ = []
    for arm in FOCUS_ARMS:
        x = ss[ss["arm"] == arm]
        n_ls = x.groupby(["mode", "start", "seed", "season"]).ngroups
        rost = x[x["tid_snap"] >= 0].copy()
        fa = x[x["tid_snap"] < 0].copy()
        # Team depth: top-1, top-5, top-8, top-10 OVR on each team
        rost_sorted = rost.sort_values(["mode", "start", "seed", "season", "tid_snap", "ovr"], ascending=[True]*5 + [False])
        rost_sorted["rk"] = rost_sorted.groupby(["mode", "start", "seed", "season", "tid_snap"]).cumcount() + 1
        top1 = rost_sorted[rost_sorted["rk"] == 1]["ovr"].mean()
        top5 = rost_sorted[rost_sorted["rk"] <= 5]["ovr"].mean()
        top8 = rost_sorted[rost_sorted["rk"] <= 8]["ovr"].mean()
        top10 = rost_sorted[rost_sorted["rk"] <= 10]["ovr"].mean()
        # Contracts >= $15M (15000 in $K) and >= $25M (25000)
        c15 = rost[rost["salary"] >= 15000]
        dead_15_bpm = (c15["bpm"] < -1.0).mean() if len(c15) else np.nan
        dead_15_ovr = (c15["ovr"] < 52).mean() if len(c15) else np.nan
        vet_c15_sh = (c15["age"] >= 33).mean() if len(c15) else np.nan
        vet_dead_share = ((c15["age"] >= 33) & (c15["ovr"] < 54)).mean() if len(c15) else np.nan
        econ.append({
            "arm": arm,
            "top1_ovr": round(float(top1), 2), "top5_ovr": round(float(top5), 2),
            "top8_ovr": round(float(top8), 2), "top10_ovr": round(float(top10), 2),
            "fa_50p": round(float((fa["ovr"] >= 50).sum() / n_ls), 1),
            "fa_54p": round(float((fa["ovr"] >= 54).sum() / n_ls), 1),
            "fa_54p_u29": round(float(((fa["ovr"] >= 54) & (fa["age"] <= 29)).sum() / n_ls), 1),
            "c15m_age": round(float(c15["age"].mean()), 2),
            "c15m_ovr": round(float(c15["ovr"].mean()), 2),
            "c15m_bpm_lt_m1": round(float(dead_15_bpm), 3),
            "c15m_ovr_lt_52": round(float(dead_15_ovr), 3),
            "c15m_vet33_sh": round(float(vet_c15_sh), 3),
            "c15m_vet_dead": round(float(vet_dead_share), 3),
        })
    print(pd.DataFrame(econ).to_string(index=False))


def run_part3_regressions_and_ecology(df):
    print("\n=== 3A. YOUNG (<=24), CEILING (70+, MAX OVR, TOP-100, BEST BPM) & ECOLOGY DRIFT (20y) ===")
    s20 = df[df["years"] == 20].copy()
    # Ceiling in yr 10-19 (matching G9 yr 11-20 style)
    late = s20[s20["sim_yr"].between(10, 19)].copy()
    ceil_rows = []
    for arm in FOCUS_ARMS:
        x = late[late["arm"] == arm]
        g = x.groupby(["mode", "start", "seed", "season"])
        n_ls = g.ngroups
        n70 = (x["ovr"] >= 70).sum() / n_ls
        n65 = (x["ovr"] >= 65).sum() / n_ls
        max_ovr = g["ovr"].max().mean()
        top100 = g["ovr"].apply(lambda s: s.nlargest(min(100, len(s))).mean()).mean()
        best_bpm = g["bpm"].max().mean()
        best_vorp = g["vorp"].max().mean()
        lg_ts = x[x["mp82"] >= 400]["ts"].mean()
        lg_tpar = x[x["mp82"] >= 400]["tpar"].mean()
        lg_tov100 = x[x["mp82"] >= 400]["tov100"].mean()
        ceil_rows.append({
            "arm": arm, "n_ls": n_ls,
            "n_70p": round(float(n70), 2), "n_65p": round(float(n65), 2),
            "max_ovr": round(float(max_ovr), 2), "top100_ovr": round(float(top100), 2),
            "best_bpm": round(float(best_bpm), 2), "best_vorp": round(float(best_vorp), 2),
            "lg_ts": round(float(lg_ts), 3), "lg_tpar": round(float(lg_tpar), 3), "lg_tov100": round(float(lg_tov100), 2),
        })
    print(pd.DataFrame(ceil_rows).to_string(index=False))

    print("\n=== 3B. 20-YEAR ECOLOGY DRIFT BY 5-SEASON BIN (mean_ovr, n60p, n70p, avg_min_age) ===")
    s20["yr_bin"] = pd.cut(s20["sim_yr"], [-1, 4, 9, 14, 19], labels=["yr0-4", "yr5-9", "yr10-14", "yr15-19"])
    dr_rows = []
    for (arm, yb), x in s20[s20["arm"].isin(["PX9r_MAIN", "OLD_MAIN", "AB_S3", "AB_S3v2", "AB_P2", "AB_P2v2"])].groupby(["arm", "yr_bin"], observed=True):
        n_ls = x.groupby(["mode", "start", "seed", "season"]).ngroups
        dr_rows.append({
            "arm": arm, "yr_bin": yb,
            "mean_ovr": round(float(x["ovr"].mean()), 2),
            "n_60p": round(float((x["ovr"] >= 60).sum() / n_ls), 1),
            "n_70p": round(float((x["ovr"] >= 70).sum() / n_ls), 2),
            "avg_min_age": round(float((x["age"] * x["min"]).sum() / max(1.0, x["min"].sum())), 2),
        })
    print(pd.DataFrame(dr_rows).to_string(index=False))


if __name__ == "__main__":
    nba = load_nba_g9()
    df, tdf = load_sim_detailed()
    print(f"Loaded sim detailed: {len(df)} player-seasons, NBA: {len(nba)} rows.")
    run_part1_gamesim(df, nba)
    run_part2_censoring_and_economy(df, tdf, nba)
    run_part3_regressions_and_ecology(df)
