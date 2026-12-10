import pandas as pd, numpy as np, sys
pd.set_option("display.width", 250)
tag = sys.argv[1] if len(sys.argv) > 1 else "existing"
P = pd.read_pickle(f"data/pool_{tag}.pkl")
N = pd.read_parquet("px9r-audit/analysis/player-aging-calibration/data/nba_player_seasons.parquet")
N = N[(N.season >= 2001) & (N.season <= 2025)].copy()
print("NBA age check LeBron:", N[N.name.str.contains("LeBron")][["season","age"]].tail(2).values.tolist())
N["arm"] = "NBA"; N["lg"] = "NBA"
P["lg"] = P.arm + "_" + P.start.astype(str) + "_" + P.seed.astype(str) + "_" + P.kind
P["bpm"] = P["bpm"].astype(float)
# exclude first sim season (ratings are real-data opening, not model) for "model" metrics where noted
def per_season(df, cond):
    g = df[cond(df)].groupby(["lg", "season"]).size()
    tot = df.groupby(["lg", "season"]).size()
    return g.reindex(tot.index, fill_value=0)
rows = []
for name, df in [("NBA", N)] + [(a, P[P.arm == a]) for a in ["OLD", "PX8k", "PX9r"]]:
    q = df[(df.gp >= 20)]
    s = {}
    for lab, c in [("38+ mpg>=25", lambda d: (d.age >= 38) & (d.mpg >= 25) & (d.gp >= 20)),
                   ("40+ mpg>=20", lambda d: (d.age >= 40) & (d.mpg >= 20) & (d.gp >= 20)),
                   ("36+ mpg>=30", lambda d: (d.age >= 36) & (d.mpg >= 30) & (d.gp >= 20)),
                   ("40+ any gp", lambda d: (d.age >= 40) & (d.gp >= 1))]:
        if name != "NBA":
            sub = df[df.season >= df.start + 3]  # model-driven seasons
        else:
            sub = df
        s[lab] = per_season(sub, c).mean()
    reg = q[q.mpg >= 25]
    s["share age>=34 among 25mpg"] = (reg.age >= 34).mean()
    s["share age>=36 among 25mpg"] = (reg.age >= 36).mean()
    rows.append(pd.Series(s, name=name))
print(pd.DataFrame(rows).round(3).to_string())
