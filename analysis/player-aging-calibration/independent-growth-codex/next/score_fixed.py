"""Verify and summarize the cloud-only fixed-player experiments."""
import argparse
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
SKILLS = "hgt stre spd jmp endu ins dnk ft fg tp oiq diq drb pss reb".split()
GROUP = ["arm", "profile", "replicate"]
MEASURES = [*SKILLS, "ovr"]


def write(table, output):
    table.to_csv(output, float_format="%.6f", index=False)


def verify_artifact(artifact, commit):
    source, engine = (artifact / "source.txt").read_text().splitlines()
    assert source == commit and engine == "e57386bdde1509a7427c5c4033beb61aa24a6a7b"
    expected = {"fixed_paths.jsonl.gz", "fixed_forecasts.jsonl.gz", "design.json"}
    found = set()
    for line in (artifact / "sha256.txt").read_text().splitlines():
        checksum, filename = line.split()
        assert filename in expected and filename not in found
        assert sha256((artifact / filename).read_bytes()).hexdigest() == checksum
        found.add(filename)
    assert expected == found
    design = json.loads((artifact / "design.json").read_text())
    assert design["profilesSha256"] == sha256((HERE / "fixed_profiles.json").read_bytes()).hexdigest()
    paths = pd.read_json(artifact / "fixed_paths.jsonl.gz", lines=True)
    forecasts = pd.read_json(artifact / "fixed_forecasts.jsonl.gz", lines=True)
    assert (len(paths), len(forecasts)) == (design["careers"], design["forecasts"])
    assert not paths.duplicated(GROUP + ["age"]).any()
    assert paths[MEASURES].ge(0).all().all() and paths[MEASURES].le(100).all().all()
    assert paths.groupby(["arm", "profile", "age"]).replicate.nunique().eq(design["replications"]).all()
    assert forecasts.pot.ge(forecasts.ovr).all() and forecasts.actual.ge(forecasts.ovr).all()
    return paths, forecasts


def career_summary(paths, out):
    # Match the eight skills in basketball's usage composite.
    usage = (1.5 * paths.ins + paths.dnk + paths.fg + paths.tp
             + .5 * (paths.spd + paths.hgt + paths.drb + paths.oiq)) / 6.5
    paths = paths.assign(usage_rating=usage)
    measures = [*MEASURES, "usage_rating"]
    first_age = paths.groupby(GROUP).age.transform("min")
    paths = paths.assign(elapsed=paths.age - first_age)
    initial = paths[paths.elapsed.eq(0)][GROUP + measures]
    paths = paths.merge(initial, on=GROUP, suffixes=("", "_initial"), validate="many_to_one")
    for metric in measures:
        paths[f"d_{metric}"] = paths[metric] - paths[f"{metric}_initial"]
    fields = [f"d_{metric}" for metric in measures]
    grouped = paths[paths.elapsed.isin([1, 2, 3, 4, 5, 8])].melt(
        id_vars=["arm", "profile", "elapsed"], value_vars=fields, var_name="skill", value_name="change",
    ).groupby(["arm", "profile", "elapsed", "skill"], as_index=False)
    summary = grouped.agg(
        n=("change", "size"), mean=("change", "mean"), sd=("change", "std"),
        median=("change", "median"), p10=("change", lambda s: s.quantile(.1)), p90=("change", lambda s: s.quantile(.9)),
    )
    write(summary, out / "skill_paths.csv")


def joint_paths(paths, out):
    shifted = paths[GROUP + ["age"] + SKILLS].assign(age=lambda x: x.age - 4)
    joined = paths.merge(shifted, on=GROUP + ["age"], suffixes=("", "_later"), validate="one_to_one")
    delta = pd.DataFrame({k: joined[f"{k}_later"] - joined[k] for k in SKILLS})
    anchors = [joined.arm, joined.profile, joined.age]
    deviations = delta - delta.groupby(anchors).transform("mean")
    labels = pd.cut(joined.age, [0, 20, 23, 27, 32, 36, 45], labels=["≤20", "21–23", "24–27", "28–32", "33–36", "37+"])
    residuals = deviations.assign(arm=joined.arm, age_band=labels)
    output = []
    for (arm, age), s in residuals.groupby(["arm", "age_band"], observed=True):
        for a, b in combinations(SKILLS, 2):
            x, y = s[a], s[b]
            r = x.corr(y) if x.std() > 0 and y.std() > 0 else np.nan
            output.append({"arm": arm, "age": age, "x": a, "y": b, "n": len(x), "r": r,
                           "sd_x": x.std(), "sd_y": y.std()})
    write(pd.DataFrame(output), out / "four_year_covariance.csv")


def pot_summary(forecasts, out):
    x = forecasts.copy()
    x["trend"] = x.recentGain - x.groupby(["arm", "useHistory", "profile", "age"]).recentGain.transform("median")
    x["trend_band"] = pd.cut(x.trend, [-np.inf, -3, 3, np.inf], labels=["below", "typical", "above"], right=False)
    x["forecast_gain"] = x.pot - x.ovr
    x["real_gain"] = x.actual - x.ovr
    error = x.actual - x.pot
    x["loss"] = .75 * error.clip(lower=0) - .25 * error.clip(upper=0)
    x["exceeded"] = error.gt(0)
    x["tied"] = error.eq(0)
    table = []
    for label in ("all", "trend_band", "age"):
        groups = ["arm", "useHistory"] + ([label] if label != "all" else [])
        table.append(x.groupby(groups, as_index=False, observed=True).agg(
            n=("actual", "size"), forecast=("forecast_gain", "mean"), realized=("real_gain", "mean"),
            exceeded=("exceeded", "mean"), tied=("tied", "mean"), loss=("loss", "mean"),
        ).assign(group=label))
    write(pd.concat(table, ignore_index=True), out / "potential_calibration.csv")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("artifact", type=Path)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    paths, forecasts = verify_artifact(args.artifact, args.commit)
    args.out.mkdir(parents=True, exist_ok=True)
    career_summary(paths, args.out)
    joint_paths(paths, args.out)
    pot_summary(forecasts, args.out)
    print(f"Checked {len(paths):,} fixed player seasons and {len(forecasts):,} forecasts.")


if __name__ == "__main__":
    main()
