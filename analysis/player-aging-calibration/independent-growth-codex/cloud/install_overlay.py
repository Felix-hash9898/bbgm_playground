"""Install the candidate only in a transient CI checkout of the pinned engine."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess

DEVELOP = Path("src/worker/core/player/develop.ts")
SEASON = Path("src/worker/core/player/developSeason.ts")


def manifest_name(arm):
    for valid in ("CODEX_V1", "CODEX_V2", "CODEX_V3", "CODEX_V4", "CODEX_V5"):
        if arm == valid:
            return f"{valid.removeprefix('CODEX_')}_FREEZE.json"
    raise ValueError(f"Unknown candidate {arm}")


def git(repo, *command):
    return subprocess.check_output(["git", "-C", str(repo), *command])


def swap(source, old, new):
    if source.count(old) != 1:
        raise RuntimeError(f"Engine hook moved: {old!r}")
    return source.replace(old, new)


def overlays(repo, arm="CODEX_V1"):
    dev = git(repo, "show", f"HEAD:{DEVELOP}").decode()
    season = git(repo, "show", f"HEAD:{SEASON}").decode()
    dev = swap(dev, 'import developSeason from "./developSeason.ts";\n',
               'import developSeason from "./developSeason.ts";\n'
               'import { candidateEnabled, createForecast, developCareer } from "./independentGrowthAdapter.ts";\n'
               'import type { CareerSubject } from "./independentGrowthAdapter.ts";\n')
    dev = swap(dev, "\t\tconst copiedRatings = helpers.deepCopy(ratings);",
               "\t\tconst copiedRatings = helpers.deepCopy(ratings);\n"
               "\t\tconst forecast = isSport(\"basketball\") && candidateEnabled() ? createForecast(copiedRatings) : undefined;")
    dev = swap(dev, "await developSeason(copiedRatings, ageTemp, srID, DEFAULT_LEVEL, true);",
               "await developSeason(copiedRatings, ageTemp, srID, DEFAULT_LEVEL, true,\n"
               "\t\t\t\tforecast ? () => forecast(ageTemp, DEFAULT_LEVEL) : undefined); ".rstrip())
    dev = swap(dev, "\t\tsrID?: string;\n\t},\n\tyears:",
               "\t\tsrID?: string;\n\t} & CareerSubject,\n\tyears:")
    dev = swap(dev, "\tlet age = ratings.season - p.born.year;\n",
               "\tlet age = ratings.season - p.born.year;\n"
               "\tconst developsInLeague = isSport(\"basketball\") && candidateEnabled() && !newPlayer &&\n"
               "\t\tyears === 1 && p.pid !== undefined && p.tid >= PLAYER.FREE_AGENT;\n")
    dev = swap(dev, "await developSeason(ratings, age, p.srID, coachingLevel, false);",
               "await developSeason(ratings, age, p.srID, coachingLevel, false,\n"
               "\t\t\t\tdevelopsInLeague ? () => developCareer(p, ratings, age, coachingLevel) : undefined); ".rstrip())
    season = swap(season, "\tforPot: boolean,\n", "\tforPot: boolean,\n\tbasketballGrowth?: () => void,\n")
    season = swap(season, "basketball: developSeasonBasketball(ratings as any, age, coachingLevel),",
                  "basketball: basketballGrowth ? basketballGrowth() : developSeasonBasketball(ratings as any, age, coachingLevel),")
    if arm in ("CODEX_V3", "CODEX_V4", "CODEX_V5"):
        dev = swap(dev, "candidateEnabled, createForecast, developCareer }", "candidateEnabled, createForecast, developCareer, professionalYear }")
        dev = swap(dev, "\tnumActiveTeams,\n}: {", "\tnumActiveTeams,\n\tyearsPro,\n}: {")
        dev = swap(dev, "\tnumActiveTeams?: number;\n}): Promise<number>",
                   "\tnumActiveTeams?: number;\n\tyearsPro?: number;\n}): Promise<number>")
        dev = swap(dev, "createForecast(copiedRatings)", "createForecast(copiedRatings, age, yearsPro)")
        dev = swap(dev, "\t\t\t\t\tnumActiveTeams: context?.numActiveTeams,\n\t\t\t\t});",
                   "\t\t\t\t\tnumActiveTeams: context?.numActiveTeams,\n"
                   "\t\t\t\t\tyearsPro: professionalYear(p, ratings),\n\t\t\t\t});")
    return {DEVELOP: dev, SEASON: season}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", required=True, type=Path)
    parser.add_argument("--arm", default=os.environ.get("GROWTH_RD_ARM", "CODEX_V1"))
    parser.add_argument("--check", action="store_true", help="Verify without changing the checkout")
    args = parser.parse_args()
    repo = args.repo.resolve()
    study = Path(__file__).resolve().parents[1]
    freeze = json.loads((study / manifest_name(args.arm)).read_text())
    current_tree = git(repo, "rev-parse", "HEAD:src").decode().strip()
    assert current_tree == freeze["engine_src_tree"], "Mismatched production engine"
    patches = overlays(repo, args.arm)
    for p in patches:
        assert (repo / p).read_bytes() == git(repo, "show", f"HEAD:{p}"), f"Unexpected working tree at {p}"
    filename = freeze.get("model_file", "independentGrowth.ts")
    model = (study / filename).read_bytes()
    rel = "analysis/player-aging-calibration/independent-growth-codex/" + filename
    assert sha256(model).hexdigest() == freeze["sha256"][rel], f"Wrong frozen model for {args.arm}"
    adapter = study / "cloud" / freeze.get("adapter_file", "independentGrowthAdapter.ts")
    adapter_key = str(Path(rel).parent / "cloud" / adapter.name)
    if not adapter.exists():
        adapter = adapter.with_suffix(".ts.in")
    adapter_bytes = adapter.read_bytes()
    if adapter_key in freeze["sha256"]:
        assert sha256(adapter_bytes).hexdigest() == freeze["sha256"][adapter_key], f"Wrong frozen adapter for {args.arm}"
    if args.check:
        print(f"Verified frozen model and {len(patches)} native hooks.")
        return
    if os.environ.get("GITHUB_ACTIONS") != "true" or Path(os.environ["GITHUB_WORKSPACE"]).resolve() != repo:
        raise RuntimeError("Use --check locally. The overlay is applied in its CI checkout.")
    for path, updated in patches.items():
        (repo / path).write_text(updated)
    (repo / DEVELOP.parent / "independentGrowth.ts").write_bytes(model)
    (repo / DEVELOP.parent / "independentGrowthAdapter.ts").write_bytes(adapter_bytes)


if __name__ == "__main__":
    main()
