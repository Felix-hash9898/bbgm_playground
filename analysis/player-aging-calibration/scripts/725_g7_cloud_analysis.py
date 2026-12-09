"""Growth round 8, study 25: the heavy 21-cell analysis, run in GitHub Actions (the local machine is too small).

usage: 725_g7_cloud_analysis.py RUN_DIR [RUN_DIR ...]      (the downloaded native runs; the first one holds R8T)
Arms (G7_PANEL_ARMS, default OLD PD9U R8Q R8L R8T) on 21 cells: 2011 / 2016 / 2018 openings x seeds 11 29 47 63 77 89 97.
  1. panel   710 ingest of every run (no base) + the audit's own OLD / PD9U development rows -> all21_player_years.parquet
  2. replay  714 audit estimators for PD9U R8Q R8L R8T on the 21 cells -> audit_replay_all21/
  3. studies 701 713 702 704 711 on the panel (suffix _all21)
  4. accept  716 for PD9U R8Q R8L R8T -> acceptance_all21.md
  5. judge   726 preregistered R8T checks -> judge_r8t_all21.txt
  5b. box   732 box-channel growth by age vs NBA (G7_BOX_ARMS) -> box_gaps_all21.csv
  6. cases   722 casebook for OLD PD9U R8L R8T -> casebook_review_all21.md
G7_MODE=stats runs only the panel, 734 (seed jackknife of the panel acceptance items) and 735 (upper tail, rank persistence).
Each step runs one after another; a failed step is logged and the next step still runs. Logs: results/g7/cloud_logs/.
"""
import os
import subprocess
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
G7 = ROOT / "results/g7"
PP = ROOT / "results/pd9u_independent/player_paths"
ARMS = os.environ.get("G7_PANEL_ARMS", "OLD,PD9U,R8Q,R8L,R8T").split(",")
REPLAY = os.environ.get("G7_REPLAY_ARMS", "PD9U,R8Q,R8L,R8T").split(",")
ACCEPT = os.environ.get("G7_ACCEPT_ARMS", "PD9U,R8Q,R8L,R8T").split(",")
CASES = os.environ.get("G7_CASE_ARMS", "OLD,PD9U,R8L,R8T")
SEEDS = os.environ.get("G7_SEEDS", "11,29,47,63,77,89,97").split(",")
CELLS = [(y, int(f"{y}{s}")) for y in (2011, 2016, 2018) for s in SEEDS]
PANEL = G7 / "all21_player_years.parquet"
LOGS = G7 / "cloud_logs"


def cap_memory():
    """Cap each step's address space below the 16 GB runner, so an oversized step fails alone (MemoryError)
    instead of taking the runner down with every result."""
    import resource
    gb = float(os.environ.get("G7_MEM_CAP_GB", "0"))  # 0 = no cap: RLIMIT_AS counts virtual memory, 13 GB broke the ingest
    if gb > 0:
        resource.setrlimit(resource.RLIMIT_AS, (int(gb * 2**30), int(gb * 2**30)))


def step(name, script, args=(), env=None):
    LOGS.mkdir(parents=True, exist_ok=True)
    with open(LOGS / f"{name}.log", "w") as f:
        r = subprocess.run([sys.executable, "-I", str(ROOT / "scripts" / script), *args], cwd=ROOT,
                           env={**os.environ, **(env or {})}, stdout=f, stderr=subprocess.STDOUT, preexec_fn=cap_memory)
    print(name, "exit", r.returncode, flush=True)
    return r.returncode


def build_panel(dirs):
    if os.environ.get("G7_PANEL_READY") == "true" and PANEL.exists():  # restored from the Actions cache
        print("panel restored", PANEL.stat().st_size, flush=True)
        return
    new = G7 / "cloud_new_player_years.parquet"
    if step("710_ingest", "710_g7_ingest.py", dirs, {"G7_INGEST_OUT": str(new), "G7_NO_BASE": "1"}):
        raise SystemExit("ingest failed")
    base = pd.read_parquet(PP / "tables/native_player_years.parquet")
    add = pd.read_parquet(new)
    cols = [c for c in base.columns if c in add.columns]
    t = pd.concat([base[cols], add[cols]], ignore_index=True)
    cell = pd.Series(list(zip(t.start, t.seed)), index=t.index)
    t = t[t.arm.isin(ARMS) & cell.isin(CELLS)]
    t = t.drop_duplicates(["arm", "start", "seed", "pid", "season"], keep="first")
    t.to_parquet(PANEL, index=False)
    n = t.groupby("arm").apply(lambda g: g[["start", "seed"]].drop_duplicates().shape[0])
    print("panel cells per arm", n.to_dict(), "rows", t.groupby("arm").size().to_dict(), flush=True)
    missing = [a for a in ARMS if n.get(a, 0) != len(CELLS)]
    if missing:
        raise SystemExit(f"panel incomplete for {missing}")


def main(dirs):
    build_panel(dirs)
    if os.environ.get("G7_MODE") == "stats":  # study 34 jackknife + study 35 tail / rank persistence, no replay
        step("734_jackknife", "734_g7_jackknife.py", [str(PANEL), str(G7 / "jackknife_all21.csv"), *ACCEPT])
        step("735_tail_rank", "735_g7_tail_rank.py", [str(PANEL), str(G7 / "tail_rank_all21.csv")])
        return
    # the audit replay holds two whole worlds per arm in memory: 42 cells exceed the 16 GB runner, so it can run on a
    # subset (G7_REPLAY_SEEDS) while the panel studies use every cell
    rs = os.environ.get("G7_REPLAY_SEEDS")
    rcells = [(y, int(f"{y}{s}")) for y in (2011, 2016, 2018) for s in rs.split(",")] if rs else CELLS
    cl = ",".join(f"{y}:{s}" for y, s in rcells)
    for x in REPLAY:  # one process per arm: memory is released between arms
        step(f"714_replay_{x}", "714_g7_audit_replay.py", [dirs[0], x],
             {"G7_CELL_LIST": cl, "G7_RUNS": ":".join(dirs), "G7_REPLAY_OUT": "results/g7/audit_replay_all21"})
    env = {"G7_NATIVE": "1", "G7_PANEL": str(PANEL), "G7_SUFFIX": "_all21"}
    for name, script in (("701", "701_g7_change_persistence.py"), ("713", "713_g7_permanent_z.py"),
                         ("702", "702_g7_skill_comovement.py"), ("704", "704_g7_vet_ft.py"),
                         ("711", "711_g7_native_checks.py")):
        step(name, script, (), env)
    step("716_accept", "716_g7_acceptance.py", ACCEPT,
         {**env, "G7_REPLAY_OUT": "results/g7/audit_replay_all21"})
    step("726_judge", "726_g7_judge_r8t.py", [str(PANEL)])
    step("732_box_gaps", "732_g7_box_gaps.py", [str(PANEL), "results/g7/audit_replay_all21", str(G7 / "box_gaps_all21.csv"),
                                                *os.environ.get("G7_BOX_ARMS", "PD9U,R8L").split(",")])
    step("722_cases", "722_g7_casebook_review.py", (),
         {"G7_PANEL": str(PANEL), "G7_ARMS": CASES, "G7_OUT": str(G7 / "casebook_review_all21.md")})


if __name__ == "__main__":
    main(sys.argv[1:])
