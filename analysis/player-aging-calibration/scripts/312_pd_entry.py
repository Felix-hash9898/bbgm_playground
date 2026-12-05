"""PD restart: draft-entry levels of generated prospects vs real NBA rookies (prospect / initial-rating module, studied
separately from growth), and the attribution probe E1.

Real: BBGM real-player ratings in the debut season right after the draft (age <= 23), by overall pick band.
Generated: the fb38275a0 (OLD arm) generated rookies in their first season after the draft, same bands (cloud run).
The real ratings are fitted, so they serve only as the scale the game itself uses for real players (generated players
compete with real-start players on that scale); the box test (rookie playing share and production by pick) is the
rating-free check, reported alongside.

E1 (attribution probe, research only): applied once when a generated drafted / undrafted player enters (first
offseason development after his draft), per overall-pick band and rating:
    shift_k = (real_k - gen_k) - (age_real - age_gen) * m_k(21)
the level gap at equal age (the generated are younger; m = PD1's age-21 mean change so the probe does not credit
prospects with growth they have not had). Height is not shifted (measured, and part of draft composition).
Output: results/pd_restart/entry_levels.csv, cloud/pd/E1.json
usage: 312_pd_entry.py <run_id with an OLD arm>
"""
import json
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pd_model as M  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
K = M.KEYS
BANDS = ["1-5", "6-14", "15-30", "31-60", "undr"]


def band(rnd, pick):
    overall = np.where(rnd >= 1, (rnd - 1) * 30 + pick, 999)
    return pd.cut(overall, [0, 5, 14, 30, 60, 10_000], labels=BANDS)


def main(run):
    r = pd.read_parquet(os.path.join(ROOT, "data/bbgm_real_ratings.parquet"))
    r = r[r.season >= 2000]
    dp = pd.read_parquet(os.path.join(ROOT, "data/nba_player_seasons.parquet"))[
        ["slug", "draftPick", "draftRound"]].drop_duplicates("slug")
    deb = r.sort_values("season").groupby("slug").head(1).merge(dp, on="slug", how="left")
    undr = deb.draftRound.fillna(0) == 0
    deb = deb[((deb.draftYear == deb.season - 1) | undr) & (deb.age <= 23)]
    deb["band"] = band(deb.draftRound.fillna(0).to_numpy(), deb.draftPick.fillna(0).to_numpy())
    s = pd.read_parquet(os.path.join(ROOT, f"data/rd_perf_rd{run}.parquet"))
    s = s[s.arm == "OLD"]
    g = s[~s.real.astype(bool) & (s.draft_year >= s.start)]
    g = g[(g.season == g.draft_year + 1) | ((g.draft_round == 0) & (g.age <= 23))]
    g = g.sort_values("season").groupby(["league", "pid"]).head(1)
    g["band"] = band(g.draft_round.to_numpy(), g.draft_pick.to_numpy())
    m21 = {k: float(np.interp(21, M.AGEK, M.MEAN[k])) for k in K}
    rows, spec = [], {}
    for b in BANDS:
        x, y = deb[deb.band == b], g[g.band == b]
        dage = x.age.mean() - y.age.mean()
        row = {"band": b, "n_real": len(x), "n_gen": len(y), "age_real": x.age.mean(), "age_gen": y.age.mean(),
               "ovr_real": x.ovr.mean(), "ovr_gen": y.ovr.mean(), "hgt_gap": x.hgt.mean() - y.r_hgt.mean()}
        sh = {}
        for k in K:
            gap = x[k].mean() - y["r_" + k].mean()
            sh[k] = gap - max(dage, 0) * m21[k]
            row["gap_" + k] = gap
            row["shift_" + k] = sh[k]
        rows.append(row)
        spec[b] = [round(sh[k], 2) for k in K]
    D = pd.DataFrame(rows)
    D.to_csv(os.path.join(ROOT, "results/pd_restart/entry_levels.csv"), index=False)
    pd.set_option("display.width", 260)
    print(D[["band", "n_real", "n_gen", "age_real", "age_gen", "ovr_real", "ovr_gen", "hgt_gap"]].round(1).to_string(index=False))
    print(D[["band"] + ["shift_" + k for k in K]].round(1).to_string(index=False))
    out = {"name": "E1", "keys": K, "bands": BANDS, "edges": [5, 14, 30, 60], "shift": spec}
    json.dump(out, open(os.path.join(ROOT, "cloud/pd/E1.json"), "w"), separators=(",", ":"))
    # implied OVR change of the probe (linear OVR part; fudge ignored)
    for b in BANDS:
        print(b, "implied linear-OVR shift %.1f" % float(np.dot(M.WV, spec[b])))


if __name__ == "__main__":
    main(sys.argv[1])
