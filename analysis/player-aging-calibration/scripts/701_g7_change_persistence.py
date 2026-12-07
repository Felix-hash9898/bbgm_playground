"""Growth round 7, study 1: do true skill changes persist, revert, or behave as a random walk? Real NBA vs native sims.

For a channel with per-season value p (league-season mean removed), consecutive seasons with a stable role
(>= 1000 minutes scaled to 82 games, plus an attempt floor for accuracy channels):
  d_t = p_t - p_{t-1};  p = theta + eps, eps = sampling noise, independent across seasons, variance nv known
  (binomial for shares and accuracies, Poisson for per-36 counts).
  Var_true(d) = Var(d_t) - E[nv_t + nv_{t-1}]
  lag1_true   = Cov(d_t, d_{t+1}) + E[nv_t]          (the middle season is shared)
  lag2        = Cov(d_t, d_{t+2})                    (no shared season: no correction needed)
  rho1 = lag1_true / Var_true,  rho2 = lag2 / Var_true
  VR(h) = (Var(p_{t+h} - p_t) - noise) / (h * Var_true(d))
Random walk: rho1 = rho2 = 0, VR = 1.  Persistent individual trend (momentum): > 0, VR > 1.  Mean reversion: < 0, VR < 1.
Role and health also move per-36 rates, so a negative rho1 in those channels is partly role, not skill.
Standard errors: Poisson bootstrap over players (200 draws).
In the native sims the ratings themselves are known: the same statistics on the rating changes are printed as a check
(PD9U draws independent yearly changes, so its rating rho1/rho2 are ~0 by construction).
Output: results/g7/change_persistence.csv
"""
import os
import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TAB = os.path.join(ROOT, "results/pd9u_independent/player_paths/tables")
CH = {  # name: (made, attempts, kind, attempt floor)
    "ft_pct": ("ft", "fta", "binom", 100), "tp_pct": ("tp", "tpa", "binom", 100),
    "tpar": ("tpa", "fga", "binom", 200), "ftr": ("fta", "fga", "pois2", 200),
    "rim_share": ("fgaAtRim", "fga", "binom", 200), "mid_share": ("fgaMidRange", "fga", "binom", 200),
    "mid_pct": ("fgMidRange", "fgaMidRange", "binom", 100), "rim_pct": ("fgAtRim", "fgaAtRim", "binom", 100),
    "ast36": ("ast", "min", "pois36", 0), "tov36": ("tov", "min", "pois36", 0), "orb36": ("orb", "min", "pois36", 0),
    "drb36": ("drb", "min", "pois36", 0), "stl36": ("stl", "min", "pois36", 0), "blk36": ("blk", "min", "pois36", 0),
    "plays36": ("plays", "min", "pois36", 0), "bpm": ("bpm", None, "raw", 0),
}
RATINGS = ["stre", "spd", "jmp", "endu", "ins", "dnk", "ft", "fg", "tp", "oiq", "diq", "drb", "pss", "reb"]
BANDS = [("<=23", 0, 23), ("24-27", 24, 27), ("28-31", 28, 31), ("32+", 32, 50)]
B = 200
MINF = float(os.environ.get("G7_MIN", "1000"))  # minutes floor per season, scaled to 82 games


def real_panel():
    r = pd.read_parquet(os.path.join(ROOT, "data/nba_player_seasons.parquet"))
    r = r[(r.season >= 1985) & (r.season <= 2025)].copy()
    z = pd.read_parquet(os.path.join(TAB, "nba_player_years.parquet"),
                        columns=["slug", "season", "fgaAtRim", "fgaMidRange", "fgAtRim", "fgMidRange"])
    r = r.merge(z, on=["slug", "season"], how="left")
    r["key"], r["grp"], r["era"] = r.slug, "NBA", r.season.astype(str)
    games = r.groupby("season").team_games.transform("max").clip(lower=1)
    r["mp82"] = r["min"] * 82 / games
    return r


def sim_panel(file="native_player_years.parquet", tag=""):
    path = os.path.join(TAB, file)
    if file == "native_player_years.parquet" and os.environ.get("G7_NATIVE"):
        path = os.environ.get("G7_PANEL") or os.path.join(ROOT, "results/g7/native_player_years_g7.parquet")  # audit OLD / PD9U + R7 candidates
    s = pd.read_parquet(path)
    s = s[s.gp > 0].copy()
    s["arm"] = s.arm + tag
    s["key"] = s.arm + "/" + s.start.astype(str) + "/" + s.seed.astype(str) + "/" + s.pid.astype(str)
    s["grp"], s["era"] = s.arm, s.arm + s.start.astype(str) + s.seed.astype(str) + "_" + s.season.astype(str)
    return s


def values(d, name):
    made, att, kind, floor = CH[name]
    d = d.copy()
    if "plays" not in d:
        d["plays"] = d.fga + .44 * d.fta + d.tov
    if made not in d or d[made].isna().all():
        return None
    if kind == "raw":
        d["p"], d["nv"] = d[made], 0.0
        d["p"] = d.p - d.groupby("era").p.transform("mean")
        ok = d.mp82 >= MINF
        return d.loc[ok & d.p.notna(), ["grp", "key", "season", "age", "p", "nv"]]
    use = d[(d[att] > 0) & d[made].notna()].copy()
    lg = use.groupby("era")[[made, att]].transform("sum")
    if kind == "pois36":
        use["p"] = 36 * use[made] / use[att]
        use["nv"] = 36 * use.p / use[att]
        league = 36 * lg[made] / lg[att]
    else:
        use["p"] = use[made] / use[att]
        q = use.p.clip(.02, .98)
        use["nv"] = q * (1 - q) / use[att] if kind == "binom" else 2 * use.p / use[att]
        league = lg[made] / lg[att]
    use["p"] = use.p - league
    ok = (use.mp82 >= MINF) & (use[att] >= floor)
    return use.loc[ok, ["grp", "key", "season", "age", "p", "nv"]]


def shifted(v, k):
    w = v[["key", "season", "p", "nv"]].copy()
    w["season"] -= k
    return w.rename(columns={"p": f"p{k}", "nv": f"nv{k}"})


def boot_cov(key, x, y, rng):
    """Cov(x, y) with a Poisson bootstrap over players."""
    codes, uniq = pd.factorize(key)
    n = len(uniq)
    W = rng.poisson(1.0, size=(B, n)).astype(float)
    agg = lambda a: np.bincount(codes, weights=a, minlength=n)
    S1, Sx, Sy, Sxy = agg(np.ones_like(x)), agg(x), agg(y), agg(x * y)
    w1, wx, wy, wxy = W @ S1, W @ Sx, W @ Sy, W @ Sxy
    boot = wxy / w1 - (wx / w1) * (wy / w1)
    point = np.mean(x * y) - np.mean(x) * np.mean(y)
    return point, boot


def stats_for(v):
    """v: one group's eligible seasons. Returns rows per age band."""
    a = v.merge(shifted(v, -1), on=["key", "season"]).rename(columns={"p-1": "pm1", "nv-1": "nvm1"})
    a = a.merge(shifted(v, 1), on=["key", "season"], how="left")
    rows = []
    rng = np.random.default_rng(7)
    for name, lo, hi in BANDS:
        x = a[a.age.between(lo, hi)]
        if len(x) < 60:
            continue
        d0 = (x.p - x.pm1).to_numpy()  # d_t (t = this season)
        nv_pair = (x.nv + x.nvm1).mean()
        var_raw, var_b = boot_cov(x.key.to_numpy(), d0, d0, rng)
        var_true, vt_b = var_raw - nv_pair, var_b - nv_pair
        row = {"band": name, "n_pairs": len(x), "players": x.key.nunique(), "var_raw": var_raw, "noise_pair": nv_pair,
               "var_true": var_true, "noise_share": nv_pair / var_raw if var_raw > 0 else np.nan}
        # lag 1: d_t and d_{t+1} = p_{t+1} - p_t
        y = x.dropna(subset=["p1"])
        if len(y) >= 60:
            c1, c1b = boot_cov(y.key.to_numpy(), (y.p - y.pm1).to_numpy(), (y.p1 - y.p).to_numpy(), rng)
            mid = y.nv.mean()
            row.update(n_lag1=len(y), lag1_raw=c1, rho1=(c1 + mid) / var_true, rho1_se=np.std((c1b + mid) / vt_b))
        # lag 2: d_t and d_{t+2} = p_{t+2} - p_{t+1}
        z = x.merge(shifted(v, 2), on=["key", "season"]).dropna(subset=["p1"])
        if len(z) >= 60:
            c2, c2b = boot_cov(z.key.to_numpy(), (z.p - z.pm1).to_numpy(), (z.p2 - z.p1).to_numpy(), rng)
            row.update(n_lag2=len(z), lag2=c2, rho2=c2 / var_true, rho2_se=np.std(c2b / vt_b))
        # variance ratio over h = 2, 3, 4 (start season t-1, end t-1+h)
        for h in (2, 3, 4):
            q = x.dropna(subset=["p1"]) if h == 2 else x.drop(columns=["p1", "nv1"]).merge(shifted(v, h - 1), on=["key", "season"])
            if len(q) >= 60:
                dh = q[f"p{h - 1}"] - q.pm1
                row[f"VR{h}"] = (dh.var() - (q[f"nv{h - 1}"] + q.nvm1).mean()) / (h * var_true)
        rows.append(row)
    return rows


def rating_check(s):
    """Persistence of the rating changes themselves in the sims (direct growth seasons only)."""
    out = []
    s = s[s.source.eq("direct")]
    for arm, g in s.groupby("arm"):
        for k in RATINGS:
            v = g[["key", "season", "age", "d_" + k]].rename(columns={"d_" + k: "d"}).dropna()
            w = v[["key", "season", "d"]].copy()
            w["season"] -= 1
            j = v.merge(w, on=["key", "season"], suffixes=("", "_next"))
            w2 = v[["key", "season", "d"]].copy()
            w2["season"] -= 2
            j2 = v.merge(w2, on=["key", "season"], suffixes=("", "_n2"))
            for name, lo, hi in BANDS:
                a, b = j[j.age.between(lo, hi)], j2[j2.age.between(lo, hi)]
                out.append({"grp": arm, "channel": "rating_" + k, "band": name, "n_pairs": len(a),
                            "var_true": a.d.var(), "rho1": a.d.corr(a.d_next), "rho2": b.d.corr(b.d_n2)})
    return out


def main():
    real, sim = real_panel(), sim_panel()
    hist = sim_panel("historical_player_years.parquet", "_h")  # archived paired ablation: PD9 vs PD9U, 12 seeds each
    rows = []
    for name in CH:
        for src in (real, sim, hist):
            v = values(src, name)
            if v is None or v.empty:
                continue
            for grp, g in v.groupby("grp"):
                for r in stats_for(g):
                    rows.append({"grp": grp, "channel": name, **r})
    rows += rating_check(sim)  # the archive has no direct-growth flag, so only the native sims are checked
    T = pd.DataFrame(rows)
    T.to_csv(os.path.join(ROOT, "results/g7/change_persistence" + os.environ.get("G7_SUFFIX", "_native" if os.environ.get("G7_NATIVE") else "") + ".csv"), index=False)
    pd.set_option("display.width", 250)
    pd.set_option("display.max_rows", 400)
    box = T[~T.channel.str.startswith("rating_")]
    for col in ["rho1", "rho2", "VR3"]:
        print(f"\n{col} (se for rho in parentheses where available)")
        p = box.pivot_table(index=["channel", "band"], columns="grp", values=col).round(3)
        if col in ("rho1", "rho2"):
            se = box.pivot_table(index=["channel", "band"], columns="grp", values=col + "_se").round(3)
            p = p.astype(str) + " (" + se.astype(str) + ")"
        print(p.to_string())
    print("\nannual true-change sd (sqrt var_true)")
    print(np.sqrt(box.pivot_table(index=["channel", "band"], columns="grp", values="var_true").clip(lower=0)).round(4).to_string())
    print("\nnoise share of observed one-year change variance")
    print(box.pivot_table(index=["channel", "band"], columns="grp", values="noise_share").round(2).to_string())
    rc = T[T.channel.str.startswith("rating_")]
    print("\nrating-change persistence in the sims (rho1 / rho2)")
    print(rc.pivot_table(index=["channel", "band"], columns="grp", values=["rho1", "rho2"]).round(3).to_string())


if __name__ == "__main__":
    main()
