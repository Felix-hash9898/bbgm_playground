"""Growth round 6, study 54: is the extra real lasting dispersion of young creation stats ability or role?

Same-player lasting changes dz (h = 3, anchor age 19-23, regular at both ends, z within world-season).
Tests (real 1990-2025 vs sim arms; in the sim, role is a deterministic function of ratings):
 A. Usage-efficiency covariance: corr(dz_use36, dz_ts).  Ability gains raise usage at stable or better efficiency;
    opportunity-driven usage gains lower TS (usage-efficiency trade-off).
 B. Team context: Var(dz) for players on the same team at both ends vs team changers (real: first_team; sim: tid).
    In the real record a larger variance for changers means opportunity/role moves the box channels.
 C. Opportunity instrument (real only): usage share vacated on the player's team between t and t+h
    (team-mates of season t with >= 500 min who are not on the team at t+h, their use36 x min share).
    If dz_use rises with vacated usage at a stable BPM, part of the lasting usage variance is opportunity.
Output: results/g6/role_vs_ability.csv
"""
import os
import importlib.util
import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("c", os.path.join(ROOT, "scripts/352_g6_paired_components.py"))
c = importlib.util.module_from_spec(spec); spec.loader.exec_module(c)
H = 3
CH = ["bpm", "use36", "ts", "fta36", "pts36", "ast36"]


def pairs(d, key, team):
    a = d[d.reg].set_index([key, "season"])
    b = a[["z_" + x for x in CH] + [team]].copy()
    b.index = pd.MultiIndex.from_arrays([b.index.get_level_values(0), b.index.get_level_values(1) - H])
    j = a[["age", team] + ["z_" + x for x in CH]].join(b, rsuffix="_h", how="inner")
    j = j[j.age.between(19, 23)]
    D = pd.DataFrame({x: j[f"z_{x}_h"] - j[f"z_{x}"] for x in CH})
    D["same_team"] = (j[team] == j[team + "_h"]).to_numpy()
    D["key"] = j.index.get_level_values(0); D["season"] = j.index.get_level_values(1)
    D["team"] = j[team].to_numpy()
    return D


def vacated(r):
    """real: usage-minutes share of season-t team-mates who are gone from the team at t+H"""
    r = r[r.n_teams == 1]
    by = {k: set(v.slug) for k, v in r.groupby(["first_team", "season"])}
    rows = []
    for (tm, s), g in r.groupby(["first_team", "season"]):
        nxt = by.get((tm, s + H))
        if nxt is None:
            continue
        g = g[g["min"] >= 500]
        tot = (g.use36 * g["min"]).sum()
        for sl in g.slug:
            others = g[g.slug != sl]
            gone = others[~others.slug.isin(nxt)]
            rows.append({"key": sl, "season": s, "vac": (gone.use36 * gone["min"]).sum() / max(tot, 1)})
    return pd.DataFrame(rows)


def main():
    r = pd.read_parquet(os.path.join(ROOT, "data/nba_player_seasons.parquet"))
    r = r[r.season >= 1990].copy(); r["gscale"] = (r.team_games / 82).clip(0.5, 1).fillna(1)
    r = c.zs(c.rates(r), ["season"])
    W = {"real": pairs(r, "slug", "first_team")}
    s = pd.read_parquet(os.path.join(ROOT, "data/g6_panel.parquet")); s["gscale"] = 1.0; s = c.rates(s)
    for arm in sorted(s.arm.unique()):
        x = s[s.arm == arm].copy()
        x["key"] = x.start.astype(str) + "_" + x.seed.astype(str) + "_" + x.pid.astype(str)
        x["season"] = x.season + (x.seed % 1000) * 100
        x = c.zs(x, ["season"])
        W[arm] = pairs(x, "key", "tid")
    rows = []
    for w, D in W.items():
        rows.append({"world": w, "test": "A corr(dz_use, dz_ts)", "all": D.use36.corr(D.ts),
                     "same": D[D.same_team].use36.corr(D[D.same_team].ts), "chg": D[~D.same_team].use36.corr(D[~D.same_team].ts)})
        for ch in CH:
            rows.append({"world": w, "test": f"B var dz {ch}", "all": D[ch].var(), "same": D[D.same_team][ch].var(),
                         "chg": D[~D.same_team][ch].var()})
        rows.append({"world": w, "test": "n", "all": len(D), "same": D.same_team.sum(), "chg": (~D.same_team).sum()})
    T = pd.DataFrame(rows)
    pd.set_option("display.width", 200)
    print(f"h = {H}, anchor age 19-23"); print(T.pivot_table(index="test", columns="world", values=["all", "same", "chg"]).round(3).to_string())
    V = vacated(r)
    D = W["real"].reset_index(drop=True).merge(V, on=["key", "season"])
    D = D[D.same_team]
    X = np.column_stack([np.ones(len(D)), D.vac])
    out = []
    for ch in CH:
        b, res, *_ = np.linalg.lstsq(X, D[ch].to_numpy(), rcond=None)
        e = D[ch].to_numpy() - X @ b
        se = np.sqrt(e.var() / ((D.vac - D.vac.mean()) ** 2).sum())
        out.append({"ch": ch, "slope_per_vac": b[1], "se": se, "sd_vac": D.vac.std(),
                    "var_explained_by_vac": (b[1] * D.vac.std()) ** 2, "var_dz": D[ch].var()})
    O = pd.DataFrame(out)
    print("C. stayers: dz on vacated team usage share (real)", len(D)); print(O.round(3).to_string(index=False))
    T.to_csv(os.path.join(ROOT, "results/g6/role_vs_ability.csv"), index=False)
    O.to_csv(os.path.join(ROOT, "results/g6/role_vacated_usage.csv"), index=False)


if __name__ == "__main__":
    main()
