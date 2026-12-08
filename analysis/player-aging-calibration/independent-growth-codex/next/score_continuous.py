"""Verify and score the isolated continuous-growth trial against matched controls."""
import argparse
import json
from pathlib import Path
import sys

import pandas as pd

from diagnose_careers import career_exit, forecast_readback, game_covariance, native_exit_routes, nba_seasons
from rookie_opportunity import draft_opportunity
from team_competition import annual_competition, native_standings, player_competition

HERE = Path(__file__).resolve().parent
STUDY = HERE.parent
sys.path.insert(0, str(STUDY))
import score_native as legacy
from cloud.install_adaptive import ATTRIBUTION, generated as adaptive_files
from cloud.install_continuous import generated as continuous_files

STUDY_PATH = Path("analysis/player-aging-calibration/independent-growth-codex")
V5_COMMIT = "d3b35adddaf0279a42b79b5cd4e59331bb1a1af4"
CONTINUOUS_COMMIT = "9fc07d2c73c46c303c13c60afe7b2980a4576079"
V5_DIR = STUDY / "native/run_47946996674"
OLD_DIR = STUDY.parent / "results/pd9u_independent/native/run_47738518202"


def verify_candidate(folder, repo, commit, arm):
    source, tree, *checksums = (folder / "source.txt").read_text().splitlines()
    adaptive = arm == "ADAPTIVE"
    freeze_name = "ADAPTIVE_NATIVE_FREEZE.json" if adaptive else "NATIVE_FREEZE.json"
    frozen = json.loads(legacy.git(repo, "show", f"{commit}:{STUDY_PATH}/next/{freeze_name}"))
    assert source == commit and tree == frozen["engine_src_tree"]
    assert legacy.git(repo, "rev-parse", f"{commit}:src").decode().strip() == tree
    receipts = legacy.hash_lines(checksums)
    expected_files = {
        "src/worker/core/player/independentGrowth.ts":
            STUDY_PATH / "next" / ("adaptiveGrowth.ts" if adaptive else "continuousGrowth.ts"),
        "src/worker/core/player/developSeason.basketball.ts": Path("src/worker/core/player/developSeason.basketball.ts"),
        str(STUDY_PATH / "cloud/expected_openings.json"): STUDY_PATH / "cloud/expected_openings.json",
    }
    if adaptive:
        expected_files["src/worker/core/player/continuousGrowth.ts"] = STUDY_PATH / "next/continuousGrowth.ts"
        generated = adaptive_files(repo)
        generated.pop(ATTRIBUTION)
    else:
        expected_files["src/worker/core/player/independentGrowthAdapter.ts"] = STUDY_PATH / "next/cloud/continuousAdapter.ts.in"
        generated = continuous_files(repo)
    for target, name in expected_files.items():
        file_hash = legacy.sha(legacy.git(repo, "show", f"{commit}:{name}"))
        assert receipts[target] == file_hash, (folder, target)
        if str(name) in frozen["sha256"]:
            assert frozen["sha256"][str(name)] == file_hash, name
    for name, body in generated.items():
        assert receipts[str(name)] == legacy.sha(body.encode()), (folder, name)
    assert set(receipts) == set(expected_files) | set(map(str, generated)), folder
    return tree


def read_cell(root, key, repo, commit, baseline_git, v5_dir, v5_commit, arm, continuous_dir):
    start, seed = key
    folder = root / f"shared__{arm}__{start}__{seed}"
    candidate, run = legacy.audited_payload(folder)
    assert (candidate["arm"], candidate["start"], candidate["seed"]) == (arm, start, seed)
    tree = verify_candidate(folder, repo, commit, arm)
    v5_folder = v5_dir / f"shared__CODEX_V5__{start}__{seed}"
    assert legacy.candidate_sources(v5_folder, repo, v5_commit, "CODEX_V5") == tree
    v5, v5_run = legacy.audited_payload(v5_folder)
    controls = [(v5, v5_run)]
    if continuous_dir:
        continuous = continuous_dir / f"shared__CONTINUOUS__{start}__{seed}"
        assert verify_candidate(continuous, repo, CONTINUOUS_COMMIT, "CONTINUOUS") == tree
        controls.append(legacy.audited_payload(continuous))
    for name in ["OLD", "PD9U"]:
        base = OLD_DIR / f"shared__{name}__{start}__{seed}"
        source, sha, *checksums = (base / "source.txt").read_text().splitlines()
        assert sha == tree and source == legacy.PREVIOUS_COMMIT, base
        assert legacy.hash_lines(checksums) == legacy.expected_source(baseline_git, name, source)
        controls.append(legacy.audited_payload(base))
    for control, _ in controls:
        assert (control["start"], control["seed"]) == key
        for attribute in legacy.ALIGN:
            assert candidate[attribute] == control[attribute], (key, control["arm"], attribute)
        assert candidate["draftClasses"][0] == control["draftClasses"][0], (key, control["arm"], "draft")
    return [(candidate, run), *controls]


def summarize(frame, population, teams, sample, out, arm):
    legacy.skill_steps(frame[frame.growth], out)
    legacy.annual_creation_boundary(frame, out, "native")
    legacy.personal_screen(frame, out)
    legacy.draft_outcomes(frame, population, out, sample)
    draft_opportunity(frame, sample, out, arm)
    legacy.first_round_depth(frame, out)
    legacy.rotation_age(frame, out)
    legacy.incumbent_paths(frame, out)
    nba = legacy.nba_panel(legacy.DATA)
    legacy.nba_rotation_age(nba, out)
    legacy.game_outputs(frame, nba, out, sample)
    competition_nba = nba_seasons(sample)
    legacy.write_table(career_exit(frame, competition_nba), out / "career_exit.csv")
    legacy.write_table(native_exit_routes(frame, competition_nba.season.max()), out / "native_exit_routes.csv")
    legacy.write_table(forecast_readback(frame), out / "pot_by_recent_development.csv")
    legacy.write_table(game_covariance(out / sample / "multiyear_game_paths.parquet"), out / "same_team_skill_covariance.csv")
    history = pd.read_csv(HERE / "evidence/nba_standings.csv")
    raw_teams, competition = annual_competition(teams, history)
    legacy.write_table(raw_teams, out / "team_seasons.csv")
    legacy.write_table(competition, out / "league_competition.csv")
    legacy.write_table(player_competition(frame), out / "player_competition.csv")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--native", required=True, type=Path)
    cli.add_argument("--git", required=True, type=Path)
    cli.add_argument("--baseline-git", required=True, type=Path)
    cli.add_argument("--commit", required=True)
    cli.add_argument("--arm", choices=["CONTINUOUS", "ADAPTIVE"], default="CONTINUOUS")
    cli.add_argument("--continuous", type=Path)
    cli.add_argument("--cells", nargs="+", required=True)
    cli.add_argument("--sample", choices=["development", "validation"], default="development")
    cli.add_argument("--v5", type=Path, default=V5_DIR)
    cli.add_argument("--v5-commit", default=V5_COMMIT)
    cli.add_argument("--out", required=True, type=Path)
    args = cli.parse_args()
    keys = [tuple(map(int, cell.split("/"))) for cell in args.cells]
    assert len(set(keys)) == len(keys)
    assert args.continuous is None or args.arm == "ADAPTIVE"
    args.out.mkdir(parents=True, exist_ok=True)
    rows, people, receipts, teams = [], [], [], []
    for key in keys:
        for data, run in read_cell(args.native, key, args.git, args.commit, args.baseline_git, args.v5,
                                   args.v5_commit, args.arm, args.continuous):
            seasons, population, direct = legacy.reconstruct(data)
            rows.extend(seasons)
            people.extend(population)
            teams.append(native_standings(data))
            receipts.append(dict(start=data["start"], seed=data["seed"], arm=data["arm"], artifact_run=run,
                                 direct_events=direct, timeline_rows=len(seasons)))
    frame = legacy.attach_context(legacy.rates_and_positions(rows), legacy.load_weights(args.git))
    assert not frame.duplicated([*legacy.KEY, "season"]).any()
    frame.to_parquet(args.out / "native_ratings_and_stats.parquet", index=False)
    legacy.write_table(pd.DataFrame(receipts), args.out / "verified_cells.csv")
    summarize(frame, pd.DataFrame(people), pd.concat(teams, ignore_index=True), args.sample, args.out, args.arm)
    print(f"Verified {len(receipts)} full league files and {len(frame):,} player-season rows")


if __name__ == "__main__":
    main()
