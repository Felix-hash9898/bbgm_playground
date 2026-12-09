"""Generate one testable revision of the frozen C4 overlay."""
from argparse import ArgumentParser
from hashlib import sha256
import json
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
STUDY = HERE.parent
sys.path.insert(0, str(STUDY / "next"))
from cloud.install_entry import ATTRIBUTION, DEVELOP, STUDY_PATH, generated as entry_files, git, swap

ROLE = DEVELOP.parent / "roleGrowth.ts"
ADAPTIVE = DEVELOP.parent / "adaptiveGrowth.ts"
FIXTURE = STUDY_PATH / "cloud/nativeGrowth.test.ts"
TREE = "e57386bdde1509a7427c5c4033beb61aa24a6a7b"
GAIN = (ROLE, "const added = work[key] ?? 0;", "const added = Math.max(0, work[key] ?? 0);")
LATER_WINDOW = (ROLE, "sigmoid((27.2 - age) / 1.45)", "sigmoid((30.0 - age) / 2.1)")
NO_FIT = (ROLE, '? {} : newcomerFit(ratings, age, yearsPro, next.state.practiceResponse ?? 0);', "? {} : {};")
NO_CREATION = (ROLE, "? {} : loseCreation(ratings, age, state, next);", "? {} : {};")
ARMS = {
    "ENTRY": (),
    "SCORING_GAIN": (GAIN,),
    "PRIME_GAIN": (GAIN, LATER_WINDOW),
    "ENTRY_UNSTACK": (GAIN, NO_FIT),
    "NO_CREATION_LOSS": (NO_CREATION,),
    "SELECTIVE_GAIN": tuple((ROLE, old, new) for old, new in
                            json.loads((HERE / "selective-scoring.json").read_text())["edits"]),
}


def generated(repo, arm):
    files = entry_files(repo)
    files.pop(ATTRIBUTION)
    files[FIXTURE] = swap(files[FIXTURE], 'expect(arm).toBe("ENTRY");', f'expect(arm).toBe("{arm}");')
    for file, old, new in ARMS[arm]:
        files[file] = swap(files[file], old, new)
    if arm == "ENTRY_UNSTACK":
        a = files[ADAPTIVE]
        begin = a.index("	const professionalEntry = ")
        end = a.index("\n\n	for (const key", begin)
        assert '\n\tconst conversion = ablation === "no-entry-conversion"' in a[begin:end]
        files[ADAPTIVE] = a[:begin] + "	const conversion = 0;" + a[end:]
    return files


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--arm", choices=ARMS, required=True)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    repo = args.repo.resolve()
    freeze = json.loads((STUDY / "next/ENTRY_NATIVE_FREEZE.json").read_text())
    assert git(repo, "rev-parse", "HEAD:src").decode().strip() == TREE == freeze["engine_src_tree"]
    for file, expected in freeze["sha256"].items():
        assert sha256((repo / file).read_bytes()).hexdigest() == expected, file
    generated_files = generated(repo, args.arm)
    for path in generated_files:
        if path.parts[0] == "src" and (repo / path).exists():
            assert (repo / path).read_bytes() == git(repo, "show", f"HEAD:{path}"), path
    if args.check:
        print(f"{args.arm}: {len(generated_files)} verified generated files")
        return
    assert os.environ.get("GITHUB_ACTIONS") == "true" and Path(os.environ["GITHUB_WORKSPACE"]).resolve() == repo
    for path, content in generated_files.items():
        (repo / path).write_text(content)


if __name__ == "__main__":
    main()
