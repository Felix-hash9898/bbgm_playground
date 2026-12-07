"""Growth round 6, study 62: are young breakthroughs Gaussian accumulation or rare large jumps? (fat tails)

Same-player lasting change dz_h (h = 1, 2, 3; anchor age 19-23; regular both ends; z within world-season).
Measurement noise is roughly Gaussian, so excess kurtosis and tail shares (|dz| > 2.5 SD of dz) beyond the sim's
(Gaussian growth, clipped at 3 sd) mean real development has rare large moves.  Also the 2-season jump persistence:
corr(dz_{t->t+1}, dz_{t+1->t+3}) for players with a large first jump (top 5%): a real breakthrough should persist,
a lucky season should revert.
Output: results/g6/tails.csv
"""
import importlib.util, os
import numpy as np
import pandas as pd
from scipy import stats

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("c", os.path.join(ROOT, "scripts/352_g6_paired_components.py"))
c = importlib.util.module_from_spec(spec); spec.loader.exec_module(c)
CH = ["bpm", "use36", "ast36", "pts36"]


def frame(d, key):
    a = d[d.reg].set_index([key, "season"])[["age"] + ["z_" + x for x in CH]]
    rows = []
    for h in [1, 2, 3]:
        b = a.copy(); b.index = pd.MultiIndex.from_arrays([b.index.get_level_values(0), b.index.get_level_values(1) - h])
        j = a.join(b, rsuffix="_h", how="inner"); j = j[j.age.between(19, 23)]
        for x in CH:
            v = (j[f"z_{x}_h"] - j[f"z_{x}"]).dropna()
            v = (v - v.mean()) / v.std()
            rows.append({"h": h, "ch": x, "n": len(v), "kurt": stats.kurtosis(v), "tail25": np.mean(np.abs(v) > 2.5),
                         "up25": np.mean(v > 2.5)})
    # persistence of big one-year jumps (bpm)
    b1 = a.copy(); b1.index = pd.MultiIndex.from_arrays([b1.index.get_level_values(0), b1.index.get_level_values(1) - 1])
    b3 = a.copy(); b3.index = pd.MultiIndex.from_arrays([b3.index.get_level_values(0), b3.index.get_level_values(1) - 3])
    j = a.join(b1, rsuffix="_1", how="inner").join(b3, rsuffix="_3", how="inner")
    j = j[j.age.between(19, 23)]
    d1 = j.z_bpm_1 - j.z_bpm
    d13 = j.z_bpm_3 - j.z_bpm_1
    big = d1 >= d1.quantile(.95)
    pers = {"big_jump_mean": d1[big].mean(), "next2_mean_after_big": d13[big].mean(), "keep_share": 1 + d13[big].mean() / d1[big].mean(),
            "n_big": int(big.sum())}
    return pd.DataFrame(rows), pers


def main():
    r = pd.read_parquet(os.path.join(ROOT, "data/nba_player_seasons.parquet"))
    r = r[r.season >= 1990].copy(); r["gscale"] = (r.team_games / 82).clip(.5, 1).fillna(1)
    r = c.zs(c.rates(r), ["season"])
    s = pd.read_parquet(os.path.join(ROOT, "data/g6_panel.parquet")); s["gscale"] = 1.0; s = c.rates(s)
    s["key"] = s.start.astype(str) + "_" + s.seed.astype(str) + "_" + s.pid.astype(str)
    out, P = [], []
    W = {"real": (r, "slug")}
    for arm in sorted(s.arm.unique()):
        x = s[s.arm == arm].copy(); x["season"] = x.season + (x.seed % 1000) * 100
        W[arm] = (c.zs(x, ["season"]), "key")
    for w, (d, key) in W.items():
        T, pers = frame(d, key); T["world"] = w; out.append(T); P.append({"world": w, **pers})
    T = pd.concat(out)
    T.to_csv(os.path.join(ROOT, "results/g6/tails.csv"), index=False)
    pd.set_option("display.width", 200)
    print(T.pivot_table(index=["h", "ch"], columns="world", values=["kurt", "tail25"]).round(3).to_string())
    print(pd.DataFrame(P).round(3).to_string(index=False))


if __name__ == "__main__":
    main()
