"""Install the mature skill trial in the temporary cloud checkout."""
from argparse import ArgumentParser
from hashlib import sha256
import json
import os
from pathlib import Path
import sys

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from cloud.install_entry import ATTRIBUTION, DEVELOP, HERE, STUDY_PATH, generated as entry_files, git, swap


def generated(repo):
    files = entry_files(repo)
    files.pop(ATTRIBUTION)
    fixture = STUDY_PATH / "cloud/nativeGrowth.test.ts"
    files[fixture] = swap(files[fixture], 'expect(arm).toBe("ENTRY");', 'expect(arm).toBe("MATURE");')
    base = DEVELOP.parent
    adapter = files[base / "independentGrowthAdapter.ts"]
    assert adapter.count('"entry-1"') == 3
    files[base / "independentGrowthAdapter.ts"] = adapter.replace('"entry-1"', '"mature-1"')
    files[base / "entryGrowth.ts"] = files[base / "independentGrowth.ts"]
    files[base / "independentGrowth.ts"] = (HERE.parent / "matureGrowth.ts").read_text()
    return files


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    repo = args.repo.resolve()
    frozen = json.loads((HERE.parent / "MATURE_NATIVE_FREEZE.json").read_text())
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
