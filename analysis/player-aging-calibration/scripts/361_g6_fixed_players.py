"""Growth round 6, study 61: fixed-player development experiment (offline, same players, same start ratings).

Players: every real player in the 2011 / 2016 / 2018 openings (opening ratings, identical in all arms, study 50) and
every real draft prospect of the drafts in the 10-season window (draft-class ratings before the draft, identical in
all arms), each followed for 8 developments from his start age, whatever happens to him (no rotation, injury,
retirement or contract: pure growth-rule experiment).  REPS replicate seeds per model.
Models: OLD (verbatim formula via bbgm_dev), PD8, PD9 (A + C + R), PD9A, PD9C, PD9R.
Reported (rating level, OVR with the real fudge-factor formula):
 young (start age <= 22): dOVR SD at 3 / 6 years, peak - start (max over 8 yrs) SD, P(peak >= 65 / 70) by start OVR
   band; first-round failure = start OVR in the top 14 of its class and peak < start + 3; peak vs final (year 8).
 veterans (start age 30-33): mean change over 6 years of oiq, pss, drb, reb, ft, tp, OVR; share with oiq <= 40 at 38+.
 shooting: SD of ft after 8 years, players 24-28 at start.
Output: results/g6/fixed_players.csv
"""
import glob, gzip, json, os, sys

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import pd_model as M  # noqa: E402

REPS = int(os.environ.get("REPS", 20))
YEARS = 8


def players():
    rows = []
    for st, seed in [(2011, 101), (2016, 201), (2018, 301)]:
        f = glob.glob(os.path.join(ROOT, f"results/pd8_historical_audit/run_*/OLD__{st}__{seed}/full__*.json.gz"))[0]
        J = json.load(gzip.open(f))
        for p in J["players"]:
            if not p["real"]:
                continue
            r = [x for x in p["ratings"] if x["season"] == st]
            if r and p["tid"] is not None and (p["draft"]["year"] or 0) < st and (p["retiredYear"] is None or p["retiredYear"] > st):
                rr = r[0]
                rows.append({"league": st, "kind": "opening", "srID": p["srID"], "age": st - p["born"],
                             "hgt": rr["hgt"], **{k: rr[k] for k in M.KEYS}, "class": None})
        for c in J["draftClasses"]:
            for x in c["prospects"]:
                if x["real"]:
                    rr = x["ratings"]
                    rows.append({"league": st, "kind": "prospect", "srID": x["srID"], "age": c["season"] - x["born"],
                                 "hgt": rr["hgt"], **{k: rr[k] for k in M.KEYS}, "class": c["season"]})
    P = pd.DataFrame(rows).drop_duplicates(["league", "kind", "srID"])
    return P[P.age.between(18, 36)].reset_index(drop=True)


def main():
    P = players()
    R0 = P[M.KEYS].to_numpy(float)
    h0 = P.hgt.to_numpy(float)
    a0 = P.age.to_numpy(float)
    ovr0 = M.ovr(h0, R0)
    P["ovr0"] = ovr0
    # class rank for prospects (top 14 by start OVR within class) = lottery-level entrants
    P["top14"] = False
    pr = P.kind == "prospect"
    P.loc[pr, "top14"] = P[pr].groupby(["league", "class"]).ovr0.rank(ascending=False, method="first") <= 14
    models = {"OLD": M.OLD, "PD8": M.PD8, "PD9": M.PD9, "PD9A": M.PD9A, "PD9C": M.PD9C, "PD9R": M.PD9R, "PD9U": M.PD9U}
    out = []
    for name, mk in models.items():
        model = mk()
        for rep in range(REPS):
            path, hp = M.run(model, R0, h0, a0, YEARS, seed=1000 + rep)
            O = np.stack([M.ovr(hp[y], path[y]) for y in range(YEARS + 1)])  # (Y+1, n)
            d = {"model": name, "rep": rep}
            young = a0 <= 22
            d["young_dOVR3_sd"] = np.std(O[3, young] - O[0, young])
            d["young_dOVR6_sd"] = np.std(O[6, young] - O[0, young])
            d["young_dOVR6_mean"] = np.mean(O[6, young] - O[0, young])
            pk = O[1:, :].max(0)
            d["young_gain_sd"] = np.std(pk[young] - O[0, young])
            for lo, hi in [(0, 42), (42, 49), (49, 56), (56, 100)]:
                b = young & (O[0] >= lo) & (O[0] < hi)
                d[f"p65_{lo}"] = np.mean(pk[b] >= 65)
                d[f"p70_{lo}"] = np.mean(pk[b] >= 70)
            t14 = P.top14.to_numpy()
            d["top14_fail"] = np.mean(pk[t14] < O[0, t14] + 3)
            d["top14_p65"] = np.mean(pk[t14] >= 65)
            nt = pr.to_numpy() & ~t14
            d["rest_p60"] = np.mean(pk[nt] >= 60)
            d["rest_p65"] = np.mean(pk[nt] >= 65)
            d["young_peak_minus_final"] = np.mean(pk[young] - O[YEARS, young])
            vet = (a0 >= 30) & (a0 <= 33)
            for k in ["oiq", "pss", "drb", "reb", "ft", "tp", "spd"]:
                i = M.KEYS.index(k)
                d[f"vet_d6_{k}"] = np.mean(path[6, vet, i] - path[0, vet, i])
            d["vet_d6_ovr"] = np.mean(O[6, vet] - O[0, vet])
            old = a0 + YEARS >= 38
            d["oiq_le40_at38plus"] = np.mean(path[YEARS, old & (a0 >= 30), M.KEYS.index("oiq")] <= 40)
            mid = (a0 >= 24) & (a0 <= 28)
            d["ft_sd_y0"] = np.std(path[0, mid, M.KEYS.index("ft")])
            d["ft_sd_y8"] = np.std(path[YEARS, mid, M.KEYS.index("ft")])
            out.append(d)
        print(name, "done", flush=True)
    T = pd.DataFrame(out)
    T.to_csv(os.path.join(ROOT, "results/g6/fixed_players.csv"), index=False)
    S = T.drop(columns="rep").groupby("model").mean().T
    pd.set_option("display.width", 200)
    print("players:", P.kind.value_counts().to_dict(), "young:", int((P.age <= 22).sum()))
    print(S[["OLD", "PD8", "PD9A", "PD9C", "PD9R", "PD9", "PD9U"]].round(3).to_string())


if __name__ == "__main__":
    main()
