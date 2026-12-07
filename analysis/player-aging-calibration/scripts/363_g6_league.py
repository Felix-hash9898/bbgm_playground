"""Growth round 6, study 63: league ecology, stars, awards and named careers in the native 10-season leagues.

Per arm, mean over cells (start x seed), at seasons start, start+5, start+9 (k = 0 / 5 / 9):
  age structure of regulars (>= 1000 min): mean age, share 35+, share <= 23, minutes share of <= 23;
  rating tiers on rosters with minutes: OVR >= 60 / 65 / 70 / 75 counts; OVR sd at 27-30;
  game level: top-10 BPM and PER (>= 1500 min), players >= 25 / 20 PPG, PER sd (>= 1000 min);
  awards: MVP age and his OVR, ROY points per game, champion's regular-season wins (all seasons pooled).
Named careers (real players, OVR / oiq / tp / pts / ast / bpm by season) are written to results/g6/careers_*.txt.
Output: results/g6/league.csv
"""
import glob, gzip, json, os
import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ARMS = os.environ.get("ARMS", "OLD,PD8,PD9,PD9A,PD9C,PD9R").split(",")
NAMED = ["jamesle01", "curryst01", "paulch01", "hardeja01", "duranke01", "nowitdi01", "duncati01", "garneke01",
         "antetgi01", "jokicni01", "butleji01", "goberru01", "siakapa01", "greendr01", "brunsja01", "tatumja01",
         "gilgesh01", "doncilu01", "youngtr01", "mitchdo01", "mortija01", "leonaka01"]


def main():
    P = pd.read_parquet(os.path.join(ROOT, "data/g6_panel.parquet"))
    P = P[P.arm.isin(ARMS)]
    rows = []
    for (arm, start, seed), d in P.groupby(["arm", "start", "seed"]):
        for k in [0, 5, 9]:
            x = d[d.season == start + k]
            reg = x[x["min"] >= 1000]
            big = x[x["min"] >= 1500]
            on = x[x["min"] > 0]
            ppg = on.pts / on.gp.clip(lower=1)
            rows.append({"arm": arm, "start": start, "seed": seed, "k": k, "age": reg.age.mean(),
                         "s35": (reg.age >= 35).mean(), "s23": (reg.age <= 23).mean(),
                         "min23": x.loc[x.age <= 23, "min"].sum() / x["min"].sum(),
                         "ovr60": (on.ovr0 >= 60).sum(), "ovr65": (on.ovr0 >= 65).sum(), "ovr70": (on.ovr0 >= 70).sum(),
                         "ovr75": (on.ovr0 >= 75).sum(), "ovr_sd_27_30": on[on.age.between(27, 30)].ovr0.std(),
                         "top10_bpm": big.bpm.nlargest(10).mean(), "top10_per": big.per.nlargest(10).mean(),
                         "ppg25": (ppg[on.gp >= 50] >= 25).sum(), "ppg20": (ppg[on.gp >= 50] >= 20).sum(),
                         "per_sd": reg.per.std()})
    T = pd.DataFrame(rows)
    T.to_csv(os.path.join(ROOT, "results/g6/league.csv"), index=False)
    pd.set_option("display.width", 250)
    print(T.groupby(["k", "arm"]).mean(numeric_only=True).drop(columns=["start", "seed"]).round(2).reindex(ARMS, level=1).to_string())
    # awards
    aw = []
    for d in sorted(glob.glob(os.path.join(ROOT, "results/*/run_*/*__*__*"))):
        f = glob.glob(d + "/full__*.json.gz")
        if not f:
            continue
        arm, start, seed = os.path.basename(d).split("__")
        if arm not in ARMS or start not in ("2011", "2016", "2018"):
            continue
        J = json.load(gzip.open(f[0]))
        pl = {p["pid"]: p for p in J["players"]}
        champs = {}
        for ps in J["playoffSeries"]:
            fin = ps["series"][-1][0] if ps.get("series") else None
            if fin:
                w = fin["home"] if fin["home"]["won"] > fin["away"]["won"] else fin["away"]
                champs[ps["season"]] = w["tid"]
        wins = {(t["season"], t["tid"]): t["won"] for t in J["teamSeasons"]}
        for a in J["awards"]:
            s = a["season"]
            if s <= int(start):
                continue
            mvp, roy = a.get("mvp"), a.get("roy")
            rec = {"arm": arm, "start": start, "seed": seed, "season": s}
            if mvp and mvp.get("pid") in pl:
                p = pl[mvp["pid"]]
                r = [x for x in p["ratings"] if x["season"] == s]
                rec.update({"mvp_age": s - p["born"], "mvp_ovr": r[0]["ovr"] if r else np.nan})
            if roy and roy.get("pid") in pl:
                rec["roy_ppg"] = roy.get("pts", np.nan)
            if s in champs:
                rec["champ_wins"] = wins.get((s, champs[s]), np.nan)
            aw.append(rec)
        # named careers
        with open(os.path.join(ROOT, f"results/g6/careers_{arm}_{start}_{seed}.txt"), "w") as fh:
            for p in J["players"]:
                if p["srID"] in NAMED:
                    st = {}
                    for s in p["stats"]:
                        if s["season"] >= int(start):
                            a = st.setdefault(s["season"], [0, 0, 0, 0, 0])
                            a[0] += s["gp"]; a[1] += s["pts"]; a[2] += s["ast"]; a[3] += s["min"]
                            a[4] += ((s.get("obpm") or 0) + (s.get("dbpm") or 0)) * s["min"]
                    fh.write(f"{p['firstName']} {p['lastName']} (born {p['born']})\n")
                    for r in p["ratings"]:
                        if r["season"] < int(start):
                            continue
                        a = st.get(r["season"])
                        line = f"  {r['season']} age {r['season'] - p['born']:>2} OVR {r['ovr']:>2} POT {r['pot']:>2} oiq {r['oiq']:>3} pss {r['pss']:>3} tp {r['tp']:>3} ft {r['ft']:>3} spd {r['spd']:>3} reb {r['reb']:>3}"
                        if a and a[0]:
                            line += f" | {a[0]:>2} gp {a[1] / a[0]:5.1f} ppg {a[2] / a[0]:4.1f} apg bpm {a[4] / max(a[3], 1):+5.1f}"
                        fh.write(line + "\n")
    A = pd.DataFrame(aw)
    A.to_csv(os.path.join(ROOT, "results/g6/awards.csv"), index=False)
    print(A.groupby("arm")[["mvp_age", "mvp_ovr", "roy_ppg", "champ_wins"]].agg(["mean", "min"]).round(1).reindex(ARMS).to_string())


if __name__ == "__main__":
    main()
