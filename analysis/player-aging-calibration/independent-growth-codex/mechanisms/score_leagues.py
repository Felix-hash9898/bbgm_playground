"""Verify and score candidate league files against the frozen C4 controls."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

import pandas as pd

from audit_native import STUDY, table
from install_candidate import ARMS, FIXTURE, STUDY_PATH, TREE, generated

sys.path.insert(0, str(STUDY))
sys.path.insert(0, str(STUDY / "next"))
import score_native as legacy
from diagnose_careers import (
    career_exit, forecast_readback, game_covariance, matched_veteran_survival, native_exit_routes,
    performance_tails, veteran_role_paths,
)
from nba_evidence import DATA, nba_panel
from rookie_opportunity import draft_opportunity
from score_continuous import ENTRY_COMMIT, verify_candidate
from team_competition import annual_competition, native_standings, player_competition, player_production_spread

EXPECTED_OPENINGS = STUDY_PATH / "cloud/expected_openings.json"
ENGINE = Path("src/worker/core/player")


def verify_branch(folder, checkout, commit, arm):
    revision, src, *checksums = (folder / "source.txt").read_text().splitlines()
    assert revision == commit and src == TREE
    assert legacy.git(checkout, "rev-parse", f"{commit}:src").decode().strip() == TREE
    files = generated(checkout, arm)
    for file in [EXPECTED_OPENINGS, ENGINE / "developSeason.basketball.ts"]:
        files[file] = legacy.git(checkout, "show", f"{commit}:{file}").decode()
    assert FIXTURE in files
    assert legacy.hash_lines(checksums) == {str(f): legacy.sha(s.encode()) for f, s in files.items()}


def collect(native, control, checkout, commit, c4_commit, cells, arms, out):
    out.mkdir(parents=True, exist_ok=True)
    rows, people, teams, receipts = [], [], [], []
    for start, seed in cells:
        reference = None
        for arm in ["ENTRY", *arms]:
            root = control if arm == "ENTRY" else native
            folder = root / f"shared__{arm}__{start}__{seed}"
            payload, run = legacy.audited_payload(folder)
            assert (payload["arm"], payload["start"], payload["seed"]) == (arm, start, seed)
            if arm == "ENTRY":
                verify_candidate(folder, checkout, c4_commit, "ENTRY")
                reference = {m: payload[m] for m in legacy.ALIGN} | {"draft": payload["draftClasses"][0]}
            else:
                verify_branch(folder, checkout, commit, arm)
                assert {m: payload[m] for m in legacy.ALIGN} | {"draft": payload["draftClasses"][0]} == reference
            timelines, population, n = legacy.reconstruct(payload)
            rows.extend(timelines)
            people.extend(population)
            teams.append(native_standings(payload))
            receipts.append(dict(arm=arm, start=start, seed=seed, run=run, source=(c4_commit if arm == "ENTRY" else commit),
                                 player_seasons=len(timelines), direct_events=n))
    frame = legacy.attach_context(legacy.rates_and_positions(rows), legacy.load_weights(checkout))
    assert not frame.duplicated([*legacy.KEY, "season"]).any()
    frame.to_parquet(out / "native_ratings_and_stats.parquet", index=False)
    table(pd.DataFrame(receipts), out, "verified_cells")
    legacy.skill_steps(frame[frame.growth], out)
    nba = nba_panel(DATA)
    for sample in ["development", "validation"]:
        folder = out / sample
        folder.mkdir(exist_ok=True)
        legacy.draft_outcomes(frame, pd.DataFrame(people), folder, sample)
        legacy.game_outputs(frame, nba, out, sample)
        draft_opportunity(frame, sample, folder, "ENTRY")
        games = folder / "multiyear_game_paths.parquet"
        table(game_covariance(games), folder, "same_team_skill_covariance")
        table(performance_tails(games), folder, "performance_tails")
    for arm in arms:
        table(matched_veteran_survival(frame, arm, nba.season.max()), out, "matched_veteran_" + arm)
    table(veteran_role_paths(frame, nba.season.max()), out, "veteran_role_paths")
    table(career_exit(frame, nba.rename(columns={"slug": "pid"})), out, "career_exit")
    table(native_exit_routes(frame, nba.season.max()), out, "native_exit_routes")
    table(forecast_readback(frame), out, "potential_forecast")
    history = pd.read_csv(STUDY / "next/evidence/nba_standings.csv")
    team_rows, competition = annual_competition(pd.concat(teams, ignore_index=True), history)
    table(team_rows, out, "team_seasons")
    table(competition, out, "league_competition")
    table(player_competition(frame), out, "player_competition")
    table(player_production_spread(frame, nba), out, "player_production_spread")
    print(f"Verified {len(receipts)} league files with {len(frame):,} player-season rows")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--git", type=Path, required=True)
    parser.add_argument("--native", type=Path, required=True)
    parser.add_argument("--control", type=Path, required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--c4-commit", default=ENTRY_COMMIT)
    parser.add_argument("--cells", nargs="+", required=True)
    parser.add_argument("--arms", nargs="+", choices=[a for a in ARMS if a != "ENTRY"], required=True)
    parser.add_argument("--out", type=Path, required=True)
    a = parser.parse_args()
    collect(a.native, a.control, a.git, a.commit, a.c4_commit,
            [tuple(map(int, key.split("/"))) for key in a.cells], a.arms, a.out)


if __name__ == "__main__":
    main()
