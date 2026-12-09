"""Compare complete native league seasons with public historical standings."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
SOURCE = "https://github.com/sportsdataverse/sportsdataverse-data/releases/download/espn_nba_standings"


def import_standings(cache, out):
    rows, inputs = [], []
    for path in sorted(cache.glob("standings_*.csv")):
        season = int(path.stem.split("_")[1])
        raw = pd.read_csv(path, usecols=["season", "team_id", "team_abbreviation", "group_name", "stat_name", "value"])
        assert raw.season.eq(season).all()
        labels = ["season", "team_id", "team_abbreviation", "group_name"]
        values = raw[raw.stat_name.isin(["wins", "losses", "avgPointsFor", "avgPointsAgainst", "playoffSeed"])]
        result = values.pivot(index=labels, columns="stat_name", values="value").reset_index()
        assert len(result) == 30 and result.team_id.nunique() == 30
        assert result[["wins", "losses"]].notna().all().all() and result.wins.sum() == result.losses.sum()
        result = result.rename(columns={"team_id": "team", "team_abbreviation": "abbrev", "group_name": "conference"})
        for column in ["wins", "losses", "team"]:
            result[column] = result[column].astype(int)
        rows.append(result)
        inputs.append({"season": season, "url": f"{SOURCE}/{path.name}", "sha256": sha256(path.read_bytes()).hexdigest()})
    assert rows and len({r["season"] for r in inputs}) == len(inputs)
    out.mkdir(parents=True, exist_ok=True)
    pd.concat(rows, ignore_index=True).to_csv(out / "nba_standings.csv", index=False)
    (out / "nba_standings_sources.json").write_text(json.dumps(inputs, indent=2) + "\n")


def native_standings(payload):
    start, size = payload["start"], payload["years"]
    teams = pd.DataFrame(payload["teamSeasons"])
    teams = teams[teams.season.between(start, start + size - 1) & teams.won.add(teams.lost).gt(0)].copy()
    assert teams.groupby("season").tid.nunique().eq(30).all() and teams.season.nunique() == size
    return teams.rename(columns={"tid": "team", "cid": "conference", "won": "wins", "lost": "losses"})[
        ["season", "team", "conference", "wins", "losses", "playoffRoundsWon", "ovrStart", "ovrEnd", "avgAge"]
    ].assign(arm=payload["arm"], start=payload["start"], seed=payload["seed"])


def annual_competition(native, real):
    panels = []
    for keys, league in native.groupby(["arm", "start", "seed"]):
        arm, start, seed = keys
        overlap = real[real.season.between(league.season.min(), league.season.max())].copy()
        assert overlap.season.nunique() >= 4
        panels.append(league.assign(scope="all native years"))
        panels.append(league[league.season.isin(overlap.season)].assign(scope="shared years"))
        if arm == native.arm.iloc[0]:
            panels.append(overlap.assign(arm="NBA", start=start, seed=seed, scope="shared years"))

    annual = []
    team_seasons = pd.concat(panels, ignore_index=True)
    for keys, group in team_seasons.groupby(["arm", "start", "seed", "scope"]):
        arm, start, seed, scope = keys
        x = group.copy()
        x["win_pct"] = x.wins.div(x.wins + x.losses)
        x = x.sort_values(["season", "win_pct", "team"], ascending=[True, False, True])
        x["top_five"] = x.groupby("season").cumcount().lt(5)
        x["top_eight_conference"] = x.groupby(["season", "conference"]).cumcount().lt(8)
        x["high_wins"] = x.win_pct.ge(.70)
        x["low_wins"] = x.win_pct.le(.30)
        x["actual_playoff"] = x.playoffRoundsWon.ge(0).where(x.playoffRoundsWon.notna())
        overall = x.groupby("season", as_index=False).agg(
            spread=("win_pct", "std"), high=("high_wins", "sum"), low=("low_wins", "sum"),
            max_wins_pct=("win_pct", "max"), bottom=("win_pct", "min"),
            native_playoff_teams=("actual_playoff", lambda v: v.sum(min_count=1)),
            ovr_spread=("ovrStart", "std"),
        )
        if arm != "NBA":
            overall["r_preseason_ovr_to_wins"] = overall.season.map(
                x.groupby("season").apply(lambda g: g.ovrStart.corr(g.win_pct), include_groups=False))
        lookup = x.set_index(["team", "season"])
        for horizon in (1, 3):
            future = x.assign(season=x.season - horizon).set_index(["team", "season"])
            linked = lookup[["win_pct", "top_five", "top_eight_conference"]].join(
                future[["win_pct", "top_five", "top_eight_conference"]], lsuffix="_before", rsuffix="_after",
            ).dropna().reset_index()
            s = linked.groupby("season")
            overall[f"r_win_pct_{horizon}"] = overall.season.map(s.apply(
                lambda g: g.win_pct_before.corr(g.win_pct_after), include_groups=False))
            for name in ("top_five", "top_eight_conference"):
                retention = linked[linked[f"{name}_before"].eq(True)].groupby("season")[f"{name}_after"].mean()
                overall[f"{name}_retained_{horizon}"] = overall.season.map(retention)
            rebuilding = linked[linked.win_pct_before.le(.30)].assign(
                winning=lambda g: g.win_pct_after.ge(.50), still_low=lambda g: g.win_pct_after.le(.30),
            ).groupby("season")
            overall[f"bottom_n_{horizon}"] = overall.season.map(rebuilding.winning.size())
            overall[f"bottom_to_winning_{horizon}"] = overall.season.map(rebuilding.winning.mean())
            overall[f"bottom_stays_bottom_{horizon}"] = overall.season.map(rebuilding.still_low.mean())
        regimes = {}
        for year in sorted(x.season.unique()):
            window = x[x.season.between(year - 4, year)]
            if window.season.nunique() == 5:
                regimes[year] = window[window.top_five].team.nunique()
        overall["top_five_teams_over_5yr"] = overall.season.map(regimes)
        annual.append(overall.assign(arm=arm, start=start, seed=seed, scope=scope))
    return team_seasons, pd.concat(annual, ignore_index=True)


def player_competition(frame):
    in_league = frame[frame.season_complete & frame.active_pre.eq("team") & frame.ovr.notna()].copy()
    in_league["age_cohort"] = pd.cut(in_league.age, [0, 23, 26, 29, 32, 35, 60])
    in_league["has_rotation"] = in_league.mp82.ge(750)
    results = in_league.groupby(["arm", "start", "seed", "season", "age_cohort"], as_index=False,
                                observed=True).agg(
        active_players=("pid", "size"), ovr=("ovr", "median"), ovr_90=("ovr", lambda x: x.quantile(.9)),
        rotation_players=("has_rotation", "sum"), minutes=("mp82", "sum"),
    )
    overall = results.groupby(["arm", "start", "seed", "season"]).minutes.transform("sum")
    return results.assign(minutes_share=results.minutes.div(overall))


def player_production_spread(frame, nba):
    """Compare the top and middle of game production over shared later seasons."""
    stats = ["min", "pts", "fga", "fta", "tov"]
    grouped = []
    for (start, seed), league in frame.groupby(["start", "seed"]):
        played = league[league.season_complete & league.regular_record & league.mp82.ge(750)]
        last = min(played.season.max(), nba.season.max())
        actual = nba[nba.season.between(start + 4, last) & nba.mp82.ge(750)]
        simulated = played[played.season.between(start + 4, last)]
        columns = ["arm", "season", *stats]
        x = pd.concat([simulated[columns], actual.assign(arm="NBA")[columns]], ignore_index=True)
        attempts = x.fga + .44 * x.fta
        x["points36"] = 36 * x.pts / x["min"]
        x["plays36"] = 36 * (attempts + x.tov) / x["min"]
        x["points_per_attempt"] = x.pts.div(attempts.where(attempts.gt(0)))
        for measure in ("points36", "plays36", "points_per_attempt"):
            quantiles = x.groupby(["arm", "season"])[measure].quantile([.10, .50, .90, .97]).unstack()
            summarized = quantiles.rename(columns={.10: "p10", .50: "median", .90: "p90", .97: "p97"}).reset_index()
            summarized["p97_minus_median"] = summarized.p97 - summarized["median"]
            summarized["p90_minus_p10"] = summarized.p90 - summarized.p10
            grouped.append(summarized.assign(start=start, seed=seed, measure=measure))
    return pd.concat(grouped, ignore_index=True)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("cache", type=Path)
    cli.add_argument("--out", type=Path, default=HERE / "evidence")
    args = cli.parse_args()
    import_standings(args.cache, args.out)


if __name__ == "__main__":
    main()
