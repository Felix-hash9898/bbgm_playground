import sys
import pandas as pd
from lib import find, load, player_seasons
arm, start, seed, kind = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
names = sys.argv[5:]
df = player_seasons(load(find(arm, start, seed, kind)))
cols = ["season", "age", "ovr", "pot", "pos", "r_spd", "r_jmp", "r_endu", "r_stre", "r_ins", "r_dnk", "r_fg", "r_tp", "r_ft", "r_oiq", "r_diq", "r_drb", "r_pss", "r_reb", "mpg", "ppg", "rpg", "apg", "bpm", "salary"]
for n in names:
    s = df[(df.name == n) & (df.season < start + 10)][cols].copy()
    s.columns = [c.replace("r_", "") for c in cols]
    print(f"--- {n} [{arm} {start} {seed} {kind}]")
    print(s.round(1).to_string(index=False))
