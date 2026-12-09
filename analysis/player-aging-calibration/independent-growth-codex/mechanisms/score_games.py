"""Summarize fixed GameSim player effects and paired game-seed uncertainty."""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from audit_native import digest, table
from install_candidate import TREE

COUNTS = ["min", "pts", "fga", "tpa", "tp", "fta", "ast", "tov", "rim", "rimMade", "mid", "midMade"]
CONTRASTS = {
    "age": {
        "age only": ("age only", "opening"),
        "body at no extra loss": ("aged body without technical loss", "fresh body without technical loss"),
        "extra loss with aged body": ("aged body and technical loss", "aged body without technical loss"),
        "extra loss with fresh body": ("fresh body and technical loss", "fresh body without technical loss"),
        "all C4 aging": ("aged body and technical loss", "opening"),
    },
    "offense": {arm: (arm, "opening") for arm in
        ["age only", "three plus 15", "midrange plus 15", "offense plus 15", "offense minus 15"]},
}


def outcomes(frame, resample):
    totals = frame[COUNTS].to_numpy()[resample].sum(axis=1)
    raw = {name: totals[:, i] for i, name in enumerate(COUNTS)}
    mins = raw["min"]
    instant = {c: frame[c].to_numpy()[resample].mean(axis=1) for c in
               ["shotShare", "differential", "teamRank", "ovr", "won"]}
    instant["minutes"] = mins / resample.shape[1]
    for c in ["pts", "fga", "tpa", "fta", "ast", "tov", "rim", "mid"]:
        instant[c + "36"] = np.divide(36 * raw[c], mins, out=np.full_like(mins, np.nan), where=mins > 0)
    for name, made, tried in [("three_pct", "tp", "tpa"), ("rim_pct", "rimMade", "rim"), ("mid_pct", "midMade", "mid")]:
        instant[name] = np.divide(raw[made], raw[tried], out=np.full_like(mins, np.nan), where=raw[tried] > 0)
    return pd.DataFrame(instant)


def summarize(archive, commit):
    for line in (archive / "sha256.txt").read_text().splitlines():
        expected, file = line.split()
        assert digest(archive / file) == expected
    source = (archive / "source.txt").read_text().splitlines()
    assert source[:2] == [commit, TREE]
    game = pd.DataFrame(json.loads((archive / "attribution.json").read_text())["rows"])
    assert len(game) == 2016
    assert not game.duplicated(["kind", "id", "mode", "replicate", "arm"]).any()
    outcomes_by_arm, paired = [], []
    for (kind, profile, mode), group in game.groupby(["kind", "id", "mode"], sort=True):
        arms = {k: v.sort_values("replicate") for k, v in group.groupby("arm")}
        if kind == "age":
            body = ("hgt", "stre", "spd", "jmp", "endu")
            for a, b in [("aged body and technical loss", "aged body without technical loss"),
                         ("fresh body and technical loss", "fresh body without technical loss")]:
                assert arms[a].ratings.map(lambda r: tuple(r[k] for k in body)).tolist() == (
                       arms[b].ratings.map(lambda r: tuple(r[k] for k in body)).tolist())
        n = len(arms["opening"])
        assert n == 24 and all(v.replicate.tolist() == list(range(n)) for v in arms.values())
        rng = np.random.default_rng(253481)
        bootstrap = rng.integers(0, n, size=(2000, n))
        sample = np.concatenate([np.arange(n).reshape(1, -1), bootstrap])
        summary = {arm: outcomes(d, sample) for arm, d in arms.items()}
        for arm, outcome in summary.items():
            for name in outcome:
                outcomes_by_arm.append(dict(kind=kind, profile=profile, mode=mode, arm=arm,
                                            measure=name, estimate=outcome[name].iloc[0], n=n))
        for contrast, (with_feature, without) in CONTRASTS[kind].items():
            a, b = summary[with_feature], summary[without]
            delta = a - b
            assert contrast != "age only" or delta.fillna(0).abs().max().max() == 0
            for name in delta:
                lo, hi = delta[name].iloc[1:].quantile([.025, .975])
                paired.append(dict(kind=kind, profile=profile, mode=mode, contrast=contrast,
                                   measure=name, difference=delta[name].iloc[0], lo=lo, hi=hi, n=n))
    return pd.DataFrame(outcomes_by_arm), pd.DataFrame(paired)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("archive", type=Path)
    cli.add_argument("commit")
    cli.add_argument("--out", required=True, type=Path)
    a = cli.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    estimates, pairs = summarize(a.archive, a.commit)
    table(estimates, a.out, "game_estimates")
    table(pairs, a.out, "game_paired_changes")


if __name__ == "__main__":
    main()
