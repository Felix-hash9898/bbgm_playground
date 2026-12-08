"""Connect the frozen continuous model only inside the ephemeral workflow checkout."""
from argparse import ArgumentParser
from hashlib import sha256
import json
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
STUDY = HERE.parents[1]
STUDY_PATH = Path("analysis/player-aging-calibration/independent-growth-codex")
sys.path.insert(0, str(STUDY))
from cloud.install_overlay import DEVELOP, git, overlays, swap


def generated(repo):
    files = overlays(repo, "CODEX_V5")
    dev = files[DEVELOP]
    dev = swap(dev, "developCareer, professionalYear }", "developCareer, professionalYear, observedGrowth }")
    dev = swap(dev, "import type { CareerSubject }", "import type { CareerSubject, GrowthState }")
    dev = swap(dev, "numActiveTeams,\n\tyearsPro,\n", "numActiveTeams,\n\tyearsPro,\n\tgrowthHistory,\n")
    dev = swap(dev, "\tyearsPro?: number;\n}): Promise<number>", "\tyearsPro?: number;\n\tgrowthHistory?: GrowthState;\n}): Promise<number>")
    dev = swap(dev, "createForecast(copiedRatings, age, yearsPro)", "createForecast(copiedRatings, age, yearsPro, growthHistory, i)")
    dev = swap(dev, "yearsPro: professionalYear(p, ratings),", "yearsPro: professionalYear(p, ratings),\n"
               "\t\t\t\t\tgrowthHistory: observedGrowth(p, ratings.season),")
    files[DEVELOP] = dev
    fixture = (STUDY / "cloud/nativeGrowth.test.ts.in").read_text()
    fixture = swap(fixture, "createGrowthState(initial, seed)", "createGrowthState(seed)")
    fixture = swap(fixture, 'expect(["CODEX_V1", "CODEX_V2", "CODEX_V3", "CODEX_V4", "CODEX_V5"]).toContain(arm);',
                   'expect(arm).toBe("CONTINUOUS");')
    files[STUDY_PATH / "cloud/nativeGrowth.test.ts"] = fixture
    return files


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--repo", type=Path, required=True)
    cli.add_argument("--check", action="store_true")
    args = cli.parse_args()
    repo = args.repo.resolve()
    frozen = json.loads((HERE.parent / "NATIVE_FREEZE.json").read_text())
    assert git(repo, "rev-parse", "HEAD:src").decode().strip() == frozen["engine_src_tree"]
    for filename, expected in frozen["sha256"].items():
        assert sha256((repo / filename).read_bytes()).hexdigest() == expected, filename
    files = generated(repo)
    for filename in files:
        if filename.parts[0] == "src":
            assert (repo / filename).read_bytes() == git(repo, "show", f"HEAD:{filename}"), filename
    if args.check:
        print(f"Verified frozen inputs and {len(files)} generated files")
        return
    if os.environ.get("GITHUB_ACTIONS") != "true" or Path(os.environ["GITHUB_WORKSPACE"]).resolve() != repo:
        raise RuntimeError("Install only in the isolated Actions checkout")
    for filename, body in files.items():
        (repo / filename).write_text(body)
    (repo / DEVELOP.parent / "independentGrowth.ts").write_bytes((HERE.parent / "continuousGrowth.ts").read_bytes())
    (repo / DEVELOP.parent / "independentGrowthAdapter.ts").write_bytes((HERE / "continuousAdapter.ts.in").read_bytes())


if __name__ == "__main__":
    main()
