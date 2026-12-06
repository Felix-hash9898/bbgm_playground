"""PD restart, study 5: does a player's role or ability profile predict the direction of his later skill development?

Question (user: individual ability vs development direction): do players learn what their role makes them practise
and use (e.g. high three-point volume -> later 3P% gains), do they improve their weak skills (catch-up), or is the
lasting change unrelated to profile (as study 1 found for the FT level)?
Design (NBA 1998-2025, >= 800 min in seasons t-1, t, t+3): outcome = true change from t to t+3 in a skill rate;
predictors measured in season t-1 (independent sampling noise from the outcome's endpoints): own level of the skill,
role (3PA rate, FTA rate, usage, AST%), athletic production (blk%+stl% z), age band. OLS with the noise of the
t-1 level handled by a reliability correction of that coefficient (errors-in-variables, one noisy regressor).
Run on the fit and test splits separately. Output: results/pd_restart/direction.csv
"""
import os

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "results/pd_restart")


def main():
    d = pd.read_parquet(os.path.join(ROOT, "data/nba_player_seasons.parquet"))
    d = d[(d.season >= 1997) & (d["min"] >= 800)].copy()
    d["p3"] = np.where(d.tpa >= 60, d.tp / d.tpa.clip(lower=1), np.nan)
    d["pf"] = np.where(d.fta >= 40, d.ft / d.fta.clip(lower=1), np.nan)
    d["nv3"] = d.p3 * (1 - d.p3) / d.tpa.clip(lower=1)
    d["nvf"] = d.pf * (1 - d.pf) / d.fta.clip(lower=1)
    d["tov_r"] = d.tov / (d.fga + .44 * d.fta + d.tov)
    d["ath"] = (d.blkp - d.blkp.mean()) / d.blkp.std() + (d.stlp - d.stlp.mean()) / d.stlp.std()
    base = d.set_index(["slug", "season"])
    prev = d.assign(season=d.season + 1).set_index(["slug", "season"])
    fut = d.assign(season=d.season - 3).set_index(["slug", "season"])
    j = base.join(prev, rsuffix="_p", how="inner").join(fut, rsuffix="_f", how="inner").reset_index()
    rows = []
    for outcome, lvl, nv in [("p3", "p3_p", "nv3_p"), ("pf", "pf_p", "nvf_p"), ("tov_r", "tov_r_p", None),
                             ("astp", "astp_p", None)]:
        for split in ["fit", "test"]:
            x = j[j.split == split].copy()
            x["y"] = x[outcome + "_f"] - x[outcome]
            preds = [lvl, "tpar_p", "ftr_p", "usgp_p", "astp_p", "ath_p", "age"]
            preds = list(dict.fromkeys(preds))
            x = x.dropna(subset=["y"] + preds)
            if len(x) < 200:
                continue
            X = x[preds].to_numpy(float)
            mu, sd = X.mean(0), X.std(0)
            Z = (X - mu) / sd
            A = np.c_[np.ones(len(x)), Z]
            beta = np.linalg.lstsq(A, x.y.to_numpy(), rcond=None)[0]
            if nv is not None:
                rel = 1 - x[nv].mean() / x[lvl].var()
                beta[1] = beta[1] / rel
            ysd = x.y.std()
            for i, p in enumerate(preds):
                rows.append({"outcome": outcome, "split": split, "n": len(x), "predictor": p,
                             "effect_per_sd_in_outcome_sd": beta[i + 1] / ysd, "effect_raw_per_sd": beta[i + 1]})
    R = pd.DataFrame(rows)
    R.to_csv(os.path.join(OUT, "direction.csv"), index=False)
    pd.set_option("display.width", 250)
    print(R.pivot_table(index=["outcome", "predictor"], columns="split", values="effect_per_sd_in_outcome_sd").round(3).to_string())


if __name__ == "__main__":
    main()
