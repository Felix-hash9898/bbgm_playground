"""Screen complete C4 careers and matched native baseline archives."""
from __future__ import annotations

import argparse
import hashlib
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
STUDY = HERE.parent
CELL = ["arm", "start", "seed"]
KEY = [*CELL, "pid"]
AXES = "hgt stre spd jmp endu ins dnk ft fg tp oiq diq drb pss reb".split()
TECH = "ins dnk ft fg tp oiq diq drb pss reb".split()
BODY = ["stre", "spd", "jmp", "endu"]
PRE = ["pre_" + k for k in AXES]
POST = ["r_" + k for k in AXES]
DELTA = ["d_" + k for k in AXES]
PERFORMANCE = ["plays36", "pts36", "tpa36", "fta36", "ast36", "rim36", "mid36", "ts", "bpm"]
COMPOSITES = ["g_usage", "g_shootingThreePointer", "g_passing", "g_shootingAtRim",
              "g_defensePerimeter", "g_dribbling", "g_endurance"]
VOLUMES = ["min", "tp", "tpa", "ft", "fta", "fgMidRange", "fgaMidRange", "fgAtRim", "fgaAtRim"]
PRIMARY = ["next/results/c4-calibration", "next/results/c4-holdout", "next/results/c5-calibration"]
SENSITIVITY = [(2, 8, 50, 4), (3, 8, 50, 4), (3, 12, 50, 4),
               (3, 8, 60, 4), (3, 8, 50, 2), (3, 8, 50, 6), (4, 12, 50, 4)]


def table(data, output, name):
    data.to_csv(output / (name + ".csv"), index=False, float_format="%.6f")


def age_group(ages):
    return pd.cut(ages, [16, 20, 24, 29, 32, 35, 38, 70], labels=[
        "17-20", "21-24", "25-29", "30-32", "33-35", "36-38", "39+"], ordered=True)


def digest(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def load_native(extra, only_explicit=False):
    historical = [
        *(STUDY / path / "native_ratings_and_stats.parquet" for path in PRIMARY),
        *sorted(STUDY.glob("next/results/*/native_ratings_and_stats.parquet")),
        *sorted(STUDY.glob("results/*/native_ratings_and_stats.parquet")),
    ]
    paths = list(dict.fromkeys(extra if only_explicit else [*extra, *historical]))
    assert paths, "At least one native archive is required"
    frames, receipts, archives = {}, [], []
    columns = [*KEY, "season", "age", "slug", "name", "real", "pos_group", "source", "active_pre",
               "ovr", "pot", "locked", "prior_damage", "inseason_damage", "low_reported_injury", "pre_equals_prior",
               "season_complete", "regular_record", "draft_year", "pick", "round", "first_team",
               "last_team", "n_teams", "mp82", "gp", "ows", "dws", *VOLUMES, *PERFORMANCE,
               *COMPOSITES, *PRE, *POST, *DELTA]
    compare = ["pid", "season", "ovr", "mp82", *POST, *PRE, *DELTA]
    for file in paths:
        d = pd.read_parquet(file, columns=columns).sort_values([*KEY, "season"], ignore_index=True)
        label = str(file.relative_to(STUDY)) if file.is_relative_to(STUDY) else str(file)
        archives.append(dict(file=label, sha256=digest(file), rows=len(d), cells=d[CELL].drop_duplicates().shape[0]))
        for key, group in d.groupby(CELL, sort=False):
            reference = frames.get(key)
            if reference is None:
                frames[key] = group
            identical = reference is None or reference[compare].reset_index(drop=True).equals(
                group[compare].reset_index(drop=True))
            receipts.append(dict(zip(CELL, key)) | dict(file=label, used=reference is None,
                                                        duplicate_matches=identical, rows=len(group)))
    d = pd.concat(frames.values(), ignore_index=True).sort_values([*KEY, "season"], ignore_index=True)
    assert not d.duplicated([*KEY, "season"]).any()
    d["band"] = age_group(d.age)
    d["years_pro"] = d.season - d.draft_year
    d["direct"] = d.source.eq("direct") & ~d.locked & ~d.prior_damage
    complete = d[d.direct & d[PRE + POST + DELTA].notna().all(axis=1)]
    np.testing.assert_allclose(complete[POST].to_numpy() - complete[PRE].to_numpy(), complete[DELTA].to_numpy())
    return d, pd.DataFrame(archives), pd.DataFrame(receipts)


def shifts(d, columns, offsets):
    g = d.groupby(KEY, sort=False)
    return {offset: d[columns] if offset == 0 else g[columns].shift(-offset) for offset in offsets}


def decline_screen(d):
    counts, cases, people = [], [], []
    # The row at offset 1 owns the first developer call. The row at 0 owns its
    # baseline game stats and the same preseason vector on an intact chain.
    columns = ["season", "direct", "pre_equals_prior", "low_reported_injury", "season_complete",
               "mp82", "first_team", "last_team", "n_teams", "ovr", "age", *POST, *DELTA, *VOLUMES, *PERFORMANCE]
    s = shifts(d, columns, range(6))
    initial = d[POST].to_numpy()
    for length, loss, floor, tol in SENSITIVITY:
        linked = np.logical_and.reduce([s[i].season.eq(d.season + i) & s[i].direct.eq(True) &
                                        s[i].pre_equals_prior.eq(True) for i in range(1, length + 1)])
        rating_steps = np.stack([s[i][DELTA].to_numpy() for i in range(1, length + 1)])
        displacement = np.cumsum(rating_steps, axis=0)
        body_indices = [AXES.index(k) for k in BODY]
        body_bound = np.array([tol, tol, tol, tol + 2])
        body_stable = (np.abs(displacement[:, :, body_indices]) <= body_bound).all(axis=(0, 2))
        avoided_large_injuries = np.logical_and.reduce([s[i].low_reported_injury.eq(True) for i in range(1, length + 1)])
        future = s[length + 1]
        next_link = (future.season.eq(d.season + length + 1) & future.direct.eq(True) &
                     future.pre_equals_prior.eq(True))
        any_window = np.zeros(len(d), dtype=bool)
        any_loss = any_window.copy()
        for k in TECH:
            j = AXES.index(k)
            eligible = linked & body_stable & (initial[:, j] >= floor) & d.age.between(17, 40)
            delta = displacement[-1, :, j]
            monotone = ((rating_steps[:, :, j] <= 0).all(axis=0) & ((rating_steps[:, :, j] < 0).sum(axis=0) >= 2))
            event = monotone & (delta <= -loss)
            retained = future["r_" + k] - d["r_" + k] <= -loss
            cols = [*CELL, "band"]
            selected = d.loc[eligible, cols].assign(
                skill=k, n=1, loss=event[eligible], fall=delta[eligible] <= -loss,
                abs_gain=delta[eligible] >= loss, observed_next=(event & next_link)[eligible],
                still_down=(event & next_link & retained)[eligible],
                minimal_injury=avoided_large_injuries[eligible],
                loss_minimal_injury=(event & avoided_large_injuries)[eligible],
                net=delta[eligible], mean_negative=np.minimum(delta[eligible], 0),
            )
            summed = selected.groupby([*cols, "skill"], observed=True, as_index=False).sum()
            counts.append(summed.assign(years=length, points=loss, floor=floor, body_tolerance=tol))
            if (length, loss, floor, tol) != (3, 8, 50, 4):
                continue
            ix = eligible & event
            any_window |= eligible
            any_loss |= ix
            c = d.loc[ix, [*KEY, "season", "name", "slug", "age", "band", "pos_group", "ovr", "mp82",
                           "first_team", "last_team", "n_teams", *POST, *VOLUMES, *PERFORMANCE]].copy()
            c["skill"] = k
            c["after"] = s[length].loc[ix, "r_" + k]
            c["loss"] = delta[ix]
            c["retained_after_one"] = retained.loc[ix].where(next_link.loc[ix])
            c["minimal_injury"] = avoided_large_injuries[ix]
            c["same_team"] = np.logical_and.reduce([
                s[i].loc[ix, "first_team"].eq(c.first_team) & s[i].loc[ix, "last_team"].eq(c.first_team) &
                s[i].loc[ix, "n_teams"].eq(1) for i in range(length + 1)])
            for col in ["ovr", "mp82", "season_complete", *VOLUMES, *PERFORMANCE]:
                c["after_" + col] = s[length].loc[ix, col]
            for i in range(length):
                c["step" + str(i + 1)] = rating_steps[i, ix, j]
            for m in BODY:
                c["net_" + m] = displacement[-1, ix, AXES.index(m)]
            cases.append(c)
        if (length, loss, floor, tol) == (3, 8, 50, 4):
            anchored = d.loc[any_window, [*KEY, "band"]].assign(has_loss=any_loss[any_window])
            collapsed = anchored.groupby([*KEY, "band"], observed=True).has_loss.max().reset_index()
            people.append(collapsed.groupby([*CELL, "band"], observed=True).has_loss.agg(
                eligible_players="size", affected_players="sum").reset_index())
    return pd.concat(counts, ignore_index=True), pd.concat(cases, ignore_index=True), pd.concat(people, ignore_index=True)


def quantiles(data, group, measures):
    stats = data.groupby(group, observed=True)[measures].quantile([.1, .25, .5, .75, .9, .97])
    stats.index = stats.index.set_names("quantile", level=-1)
    return stats.reset_index()


def distributions(d):
    valid = d[d.ovr.notna() & d.season_complete & d.active_pre.eq("team")].copy()
    valid["window"] = np.where(valid.season < valid.start + 4, "seasons 1-4", "seasons 5-10")
    frames = []
    for label, subset in [("rostered preseason", valid), ("750+ minutes", valid[valid.mp82.ge(750)])]:
        group = [*CELL, "window", "band"]
        q = quantiles(subset, group, ["ovr", *POST, *COMPOSITES, *PERFORMANCE, "mp82"])
        q = q.merge(subset.groupby(group, observed=True).size().rename("n").reset_index(), on=group, validate="many_to_one")
        frames.append(q.assign(exposure=label))
    return pd.concat(frames, ignore_index=True)



def annual_skill_stock(d):
    base = d[d.direct & d.season_complete & d.age.between(18, 40)].copy()
    rows = []
    for key in AXES:
        before, change = "pre_" + key, "d_" + key
        x = base[[*CELL, "band", "mp82", before, change]].dropna().copy()
        x["initial"] = pd.cut(x[before], [-1, 39, 54, 69, 79, 100])
        x["gain8"] = x[change].ge(8)
        x["loss8"] = x[change].le(-8)
        x["rotation"] = x.mp82.ge(750)
        summary = x.groupby([*CELL, "band", "initial"], observed=True).agg(
            n=(change, "size"), median=(change, "median"), mean=(change, "mean"),
            lower=(change, lambda z: z.quantile(.1)), upper=(change, lambda z: z.quantile(.9)),
            gain8=("gain8", "mean"), loss8=("loss8", "mean"), rotation=("rotation", "mean"),
        ).reset_index().assign(skill=key)
        rows.append(summary)
    return pd.concat(rows, ignore_index=True)


def rookie(d):
    x = d[d.direct & d.years_pro.between(1, 5) & d.draft_year.ge(d.start) & d.season_complete].copy()
    x["draft_age"] = x.age - x.years_pro
    x["draft_group"] = draft_group(x)
    pre = x[[f"pre_{k}" for k in ["endu", "oiq", "diq"]]]
    x["readiness_pre"] = pre.mean(axis=1)
    x["tool_pre"] = np.maximum.reduce([
        .49 * x.pre_tp + .29 * x.pre_fg + .22 * x.pre_ft,
        .31 * x.pre_hgt + .31 * x.pre_dnk + .21 * x.pre_stre + .17 * x.pre_ins,
        .42 * x.pre_drb + .42 * x.pre_pss + .16 * x.pre_oiq,
        .36 * x.pre_diq + .33 * x.pre_spd + .16 * x.pre_jmp + .15 * x.pre_reb])
    x["initial_gap"] = pd.cut(x.tool_pre - x.readiness_pre, [-100, 5, 12, 20, 100])
    columns = x[[f"d_{k}" for k in ["endu", "oiq", "diq"]]]
    x["all8"] = columns.ge(8).all(axis=1)
    x["any10"] = columns.ge(10).any(axis=1)
    x["two10"] = columns.ge(10).sum(axis=1).ge(2)
    x["sum_gain"] = columns.sum(axis=1)
    levels = {"draft group": [*CELL, "years_pro", "draft_age", "draft_group"],
              "starting readiness gap": [*CELL, "years_pro", "draft_age", "initial_gap"]}
    rates, tails = [], []
    for label, group in levels.items():
        summary = x.groupby(group, observed=True).agg(n=("pid", "size"), all8=("all8", "mean"),
            any10=("any10", "mean"), two10=("two10", "mean"), mp82=("mp82", "median"))
        rates.append(summary.reset_index().assign(view=label))
        tails.append(quantiles(x, group, [*DELTA, "sum_gain"]).assign(view=label))
    return pd.concat(rates, ignore_index=True), pd.concat(tails, ignore_index=True)


def draft_group(d):
    return pd.Categorical(np.select([
        d["round"].eq(1) & d["pick"].le(5), d["round"].eq(1) & d["pick"].le(14),
        d["round"].eq(1), d["round"].eq(2)], ["1-5", "6-14", "15-30", "31-60"], default="undrafted"),
        categories=["1-5", "6-14", "15-30", "31-60", "undrafted"], ordered=True)


def draft_paths(d):
    x = d[d.draft_year.ge(d.start) & d.years_pro.between(1, 8) & d.season_complete].copy()
    x["draft_group"] = draft_group(x)
    # Include every player who appears in the draft with an observed full window.
    x["ovr_on_team"] = x.ovr.where(x.active_pre.eq("team"))
    out = []
    for horizon in [1, 3, 5, 8]:
        cohort = x[x.years_pro.le(horizon) & (x.draft_year + horizon).lt(x.start + 10)]
        group = [*KEY, "draft_group"]
        a = cohort.groupby(group, observed=True).agg(
            ceiling=("ovr_on_team", "max"), peak_minutes=("mp82", "max"),
            total_minutes=("mp82", "sum"), peak_bpm=("bpm", "max")).reset_index()
        # Missing outcomes in a complete season are zero opportunity.
        endpoint = cohort[cohort.years_pro.eq(horizon)][[*KEY, "mp82", "regular_record", "ovr_on_team"]]
        a = a.merge(endpoint, on=KEY, how="left", validate="one_to_one")
        a["core"] = a.mp82.fillna(0).ge(1250)
        a["star"] = a.ceiling.ge(65)
        a["rotation_peak"] = a.peak_minutes.ge(1000)
        a["peak_bpm"] = a.peak_bpm.where(a.rotation_peak)
        a["played_at_end"] = a.regular_record.eq(True)
        b = a.groupby([*CELL, "draft_group"], observed=True).agg(
            n=("pid", "size"), core=("core", "mean"), star=("star", "mean"),
            rotation_peak=("rotation_peak", "mean"), played_at_end=("played_at_end", "mean"),
            median_total_minutes=("total_minutes", "median"), median_best_ovr=("ceiling", "median"),
            p90_best_ovr=("ceiling", lambda u: u.quantile(.9)), median_best_bpm=("peak_bpm", "median"))
        out.append(b.reset_index().assign(years=horizon))
    return pd.concat(out, ignore_index=True)


def maturity(d):
    eligible = d[d.age.between(23, 32) & d.season_complete & d.active_pre.eq("team") & d.ovr.notna()].copy()
    s = shifts(d, ["season", "season_complete", "ovr", "mp82", "plays36", "pts36", "ts",
                   "regular_record", "direct", "pre_equals_prior", *POST], [1, 2, 3, 4])
    out, cases = [], []
    for h in [2, 4]:
        x = eligible[eligible.season.add(h).lt(eligible.start.add(10))].copy()
        endpoint = s[h].loc[x.index]
        linked = endpoint.season.eq(x.season + h) & endpoint.season_complete.eq(True)
        same_growth = np.logical_and.reduce([s[i].loc[x.index, "season"].eq(x.season + i) &
            s[i].loc[x.index, "direct"].eq(True) & s[i].loc[x.index, "pre_equals_prior"].eq(True)
            for i in range(1, h + 1)])
        x["body_stable"] = (endpoint[[f"r_{k}" for k in BODY]].sub(x[[f"r_{k}" for k in BODY]]).abs()
                            .le([4, 4, 4, 6]).all(axis=1) & same_growth)
        x["after_ovr"] = endpoint.ovr.where(linked)
        x["ovr_gain"] = x.after_ovr - x.ovr
        x["after_minutes"] = endpoint.mp82.where(linked & endpoint.regular_record.eq(True), 0).fillna(0)
        x["after_plays36"] = endpoint.plays36.where(x.mp82.ge(750) & x.after_minutes.ge(750))
        x["after_pts36"] = endpoint.pts36.where(x.mp82.ge(750) & x.after_minutes.ge(750))
        x["breakout"] = x.ovr.lt(60) & x.after_ovr.ge(60) & x.ovr_gain.ge(6) & x.after_minutes.ge(1250)
        x["sustained"] = (x.breakout & s[h - 1].loc[x.index, "mp82"].ge(1000) &
                          s[h - 1].loc[x.index, "ovr"].ge(58))
        x["late_rotation"] = x.mp82.lt(750) & x.after_minutes.ge(1250)
        x["lost_rotation"] = x.mp82.ge(1250) & x.after_minutes.lt(750)
        x["at_risk"] = x.ovr.lt(60)
        x["from_level"] = pd.cut(x.ovr, [-1, 44, 54, 59, 64, 100])
        for k in POST:
            x["change_" + k] = (endpoint[k] - x[k]).where(same_growth)
        out.append(x.groupby([*CELL, "band", "from_level"], observed=True).agg(
            n=("pid", "size"), observed=("after_ovr", "count"), stable=("body_stable", "sum"),
            breakout=("breakout", "sum"), sustained=("sustained", "sum"), late_rotation=("late_rotation", "sum"),
            lost_rotation=("lost_rotation", "sum"), gain_median=("ovr_gain", "median"),
            gain_p90=("ovr_gain", lambda u: u.quantile(.9)), gain_p10=("ovr_gain", lambda u: u.quantile(.1)),
            **{"median_" + k: ("change_" + k, "median") for k in POST},
        ).reset_index().assign(years=h))
        cases.append(x[x.breakout | x.late_rotation][[*KEY, "name", "slug", "season", "age", "ovr",
            "after_ovr", "mp82", "after_minutes", "plays36", "after_plays36", "pts36", "after_pts36", "body_stable",
            "breakout", "sustained", "late_rotation", *["change_" + k for k in POST]]].assign(years=h))
    return pd.concat(out, ignore_index=True), pd.concat(cases, ignore_index=True)


def veterans(d):
    q = d[d.season_complete & d.age.between(30, 38) & d.mp82.ge(750) & d.ovr.notna()]
    q = q.drop_duplicates([*KEY, "band"]).copy()
    q["role"] = np.select([
        q.tpa36.ge(5) & q.fta36.lt(5), q.ast36.ge(5),
        q.rim36.ge(5) & q.tpa36.lt(2), q.plays36.ge(18)], [
        "perimeter shooter", "playmaker", "interior finisher", "other high usage"], default="other rotation")
    s = shifts(d, ["season", "mp82", "ovr", "season_complete"], [1, 3, 5])
    result = []
    for h, linked in s.items():
        x = q[q.season + h < q.start + 10].copy()
        endpoint = linked.loc[x.index]
        exists = endpoint.season.eq(x.season + h) & endpoint.season_complete.eq(True)
        x["played"] = exists & endpoint.mp82.gt(0)
        x["rotation"] = exists & endpoint.mp82.ge(750)
        x["core"] = exists & endpoint.mp82.ge(1250)
        x["prior_core"] = x.mp82.ge(1250)
        x["after_ovr"] = endpoint.ovr.where(exists)
        result.append(x.groupby([*CELL, "band", "role", "prior_core"], observed=True).agg(
            n=("pid", "size"), played=("played", "mean"), rotation=("rotation", "mean"), core=("core", "mean"),
            before=("ovr", "median"), surviving_ovr=("after_ovr", "median")).reset_index().assign(years=h))
    return pd.concat(result, ignore_index=True)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=HERE / "results" / "observational")
    cli.add_argument("--native", type=Path, action="append", default=[])
    cli.add_argument("--only-explicit", action="store_true")
    args = cli.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    d, archives, cells = load_native(args.native, args.only_explicit)
    for result, name in [
        (archives, "archives"), (cells, "archive_cells"), (distributions(d), "distributions"),
        (draft_paths(d), "draft_paths"), (veterans(d), "veteran_roles"),
        (annual_skill_stock(d), "annual_skill_stock")
    ]:
        table(result, args.out, name)
    for pair, names in [
        (decline_screen(d), ["stable_body_loss", "stable_body_loss_cases", "stable_body_players"]),
        (rookie(d), ["early_support_rates", "early_support_distributions"]),
        (maturity(d), ["mature_trajectories", "mature_cases"]),
    ]:
        for result, name in zip(pair, names):
            table(result, args.out, name)


if __name__ == "__main__":
    main()
