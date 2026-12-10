"""Regenerate every result table into the audit results folder (run from the scratchpad root)."""
import os, shutil, subprocess, glob

OUT = "px9r-audit/analysis/player-aging-calibration/results/px9r_player_audit"
os.makedirs(f"{OUT}/tables", exist_ok=True)
os.makedirs(f"{OUT}/scripts", exist_ok=True)
for f in glob.glob("scripts/*.py"):
    shutil.copy(f, f"{OUT}/scripts/")
JOBS = ["survive.py existing", "survive.py new", "aging.py existing", "aging.py new", "retire_age.py existing",
        "retire_age.py new", "retain.py existing new", "curve.py existing new", "collapse.py existing new",
        "collapse_bench.py existing new", "star_decline.py existing new", "draft_rank.py existing 4",
        "draft_rank.py new 4", "bloom.py existing", "bloom.py new", "pot.py existing", "pot.py new",
        "stagnate.py existing new", "stars.py existing", "stars.py new", "mgmt.py existing", "mgmt.py new",
        "league_stats.py existing", "ovr_perf.py existing", "empty.py existing new", "weak_skill.py existing new",
        "postype.py existing", "breakout.py existing", "events.py", "cliff.py existing", "aging2.py existing"]
bad = []
for j in JOBS:
    args = j.split()
    r = subprocess.run(["venv/bin/python", f"scripts/{args[0]}", *args[1:]], capture_output=True, text=True)
    with open(f"{OUT}/tables/{'_'.join(args).replace('.py', '')}.txt", "w") as fh:
        fh.write(r.stdout + r.stderr)
    if r.returncode:
        bad.append(j)
print("failed:", bad)
