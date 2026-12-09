"""Attribute the findings that could affect acceptance to ratings or surrounding systems."""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from audit import GROUP, bands, box_rates, consecutive, nba_frame, put
from validate import HERE, REPO


def transition_shots(frame, out):
    zones = {"ft": ("ft", "fta"), "three": ("tp", "tpa"),
             "mid": ("fgMidRange", "fgaMidRange"), "rim": ("fgAtRim", "fgaAtRim")}
    comparable_years = set(frame.loc[(frame.arm == "NBA") & frame.fgaMidRange.notna(), "season"])
    rows = []
    for label, (made, att) in zones.items():
        t = frame[(frame.gp > 0) & frame[made].notna() & (frame[att] > 0)].copy()
        if label in {"mid", "rim"}:
            t = t[t.season.isin(comparable_years)]
        t["accuracy"] = t[made] / t[att]
        by_year = t.groupby(["arm", "league", "season"])
        t["league_accuracy"] = by_year[made].transform("sum") / by_year[att].transform("sum")
        needed = [made, att, "accuracy", "league_accuracy", "n_teams", "last_team",
                  "injury_rating_drop"]
        t = consecutive(t, needed)
        t["same_team"] = (t.n_teams == 1) & (t.n_teams_1 == 1) & (t.last_team == t.last_team_1)
        t["gain"] = t.accuracy_1 - t.accuracy - (t.league_accuracy_1 - t.league_accuracy)
        p = (t[made] + t[made + "_1"]) / (t[att] + t[att + "_1"])
        t["noise"] = p * (1 - p) * (1 / t[att] + 1 / t[att + "_1"])
        t["healthy"] = t.arm.eq("NBA") | (
            t.injury_rating_drop.eq(False) & t.injury_rating_drop_1.eq(False)
        )
        for threshold in (75, 100, 150, 200):
            s = t[(t[att] >= threshold) & (t[att + "_1"] >= threshold)]
            gm = s.groupby(["arm", "age_band"], observed=True)
            for (arm, age), x in gm:
                for stratum, z in [("all", x), ("same_team_healthy_proxy", x[x.same_team & x.healthy])]:
                    if len(z) < 10:
                        continue
                    obs = z.gain.std()
                    noise = z.noise.mean()
                    rows.append({"zone": label, "arm": arm, "age_band": age, "stratum": stratum,
                                 "threshold": threshold, "n": len(z), "average_attempts": (z[att].mean() + z[att + "_1"].mean()) / 2,
                                 "mean_change": z.gain.mean(), "observed_sd": obs,
                                 "noise_adjusted_sd": max(0, obs ** 2 - noise) ** .5,
                                 "at_least_8pp_change": (z.gain.abs() >= .08).mean()})
    put(pd.DataFrame(rows), out, "shot_zone_diagnostics")


def map_three(ability, factor):
    probability = np.where(ability > .55, .55 + (ability - .55) * (.3 / .45), ability)
    probability = np.where(probability < .35, probability * (.1 / .35),
                           np.where(probability < .45, .1 + (probability - .35) * 3.5, probability))
    return .67 * probability * factor


def three_role(frame, out):
    required = ["mp82", "tpa36", "tpar", "plays36", "r_tp", "r_oiq", "n_teams", "last_team"]
    d = frame[frame.mp82 >= 750].copy()
    d["league_tpar"] = (
        frame.groupby(["arm", "league", "season"]).tpa.sum() /
        frame.groupby(["arm", "league", "season"]).fga.sum()
    ).reindex(pd.MultiIndex.from_frame(d[["arm", "league", "season"]])).to_numpy()
    d["league_3pa36"] = 36 * (
        frame.groupby(["arm", "league", "season"]).tpa.sum() /
        frame.groupby(["arm", "league", "season"])["min"].sum()
    ).reindex(pd.MultiIndex.from_frame(d[["arm", "league", "season"]])).to_numpy()
    needed = required + ["league_tpar", "league_3pa36"]
    rows = []
    for horizon in (1, 3):
        q = consecutive(d, needed, horizon)
        k = str(horizon)
        q = q[q[f"mp82_{k}"].ge(750)].copy()
        q["period"] = pd.cut(q.season, [2009, 2014, 2019, 2025], labels=["2010–14", "2015–19", "2020–25"])
        q["same_team"] = (q.n_teams == 1) & (q[f"n_teams_{k}"] == 1) & (q.last_team == q[f"last_team_{k}"])
        for metric in ("tpar", "tpa36"):
            q[f"d_{metric}"] = q[f"{metric}_{k}"] - q[metric]
        q["d_rel_tpar"] = q.d_tpar - (q[f"league_tpar_{k}"] - q.league_tpar)
        q["d_rel_3pa36"] = q.d_tpa36 - (q[f"league_3pa36_{k}"] - q.league_3pa36)
        before = (q.r_tp + .1 * q.r_oiq) / 110
        after_tp_only = (q[f"r_tp_{k}"] + .1 * q.r_oiq) / 110
        # Tendency fixed at one. This isolates the algorithm's branch probability
        # with only the player's three-point rating changed.
        q["p_change_tp_only"] = map_three(after_tp_only, 1) - map_three(before, 1)
        for (arm, b, period), x in q.groupby(["arm", "age_band", "period"], observed=True):
            for mode, z in (("all", x), ("same_team", x[x.same_team])):
                rows.append({
                    "arm": arm, "age_band": b, "period": period, "horizon": horizon, "stratum": mode,
                    "n": len(z), "raw_tpar_change": z.d_tpar.mean(),
                    "mean_rel_tpar": z.d_rel_tpar.mean(), "sd_rel_tpar": z.d_rel_tpar.std(),
                    "p10_rel_tpar": z.d_rel_tpar.quantile(.1), "p90_rel_tpar": z.d_rel_tpar.quantile(.9),
                    "rel_tpar_gain10pp": (z.d_rel_tpar >= .10).mean(),
                    "rel_3pa36_gain2": (z.d_rel_3pa36 >= 2).mean(),
                    "mean_rel_3pa36": z.d_rel_3pa36.mean(),
                    "rating_only_delta_branch": z.p_change_tp_only.mean(),
                })
    put(pd.DataFrame(rows), out, "three_point_role_diagnostics")


def exposure(sim, nba, trace, out):
    d = sim[sim.season.eq(sim.draft_year + 1) & sim.draft_year.eq(sim.start) & sim.real]
    entry = d[["arm", "league", "start", "pid", "slug", "season", "gp", "mp82", "mpg",
               "bpm", "draft_round", "draft_pick", "tid_pre", "injury_scheduled_days"]]
    keys = [*GROUP, "season"]
    grow = trace[trace.season.eq(trace.start + 1)]
    metrics = ["age", "beforeOvr", "afterOvr", "d_ovr", "d_oiq", "d_diq", "d_endu",
               "d_ins", "d_fg", "d_spd", "d_tp", "d_pss"]
    entry = entry.merge(grow[[*keys, *metrics]], on=keys, how="left", validate="one_to_one")
    n = nba[["slug", "season", "gp", "mp82", "mpg", "bpm"]].rename(columns={k: f"nba_{k}" for k in ("gp", "mp82", "mpg", "bpm")})
    entry = entry.merge(n, on=["slug", "season"], how="left", validate="many_to_one")
    put(entry, out, "first_rookie_season")
    join = ["league", "start", "slug", "season"]
    keep = [k for k in ["mp82", "gp", "bpm", "tid_pre", "injury_scheduled_days", *metrics] if k != "age"]
    old = entry[entry.arm == "OLD"][join + keep].rename(columns={k: "old_" + k for k in keep})
    c = entry[entry.arm.eq("PD9U")].merge(old, on=join, validate="one_to_one")
    c["common_input"] = c.beforeOvr == c.old_beforeOvr
    c["no_long_injury"] = (c.injury_scheduled_days < 30) & (c.old_injury_scheduled_days < 30)
    c["nba_baseline"] = c.nba_mp82.fillna(0)
    for k in ["mp82", "d_ovr", "d_oiq", "d_diq", "d_endu", "d_ins", "d_fg", "d_spd", "d_tp", "d_pss"]:
        c[f"pd9u_minus_old_{k}"] = c[k] - c[f"old_{k}"]
    c["baseline_ovr_band"] = pd.cut(c.beforeOvr, [0, 39, 49, 59, 100])
    put(c, out, "matched_first_rookie_season")
    rows = []
    for subset, represented in {
        "all_matched_inputs": c[c.common_input], "same_input_no_long_injury": c[c.common_input & c.no_long_injury],
    }.items():
        for (start, b), x in represented.groupby(["start", "baseline_ovr_band"], observed=True):
            rows.append({"subset": subset, "start": start, "baseline_ovr": str(b), "n": len(x),
                         "old_mp82": x.old_mp82.mean(), "pd9u_mp82": x.mp82.mean(),
                         "nba_mp82": x.nba_baseline.mean(), "old_used": (x.old_mp82 >= 750).mean(),
                         "pd9u_used": (x.mp82 >= 750).mean(), "nba_used": (x.nba_baseline >= 750).mean(),
                         **{k: x[k].mean() for k in c if k.startswith("pd9u_minus_old_")}})
    put(pd.DataFrame(rows), out, "rookie_exposure_diagnostics")


def bounds(sim, trace, out):
    d = trace.copy()
    d["match"] = d["prior_damage"] | d.locked
    d["group"] = pd.cut(d.age, [18, 22, 26, 27, 28, 31, 35, 40, 55])
    d["d_or_i_mid"] = d.d_fg.abs() >= 8
    d["d_or_i_post"] = d.d_ins.abs() >= 8
    d["d_or_i_handle"] = d.d_drb.abs() >= 8
    d["d_or_i_rim"] = d.d_dnk.abs() >= 8
    d["technical_8"] = d[["d_or_i_mid", "d_or_i_post", "d_or_i_handle", "d_or_i_rim"]].any(axis=1)
    mean = d[~d["match"]].groupby(["arm", "group"], observed=True).agg(
        n=("pid", "count"), large_mid=("d_or_i_mid", "mean"), large_post=("d_or_i_post", "mean"),
        large_handle=("d_or_i_handle", "mean"), large_rim=("d_or_i_rim", "mean"),
        any_large=("technical_8", "mean"), at_least_one_positive=("d_fg", lambda x: (x >= 8).mean()),
        negative_mid=("d_fg", lambda x: (x <= -8).mean()),
    ).reset_index()
    put(mean, out, "healthy_large_rating_swings")
    joined = d[~d["match"]].merge(
        sim[[*GROUP, "season", "injury_rating_drop", "name", "mp82", "mpg", "bpm",
             "plays36", "tpa36", "fgaMidRange", "fgMidRange", "r_fg"]],
        on=[*GROUP, "season"], how="left", suffixes=("", "_new"), validate="one_to_one",
    )
    s = sim.copy()
    s["season"] += 1
    joined = joined.merge(s[[*GROUP, "season", "mp82", "bpm", "plays36", "tpa36", "fgaMidRange", "fgMidRange"]],
                          on=[*GROUP, "season"], how="left", suffixes=("", "_prior"), validate="one_to_one")
    names = "bpm plays36 tpa36".split()
    for k in names:
        joined["delta_" + k] = joined[k] - joined[k + "_prior"]
    joined["mid_pct_delta"] = joined.fgMidRange / joined.fgaMidRange - joined.fgMidRange_prior / joined.fgaMidRange_prior
    z = joined[joined.age.between(23, 30) & (joined.mp82 >= 1500) & (joined.mp82_prior >= 1500)]
    put(z[z.technical_8 | (z.d_tp <= -8) | (z.d_tp >= 8)], out, "individual_large_swings")
    put(z.groupby(["arm", "technical_8"], as_index=False).agg(
        n=("pid", "count"), mean_midchance_delta=("mid_pct_delta", "mean"),
        std_bpm_change=("delta_bpm", "std"), std_plays36_change=("delta_plays36", "std"),
        std_tpa36_change=("delta_tpa36", "std"), mean_ovr_change=("d_ovr", "mean"),
    ), out, "large_swings_game_outcomes")


def holdout_2026(sim, study, out):
    g = pd.read_parquet(study / "data" / "nba_gamelog_seasons.parquet")
    real = g[g.season.eq(2026) & g.slug.notna()].copy()
    rows = []
    for arm, x in [("NBA", real)] + [(k, d) for k, d in sim[sim.season.eq(2026) & sim.gp.gt(0)].groupby("arm")]:
        total = x["min"].sum()
        rows.append({"arm": arm, "player_seasons": len(x), "threes_share": x.tpa.sum() / x.fga.sum(),
                     "ftp": x.ft.sum() / x.fta.sum(), "young_share": x.loc[x.age <= 22, "min"].sum() / total,
                     "age_35_share": x.loc[x.age >= 35, "min"].sum() / total})
    put(pd.DataFrame(rows), out, "nba_2026_box_check")


def long_careers(sim, nba, out):
    rows = []
    data = sim[sim.opening_roster & sim.real].copy()
    seasons = {slug: d.set_index("season") for slug, d in nba.groupby("slug")}
    matched_openers = (data[data.season.eq(data.start) & data.mp82.ge(500)]
                       .groupby(["league", "pid"]).arm.nunique().eq(2))
    matched_openers = set(matched_openers[matched_openers].index)
    for (arm, league), d in data.groupby(["arm", "league"]):
        start = int(d.start.iloc[0])
        world = {pid: x.set_index("season") for pid, x in d.groupby("pid")}
        origin = d[d.season.eq(start) & d.pid.map(lambda pid: (league, pid) in matched_openers)]
        rows_for_world = []
        for p in origin.itertuples(index=False):
            real = seasons.get(p.slug)
            if real is None or start not in real.index or real.loc[start, "mp82"] < 500:
                continue
            for horizon in (5, 8, 10):
                end = start + horizon - 1
                a = world[p.pid].reindex(range(start, end + 1))
                b = real.reindex(range(start, end + 1))
                for label, x in ((arm, a), ("NBA", b)):
                    if (label == "NBA" and end > int(nba.season.max())):
                        continue
                    peak = x[x.mp82.ge(1000)].bpm
                    rows_for_world.append({
                        "initial_age": p.age, "pid": p.pid, "horizon": horizon, "world": label,
                        "season0_pos": p.pos, "last_regular": bool(x.mp82.iloc[-1] >= 750),
                        "seasons_played": int(x.gp.gt(0).sum()), "max_82min": x.mp82.max(),
                        "seasons_750": int(x.mp82.ge(750).sum()), "total_mp82": x.mp82.sum(),
                        "last_has_play": bool(x.gp.iloc[-1] > 0),
                        "peak_bpm": peak.max(),
                        "peak_offset": peak.idxmax() - start if len(peak) else np.nan,
                    })
        z = pd.DataFrame(rows_for_world)
        z["start_age"] = pd.cut(z.initial_age, [17, 23, 28, 33, 48])
        for (label, h, band), x in z.groupby(["world", "horizon", "start_age"], observed=True):
            rows.append({"arm": label, "compared_with": arm, "start": start, "league": league,
                         "horizon": h, "start_age": str(band), "n": len(x),
                         "last_rotation": x.last_regular.mean(), "last_appearance": x.last_has_play.mean(),
                         "avg_play_seasons": x.seasons_played.mean(), "avg_rotation_seasons": x.seasons_750.mean(),
                         "avg_total_mp82": x.total_mp82.mean(), "median_peak_bpm": x.peak_bpm.median(),
                         "median_peak_offset": x.peak_offset.median()})
    put(pd.DataFrame(rows), out, "career_horizons")


def audit_population(sim, trace, out):
    players = sim[(sim.gp.gt(0)) & sim.season.lt(sim.start + 10)]
    injury = players.groupby(["arm", "league"], as_index=False).agg(
        player_seasons=("pid", "count"), recorded_injuries=("injury_count", "mean"),
        scheduled_injury_days=("injury_scheduled_days", "mean"),
        permanent_drop=("injury_rating_drop", "mean"), generated_players=("real", lambda x: (~x).sum()),
    )
    put(injury, out, "separation_receipt")
    t = trace[trace.season.eq(trace.start + 1)].copy()
    first_rookies = sim[sim.season.eq(sim.start + 1) & sim.draft_year.eq(sim.start) & sim.real]
    t = t.merge(first_rookies[[*GROUP, "season", "slug"]], on=[*GROUP, "season"], validate="one_to_one")
    k = ["league", "season", "slug"]
    ratings = [c for c in t if c.startswith("r_")]
    old = t[t.arm.eq("OLD")][k + ratings].rename(columns={c: "old_" + c for c in ratings})
    paired = t[t.arm.eq("PD9U")].merge(old, on=k, validate="one_to_one")
    paired["equal_raw"] = (
        paired[ratings].to_numpy() == paired[["old_" + c for c in ratings]].to_numpy()
    ).all(axis=1)
    put(paired.groupby("league", as_index=False).agg(
        paired_real_rookies=("pid", "count"), identical_pre_growth=("equal_raw", "sum"),
    ), out, "matched_first_rookie_rating_receipt")


def veteran_exits(frame, out):
    cols = ["mp82", "gp", "tid_pre"]
    d = consecutive(frame, cols)
    d = d[d.season.lt(d.max_game_season) & d.age.ge(31)].copy()
    d["exit_age"] = pd.cut(d.age, [30, 32, 34, 36, 40, 50])
    rows = []
    for threshold in (750, 1000, 1500):
        for (arm, age), x in d[d.mp82.ge(threshold)].groupby(["arm", "exit_age"], observed=True):
            no_games = x.gp_1.fillna(0).eq(0)
            records = x.get("retired", pd.Series(np.nan, index=x.index))
            rows.append({"arm": arm, "age": str(age), "mp82": threshold, "n": len(x),
                         "no_appearance_next": no_games.mean(),
                         "under_750_next": (x.mp82_1.fillna(0) < 750).mean(),
                         "retired_by_next": (records.le(x.season + 1)).mean() if arm != "NBA" else np.nan,
                         "rostered_preseason_no_game": (x.tid_pre_1.ge(0) & no_games).mean()
                         if arm != "NBA" else np.nan})
    put(pd.DataFrame(rows), out, "veteran_exit_check")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--study", type=Path, default=REPO / "analysis/player-aging-calibration")
    parser.add_argument("--out", type=Path, default=HERE / "tables")
    args = parser.parse_args()
    sim = pd.read_parquet(args.out / "sim_player_seasons.parquet")
    trace = pd.read_csv(args.out / "offseason_transitions.csv")
    nba = box_rates(nba_frame(args.study))
    frame = pd.concat([sim[sim.season.between(2011, 2025)], nba[nba.season.between(2011, 2025)]], ignore_index=True)
    frame["age_band"] = bands(frame.age)
    transition_shots(frame, args.out)
    three_role(frame, args.out)
    exposure(sim, nba, trace, args.out)
    bounds(sim, trace, args.out)
    holdout_2026(sim, args.study, args.out)
    long_careers(sim, nba, args.out)
    audit_population(sim, trace, args.out)
    frame.loc[frame.arm.ne("NBA"), "max_game_season"] = frame.loc[
        frame.arm.ne("NBA"), "max_game_season"
    ].clip(upper=int(nba.season.max()))
    veteran_exits(frame, args.out)


if __name__ == "__main__":
    main()
