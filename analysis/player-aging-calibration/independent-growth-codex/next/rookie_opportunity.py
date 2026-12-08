"""Read exposure by draft age, draft position, and the matched opening class."""
from pathlib import Path

import numpy as np
import pandas as pd

from diagnose_careers import CELL, rookie_depth, write_table

STUDY = Path(__file__).resolve().parents[1]
AGES = ["≤20", "21–22", "23+"]
PICKS = ["1–10", "11–20", "21–30"]


def age_bands(age):
    return pd.cut(age, [0, 20, 22, np.inf], labels=AGES).astype("string").fillna("unknown")


def draft_opportunity(frame, sample, out, arm):
    draft = pd.read_csv(out / "draft_player_paths.csv")
    draft = draft[draft["round"].eq(1)].assign(
        age=lambda x: x.draft_year - x.born, rookie_minutes=lambda x: x.first_min,
        peak_minutes=lambda x: x.max_min, five_year_minutes=lambda x: x.total_min,
    )
    real = pd.read_csv(STUDY / "nba" / sample / "draft_player_outcomes.csv")
    real = real[real.draftRound.eq(1)].rename(columns={
        "draftYear": "draft_year", "draftPick": "pick", "year_1_min": "rookie_minutes",
        "max_year_min": "peak_minutes", "total_min": "five_year_minutes",
    })
    metrics = ["draft_year", "pick", "age", "rookie_minutes", "peak_minutes", "five_year_minutes"]
    calendar = []
    for (start, seed), sims in draft.groupby(["start", "seed"]):
        last = min(start + 4, real.draft_year.max())
        nba = real[real.draft_year.between(start, last)][metrics].assign(arm="NBA", start=start, seed=seed)
        selected = sims[sims.draft_year.le(last)][[*CELL, *metrics]]
        calendar.append(pd.concat([selected, nba], ignore_index=True).assign(last_draft_year=last))
    matched = pd.concat(calendar, ignore_index=True)
    matched["draft_age_group"] = age_bands(matched.age)
    matched["pick_band"] = pd.cut(matched.pick, [0, 10, 20, 30], labels=PICKS)
    matched["first_rotation"] = matched.rookie_minutes.ge(750)
    matched["no_rookie_minutes"] = matched.rookie_minutes.eq(0)
    matched["no_rotation_in_five"] = matched.peak_minutes.lt(750)
    matched["breakthrough"] = matched.peak_minutes.ge(1800).where(~matched.first_rotation)
    matched["sustained_volume"] = matched.five_year_minutes.ge(4000)
    group = [*CELL, "last_draft_year", "draft_age_group", "pick_band"]
    summary = matched.groupby(group, as_index=False, observed=True).agg(
        n=("rookie_minutes", "size"), median_minutes=("rookie_minutes", "median"),
        p25_minutes=("rookie_minutes", lambda x: x.quantile(.25)),
        p75_minutes=("rookie_minutes", lambda x: x.quantile(.75)),
        first_rotation=("first_rotation", "mean"), no_rookie_minutes=("no_rookie_minutes", "mean"),
        no_rotation_in_five=("no_rotation_in_five", "mean"),
        late_breakthrough_among_limited=("breakthrough", "mean"), limited=("breakthrough", "count"),
        sustained_volume=("sustained_volume", "mean"),
    )
    write_table(summary, out / "rookie_age_by_pick.csv")

    _, depth = rookie_depth(frame)
    first = depth[depth["round"].eq(1)].copy()
    first["draft_age_group"] = age_bands(first.age - 1)
    first["pick_band"] = pd.cut(first.pick, [0, 10, 20, 30], labels=PICKS)
    by_role = first.groupby([*CELL, "rookie_class", "draft_age_group", "pick_band"], as_index=False, observed=True).agg(
        n=("pid", "size"), minutes=("mp82", "median"), rotation=("rotated", "mean"),
        rank=("roster_rank", "median"), gap_to_ninth=("ovr_gap", "median"),
        ovr=("ovr", "median"), conditioning=("r_endu", "median"), prog_conditioning=("d_endu", "median"),
    )
    write_table(by_role, out / "rookie_relative_depth.csv")

    keys = ["start", "seed", "pid", "slug"]
    measures = ["mp82", "ovr", "ovr_gap", "r_endu", "d_endu", "r_diq", "r_oiq", "pick", "team_pre"]
    cohort = first[first.rookie_class.eq("opening") & first.real & first.slug.notna()]
    selected = cohort[cohort.arm.eq(arm)][[*keys, *measures]]
    baseline = cohort[cohort.arm.eq("CODEX_V5")][[*keys, "name", "draft_age_group", *measures]]
    paired = baseline.merge(selected, on=keys, how="inner", suffixes=("_v5", "_candidate"), validate="one_to_one")
    paired["same_team"] = paired.team_pre_v5.eq(paired.team_pre_candidate)
    for key in measures[:-2]:
        paired["change_" + key] = paired[f"{key}_candidate"] - paired[f"{key}_v5"]
    write_table(paired, out / "matched_opening_first_round.csv")
