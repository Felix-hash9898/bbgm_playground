"""Run the longitudinal and attribution checks on the verified acceptance panel."""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from audit import HERE, GROUP, RATINGS, bands, box_rates, consecutive, nba_frame, put
from validate import REPO, load_verified

FOCUS_STATS = ["bpm", "plays36", "tpa36", "tpar", "ft_pct", "ts", "ast36", "orb36", "blk36"]


def rank_summary(cells, probes, out):
    results = []
    for identity, probe in sorted(probes.items()):
        base = cells[identity]
        bd = pd.DataFrame(base["openingAbility"], columns=base["openingAbilityKeys"]).set_index("pid")
        pd9u = pd.DataFrame(probe["openingAbility"], columns=probe["openingAbilityKeys"]).set_index("pid")
        assert set(bd.index) == set(pd9u.index)
        assert bd.srID.equals(pd9u.srID)
        for role, d in {"on_roster": bd.tid >= 0, "free_agent": bd.tid == -1, "undrafted": bd.tid == -2}.items():
            a, b = bd[d], pd9u[d]
            if a.empty:
                continue
            delta = b.pot - a.pot
            rating_changed = a.ratings != b.ratings
            generated_classes = a.loc[rating_changed & a.srID.isna(), "draftYear"].unique()
            results.append({
                "start": identity[0], "seed": identity[1], "status": role,
                "n": len(a), "ratings_changed": int(rating_changed.sum()),
                "real_ratings_changed": int((rating_changed & a.srID.notna()).sum()),
                "affected_generated_classes": " ".join(str(j) for j in sorted(generated_classes)),
                "ovr_changed": int((a.ovr != b.ovr).sum()), "tid_changed": int((a.tid != b.tid).sum()),
                "fuzz_changed": int((a.fuzz != b.fuzz).sum()),
                "pot_changed": int((delta != 0).sum()), "pot_mean_delta": delta.mean(),
                "pot_abs_ge5": (delta.abs() >= 5).sum(), "pot_abs_med": delta.abs().median(),
                "young_n": (a.season - a.born <= 25).sum(),
                "n_young_pot_changed": ((a.season - a.born <= 25) & (delta != 0)).sum(),
            })
    put(pd.DataFrame(results), out, "opening_model_difference")


def persist_native(trace, out):
    d = trace[~trace.locked & ~trace.prior_damage].copy()
    features = [f"d_{k}" for k in ("stre", "spd", "jmp", "endu", "ft", "tp", "pss", "oiq", "diq", "ins", "dnk", "fg", "drb", "reb", "ovr")]
    d["block_age"] = d.age + 1
    d["band"] = pd.cut(d.block_age, [19, 24, 29, 34, 49])
    for offset in (1, 2, 3):
        d = consecutive(d, features, offset)
    rows = []
    for (arm, band), x in d.groupby(["arm", "band"], observed=True):
        for k in features:
            q = x[["block_age", k, k + "_1", k + "_2", k + "_3"]].dropna().copy()
            q["a"] = q[k] + q[k + "_1"]
            q["b"] = q[k + "_2"] + q[k + "_3"]
            adj = q[["a", "b"]] - q.groupby("block_age")[["a", "b"]].transform("mean")
            rows.append({"arm": arm, "middle_age": str(band), "key": k[2:], "n": len(q),
                         "r_disjoint_2year": adj.a.corr(adj.b), "sd_block": adj.a.std(),
                         "sd_total4": (adj.a + adj.b).std()})
    put(pd.DataFrame(rows), out, "multiyear_rating_persistence")


def persist_performance(frame, out):
    columns = ["mp82", "first_team", "last_team", "n_teams", "fta", *FOCUS_STATS]
    data = frame[frame.mp82 >= 750].copy()
    for offset in (1, 2, 3):
        data = consecutive(data, columns, offset)
    rows = []
    for threshold in (750, 1500):
        eligible = data[[f"mp82_{o}" for o in (1, 2, 3)]].ge(threshold).all(axis=1) & (data.mp82 >= threshold)
        d = data[eligible].copy()
        d["middle_age"] = pd.cut(d.age + 1, [19, 24, 29, 34, 49])
        d["stable_team"] = (d[["n_teams", "n_teams_1", "n_teams_2", "n_teams_3"]] == 1).all(axis=1) & (
            d[["last_team", "last_team_1", "last_team_2", "last_team_3"]].nunique(axis=1) == 1)
        for (arm, b), x in d.groupby(["arm", "middle_age"], observed=True):
            for k in FOCUS_STATS:
                y = x.copy()
                if k == "ft_pct":
                    y = y[y[["fta", "fta_1", "fta_2", "fta_3"]].ge(100).all(axis=1)].copy()
                q = y[["age", "stable_team", k, k + "_1", k + "_2", k + "_3"]].dropna().copy()
                q["a"] = q[k + "_1"] - q[k]
                q["b"] = q[k + "_3"] - q[k + "_2"]
                adj = q[["a", "b"]] - q.groupby("age")[["a", "b"]].transform("mean")
                stable = adj[q.stable_team]
                rows.append({"arm": arm, "middle_age": str(b), "metric": k, "mp82": threshold,
                             "n": len(q), "r": adj.a.corr(adj.b) if len(adj) > 3 else np.nan,
                             "n_stable": len(stable),
                             "r_stable": stable.a.corr(stable.b) if len(stable) > 3 else np.nan})
    put(pd.DataFrame(rows), out, "multiyear_box_persistence")


def role_mobility(frame, out):
    base = frame[(frame.start.isna() | frame.real) & (frame.season <= 2024) & (frame.mp82 >= 750)].copy()
    obs = frame[(frame.start.isna() | frame.real) & (frame.mp82 > 0)].copy()
    rates = ["mp82", "tpa36", "tpar", "plays36", "bpm", "ast36", "blk36", "gp"]
    obs = obs[[*GROUP, "season", *rates]]
    for offset in (1, 2, 3):
        shifted = obs.assign(season=obs.season - offset)
        base = base.merge(shifted, on=[*GROUP, "season"], how="left", suffixes=("", f"_{offset}"),
                          validate="one_to_one")
    shots = [(0, 2), (2, 5), (5, 20)]
    rows = []
    mark = base.season <= 2022
    for (arm, band), x in base[mark].groupby(["arm", "age_band"], observed=True):
        for lower, upper in shots:
            z = x[(x.tpa36 >= lower) & (x.tpa36 < upper)]
            e = z[z.mp82_3 >= 750]
            rows.append({
                "arm": arm, "age_band": band, "origin_3pa36": f"{lower}–{upper}",
                "all": len(z), "no_games_after3": z.gp_3.isna().mean(),
                "reached_750_after3": (z.mp82_3 >= 750).mean(), "regulars_after3": len(e),
                "mean_d_3pa36": (e.tpa36_3 - e.tpa36).mean(),
                "large_3pa_rise": (e.tpa36_3 - e.tpa36 >= 2).mean(),
                "large_3pa_fall": (e.tpa36_3 - e.tpa36 <= -2).mean(),
                "d_3pa_share_ge10pp": (e.tpar_3 - e.tpar >= .10).mean(),
                "mean_d_plays36": (e.plays36_3 - e.plays36).mean(),
            })
    put(pd.DataFrame(rows), out, "role_change_three_seasons")

    rows = []
    base["baseline_bpm"] = pd.cut(base.bpm, [-100, -2, 0, 2, 100])
    for (arm, band, tier), z in base.groupby(["arm", "age_band", "baseline_bpm"], observed=True):
        rows.append({"arm": arm, "age_band": band, "base_bpm": str(tier), "origin_n": len(z),
                     "no_games_next": z.gp_1.isna().mean(), "rotation_next": (z.mp82_1 >= 750).mean(),
                     "high_min_next": (z.mp82_1 >= 1500).mean(),
                     "mean_age": z.age.mean(), "mp82_initial_mean": z.mp82.mean()})
    put(pd.DataFrame(rows), out, "role_retention")


def mapping(frame, trace, out):
    sim = frame[frame.arm != "NBA"].copy()
    obs = sim.drop(columns=["age"]).merge(trace[[*GROUP, "season", "age", "locked", "prior_damage"]],
                  on=[*GROUP, "season"], how="inner", validate="one_to_one")
    obs = obs[~obs.locked & ~obs.prior_damage & ~obs.injury_rating_drop & (obs.mp82 >= 750)].copy()
    specifications = {
        "x_ftp": ({"ft": 1}, "ft_pct", "fta"),
        "x_3p": ({"tp": 1, "oiq": .1}, "tp_pct", "tpa"),
        "x_3pshare": ({"tp": 1, "oiq": .1}, "tpar", "fga"),
        "x_usage": ({"ins": 1.5, "dnk": 1, "fg": 1, "tp": 1, "spd": .5,
                     "hgt": .5, "drb": .5, "oiq": .5}, "plays36", None),
        "x_pass": ({"pss": 1, "drb": .4, "oiq": .5}, "ast36", None),
        "x_block": ({"hgt": 2.5, "jmp": 1.5, "diq": .5}, "blk36", None),
        "x_steal": ({"spd": 1, "diq": 2}, "stl36", None),
        "x_orb": ({"hgt": 1.7, "stre": .9, "jmp": .9, "reb": 2, "oiq": .25, "spd": .2}, "orb36", None),
        "x_drb": ({"hgt": 1.9, "stre": .5, "jmp": .25, "reb": 2, "oiq": .8, "diq": .6}, "drb36", None),
        "x_endu": ({"endu": 1}, "mpg", None),
        "x_paint": ({"hgt": 1, "stre": .6, "ins": 1, "spd": .2, "oiq": .4}, "fg2_pct", "fga"),
    }
    cols = ["n_teams", "last_team"]
    for x, (weights, outcome, count) in specifications.items():
        obs[x] = sum(obs["r_" + k] * weight for k, weight in weights.items()) / sum(weights.values())
        cols.extend(k for k in (x, outcome, count) if k and k not in cols)
    result = consecutive(obs, cols)
    result = result[(result.n_teams == 1) & (result.n_teams_1 == 1) &
                    (result.last_team == result.last_team_1)]
    rows = []
    for (arm, band), df in result.groupby(["arm", "age_band"], observed=True):
        for key, (_, outcome, count) in specifications.items():
            e = df[(df[count] >= 100) & (df[count + "_1"] >= 100)] if count else df
            a = e[key + "_1"] - e[key]
            b = e[outcome + "_1"] - e[outcome]
            n = (a.notna() & b.notna()).sum()
            slope = np.cov(a[b.notna()], b[b.notna()])[0, 1] / a[b.notna()].var() if n > 3 and a[b.notna()].var() > 0 else np.nan
            rows.append({"arm": arm, "age_band": band, "composite": key[2:], "performance": outcome,
                         "n": n, "r": a.corr(b) if n > 3 else np.nan, "slope": slope})
    put(pd.DataFrame(rows), out, "rating_game_link")


def potential(sim, out):
    eligible = sim[(sim.age.between(19, 26)) & (sim.season > sim.start)
                   & (sim.season + 29 - sim.age <= sim.start + 10) & sim.pot.notna()].copy()
    rows = []
    for (_, _, _), x in eligible.groupby(GROUP):
        x = x.sort_values("season")
        # One earliest candidate-native, post-opening forecast per player/world.
        p = x.iloc[0]
        rows.append(p)
    d = pd.DataFrame(rows)
    limits = sim[sim.age <= 29].groupby(GROUP)["age"].max()
    visited = sim[sim.age <= 29].set_index(GROUP)
    values = []
    for _, p in d.iterrows():
        key = tuple(p[k] for k in GROUP)
        x = visited.loc[[key]]
        observed = x[x.season >= p.season]
        maximum = observed.ovr.max()
        values.append({"arm": p.arm, "league": p.league, "age": p.age, "real": p.real,
                       "initial_ovr": p.ovr, "displayed_pot": p.pot,
                       "observed_max": maximum, "through_29": limits[key] >= 29,
                       "exceeded": maximum > p.pot, "reached": maximum >= p.pot})
    z = pd.DataFrame(values)
    z["band"] = pd.cut(z.age, [18, 22, 26])
    z["max_minus_pot"] = z.observed_max - z.displayed_pot
    put(z.groupby(["arm", "band", "through_29"], as_index=False, observed=True).agg(
        n=("age", "count"), reached=("reached", "mean"), exceeded=("exceeded", "mean"),
        median_error=("max_minus_pot", "median"), mean_ovr0=("initial_ovr", "mean"),
    ), out, "potential_check")


def paired_cells(frame, out):
    comp = frame[(frame.season <= 2025) & (frame.gp > 0)].copy()
    comp["after_open"] = comp.start.isna() | (comp.season > comp.start)
    rows = []
    for (arm, league), d in comp.groupby(["arm", "league"]):
        for year, z in d.groupby("season"):
            total = z["min"].sum()
            rows.append({"arm": arm, "league": league, "season": year, "n_players": len(z),
                         "n_regulars": (z.mp82 >= 750).sum(),
                         "min_share_age22": z.loc[z.age <= 22, "min"].sum() / total,
                         "min_share_age35": z.loc[z.age >= 35, "min"].sum() / total,
                         "pts_per48": 240 * z.pts.sum() / total,
                         "3p_share": z.tpa.sum() / z.fga.sum(), "ftp": z.ft.sum() / z.fta.sum(),
                         "3pp": z.tp.sum() / z.tpa.sum(), "bpm_players_sd": z.loc[z.mp82 >= 750, "bpm"].std()})
    put(pd.DataFrame(rows), out, "league_context")
    young = comp[comp.after_open & (comp.age <= 25) & (comp.mp82 >= 1000)]
    x = consecutive(young, ["bpm", "last_team", "n_teams", "mp82", "plays36", "tpa36", "tpar", "ts"])
    x = x[x.mp82_1.notna()].copy()
    x["same_team"] = (x.last_team == x.last_team_1) & (x.n_teams == 1) & (x.n_teams_1 == 1)
    cols = ["bpm", "plays36", "tpa36", "tpar", "ts"]
    for k in cols:
        x["d_" + k] = x[k + "_1"] - x[k]
    rows = []
    for (arm, league), z in x.groupby(["arm", "league"]):
        for k in cols:
            change = z["d_" + k]
            rows.append({"arm": arm, "league": league, "metric": k, "n": len(z), "avg": change.mean(),
                         "sd": change.std(), "p90_p10": change.quantile(.9) - change.quantile(.1),
                         "sd_same_team": change[z.same_team].std()})
    put(pd.DataFrame(rows), out, "young_game_variability_by_cell")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("artifacts", type=Path)
    cli.add_argument("commit")
    cli.add_argument("--git", type=Path, default=REPO)
    cli.add_argument("--study", type=Path, default=REPO / "analysis/player-aging-calibration")
    cli.add_argument("--out", type=Path, default=HERE / "tables")
    args = cli.parse_args()
    sim = pd.read_parquet(args.out / "sim_player_seasons.parquet")
    traces = pd.read_csv(args.out / "offseason_transitions.csv")
    nba = box_rates(nba_frame(args.study))
    frame = pd.concat([sim[sim.season.between(2011, 2025)], nba[nba.season.between(2011, 2025)]], ignore_index=True)
    frame["age_band"] = bands(frame.age)
    cells, probes, _ = load_verified(args.artifacts, args.git, args.commit)
    rank_summary(cells, probes, args.out)
    persist_native(traces, args.out)
    persist_performance(frame, args.out)
    role_mobility(frame, args.out)
    mapping(frame, traces, args.out)
    potential(sim, args.out)
    paired_cells(frame, args.out)


if __name__ == "__main__":
    main()
