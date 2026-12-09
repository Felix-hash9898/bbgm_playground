"""Screen every recorded career, every ability, and all consecutive eligible paths."""

from __future__ import annotations

import argparse
from itertools import combinations
import json
from pathlib import Path
import re

import numpy as np
import pandas as pd
from numpy.lib.stride_tricks import sliding_window_view

from build_paths import ABILITY, CREATION, KEY, TABLES, REPO, git, OLD, put, require

AGE_CUTS = [0, 20, 23, 27, 31, 35, 60]
AGE_NAMES = ["≤20", "21–23", "24–27", "28–31", "32–35", "36+"]
SKILL_CUTS = [-1, 19, 39, 59, 79, 100]
OVR_CUTS = [-1, 39, 49, 59, 69, 100]
MINS_CUTS = [-1, 0, 249, 749, 1499, np.inf]
MINS_NAMES = ["0", "1–249", "250–749", "750–1499", "1500+"]
BIG = np.array([1, 5, 5, 5, 5, 8, 8, 8, 8, 8, 6, 6, 8, 6, 6])
R = ["r_" + r for r in ABILITY]
D = ["d_" + r for r in ABILITY]
P = ["pre_" + r for r in ABILITY]
COMPARABLE = KEY + ["season"]
COMPOSITES = (
    "usage", "dribbling", "passing", "shootingAtRim", "shootingLowPost",
    "shootingMidRange", "shootingThreePointer", "shootingFT", "offensiveRebounding",
    "defensiveRebounding", "stealing", "blocking", "drawingFouls", "defenseInterior",
    "defensePerimeter", "endurance",
)


def age_band(age):
    return pd.cut(age, AGE_CUTS, labels=AGE_NAMES)


def minutes_band(minutes):
    return pd.cut(minutes, MINS_CUTS, labels=MINS_NAMES)


def rating_band(points):
    return pd.cut(points, SKILL_CUTS, labels=["0–19", "20–39", "40–59", "60–79", "80–100"])


def load_weights(repo):
    path = "src/common/constants.basketball.ts"
    s = git(repo, "show", f"{OLD}:{path}").decode()
    specs = {}
    for name in COMPOSITES:
        found = re.search(rf"\b{name}: \{{\s*ratings: (\[[^\]]+\]),\s*(?:weights: (\[[^\]]+\]),)?", s)
        require(found is not None, f"Cannot read {name} from {path}")
        keys = json.loads(found[1])
        weights = json.loads(found[2]) if found[2] else [1] * len(keys)
        require(len(keys) == len(weights), name)
        specs[name] = (keys, np.array(weights))
    return specs


def composites(value, specs):
    # Native compositeRating with no scouting fuzz or injury/lineup effects.
    out = {}
    for name, (keys, weights) in specs.items():
        fields = np.broadcast_arrays(*[value[k] if isinstance(k, str) else k for k in keys])
        value_sum = np.tensordot(weights, np.stack(fields), axes=1)
        out[name] = np.clip(value_sum / (100 * weights.sum()), 0, 1)
    return out


def attach_context(frame, specs):
    d = frame.sort_values(COMPARABLE, ignore_index=True).copy()
    prior = d.groupby(KEY, sort=False)[["season", "injury_expected_games", "last_team", "mp82", *R]].shift()
    d["continuous"] = prior.season.eq(d.season - 1)
    d["growth"] = d.source.isin(["direct", "inferred"]) & ~d.locked
    d["clean_growth"] = d.growth & ~d.prior_damage
    d["low_reported_injury"] = (
        d.clean_growth & prior.injury_expected_games.fillna(0).lt(20) &
        d.injury_expected_games.lt(20) & ~d.inseason_damage &
        d.injury_open_games.fillna(0).lt(10)
    )
    d["pre_equals_prior"] = d.continuous & (
        prior[R].to_numpy() == d[P].to_numpy()
    ).all(axis=1)
    d["age_band"] = age_band(d.age)
    d["prior_mp82"] = prior.mp82.where(d.continuous)
    d["prior_team"] = prior.last_team.where(d.continuous)
    d["same_team_pair"] = (
        d.continuous & d.prior_team.notna() & (d.prior_team == d.first_team) &
        (d.first_team == d.last_team)
    )
    d["minutes_band"] = minutes_band(d.mp82.round())
    d["initial_minutes_band"] = minutes_band(d.prior_mp82.fillna(0).round())
    groups = d.groupby(KEY, sort=False)
    d["entry_ovr"] = groups.ovr.transform("first")
    d["entry_level"] = pd.cut(d.entry_ovr, OVR_CUTS, labels=["<40", "40–49", "50–59", "60–69", "70+"])
    d["peak_minutes"] = groups.mp82.transform("max")
    d["career_minutes_band"] = minutes_band(d.peak_minutes.round())
    d["n_playing_seasons"] = groups.regular_record.transform("sum")
    active = d[d.growth & d.continuous & d[R[0]].notna()]
    uncertain = active[(~active.pre_equals_prior) & ~active.prior_damage &
                       active.source.eq("direct") & active.age.gt(16)]
    # First league records may follow a predraft row. Document this bridge separately.
    documented = uncertain.source.notna()
    if len(uncertain):
        previous_source = groups.source.shift()
        documented = previous_source.loc[uncertain.index].isin(["predraft", "missing", "first_export", "unattributed"])
    require(documented.all(), f"Unexplained changes before the developer call: {uncertain.loc[~documented, COMPARABLE].head()}")
    current = {r: d["r_" + r].to_numpy(dtype=float) for r in ABILITY}
    prior = {r: d["pre_" + r].to_numpy(dtype=float) for r in ABILITY}
    g_now, g_before = composites(current, specs), composites(prior, specs)
    for name in specs:
        d["g_" + name] = g_now[name]
        d["dg_" + name] = g_now[name] - g_before[name]
    return d


def individual_screen(frame, index, out):
    d = frame[frame.growth].copy()
    d["large"] = (np.abs(d[D].to_numpy()) >= BIG).sum(axis=1)
    d["large_creation"] = d[["d_" + r for r in CREATION]].abs().ge(8).sum(axis=1)
    d["mixed_creation"] = (d[["d_" + r for r in CREATION]].max(axis=1) >= 6) & (
        d[["d_" + r for r in CREATION]].min(axis=1) <= -6
    )
    d["clean_technical8"] = (d.large_creation > 0) & d.clean_growth
    d["reported_health_technical8"] = (d.large_creation > 0) & d.low_reported_injury
    d["early_both_athletic_down"] = d.age.le(27) & d.d_spd.le(-3) & d.d_jmp.le(-3) & d.clean_growth
    d["has_diq_down_ft_up"] = d.age.ge(32) & d.d_diq.le(-3) & d.d_ft.ge(4) & d.clean_growth
    next_d = d.groupby(KEY, sort=False)[["season", "clean_growth", "pre_equals_prior", *D]].shift(-1)
    d["immediate_reversal"] = (
        (d[D].abs().to_numpy() >= BIG)
        & (next_d[D].abs().to_numpy() >= BIG)
        & (d[D].to_numpy() * next_d[D].to_numpy() < 0)
    ).any(axis=1) & next_d.season.eq(d.season + 1) & d.clean_growth & next_d.clean_growth.eq(True) & next_d.pre_equals_prior.eq(True)
    cols = ["large_creation", "mixed_creation", "clean_technical8", "reported_health_technical8",
            "early_both_athletic_down", "immediate_reversal"]
    counts = d.groupby(KEY)[cols].sum()
    observed = frame.loc[frame.source.ne("missing")].copy()
    scored = observed.groupby(KEY).agg(
        first_age=("age", "min"), latest_age=("age", "max"),
        first_record=("season", "min"), last_record=("season", "max"),
        direct_steps=("growth", "sum"), clean_steps=("clean_growth", "sum"),
        highest_minutes=("mp82", "max"), played_seasons=("regular_record", "sum"),
        total_minutes=("min", "sum"), first_position=("position", "first"),
        first_ovr=("entry_ovr", "first"), start_tier=("entry_level", "first"),
        has_inseason_damage=("inseason_damage", "any"),
    )
    level_paths = observed.groupby(KEY)[R].last() - observed.groupby(KEY)[R].first()
    level_paths.columns = ["total_" + c[2:] for c in level_paths.columns]
    extreme = d.groupby(KEY)[D].agg(lambda a: a.abs().max())
    extreme.columns = ["max_absolute_" + c[2:] for c in D]
    index = index.set_index(KEY).join([scored, counts, level_paths, extreme]).reset_index()
    flag_fields = cols + ["direct_steps", "clean_steps"]
    index[flag_fields] = index[flag_fields].fillna(0).astype(int)
    index["review_status"] = np.select(
        [index.direct_steps.gt(0), index.origin_season.notna()],
        ["screened_growth_path", "in_window_without_growth"], default="no_stint_in_window"
    )
    put(index, out, "career_screen_index")
    return d


def skill_steps(d, out):
    pieces = []
    for k in ABILITY:
        x = d[KEY + ["season", "age", "age_band", "source", "entry_level", "initial_minutes_band",
                     "minutes_band", "career_minutes_band", "clean_growth", "low_reported_injury",
                     "real", "pos_group", "pre_" + k, "d_" + k]].copy()
        x = x.rename(columns={"pre_" + k: "level", "d_" + k: "change"})
        x["skill"] = k
        x["raw_band"] = rating_band(x.level)
        x["abs5"] = x.change.abs().ge(5)
        x["abs8"] = x.change.abs().ge(8)
        x["rise8"] = x.change.ge(8)
        x["fall8"] = x.change.le(-8)
        x["at_zero"] = x.level.add(x.change).eq(0)
        x["at_hundred"] = x.level.add(x.change).eq(100)
        pieces.append(x)
    all_skills = pd.concat(pieces, ignore_index=True)
    for keys, name in [
        (["arm", "skill", "age"], "annual_each_age"),
        (["arm", "skill", "age_band", "raw_band"], "annual_age_and_ability"),
        (["arm", "skill", "age_band", "entry_level", "career_minutes_band"], "annual_age_and_career"),
        (["arm", "skill", "age_band", "pos_group"], "annual_age_and_position"),
    ]:
        z = all_skills[all_skills.clean_growth]
        g = z.groupby(keys, observed=True, as_index=False)
        metric = g.agg(n=("change", "size"), avg=("change", "mean"), sd=("change", "std"),
                       abs5=("abs5", "mean"), abs8=("abs8", "mean"), rise8=("rise8", "mean"),
                       fall8=("fall8", "mean"), at_zero=("at_zero", "mean"), at_hundred=("at_hundred", "mean"))
        put(metric, out, name)


def annual_creation_boundary(frame, out, label):
    d = frame.loc[frame.low_reported_injury, ["arm", "start", "seed", "age", *["d_" + k for k in CREATION]]].copy()
    d["any8"] = d[["d_" + k for k in CREATION]].abs().ge(8).any(axis=1)
    values = {"n": ("any8", "size"), "events": ("any8", "sum"), "rate": ("any8", "mean")}
    put(d.groupby(["arm", "age"], as_index=False).agg(**values), out, label + "_technical_by_age")
    put(d.groupby(["arm", "start", "seed", "age"], as_index=False).agg(**values), out, label + "_technical_age_by_cell")


def clean_windows(frame, horizon):
    # A Growth-only path has contiguous years and the same ability vector carried
    # into the next offseason. This distinguishes injury and acquisition context.
    d = frame
    if len(d) < horizon:
        return d.iloc[0:0].copy(), np.empty((0, horizon, len(ABILITY)))
    keys = d.groupby(KEY, sort=False).ngroup().to_numpy()
    season = d.season.to_numpy()
    source_ok = d.clean_growth.to_numpy()
    intact = d.pre_equals_prior.to_numpy()
    steps = sliding_window_view(d[D].to_numpy(dtype=float), horizon, axis=0).transpose(0, 2, 1)
    finish = np.arange(horizon - 1, len(d))
    origins = finish - horizon + 1
    use = (
        (keys[finish] == keys[origins]) & (season[finish] - season[origins] == horizon - 1) &
        sliding_window_view(source_ok, horizon).all(axis=1) &
        sliding_window_view(intact, horizon)[:, 1:].all(axis=1)
    )
    origins, finish = origins[use], finish[use]
    cols = [*KEY, "name", "slug", "age", "age_band", "season", "entry_level", "pos_group",
            "career_minutes_band", "initial_minutes_band", "real", "prior_mp82", "prior_team",
            "coaching", "origin_season", *P]
    meta = d.iloc[origins][cols].reset_index(drop=True)
    meta["last_season"] = season[finish]
    meta["min_terminal"] = d.mp82.to_numpy()[finish]
    meta["evidence_no_long_injury"] = sliding_window_view(
        d.low_reported_injury.to_numpy(), horizon
    )[use].all(axis=1)
    meta["horizon"] = horizon
    return meta, steps[use]


def skill_windows(frame, out, label, horizons):
    summaries, per_cell, correlations, composite_summaries, per_player = [], [], [], [], []
    for window in horizons:
        rows, steps = clean_windows(frame, window)
        net = steps.sum(axis=1)
        start = steps.cumsum(axis=1)[:, :2, :].mean(axis=1)
        end = steps.cumsum(axis=1)[:, -2:, :].mean(axis=1)
        trajectory = net
        select = range(len(ABILITY))
        for j in select:
            k = ABILITY[j]
            x = rows[[*KEY, "age", "age_band", "prior_mp82", "career_minutes_band", "entry_level"]].copy()
            x["skill"] = k
            x["raw_band"] = rating_band(rows[P[j]])
            x["net"] = trajectory[:, j]
            x["early_vs_late"] = end[:, j] - start[:, j]
            x["rise10"] = x.net.ge(10)
            x["fall10"] = x.net.le(-10)
            sign = np.sign(trajectory[:, j])
            x["sustained"] = ((steps[:, :, j] * sign[:, None]) > 0).sum(axis=1) >= (window - 1)
            contribution = np.max(steps[:, :, j] * sign[:, None], axis=1)
            x["one_large_year"] = contribution >= .7 * np.abs(x.net)
            x["one_large_year"] &= x.rise10 | x.fall10
            x["direction_changes"] = ((steps[:, 1:, j] * steps[:, :-1, j]) < 0).sum(axis=1)
            x["steady_large_rise"] = x.rise10 & x.sustained
            x["steady_large_fall"] = x.fall10 & x.sustained
            x["large"] = x.rise10 | x.fall10
            keys = ["arm", "skill", "age_band"]
            total = x.groupby(keys, observed=True, as_index=False).agg(
                n=("net", "size"), mean=("net", "mean"), sd=("net", "std"),
                sd_late_minus_early=("early_vs_late", "std"),
                gain10=("rise10", "mean"), loss10=("fall10", "mean"),
                steady_gain10=("steady_large_rise", "mean"), steady_loss10=("steady_large_fall", "mean"),
                n_large=("large", "sum"), one_year_count=("one_large_year", "sum"),
                avg_reversals=("direction_changes", "mean"),
            )
            total["horizon"] = window
            summaries.append(total)
            cells = x.groupby(["arm", "start", "seed", "skill", "age_band"], observed=True, as_index=False).agg(
                n=("net", "size"), mean=("net", "mean"), sd=("net", "std"),
                gain10=("rise10", "mean"), loss10=("fall10", "mean"),
                steady_gain10=("steady_large_rise", "mean"), steady_loss10=("steady_large_fall", "mean"),
            )
            cells["horizon"] = window
            per_cell.append(cells)
            if window == 4 and label == "native":
                detail = x.groupby([*keys, "raw_band", "career_minutes_band"], observed=True, as_index=False).agg(
                    n=("net", "size"), mean=("net", "mean"), sd=("net", "std"),
                    gain10=("rise10", "mean"), loss10=("fall10", "mean"),
                )
                composite_summaries.append(detail)
                careers = x.groupby(KEY)
                individual = careers.agg(
                    windows=("net", "size"), min_net=("net", "min"), max_net=("net", "max"),
                    large_gains=("rise10", "sum"), large_losses=("fall10", "sum"),
                    sustained_gains=("steady_large_rise", "sum"), sustained_losses=("steady_large_fall", "sum"),
                    one_year_dominated=("one_large_year", "sum"),
                )
                individual["min_origin_age"] = x.age.loc[careers.net.idxmin()].to_numpy()
                individual["max_origin_age"] = x.age.loc[careers.net.idxmax()].to_numpy()
                per_player.append(individual.assign(skill=k).reset_index())
        probe = rows[["arm", "age_band", "age"]].join(pd.DataFrame(trajectory, columns=ABILITY))
        for (arm, band), cohort in probe.groupby(["arm", "age_band"], observed=True):
            net_ = cohort[ABILITY] - cohort.groupby("age")[ABILITY].transform("mean")
            corr = net_.corr()
            for a, b in combinations(ABILITY, 2):
                correlations.append({"arm": arm, "age_band": band, "skill_a": a, "skill_b": b,
                                     "n": len(net_), "horizon": window, "r": corr.loc[a, b]})
    put(pd.concat(summaries, ignore_index=True), out, label + "_ability_windows")
    put(pd.concat(per_cell, ignore_index=True), out, label + "_ability_windows_by_cell")
    put(pd.DataFrame(correlations), out, label + "_multiyear_ability_correlations")
    if composite_summaries:
        put(pd.concat(composite_summaries, ignore_index=True), out, "four_year_by_skill_tier")
        pd.concat(per_player, ignore_index=True).to_parquet(out / "individual_four_year_skills.parquet", index=False)


def episodes(d, out):
    rows = []
    group = d.groupby(KEY, sort=False)
    future1 = group[["season", "clean_growth", "pre_equals_prior", "low_reported_injury", *D]].shift(-1)
    future2 = group[["season", "clean_growth", "pre_equals_prior", "low_reported_injury", *D]].shift(-2)
    for j, k in enumerate(ABILITY):
        valid = d["d_" + k].abs().ge(BIG[j]) & d.clean_growth
        has_next1 = future1.season.eq(d.season + 1) & future1.clean_growth.eq(True) & future1.pre_equals_prior.eq(True)
        has_next2 = has_next1 & future2.season.eq(d.season + 2) & future2.clean_growth.eq(True) & future2.pre_equals_prior.eq(True)
        z = d.loc[valid, [*KEY, "name", "slug", "real", "season", "age", "age_band", "pos_group", "entry",
                          "entry_level", "prior_mp82", "mp82", "initial_minutes_band", "career_minutes_band",
                          "source", "team_pre", "first_team", "last_team", "same_team_pair",
                          "low_reported_injury", "injury_events", "injury_expected_games", "inseason_damage"]].copy()
        z["skill"] = k
        z["change"] = d.loc[valid, "d_" + k]
        z["before"] = d.loc[valid, "pre_" + k]
        z["after"] = d.loc[valid, "r_" + k]
        z["next_change"] = future1.loc[valid, "d_" + k].where(has_next1)
        z["second_next_change"] = future2.loc[valid, "d_" + k].where(has_next2)
        direction = np.sign(z.change)
        z["opposite_large"] = (z.next_change * direction <= -BIG[j]).where(z.next_change.notna())
        z["retained_one"] = (direction * (z.change + z.next_change) >= z.change.abs() * .5).where(z.next_change.notna())
        z["retained_two"] = (
            direction * (z.change + z.next_change + z.second_next_change) >= z.change.abs() * .5
        ).where(z.second_next_change.notna())
        z["erased_two"] = (
            direction * (z.change + z.next_change + z.second_next_change) <= 0
        ).where(z.second_next_change.notna())
        z["prior_rating_band"] = rating_band(z.before)
        rows.append(z)
    x = pd.concat(rows, ignore_index=True)
    x.to_parquet(out / "large_ability_episodes.parquet", index=False)
    x["direction"] = np.where(x.change > 0, "rise", "fall")
    table = x.groupby(["arm", "age_band", "skill", "direction"], as_index=False, observed=True).agg(
        events=("change", "size"), n_next=("retained_one", "count"), n_2yr=("retained_two", "count"),
        retraced_big_next=("opposite_large", "mean"), retains_half_next=("retained_one", "mean"),
        retains_half_in_2yr=("retained_two", "mean"), erased_after_2yr=("erased_two", "mean"),
    )
    put(table, out, "episode_followthrough")


def forked_abilities(frame, out, label):
    base = frame[frame.source.isin(["opening_receipt", "opening_export"]) &
                 frame.active_pre.eq("team") & frame.real].copy()
    x = frame[(frame.source != "missing") & frame.real & frame.r_hgt.notna()].copy()
    x["t"] = x.season - x.start
    baseline_key = ["arm", "start", "seed", "slug"]
    require(not base.duplicated(baseline_key).any(), "Duplicate slugs in opening snapshots")
    x = x.merge(base[baseline_key + ["age", *R]], on=baseline_key, suffixes=("", "_origin"), validate="many_to_one")
    # Compare the alternate worlds for the same player and identical opening vector.
    keys = ["arm", "start", "slug", "t"]
    keys0 = [k + "_origin" for k in R]
    rows = []
    for (arm, start), season in x.groupby(["arm", "start"]):
        for a, b in combinations(sorted(season.seed.unique()), 2):
            z = season[season.seed == a].merge(season[season.seed == b], on=keys,
                                             suffixes=("_a", "_b"), validate="one_to_one")
            same = np.all(z[[k + "_a" for k in keys0]].to_numpy() ==
                          z[[k + "_b" for k in keys0]].to_numpy(), axis=1)
            z = z[same].copy()
            z["group_age"] = age_band(z.age_origin_a)
            for (offset, band), g in z[z.t.isin([1, 3, 5, 8])].groupby(["t", "group_age"], observed=True):
                for k in ABILITY:
                    diff = (g["r_" + k + "_a"] - g["r_" + k + "_b"]).abs()
                    rows.append({
                        "arm": arm, "start": start, "seed_a": a, "seed_b": b, "observed_years": offset,
                        "entry_age": band, "skill": k, "n": len(g), "median_gap": diff.median(),
                        "mean_gap": diff.mean(), "p90_gap": diff.quantile(.9), "at_least_10": (diff >= 10).mean(),
                    })
    put(pd.DataFrame(rows), out, label + "_skill_forks")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=TABLES)
    cli.add_argument("--git", type=Path, default=REPO)
    args = cli.parse_args()
    specs = load_weights(args.git)
    native = attach_context(pd.read_parquet(args.out / "native_player_years.parquet"), specs)
    native.to_parquet(args.out / "native_screened_years.parquet", index=False)
    index = pd.read_csv(args.out / "all_player_index.csv")
    d = individual_screen(native, index, args.out)
    skill_steps(d, args.out)
    annual_creation_boundary(native, args.out, "native")
    skill_windows(native, args.out, "native", (3, 4, 5))
    episodes(d, args.out)
    forked_abilities(native, args.out, "native")
    archived = attach_context(pd.read_parquet(args.out / "historical_player_years.parquet"), specs)
    annual_creation_boundary(archived, args.out, "historical")
    skill_windows(archived, args.out, "historical", (4,))
    forked_abilities(archived, args.out, "historical")
    print(f"Screened {len(d):,} direct ability transitions and all eligible career windows.")


if __name__ == "__main__":
    main()
