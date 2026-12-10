"""Growth G9, study 813: offline screen of PX9 candidates on the real rating population (no GameSim, no injuries,
no retirement): what a spec does to skills over a career, before any native run.

usage: 813_g9_offline.py PANEL JACOBIAN_CSV SPEC.json [SPEC.json ...]
For each spec, from every real player aged 20-23 in the OLD arm's opening rows (pre-growth ratings), 14 offseasons:
  mean   yearly mean change by age of every rating (smoothness: largest jump between neighbouring ages)
  paths  6-year skill path classes (study 810's rules) from ages 24-29
  shape  best / worst skill gain 24 -> 32, within-player sd of the 8 non-reading skills at 24 / 32
  found  tp gain 24 -> 30 of players with tp < 50 by FT foundation (ft - tp >= 15 vs <= 3): the NBA's FT -> 3PA rate
  iq     8-year mean non-reading gain, top vs bottom reading quartile at 24
  box    predicted league-relative box change by age band vs the base (first) spec, through J (study 811)
"""
import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
_s = importlib.util.spec_from_file_location("p9", HERE / "812_g9_px9.py")
p9 = importlib.util.module_from_spec(_s)
_s.loader.exec_module(p9)
KEYS, SKILLS = p9.KEYS, p9.SKILLS
NONIQ = [k for k in SKILLS if k not in ("oiq", "diq")]
ALLK = p9.ALLK


def classify(d):
    pos = np.clip(d, 0, None)
    ps, net = pos.sum(), d.sum()
    if net <= -4:
        return "decline"
    if ps < 4:
        return "stagnant"
    if (d >= 3).sum() >= 4:
        return "continuous"
    if d.max() >= 0.6 * ps and ps >= 6:
        return "step"
    if ((d >= 1) & (d <= 5)).sum() >= 3 and d.max() < 0.5 * ps:
        return "gradual"
    return "mixed"


def careers(spec, X0, a0, years=14, seed=3):
    rng = np.random.default_rng(seed)
    traj = [X0[:, 1:].copy()]
    X = X0[:, 1:].copy()
    for y in range(years):
        X = p9.step9(spec, X, X0[:, 0], a0 + y, rng)
        traj.append(X.copy())
    return np.stack(traj)  # (years+1) x n x 14


def main(panel, jcsv, specs):
    cols = ["arm", "age", "season", "start", "prior_damage"] + [f"pre_{k}" for k in ALLK]
    p = pd.read_parquet(panel, columns=cols, filters=[("arm", "in", ["OLD"])])
    p = p[(p.season == p.start + 1) & p.age.between(20, 23) & ((p.prior_damage == 0) | p.prior_damage.isna())].dropna()
    X0 = np.repeat(p[[f"pre_{k}" for k in ALLK]].to_numpy(float), 3, axis=0)
    a0 = np.repeat(p.age.to_numpy(float), 3)
    print("players", len(p), "x3 replicas")
    J = pd.read_csv(jcsv, header=[0, 1], index_col=0)["J"] if jcsv != "-" else None
    res, base_mean = {}, None
    for path in specs:
        spec = json.loads(Path(path).read_text())
        T = careers(spec, X0, a0)
        D = np.diff(T, axis=0)  # years x n x 14
        ages = a0[None, :] + np.arange(D.shape[0])[:, None]
        rows = []
        for a in range(20, 37):
            m = ages == a
            if m.sum() < 200:
                continue
            rows.append({"age": a, **{k: D[:, :, KEYS.index(k)][m].mean() for k in KEYS}})
        M = pd.DataFrame(rows).set_index("age")
        jump = M[SKILLS].diff().abs().max()
        # paths from 24 to 29
        cls = []
        for i in range(D.shape[1]):
            y0 = int(24 - a0[i])
            for k in SKILLS:
                cls.append(classify(D[y0:y0 + 6, i, KEYS.index(k)]))
        cls = pd.Series(cls).value_counts(normalize=True)
        # shape 24 -> 32
        i24 = (24 - a0).astype(int)
        R24 = T[i24, np.arange(len(a0))]
        R32 = T[i24 + 8, np.arange(len(a0))]
        ni = [KEYS.index(k) for k in NONIQ]
        top = R24[:, ni].argmax(1)
        bot = R24[:, ni].argmin(1)
        g = R32 - R24
        best = g[np.arange(len(a0)), np.array(ni)[top]].mean()
        worst = g[np.arange(len(a0)), np.array(ni)[bot]].mean()
        sd24, sd32 = R24[:, ni].std(1).mean(), R32[:, ni].std(1).mean()
        iq24 = (R24[:, KEYS.index("oiq")] + R24[:, KEYS.index("diq")]) / 2
        mg = g[:, ni].mean(1)
        iqgap = mg[iq24 >= np.quantile(iq24, .75)].mean() - mg[iq24 <= np.quantile(iq24, .25)].mean()
        R30 = T[i24 + 6, np.arange(len(a0))]
        tp24, ft24 = R24[:, KEYS.index("tp")], R24[:, KEYS.index("ft")]
        lowtp = tp24 < 50
        hift, loft = lowtp & (ft24 - tp24 >= 15), lowtp & (ft24 - tp24 <= 3)
        tpg = R30[:, KEYS.index("tp")] - R24[:, KEYS.index("tp")]
        yr = D[:, :, [KEYS.index(k) for k in SKILLS]]
        mature = (ages >= 22) & (ages <= 29)
        up8 = (yr.max(2) >= 8)[mature].mean()
        brk = ((yr >= 5).sum(2) >= 4)[mature].mean()
        quiet = (np.abs(yr).max(2) <= 1)[mature].mean()
        drop3 = ((yr <= -3).any(2))[(ages >= 22) & (ages <= 27)].mean()
        res[spec["name"]] = {"up8_22_29": up8, "breakout_22_29": brk, "quiet_22_29": quiet, "drop3_22_27": drop3,
                             "best_skill_8y": best, "worst_skill_8y": worst, "profile_sd_24": sd24, "profile_sd_32": sd32,
                             "iq_quartile_gap_8y": iqgap, "tp_gain_hiFT": tpg[hift].mean(), "tp_gain_loFT": tpg[loft].mean(),
                             "n_hiFT": int(hift.sum()), "n_loFT": int(loft.sum()),
                             **{f"path_{c}": cls.get(c, 0) for c in ("gradual", "stagnant", "step", "continuous", "decline", "mixed")},
                             "max_age_jump": jump.max(), "jump_skill": jump.idxmax()}
        pd.set_option("display.width", 250)
        print(f"\n===== {spec['name']}: mean yearly change by age\n" + M.round(2).to_string())
        if J is not None:
            if base_mean is None:
                base_mean = M
            dm = (M[SKILLS] - base_mean[SKILLS]).dropna()
            band = pd.cut(dm.index, [19, 22, 25, 28, 31, 34, 38], labels=["19-22", "23-25", "26-28", "29-31", "32-34", "35-38"])
            pred = dm.groupby(band, observed=True).mean() @ J.loc[SKILLS]
            print("predicted box change vs base, by band (J . dm)\n" + pred.round(4).to_string())
    R = pd.DataFrame(res).T
    print("\n===== summary\n" + R.round(3).to_string())


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3:])
