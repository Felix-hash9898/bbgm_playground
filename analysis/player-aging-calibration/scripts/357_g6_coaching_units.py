"""Growth round 6, study 57: coaching effect in the correct units.

The audit regressed growth on teamSeasons.expenseLevels.coaching / 100, but expenseLevels accumulate the budget level
once per game (writeTeamStats: += t.budget.coaching), so the raw value is ~ level x games (~ 34 x 82 = 2788 at the
default).  develop() receives getLevelLastThree: the game-weighted mean level of the last three team seasons (1-100).
Here: level = expenseLevels.coaching / gp per team-season, 3-season game-weighted mean as of the preseason in which
the player is developed (seasons s-2..s for development s -> s+1), team = the player's team in season s+1.
Outcome: healthy development of the mean of the 14 developable ratings, r0[s+1] - r1[s], ages 19-23 and 31+.
Theory (developSeason.pd): mean change m is multiplied by 1 + sign(m) * coachingEffect(level),
coachingEffect = 0.09 * levelToEffect(level): -0.072 at level 10, 0 at 34, +0.093 at level 90.
Output: printed (results/g6/coaching_units.txt)
"""
import glob, gzip, json, os
import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SK = ["stre", "spd", "jmp", "endu", "ins", "dnk", "ft", "fg", "tp", "oiq", "diq", "drb", "pss", "reb"]


def lvl_eff(level):
    x = 3 * (round(level) - 1) / 99 - 1
    return 0.09 * (1.1 * x if x < 0 else 1.1 * np.tanh(x))


def main():
    P = pd.read_parquet(os.path.join(ROOT, "data/g6_panel.parquet"))
    out = []
    for d in sorted(glob.glob(os.path.join(ROOT, "results/pd8_historical_audit/run_*/*__*__*"))):
        J = json.load(gzip.open(glob.glob(d + "/full__*.json.gz")[0]))
        ts = pd.DataFrame([{"tid": t["tid"], "season": t["season"], "lv": t["expenseLevels"]["coaching"],
                            "gp": t["won"] + t["lost"] + (t.get("tied") or 0) + (t.get("otl") or 0)} for t in J["teamSeasons"]])
        ts = ts[ts.gp > 0]
        lv = {}
        for tid, g in ts.groupby("tid"):
            g = g.set_index("season")
            for s in g.index:
                w = g.loc[[x for x in (s - 2, s - 1, s) if x in g.index]]
                lv[(tid, s)] = w.lv.sum() / w.gp.sum()
        x = P[(P.arm == J["arm"]) & (P.start == J["start"]) & (P.seed == J["seed"])].sort_values(["pid", "season"])
        nx = x.groupby("pid").shift(-1)
        ok = (nx.season == x.season + 1)
        m0 = x[[f"r1_{k}" for k in SK]].mean(axis=1)
        m1 = nx[[f"r0_{k}" for k in SK]].mean(axis=1)
        y = pd.DataFrame({"arm": x.arm, "age": x.age, "d": m1 - m0, "tid": nx.tid, "season": x.season})[ok & nx.tid.notna()]
        y["level"] = [lv.get((int(t), s), np.nan) for t, s in zip(y.tid, y.season)]
        out.append(y.dropna())
    Y = pd.concat(out)
    print("coaching level distribution (3-season game-weighted, 1-100):", Y.level.describe().round(1).to_dict())
    for arm in ["OLD", "PD8"]:
        for lo, hi in [(19, 23), (31, 40)]:
            y = Y[(Y.arm == arm) & Y.age.between(lo, hi)]
            X = np.column_stack([np.ones(len(y)), y.age, y.level / 10])
            b, *_ = np.linalg.lstsq(X, y.d, rcond=None)
            e = y.d - X @ b
            se = np.sqrt(np.sum(e ** 2) / (len(y) - 3) * np.linalg.inv(X.T @ X)[2, 2])
            m = y.d.mean()
            theory = m * (lvl_eff(y.level.quantile(.9)) - lvl_eff(y.level.quantile(.1)))
            print(f"{arm} age {lo}-{hi}: n={len(y)} mean rating change {m:+.3f}/yr; slope per 10 levels {b[2]:+.4f} +- {se:.4f}; "
                  f"p90-p10 levels {y.level.quantile(.1):.0f}->{y.level.quantile(.9):.0f}: measured {b[2] * (y.level.quantile(.9) - y.level.quantile(.1)) / 10:+.3f}, "
                  f"theory {theory:+.3f} rating points/yr (mean of 14 ratings)")


if __name__ == "__main__":
    main()
