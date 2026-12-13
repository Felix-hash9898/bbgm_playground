"""
Root-Cause & Ground-Truth Mechanism Audit:
1. NBA real career dispersion (3-yr BPM & MPG delta SD, breakout/fade rates at ages 22-37)
2. Why PX9r -> AB_S3v2/AB_P2v2 crushes Bigs (60+: 25.2 -> 16.1-18.4) while Guards hold/grow
3. Where nonlinear boundaries (max(0,...), lcap, fudgeFactor, negative rho) choke 21-29 mobility & inflate 33-39 fg/ft/reb
4. Exact comparison of NBA vs PX9r vs OLD vs AB_S3v2 on 1-yr & 3-yr BPM/OVR transition dispersion by age band
"""
import os
import sys
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import global_diag_full as gd

NBA_PATH = "/tmp/claude-501/s/334024525060/scratchpad/px9r-audit/analysis/player-aging-calibration/data/nba_player_seasons.parquet"


def pgrp(pos):
    p0 = str(pos).split("-")[0]
    if p0 in ("PG", "SG", "G"):
        return "G"
    if p0 in ("PF", "C", "FC"):
        return "B"
    return "W"


def main():
    nba = pd.read_parquet(NBA_PATH)
    nba = nba[nba["season"].between(1995, 2024)].copy()
    nba["mp82"] = nba["min"] * 82.0 / nba["team_games"].where(nba["team_games"] > 0, 82.0)

    df, _ = gd.load_global()
    c2 = df[df["cell"].isin(["real_2026_202637", "random_2026_37"])].copy()
    c2["pg"] = c2["pos"].map(pgrp)

    # 1. NBA vs Sim 3-yr BPM & MPG Dispersion (Mean, SD, P10, P90) for rotation players (mp82>=600 at t)
    print("=== 1. 3-YR CAREER MOBILITY (t -> t+3, entry mp82>=600; incl exited players as mpg3=0, bpm3=nan) ===")
    nba_s = nba.sort_values(["slug", "season"]).copy()
    gn = nba_s.groupby("slug")
    nba_s["s3"] = gn["season"].shift(-3) == nba_s["season"] + 3
    nba_s["bpm3"] = np.where(nba_s["s3"], gn["bpm"].shift(-3), np.nan)
    nba_s["mpg3"] = np.where(nba_s["s3"], gn["mpg"].shift(-3), 0.0)
    nba_s["mp82_3"] = np.where(nba_s["s3"], gn["mp82"].shift(-3), 0.0)

    # Also check league-relative NBA BPM/OVR
    nba_q = nba_s[nba_s["mp82"] >= 600].copy()
    nba_q["band"] = pd.cut(nba_q["age"], [18, 22, 25, 29, 33, 37, 50], labels=["19-22", "23-25", "26-29", "30-33", "34-37", "38+"])

    sim_s = c2[c2["arm"].isin(["PX9r_MAIN", "OLD_MAIN", "AB_S3v2", "AB_P2v2"]) & (c2["sim_yr"] >= 1) & (c2["season"] <= c2["start"] + 16)].copy()
    sim_s["mp82"] = sim_s["min"]  # 82-game season in BBGM
    gs = sim_s.groupby(["arm", "cell", "pid"])
    # find t+3 row via merge
    t3 = sim_s[["arm", "cell", "pid", "season", "ovr", "bpm", "mpg", "mp82"]].assign(season=lambda x: x["season"] - 3)
    sm = sim_s.merge(t3, on=["arm", "cell", "pid", "season"], how="left", suffixes=("", "_3"))
    sm["mpg_3"] = sm["mpg_3"].fillna(0.0)
    sm["mp82_3"] = sm["mp82_3"].fillna(0.0)
    sq = sm[sm["mp82"] >= 600].copy()
    sq["band"] = pd.cut(sq["age"], [18, 22, 25, 29, 33, 37, 50], labels=["19-22", "23-25", "26-29", "30-33", "34-37", "38+"])

    rows = []
    for b in ["19-22", "23-25", "26-29", "30-33", "34-37"]:
        nx = nba_q[nba_q["band"] == b]
        nb = nx[nx["mp82_3"] >= 400]
        rows.append({
            "band": b, "arm": "NBA_1995_24", "n": len(nx),
            "p_out_lt400": round(float((nx["mp82_3"] < 400).mean()), 3),
            "dbpm_m": round(float((nb["bpm3"] - nb["bpm"]).mean()), 2),
            "dbpm_sd": round(float((nb["bpm3"] - nb["bpm"]).std()), 2),
            "dmpg_m": round(float((nx["mpg3"] - nx["mpg"]).mean()), 2),
            "dmpg_sd": round(float((nx["mpg3"] - nx["mpg"]).std()), 2),
            "dovr_m": np.nan, "dovr_sd": np.nan, "p_up5": np.nan, "p_dn5": np.nan,
        })
        for arm in ["PX9r_MAIN", "OLD_MAIN", "AB_S3v2", "AB_P2v2"]:
            sx = sq[(sq["band"] == b) & (sq["arm"] == arm)]
            sb = sx[sx["mp82_3"] >= 400]
            sv = sx[sx["ovr_3"].notna()]
            rows.append({
                "band": b, "arm": arm, "n": len(sx),
                "p_out_lt400": round(float((sx["mp82_3"] < 400).mean()), 3),
                "dbpm_m": round(float((sb["bpm_3"] - sb["bpm"]).mean()), 2),
                "dbpm_sd": round(float((sb["bpm_3"] - sb["bpm"]).std()), 2),
                "dmpg_m": round(float((sx["mpg_3"] - sx["mpg"]).mean()), 2),
                "dmpg_sd": round(float((sx["mpg_3"] - sx["mpg"]).std()), 2),
                "dovr_m": round(float((sv["ovr_3"] - sv["ovr"]).mean()), 2),
                "dovr_sd": round(float((sv["ovr_3"] - sv["ovr"]).std()), 2),
                "p_up5": round(float(((sv["ovr_3"] - sv["ovr"]) >= 5).mean()), 3),
                "p_dn5": round(float(((sv["ovr_3"] - sv["ovr"]) <= -5).mean()), 3),
            })
    print(pd.DataFrame(rows).to_string(index=False))

    # 2. Why did Bigs lose 60+ under AB_S3v2 / AB_P2v2? Inspect 3-yr OVR & 15-rating delta by PosGroup (G vs W vs B) at age 29-35
    print("\n=== 2. POSITION-GROUP (G vs W vs B) 3-YR RATING DELTAS (age 30-35, entry ovr>=54) ===")
    m3 = sim_s.merge(sim_s[["arm", "cell", "pid", "season", "ovr"] + gd.RATINGS15].assign(season=lambda x: x["season"] - 3),
                     on=["arm", "cell", "pid", "season"], suffixes=("", "3"))
    m3 = m3[m3["age"].between(30, 35) & (m3["ovr"] >= 54)].copy()
    for pg in ["G", "W", "B"]:
        print(f"-- PosGroup: {pg} --")
        sp = m3[m3["pg"] == pg]
        res = []
        for arm in ["PX9r_MAIN", "OLD_MAIN", "AB_S3v2", "AB_P2v2"]:
            sa = sp[sp["arm"] == arm]
            r = {"arm": arm, "n": len(sa)}
            for k in ["ovr", "stre", "spd", "jmp", "endu", "ins", "dnk", "fg", "tp", "oiq", "diq", "drb", "pss", "reb"]:
                r[k] = round(float((sa[k + "3"] - sa[k]).mean()), 2)
            res.append(r)
        print(pd.DataFrame(res).to_string(index=False))

    # 3. Check Age 21-28 OVR/Rating 1-yr Mean, SD, P10, P90, Skew in PX9r vs OLD (yr 5-18, active ovr>=45)
    print("\n=== 3. YOUNG/PRIME 1-YR OVR DELTA DISTRIBUTION BY SINGLE AGE (19..30, entry ovr>=40) ===")
    t1 = sim_s[["arm", "cell", "pid", "season", "ovr"]].assign(season=lambda x: x["season"] - 1)
    m1 = sim_s.merge(t1, on=["arm", "cell", "pid", "season"], suffixes=("", "1"))
    m1["d1"] = m1["ovr1"] - m1["ovr"]
    m1 = m1[m1["age"].between(19, 30) & (m1["ovr"] >= 40) & m1["arm"].isin(["PX9r_MAIN", "OLD_MAIN"])].copy()
    g1 = m1.groupby(["age", "arm"])["d1"].agg(
        n="count", mean="mean", sd="std",
        p10=lambda s: s.quantile(0.10), p50="median", p90=lambda s: s.quantile(0.90),
        p_zero=lambda s: (s == 0).mean(), p_ge3=lambda s: (s >= 3).mean(), p_le_m3=lambda s: (s <= -3).mean(),
    ).round(2)
    print(g1.to_string())


if __name__ == "__main__":
    main()
