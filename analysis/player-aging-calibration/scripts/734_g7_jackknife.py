"""Growth round 8, study 34: delete-one-seed jackknife of the panel acceptance items (runs in GitHub Actions).

usage: 734_g7_jackknife.py PANEL OUT_CSV ARM [ARM ...]
The panel holds 3 openings x 14 seeds.  For the full panel and for each seed left out (its 3 cells removed, every arm),
studies 701 713 704 711 are rerun on that panel and the acceptance script 716 is run in-process with its number
format raised to six decimals.  Every "ARM value" pair of every acceptance row is collected, keyed by item and measure.
OUT_CSV: key, arm, full value, jackknife mean, jackknife standard error, number of replicates.
Replay items (B3 C2 C4 C5 D1 E1 A4') are not here: they are pooled exactly from the per-cell replay files (study 736).
"""
import importlib.util
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
G7 = ROOT / "results/g7"
NUM = r"(-?\d+(?:\.\d+)?)"


def run(script, env):
    r = subprocess.run([sys.executable, "-I", str(ROOT / "scripts" / script)], cwd=ROOT, env={**os.environ, **env},
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    if r.returncode:
        print(r.stdout[-3000:], flush=True)
        raise SystemExit(f"{script} failed")


def accept(panel, suf, arms):
    env = {"G7_NATIVE": "1", "G7_PANEL": str(panel), "G7_SUFFIX": suf, "G7_REPLAY_OUT": "results/g7/no_replay"}
    for s in ("701_g7_change_persistence.py", "713_g7_permanent_z.py", "704_g7_vet_ft.py", "711_g7_native_checks.py"):
        run(s, env)
    # study 702 (B2 only) is not resampled: its full-panel table stands in so that 716 runs
    if suf != "_jkfull":
            shutil.copy(G7 / "skill_comovement_jkfull.csv", G7 / f"skill_comovement{suf}.csv")
    os.environ.update(env)
    spec = importlib.util.spec_from_file_location("m716" + suf, ROOT / "scripts/716_g7_acceptance.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    orig = m.fmt
    m.fmt = lambda d, nd=3: orig(d, 6)
    m.main(arms)
    vals = parse(m.lines, arms)
    pz = pd.read_csv(G7 / f"permanent_z{suf}.csv")  # B1: every permanent dispersion z ratio, not only the failures
    pz = pz[pz.channel.isin(["bpm", "plays36", "ast36", "tov36", "ft_pct", "tpar"]) & pz.grp.isin(["PD9U"] + arms)]
    for r in pz.itertuples():
        vals[(f"B1z | {r.channel} {r.band}", r.grp)] = float(r.z_ratio)
    return vals


def parse(lines, arms):
    """716 keeps every row as (item, measure, value, line, verdict); collect each 'ARM number' pair."""
    vals = {}
    for item, what, value, _, _ in lines:
        key = f"{item} | {re.sub(r'(NBA|OLD|PD9U|R8\w+)[: ]+' + NUM + '.*', '', what)[:90]}"
        for part, tag in ((what, "m"), (value, "v")):
            for a in ["NBA", "OLD", "PD9U"] + [x for x in arms if x != "PD9U"]:
                for i, x in enumerate(re.findall(rf"(?<![\w']){a}[: ]+{NUM}", str(part))):
                    vals[(f"{key} [{tag}{i}]", a)] = float(x)
    return vals


def main(panel, out, arms):
    cells = pd.read_parquet(panel, columns=["seed"]).seed.unique()  # the panel itself is never held here (memory)
    seeds = sorted({int(s) % 100 for s in cells})
    # the B2 stand-in: 702 once on the full panel
    run("702_g7_skill_comovement.py", {"G7_NATIVE": "1", "G7_PANEL": str(panel), "G7_SUFFIX": "_jkfull"})
    res = {"full": accept(panel, "_jkfull", arms)}
    print("full done", len(res["full"]), flush=True)
    jp = G7 / "jk_panel.parquet"
    for s in seeds:
        drop = [int(c) for c in cells if int(c) % 100 == s]
        pq.write_table(pq.read_table(panel, filters=[("seed", "not in", drop)]), jp)
        res[s] = accept(jp, "_jk", arms)
        print("left out seed", s, len(res[s]), flush=True)
    rows = []
    for k, v in res["full"].items():
        rep = np.array([res[s].get(k, np.nan) for s in seeds], float)
        rep = rep[~np.isnan(rep)]
        n = len(rep)
        se = np.sqrt((n - 1) / n * ((rep - rep.mean()) ** 2).sum()) if n > 2 else np.nan
        rows.append({"key": k[0], "arm": k[1], "full": v, "jk_mean": rep.mean() if n else np.nan, "jk_se": se, "n": n})
    pd.DataFrame(rows).to_csv(out, index=False)
    print("wrote", out, len(rows), flush=True)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3:])
