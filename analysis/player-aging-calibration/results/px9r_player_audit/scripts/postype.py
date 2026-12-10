import pandas as pd, numpy as np, sys
tag = sys.argv[1]
P = pd.read_pickle(f"data/pool_{tag}.pkl")
N = pd.read_parquet("px9r-audit/analysis/player-aging-calibration/data/nba_player_seasons.parquet")
N = N[(N.season >= 2001) & (N.season <= 2025)]
print("NBA pos_group values:", N.pos_group.value_counts().to_dict())
gmap = {"PG": "G", "SG": "G", "G": "G", "GF": "W", "SF": "W", "F": "W", "PF": "B", "FC": "B", "C": "B"}
P["pg"] = P.pos.map(gmap)
def share(d, gcol):
    reg = d[(d.mpg >= 25) & (d.gp >= 40)]
    out = {}
    for g, x in reg.groupby(gcol):
        out[g] = (round((x.age >= 34).mean(), 3), round((x.age >= 37).mean(), 3), len(x))
    return out
print("NBA share of 25mpg regulars aged >=34 / >=37 by pos:", share(N, "pos_group"))
for arm in ["OLD", "PX8k", "PX9r"]:
    d = P[(P.arm == arm) & (P.season >= P.start + 3)]
    print(arm, share(d, "pg"))
