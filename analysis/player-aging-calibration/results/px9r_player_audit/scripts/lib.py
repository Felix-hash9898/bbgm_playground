"""Load BBGM audit league archives into flat tables (player-season)."""
import glob, gzip, json, os
from functools import lru_cache
import pandas as pd

ROOT = "/private/tmp/claude-501/s/334024525060/scratchpad/data"
SK = ["hgt", "stre", "spd", "jmp", "endu", "ins", "dnk", "ft", "fg", "tp", "oiq", "diq", "drb", "pss", "reb"]


def find(arm, start, seed, kind=None):
    pats = [f"{ROOT}/*/*__{arm}__{start}__{seed}/full__*.json.gz"]
    hits = [h for p in pats for h in glob.glob(p)]
    if kind:
        hits = [h for h in hits if f"/{kind}__" in h]
    assert len(hits) == 1, (arm, start, seed, kind, hits)
    return hits[0]


@lru_cache(maxsize=8)
def load(path):
    with gzip.open(path) as f:
        return json.load(f)


def player_seasons(d):
    """One row per player-season (season >= start): ratings of that season (post-preseason development),
    regular-season stats summed over teams, age, team of most minutes."""
    start = d["start"]
    rows = []
    for p in d["players"]:
        st = {}
        for s in p["stats"]:
            if s["season"] < start:
                continue
            a = st.setdefault(s["season"], {"tids": {}, "gp": 0, "min": 0, "pts": 0, "drb": 0, "orb": 0, "ast": 0,
                                             "stl": 0, "blk": 0, "tov": 0, "fga": 0, "fg": 0, "tpa": 0, "tp": 0,
                                             "fta": 0, "ft": 0, "ows": 0, "dws": 0, "per_w": 0, "bpm_w": 0, "vorp": 0, "ewa": 0, "gs": 0})
            for k in ["gp", "gs", "min", "pts", "drb", "orb", "ast", "stl", "blk", "tov", "fga", "fg", "tpa", "tp", "fta", "ft", "ows", "dws", "vorp", "ewa"]:
                a[k] += s.get(k, 0) or 0
            a["per_w"] += (s.get("per", 0) or 0) * s["min"]
            a["bpm_w"] += ((s.get("obpm", 0) or 0) + (s.get("dbpm", 0) or 0)) * s["min"]
            a["tids"][s["tid"]] = a["tids"].get(s["tid"], 0) + s["min"]
        rr = {}
        for r in p["ratings"]:
            rr[r["season"]] = r  # last row of a season wins (injury rows appended)
        sal = {}
        for s in p.get("salaryHistory") or []:
            sal[s["season"]] = sal.get(s["season"], 0) + s["amount"]
        for season, r in rr.items():
            if season < start:
                continue
            a = st.get(season)
            row = {"pid": p["pid"], "name": f'{p["firstName"]} {p["lastName"]}', "srID": p["srID"], "real": p["real"],
                   "born": p["born"], "age": season - p["born"], "season": season, "draftYear": p["draft"]["year"],
                   "draftRound": p["draft"]["round"], "draftPick": p["draft"]["pick"], "retiredYear": p["retiredYear"],
                   "ovr": r["ovr"], "pot": r["pot"], "pos": r["pos"], "skills": ",".join(r.get("skills") or []),
                   "salary": sal.get(season, 0), "hgtIn": p["hgt"]}
            for k in SK:
                row["r_" + k] = r[k]
            if a:
                row.update({k: a[k] for k in a if k != "tids"})
                row["tid"] = max(a["tids"], key=a["tids"].get) if a["tids"] else None
                m = max(a["min"], 1e-9)
                row["per"] = a["per_w"] / m
                row["bpm"] = a["bpm_w"] / m
                g = max(a["gp"], 1)
                row["mpg"] = a["min"] / g
                row["ppg"] = a["pts"] / g
                row["rpg"] = (a["drb"] + a["orb"]) / g
                row["apg"] = a["ast"] / g
                row["ws"] = a["ows"] + a["dws"]
                row["ts"] = a["pts"] / (2 * (a["fga"] + 0.44 * a["fta"])) if a["fga"] + a["fta"] > 0 else None
                row["tp_pct"] = a["tp"] / a["tpa"] if a["tpa"] > 0 else None
                row["ft_pct"] = a["ft"] / a["fta"] if a["fta"] > 0 else None
                row["tpa_pg"] = a["tpa"] / g
            else:
                row.update({"gp": 0, "min": 0, "mpg": 0, "tid": None})
            rows.append(row)
    df = pd.DataFrame(rows)
    return df.sort_values(["pid", "season"]).reset_index(drop=True)


def team_names(d):
    return {t["tid"]: t["abbrev"] for t in d["teams"]}


def champions(d):
    out = {}
    for ts in d["teamSeasons"]:
        if ts["season"] >= d["start"] and ts.get("playoffRoundsWon", -1) >= 4:
            out[ts["season"]] = ts["tid"]
    return out
