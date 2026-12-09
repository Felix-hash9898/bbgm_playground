"""Reconstruct auditable player-season ability paths from the frozen league exports."""

from __future__ import annotations

import argparse
from collections import defaultdict
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd

OUT = Path(__file__).resolve().parent
AUDIT = OUT.parent
sys.path.insert(0, str(AUDIT))
from audit import BOX, REPO, box_rates, nba_frame, put
from validate import (
    CANDIDATE, FROZEN, OLD, RATINGS, git, hash_lines, load_verified, read_payload,
    require, sha,
)

RUN = AUDIT / "native/run_47738518202"
COMMIT = "2ccd58547d5e2172319d7b066ef379008c0a83f0"
KEY = ["arm", "start", "seed", "pid"]
ABILITY = list(RATINGS)
CREATION = ["ins", "dnk", "fg", "drb"]
POSITION_GROUPS = {
    "PG": "guard", "SG": "guard", "G": "guard", "GF": "wing", "SF": "wing",
    "F": "wing", "PF": "big", "FC": "big", "C": "big",
}
STUDY = AUDIT.parents[1]
TABLES = OUT / "tables"
BOX_FIELDS = [*BOX, "per", "obpm", "dbpm"]
MARKET_NUMBER = {"team": 0, "free_agent": -1, "undrafted": -2, "retired": -3}


def vectors(r):
    return [r[k] for k in ABILITY] if r else None


def stage(tid):
    if tid >= 0:
        return "team"
    for state, key in MARKET_NUMBER.items():
        if tid == key:
            return state
    return str(tid)


def existing_index(collection, id_field):
    return {x[id_field]: x for x in collection}


def stats_by_year(stats):
    result = defaultdict(list)
    for r in stats:
        result[r["season"]].append(r)
    return result


def rates_and_positions(d):
    frame = box_rates(pd.DataFrame(d))
    frame["pos_group"] = frame.pos.map(POSITION_GROUPS).fillna("unknown")
    frame["fts100"] = 100 * frame.ft_pct
    frame["mids100"] = 100 * frame.fgMidRange / frame.fgaMidRange.where(frame.fgaMidRange > 0)
    frame["rim100"] = 100 * frame.fgAtRim / frame.fgaAtRim.where(frame.fgaAtRim > 0)
    frame["post100"] = 100 * frame.fgLowPost / frame.fgaLowPost.where(frame.fgaLowPost > 0)
    frame["ftr"] = frame.fta / frame.fga.where(frame.fga > 0)
    frame["shot36"] = 36 * frame.fga / frame["min"].where(frame["min"] > 0)
    frame["tov100"] = 100 * frame.tov / frame.plays.where(frame.plays > 0)
    frame["mid36"] = 36 * frame.fgaMidRange / frame["min"].where(frame["min"] > 0)
    frame["rim36"] = 36 * frame.fgaAtRim / frame["min"].where(frame["min"] > 0)
    frame["post36"] = 36 * frame.fgaLowPost / frame["min"].where(frame["min"] > 0)
    return frame


def reconstruct(payload):
    start, seed, arm, years = (payload[k] for k in ("start", "seed", "arm", "years"))
    end = start + years - 1
    common = {"arm": arm, "start": start, "seed": seed, "league": f"{start}-{seed}"}
    opening = existing_index([dict(zip(payload.get("openingAbilityKeys", []), row, strict=True))
                              for row in payload.get("openingAbility", [])], "pid")
    trace = {}
    for raw in payload.get("developmentTrace", []):
        row = dict(zip(payload["developmentTraceKeys"], raw, strict=True))
        trace[(row["pid"], row["season"])] = row
    market = {start: {r[0]: r for r in payload["openingMarket"]}}
    games = {}
    for snap in payload["snapshots"]:
        market[snap["season"]] = {r[0]: r for r in snap["market"]}
        games[snap["season"] - 1] = np.median([r[1] + r[2] for r in snap["teamRecords"]])
    teamcode = {t["tid"]: t["abbrev"] for t in payload["teams"]}
    prospect = {}
    for version in payload["draftClasses"]:
        for record in version["prospects"]:
            prospect[(record["pid"], version["season"])] = record
    all_rows, population = [], []
    used_traces, matched_after = 0, 0
    for p in payload["players"]:
        pid = p["pid"]
        ident = {**common, "pid": pid, "slug": p["srID"], "real": p["real"],
                 "name": p["firstName"] + " " + p["lastName"], "born": p["born"],
                 "retired": p["retiredYear"], "end_tid": p["tid"], "draft_year": p["draft"]["year"],
                 "pick": p["draft"]["pick"], "round": p["draft"]["round"]}
        draft_year = p["draft"]["year"]
        p0 = opening.get(pid)
        market0 = market[start].get(pid)
        ratings = stats_by_year(p["ratings"])
        regular = stats_by_year([s for s in p["stats"] if s["gp"] or s["min"]])
        injuries = stats_by_year(p["injuries"])
        moves = stats_by_year(p["transactions"])
        debut = []
        for year in range(start, end + 2):
            on = market[year].get(pid)
            trace_row = trace.get((pid, year))
            played = regular[year] if year <= end else []
            if on or trace_row or played:
                debut.append(year)
        only_prospect = not debut and (p["tid"] == -2 or any(
            (pid, y) in prospect for y in range(start, end + 2)
        ))
        origin = (min(debut) if debut else None)
        entry = "opening_roster" if market0 and market0[1] >= 0 else (
            "opening_free_agent" if market0 else (
                "future_prospect_only" if only_prospect else (
                    "historical_record_only" if origin is None else "entered_during_run"
                )
            )
        )
        population.append({**ident, "origin_season": origin, "entry": entry,
                           "n_observed_seasons": len(debut),
                           "games_in_window": sum(r["gp"] for y in debut for r in regular[y] if y <= end)})
        if origin is None:
            continue
        years_to_include = range(origin, end + 2)
        if (pid, draft_year) in prospect and start <= draft_year < origin:
            years_to_include = range(draft_year, end + 2)
        for year in years_to_include:
            current = trace.get((pid, year))
            on = market[year].get(pid)
            played = regular[year] if year <= end else []
            if year < origin:
                draft = prospect.get((pid, year))
                if draft is None:
                    continue
                first = last = draft["ratings"]
                first_vector = vectors(first)
                source = "predraft"
            elif current:
                first_vector = current["after"]
                recorded = next((r for r in ratings[year] if r["injuryIndex"] is None
                                 and vectors(r) == first_vector), None)
                require(recorded is not None, f"Post-Growth vector not in native archive {common} {pid} {year}")
                used_traces += 1
                matched_after += 1
                first = recorded
                last = ratings[year][-1]
                source = "direct"
            elif year == start and p0 and on:
                first = p0
                first_vector = p0["ratings"]
                last = ratings[year][-1] if ratings[year] else p0
                source = "opening_receipt"
            elif on or played:
                # Archived PD9-family exports have player ratings, but no direct pipe tap.
                first = next((r for r in ratings[year] if r["injuryIndex"] is None), None)
                first_vector = vectors(first)
                last = ratings[year][-1] if first and ratings[year] else None
                seen_previous = market.get(year - 1, {}).get(pid) or regular.get(year - 1)
                source = "opening_export" if year == start else (
                    "inferred" if seen_previous and draft_year < year - 1 and first else "first_export"
                )
            else:
                # Explicit absence within the observed league horizon.
                first = last = None
                first_vector = None
                source = "missing"
            last_vector = (last.get("ratings") or vectors(last)) if last else None
            same_year_injuries = injuries[year] if year <= end else []
            before = current["before"] if current else None
            if source == "inferred":
                older = ratings[year - 1]
                if older and older[-1]["injuryIndex"] is None and not first.get("locked"):
                    before = vectors(older[-1])
                if before is None:
                    source = "unattributed"
            totals = {k: sum(r[k] for r in played) if k not in {"per", "obpm", "dbpm"}
                      else (sum(r[k] * r["min"] for r in played) / max(.01, sum(r["min"] for r in played))
                            if played else np.nan)
                      for k in BOX_FIELDS}
            evidence = {
                "season": year, "age": current["age"] if current else year - p["born"],
                "source": source, "entry": entry, "origin_season": origin,
                "active_pre": stage(on[1]) if on else ("undrafted" if year < origin else "absent"),
                "team_pre": teamcode.get(on[1]) if on else None,
                "last_team": teamcode.get(played[-1]["tid"]) if played else None,
                "first_team": teamcode.get(played[0]["tid"]) if played else None,
                "n_teams": len(set(r["tid"] for r in played)),
                "team_games": games.get(year),
                "season_complete": year <= end,
                "regular_record": bool(played),
                "end_of_window": year > end,
                "position": first["pos"] if first else None,
                "pos": first["pos"] if first else None,
                "ovr": first["ovr"] if first else None,
                "pot": first["pot"] if first else None,
                "coaching": current["coaching"] if current else None,
                "locked": bool(current["locked"] if current else first and first.get("locked")),
                "prior_damage": bool(current and current["firstPriorRatings"] is not None and
                                     current["firstPriorRatings"] != before),
                "inseason_damage": bool(first_vector is not None and last_vector is not None and
                                        first_vector != last_vector),
                "injury_open_games": on[4] if on else None,
                "injury_events": len(same_year_injuries),
                "injury_expected_games": sum(i["games"] for i in same_year_injuries),
                "moves": ",".join(sorted({m["type"] for m in moves[year]})),
            }
            record = {**ident, **evidence, **totals}
            for prefix, vector in (("r_", first_vector), ("end_", last_vector), ("pre_", before)):
                record.update({prefix + k: vector[j] if vector is not None else None for j, k in enumerate(ABILITY)})
            if before is not None and first_vector is not None:
                record.update({"d_" + k: first_vector[j] - before[j] for j, k in enumerate(ABILITY)})
            all_rows.append(record)
    require(used_traces == len(trace) == matched_after, f"Direct transition coverage {common}")
    return all_rows, population, used_traces


def historical_cells(study, repo):
    config_bytes = {a: git(repo, "show", f"{FROZEN}:{CANDIDATE}/{a}.json") for a in ("PD9", "PD9U")}
    pd9, pd9u = (json.loads(config_bytes[arm]) for arm in ("PD9", "PD9U"))
    changed = {k for k in pd9.keys() | pd9u.keys() if pd9.get(k) != pd9u.get(k)}
    require(changed == {"name", "sd", "selftest"}, f"Unexpected candidate differences: {changed}")
    for skill, old in pd9["sd"].items():
        multiplier = np.where((np.array(pd9["knots"]) <= 27) & (skill in CREATION), 1.5, 1)
        require(np.allclose(pd9u["sd"][skill], np.array(old) * multiplier), f"Unexpected {skill} multiplier")
    engine_paths = {
        "src/worker/core/player/developSeason.basketball.ts": f"{FROZEN}:{CANDIDATE}/developSeason.pd.basketball.ts",
        "src/worker/core/player/develop.ts": f"{FROZEN}:{CANDIDATE}/develop.pd.ts",
        "src/worker/core/player/entryPD.basketball.json": f"{FROZEN}:{CANDIDATE}/NONE.json",
        "src/worker/core/player/genPD.basketball.json": f"{FROZEN}:{CANDIDATE}/NONEG.json",
    }
    for src_path in ("src/worker/core/draft/genPlayersWithoutSaving.ts", "src/worker/core/player/genRatings.basketball.ts"):
        engine_paths[src_path] = f"{OLD}:{src_path}"
    engine_hashes = {path: sha(git(repo, "show", source)) for path, source in engine_paths.items()}
    src = git(repo, "rev-parse", f"{OLD}:src").decode().strip()
    archive = study / "results/g6_native"
    seen = set()
    for path in sorted(archive.glob("run_*/*/full*json.gz")):
        arm, start, seed = path.parent.name.split("__")
        if arm not in config_bytes:
            continue
        _, tree, *hashes = (path.parent / "source.txt").read_text().splitlines()
        require(tree == src, f"Non-shared production src in {path}")
        expected = {**engine_hashes, "src/worker/core/player/growthPD.basketball.json": sha(config_bytes[arm])}
        require(hash_lines(hashes) == expected, f"Wrong historical source checksums in {path}")
        require(sha(path.read_bytes()) == hash_lines((path.parent / "sha256.txt").read_text().splitlines())[path.name],
                f"Historical checksum in {path}")
        p = read_payload(path)
        k = arm, int(start), int(seed)
        require(k not in seen and (p["arm"], p["start"], p["seed"]) == k and p["years"] == 10
                and p["selfTest"]["ok"], f"Historical cell {path}")
        seen.add(k)
        yield p
    require(len(seen) == 24 and len({(s, i) for _, s, i in seen}) == 12, "Historical paired PD9/PD9U cells")


def nba_paths(study):
    nba = nba_frame(study)
    nba["pos"] = nba.pos.replace({"F-C": "FC", "C-F": "FC", "G-F": "GF", "F-G": "GF"})
    for field in ("fgaLowPost", "fgLowPost", "per", "obpm", "dbpm"):
        if field not in nba:
            nba[field] = np.nan
    nba = rates_and_positions(nba)
    return nba[nba.season.between(1997, 2025) & (nba.gp > 0)].copy()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--git", type=Path, default=REPO,
                        help="Git checkout containing the independent test commit and previous frozen candidate")
    parser.add_argument("--native", type=Path, default=RUN)
    parser.add_argument("--study", type=Path, default=STUDY)
    parser.add_argument("--out", type=Path, default=TABLES)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    audit, probes, receipts = load_verified(args.native, args.git, COMMIT)
    summary, native, population = [], [], []
    archived, supp_pop = [], []
    for p in audit.values():
        rows, people, used = reconstruct(p)
        native.extend(rows)
        population.extend(people)
        summary.append({"archive": "independent", "arm": p["arm"], "start": p["start"], "seed": p["seed"],
                        "player_records": len(people), "timeline_rows": len(rows), "direct_growth_rows": used})
    for p in historical_cells(args.study, args.git):
        rows, people, used = reconstruct(p)
        archived.extend(rows)
        supp_pop.extend(people)
        summary.append({"archive": "historical", "arm": p["arm"], "start": p["start"], "seed": p["seed"],
                        "player_records": len(people), "timeline_rows": len(rows), "direct_growth_rows": used})
    for name, frame in [("native_player_years", rates_and_positions(native)),
                        ("historical_player_years", rates_and_positions(archived)),
                        ("nba_player_years", nba_paths(args.study))]:
        if name != "nba_player_years":
            require(not frame.duplicated([*KEY, "season"]).any(), f"Duplicate season records in {name}")
        frame.to_parquet(args.out / f"{name}.parquet", index=False)
    put(pd.DataFrame(population), args.out, "all_player_index")
    put(pd.DataFrame(summary), args.out, "coverage")
    (args.out / "provenance.json").write_text(json.dumps(
        {"source_receipts": receipts, "probe_count": len(probes), "historical_records": len(supp_pop)}, indent=2) + "\n")
    print(f"Reconstructed {len(native):,} native rows and {len(archived):,} archived PD9/PD9U rows.")


if __name__ == "__main__":
    main()
