"""Growth G8, study 2: cloud driver.  Ingest the G8 native runs, then score every arm with study 801.

usage: 802_g8_cloud.py RUN_DIR [RUN_DIR ...]      (each RUN_DIR holds only cells that passed, downloaded by name)
Panels: results/g7/all21_player_years.parquet (OLD PD9U R8L R8N, 42 cells, restored from the Actions cache),
results/g8/g8_player_years.parquet (this study's native arms), results/g8/codex_arms.parquet (C4 C4S V5 from the
Codex archives, same schema, same openings and engine as OLD).  Outputs results/g8/experience_{all,12,c4}.csv.
"""
import os
import subprocess

import pandas as pd
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
G8 = ROOT / "results/g8"
LOG = G8 / "cloud_logs"
CASE_ARMS = os.environ.get("G8_CASE_ARMS", "OLD,R8L,C4").split(",")


def step(name, script, args, env=None):
    only = os.environ.get("G8_ONLY")  # comma list of step names to run (the ingest always runs)
    if only and name != "710_ingest" and name not in only.split(","):
        return
    LOG.mkdir(parents=True, exist_ok=True)
    with open(LOG / f"{name}.log", "w") as f:
        r = subprocess.run([sys.executable, "-I", str(ROOT / "scripts" / script), *map(str, args)], cwd=ROOT,
                           env={**os.environ, **(env or {})}, stdout=f, stderr=subprocess.STDOUT)
    print(name, "exit", r.returncode, flush=True)
    if r.returncode:
        print((LOG / f"{name}.log").read_text()[-3000:], flush=True)
        raise SystemExit(f"{name} failed")


def main(dirs):
    new = G8 / "g8_player_years.parquet"
    panels = [ROOT / "results/g7/all21_player_years.parquet", G8 / "codex_arms.parquet"]
    if dirs:  # without G8 runs: the baseline arms only
        step("710_ingest", "710_g7_ingest.py", dirs, {"G7_INGEST_OUT": str(new), "G7_NO_BASE": "1"})
        panels.insert(1, new)
    c12 = ",".join(f"{y}:{y}{s}" for y in (2011, 2016, 2018) for s in (11, 29, 47, 63))
    c4 = "2011:201111,2011:201129,2016:201611,2016:201629,2018:201811,2018:201829"
    step("801_all", "801_g8_experience.py", [G8 / "experience_all.csv", *panels])
    step("801_12", "801_g8_experience.py", [G8 / "experience_12.csv", *panels], {"G8_CELLS": c12})
    step("801_c4", "801_g8_experience.py", [G8 / "experience_c4.csv", *panels], {"G8_CELLS": c4})
    hold = ",".join(f"{y}:{y}{s}" for y in (2011, 2016, 2018) for s in (71, 89))  # holdout seeds (OLD and PX7e)
    step("801_hold", "801_g8_experience.py", [G8 / "experience_hold.csv", *panels], {"G8_CELLS": hold})
    # the PD9U independent audits' acceptance checks (study 804), arms with full native columns only
    step("804_audit", "804_g8_audit_checks.py", [G8 / "audit_checks.csv", *[p for p in panels if "codex" not in str(p)]],
         {"G8_ARMS": os.environ.get("G8_AUDIT_ARMS", "OLD,PD9U,R8L,PX8d,PX8h")})
    # full 15-ability careers of the 30 audited cases (study 805) and 20-season league drift (study 806)
    step("805_case15", "805_g8_casebook15.py", [G8 / "case15", *[p for p in panels if "codex" not in str(p)]],
         {"G8_CASE15_ARMS": os.environ.get("G8_CASE15_ARMS", "OLD,PD9U,PX8k")})
    step("806_long", "806_g8_longrun.py", [G8 / "longrun.csv", *[p for p in panels if "codex" not in str(p)]],
         {"G8_LONG_ARMS": os.environ.get("G8_LONG_ARMS", "OLD,PD9U,PX8k")})
    # how skills are learned, kept and lost (study 810, G9): the 10-year cells of every arm, NBA beside them
    cells = os.environ.get("G9_CELLS") or ",".join(f"{y}:{y}{s}" for y in (2011, 2016, 2018) for s in (11, 29, 47, 63, 71, 89))
    step("810_skill", "810_g9_skill_audit.py", [G8 / "g9_skill", *[p for p in panels if "codex" not in str(p)]],
         {"G9_ARMS": os.environ.get("G9_ARMS", "OLD,PD9U,R8L,PX8d,PX8h,PX8k,PX8kY,OFF"), "G9_CELLS": cells})
    # whole-player trajectories and persistence of development direction, ratings and game output (study 815)
    step("815_traj", "815_g9_trajectory.py", [G8 / "g9_traj", *[p for p in panels if "codex" not in str(p)]],
         {"G9_ARMS": os.environ.get("G9_ARMS", "OLD,PD9U,R8L,PX8d,PX8h,PX8k,PX8kY,OFF"), "G9_CELLS": cells})
    # development by player type: position-specific box age curves, arm vs NBA (study 816)
    step("816_pos", "816_g9_position.py", [G8 / "g9_pos", *[p for p in panels if "codex" not in str(p)]],
         {"G9_ARMS": os.environ.get("G9_ARMS", "OLD,PX8k"), "G9_CELLS": cells})
    # what the NBA box age curves ask of each skill's yearly mean, through GameSim (study 811)
    for tgt in os.environ.get("G9_TARGETS", "PX8k,R8L,OLD").split(","):
        step(f"811_inverse_{tgt}", "811_g9_box_inverse.py",
             [G8 / "g9_skill" / f"inverse_{tgt}", G8 / "g9_skill/box_gaps.csv", *[p for p in panels if "codex" not in str(p)]],
             {"G9_TARGET_ARM": tgt})
    # real-player careers (study 722) for every arm on its cells: Playground / R8L / G8 arms on 12 cells, C4 on its 6
    if os.environ.get("G8_ONLY") and "722_cases" not in os.environ["G8_ONLY"].split(","):
        return
    cols = ["arm", "start", "seed", "slug", "season", "age", "min", "bpm", "ovr", "pot", "last_team"] + [
        f"r_{k}" for k in ["ins", "dnk", "ft", "fg", "tp", "oiq", "diq", "drb", "pss", "reb", "spd", "jmp", "stre", "endu"]]
    keep = {(int(y), int(s)) for y, s in (c.split(":") for c in (c12 + "," + hold).split(","))}
    parts = []
    for p in panels:
        t = pd.read_parquet(p, columns=cols)
        t = t[pd.Series(list(zip(t.start, t.seed)), index=t.index).isin(keep) & t.arm.isin(CASE_ARMS)]
        parts.append(t)
    case = G8 / "case_panel.parquet"
    pd.concat(parts, ignore_index=True).to_parquet(case, index=False)
    step("722_cases", "722_g7_casebook_review.py", [], {"G7_PANEL": str(case), "G7_ARMS": ",".join(CASE_ARMS),
                                                        "G7_OUT": str(G8 / "casebook_g8.md")})


if __name__ == "__main__":
    main(sys.argv[1:])
