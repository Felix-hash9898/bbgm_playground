"""Build pooled player-season table across archives -> data/pool_<tag>.pkl
usage: pool.py TAG GLOB"""
import glob, gzip, json, re, sys
import pandas as pd
from lib import player_seasons, ROOT

tag, pat = sys.argv[1], sys.argv[2]
frames = []
meta = []
for f in sorted(glob.glob(f"{ROOT}/{pat}/full__*.json.gz")):
    folder = f.split("/")[-2]
    kind = folder.split("__")[0]
    with gzip.open(f) as fh:
        d = json.load(fh)
    df = player_seasons(d)
    df = df[df.season < d["start"] + d["years"]]
    df["arm"], df["start"], df["seed"], df["kind"], df["years"] = d["arm"], d["start"], d["seed"], kind, d["years"]
    # retirement / team info
    frames.append(df)
    champs = {ts["season"]: ts["tid"] for ts in d["teamSeasons"] if ts["season"] >= d["start"] and ts.get("playoffRoundsWon", -1) >= 4}
    for ts in d["teamSeasons"]:
        if ts["season"] >= d["start"] and ts["season"] < d["start"] + d["years"]:
            meta.append({"arm": d["arm"], "start": d["start"], "seed": d["seed"], "kind": kind, "season": ts["season"],
                         "tid": ts["tid"], "won": ts["won"], "lost": ts["lost"], "rounds": ts.get("playoffRoundsWon", -1),
                         "ovrStart": ts.get("ovrStart"), "ovrEnd": ts.get("ovrEnd"), "payroll": ts.get("payrollEndOfSeason"),
                         "avgAge": ts.get("avgAge")})
    print(folder, len(df))
pd.concat(frames).to_pickle(f"{ROOT}/pool_{tag}.pkl")
pd.DataFrame(meta).to_pickle(f"{ROOT}/teams_{tag}.pkl")
