import pandas as pd, numpy as np, sys
tag = sys.argv[1]
P = pd.read_pickle(f"data/pool_{tag}.pkl")
P["off"] = P.season - P.start
rows = []
for (arm, off), d in P[P.gp > 0].groupby(["arm", "off"]):
    if off > 9: continue
    lgs = d.groupby(["start", "seed", "kind"])
    teams_games = 30 * 82
    pts = d.pts.sum() / lgs.ngroups / teams_games
    rows.append({"arm": arm, "yr": off, "team_ppg": round(pts, 1), "3PAr": round(d.tpa.sum() / d.fga.sum(), 3),
                 "3P%": round(d.tp.sum() / d.tpa.sum(), 3), "FT%": round(d.ft.sum() / d.fta.sum(), 3),
                 "FG%": round(d.fg.sum() / d.fga.sum(), 3), "ast/g": round(d.ast.sum() / lgs.ngroups / teams_games, 1),
                 "tov/g": round(d.tov.sum() / lgs.ngroups / teams_games, 1),
                 "top_ppg": round(d[d.gp >= 50].groupby(["start", "seed", "kind"]).ppg.max().mean(), 1),
                 "n30ppg": round((d[d.gp >= 50].ppg >= 30).sum() / lgs.ngroups, 2)})
r = pd.DataFrame(rows)
print(r.pivot(index="yr", columns="arm", values=["team_ppg", "3PAr", "3P%", "FT%", "top_ppg", "n30ppg"]).to_string())
