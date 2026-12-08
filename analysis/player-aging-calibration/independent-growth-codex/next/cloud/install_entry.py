"""Install the C4 trial in its transient Actions checkout."""
from argparse import ArgumentParser
from hashlib import sha256
import json
import os
from pathlib import Path
import sys

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from cloud.install_role import ATTRIBUTION, DEVELOP, HERE, STUDY_PATH, generated as role_files, git, swap


def generated(repo):
    files = role_files(repo)
    fixture = STUDY_PATH / "cloud/nativeGrowth.test.ts"
    files[fixture] = swap(files[fixture], 'expect(arm).toBe("ROLE");', 'expect(arm).toBe("ENTRY");')
    base = DEVELOP.parent
    adapter = files[base / "independentGrowthAdapter.ts"]
    assert adapter.count('"role-1"') == 3
    files[base / "independentGrowthAdapter.ts"] = adapter.replace('"role-1"', '"entry-1"')
    files[base / "roleGrowth.ts"] = files[base / "independentGrowth.ts"]
    files[base / "independentGrowth.ts"] = (HERE.parent / "entryGrowth.ts").read_text()
    attribution = files[ATTRIBUTION]
    attribution = swap(attribution, 'from "./roleGrowth.ts";', 'from "./entryGrowth.ts";')
    attribution = swap(attribution, 'label: "role"', 'label: "entry"')
    attribution = swap(attribution, 'version: "role-1"', 'version: "entry-1"')
    attribution = swap(attribution, 'player.generate(0, 24, season - 3, true, DEFAULT_LEVEL)',
                       'player.generate(0, 20, season - 1, true, DEFAULT_LEVEL)')
    attribution = swap(attribution, 'subject.born.year = season - 24;', 'subject.born.year = season - 20;')
    attribution = swap(attribution, "scoringResponse: { drive: 2 * direction, shooting: 2 * direction } };",
                       "completedPractice: direction > 0 ? {} : { stre: 4, endu: 9, oiq: 9, diq: 11 } };")
    attribution = swap(attribution, "assert.equal(higher.independentGrowth.state.scoringResponse!.drive, 2);",
                       "assert.equal(lower.independentGrowth.state.completedPractice.diq, 11);")
    files[ATTRIBUTION] = attribution
    return files


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    repo = args.repo.resolve()
    frozen = json.loads((HERE.parent / "ENTRY_NATIVE_FREEZE.json").read_text())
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
    for filename, content in files.items():
        (repo / filename).write_text(content)


if __name__ == "__main__":
    main()
