"""Link personal rating paths to shot and role evidence in BBGM and NBA records."""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from build_paths import CREATION, KEY, TABLES, REPO, put, require
from screen_paths import age_band, attach_context, load_weights

MATCH = ["arm", "identity", "season"]
RATE36_DENOMINATOR = {
    "fga": "fga", "possessions_ended": "plays", "fta": "fta", "ast": "ast", "tov": "tov",
    "orb": "orb", "drb": "drb", "blk": "blk", "stl": "stl", "pts": "pts",
    "rim": "fgaAtRim", "mid": "fgaMidRange", "three": "tpa", "post": "fgaLowPost",
}
ACCURACY = {
    "ft_pct": ("ft", "fta"), "three_pct": ("tp", "tpa"),
    "mid_pct": ("fgMidRange", "fgaMidRange"), "rim_pct": ("fgAtRim", "fgaAtRim"),
}
OTHER = {
    "three_share": ("tpa", "fga"), "rim_share": ("fgaAtRim", "fga"),
    "mid_share": ("fgaMidRange", "fga"), "turnover_share": ("tov", "plays"),
    "free_throw_rate": ("fta", "fga"), "true_shooting": ("pts", "tsa2"),
}
BASIC = sorted({"min", *RATE36_DENOMINATOR.values(), *[c for pair in [*ACCURACY.values(), *OTHER.values()] for c in pair]})


def identities(frame, native):
    d = frame.copy()
    d["identity"] = (d.league + "/" + d.pid.astype(str)) if native else d.slug
    d["start"] = d.start if native else 0
    d["seed"] = d.seed if native else 0
    d["tsa2"] = 2 * (d.fga + .44 * d.fta)
    d["plays"] = d.fga + .44 * d.fta + d.tov
    d["played"] = d.gp > 0
    for c in BASIC:
        if c not in d:
            d[c] = np.nan
    return d


def match_years(frame, offsets, cols, label="offset"):
    core = frame[MATCH + cols].copy()
    for offset in offsets:
        future = core.copy()
        future["season"] -= offset
        future = future.rename(columns={k: f"{k}_{label}{offset}" for k in cols})
        frame = frame.merge(future, on=MATCH, how="inner", validate="one_to_one")
    return frame


def era_rates(frame):
    context = frame[frame.played].groupby(["arm", "league", "season"])[BASIC].sum(min_count=1)
    for k, raw in RATE36_DENOMINATOR.items():
        context[k + "36"] = 36 * context[raw] / context["min"].where(context["min"] > 0)
    for name, (m, a) in {**ACCURACY, **OTHER}.items():
        context[name] = context[m] / context[a].where(context[a] > 0)
    return context[[k + "36" for k in RATE36_DENOMINATOR] + [*ACCURACY, *OTHER]]


def evidence_blocks(frame, group):
    """Compare two full years with two full years, with a gap season."""
    era = era_rates(frame)
    box = frame[frame.mp82.ge(300) & frame.season.between(1997, 2025)].copy()
    if group == "historical":
        # Future archived season rates exist, but the NBA advanced data stop in 2025.
        box = box[box.arm.isin(["PD9", "PD9U"])]
    metrics = [k + "36" for k in RATE36_DENOMINATOR] + [*ACCURACY, *OTHER]
    box = box.join(era.add_prefix("era_"), on=["arm", "league", "season"])
    have_ratings = [c for c in box.columns if c.startswith(("r_", "g_"))]
    metadata = ["age", "pos_group", "mp82", "first_team", "last_team", "n_teams",
                "injury_expected_games", "inseason_damage"]
    for c in ("injury_expected_games", "inseason_damage"):
        if c not in box:
            box[c] = np.nan
    present_cols = BASIC + ["era_" + k for k in metrics] + metadata + have_ratings
    start = box[MATCH + ["league", "slug", "start", "seed", "name", *present_cols]].copy()
    d = match_years(start, [1, 3, 4], present_cols)
    d["age_band"] = age_band(d.age)
    d["same_team"] = d[["n_teams", "n_teams_offset1", "n_teams_offset3", "n_teams_offset4"]].eq(1).all(axis=1)
    d["same_team"] &= d[["last_team", "last_team_offset1", "last_team_offset3",
                         "last_team_offset4"]].nunique(axis=1) == 1
    d["low_injury"] = d[["injury_expected_games", "injury_expected_games_offset1",
                         "injury_expected_games_offset3", "injury_expected_games_offset4"]].lt(20).all(axis=1)

    def totals(k, late):
        if late:
            return d[k + "_offset3"] + d[k + "_offset4"]
        return d[k] + d[k + "_offset1"]

    def league_avg(k, weight, late):
        if late:
            return (d["era_" + k + "_offset3"] * d[weight + "_offset3"]
                    + d["era_" + k + "_offset4"] * d[weight + "_offset4"]) / totals(weight, True)
        return (d["era_" + k] * d[weight] + d["era_" + k + "_offset1"] * d[weight + "_offset1"]) / totals(weight, False)

    derived = {}
    for k, raw in RATE36_DENOMINATOR.items():
        key = k + "36"
        early = 36 * totals(raw, False) / totals("min", False)
        late = 36 * totals(raw, True) / totals("min", True)
        derived["change_" + key] = late - early - (
            league_avg(key, "min", True) - league_avg(key, "min", False)
        )
    for name, (m, a) in {**ACCURACY, **OTHER}.items():
        early_attempts, late_attempts = totals(a, False), totals(a, True)
        derived["ear_n_" + name] = early_attempts
        derived["lat_n_" + name] = late_attempts
        early = totals(m, False) / early_attempts.where(early_attempts > 0)
        late = totals(m, True) / late_attempts.where(late_attempts > 0)
        derived["change_" + name] = late - early - (
            league_avg(name, a, True) - league_avg(name, a, False)
        )
        if name in ACCURACY:
            pooled = (totals(m, False) + totals(m, True)) / (early_attempts + late_attempts)
            derived["noise_" + name] = pooled * (1 - pooled) * (1 / early_attempts + 1 / late_attempts)
    for c in have_ratings:
        derived["change_" + c] = (d[c + "_offset3"] + d[c + "_offset4"] - d[c] - d[c + "_offset1"]) / 2
    return pd.concat([d, pd.DataFrame(derived, index=d.index)], axis=1)


def evaluate_blocks(frame, out, label):
    d = evidence_blocks(frame, label)
    ncols = ["mp82", "mp82_offset1", "mp82_offset3", "mp82_offset4"]
    masks = [
        ("500_all", d[ncols].ge(500).all(axis=1)),
        ("1000_all", d[ncols].ge(1000).all(axis=1)),
        ("500_same_team", d[ncols].ge(500).all(axis=1) & d.same_team),
        ("500_same_team_low_injury", d[ncols].ge(500).all(axis=1) & d.same_team &
         (d.arm.eq("NBA") | d.low_injury)),
    ]
    metrics = [k + "36" for k in RATE36_DENOMINATOR] + [*ACCURACY, *OTHER]
    rows, cell = [], []
    for subset, mask in masks:
        for (arm, band), x in d[mask].groupby(["arm", "age_band"], observed=True):
            for k in metrics:
                threshold = 250 if k == "ft_pct" else 200 if k in ACCURACY else 0
                if threshold:
                    xk = x[x["ear_n_" + k].ge(threshold) & x["lat_n_" + k].ge(threshold)]
                else:
                    xk = x
                xk = xk[xk["change_" + k].notna()]
                c = xk["change_" + k]
                if len(c) < 5:
                    continue
                noise = xk["noise_" + k].mean() if k in ACCURACY else np.nan
                latent = np.sqrt(max(0, c.var() - noise)) if np.isfinite(noise) else np.nan
                rows.append({"arm": arm, "age_band": band, "sample": subset, "metric": k,
                             "attempts_per_block": threshold, "n": len(c), "mean": c.mean(), "sd": c.std(),
                             "after_binomial_sd": latent, "q10": c.quantile(.10), "q90": c.quantile(.90)})
                if subset == "500_all" or (subset == "500_same_team_low_injury" and k == "ft_pct"):
                    for (start, seed), z in xk.groupby(["start", "seed"]):
                        var = z["change_" + k]
                        if len(var) >= 5:
                            cell.append({"arm": arm, "start": start, "seed": seed, "age_band": band,
                                         "sample": subset, "metric": k, "n": len(var),
                                         "mean": var.mean(), "sd": var.std()})
    put(pd.DataFrame(rows), out, label + "_four_year_playing_paths")
    put(pd.DataFrame(cell), out, label + "_four_year_playing_by_cell")
    primary_fields = ["arm", "identity", "slug", "start", "seed", "season", "age", "name", "pos_group",
                      "same_team", "low_injury", *ncols]
    keep = primary_fields + [k for k in d.columns if k.startswith("change_") or k.startswith("ear_n_") or k.startswith("lat_n_")]
    d[keep].to_parquet(out / f"{label}_four_year_player_outcomes.parquet", index=False)
    return d


def channel_summary(d, out, label):
    mappings = {
        "usage": "possessions_ended36", "shootingMidRange": "mid_pct",
        "shootingAtRim": "rim_pct", "shootingLowPost": "post36", "passing": "ast36",
        "shootingFT": "ft_pct", "shootingThreePointer": "three_share",
        "offensiveRebounding": "orb36", "defensiveRebounding": "drb36",
        "blocking": "blk36", "stealing": "stl36", "drawingFouls": "fta36",
    }
    d = d[d[["mp82", "mp82_offset1", "mp82_offset3", "mp82_offset4"]].ge(500).all(axis=1)]
    d = d[d.same_team & d.low_injury]
    rows = []
    for (arm, band), cohorts in d.groupby(["arm", "age_band"], observed=True):
        if arm == "NBA":
            continue
        for c, metric in mappings.items():
            x = cohorts
            if metric in ACCURACY:
                x = x[x["ear_n_" + metric].ge(200) & x["lat_n_" + metric].ge(200)]
            rating = x["change_g_" + c]
            game = x["change_" + metric]
            n = (rating.notna() & game.notna()).sum()
            if n < 10:
                continue
            rows.append({"arm": arm, "age_band": band, "channel": c, "game": metric, "n": n,
                         "r": rating.corr(game), "game_sd": game.std(), "ability_sd": rating.std(),
                         "positive_when_ability_increases": (game[rating.gt(0)] > 0).mean(),
                         "game_mean_pos_ability": game[rating.gt(0)].mean(),
                         "game_mean_neg_ability": game[rating.lt(0)].mean()})
    put(pd.DataFrame(rows), out, label + "_player_skill_links")


def free_throw_aging(frame, out, label):
    d = frame[frame.played & frame.season.between(1997, 2025) & frame.fta.gt(0)].copy()
    era = era_rates(frame)
    d = d.join(era[["ft_pct"]].rename(columns={"ft_pct": "league_ft_pct"}), on=["arm", "league", "season"])
    fields = ["ft", "fta", "league_ft_pct", "n_teams", "last_team",
              "injury_expected_games", "inseason_damage", "r_ft"]
    x = match_years(d[MATCH + ["age", "ft_pct", "name", "league", "start", "seed", "slug", *fields]],
                    [1, 2, 3, 4], fields)
    hist = d[MATCH + ["ft", "fta"]].assign(season=d.season + 1)
    hist = hist.rename(columns={"ft": "prior_ft", "fta": "prior_fta"})
    x = x.merge(hist, on=MATCH, how="left", validate="one_to_one")
    x["age_band"] = pd.cut(x.age, [17, 22, 25, 28, 31, 34, 37, 50])
    x["early_tries"] = x.fta + x.fta_offset1
    x["late_tries"] = x.fta_offset3 + x.fta_offset4
    x["early"] = (x.ft + x.ft_offset1) / x.early_tries
    x["late"] = (x.ft_offset3 + x.ft_offset4) / x.late_tries
    x["league_trend"] = (x.league_ft_pct_offset3 + x.league_ft_pct_offset4 - x.league_ft_pct - x.league_ft_pct_offset1) / 2
    x["adjusted"] = x.late - x.early - x.league_trend
    x["same_team"] = x[["last_team", "last_team_offset1", "last_team_offset2", "last_team_offset3",
                        "last_team_offset4"]].nunique(axis=1).eq(1)
    x["same_team"] &= x[["n_teams", "n_teams_offset1", "n_teams_offset2", "n_teams_offset3",
                         "n_teams_offset4"]].eq(1).all(axis=1)
    x["recent_nba"] = x.season >= 2011
    injury_cols = ["injury_expected_games"] + [f"injury_expected_games_offset{i}" for i in range(1, 5)]
    damage_cols = ["inseason_damage"] + [f"inseason_damage_offset{i}" for i in range(1, 5)]
    x["no_permanent_damage"] = x[damage_cols].eq(False).all(axis=1)
    x["no_long_injury"] = x[injury_cols].lt(20).all(axis=1) & x.no_permanent_damage
    x["rating_delta"] = (x.r_ft_offset3 + x.r_ft_offset4 - x.r_ft - x.r_ft_offset1) / 2
    x["prior_presence"] = x.prior_fta.ge(100)
    old_bands = pd.cut(x.prior_ft / x.prior_fta.where(x.prior_fta > 0), [0, .68, .77, .84, 1])
    x["prior_ability"] = old_bands
    rows, cells, levels = [], [], []
    for floor in (150, 250, 400):
        z = x[x.early_tries.ge(floor) & x.late_tries.ge(floor)]
        for name, w in [("all", z), ("same_team", z[z.same_team]),
                        ("calendar2011plus", z[z.recent_nba]), ("calendar2011plus_same_team", z[z.recent_nba & z.same_team]),
                        ("no_permanent_damage_vs_nba", z[z.no_permanent_damage | z.arm.eq("NBA")]),
                        ("low_injury_vs_nba", z[z.no_long_injury | z.arm.eq("NBA")]),
                        ("same_team_low_injury_vs_nba", z[z.same_team & (z.no_long_injury | z.arm.eq("NBA"))])]:
            for (arm, a), y in w.groupby(["arm", "age_band"], observed=True):
                if len(y) < 5:
                    continue
                rows.append({"arm": arm, "age_band": str(a), "sample": name, "attempts_each": floor,
                             "n": len(y), "mean_adj": y.adjusted.mean(), "sd_adj": y.adjusted.std(),
                             "at_least_5pp_fall": (y.adjusted <= -.05).mean(),
                             "at_least_5pp_rise": (y.adjusted >= .05).mean(),
                             "early": y.early.mean(), "late": y.late.mean(),
                             "mean_rating_delta": y.rating_delta.mean(), "sd_rating_delta": y.rating_delta.std()})
                if floor == 250 and name in ("all", "no_permanent_damage_vs_nba", "low_injury_vs_nba"):
                    for (start, seed), q in y.groupby(["start", "seed"]):
                        cells.append({"arm": arm, "start": start, "seed": seed, "age_band": str(a),
                                      "sample": name, "n": len(q), "mean_adj": q.adjusted.mean(),
                                      "at_least_5pp_fall": q.adjusted.le(-.05).mean(),
                                      "rating_delta": q.rating_delta.mean()})
                    for tier, k in y[y.prior_presence].groupby("prior_ability", observed=True):
                        levels.append({"arm": arm, "age_band": str(a), "sample": name,
                                       "prior_ft_percent_band": str(tier), "n": len(k),
                                       "mean_adj": k.adjusted.mean(), "at_least_5pp_fall": k.adjusted.le(-.05).mean(),
                                       "rating_delta": k.rating_delta.mean()})
    put(pd.DataFrame(rows), out, label + "_veteran_free_throw_path")
    put(pd.DataFrame(cells), out, label + "_veteran_ft_by_cell")
    put(pd.DataFrame(levels), out, label + "_vet_ft_by_independent_baseline")
    put(x[x.early_tries.ge(250) & x.late_tries.ge(250)][[
        "arm", "identity", "name", "slug", "league", "season", "age", "early", "late",
        "adjusted", "early_tries", "late_tries", "same_team", "no_long_injury", "rating_delta",
    ]], out, label + "_individual_multi_year_free_throw")


def link_large_moves(frame, out):
    primary = frame[(frame.growth) & (frame.clean_growth)].copy()
    mins = primary[(primary.mp82 >= 750) & (primary.prior_mp82 >= 750) &
                   primary.same_team_pair & primary.low_reported_injury].copy()
    mappings = {
        "fg": ("mids100", "fgaMidRange", 100, "shootingMidRange"),
        "dnk": ("rim100", "fgaAtRim", 100, "shootingAtRim"),
        "ft": ("fts100", "fta", 100, "shootingFT"),
        "tp": ("tpar", "fga", 150, "shootingThreePointer"),
        "drb": ("plays36", "fga", 150, "dribbling"),
        "ins": ("post36", "fga", 150, "shootingLowPost"),
    }
    pri = frame.set_index([*KEY, "season"])
    records = []
    for k, (metric, attempts, n, channel) in mappings.items():
        x = mins[mins["d_" + k].abs().ge(8)].set_index([*KEY, "season"])
        if x.empty:
            continue
        prior_idx = pd.MultiIndex.from_arrays([*[x.index.get_level_values(c) for c in KEY],
                                               x.index.get_level_values("season") - 1], names=[*KEY, "season"])
        y = pri.reindex(prior_idx)
        observed = (x[attempts].to_numpy() >= n) & (y[attempts].to_numpy() >= n)
        value = x[metric].to_numpy() - y[metric].to_numpy()
        sub = x.reset_index()[[*KEY, "name", "slug", "season", "age", "age_band", "team_pre",
                               "mp82", "prior_mp82", "d_" + k, "dg_" + channel]].copy()
        sub.columns = [*sub.columns[:-2], "rating_change", "composite_change"]
        sub["skill"] = k
        sub["metric"] = metric
        sub["observed_change"] = value
        sub = sub[observed & np.isfinite(value)]
        sub["rating_up"] = sub.rating_change > 0
        records.append(sub)
    y = pd.concat(records, ignore_index=True)
    put(y, out, "healthy_same_team_large_moves")
    summary = y.groupby(["arm", "age_band", "skill", "metric", "rating_up"], observed=True, as_index=False).agg(
        n=("observed_change", "count"), mean_rating_change=("rating_change", "mean"),
        mean_game_change=("observed_change", "mean"),
        median_game_change=("observed_change", "median"),
        direction_agreement=("observed_change", lambda a: (a > 0).mean()),
        avg_composite_change=("composite_change", "mean"),
    )
    put(summary, out, "healthy_large_move_game_links")


def consecutive_reversals(frame, out):
    columns = ["mp82", "n_teams", "fgaMidRange"]
    eligible = frame[frame.growth & frame.age.between(24, 27) & frame.low_reported_injury & frame.same_team_pair]
    history = frame.set_index([*KEY, "season"])
    rows = []
    for season, moves in eligible.groupby("season"):
        moves = moves.set_index(KEY)
        previous = history.xs(season - 1, level="season").reindex(moves.index)
        if season + 1 not in history.index.levels[-1]:
            continue
        next_year = history.xs(season + 1, level="season").reindex(moves.index)
        qualify = next_year[["low_reported_injury", "same_team_pair", "pre_equals_prior"]].eq(True).all(axis=1)
        for year in (previous, moves, next_year):
            qualify &= year.n_teams.eq(1) & year.mp82.ge(750)
        for skill in CREATION:
            passing = qualify.copy()
            if skill == "fg":
                for year in (previous, moves, next_year):
                    passing &= year.fgaMidRange.ge(100)
            selected = moves.loc[passing]
            d = selected["d_" + skill]
            after = next_year.loc[passing, "d_" + skill]
            reversal = d.abs().ge(8) & after.abs().ge(8) & d.mul(after).lt(0)
            rows.append(selected[["name", "slug", "age", *columns]].assign(
                season=season, skill=skill, rating_change=d, next_rating_change=after, reversal=reversal,
            ).reset_index())
    three_seasons = pd.concat(rows, ignore_index=True)
    put(three_seasons[three_seasons.reversal], out, "healthy_same_team_reversals")
    counts = three_seasons.groupby(["arm", "skill"], as_index=False).agg(
        n=("reversal", "size"), reversals=("reversal", "sum"), share=("reversal", "mean"),
    )
    put(counts, out, "healthy_same_team_reversal_counts")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=TABLES)
    parser.add_argument("--git", type=Path, default=REPO)
    args = parser.parse_args()
    spec = load_weights(args.git)
    sim = identities(pd.read_parquet(args.out / "native_screened_years.parquet"), True)
    real = identities(pd.read_parquet(args.out / "nba_player_years.parquet"), False)
    for column in ("league", "start", "seed"):
        require(column in sim and column in real, column)
    observed = pd.concat([sim, real[real.season >= 2011]], ignore_index=True)
    blocks = evaluate_blocks(observed, args.out, "native")
    channel_summary(blocks, args.out, "native")
    link_large_moves(sim, args.out)
    consecutive_reversals(sim, args.out)
    archived = identities(attach_context(pd.read_parquet(args.out / "historical_player_years.parquet"), spec), True)
    older_blocks = evaluate_blocks(archived, args.out, "historical")
    channel_summary(older_blocks, args.out, "historical")
    free_throw_aging(pd.concat([sim, real], ignore_index=True), args.out, "native")
    free_throw_aging(archived, args.out, "historical")
    print("Compared personal four-year performance paths, veteran FT retention and event responses.")


if __name__ == "__main__":
    main()
