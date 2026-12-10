"""Growth G9 targets and variants for study 812 (PX9).

Target mean paths: PX8k's realised mean change on the real population by single age (results/g9/px8k_means.csv,
study 812's realised_mean) smoothed by a 5-year moving average and rescaled so that each skill's total change over
ages 20-35 is PX8k's (the league's level is kept, the breaks go), then shifted by age band where the NBA box age
curves ask (ADJ, points a year, from study 811 read with judgement; band shifts are themselves smoothed).
"""
from pathlib import Path

import numpy as np
import pandas as pd

KNOTS = list(range(19, 41))
SKILLS = ["ins", "dnk", "ft", "fg", "tp", "oiq", "diq", "drb", "pss", "reb"]
ROOT = Path(__file__).resolve().parents[1]


def smooth_px8k():
    m = pd.read_csv(ROOT / "results/g9/px8k_means.csv", index_col=0)
    m.index = m.index.astype(int)
    full = m.reindex(KNOTS).interpolate(limit_direction="both")
    out = {}
    for k in SKILLS:
        y = full[k].to_numpy()
        pad = np.concatenate([[y[0]] * 2, y, [y[-1]] * 2])
        s = np.convolve(pad, np.ones(5) / 5, mode="valid")
        sel = [i for i, a in enumerate(KNOTS) if 20 <= a <= 35]
        # keep the 20-35 total: add the difference evenly over 20-35
        s[sel] += (y[sel].sum() - s[sel].sum()) / len(sel)
        out[k] = [float(v) for v in s]
    return out


def smooth_px8k_from(first=23):
    """PX8k's realised means kept as they are up to first-1 (rookie and early-career reading is another study's);
    from `first` on a 5-year moving average with the first..35 total kept (the 23 -> 24 and 27 -> 28 breaks go)."""
    m = pd.read_csv(ROOT / "results/g9/px8k_means.csv", index_col=0)
    m.index = m.index.astype(int)
    full = m.reindex(KNOTS).interpolate(limit_direction="both")
    out = {}
    for k in SKILLS:
        y = full[k].to_numpy()
        pad = np.concatenate([[y[0]] * 2, y, [y[-1]] * 2])
        s = np.convolve(pad, np.ones(5) / 5, mode="valid")
        sel = [i for i, a in enumerate(KNOTS) if first <= a <= 35]
        s[sel] += (y[sel].sum() - s[sel].sum()) / len(sel)
        keep = [i for i, a in enumerate(KNOTS) if a < first]
        s[keep] = y[keep]
        out[k] = [float(v) for v in s]
    return out


def shifted(base, adj):
    """adj: {skill: {age: shift}} anchors, linear between, 0 outside the given range unless anchored."""
    out = {k: list(v) for k, v in base.items()}
    for k, anchors in adj.items():
        ages = sorted(anchors)
        sh = np.interp(KNOTS, ages, [anchors[a] for a in ages])
        out[k] = [float(v + s) for v, s in zip(out[k], sh)]
    return out


FOUND = {"tp": {"keys": ["ft", "fg"], "w": [0.6, 0.4], "off": 0.0},
         "ft": {"keys": ["fg", "tp"], "w": [0.5, 0.5], "off": 0.0},
         "fg": {"keys": ["ft", "tp"], "w": [0.5, 0.5], "off": 0.0},
         "pss": {"keys": ["oiq", "drb"], "w": [0.6, 0.4], "off": 0.0},
         "drb": {"keys": ["pss", "spd"], "w": [0.5, 0.5], "off": 0.5},
         "oiq": {"keys": ["pss", "drb"], "w": [0.5, 0.5], "off": -2.5},
         "reb": {"keys": ["hgt"], "w": [1.0], "off": 5.0},
         "ins": {"keys": ["hgt", "stre"], "w": [0.5, 0.5], "off": -5.5}}


def piece(d):
    a = sorted(d)
    return [float(np.interp(x, a, [d[q] for q in a])) for x in KNOTS]


Z = [0.0] * len(KNOTS)
VARIANTS = {}
# NBA box age curves through GameSim (study 811, PX8k's gaps, centred), taken at about half strength and smoothed:
# young growth moves from reading to scoring (usage, points, turnovers, steals at 19-22), reading keeps growing
# through 25 instead of stopping at 24 (turnovers per play still fall at 23-25 in the NBA), mature years move from
# inside creation (ins, fg, dnk: usage and rim share fall in the NBA) towards range (tp: 3PA share rises with age),
# and veterans keep defensive reading and rebounding a little longer (dbpm and drb36 hold while athleticism goes).
ADJ = {"ins": {20: 0.6, 23: 0.4, 26: -0.2, 29: -0.4, 33: -0.5, 38: -0.5},
       "dnk": {20: 0.8, 23: 0.3, 26: -0.3, 29: -0.6, 33: -0.4, 38: -0.2},
       "fg": {20: 0.5, 23: 0.2, 26: -0.2, 30: -0.2, 34: -0.3, 38: -0.3},
       "ft": {20: 0.4, 24: 0.0, 38: 0.0},
       "tp": {20: -0.5, 23: -0.3, 26: 0.2, 29: 0.4, 33: 0.4, 38: 0.6},
       "oiq": {20: -0.6, 22: -0.3, 24: 0.5, 26: 0.0, 38: 0.0},
       "diq": {20: -0.8, 22: -0.4, 24: 0.3, 27: 0.0, 30: 0.15, 34: 0.2, 38: 0.2},
       "drb": {20: 0.3, 26: 0.3, 29: 0.0, 33: -0.4, 38: -0.4},
       "pss": {20: 0.4, 23: 0.0, 26: -0.15, 32: -0.15, 36: 0.0},
       "reb": {20: -0.2, 25: 0.0, 29: 0.1, 32: 0.25, 38: 0.25}}


def define(adj=None):
    base = smooth_px8k()
    tgt = shifted(base, adj or {})
    VARIANTS["PX9s"] = (tgt, {})  # smooth means only (mechanisms as PX8k)
    VARIANTS["PX9n"] = (tgt, {"spec_learn": Z, "iq_learn": Z})  # smooth, no strength / reading learning
    VARIANTS["PX9f"] = (tgt, {"spec_learn": Z, "iq_learn": Z, "found": FOUND, "found_steady": True, "found_clip": 2.0,
                             "found_learn": piece({19: 1.5, 26: 1.5, 30: 1.0, 34: 0.5, 40: 0.3})})
    VARIANTS["PX9fl"] = (tgt, {"spec_learn": Z, "iq_learn": Z, "found": FOUND, "found_steady": False, "found_clip": 2.0,
                              "found_learn": piece({19: 2.5, 26: 2.5, 30: 1.8, 34: 1.0, 40: 0.5})})
    VARIANTS["PX9fp"] = (tgt, {**VARIANTS["PX9f"][1],
                              "phys_link": {"dnk": {"keys": ["jmp", "spd"], "c": 0.5}}})
    VARIANTS["PX9g"] = (tgt, {**VARIANTS["PX9f"][1], "calib_a_until": 30,
                             "practice": piece({19: 1.0, 24: 1.0, 28: 0.7, 31: 0.4, 34: 0.2, 40: 0.1})})
    VARIANTS["PX9h"] = (tgt, {**VARIANTS["PX9f"][1], "calib_a_until": 30,
                             "practice": piece({19: 1.5, 24: 1.5, 28: 1.0, 31: 0.5, 34: 0.25, 40: 0.1})})
    VARIANTS["PX9f2"] = (tgt, {**VARIANTS["PX9f"][1], "calib_a_until": 27})
    VARIANTS["PX9i"] = (tgt, {**VARIANTS["PX9f"][1], "calib_a_until": 27,
                             "practice": piece({19: 0.5, 26: 0.5, 29: 0.35, 32: 0.2, 36: 0.1, 40: 0.1})})
    VARIANTS["PX9j"] = (tgt, {**VARIANTS["PX9f"][1], "calib_a_until": 27,
                             "practice": piece({19: 0.8, 26: 0.8, 29: 0.5, 32: 0.3, 36: 0.1, 40: 0.1})})
    # native set: NBA-shaped smooth targets (ADJ) with the mechanisms as PX8k (a), with strength and reading learning
    # removed (n), replaced by foundation (b), plus light steady practice (c), plus physical erosion of rim finishing (d)
    T2 = shifted(base, ADJ)
    VARIANTS["PX9a"] = (T2, {"calib_a_until": 27})
    VARIANTS["PX9nn"] = (T2, {"spec_learn": Z, "iq_learn": Z, "calib_a_until": 27})
    VARIANTS["PX9b"] = (T2, {**VARIANTS["PX9f"][1], "calib_a_until": 27})
    VARIANTS["PX9c"] = (T2, {**VARIANTS["PX9b"][1],
                             "practice": piece({19: 0.4, 26: 0.4, 29: 0.3, 32: 0.15, 36: 0.1, 40: 0.1})})
    VARIANTS["PX9e"] = (T2, {**VARIANTS["PX9fl"][1], "calib_a_until": 27})  # foundation in the draw (leaps)
    VARIANTS["PX9d"] = (T2, {**VARIANTS["PX9b"][1], "phys_link": {"dnk": {"keys": ["jmp", "spd"], "c": 0.5}}})
    # second wave: one-sided foundation in the draw; veterans' handle kept (no extra drb decline), inside scoring
    # eased less
    ADJ2 = {**ADJ, "drb": {20: 0.3, 26: 0.3, 29: 0.0, 38: 0.0}, "ins": {20: 0.6, 23: 0.4, 26: -0.2, 29: -0.3, 38: -0.3}}
    T3 = shifted(base, ADJ2)
    VARIANTS["PX9g"] = (T3, {**VARIANTS["PX9fl"][1], "found_one_sided": True, "calib_a_until": 27})
    # third wave (studies 814/815): young part as ADJ; from 26 only what the causal intervention J and the direct
    # shooting evidence agree on: veterans keep touch, reading, positioning and rebounding (ft, tp, oiq, diq, reb lose
    # less than PX8k: physical decline already raises turnovers and lowers steals/blocks in GameSim), rim finishing
    # still erodes (dnk; GameSim's rim composite has no jmp/spd), handle, passing and inside scoring as PX8k smooth
    ADJ3 = {"ins": {20: 0.6, 23: 0.4, 26: 0.0, 38: 0.0},
            "dnk": {20: 0.8, 23: 0.3, 26: -0.3, 29: -0.6, 33: -0.4, 38: -0.2},
            "fg": {20: 0.5, 23: 0.2, 26: 0.0, 38: 0.0},
            "ft": {20: 0.4, 24: 0.0, 27: 0.0, 30: 0.3, 38: 0.3},
            "tp": {20: -0.5, 23: -0.3, 26: 0.2, 29: 0.4, 38: 0.4},
            "oiq": {20: -0.6, 22: -0.3, 24: 0.5, 26: 0.0, 28: 0.0, 31: 0.3, 38: 0.3},
            "diq": {20: -0.8, 22: -0.4, 24: 0.3, 27: 0.0, 30: 0.3, 38: 0.3},
            "drb": {20: 0.3, 26: 0.3, 29: 0.0, 38: 0.0},
            "pss": {20: 0.4, 23: 0.0, 26: -0.15, 32: -0.15, 36: 0.0},
            "reb": {20: -0.2, 25: 0.0, 28: 0.0, 31: 0.4, 38: 0.4}}
    T4 = shifted(base, ADJ3)
    VARIANTS["PX9s"] = (tgt, {"calib_a_until": 27})  # smooth means only, PX8k mechanisms
    VARIANTS["PX9v"] = (T4, {"calib_a_until": 27})  # evidence means, PX8k mechanisms
    VARIANTS["PX9w"] = (T4, {"spec_learn": Z, "iq_learn": Z, "calib_a_until": 27})  # evidence means, no preference
    # evidence means + one-sided foundation in place of strength and reading learning (study 815 D: closest to the
    # NBA on FT -> 3PA growth and on the reversion of strong channels; no strength is held back)
    VARIANTS["PX9x"] = (T4, {**VARIANTS["PX9fl"][1], "found_one_sided": True, "calib_a_until": 27})
    # final form: no change at <= 22 (rookie reading is another study; the young shift's support was mostly usage,
    # i.e. role), smooth from 23, and only the shifts that the causal inverse keeps without the usage channels:
    # reading still grows through 25, veterans keep touch / reading / positioning / rebounding, rim finishing erodes,
    # range keeps growing.  Handle and passing as PX8k smooth.
    ADJ4 = {"dnk": {23: 0.0, 26: -0.3, 29: -0.6, 33: -0.4, 38: -0.2},
            "ft": {27: 0.0, 30: 0.3, 38: 0.3},
            "tp": {23: 0.0, 26: 0.2, 29: 0.4, 38: 0.4},
            "oiq": {22: 0.0, 24: 0.5, 26: 0.0, 28: 0.0, 31: 0.3, 38: 0.3},
            "diq": {22: 0.0, 24: 0.3, 27: 0.0, 30: 0.3, 38: 0.3},
            "drb": {22: 0.0, 24: 0.3, 26: 0.3, 29: 0.0, 38: 0.0},
            "pss": {23: 0.0, 26: -0.15, 32: -0.15, 36: 0.0},
            "reb": {28: 0.0, 31: 0.4, 38: 0.4}}
    T5 = shifted(smooth_px8k_from(23), ADJ4)
    VARIANTS["PX9y"] = (T5, {**VARIANTS["PX9fl"][1], "found_one_sided": True, "calib_a_until": 27})
    VARIANTS["PX9z"] = (T5, {"spec_learn": Z, "iq_learn": Z, "calib_a_until": 27})
    # mechanism ablation on the final means (dose response): PX8k's strength and reading learning at full (q) and half
    # (r) strength; z is zero.  Question: do these mechanisms make the long-run stars, and at what cost in realism?
    import json as _json
    _px8k = _json.loads((ROOT / "cloud/pd/PX8k.json").read_text())
    VARIANTS["PX9q"] = (T5, {"calib_a_until": 27})
    VARIANTS["PX9r"] = (T5, {"spec_learn": [0.5 * v for v in _px8k["spec_learn"]],
                             "iq_learn": [0.5 * v for v in _px8k["iq_learn"]], "calib_a_until": 27})
    return VARIANTS


define()
