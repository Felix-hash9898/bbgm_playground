"""Install the C3 model and role probes only in the ephemeral CI checkout."""
from argparse import ArgumentParser
from hashlib import sha256
import json
import os
from pathlib import Path
import sys

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from cloud.install_adaptive import (
    ATTRIBUTION, DEVELOP, HERE, STUDY_PATH, generated as adaptive_files, git, swap,
)


def generated(repo):
    files = adaptive_files(repo)
    fixture = STUDY_PATH / "cloud/nativeGrowth.test.ts"
    files[fixture] = swap(files[fixture], 'expect(arm).toBe("ADAPTIVE");', 'expect(arm).toBe("ROLE");')
    base = DEVELOP.parent
    adapter = files[base / "independentGrowthAdapter.ts"]
    assert adapter.count('"adaptive-1"') == 3
    files[base / "independentGrowthAdapter.ts"] = adapter.replace('"adaptive-1"', '"role-1"')
    files[base / "adaptiveGrowth.ts"] = files[base / "independentGrowth.ts"]
    files[base / "independentGrowth.ts"] = (HERE.parent / "roleGrowth.ts").read_text()
    attribution = files[ATTRIBUTION]
    attribution = swap(attribution, 'from "./adaptiveGrowth.ts";', 'from "./roleGrowth.ts";')
    attribution = swap(attribution, 'label: "adaptive"', 'label: "role"')
    attribution = swap(attribution, 'version: "adaptive-1"', 'version: "role-1"')
    attribution = swap(attribution, "practiceResponse: 2 * direction };",
                       "scoringResponse: { drive: 2 * direction, shooting: 2 * direction } };")
    attribution = swap(attribution, "assert.equal(higher.independentGrowth.state.practiceResponse, 2);",
                       "assert.equal(higher.independentGrowth.state.scoringResponse!.drive, 2);")
    attribution = swap(attribution, "const byId = new Map(profiles.map(p => [p.id, p]));",
                       'const rookies: Profile[] = JSON.parse(readFileSync(new URL("./entry_profiles.json", import.meta.url), "utf8"));\n'
                       "const byId = new Map([...profiles, ...rookies].map(p => [p.id, p]));")
    attribution = swap(attribution, "for (const [id, years] of cases) {",
                       "for (const [id, years] of [...cases, ...rookies.map(p => [p.id, 1] as const)]) {")
    attribution = swap(attribution, 'if (mode === "fixed") {',
                       'if (mode === "fixed") {\n\t\tconst minutes = [...rotationMinutes];\n'
                       "\t\tif (rookies.some(p => p.id === subject.id)) {\n"
                       "\t\t\tminutes[5] = 14;\n\t\t\tminutes[11] = 18;\n\t\t}")
    attribution = swap(attribution, "rotationMinutes[i]!]", "minutes[i]!]")
    files[ATTRIBUTION] = attribution
    return files


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    repo = args.repo.resolve()
    frozen = json.loads((HERE.parent / "ROLE_NATIVE_FREEZE.json").read_text())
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
