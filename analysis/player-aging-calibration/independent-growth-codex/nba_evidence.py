"""Measure within-player NBA development with untouched identity-level validation."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
DATA = HERE.parent / "data"
REPO = HERE.parents[2]
START, END = 1997, 2025
ID = ["slug", "season"]
AGE_EDGES = [0, 20, 23, 26, 29, 32, 35, 38, 60]
AGE_LABELS = ["≤20", "21–23", "24–26", "27–29", "30–32", "33–35", "36–38", "39+"]
VOLUME = {
    "usage_proxy": "plays", "ast36": "ast", "tov36": "tov", "orb36": "orb", "drb36": "drb",
    "blk36": "blk", "stl36": "stl", "fta36": "fta", "three36": "tpa", "rim36": "fga_rim",
    "mid36": "fga_mid", "paint36": "fga_paint", "post36": "fga_post", "dunk36": "fga_dunk",
}
ACCURACY = {
    "free_throw_pct": ("ft", "fta", 100, 220), "three_pct": ("tp", "tpa", 100, 220),
    "mid_pct": ("fg_mid", "fga_mid", 60, 140), "rim_pct": ("fg_rim", "fga_rim", 100, 220),
    "paint_pct": ("fg_paint", "fga_paint", 60, 140), "post_pct": ("fg_post", "fga_post", 40, 100),
}
OUTCOMES = dict((name, (src, "min", 36, 0, 0)) for name, src in VOLUME.items())
OUTCOMES.update({name: (made, tried, 1, n1, n2) for name, (made, tried, n1, n2) in ACCURACY.items()})
OUTCOMES.update({"true_shooting": ("pts", "twice_tsa", 1, 0, 0), "assists_per_play": ("ast", "plays", 1, 0, 0)})
RAW = sorted({field for spec in OUTCOMES.values() for field in spec[:2]})
CORE = ["age", "pos_group", "mp82", "gp", "gs", "last_team", "first_team", "n_teams"]


def division(a, b):
    return a.div(b.where(b > 0))


def development_identity(slug: str) -> bool:
    digest = hashlib.sha256(("bbgm-codex-growth-2026/" + slug).encode()).digest()
    return digest[0] < 192


def age_group(values):
    return pd.cut(values, AGE_EDGES, labels=AGE_LABELS)


def write_table(frame, path):
    frame.to_csv(path, index=False, float_format="%.6f")


def nba_panel(data):
    box = pd.read_parquet(data / "nba_player_seasons.parquet")
    fields = set(RAW).difference({"plays", "twice_tsa"})
    columns = list(dict.fromkeys([*ID, *[k for k in CORE if k != "mp82"], "bornYear", "name", "fga",
                                  "team_games", *sorted(fields & set(box.columns))]))
    box = box[columns].copy()
    box["age"] = box.season - box.bornYear
    box["mp82"] = 82 * division(box["min"], box.team_games)
    box["plays"] = box.fga + .44 * box.fta + box.tov
    box["twice_tsa"] = 2 * (box.fga + .44 * box.fta)
    zones = pd.concat([pd.read_parquet(data / f"nba_shot_zones{suffix}.parquet") for suffix in ("", "_hist")])
    assert not zones.duplicated(ID).any(), "Conflicting shot-zone records"
    box = box.merge(zones[[*ID, *sorted(fields - set(box))]], on=ID, how="left", validate="one_to_one")
    box = box[box.season.between(START, END) & box.age.notna() & box.gp.gt(0)].copy()
    assert not box.duplicated(ID).any()
    box["develop"] = box.slug.map(development_identity)
    return box


def joints(frame, offsets, columns):
    base = frame[ID + columns]
    out = base
    for offset in offsets:
        future = base.assign(season=base.season - offset)
        out = out.merge(future, on=ID, suffixes=("", f"_{offset}"), validate="one_to_one")
    return out


def field(frame, name, offset):
    return frame[name + (f"_{offset}" if offset else "")]


def total(frame, name, offsets):
    return sum(field(frame, name, offset) for offset in offsets)


def league_averages(frame):
    sums = frame.groupby("season")[RAW].sum(min_count=1)
    return pd.DataFrame({name: scale * division(sums[num], sums[den])
                         for name, (num, den, scale, _, _) in OUTCOMES.items()})


def estimate(frame, metric, definitions, offsets, eras):
    num, den, scale, *_ = definitions
    attempts = total(frame, den, offsets)
    makes = total(frame, num, offsets)
    actual = scale * division(makes, attempts)
    expected_mass = sum(field(frame, den, offset) * (frame.season + offset).map(eras[metric])
                        for offset in offsets)
    return actual, actual - division(expected_mass, attempts), attempts, makes


def stable_team(frame, offsets):
    team = frame.first_team
    return team.notna() & np.logical_and.reduce([
        (field(frame, "n_teams", i).eq(1) & field(frame, "first_team", i).eq(team) &
         field(frame, "last_team", i).eq(team)).to_numpy() for i in offsets
    ])


def observed_windows(frame, full_frame, early, late):
    offsets = early + late
    d = joints(frame, [offset for offset in offsets if offset], [*CORE, *RAW])
    eras = league_averages(full_frame)
    rows = d[[*ID, "age", "pos_group"]].copy()
    rows["age_band"] = age_group(d.age)
    rows["min_mp82"] = pd.concat([field(d, "mp82", i) for i in offsets], axis=1).min(axis=1)
    rows["same_team"] = stable_team(d, offsets)
    rows["calendar"] = np.where(d.season >= 2010, "2010–2025", "1997–2009")
    contrasts = []
    for name, spec in OUTCOMES.items():
        left, local_left, n1, m1 = estimate(d, name, spec, early, eras)
        right, local_right, n2, m2 = estimate(d, name, spec, late, eras)
        floor = spec[3] if len(early) == 1 else spec[4]
        eligible = (n1.ge(floor) & n2.ge(floor)) if floor else n1.gt(0) & n2.gt(0)
        change = (local_right - local_left).where(eligible)
        pooled = division(m1 + m2, n1 + n2)
        sampling_var = (pooled * (1 - pooled) * (1 / n1 + 1 / n2)).where(eligible) if floor else np.nan
        contrasts.append(rows.assign(metric=name, early=left, late=right, adjusted_change=change,
                                     n_early=n1, n_late=n2, sampling_var=sampling_var))
    return pd.concat(contrasts, ignore_index=True).dropna(subset=["adjusted_change"])


def describe_windows(windows, output):
    def rows(x, label, by):
        split = ["age_band", "metric", *by]
        for keys, a in x.groupby(split, observed=True):
            d = a.adjusted_change
            if len(d) < 8:
                continue
            obs_var = d.var()
            noise = a.sampling_var.mean()
            yield {
                **dict(zip(split, keys, strict=True)), "subset": label, "n": len(d), "players": a.slug.nunique(),
                "mean": d.mean(), "median": d.median(), "sd": np.sqrt(obs_var),
                "sd_minus_binomial": np.sqrt(max(0, obs_var - noise)) if pd.notna(noise) else np.nan,
                "q10": d.quantile(.10), "q90": d.quantile(.90),
                "down5pp": d.le(-.05).mean() if pd.notna(noise) else np.nan,
                "up5pp": d.ge(.05).mean() if pd.notna(noise) else np.nan,
            }

    playing = windows[windows.min_mp82.ge(400)]
    sturdy = playing[playing.min_mp82.ge(1000)]
    club = playing[playing.same_team]
    qualified = [*rows(playing, "400", []), *rows(sturdy, "1000", []), *rows(club, "400_same_team", []),
                 *rows(playing, "400_by_position", ["pos_group"]), *rows(playing, "400_by_calendar", ["calendar"])]
    write_table(pd.DataFrame(qualified), output)


def independent_changes(frame, full_frame, out):
    """Estimate direction persistence with non-overlapping shot/opportunity samples."""
    x = observed_windows(frame, full_frame, [0], [1])
    eligible = x[x.min_mp82.ge(400)].copy()
    k = [*ID, "metric"]
    y = eligible[k + ["adjusted_change", "same_team"]].assign(season=eligible.season - 2)
    z = eligible.merge(y, on=k, suffixes=("", "_later"), validate="one_to_one")
    peers = frame[ID + ["last_team"]].assign(season=frame.season - 2).rename(columns={"last_team": "late_team"})
    z = z.merge(frame[ID + ["last_team"]], on=ID, validate="many_to_one").merge(peers, on=ID, validate="many_to_one")
    balanced = z[z.same_team & z.same_team_later & z.last_team.eq(z.late_team)]
    rows = []
    for label, a in (("all", z), ("same_team", balanced)):
        for (age, metric), v in a.groupby(["age_band", "metric"], observed=True):
            if len(v) < 12:
                continue
            start = v.adjusted_change - v.groupby("age").adjusted_change.transform("mean")
            later = v.adjusted_change_later - v.groupby("age").adjusted_change_later.transform("mean")
            rows.append({"subset": label, "age_band": age, "metric": metric, "n": len(v),
                         "r": start.corr(later), "cov": start.cov(later)})
    write_table(pd.DataFrame(rows), out / "independent_growth_persistence.csv")
    return x


def development_patterns(windows, frame, out):
    box = frame[frame.mp82.ge(400)].copy()
    bin_columns = windows.min_mp82.ge(400) & windows.metric.isin(["three36", "usage_proxy", "free_throw_pct"])
    rows = []
    for (band, metric), x in windows[bin_columns].groupby(["age_band", "metric"], observed=True):
        sample = x[x.early.le(1.0)] if metric == "three36" else x
        if metric == "three36":
            is_gain = sample.late.ge(2.5) & sample.adjusted_change.ge(1.25)
            is_fall = None
        elif metric == "usage_proxy":
            is_gain = sample.adjusted_change.ge(3)
            is_fall = sample.adjusted_change.le(-3)
        else:
            sample = sample[sample.n_early.ge(250) & sample.n_late.ge(250)]
            is_gain = sample.adjusted_change.ge(.05)
            is_fall = sample.adjusted_change.le(-.05)
        for subset, choose in [("any_team", np.ones(len(sample), dtype=bool)), ("same_team", sample.same_team)]:
            if choose.sum() < 8:
                continue
            rows.append({"age_band": band, "metric": metric, "subset": subset, "n": choose.sum(),
                         "gain_fraction": is_gain[choose].mean(),
                         "fall_fraction": is_fall[choose].mean() if is_fall is not None else np.nan})
    write_table(pd.DataFrame(rows), out / "durable_role_changes.csv")

    wide = windows[windows.min_mp82.ge(400)].pivot(index=[*ID, "age_band", "pos_group"],
                                                  columns="metric", values="adjusted_change")
    pairs = [("three36", "three_pct"), ("free_throw_pct", "three_pct"), ("free_throw_pct", "mid_pct"),
             ("usage_proxy", "ast36"), ("usage_proxy", "tov36"), ("rim36", "fta36"),
             ("orb36", "blk36"), ("ast36", "assists_per_play"), ("drb36", "blk36")]
    link_rows = []
    for (band, b) in wide.groupby(level="age_band", observed=True):
        for a, c in pairs:
            pair = b[[a, c]].dropna()
            if len(pair) >= 12:
                link_rows.append({"age_band": band, "measure_a": a, "measure_b": c,
                                  "n": len(pair), "r": pair[a].corr(pair[c])})
    write_table(pd.DataFrame(link_rows), out / "real_skill_co_movement.csv")

    last = box.sort_values("season").groupby("slug").tail(1)
    exits = last[last.season.le(END - 3)].copy()
    exits["age_band"] = age_group(exits.age)
    exits["future_player_record"] = exits.slug.map(frame.groupby("slug").season.max()).gt(exits.season)
    write_table(exits, out / "rotation_exit_players.csv")


def draft_opportunity(frame, repo, draft_slots, sample, out):
    with (repo / "data/real-player-data.basketball.json").open() as source:
        bios = pd.DataFrame.from_dict(json.load(source)["bios"], orient="index").rename_axis("slug").reset_index()
    keys = ["draftYear", "draftRound", "draftPick"]
    bios = bios[bios.draftYear.between(START, END - 5) & bios.draftPick.gt(0) & bios.draftRound.isin([1, 2])]
    slots = pd.read_csv(draft_slots)
    d = slots.merge(bios[["slug", "name", "bornYear", *keys]], on=keys, how="left", validate="one_to_one")
    d["age"] = d.draftYear - d.bornYear
    d["bio_matched"] = d.slug.notna()
    d["slug"] = d.slug.fillna("nba-draft-" + d.person_id.astype(str))
    d["in_sample"] = d.slug.map(development_identity).eq(sample == "development")
    coverage = d.groupby(["draftYear", "draftRound"], as_index=False).agg(
        draft_picks=("person_id", "size"), bios_present=("bio_matched", "sum"))
    assert not d.duplicated(["slug"]).any()
    x = d[d.in_sample].merge(frame[[*ID, "mp82", "gp"]], on="slug", how="left", validate="one_to_many")
    valid = x.season.sub(x.draftYear).between(1, 5)
    x["trial_minutes"] = x.mp82.where(valid, 0).fillna(0)
    x["year_1_minutes"] = x.mp82.where(x.season.eq(x.draftYear + 1), 0).fillna(0)
    x["trial_games"] = x.gp.where(valid, 0).fillna(0)
    fields = ["slug", "player_name", *keys, "age", "bio_matched"]
    player = x.groupby(fields, as_index=False, dropna=False).agg(
        year_1_min=("year_1_minutes", "sum"), total_min=("trial_minutes", "sum"),
        max_year_min=("trial_minutes", "max"), played_games=("trial_games", "sum"))
    player["zero_games"] = player.played_games.eq(0)
    player["non_rotation"] = player.max_year_min.lt(750)
    player["multi_season_volume"] = player.total_min.ge(4000)
    groups = player.groupby("draftRound", as_index=False).agg(
        n=("played_games", "size"), first_season_median=("year_1_min", "median"),
        zero_games=("zero_games", "mean"), non_rotation=("non_rotation", "mean"),
        multi_season_volume=("multi_season_volume", "mean"),
    )
    write_table(player, out / "draft_player_outcomes.csv")
    write_table(groups, out / "draft_exposure.csv")
    write_table(coverage, out / "draft_bio_coverage.csv")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--sample", choices=["development", "validation"], required=True)
    cli.add_argument("--data", type=Path, default=DATA)
    cli.add_argument("--repo", type=Path, default=REPO)
    cli.add_argument("--output", type=Path, default=HERE / "nba")
    cli.add_argument("--draft-slots", type=Path, default=HERE / "nba/draft_slots.csv")
    args = cli.parse_args()
    out = args.output / args.sample
    out.mkdir(parents=True, exist_ok=True)
    raw = nba_panel(args.data)
    frame = raw[raw.develop.eq(args.sample == "development")].copy()
    annual = independent_changes(frame, frame, out)
    multiyear = observed_windows(frame, frame, [0, 1], [3, 4])
    describe_windows(annual, out / "annual_observed_changes.csv")
    describe_windows(multiyear, out / "multiyear_observed_changes.csv")
    development_patterns(multiyear, frame, out)
    draft_opportunity(frame, args.repo, args.draft_slots, args.sample, out)
    multiyear.to_parquet(out / "multiyear_player_paths.parquet", index=False)
    info = {"sample": args.sample, "nba_player_years": len(frame), "unique_players": frame.slug.nunique(),
            "seasons": [int(frame.season.min()), int(frame.season.max())],
            "minutes_400_years": int(frame.mp82.ge(400).sum()),
            "shot_zone_years": int(frame.fga_mid.notna().sum())}
    (out / "coverage.json").write_text(json.dumps(info, indent=2) + "\n")
    print(info)


if __name__ == "__main__":
    main()
