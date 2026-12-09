"""Compare role, realized performance, roster strength, and NBA career windows."""
import argparse
from pathlib import Path
import sys

import numpy as np
import pandas as pd

from audit_native import CELL, HERE, STUDY, age_group, table

sys.path.insert(0, str(STUDY))
from nba_evidence import DATA, division, nba_panel

CATEGORIES = {
    "tp": ("tp", "tpa", 100),
    "fg": ("fgMidRange", "fgaMidRange", 65),
    "ft": ("ft", "fta", 100),
    "dnk": ("fgAtRim", "fgaAtRim", 100),
    "ins": ("fgAtRim", "fgaAtRim", 100),
}


def game_case_readback(path):
    x = pd.read_csv(path)
    x = x[x.after_season_complete.eq(True) & x.age.between(19, 35)].copy()
    x["played_both"] = x[["mp82", "after_mp82"]].min(axis=1).ge(750)
    x["rate_change"] = np.nan
    x["accuracy_change"] = np.nan
    for skill, (makes, attempts, floor) in CATEGORIES.items():
        mask = x.skill.eq(skill) & x.played_both
        x.loc[mask, "rate_change"] = 36 * (
            division(x["after_" + attempts], x.after_min) - division(x[attempts], x["min"])
        )
        accuracy = mask & x[["after_" + attempts, attempts]].min(axis=1).ge(floor)
        x.loc[accuracy, "accuracy_change"] = (
            division(x["after_" + makes], x["after_" + attempts]) - division(x[makes], x[attempts])
        )
    x["minutes_change"] = x.after_mp82 - x.mp82
    x["plays_change"] = (x.after_plays36 - x.plays36).where(x.played_both)
    x["points_change"] = (x.after_pts36 - x.pts36).where(x.played_both)
    x["TS_change"] = (x.after_ts - x.ts).where(x.played_both)
    return x.groupby([*CELL, "band", "skill", "same_team"], observed=True).agg(
        n=("skill", "size"), n_played_both=("played_both", "sum"), accuracy_n=("accuracy_change", "count"),
        median_rating_change=("loss", "median"), minute_change=("minutes_change", "median"),
        shot_rate_change=("rate_change", "median"), accuracy_change=("accuracy_change", "median"),
        plays_change=("plays_change", "median"), points_change=("points_change", "median"),
        ts_change=("TS_change", "median"),
    ).reset_index()


def nba_performance(d, native, matched=False):
    source = native[native.season_complete & native.regular_record & native["min"].gt(0)].copy()
    source["plays"] = source.fga + .44 * source.fta + source.tov
    actual = d.rename(columns={"slug": "pid"}).assign(arm="NBA")
    if matched:
        references = []
        for (start, seed), cell in source.groupby(["start", "seed"]):
            first, last = cell.season.min(), min(cell.season.max(), actual.season.max())
            references.append(actual[actual.season.between(first, last)].assign(start=start, seed=seed))
        ref = pd.concat(references, ignore_index=True)
        source = source[source.season.le(actual.season.max())]
    else:
        ref = actual.assign(start=0, seed=0)
    cols = [*CELL, "pid", "season", "age", "mp82", "min", "plays", "pts", "fga", "fta", "ast", "tpa", "tov",
            "first_team", "last_team", "n_teams"]
    x = pd.concat([source[cols], ref[cols]], ignore_index=True).sort_values([*CELL, "pid", "season"])
    grouped = x.groupby([*CELL, "pid"], sort=False)
    end = x.groupby(CELL).season.transform("max")
    x["plays36"] = 36 * division(x.plays, x["min"])
    x["pts36"] = 36 * division(x.pts, x["min"])
    x["ast36"] = 36 * division(x.ast, x["min"])
    x["ts"] = division(x.pts, 2 * (x.fga + .44 * x.fta))
    x["band"] = age_group(x.age)
    rows = []
    for years in [2, 4]:
        future = grouped[["season", "mp82", "plays", "pts", "ast", "min", "fga", "fta", "first_team", "last_team"]].shift(-years)
        prior_future = grouped[["season", "mp82", "plays", "pts", "ast", "min", "fga", "fta"]].shift(-(years - 1))
        current = x[x.age.between(21, 34) & (x.season + years <= end) & x.mp82.ge(200)].copy()
        end_observed = future.loc[current.index, "season"].eq(current.season + years)
        consecutive = prior_future.loc[current.index, "season"].eq(current.season + years - 1)
        current["mp82_end"] = future.loc[current.index, "mp82"].where(end_observed, 0)
        current["mp82_before_end"] = prior_future.loc[current.index, "mp82"].where(consecutive, 0)
        current["same_team"] = (future.loc[current.index, "first_team"].eq(current.first_team) &
                                future.loc[current.index, "last_team"].eq(current.first_team) &
                                current.first_team.eq(current.last_team))
        for col in ["plays", "pts", "ast"]:
            current[col + "36_end"] = 36 * division(future.loc[current.index, col], future.loc[current.index, "min"])
            current[col + "36_change"] = (current[col + "36_end"] - current[col + "36"]).where(
                current.mp82.ge(750) & current.mp82_end.ge(750))
        current["late_rotation"] = current.mp82.lt(750) & current.mp82_end.ge(1250) & current.mp82_before_end.ge(1000)
        current["creator_increase"] = (current.plays36_change.ge(4) & current.pts36_change.ge(3) &
            current.mp82_end.ge(1250) & current.mp82_before_end.ge(1000))
        current["creator_decrease"] = (current.plays36_change.le(-4) & current.pts36_change.le(-3) &
            current.mp82_end.ge(750))
        current["lost_role"] = current.mp82.ge(1250) & current.mp82_end.lt(750)
        current["level"] = pd.cut(current.mp82, [199, 749, 1249, 1999, 4000])
        current["era"] = np.where(current.season.lt(2010), "1997-2009", "2010+")
        for group, z in [("all", current), ("same team at endpoints", current[current.same_team])]:
            rows.append(z.groupby([*CELL, "era", "band", "level"], observed=True).agg(
                n=("pid", "size"), gained_rotation=("late_rotation", "sum"), lost_role=("lost_role", "sum"),
                creator_gain=("creator_increase", "sum"), creator_loss=("creator_decrease", "sum"),
                comparable_production=("plays36_change", "count"), median_plays_change=("plays36_change", "median"),
                upside_plays=("plays36_change", lambda s: s.quantile(.9)), downside_plays=("plays36_change", lambda s: s.quantile(.1)),
            ).reset_index().assign(years=years, scope=group))
    return pd.concat(rows, ignore_index=True)


def roster_dispersion(native):
    x = native[native.season_complete & native.active_pre.eq("team") & native.ovr.notna()].copy()
    assert x.team_pre.notna().all()
    group = [*CELL, "season", "team_pre"]
    rank = x.sort_values([*group, "ovr", "pid"], ascending=[True] * len(group) + [False, True]).copy()
    rank["slot"] = rank.groupby(group).cumcount()
    rank = rank[rank.slot.lt(10)].copy()
    rank["weighted_ovr"] = .3334 * np.exp(-.1609 * rank.slot) * rank.ovr * 50 / 15
    rank["top3"] = rank.weighted_ovr.where(rank.slot.lt(3), 0)
    rank["middle"] = rank.weighted_ovr.where(rank.slot.between(3, 6), 0)
    rank["depth"] = rank.weighted_ovr.where(rank.slot.ge(7), 0)
    team = rank.groupby(group).agg(top3=("top3", "sum"), middle=("middle", "sum"), depth=("depth", "sum"),
        strongest=("ovr", "max"), avg_age=("age", "mean")).reset_index()
    team["weighted_ovr"] = team.top3 + team.middle + team.depth
    rows = []
    for key, league in team.groupby([*CELL, "season"]):
        base = x[np.logical_and.reduce([x[col].eq(value) for col, value in zip([*CELL, "season"], key)])]
        assert league.team_pre.nunique() == 30
        center = league[["top3", "middle", "depth"]].cov()
        out = dict(zip([*CELL, "season"], key)) | {
            "roster_sd": league.weighted_ovr.std(), "player_sd": base.ovr.std(),
            "player_gap": base.ovr.quantile(.97) - base.ovr.median(),
            "top_player_sd": league.strongest.std(),
            "players_65": base.ovr.ge(65).sum(), "players_70": base.ovr.ge(70).sum(),
        }
        for col in center:
            out["variance_of_" + col] = center.loc[col, col]
            out["variance_with_covariance_" + col] = center[col].sum()
        assert np.isclose(center.to_numpy().sum(), league.weighted_ovr.var())
        rows.append(out)
    return pd.DataFrame(rows)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--observational", type=Path, default=HERE / "results/observational")
    cli.add_argument("--native", type=Path, action="append", required=True)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    columns = [*CELL, "pid", "season", "age", "team_pre", "ovr", "mp82", "min", "pts", "fga", "fta",
               "tpa", "tov", "ast", "first_team", "last_team", "n_teams", "season_complete", "regular_record", "active_pre"]
    d = pd.concat([pd.read_parquet(path, columns=columns) for path in args.native], ignore_index=True)
    assert not d.duplicated([*CELL, "pid", "season"]).any()
    table(roster_dispersion(d), args.out, "roster_dispersion")
    nba = nba_panel(DATA)
    table(nba_performance(nba, d), args.out, "role_performance_windows")
    table(nba_performance(nba, d, matched=True), args.out, "role_performance_matched")
    table(game_case_readback(args.observational / "stable_body_loss_cases.csv"), args.out, "stable_body_game_outcomes")


if __name__ == "__main__":
    main()
