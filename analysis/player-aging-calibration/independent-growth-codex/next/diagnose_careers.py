"""Separate changes in ability, opportunity and career exit in archived leagues."""
from __future__ import annotations

import argparse
from itertools import combinations
from pathlib import Path
import sys

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
STUDY = HERE.parent
sys.path.insert(0, str(STUDY))
from nba_evidence import DATA, age_group, development_identity, write_table

CELL = ["arm", "start", "seed"]
PERSON = [*CELL, "pid"]
ROW = [*PERSON, "season"]
MEASURES = ["usage_proxy", "three36", "free_throw_pct", "ast36", "orb36", "blk36", "drb36", "fta36"]


def nba_seasons(sample):
    fields = ["slug", "season", "bornYear", "min", "team_games", "pos_group", "fga", "tpa", "pts", "ast", "fta", "tov"]
    nba = pd.read_parquet(DATA / "nba_player_seasons.parquet", columns=fields)
    nba = nba[nba.season.between(1997, 2025) & nba.bornYear.notna() & nba.team_games.gt(0)].copy()
    nba = nba[nba.slug.map(development_identity).eq(sample == "development")]
    nba["age"] = nba.season - nba.bornYear
    nba["mp82"] = 82 * nba["min"] / nba.team_games
    return nba.rename(columns={"slug": "pid"})


def career_exit(native, nba, anchor_years=None):
    keep = ["pid", "season", "age", "min", "mp82", "pos_group", "fga", "tpa", "pts", "ast", "fta", "tov"]
    played = native[native.season_complete & native.regular_record & native["min"].gt(0)].copy()
    last_full = played.groupby(["start", "seed"]).season.max().clip(upper=nba.season.max())
    groups = []
    for (arm, start, seed), frame in played.groupby(CELL):
        horizon = last_full.loc[start, seed]
        groups.append(((arm, start, seed), frame[frame.season.between(start, horizon)][keep], horizon))
    for start, seed in native[["start", "seed"]].drop_duplicates().itertuples(index=False, name=None):
        horizon = last_full.loc[start, seed]
        groups.append((("NBA", start, seed), nba[nba.season.between(start, horizon)][keep], horizon))

    summaries = []
    for (arm, start, seed), frame, last_season in groups:
        frame = frame.sort_values(["pid", "season"])
        frame["share3"] = frame.tpa.div(frame.fga.where(frame.fga.gt(0)))
        frame["usage36"] = (frame.fga + .44 * frame.fta + frame.tov).mul(36).div(frame["min"])
        frame["shot36"] = frame.fga.mul(36).div(frame["min"])
        frame["three36"] = frame.tpa.mul(36).div(frame["min"])
        older = frame[frame.age.ge(27) & frame.mp82.ge(750)].copy()
        if anchor_years is not None:
            older = older[older.season.isin(anchor_years)]
        older["age_band"] = age_group(older.age)
        older["role"] = older.pos_group.fillna("unknown")
        older["exposure"] = np.where(older.mp82.ge(1800), "1800+", "750–1799")
        older["shot_mix"] = np.where(older.share3.ge(.36), "high 3P share", "low 3P share")
        base = ["pid", "season"]
        past = frame[base + ["mp82", "usage36", "shot36", "three36", "tpa", "fga", "share3"]]
        for horizon in (1, 3):
            eligible = older[older.season.le(last_season - horizon)]
            next_year = past.assign(season=past.season - horizon)
            paired = eligible.merge(next_year, on=base, how="left", suffixes=("", "_next"), validate="one_to_one")
            paired["played"] = paired.mp82_next.gt(0)
            paired["rotated"] = paired.mp82_next.ge(750)
            paired["qualified"] = paired.mp82_next.ge(400)
            paired["mins_after"] = paired.mp82_next.fillna(0)
            for key in ("usage36", "shot36", "three36", "share3"):
                paired[f"d_{key}"] = (paired[f"{key}_next"] - paired[key]).where(paired.qualified)
            for level in ("all", "role", "exposure", "shot_mix"):
                sample = paired.assign(stratum="all" if level == "all" else paired[level])
                grouped = sample.groupby(["age_band", "stratum"], observed=True, as_index=False)
                result = grouped.agg(
                    n=("pid", "size"), players=("pid", "nunique"),
                    played=("played", "mean"), rotated=("rotated", "mean"), qualified=("qualified", "sum"),
                    minutes_before=("mp82", "mean"), minutes_after=("mins_after", "mean"),
                    **{f"d_{key}": (f"d_{key}", "mean") for key in ("usage36", "shot36", "three36", "share3")},
                )
                summaries.append(result.assign(arm=arm, start=start, seed=seed, horizon=horizon,
                                               last_season=last_season, stratify=level))
    return pd.concat(summaries, ignore_index=True)


def native_exit_routes(native, nba_last_season):
    complete = native[native.season_complete]
    last = complete.groupby(CELL, as_index=False).season.max().rename(columns={"season": "last_season"})
    anchors = complete[complete.age.ge(27) & complete.mp82.ge(750)][ROW + ["age", "mp82", "retired"]]
    anchors = anchors.merge(last, on=CELL, validate="many_to_one")
    anchors["last_season"] = anchors.last_season.clip(upper=nba_last_season)
    anchors["exposure"] = np.where(anchors.mp82.ge(1800), "1800+", "750–1799")
    anchors["age_band"] = age_group(anchors.age)
    statistics = []
    future = complete[ROW + ["mp82", "active_pre"]]
    for horizon in (1, 3):
        base = anchors[anchors.season.add(horizon).le(anchors.last_season)]
        later = future.assign(season=future.season - horizon)
        links = base.merge(later, on=ROW, how="left", suffixes=("", "_later"), validate="one_to_one")
        links["outcome"] = np.select(
            [links.mp82_later.ge(750), links.mp82_later.gt(0),
             links.retired.le(links.season + horizon), links.active_pre.eq("team")],
            ["rotation", "limited minutes", "retired", "rostered without minutes"],
            default="no minutes or preseason team",
        )
        count = links.groupby([*CELL, "age_band", "exposure", "outcome"], as_index=False, observed=True).size()
        denominator = count.groupby([*CELL, "age_band", "exposure"], observed=True)["size"].transform("sum")
        statistics.append(count.assign(horizon=horizon, share=count["size"].div(denominator), total=denominator))
    return pd.concat(statistics, ignore_index=True)


def matched_veteran_survival(native, candidate, nba_last_season, one_per_player=False):
    horizon = 3
    identity = ["start", "seed", "slug", "season"]
    experienced = native[native.season_complete & native.real & native.slug.notna()]
    experienced = experienced[[*CELL, "slug", "season", "age", "mp82"]]
    last = experienced.groupby(CELL).season.transform("max").clip(upper=nba_last_season)
    anchors = experienced[experienced.age.ge(27) & experienced.mp82.ge(750) &
                           experienced.season.add(horizon).le(last)]
    later = experienced[[*CELL, "slug", "season", "mp82"]].assign(season=lambda x: x.season - horizon)
    links = anchors.merge(later, on=[*CELL, "slug", "season"], how="left", suffixes=("", "_later"),
                          validate="one_to_one")
    links["played"] = links.mp82_later.gt(0)
    links["rotated"] = links.mp82_later.ge(750)
    links["exposure"] = links.mp82.ge(1800).map({True: "1800+", False: "750–1799"})
    left = links[links.arm.eq(candidate)].drop(columns="arm")
    others = []
    for arm in sorted((set(links.arm) & {"CODEX_V5", "ROLE", "ENTRY"}) - {candidate}):
        right = links[links.arm.eq(arm)].drop(columns="arm")
        same = left.merge(right, on=[*identity, "age", "exposure"], how="inner",
                          suffixes=("_candidate", "_control"), validate="one_to_one")
        same["age_band"] = age_group(same.age)
        if one_per_player:
            same = same.sort_values("season").drop_duplicates(["start", "seed", "slug", "age_band", "exposure"])
        same["only_candidate"] = same.played_candidate & ~same.played_control
        same["only_control"] = same.played_control & ~same.played_candidate
        summary = same.groupby(["start", "seed", "age_band", "exposure"], as_index=False, observed=True).agg(
            n=("slug", "size"), players=("slug", "nunique"), candidate_played=("played_candidate", "mean"),
            control_played=("played_control", "mean"), candidate_rotated=("rotated_candidate", "mean"),
            control_rotated=("rotated_control", "mean"), only_candidate=("only_candidate", "sum"),
            only_control=("only_control", "sum"),
        )
        others.append(summary.assign(candidate=candidate, control=arm))
    return pd.concat(others, ignore_index=True)


def veteran_role_paths(native, last_nba_season):
    """Link skill changes, use and exit for the same age, position and starting level."""
    horizon = 3
    skills = "hgt stre spd jmp endu ins dnk ft fg tp oiq diq drb pss reb".split()
    ratings = ["r_" + skill for skill in skills]
    box = ["min", "mp82", "fga", "tpa", "fta", "tov"]
    valid = native[native.season_complete & native.age.ge(30)].copy()
    last = valid.groupby(CELL).season.transform("max").clip(upper=last_nba_season)
    opening = valid[valid.mp82.ge(750) & valid.ovr.notna() & valid.season.add(horizon).le(last)]
    later = valid[[*ROW, "active_pre", *box, *ratings]].assign(season=lambda x: x.season - horizon)
    pairs = opening.merge(later, on=ROW, suffixes=("", "_after"), how="left", validate="one_to_one")
    pairs["age_band"] = age_group(pairs.age)
    pairs["ability"] = pd.cut(pairs.ovr, [0, 54, 64, 100], labels=["≤54", "55–64", "65+"], include_lowest=True)
    pairs["position"] = pairs.pos_group.fillna("unknown")
    pairs["played"] = pairs.mp82_after.gt(0)
    pairs["rotated"] = pairs.mp82_after.ge(750)
    pairs["retired_by_followup"] = ~pairs.played & pairs.retired.le(pairs.season + horizon)
    pairs["rostered_without_minutes"] = ~pairs.played & pairs.active_pre_after.eq("team").fillna(False)
    qualified = pairs.mp82_after.ge(400)
    pairs["shot_windows"] = qualified
    for skill in skills:
        pairs[f"delta_{skill}"] = pairs[f"r_{skill}_after"] - pairs[f"r_{skill}"]
    for key in ("fga", "tpa", "fta"):
        before = 36 * pairs[key] / pairs["min"]
        after = 36 * pairs[f"{key}_after"] / pairs.min_after.where(pairs.min_after.gt(0))
        pairs[f"change36_{key}"] = (after - before).where(qualified)
    outcome = pairs.groupby([*CELL, "age_band", "position", "ability"], as_index=False, observed=True)
    return outcome.agg(
        windows=("pid", "size"), players=("pid", "nunique"),
        rating_windows=("delta_hgt", "count"), shot_windows=("shot_windows", "sum"),
        played=("played", "mean"), rotated=("rotated", "mean"), retired=("retired_by_followup", "mean"),
        rostered_without_minutes=("rostered_without_minutes", "mean"),
        **{f"d_{skill}": (f"delta_{skill}", "median") for skill in skills},
        **{f"d_{key}36": (f"change36_{key}", "mean") for key in ("fga", "tpa", "fta")},
    )


def rookie_depth(native):
    players = native[native.growth & native.active_pre.eq("team") & native.season_complete].copy()
    team_keys = [*CELL, "season", "team_pre"]
    players["roster_rank"] = players.groupby(team_keys).ovr.rank(ascending=False, method="min")
    ninth = players.sort_values("ovr", ascending=False).groupby(team_keys).nth(8)
    rookies = players[players.season.eq(players.draft_year + 1) & players["round"].isin([1, 2])].copy()
    rookies = rookies.merge(ninth[team_keys + ["ovr"]].rename(columns={"ovr": "ninth_ovr"}), on=team_keys,
                           how="left", validate="many_to_one")
    rookies["ovr_gap"] = rookies.ninth_ovr - rookies.ovr
    rookies["played"] = rookies.mp82.gt(0)
    rookies["rotated"] = rookies.mp82.ge(750)
    rookies["rookie_class"] = np.where(rookies.draft_year.eq(rookies.start), "opening", "later")
    rookies["rank_group"] = pd.cut(rookies.roster_rank, [0, 5, 8, 10, 12, np.inf],
                                  labels=["1–5", "6–8", "9–10", "11–12", "13+"])
    summary = rookies.groupby([*CELL, "rookie_class", "round", "rank_group"], as_index=False, observed=True).agg(
        n=("pid", "size"), ovr=("ovr", "median"), gap=("ovr_gap", "median"),
        played=("played", "mean"), rotated=("rotated", "mean"), minutes=("mp82", "median"),
    )
    return summary, rookies


def forecast_readback(native):
    steps = native[native.growth & native.age.le(29)].copy()
    complete = steps[steps.season_complete]
    through = native.groupby(CELL, as_index=False).season.max().rename(columns={"season": "preseason_through"})
    past = steps[ROW + ["ovr"]]
    windows = complete.merge(past.assign(season=past.season + 2), on=ROW, how="left",
                             suffixes=("", "_ago"), validate="one_to_one").merge(through, on=CELL, validate="many_to_one")
    windows = windows[windows.age.between(21, 27) & windows.ovr_ago.notna() &
                      windows.season.add(29 - windows.age).le(windows.preseason_through)].copy()
    future = steps.sort_values([*PERSON, "season"], ascending=[True] * len(PERSON) + [False]).copy()
    future["future_peak"] = future.groupby(PERSON).ovr.cummax()
    windows = windows.merge(future[ROW + ["future_peak"]], on=ROW, validate="one_to_one")
    windows["gain_2y"] = windows.ovr - windows.ovr_ago
    windows["trend"] = windows.gain_2y - windows.groupby([*CELL, "age"]).gain_2y.transform("median")
    windows["trend_band"] = pd.cut(windows.trend, [-np.inf, -3, 3, np.inf],
                                   labels=["below", "typical", "above"], right=False)
    windows["real_upside"] = windows.future_peak - windows.ovr
    windows["projected_upside"] = windows.pot - windows.ovr
    error = windows.future_peak - windows.pot
    windows["exceeded"] = error.gt(0)
    windows["tied"] = error.eq(0)
    windows["pinball"] = .75 * error.clip(lower=0) - .25 * error.clip(upper=0)
    return windows.groupby([*CELL, "age", "trend_band"], as_index=False, observed=True).agg(
        n=("pid", "size"), forecast=("projected_upside", "mean"), actual=("real_upside", "mean"),
        exceeded=("exceeded", "mean"), tied=("tied", "mean"), loss=("pinball", "mean"),
    )


def game_covariance(path):
    x = pd.read_parquet(path)
    x = x[x.min_mp82.ge(400) & x.same_team & x.metric.isin(MEASURES)].copy()
    ft = x.metric.eq("free_throw_pct")
    x = x[~ft | x[["n_early", "n_late"]].min(axis=1).ge(250)]
    x["resid"] = x.adjusted_change - x.groupby([*CELL, "age", "metric"]).adjusted_change.transform("mean")
    rows = []
    for keys, sample in x.groupby([*CELL, "age_band"], observed=True):
        wide = sample.pivot(index=["slug", "season"], columns="metric", values="resid")
        for a, b in combinations(MEASURES, 2):
            if a not in wide or b not in wide:
                continue
            pair = wide[[a, b]].dropna()
            if len(pair) >= 20 and pair.std().gt(0).all():
                rows.append(dict(zip([*CELL, "age_band"], keys), x=a, y=b, n=len(pair), r=pair[a].corr(pair[b])))
    return pd.DataFrame(rows)


def performance_tails(path):
    metrics = ["usage_proxy", "three36", "three_pct", "free_throw_pct", "ast36", "fta36"]
    x = pd.read_parquet(path)
    x = x[x.min_mp82.ge(400) & x.metric.isin(metrics)].copy()
    qualified = x[["n_early", "n_late"]].min(axis=1).ge(250)
    x = x[~x.metric.eq("free_throw_pct") | qualified]
    thresholds = {"usage_proxy": 3, "three36": 1.25, "three_pct": .05,
                  "free_throw_pct": .05, "ast36": 1.5, "fta36": 1.5}
    limit = x.metric.map(thresholds)
    x["gain"] = x.adjusted_change.ge(limit)
    x["loss"] = x.adjusted_change.le(-limit)
    results = []
    for scope, rows in (("all", x), ("same team", x[x.same_team]), ("team changed", x[~x.same_team])):
        for group in ("pooled", "position"):
            keys = [*CELL, "age_band", "metric"]
            working = rows.assign(position=rows.pos_group.fillna("unknown") if group == "position" else "all")
            stats = working.groupby([*keys, "position"], as_index=False, observed=True).agg(
                windows=("slug", "size"), players=("slug", "nunique"),
                mean=("adjusted_change", "mean"), sd=("adjusted_change", "std"),
                p10=("adjusted_change", lambda s: s.quantile(.1)), p90=("adjusted_change", lambda s: s.quantile(.9)),
                gains=("gain", "mean"), losses=("loss", "mean"),
            )
            results.append(stats.assign(scope=scope))
    return pd.concat(results, ignore_index=True)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--result", type=Path, action="append", required=True)
    cli.add_argument("--sample", choices=["development", "validation"], default="development")
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    panels = pd.concat([pd.read_parquet(result / "native_ratings_and_stats.parquet") for result in args.result],
                       ignore_index=True).drop_duplicates(ROW)
    nba = nba_seasons(args.sample)
    write_table(career_exit(panels, nba), args.out / "career_exit.csv")
    write_table(native_exit_routes(panels, nba.season.max()), args.out / "native_exit_routes.csv")
    rookie_summary, rookies = rookie_depth(panels)
    write_table(rookie_summary, args.out / "rookie_depth.csv")
    write_table(rookies[ROW + ["draft_year", "round", "pick", "team_pre", "age", "pos_group", "pre_endu",
                              "ovr", "d_endu", "roster_rank", "ovr_gap", "mp82"]],
                args.out / "rookie_depth_players.csv")
    write_table(forecast_readback(panels), args.out / "pot_by_recent_development.csv")
    checks = [result / args.sample / "multiyear_game_paths.parquet" for result in args.result]
    correlations = [game_covariance(path) for path in checks if path.is_file()]
    if correlations:
        tables = pd.concat(correlations, ignore_index=True)
        write_table(tables.drop_duplicates([*CELL, "age_band", "x", "y"]), args.out / "same_team_skill_covariance.csv")


if __name__ == "__main__":
    main()
