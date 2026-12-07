"""Score matched native runs on the independent Growth research outcomes."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd

from nba_evidence import HERE, DATA, age_group, describe_windows, joints, nba_panel, observed_windows, total, write_table
from cloud.install_overlay import manifest_name, overlays

AUDIT = HERE.parent / "results/pd9u_independent"
sys.path.insert(0, str(AUDIT / "player_paths"))
from build_paths import ABILITY, KEY, reconstruct, rates_and_positions
from screen_paths import annual_creation_boundary, attach_context, clean_windows, load_weights, skill_steps
from validate import expected_source, git, hash_lines, read_payload, require, sha

STUDY = "analysis/player-aging-calibration/independent-growth-codex"
PREVIOUS_COMMIT = "2ccd58547d5e2172319d7b066ef379008c0a83f0"
BASELINE_ARMS = ["OLD", "PD9U"]
ALIGN = ["opening", "openingMarket", "openingAbility"]
TECH = ["ins", "dnk", "fg", "drb", "ft", "tp", "oiq", "diq", "pss", "reb"]


def audited_payload(folder):
    run, arm, start, seed, years, setting = (folder / "cell.txt").read_text().split()
    start, seed, years = int(start), int(seed), int(years)
    raw = f"full__{start}__{arm}__{seed}.json.gz"
    received = hash_lines((folder / "sha256.txt").read_text().splitlines())
    require(raw in received and "selftest.json" in received, f"Payload or self-test missing at {folder}")
    for filename, digest in received.items():
        require(Path(filename).name == filename, f"Invalid checksum path at {folder}")
        require(sha((folder / filename).read_bytes()) == digest, f"Artifact checksum at {folder}: {filename}")
    payload = read_payload(folder / raw)
    require((payload["start"], payload["seed"], payload["arm"], payload["years"]) == (start, seed, arm, years),
            f"Mismatched export at {folder}")
    require(payload["selfTest"]["ok"] and setting == "shared" and years == 10, f"Invalid native completion at {folder}")
    lines = [json.loads(line) for line in (folder / "heartbeat.jsonl").read_text().splitlines()]
    require(not any(line["event"] == "failed" for line in lines), f"Failure heartbeat at {folder}")
    require([line["season"] for line in lines if line["event"] == "completed"] == list(range(start + 1, start + 11)),
            f"Missing complete native seasons at {folder}")
    return payload, run


def candidate_sources(folder, repo, commit, arm):
    source, tree, *checksums = (folder / "source.txt").read_text().splitlines()
    freeze = json.loads(git(repo, "show", f"{commit}:{STUDY}/{manifest_name(arm)}"))
    require(source == commit and tree == freeze["engine_src_tree"], f"Candidate commit/tree mismatch at {folder}")
    values = hash_lines(checksums)
    runner = STUDY + "/cloud/nativeGrowth.test.ts"
    adapter = STUDY + "/cloud/" + freeze.get("adapter_file", "independentGrowthAdapter.ts")
    stored = git(repo, "ls-tree", "--name-only", f"{commit}:{STUDY}/cloud").decode().splitlines()
    files = {f"{STUDY}/cloud/{name}" for name in stored}
    stored_runner = next(name for name in (runner + ".in", STUDY + "/cloud/nativeGrowth.fixture.ts", runner)
                         if name in files)
    names = {
        "src/worker/core/player/developSeason.basketball.ts": "src/worker/core/player/developSeason.basketball.ts",
        "src/worker/core/player/independentGrowthAdapter.ts": adapter + ".in" if adapter + ".in" in files else adapter,
        "src/worker/core/player/independentGrowth.ts": STUDY + "/" + freeze.get("model_file", "independentGrowth.ts"),
        runner: stored_runner,
        STUDY + "/cloud/expected_openings.json": STUDY + "/cloud/expected_openings.json",
    }
    for compiled, stored in names.items():
        require(values[compiled] == sha(git(repo, "show", f"{commit}:{stored}")),
                f"Candidate receipt has incorrect {compiled}")
    model = "src/worker/core/player/independentGrowth.ts"
    require(values[model] == freeze["sha256"][names[model]], "Unexpected frozen model revision")
    for compiled, text in overlays(repo, arm).items():
        require(values[str(compiled)] == sha(text.encode()), f"Unexpected native hook in {compiled}")
    return tree


def matched_cells(native, repo, commit, previous, model_arm, starts):
    baseline_root = AUDIT / "native/run_47738518202"
    cells = sorted(native.glob(f"shared__{model_arm}__*/source.txt"))
    if starts:
        cells = [path for path in cells if int(path.parent.name.split("__")[2]) in starts]
        found = {int(path.parent.name.split("__")[2]) for path in cells}
        require(found == set(starts), f"Missing requested native opening years: {sorted(set(starts) - found)}")
    require(cells, f"No completed {model_arm} artifacts in {native}")
    for path in cells:
        candidate, run = audited_payload(path.parent)
        tree = candidate_sources(path.parent, repo, commit, model_arm)
        start, seed = candidate["start"], candidate["seed"]
        require(path.parent.name == f"shared__{model_arm}__{start}__{seed}", f"Mismatched native receipt at {path.parent}")
        group = [candidate]
        for arm in BASELINE_ARMS:
            b = baseline_root / f"shared__{arm}__{start}__{seed}"
            source, src, *checksums = (b / "source.txt").read_text().splitlines()
            require(source == PREVIOUS_COMMIT and src == tree, f"Baseline engine mismatch at {b}")
            require(hash_lines(checksums) == expected_source(previous, arm, source), f"Baseline code mismatch at {b}")
            p, _ = audited_payload(b)
            for name in ALIGN:
                require(candidate[name] == p[name], f"Mismatched {name} at {start}/{seed}/{arm}")
            require(candidate["draftClasses"][0] == p["draftClasses"][0], f"Opening draft class at {b}")
            group.append(p)
        yield group, run


def draft_outcomes(timelines, players, out, sample):
    selected = players[players["round"].isin([1, 2]) & players.pick.gt(0) &
                       players.draft_year.ge(players.start) & players.draft_year.le(players.start + 4)].copy()
    z = timelines[timelines.season_complete & timelines.season.gt(timelines.draft_year) &
                  timelines.season.le(timelines.draft_year + 5)]
    gain = z.groupby(KEY).agg(max_min=("mp82", "max"), total_min=("mp82", "sum"), games=("gp", "sum"))
    first = z[z.season.eq(z.draft_year + 1)].set_index(KEY).mp82.rename("first_min")
    x = selected.set_index(KEY).join([gain, first]).reset_index()
    cols = ["max_min", "total_min", "games", "first_min"]
    x[cols] = x[cols].fillna(0)
    x["zero_games"] = x.games.eq(0)
    x["non_rotation"] = x.max_min.lt(750)
    x["multi_season_volume"] = x.total_min.ge(4000)
    y = x.groupby(["arm", "start", "seed", "round"], as_index=False).agg(
        n=("games", "size"), rookie_median=("first_min", "median"),
        zero_games=("zero_games", "mean"), non_rotation=("non_rotation", "mean"),
        multi_season_volume=("multi_season_volume", "mean"),
    )
    write_table(y, out / "draft_exposure.csv")
    write_table(x, out / "draft_player_paths.csv")
    inputs = timelines[timelines.season.eq(timelines.draft_year + 1) & timelines.growth].copy()
    measure = ["age", "ovr", "pot", "pre_endu", "r_endu", "d_oiq", "d_diq", "d_endu"]
    detailed = x.merge(inputs[[*KEY, *measure]], on=KEY, how="left", validate="one_to_one")
    categories = ["arm", "start", "seed", "draft_year", "round"]
    detail = detailed.groupby(categories, as_index=False).agg(
        n=("pid", "size"), n_measured=("ovr", "count"), rookie_median=("first_min", "median"),
        rotation_by_five=("non_rotation", lambda a: 1 - a.mean()),
        **{f"median_{name}": (name, "median") for name in measure},
    )
    write_table(detail, out / "draft_exposure_by_class.csv")
    real_cohorts = pd.read_csv(HERE / "nba" / sample / "draft_player_outcomes.csv")
    same_calendar = []
    for start in x.start.unique():
        stop = min(start + 4, real_cohorts.draftYear.max())
        official = real_cohorts[real_cohorts.draftYear.between(start, stop)].copy()
        official = official.rename(columns={"draftRound": "round", "year_1_min": "first_min", "played_games": "games"})
        simulated = x[x.start.eq(start) & x.draft_year.le(stop)]
        z = pd.concat([simulated, official.assign(arm="NBA", start=start, seed=0)], ignore_index=True)
        paired = z.groupby(["arm", "start", "seed", "round"], as_index=False).agg(
            n=("games", "size"), rookie_median=("first_min", "median"),
            zero_games=("zero_games", "mean"), non_rotation=("non_rotation", "mean"),
            multi_season_volume=("multi_season_volume", "mean"),
        )
        same_calendar.append(paired.assign(last_draft_year=stop))
    write_table(pd.concat(same_calendar, ignore_index=True), out / "draft_exposure_same_years.csv")


def first_round_depth(frame, out):
    team = ["arm", "start", "seed", "season", "team_pre"]
    active = frame[frame.growth & frame.active_pre.eq("team") & frame.season_complete]
    ranked = active.sort_values("ovr", ascending=False).groupby(team)
    ninth = ranked.nth(8)[team + ["ovr"]].rename(columns={"ovr": "ninth_ovr"})
    rookies = active[active.season.eq(active.draft_year + 1) & active["round"].eq(1)]
    measured = rookies.merge(ninth, on=team, how="inner", validate="many_to_one")
    measured["gap"] = measured.ninth_ovr - measured.ovr
    measured["below_ninth"] = measured.gap.gt(0)
    measured["phase"] = np.where(measured.draft_year.eq(measured.start), "opening_class", "later_class")
    stats = measured.groupby(["arm", "start", "seed", "phase"], as_index=False).agg(
        n=("pid", "size"), gap=("gap", "median"), below_ninth=("below_ninth", "mean"), minutes=("mp82", "median"))
    write_table(stats, out / "first_round_depth.csv")


def rotation_age(frame, out):
    playing = frame[frame.season_complete & frame.regular_record].copy()
    playing["age_band"] = age_group(playing.age)
    playing["minutes"] = playing.mp82
    playing["age_mins"] = playing.age * playing.minutes
    group = ["arm", "start", "seed", "season"]
    age = playing.groupby(group, as_index=False).agg(
        total_mins=("minutes", "sum"), age_mins=("age_mins", "sum"), players=("pid", "size"))
    age["weighted_age"] = age.age_mins / age.total_mins
    slots = playing.groupby([*group, "age_band"], as_index=False, observed=True).agg(
        mins=("minutes", "sum"), players=("pid", "size"))
    slots = slots.merge(age[group + ["total_mins", "weighted_age"]], on=group, validate="many_to_one")
    slots["share_minutes"] = slots.mins / slots.total_mins
    write_table(slots, out / "rotation_age.csv")


def nba_rotation_age(nba, out):
    playing = nba[nba.mp82.gt(0)].copy()
    playing["age_band"] = age_group(playing.age)
    playing["age_minutes"] = playing.age * playing.mp82
    average = playing.groupby("season").age_minutes.sum() / playing.groupby("season").mp82.sum()
    age = playing.groupby(["season", "age_band"], as_index=False, observed=True).agg(
        n=("slug", "size"), minutes=("mp82", "sum"))
    age["weighted_age"] = age.season.map(average)
    age["share_minutes"] = age.minutes.div(age.groupby("season").minutes.transform("sum"))
    write_table(age, out / "nba_rotation_age.csv")


def personal_screen(frame, out):
    clean = frame[frame.low_reported_injury].copy()
    clean["changes"] = clean[["d_" + key for key in TECH]].abs().ge(8).sum(axis=1)
    clean["big"] = clean.changes.gt(0)
    clean["normal_variation"] = clean[["d_" + key for key in TECH]].abs().median(axis=1)
    g = clean.groupby(["arm", "start", "seed", "age", "entry_level"], as_index=False, observed=True)
    write_table(g.agg(n=("big", "size"), any_big=("big", "mean"), median_change=("normal_variation", "mean")),
                out / "stable_ratings_by_age_and_entry.csv")
    meta, steps = clean_windows(frame, 4)
    start = meta[[*KEY, "name", "slug", "age", "age_band", "entry_level", "career_minutes_band", "season"]].copy()
    totals = steps.sum(axis=1)
    for i, key in enumerate(ABILITY):
        start[f"net_{key}"] = totals[:, i]
        start[f"max_move_{key}"] = np.abs(steps[:, :, i]).max(axis=1)
    start.to_parquet(out / "individual_four_year_skills.parquet", index=False)
    cols = ["net_" + k for k in ABILITY]
    rows = []
    for (arm, band), a in start.groupby(["arm", "age_band"], observed=True):
        if len(a) < 30:
            continue
        skill_change = a[cols] - a.groupby("age")[cols].transform("mean")
        correlations = skill_change.corr()
        for i, left in enumerate(cols):
            for right in cols[i + 1:]:
                rows.append({"arm": arm, "age_band": band, "ability_a": left[4:], "ability_b": right[4:],
                             "n": len(a), "r": correlations.loc[left, right]})
    write_table(pd.DataFrame(rows), out / "pairwise_skill_growth.csv")


def incumbent_paths(frame, out):
    opening = frame[frame.source.eq("opening_receipt") & frame.active_pre.eq("team")].copy()
    opening["opening_age_band"] = age_group(opening.age)
    fields = [*KEY, "name", "slug", "opening_age_band", "pos_group", "entry_level"]
    incumbent = frame.merge(opening[fields], on=KEY, validate="many_to_one", suffixes=("", "_opening"))
    incumbent = incumbent[incumbent.season_complete].copy()
    incumbent["elapsed"] = incumbent.season - incumbent.start
    incumbent["rotation"] = incumbent.mp82.ge(750)
    incumbent["played"] = incumbent.gp.gt(0)
    keys = ["arm", "start", "seed", "elapsed", "opening_age_band"]
    retained = incumbent.groupby(keys, as_index=False, observed=True).agg(
        players=("pid", "size"), rotation_share=("rotation", "mean"),
        played_share=("played", "mean"), median_minutes=("mp82", "median"), mean_minutes=("mp82", "mean"),
    )
    write_table(retained, out / "same_opening_incumbents.csv")


def engine_stat_input(frame):
    x = frame[frame.season_complete & frame.regular_record].copy()
    x["slug"] = x.pid.astype(str)
    x["plays"] = x.fga + .44 * x.fta + x.tov
    x["twice_tsa"] = 2 * (x.fga + .44 * x.fta)
    for new, old in {"rim": "AtRim", "mid": "MidRange", "post": "LowPost"}.items():
        for prefix in ("fg", "fga"):
            x[prefix + "_" + new] = x[prefix + old]
    for missing in ("fga_paint", "fg_paint", "fga_dunk"):
        x[missing] = np.nan
    return x


def shot_role_decomposition(components, out):
    rows = []
    for arm, start, seed, box in components:
        x = joints(box, [1, 3, 4], ["age", "mp82", "min", "fga", "tpa"])
        minimum_minutes = x[["mp82", "mp82_1", "mp82_3", "mp82_4"]].min(axis=1)
        x = x[minimum_minutes.ge(400)].copy()
        early_shots = total(x, "fga", [0, 1])
        late_shots = total(x, "fga", [3, 4])
        volume_before = 36 * early_shots / total(x, "min", [0, 1])
        volume_after = 36 * late_shots / total(x, "min", [3, 4])
        share_before = total(x, "tpa", [0, 1]).div(early_shots.where(early_shots.gt(0)))
        share_after = total(x, "tpa", [3, 4]).div(late_shots.where(late_shots.gt(0)))
        # Symmetric decomposition of 3PA/36 = FGA/36 × 3PA/FGA.
        x = x.assign(age_band=age_group(x.age), volume_before=volume_before, volume_after=volume_after,
                     share_before=share_before, share_after=share_after,
                     volume_effect=(volume_after - volume_before) * (share_before + share_after) / 2,
                     mix_effect=(share_after - share_before) * (volume_before + volume_after) / 2)
        x = x.dropna(subset=["volume_effect", "mix_effect"])
        summary = x.groupby("age_band", as_index=False, observed=True).agg(
            windows=("slug", "size"), players=("slug", "nunique"),
            **{key: (key, "mean") for key in ("volume_before", "volume_after", "share_before", "share_after",
                                              "volume_effect", "mix_effect")})
        rows.append(summary.assign(arm=arm, start=start, seed=seed))
    write_table(pd.concat(rows, ignore_index=True), out / "shot_role_decomposition.csv")


def game_outputs(frame, nba, out, sample):
    components = [("NBA", 0, 0, nba[nba.develop.eq(sample == "development")])]
    for (arm, start, seed), league in engine_stat_input(frame).groupby(["arm", "start", "seed"]):
        components.append((arm, start, seed, league))
    sample_dir = out / sample
    sample_dir.mkdir(parents=True, exist_ok=True)
    shot_role_decomposition(components, sample_dir)
    for label, early, late in [("annual", [0], [1]), ("multiyear", [0, 1], [3, 4])]:
        rows = []
        for arm, start, seed, box in components:
            result = observed_windows(box, box, early, late)
            d = result.assign(arm=arm, start=start, seed=seed)
            rows.append(d)
            describe_windows(d, sample_dir / f"{label}_{arm}_{start}_{seed}.csv")
        all_outcomes = pd.concat(rows, ignore_index=True)
        all_outcomes.to_parquet(sample_dir / f"{label}_game_paths.parquet", index=False)
        quick_summary(all_outcomes, sample_dir / f"{label}_readout.csv", label)
        if label == "multiyear":
            link_rating_changes(frame, all_outcomes, sample_dir / "multiyear_role_and_rating_links.csv")


def link_rating_changes(frame, games, output):
    channels = {
        "usage_proxy": "usage", "three36": "shootingThreePointer", "mid_pct": "shootingMidRange",
        "free_throw_pct": "shootingFT", "ast36": "passing", "blk36": "blocking", "orb36": "offensiveRebounding",
        "fta36": "drawingFouls",
    }
    id_cols = ["arm", "start", "seed", "slug", "season"]
    ratings = frame[frame.season_complete & frame.regular_record][
        ["arm", "start", "seed", "pid", "season", *["g_" + k for k in channels.values()]]
    ].assign(slug=lambda x: x.pid.astype(str)).drop(columns="pid")
    subject = games[games.arm.ne("NBA") & games.metric.isin(channels) & games.same_team & games.min_mp82.ge(400)]
    rows = []
    for metric, channel in channels.items():
        col = "g_" + channel
        base = ratings[id_cols + [col]].rename(columns={col: "rating_0"})
        x = subject[subject.metric.eq(metric)].merge(base, on=id_cols, validate="one_to_one")
        for offset in (1, 3, 4):
            y = base.assign(season=base.season - offset).rename(columns={"rating_0": f"rating_{offset}"})
            x = x.merge(y, on=id_cols, validate="one_to_one")
        x["rating_change"] = (x.rating_3 + x.rating_4 - x.rating_0 - x.rating_1) / 2
        for (arm, band), a in x.groupby(["arm", "age_band"], observed=True):
            valid = a[["rating_change", "adjusted_change"]].dropna()
            if len(valid) >= 12:
                rows.append({"arm": arm, "age_band": band, "metric": metric, "channel": channel, "n": len(valid),
                             "r": valid.rating_change.corr(valid.adjusted_change), "rating_sd": valid.rating_change.std(),
                             "game_sd": valid.adjusted_change.std()})
    write_table(pd.DataFrame(rows), output)


def quick_summary(windows, filename, label):
    cols = ["usage_proxy", "three36", "free_throw_pct", "mid_pct", "ast36", "blk36", "fta36", "orb36"]
    x = windows[windows.min_mp82.ge(400) & windows.metric.isin(cols)].copy()
    x["attempts"] = x[["n_early", "n_late"]].min(axis=1)
    if label == "multiyear":
        x = x[~x.metric.eq("free_throw_pct") | x.attempts.ge(250)]
    x["fall_5pp"] = x.adjusted_change.le(-.05).where(x.metric.eq("free_throw_pct"))
    x["rise_5pp"] = x.adjusted_change.ge(.05).where(x.metric.eq("free_throw_pct"))
    x["large_usage_gain"] = x.adjusted_change.ge(3).where(x.metric.eq("usage_proxy"))
    x["eligible_adoption"] = x.early.le(1).where(x.metric.eq("three36"))
    x["adoption"] = (x.late.ge(2.5) & x.adjusted_change.ge(1.25)).where(x.eligible_adoption.eq(True))
    scopes = [("all", x), ("same_team", x[x.same_team])]
    result = []
    for context, data in scopes:
        for group in (["arm", "start", "seed", "age_band", "metric"], ["arm", "age_band", "metric"]):
            g = data.groupby(group, as_index=False, observed=True)
            y = g.agg(n=("adjusted_change", "size"), mean=("adjusted_change", "mean"),
                      sd=("adjusted_change", "std"), fall5pp=("fall_5pp", "mean"), rise5pp=("rise_5pp", "mean"),
                      usage_gain3=("large_usage_gain", "mean"), adoption=("adoption", "mean"),
                      adoption_n=("adoption", "count"))
            result.append(y.assign(context=context, pooling="by_cell" if "seed" in group else "pooled"))
    write_table(pd.concat(result, ignore_index=True), filename)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--native", type=Path, required=True)
    cli.add_argument("--commit", required=True)
    cli.add_argument("--git", type=Path, required=True)
    cli.add_argument("--baseline-git", type=Path, required=True)
    cli.add_argument("--arm", choices=["CODEX_V1", "CODEX_V2", "CODEX_V3", "CODEX_V4", "CODEX_V5"], default="CODEX_V1")
    cli.add_argument("--starts", type=int, nargs="+")
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--nba-sample", choices=["development", "validation"], default="development")
    args = cli.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    rows, players, receipts = [], [], []
    for matched, run in matched_cells(args.native, args.git, args.commit, args.baseline_git, args.arm, args.starts):
        for payload in matched:
            years, index, trace_count = reconstruct(payload)
            rows.extend(years)
            players.extend(index)
            receipts.append({"arm": payload["arm"], "seed": payload["seed"], "start": payload["start"],
                             "candidate_run": run, "direct_events": trace_count, "timeline_rows": len(years)})
    frame = attach_context(rates_and_positions(rows), load_weights(args.git))
    require(not frame.duplicated([*KEY, "season"]).any(), "Duplicate native player-season")
    write_table(pd.DataFrame(receipts), args.out / "verified_cells.csv")
    frame.to_parquet(args.out / "native_ratings_and_stats.parquet", index=False)
    skill_steps(frame[frame.growth], args.out)
    annual_creation_boundary(frame, args.out, "native")
    personal_screen(frame, args.out)
    draft_outcomes(frame, pd.DataFrame(players), args.out, args.nba_sample)
    first_round_depth(frame, args.out)
    rotation_age(frame, args.out)
    incumbent_paths(frame, args.out)
    nba = nba_panel(DATA)
    nba_rotation_age(nba, args.out)
    game_outputs(frame, nba, args.out, args.nba_sample)
    print(f"Verified and compared {len(receipts)} native league files and {len(frame):,} player-season rows.")


if __name__ == "__main__":
    main()
