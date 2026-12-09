"""Compare the independent results with the archived R6 PD9 and PD9U arms."""

from __future__ import annotations

import argparse
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

from audit import GROUP, box_rates, consecutive, nba_frame, put
from validate import CANDIDATE, FROZEN, HERE, REPO, git, hash_lines, read_payload, require, sha


def published_arm_check(study, repo, out):
    archive = study / "results" / "g6_native"
    assert archive.is_dir()
    rows = []
    for path in sorted(archive.glob("run_*/*/full*.json.gz")):
        kind, start, seed = path.parent.name.split("__")
        if kind not in {"PD9", "PD9U"}:
            continue
        source_commit, source_tree, *code_hashes = (path.parent / "source.txt").read_text().splitlines()
        frozen_arm = sha(git(repo, "show", f"{FROZEN}:{CANDIDATE}/{kind}.json"))
        recorded = hash_lines(code_hashes)
        require(recorded["src/worker/core/player/growthPD.basketball.json"] == frozen_arm, path)
        checksums = hash_lines((path.parent / "sha256.txt").read_text().splitlines())
        require(sha(path.read_bytes()) == checksums[path.name], path)
        payload = read_payload(path)
        require(payload["arm"] == kind and payload["years"] == 10 and payload["selfTest"]["ok"], path)
        changes = defaultdict(list)
        mp_opening_cohort = []
        for p in payload["players"]:
            first = {}
            last = {}
            for r in p["ratings"]:
                season = r["season"]
                if season not in first:
                    first[season] = r
                last[season] = r
            for season in range(int(start) + 1, int(start) + 10):
                a = last.get(season - 1)
                b = first.get(season)
                if a is None or b is None or a["injuryIndex"] is not None or b["injuryIndex"] is not None:
                    continue
                if a["locked"] or b["locked"] or p["draft"]["year"] >= season - 1:
                    continue
                age = season - p["born"]
                if age < 19:
                    continue
                changes[age].append([b[k] - a[k] for k in ("fg", "ins", "dnk", "drb")])
            if p["real"] and p["draft"]["year"] == int(start):
                mp = sum(s["min"] for s in p["stats"] if int(start) + 1 <= s["season"] <= int(start) + 5)
                mp_opening_cohort.append(mp)
        for age, v in changes.items():
            a = np.array(v)
            rows.append({"arm": kind, "start": int(start), "seed": int(seed), "age": age,
                         "n": len(a), "sd_fg": a[:, 0].std(ddof=1) if len(a) > 1 else np.nan, "large_fg": (np.abs(a[:, 0]) >= 8).mean(),
                         "large_any": (np.abs(a) >= 8).any(axis=1).mean(),
                         "rookie_5yr_minutes_raw": np.mean(mp_opening_cohort),
                         "run": path.parents[1].name, "commit": source_commit, "src": source_tree})
    d = pd.DataFrame(rows)
    validate = d[d.age.eq(27)].pivot(index=["start", "seed"], columns="arm", values="n")
    require(len(validate) == 12 and validate.notna().all().all(), "incomplete PD9/PD9U archive")
    put(d, out, "archived_pd9_vs_pd9u")


def standardize(d, fields):
    group = d.groupby(["arm", "league", "season"])[fields]
    return (d[fields] - group.transform("mean")) / group.transform("std")


def role_decomposition(frame, out):
    q = frame[frame.age.notna() & (frame.mp82 >= 1000)].copy()
    q["fga36"] = 36 * q.fga / q["min"]
    q[["z_usage", "z_tpar", "z_tpa36"]] = standardize(q, ["plays36", "tpar", "tpa36"])
    q = consecutive(q, ["fga36", "tpar", "tpa36", "z_usage", "z_tpar", "z_tpa36"], 3)
    q = q[q.age.between(19, 23) & q.tpa36_3.notna()].copy()
    q["actual"] = q.tpa36_3 - q.tpa36
    q["volume"] = (q.fga36_3 - q.fga36) * (q.tpar_3 + q.tpar) / 2
    q["selection"] = (q.tpar_3 - q.tpar) * (q.fga36_3 + q.fga36) / 2
    require(np.nanmax(np.abs(q.actual - q.volume - q.selection)) < 1e-8, "3PA decomposition")
    q["use_z_change"] = q.z_usage_3 - q.z_usage
    q["tpar_z_change"] = q.z_tpar_3 - q.z_tpar
    q["tpa_z_change"] = q.z_tpa36_3 - q.z_tpa36
    rows = []
    for (arm, league), x in q.groupby(["arm", "league"]):
        n = len(x)
        volume = x.volume
        selection = x.selection
        rows.append({
            "arm": arm, "league": league, "n": n, "r_use_tpar": x.use_z_change.corr(x.tpar_z_change),
            "tpa_on_usage_z": x.use_z_change.cov(x.tpa_z_change) / x.use_z_change.var(),
            "sd_3pa36_change": x.actual.std(), "var_fga_component": volume.var(),
            "var_tpar_component": selection.var(), "twice_cov": 2 * volume.cov(selection),
        })
    put(pd.DataFrame(rows), out, "three_point_decomposition")


def mobility(frame, out):
    d = frame[frame.mp82.ge(1000) & frame.bpm.notna()].copy()
    d["z"] = standardize(d, ["bpm"])
    rows = []
    for (arm, league), x in d.groupby(["arm", "league"]):
        young = x[x.age.between(21, 22)].copy()
        if arm == "NBA":
            young = young[young.season <= 2018]
        else:
            young = young[young.season <= young.start + 3]
        peak = x[x.age.between(26, 28)].groupby("pid").z.max()
        combined = young.groupby("pid").z.mean().to_frame("initial").join(peak.rename("peak"))
        peak = combined.dropna().copy()
        ranks = peak.initial.rank(pct=True)
        upper = peak.peak.rank(pct=True) > .90
        early_top = ranks > .90
        rows.append({"arm": arm, "league": league, "n_young": len(combined), "n_playing_peak": len(peak),
                     "has_peak": combined.peak.notna().mean(),
                     "r_given_survival": peak.initial.corr(peak.peak),
                     "young_top_decile_kept": upper[early_top].mean(),
                     "peak_top_from_below_80pct": (ranks[upper] <= .80).mean()})
    put(pd.DataFrame(rows), out, "rank_mobility")


def rookie_years(frame, out):
    d = frame[frame.gp.gt(0) & frame.season.le(2025)].copy()
    keys = ["arm", "league", "season"]
    means = d[d.mp82 >= 1000].groupby(keys).bpm.mean().rename("mean_bpm")
    d = d.join(means, on=keys)
    d["rel_bpm"] = d.bpm - d.mean_bpm
    nba = d[d.arm == "NBA"][["slug", "season", "mp82", "rel_bpm"]].rename(
        columns={"mp82": "nba_mp82", "rel_bpm": "nba_rel_bpm"})
    games = d[d.start.eq(d.draft_year) & (d.season <= d.start + 6)].merge(nba, on=["slug", "season"])
    games = games[games.mp82.ge(500) & games.nba_mp82.ge(500)].copy()
    rows = []
    for (arm, start), s in games.groupby(["arm", "start"]):
        for origin, horizon in ((1, 1), (2, 3), (2, 4)):
            end = origin + horizon
            columns = ["league", "pid", "rel_bpm", "nba_rel_bpm"]
            a = s[s.season.eq(start + origin)][columns].set_index(["league", "pid"])
            b = s[s.season.eq(start + end)][columns].set_index(["league", "pid"])
            j = a.join(b.add_suffix("_later"), how="inner")
            rows.append({"arm": arm, "start": start, "rookie_season_offset": origin, "years_followed": horizon,
                         "n": len(j), "sim_initial": j.rel_bpm.mean(), "nba_initial": j.nba_rel_bpm.mean(),
                         "sim_improvement": (j.rel_bpm_later - j.rel_bpm).mean(),
                         "nba_improvement": (j.nba_rel_bpm_later - j.nba_rel_bpm).mean()})
    put(pd.DataFrame(rows), out, "matched_rookie_performance")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--git", type=Path, default=REPO)
    parser.add_argument("--study", type=Path, default=REPO / "analysis/player-aging-calibration")
    parser.add_argument("--out", type=Path, default=HERE / "tables")
    args = parser.parse_args()
    nba = box_rates(nba_frame(args.study))
    sim = pd.read_parquet(args.out / "sim_player_seasons.parquet")
    frame = pd.concat([sim[sim.season <= 2025], nba[nba.season >= 2011]], ignore_index=True)
    role_decomposition(frame, args.out)
    mobility(frame, args.out)
    rookie_years(frame, args.out)
    published_arm_check(args.study, args.git, args.out)


if __name__ == "__main__":
    main()
