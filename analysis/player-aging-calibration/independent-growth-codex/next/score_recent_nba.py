"""Compare the reserved 2025–26 NBA season and 2021 draft class with native runs."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

import pandas as pd

from diagnose_careers import CELL, age_group, career_exit, write_table
from rookie_opportunity import PICKS, age_bands

HERE = Path(__file__).resolve().parent
STATS = {
    "minutes": "min", "field_goals_attempted": "fga", "three_point_field_goals_attempted": "tpa",
    "free_throws_attempted": "fta", "points": "pts", "assists": "ast", "turnovers": "tov",
}
POSITIONS = {
    "G": "guard", "PG": "guard", "SG": "guard", "G-F": "wing", "F-G": "wing",
    "F": "wing", "PF": "big", "SF": "wing", "F-C": "big", "C-F": "big", "C": "big",
}


def nba_panel(cache):
    receipts = json.loads((HERE / "evidence/nba_2026_sources.json").read_text())
    for record in receipts:
        assert sha256((cache / record["file"]).read_bytes()).hexdigest() == record["sha256"], record["file"]
    bios, season_totals = [], []
    for season in range(2022, 2027):
        bio = pd.read_parquet(cache / f"player_core_{season}.parquet",
                              columns=["athlete_id", "date_of_birth", "position_abbreviation"])
        bios.append(bio)
        data = pd.read_parquet(cache / f"player_box_{season}.parquet", columns=[
            "athlete_id", "season", "game_id", "team_id", "season_type", "did_not_play", *STATS,
        ])
        data = data[data.season_type.eq(2)]
        clubs = data.groupby("team_id").game_id.nunique()
        data = data[data.team_id.isin(clubs[clubs.ge(82)].index)]
        if season >= 2024:
            schedule = pd.read_parquet(cache / f"nba_schedule_{season}.parquet", columns=["game_id", "notes_headline"])
            cups = schedule[schedule.notes_headline.isin(["NBA Cup Championship", "NBA In-Season Tournament Championship"])]
            assert cups.game_id.nunique() == 1
            data = data[~data.game_id.isin(cups.game_id)]
        team_games = data.groupby("team_id").game_id.nunique()
        assert len(team_games) == 30 and team_games.eq(82).all() and data.game_id.nunique() == 1230
        assert data.season.eq(season).all() and not data.duplicated(["athlete_id", "game_id"]).any()
        played = data[~data.did_not_play & data.minutes.notna()]
        minutes = played.groupby("game_id").minutes.sum()
        expected = 480 + 50 * ((minutes - 480) / 50).round().clip(lower=0)
        discrepancy = minutes.sub(expected).abs()
        assert len(minutes) == 1230 and discrepancy.le(22).all() and discrepancy.gt(8).sum() <= 10, season
        season_totals.append(played.groupby("athlete_id", as_index=False)[list(STATS)].sum().assign(season=season))
    players = pd.concat(bios, ignore_index=True)
    players["born"] = pd.to_datetime(players.date_of_birth, format="mixed", errors="coerce", utc=True).dt.year
    assert players.groupby("athlete_id").born.nunique().le(1).all()
    players["pos_group"] = players.position_abbreviation.map(POSITIONS)
    players = players.sort_values("born", na_position="first").drop_duplicates("athlete_id", keep="last")
    x = pd.concat(season_totals, ignore_index=True).merge(
        players[["athlete_id", "born", "pos_group"]], on="athlete_id", how="left", validate="many_to_one",
    ).rename(columns={**STATS, "athlete_id": "pid"})
    assert x.loc[x["min"].ge(400), "born"].notna().all()
    return x.assign(age=x.season - x.born, mp82=x["min"]), players.rename(columns={"athlete_id": "pid"})


def compare_draft(draft, nba, players, native_drafts):
    assert set(draft.overall_pick) == set(range(1, 61)) and draft.athlete_id.nunique() == 60
    facts = draft.loc[draft["round"].eq(1), ["athlete_id", "overall_pick"]].rename(
        columns={"athlete_id": "pid", "overall_pick": "pick"})
    assert set(facts.pick) == set(range(1, 31))
    cohort = facts[["pid", "pick"]].merge(players[["pid", "born"]], on="pid", how="left", validate="one_to_one")
    by_year = nba[nba.pid.isin(cohort.pid)].pivot(index="pid", columns="season", values="min")
    career = cohort.join(by_year, on="pid", validate="one_to_one")
    panel = career[list(range(2022, 2027))].fillna(0)
    actual = career.assign(age=2021 - career.born, first_min=panel[2022],
                           max_min=panel.max(axis=1), total_min=panel.sum(axis=1))
    native = native_drafts[native_drafts.draft_year.eq(2021) & native_drafts["round"].eq(1)].copy()
    native["age"] = 2021 - native.born
    fields = ["pick", "age", "first_min", "max_min", "total_min"]
    panels = [native[[*CELL, *fields]]]
    for start, seed in native[["start", "seed"]].drop_duplicates().itertuples(index=False, name=None):
        panels.append(actual[fields].assign(arm="NBA", start=start, seed=seed))
    z = pd.concat(panels, ignore_index=True)
    z["draft_age_group"] = age_bands(z.age)
    z["pick_band"] = pd.cut(z.pick, [0, 10, 20, 30], labels=PICKS)
    z["first_rotation"] = z.first_min.ge(750)
    z["never_rotated"] = z.max_min.lt(750)
    z["five_year_volume"] = z.total_min.ge(4000)
    return z


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--native", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    nba, players = nba_panel(args.source)
    native = pd.read_parquet(args.native / "native_ratings_and_stats.parquet")
    mature = native[native.start.eq(2018)]
    assert mature[mature.season_complete].season.max() >= 2026
    draft = pd.read_parquet(args.source / "draft_2021.parquet")
    arms = pd.read_csv(args.native / "draft_player_paths.csv")
    comparison = compare_draft(draft, nba, players, arms[arms.start.eq(2018)])
    args.out.mkdir(parents=True, exist_ok=True)
    write_table(comparison, args.out / "draft_2021_player_outcomes.csv")
    rows = comparison.groupby([*CELL, "draft_age_group", "pick_band"], as_index=False, observed=True).agg(
        n=("pick", "size"), rookie_minutes=("first_min", "median"), first_rotation=("first_rotation", "mean"),
        never_rotated=("never_rotated", "mean"), five_year_volume=("five_year_volume", "mean"),
    )
    write_table(rows, args.out / "draft_2021_age_and_pick.csv")
    write_table(career_exit(mature, nba, [2023]), args.out / "career_exit_2023_26.csv")
    minutes = nba[nba.season.eq(2026)].assign(age_band=lambda x: age_group(x.age).astype("string").fillna("unknown"))
    population = minutes.groupby("age_band", as_index=False)["min"].agg("sum")
    population["share_minutes"] = population["min"] / population["min"].sum()
    write_table(population, args.out / "rotation_age_2026.csv")
    print(f"Verified 6,150 NBA regular-season games and 60 official slots from the 2021 draft.")


if __name__ == "__main__":
    main()
