"""Install C2 only in the transient native calibration checkout."""
from argparse import ArgumentParser
from hashlib import sha256
import json
import os
from pathlib import Path
import sys

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from cloud.install_continuous import DEVELOP, HERE, STUDY_PATH, generated as continuous_files, git, swap

ATTRIBUTION = STUDY_PATH / "next/attribution.test.ts"


def generated(repo):
    files = continuous_files(repo)
    fixture = STUDY_PATH / "cloud/nativeGrowth.test.ts"
    files[fixture] = swap(files[fixture], 'expect(arm).toBe("CONTINUOUS");', 'expect(arm).toBe("ADAPTIVE");')
    adapter = (HERE / "continuousAdapter.ts.in").read_text()
    assert adapter.count('"continuous-1"') == 3
    files[DEVELOP.parent / "independentGrowthAdapter.ts"] = adapter.replace('"continuous-1"', '"adaptive-1"')
    files[DEVELOP.parent / "continuousGrowth.ts"] = (HERE.parent / "continuousGrowth.ts").read_text()
    files[DEVELOP.parent / "independentGrowth.ts"] = (HERE.parent / "adaptiveGrowth.ts").read_text()
    attribution = (HERE / "attribution.test.ts.in").read_text()
    attribution = swap(attribution, 'from "./continuousGrowth.ts";', 'from "./adaptiveGrowth.ts";')
    attribution = swap(attribution, 'label: "continuous"', 'label: "adaptive"')
    attribution = swap(attribution, 'version: "continuous-1"', 'version: "adaptive-1"')
    attribution = swap(attribution, 'const state = continuous.createGrowthState(918);',
                       'const state = { ...continuous.createGrowthState(918), practiceResponse: 2 * direction };')
    attribution = swap(attribution,
                       "state.momentum = { drb: 4 * direction, pss: 4 * direction, oiq: 4 * direction, diq: 4 * direction };",
                       "state.momentum = { drb: 0 };")
    attribution = swap(attribution, "assert.equal(higher.independentGrowth.state.momentum.drb, 4);",
                       "assert.equal(higher.independentGrowth.state.practiceResponse, 2);")
    files[ATTRIBUTION] = attribution
    return files


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    repo = args.repo.resolve()
    frozen = json.loads((HERE.parent / "ADAPTIVE_NATIVE_FREEZE.json").read_text())
    assert git(repo, "rev-parse", "HEAD:src").decode().strip() == frozen["engine_src_tree"]
    for filename, expected in frozen["sha256"].items():
        assert sha256((repo / filename).read_bytes()).hexdigest() == expected, filename
    files = generated(repo)
    for filename in files:
        if filename.parts[0] == "src" and (repo / filename).exists():
            assert (repo / filename).read_bytes() == git(repo, "show", f"HEAD:{filename}"), filename
    if args.check:
        print(f"Verified frozen inputs and {len(files)} generated files")
        return
    if os.environ.get("GITHUB_ACTIONS") != "true" or Path(os.environ["GITHUB_WORKSPACE"]).resolve() != repo:
        raise RuntimeError("Install only in the isolated Actions checkout")
    for filename, source in files.items():
        (repo / filename).write_text(source)


if __name__ == "__main__":
    main()
