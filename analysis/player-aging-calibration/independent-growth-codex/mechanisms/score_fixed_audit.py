"""Verify and summarize paired career, single-step, and factorial C4 evidence."""
from __future__ import annotations

import argparse
import json
from math import factorial
from pathlib import Path

import numpy as np
import pandas as pd

from audit_native import AXES, BODY, STUDY, TECH, age_group, digest, table

ID = ["profile", "replicate", "age", "pro"]
KEY = [*ID, "arm"]


def verify(root, commit):
    assert (root / "source.txt").read_text().splitlines() == [commit, "e57386bdde1509a7427c5c4033beb61aa24a6a7b"]
    for row in (root / "sha256.txt").read_text().splitlines():
        h, f = row.split()
        assert digest(root / f) == h, f
    design = json.loads((root / "design.json").read_text())
    for name, h in design["sha256"].items():
        p = STUDY / ("next" if Path(name).parent == Path(".") and name.endswith(".ts") else "mechanisms") / name
        assert digest(p) == h, name
    if "selectiveSha256" in design:
        assert digest(STUDY / "mechanisms/selective-scoring.json") == design["selectiveSha256"]
    levels = pd.read_csv(root / "paths.csv.gz")
    steps = pd.read_csv(root / "one_step.csv.gz")
    assert len(levels) == design["records"] == design["oneStep"] == len(steps)
    for x in levels, steps:
        assert not x.duplicated(KEY).any()
        assert x.profile.nunique() == design["profiles"]
        assert x.replicate.nunique() == design["replicates"]
        assert set(x.arm) == set(design["selections"])
    assert levels[KEY].equals(steps[KEY])
    original = pd.read_json(STUDY / "next/native/fixed_48185181160/entry-growth-fixed-players/fixed_paths.jsonl.gz", lines=True)
    original = original[original.arm.eq("ENTRY")]
    dual = original.merge(levels[levels.arm.eq("C4")], on=["profile", "replicate", "age"],
                          suffixes=("_archive", "_audit"), validate="one_to_one")
    assert len(dual) > 7000
    np.testing.assert_array_equal(dual[[k + "_archive" for k in ["ovr", *AXES]]],
                                  dual[[k + "_audit" for k in ["ovr", *AXES]]])
    return levels, steps, design


def factorial_entry(steps, factors):
    col = [*ID, "arm", "stre", "endu", "oiq", "diq"]
    x = steps[steps.arm.eq("C4") | steps.arm.str.startswith("ENTRY_OFF_")]
    x = x.groupby(ID, sort=False).filter(lambda a: len(a) == 16)[col]
    x = x.assign(mask=x.arm.str.removeprefix("ENTRY_OFF_").replace("C4", "0").astype(int))
    frame = x.pivot(index=ID, columns="mask", values=col[-4:])
    output = []
    for skill in col[-4:]:
        scores = frame[skill]
        base = scores[15]
        full = scores[0]
        contribution = {}
        for i, name in enumerate(factors):
            bit = 1 << i
            added = []
            for off in range(16):
                if not off & bit:
                    weight = factorial(off.bit_count()) * factorial(3 - off.bit_count()) / factorial(4)
                    added.append(weight * (scores[off] - scores[off | bit]))
            contribution[name] = sum(added)
        out = pd.DataFrame(contribution).assign(full=full, no_entry=base, skill=skill).reset_index()
        np.testing.assert_allclose(out[factors].sum(axis=1), out.full - out.no_entry, atol=1e-11)
        output.append(out)
    return pd.concat(output, ignore_index=True)


def career_windows(levels):
    x = levels.sort_values(["arm", "profile", "replicate", "age"]).reset_index(drop=True)
    x["band"] = age_group(x.age)
    g = x.groupby(["arm", "profile", "replicate"], sort=False)
    current = x[AXES].to_numpy()
    offsets = {i: g[["age", *AXES, "ovr"]].shift(-i) for i in [1, 2, 3, 4]}
    all_inputs = []
    for horizon in [2, 3, 4]:
        future = offsets[horizon]
        same = future.age.eq(x.age + horizon) & x.age.between(19, 38)
        path = np.stack([offsets[i][AXES].to_numpy() for i in range(1, horizon + 1)])
        steps = np.diff(np.concatenate([current[None], path], axis=0), axis=0)
        body = (np.abs(path[:, :, [AXES.index(k) for k in BODY]] -
                       current[None, :, [AXES.index(k) for k in BODY]]) <= [4, 4, 4, 6]).all(axis=(0, 2))
        for skill in TECH:
            j = AXES.index(skill)
            estimated = x[["arm", *ID, "band"]].assign(
                skill=skill, horizon=horizon, stable=body, initial=x[skill],
                delta=future[skill] - x[skill], ovr_change=future.ovr - x.ovr,
                negative_steps=(steps[:, :, j] < 0).sum(axis=0),
                monotone=(steps[:, :, j] <= 0).all(axis=0))
            all_inputs.append(estimated[same])
    d = pd.concat(all_inputs, ignore_index=True)
    controls = d[d.arm.eq("C4")][["profile", "replicate", "age", "skill", "horizon", "stable", "initial", "delta"]]
    with_ref = d.merge(controls, on=["profile", "replicate", "age", "skill", "horizon"],
                       suffixes=("", "_c4"), validate="many_to_one")
    return with_ref


def windows_summary(d):
    out = []
    for name, el in [("own start", d.stable & d.initial.ge(50)),
                     ("same C4 inputs", d.stable_c4 & d.initial_c4.ge(50)),
                     ("all paths", d.initial.ge(0))]:
        x = d[el].copy()
        x["loss8"] = x.delta.le(-8) & x.monotone & x.negative_steps.ge(2)
        x["loss12"] = x.delta.le(-12) & x.monotone & x.negative_steps.ge(2)
        x["gain8"] = x.delta.ge(8)
        x["gain12"] = x.delta.ge(12)
        x["control_delta_diff"] = x.delta - x.delta_c4
        out.append(x.groupby(["arm", "band", "horizon", "skill"], observed=True).agg(
            n=("delta", "size"), loss8=("loss8", "mean"), loss12=("loss12", "mean"),
            gain8=("gain8", "mean"), gain12=("gain12", "mean"),
            delta_median=("delta", "median"), delta_p10=("delta", lambda s: s.quantile(.1)),
            delta_p90=("delta", lambda s: s.quantile(.9)), diff_mean=("control_delta_diff", "mean"),
        ).reset_index().assign(sample=name))
    return pd.concat(out, ignore_index=True)


def old_attribution(steps, levels):
    before = steps[["pre_" + k for k in AXES]].set_axis(AXES, axis=1)
    after = steps[["post_" + k for k in AXES]].set_axis(AXES, axis=1)
    deltas = pd.concat([steps[KEY], after - before], axis=1)
    old = deltas[deltas.age.ge(31)].copy()
    control = old[old.arm.eq("C4")][[*ID, *AXES]]
    old = old.merge(control, on=ID, suffixes=("", "_c4"), validate="many_to_one")
    interventions = ["NO_CREATION_LOSS", "NO_VETERAN_TRANSFER", "NO_RECOVERY", "NO_RECOVERY_OR_CREATION_LOSS"]
    old = old[old.arm.isin(interventions)].copy()
    old["weighted_net_body_change"] = .46 * old.spd_c4 + .28 * old.jmp_c4 + .26 * old.endu_c4
    old["weighted_downward_body_change"] = (-.46 * old.spd_c4.clip(upper=0) -
        .28 * old.jmp_c4.clip(upper=0) - .26 * old.endu_c4.clip(upper=0))
    old["net_body_holds"] = old.weighted_net_body_change.ge(0)
    old["some_body_down"] = old.weighted_downward_body_change.gt(0)
    old["technical_drag_while_body_holds"] = old.net_body_holds & (old.ins - old.ins_c4).gt(1e-9)
    old["band"] = age_group(old.age)
    effects = pd.DataFrame({k: old[k] - old[k + "_c4"] for k in AXES})
    old = pd.concat([old.drop(columns=AXES), effects], axis=1)
    end = levels[levels.age.ge(32) & levels.arm.isin(["C4", *interventions])].copy()
    end_control = end[end.arm.eq("C4")][[*ID, "ovr", *AXES]]
    end = end.merge(end_control, on=ID, suffixes=("", "_c4"), validate="many_to_one")
    end_effects = pd.DataFrame({k: end[k] - end[k + "_c4"] for k in ["ovr", *AXES]})
    return old, pd.concat([end[KEY], end_effects], axis=1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("commit")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    levels, steps, design = verify(args.archive, args.commit)
    cols = ["post_" + k for k in AXES]
    delta = pd.DataFrame(steps[cols].to_numpy() - steps[["pre_" + k for k in AXES]].to_numpy(), columns=AXES)
    delta = pd.concat([steps[KEY], delta], axis=1)
    factorial = factorial_entry(delta, design["entryFactors"])
    entry = factorial.groupby(["profile", "pro", "skill"], observed=True)[["full", "no_entry", *design["entryFactors"]]].mean()
    effects = levels[levels.arm.str.startswith("ENTRY_OFF_")].merge(
        levels[levels.arm.eq("C4")][[*ID, "ovr", *AXES]], on=ID, suffixes=("", "_c4"), validate="many_to_one")
    measures = ["ovr", *AXES]
    changes = pd.DataFrame({k: effects[k + "_c4"] - effects[k] for k in measures})
    path_differences = pd.concat([effects[KEY], changes], axis=1)
    path_differences = path_differences.groupby(["arm", "pro"], as_index=False)[measures].mean()
    old, accumulated = old_attribution(steps, levels)
    measures = ["weighted_net_body_change", "weighted_downward_body_change", "net_body_holds", "some_body_down",
                "technical_drag_while_body_holds", *AXES]
    old_summary = old.groupby(["arm", "band", "profile"], observed=True)[measures].mean().reset_index()
    cumulative = accumulated.groupby(["profile", "arm", "age"])[["ovr", *AXES]].mean().reset_index()
    results = [(entry.reset_index(), "entry_factorial"), (path_differences, "entry_accumulated_effects"),
        (old_summary, "older_step_effects"),
        (cumulative, "older_cumulative_effects"), (windows_summary(career_windows(levels)), "scoring_paths")]
    for frame, name in results:
        table(frame, args.out, name)


if __name__ == "__main__":
    main()
