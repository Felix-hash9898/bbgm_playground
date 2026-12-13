"""
Final Verification Analysis:
1. Exact Mean-Matched Persistence Ablation: AB_P2 vs AB_P2_iid (matched seeds)
2. 3-Seed Full Comparison (real 2026 x3, random 2026 x3): PX9r_MAIN vs AB_S3 vs AB_P2 vs AB_S3v2 vs AB_P2v2
3. Surgical v2 GameSim Fix Audit (tpar 4-yr shift, S34..S42, n_70p, GM economy)
4. Individual career trajectory variance & bad-streak check (AB_P2 vs AB_P2_iid)
"""
import sys
import numpy as np
import pandas as pd

sys.path.append("/tmp/bbgm-px9r-cand-20261213/analysis/player-aging-calibration/scripts/px9r_cand")
import audit_comprehensive as ac

DIRS_ALL = ("/tmp/px9r-diag-data", "/tmp/px9r-cand-data", "/tmp/px9r-cand2-data", "/tmp/px9r-cand3-data")
ARMS_FIN = ["PX9r_MAIN", "OLD_MAIN", "AB_S3", "AB_P2", "AB_P2_iid", "AB_S3v2", "AB_P2v2"]


def main():
    nba = ac.load_nba_g9()
    df, tdf = ac.load_sim_detailed(dirs=DIRS_ALL, arms=ARMS_FIN)
    print(f"Loaded archives across {df.groupby(['mode','start','seed','arm']).ngroups} runs, {len(df)} player-seasons.")

    # 1. Exact Persistence Ablation: AB_P2 vs AB_P2_iid on 6 strictly paired cells
    # Cells: real 2026 (202637, 202659, 202673), random 2026 (37, 59), real 2011 (201137)
    ab_cells = [
        ("real", 2026, 202637), ("real", 2026, 202659), ("real", 2026, 202673),
        ("random", 2026, 37), ("random", 2026, 59), ("real", 2011, 201137),
    ]
    m_ab = pd.Series(False, index=df.index)
    for mo, st, sd in ab_cells:
        m_ab |= (df["mode"] == mo) & (df["start"] == st) & (df["seed"] == sd)
    sub_ab = df[m_ab & df["arm"].isin(["PX9r_MAIN", "AB_S3", "AB_P2", "AB_P2_iid"])].copy()

    print("\n=== 1. PERSISTENCE ABLATION: AB_P2 vs AB_P2_iid (6 STRICTLY PAIRED 20y CELLS) ===")
    s = sub_ab.sort_values(["mode", "start", "seed", "arm", "pid", "season"]).reset_index(drop=True)
    g = s.groupby(["mode", "start", "seed", "arm", "pid"])
    for k in [1, 2, 3, 4]:
        s[f"s{k}"] = g["season"].shift(-k) == s["season"] + k
        for col in ["ovr", "bpm", "mpg"]:
            s[f"{col}{k}"] = np.where(s[f"s{k}"], g[col].shift(-k), np.nan)

    # Cohort 27-30 entry rot15
    coh = s[s["sim_yr"].between(0, 3) & s["age"].between(27, 30) & (s["mpg"] >= 15) & (s["gp"] >= 30)].sort_values("season").groupby(["mode", "start", "seed", "arm", "pid"]).first().reset_index()
    fa_map = s[(s["mpg"] >= 15) & (s["gp"] >= 30)].groupby(["mode", "start", "seed", "arm", "pid"])["age"].max()
    coh = coh.set_index(["mode", "start", "seed", "arm", "pid"])
    coh["fa"] = fa_map
    coh["fa"] = coh["fa"].fillna(coh["age"])
    coh = coh.reset_index()

    rows_ab = []
    for arm in ["PX9r_MAIN", "AB_S3", "AB_P2", "AB_P2_iid"]:
        x = s[(s["arm"] == arm) & s["sim_yr"].between(5, 19)]
        n_ls = x.groupby(["mode", "start", "seed", "season"]).ngroups
        # dOVR at 30-37 & 38+
        tr = s[(s["arm"] == arm) & s["s1"] & s["sim_yr"].between(1, 18)].copy()
        tr["ad"] = tr["age"] + 1
        d30 = tr[tr["ad"].between(30, 37)]["ovr1"] - tr[tr["ad"].between(30, 37)]["ovr"]
        d38 = tr[tr["ad"] >= 38]["ovr1"] - tr[tr["ad"] >= 38]["ovr"]
        # persistence 29-35 mp82>=400
        c4 = s[(s["arm"] == arm) & s["s1"] & s["s2"] & s["s3"] & s["s4"] & s["age"].between(29, 35) & (s["mp82"] >= 400)]
        # bad streak prob: among age 31-35 with d1_ovr <= -3 in yr t, what is P(d1_ovr <= -2 in yr t+1)?
        t31 = s[(s["arm"] == arm) & s["s1"] & s["s2"] & s["age"].between(31, 35)].copy()
        t31["d1"] = t31["ovr1"] - t31["ovr"]
        t31["d2"] = t31["ovr2"] - t31["ovr1"]
        bad = t31[t31["d1"] <= -3]
        p_repeat_bad = float((bad["d2"] <= -2).mean()) if len(bad) else np.nan
        # 24-27 star (bpm>=2.5) survival
        st = s[(s["arm"] == arm) & (s["sim_yr"] <= 8) & s["age"].between(24, 27) & (s["bpm"] >= 2.5) & (s["mpg"] >= 25) & (s["gp"] >= 40)].sort_values("season").groupby(["mode", "start", "seed", "pid"]).first().reset_index()
        idx_s = s[s["arm"] == arm].set_index(["mode", "start", "seed", "pid", "age"])[["mpg", "gp", "bpm"]]
        st35_r, st35_b = [], []
        for mo, sy, sd, pid in zip(st["mode"], st["start"], st["seed"], st["pid"]):
            try:
                r = idx_s.loc[(mo, sy, sd, pid, 35)]
                if isinstance(r, pd.DataFrame): r = r.iloc[0]
                st35_r.append((r["mpg"] >= 20) & (r["gp"] >= 30))
                st35_b.append((r["mpg"] >= 25) & (r["gp"] >= 35) & (r["bpm"] >= 2.0))
            except KeyError:
                st35_r.append(False); st35_b.append(False)

        c_a = coh[coh["arm"] == arm]
        # Ceiling in yr 10-19
        late = x[x["sim_yr"] >= 10]
        gl = late.groupby(["mode", "start", "seed", "season"])
        rows_ab.append({
            "arm": arm, "n_ls": n_ls,
            "d30_37_m": round(float(d30.mean()), 3), "d30_37_sd": round(float(d30.std()), 3),
            "d38p_m": round(float(d38.mean()), 2),
            "n_50_59": round(float(x["ovr"].between(50, 59).sum() / n_ls), 1),
            "n_60p": round(float((x["ovr"] >= 60).sum() / n_ls), 1),
            "n_70p_L": round(float((late["ovr"] >= 70).sum() / gl.ngroups), 2),
            "max_ovr_L": round(float(gl["ovr"].max().mean()), 2),
            "n38_15": round(float(((x["age"] >= 38) & (x["mpg"] >= 15) & (x["gp"] >= 30)).sum() / n_ls), 1),
            "n40_20": round(float(((x["age"] >= 40) & (x["mpg"] >= 20) & (x["gp"] >= 30)).sum() / n_ls), 1),
            "S34": round(float((c_a["fa"] >= 34).mean()), 3),
            "S36": round(float((c_a["fa"] >= 36).mean()), 3),
            "S38": round(float((c_a["fa"] >= 38).mean()), 3),
            "S40": round(float((c_a["fa"] >= 40).mean()), 3),
            "vr3_ovr": round(float(np.var(c4["ovr3"] - c4["ovr"]) / (3 * np.var(c4["ovr1"] - c4["ovr"]))), 3),
            "cd13_ovr": round(float((c4["ovr1"] - c4["ovr"]).corr(c4["ovr3"] - c4["ovr2"])), 3),
            "vr3_bpm": round(float(np.var(c4["bpm3"] - c4["bpm"]) / (3 * np.var(c4["bpm1"] - c4["bpm"]))), 3),
            "p_rep_bad": round(p_repeat_bad, 3),
            "st35": f"{np.mean(st35_r):.3f}/{np.mean(st35_b):.3f}",
        })
    print(pd.DataFrame(rows_ab).to_string(index=False))

    # 2. Check Surgical v2 vs v1 on exact matched cells where v2 completed
    v2_cells = sorted(set(zip(df[df["arm"] == "AB_P2v2"]["mode"], df[df["arm"] == "AB_P2v2"]["start"], df[df["arm"] == "AB_P2v2"]["seed"])))
    print(f"\n=== 2. SURGICAL V2 vs V1 COMPARISON ON MATCHED CELLS {v2_cells} ===")
    m_v2 = pd.Series(False, index=df.index)
    for mo, st, sd in v2_cells:
        m_v2 |= (df["mode"] == mo) & (df["start"] == st) & (df["seed"] == sd)
    sub_v2 = df[m_v2 & df["arm"].isin(["PX9r_MAIN", "AB_S3", "AB_S3v2", "AB_P2", "AB_P2v2"])].copy()
    ac.FOCUS_ARMS = ["PX9r_MAIN", "AB_S3", "AB_S3v2", "AB_P2", "AB_P2v2"]
    ac.run_part1_gamesim(sub_v2, nba)
    ac.run_part2_censoring_and_economy(sub_v2, tdf[m_v2], nba)
    ac.run_part3_regressions_and_ecology(sub_v2)


if __name__ == "__main__":
    main()
