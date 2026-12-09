"""Summarize verified native leagues and the real NBA player-season panel."""

from __future__ import annotations

import argparse
from collections import defaultdict
from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd

from validate import HERE, RATINGS, REPO, load_verified

BOX = ("gp gs min pts fg fga tp tpa ft fta orb drb ast tov stl blk pf"
       " fgAtRim fgaAtRim fgLowPost fgaLowPost fgMidRange fgaMidRange ows dws").split()
ADV = ("obpm", "dbpm")
AGE_BANDS = (18, 22, 25, 28, 31, 34, 37, 50)
GROUP = ["arm", "league", "pid"]
METRICS = ["mp82", "mpg", "plays36", "pts36", "ts", "bpm", "tpa36", "tpar",
           "ast36", "tov36", "orb36", "drb36", "stl36", "blk36", "fta36", "ft_pct",
           "tp_pct", "fg2_pct", "rim_share", "mid_share", "pm48"]
# These names were chosen from opening-age and playing-style coverage.
CASES = {
    2011: [
        "Stephen Curry", "James Harden", "LeBron James", "Tim Duncan", "Rajon Rondo",
        "Kyle Korver", "DeAndre Jordan", "Greg Oden", "Kawhi Leonard", "Klay Thompson",
        "Jimmy Butler", "Isaiah Thomas", "Jan Veselý", "Chandler Parsons",
    ],
    2016: [
        "Giannis Antetokounmpo", "Nikola Jokić", "Kristaps Porziņģis", "J.J. Redick",
        "Chris Paul", "Andre Roberson", "Dwight Howard", "Lou Williams", "Ben Simmons",
        "Jamal Murray", "Brandon Ingram", "Malcolm Brogdon", "Pascal Siakam",
        "Dragan Bender", "Fred VanVleet",
    ],
    2018: [
        "LeBron James", "James Harden", "Stephen Curry", "Marc Gasol", "Vince Carter",
        "Brook Lopez", "Robert Covington", "J.J. Redick", "Lonzo Ball", "Derrick Rose",
        "Jayson Tatum", "Luka Dončić", "Shai Gilgeous-Alexander", "Trae Young",
        "Jaren Jackson Jr.", "Mikal Bridges", "Deandre Ayton", "Jalen Brunson",
        "Mitchell Robinson", "Kevin Knox", "Duncan Robinson",
    ],
}


def bands(age):
    labels = [f"{lo + 1}–{hi}" for lo, hi in zip(AGE_BANDS[:-1], AGE_BANDS[1:])]
    return pd.cut(age, AGE_BANDS, labels=labels)


def put(df, out, name):
    df.to_csv(out / f"{name}.csv", index=False, float_format="%.5f")


def division(n, d):
    return n / d.where(d > 0)


def native_frames(audits):
    players, transitions, prospects = [], [], []
    for (start, seed, arm), payload in audits.items():
        cell = {"arm": arm, "start": start, "seed": seed, "league": f"{start}-{seed}"}
        snapshots = {
            snap["season"]: {row[0]: row for row in snap["market"]}
            for snap in payload["snapshots"]
        }
        snapshots[start] = {row[0]: row for row in payload["openingMarket"]}
        games = {
            snap["season"] - 1: np.median([row[1] + row[2] for row in snap["teamRecords"]])
            for snap in payload["snapshots"]
        }
        player_index = {p["pid"]: p for p in payload["players"]}
        growth = {}
        basis = {}
        for raw in payload["openingAbility"]:
            row = dict(zip(payload["openingAbilityKeys"], raw, strict=True))
            basis[row["pid"]] = row
        for trace in payload["developmentTrace"]:
            row = dict(zip(payload["developmentTraceKeys"], trace, strict=True))
            growth[row["pid"], row["season"]] = row
            p = player_index[row["pid"]]
            changes = {
                "d_" + k: y - x for k, x, y in zip(RATINGS, row["before"], row["after"], strict=True)
            }
            attr = {key: value for key, value in row.items()
                    if key not in {"before", "after", "firstPriorRatings"}}
            transitions.append({
                **cell, **attr, **changes, "d_ovr": row["afterOvr"] - row["beforeOvr"],
                "prior_damage": row["firstPriorRatings"] is not None and row["firstPriorRatings"] != row["before"],
                "real": p["real"], "name": p["firstName"] + " " + p["lastName"],
                **dict(zip(("r_" + k for k in RATINGS), row["before"], strict=True)),
            })

        for d in payload["draftClasses"]:
            for p in d["prospects"]:
                prospects.append({
                    **cell, "draft_year": d["season"], "pid": p["pid"], "slug": p["srID"],
                    "real": p["real"], "name": p["firstName"] + " " + p["lastName"],
                    "born": p["born"], "draft_ovr": p["ratings"]["ovr"],
                    "draft_pot": p["ratings"]["pot"],
                })
        for p in payload["players"]:
            pid = p["pid"]
            by_year = defaultdict(list)
            injuries = defaultdict(list)
            ratings = defaultdict(list)
            for stat in p["stats"]:
                if start <= stat["season"] < start + 10 and stat["gp"] > 0:
                    by_year[stat["season"]].append(stat)
            for injury in p["injuries"]:
                injuries[injury["season"]].append(injury)
            for rating in p["ratings"]:
                ratings[rating["season"]].append(rating)
            original = basis.get(pid)
            began_rostered = original is not None and original["tid"] >= 0
            for year in range(start, start + 11):
                played = by_year[year]
                old = original if year == start else None
                trace = growth.get((pid, year))
                roster = snapshots[year].get(pid)
                if not (played or roster or trace):
                    continue
                best_rating = next((r for r in ratings[year] if r["injuryIndex"] is None), None)
                value = old or best_rating
                r = (
                    trace["after"] if trace is not None else
                    old["ratings"] if old else
                    [best_rating[k] for k in RATINGS] if best_rating else
                    [np.nan] * len(RATINGS)
                )
                totals = {k: sum(s[k] for s in played) for k in BOX}
                for k in ADV:
                    totals[k] = np.average([s[k] for s in played], weights=[s["min"] for s in played]) if totals["min"] else np.nan
                injured = injuries[year]
                players.append({
                    **cell, **totals, **dict(zip(("r_" + k for k in RATINGS), r, strict=True)),
                    "pid": pid, "slug": p["srID"], "real": p["real"],
                    "name": p["firstName"] + " " + p["lastName"], "born": p["born"],
                    "season": year, "age": year - p["born"], "max_game_season": start + 9,
                    "team_games": games.get(year, np.nan), "n_teams": len({s["tid"] for s in played}),
                    "first_team": played[0]["tid"] if played else None,
                    "last_team": played[-1]["tid"] if played else None,
                    "pos": value["pos"] if value else None,
                    "ovr": trace["afterOvr"] if trace else value["ovr"] if value else np.nan,
                    "pot": trace["afterPot"] if trace else value["pot"] if value else np.nan,
                    "tid_pre": roster[1] if roster else None, "opening_roster": began_rostered,
                    "draft_year": p["draft"]["year"], "draft_pick": p["draft"]["pick"],
                    "draft_round": p["draft"]["round"], "retired": p["retiredYear"],
                    "injury_count": len(injured), "injury_scheduled_days": sum(i["games"] for i in injured),
                    "injury_rating_drop": any(i["ovrDrop"] > 0 for i in injured)
                    or any(r["injuryIndex"] is not None for r in ratings[year]),
                })
    return tuple(pd.DataFrame(fr) for fr in (players, transitions, prospects))


def nba_frame(study):
    nba = pd.read_parquet(study / "data" / "nba_player_seasons.parquet")
    nba = nba.rename(columns={"slug": "pid", "bornYear": "born", "draftYear": "draft_year",
                              "draftPick": "draft_pick", "draftRound": "draft_round"})
    nba = nba.assign(arm="NBA", league="NBA", slug=nba.pid, real=True, max_game_season=nba.season.max())
    historic = pd.concat([pd.read_parquet(study / "data" / f"nba_shot_zones{s}.parquet")
                          for s in ("_hist", "")], ignore_index=True)
    zones = {"fga_rim": "fgaAtRim", "fga_mid": "fgaMidRange", "fg_rim": "fgAtRim", "fg_mid": "fgMidRange"}
    nba = nba.merge(
        historic[["slug", "season", *zones]].rename(columns=zones),
        on=["slug", "season"], how="left", validate="one_to_one",
    )
    return nba


def box_rates(frame):
    d = frame.copy()
    d["mp82"] = 82 * division(d["min"], d.team_games)
    d["mpg"] = division(d["min"], d.gp)
    d["ts"] = division(d.pts, 2 * (d.fga + 0.44 * d.fta))
    d["ft_pct"] = division(d.ft, d.fta)
    d["tp_pct"] = division(d.tp, d.tpa)
    d["tpar"] = division(d.tpa, d.fga)
    d["fg2_pct"] = division(d.fg - d.tp, d.fga - d.tpa)
    d["rim_share"] = division(d.fgaAtRim, d.fga)
    d["mid_share"] = division(d.fgaMidRange, d.fga)
    d["bpm"] = d.obpm + d.dbpm
    d["plays"] = d.fga + 0.44 * d.fta + d.tov
    for k in ("pts", "ast", "orb", "drb", "stl", "blk", "tov", "plays", "tpa", "fta"):
        d[k + "36"] = 36 * division(d[k], d["min"])
    d["pm48"] = d.mp82 / (82 * 48)
    d["age_band"] = bands(d.age)
    return d


def summarize_growth(trace, out):
    d = trace[~trace.locked].copy()
    d["age_band"] = bands(d.age)
    rows = []
    for (arm, band), x in d.groupby(["arm", "age_band"], observed=True):
        for k in (*RATINGS, "ovr"):
            y = x["d_" + k]
            rows.append({"arm": arm, "age_band": band, "rating": k, "n": len(y),
                         "mean": y.mean(), "sd": y.std(), "q10": y.quantile(.1), "q90": y.quantile(.9),
                         "positive": (y > 0).mean(), "gain5": (y >= 5).mean(), "loss5": (y <= -5).mean(),
                         "gain8": (y >= 8).mean(), "loss8": (y <= -8).mean(),
                         "low_at_0_after": ((x.get("r_" + k, x.beforeOvr) + y) == 0).mean(),
                         "high_at_100_after": ((x.get("r_" + k, x.beforeOvr) + y) == 100).mean()})
    put(pd.DataFrame(rows), out, "rating_changes")
    rows = []
    for (arm, band), x in d.groupby(["arm", "age_band"], observed=True):
        for a, b in combinations(RATINGS[1:], 2):
            y = x[x[f"r_{a}"].between(15, 85) & x[f"r_{b}"].between(15, 85)]
            cols = [f"d_{a}", f"d_{b}"]
            res = y[cols] - y.groupby("age")[cols].transform("mean")
            rows.append({"arm": arm, "age_band": band, "pair": f"{a}/{b}", "n": len(res),
                         "correlation": res.iloc[:, 0].corr(res.iloc[:, 1])})
    put(pd.DataFrame(rows), out, "rating_correlations")
    put(d.groupby(["arm", "age"], as_index=False).agg(
        n=("d_ovr", "count"), mean_ovr=("d_ovr", "mean"),
        sd_ovr=("d_ovr", "std"), sd_ins=("d_ins", "std"), sd_fg=("d_fg", "std"),
        sd_dribble=("d_drb", "std"), mean_ftp=("d_ft", "mean"),
        mean_tp=("d_tp", "mean"), prior_damage=("prior_damage", "mean"),
    ), out, "rating_by_exact_age")
    d["athletic_gain"] = d[["d_spd", "d_jmp"]].mean(axis=1)
    d["technical_gain"] = d[["d_ins", "d_fg", "d_ft", "d_tp", "d_pss"]].mean(axis=1)
    d["specializes"] = (d.athletic_gain < -1) & (d.technical_gain > 1)
    d["unsettled"] = ((d[["d_ins", "d_fg", "d_dnk", "d_ft", "d_tp", "d_drb"]].abs() >= 8).any(axis=1))
    put(d.groupby(["arm", "age_band"], observed=True, as_index=False).agg(
        n=("pid", "count"), athletic_gain=("athletic_gain", "mean"),
        technical_gain=("technical_gain", "mean"), athletic_down_skill_up=("specializes", "mean"),
        at_least_one_8=("unsettled", "mean"), mean_coaching=("coaching", "mean"),
    ), out, "rating_tradeoffs")


def consecutive(frame, columns, offset=1):
    identifiers = [*GROUP, "season"]
    future = frame[[*identifiers, *columns]].copy()
    future["season"] -= offset
    return frame.merge(future, on=identifiers, how="left", suffixes=("", f"_{offset}"),
                       validate="one_to_one")


def paired_performance(frame, out):
    sample = frame.loc[frame.gp > 0].copy()
    rates = [k for k in METRICS if k not in ("pm48", "mp82", "mpg")]
    weighted = sample.assign(**{k: sample[k] * sample["min"] for k in rates})
    weighted = weighted.groupby(["arm", "league", "season"])[rates].sum(min_count=1)
    denom = sample.groupby(["arm", "league", "season"])[rates].agg(lambda x: x.notna().sum())
    # Shot-zone and percentage fields can be missing. Sum minutes for players
    # with the specific nonmissing rate when building the era baseline.
    weight_columns = sample[rates].notna().mul(sample["min"], axis=0).join(sample[["arm", "league", "season"]])
    totals = weight_columns.groupby(["arm", "league", "season"])[rates].sum()
    baseline = (weighted / totals.where(denom > 0)).add_suffix("_league")
    sample = sample.join(baseline, on=["arm", "league", "season"])
    sample["next_known"] = sample.season < sample.max_game_season
    sample = consecutive(sample, ["mp82", "gp", "last_team", "n_teams", "ft", "fta", "tp", "tpa",
                                  "injury_rating_drop", *[k for k in METRICS if k != "mp82"],
                                  *[k + "_league" for k in rates]])
    sample = sample[sample.next_known].copy()
    for k in METRICS:
        sample["d_" + k] = sample[k + "_1"] - sample[k]
        if k in rates:
            sample["adj_" + k] = sample["d_" + k] - (sample[k + "_league_1"] - sample[k + "_league"])
    sample["same_team"] = (sample.n_teams == 1) & (sample.n_teams_1 == 1) & (sample.last_team == sample.last_team_1)
    sample["no_next_games"] = sample.gp_1.isna()
    sample["no_next_rotation"] = sample.mp82_1.fillna(0) < 750
    rows = []
    for (arm, band), x in sample.groupby(["arm", "age_band"], observed=True):
        for threshold in (750, 1500):
            y = x[x.mp82 >= threshold]
            pair = y[y.mp82_1 >= threshold]
            for metric in METRICS:
                c = "adj_" + metric if metric in rates else "d_" + metric
                z = pair[c].dropna()
                if len(z) == 0:
                    continue
                rows.append({"arm": arm, "age_band": band, "mp82_min": threshold, "metric": metric,
                             "paired_n": len(z), "origin_n": len(y), "mean_change": z.mean(),
                             "sd_change": z.std(), "q10": z.quantile(.1), "q90": z.quantile(.9),
                             "n_same_team": int(pair.same_team.sum()), "mean_same_team": pair.loc[pair.same_team, c].mean(),
                             "no_next_games": y.no_next_games.mean(), "no_next_rotation": y.no_next_rotation.mean()})
    put(pd.DataFrame(rows), out, "box_age_changes")
    return sample


def shooting(sample, out):
    rows = []
    for (arm, band), x in sample.groupby(["arm", "age_band"], observed=True):
        for name, count, made in (("ft_pct", "fta", "ft"), ("tp_pct", "tpa", "tp")):
            for attempts in (60, 100, 200):
                z = x[(x[count] >= attempts) & (x[count + "_1"] >= attempts)]
                if len(z) <= 4:
                    continue
                p = (z[made] + z[made + "_1"]) / (z[count] + z[count + "_1"])
                noise = (p * (1 - p) * (1 / z[count] + 1 / z[count + "_1"])).mean()
                obsvar = z["adj_" + name].var()
                # Correction is an approximation. It assumes independent attempts at a
                # common shooting probability in the two seasons for each player.
                rows.append({"arm": arm, "age_band": band, "metric": name, "attempts_each": attempts,
                             "n": len(z), "mean_raw": z["d_" + name].mean(),
                             "mean_adj": z["adj_" + name].mean(), "mean_adj_same_team": z.loc[z.same_team, "adj_" + name].mean(),
                             "n_same_team": z.same_team.sum(), "sd_obs": obsvar ** .5,
                             "sd_noisecorrected": max(0, obsvar - noise) ** .5,
                             "mean_exposure": ((z[count] + z[count + "_1"]) / 2).mean()})
    put(pd.DataFrame(rows), out, "shooting_changes")


def careers(sim, nba, prospects, out):
    rows = []
    max_nba_year = int(nba.season.max())
    careers_by_slug = {slug: p for slug, p in nba.groupby("slug")}
    no_nba = nba.iloc[0:0]
    for (arm, league), s in sim.groupby(["arm", "league"], observed=True):
        start = int(s.start.iloc[0])
        trajectories = {pid: x.sort_values("season") for pid, x in s.groupby("pid")}
        first = s[s.opening_roster & s.real & (s.season == start)]
        drafts = prospects[(prospects.arm == arm) & (prospects.league == league)]
        cohorts = [
            {"pid": r.pid, "slug": r.slug, "name": r.name, "born": r.born,
             "cohort": "opening_roster", "origin": start, "draft_pot": np.nan, "draft_ovr": np.nan}
            for r in first.itertuples(index=False)
        ]
        cohorts.extend(
            {"pid": r.pid, "slug": r.slug, "name": r.name, "born": r.born,
             "cohort": "historical_draft" if r.real else "generated_draft",
             "origin": r.draft_year + 1, "draft_pot": r.draft_pot, "draft_ovr": r.draft_ovr}
            for r in drafts.itertuples(index=False) if r.draft_year + 5 < start + 10
        )
        for row in cohorts:
            origin = row["origin"]
            x = trajectories.get(row["pid"], s.iloc[0:0])
            x = x[x.season.between(origin, origin + 4)]
            played = x[x.gp > 0]
            qualified = played[played.mp82 >= 1000]
            x0 = x[x.season == origin]
            init = x0.iloc[0] if len(x0) else pd.Series(dtype=float)
            y = careers_by_slug.get(row["slug"], no_nba)
            has_nba = pd.notna(row["slug"]) and origin + 4 <= max_nba_year
            draft_round = y.draft_round.iloc[0] if len(y) else np.nan
            draft_pick = y.draft_pick.iloc[0] if len(y) else np.nan
            y = y[y.season.between(origin, origin + 4)] if has_nba else no_nba
            yref = y[y.mp82 >= 1000]
            rows.append({
                **row, "arm": arm, "league": league, "start": start,
                "age": origin - row["born"], "ovr0": init.get("ovr", np.nan),
                "pot0": init.get("pot", np.nan), "pos": init.get("pos"),
                "mp820": init.get("mp82", 0), "actual_play_years": len(played),
                "rot_years": int((played.mp82 >= 750).sum()), "actual_mp5": played.mp82.sum(),
                "year5_mp82": played.loc[played.season == origin + 4, "mp82"].sum(),
                "peak_bpm": qualified.bpm.max(), "best_ovr": x.ovr.max(),
                "sim_draft_round": x.draft_round.iloc[0] if len(x) else np.nan,
                "real_draft_pick": draft_pick, "real_draft_round": draft_round,
                "nba_matched": has_nba, "nba_play_years": len(y) if has_nba else np.nan,
                "nba_rot_years": (y.mp82 >= 750).sum() if has_nba else np.nan,
                "nba_mp5": y.mp82.sum() if has_nba else np.nan,
                "nba_peak_bpm": yref.bpm.max(),
            })
    put(pd.DataFrame(rows), out, "five_season_careers")


def casebook(sim, nba, out):
    rows = []
    def normalized_names(names):
        return (names.str.normalize("NFKD").str.encode("ascii", errors="ignore")
                .str.decode("ascii").str.lower().str.replace(r"\b(jr|ii|iii)\b", "", regex=True)
                .str.replace(r"[^a-z]", "", regex=True))

    normalized = normalized_names(sim["name"])
    for start, names in CASES.items():
        requested = normalized_names(pd.Series(names))
        selected = sim[(sim.start == start) & normalized.isin(requested)]
        refs = nba[nba.slug.isin(selected.slug) & nba.season.between(start, start + 9)]
        rows.append(selected)
        rows.append(refs.assign(start=start))
    cases = pd.concat(rows, ignore_index=True)
    for k in ("injury_count", "injury_scheduled_days", "injury_rating_drop"):
        cases.loc[cases.arm == "NBA", k] = np.nan
    cols = ["start", "name", "slug", "arm", "seed", "season", "age", "pos", "tid_pre",
            "draft_year", "ovr", "pot", *["r_" + k for k in RATINGS],
            "gp", "mp82", "mpg", "pts36", "bpm", "ts", "tpa36", "tpar", "tp_pct", "ft_pct",
            "ast36", "tov36", "orb36", "drb36", "stl36", "blk36", "fta36", "rim_share",
            "injury_count", "injury_scheduled_days", "injury_rating_drop", "retired"]
    put(cases[cols].sort_values(["start", "name", "arm", "seed", "season"]), out, "individual_seasons")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("artifacts", type=Path)
    cli.add_argument("commit")
    cli.add_argument("--git", type=Path, default=REPO)
    cli.add_argument("--study", type=Path, default=REPO / "analysis/player-aging-calibration")
    cli.add_argument("--out", type=Path, default=HERE / "tables")
    args = cli.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    audits, _, _ = load_verified(args.artifacts, args.git, args.commit)
    sim, trace, prospects = native_frames(audits)
    sim = box_rates(sim)
    nba = box_rates(nba_frame(args.study))
    era_peers = nba[nba.season.between(int(sim.season.min()), int(nba.season.max()))].copy()
    compare = pd.concat([sim[sim.season <= int(nba.season.max())], era_peers], ignore_index=True)
    compare.loc[compare.arm != "NBA", "max_game_season"] = compare.loc[
        compare.arm != "NBA", "max_game_season"
    ].clip(upper=int(nba.season.max()))
    put(trace, args.out, "offseason_transitions")
    put(prospects, args.out, "draft_cohorts")
    sim.to_parquet(args.out / "sim_player_seasons.parquet", index=False)
    summarize_growth(trace, args.out)
    sample = paired_performance(compare, args.out)
    shooting(sample, args.out)
    careers(sim, nba, prospects, args.out)
    casebook(sim, nba, args.out)


if __name__ == "__main__":
    main()
