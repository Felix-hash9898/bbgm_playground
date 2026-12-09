"""Growth round 7, study 14: replay the independent audit's own estimators on the R7 native runs.

usage: 714_g7_audit_replay.py R7_RUN_DIR X [X ...]      (X in PD9U R7A R7B ...)

For each candidate X the audit's two-arm pipeline runs on OLD + X over the same six development cells (2011 / 2016 /
2018 openings, seeds 11 and 29; shared OLD opening, ten seasons):
  audit.py            native_frames, summarize_growth, paired_performance, shooting, careers
  diagnostics.py      transition_shots, three_role, exposure, bounds, long_careers, veteran_exits
  longitudinal.py     persist_native, persist_performance, role_mobility, mapping, potential, paired_cells
  reconcile.py        role_decomposition, mobility, rookie_years
  player_paths/       build_paths.reconstruct, screen_paths (attach_context, annual_creation_boundary,
                      individual_screen, skill_steps, skill_windows, episodes),
                      basketball_evidence (evaluate_blocks, channel_summary, link_large_moves,
                      consecutive_reversals, free_throw_aging)
Several audit functions compare the arm named 'PD9U' with 'OLD' by name, so X runs under the name PD9U and every
output is relabelled back to X afterwards. The PD9U pair reruns the audit itself; its tables are checked against the
audit's published tables (printed at the end) before any candidate result is read.
OLD / PD9U payloads: results/pd9u_independent/native/run_47738518202; candidate payloads: R7_RUN_DIR.
Output: results/g7/audit_replay/<X>/
Pooled development + held-out: G7_CELLS=all G7_RUNS=<dir>:<dir>:... G7_REPLAY_OUT=results/g7/audit_replay_pooled
Held-out seeds: G7_CELLS=holdout G7_BASE_RUN=<holdout run dir> G7_REPLAY_OUT=results/g7/audit_replay_holdout
  714_g7_audit_replay.py <holdout run dir> PD9U X ...   (OLD and PD9U then come from the held-out run itself)
"""
import os
import hashlib
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
AUD = ROOT / "results/pd9u_independent"
PP = AUD / "player_paths"
sys.path.insert(0, str(PP))
sys.path.insert(0, str(AUD))
import audit as A  # noqa: E402
import diagnostics as D  # noqa: E402
import longitudinal as L  # noqa: E402
import reconcile as RC  # noqa: E402
import validate as V  # noqa: E402
import build_paths as BP  # noqa: E402
import screen_paths as S  # noqa: E402
import basketball_evidence as E  # noqa: E402

AUDIT_RUN = AUD / "native/run_47738518202"
DEV = [(2011, 201111), (2011, 201129), (2016, 201611), (2016, 201629), (2018, 201811), (2018, 201829)]
HOLDOUT = [(2011, 201147), (2011, 201163), (2016, 201647), (2016, 201663), (2018, 201847), (2018, 201863)]
CELLS = {"holdout": HOLDOUT, "all": DEV + HOLDOUT}.get(os.environ.get("G7_CELLS", ""), DEV)
# explicit cells (fresh held-out): G7_CELL_LIST=2011:201177,2016:201677,...
if os.environ.get("G7_CELL_LIST"):
    CELLS = [tuple(int(v) for v in c.split(":")) for c in os.environ["G7_CELL_LIST"].split(",")]
BASE_RUN = Path(os.environ["G7_BASE_RUN"]) if os.environ.get("G7_BASE_RUN") else AUDIT_RUN
# pooled replay (G7_CELLS=all): every run directory to search for a cell, ':'-separated
SEARCH = [Path(x) for x in os.environ.get("G7_RUNS", "").split(":") if x]


def find_root(default, arm, start, seed):
    for root in [default] + SEARCH:
        if (root / f"shared__{arm}__{start}__{seed}").is_dir():
            return root
    raise FileNotFoundError(f"no cell shared__{arm}__{start}__{seed} in {[default] + SEARCH}")
OUT = ROOT / os.environ.get("G7_REPLAY_OUT", "results/g7/audit_replay")


def load_cell(root, arm, start, seed):
    d = root / f"shared__{arm}__{start}__{seed}"
    name = f"full__{start}__{arm}__{seed}.json.gz"
    sums = dict(reversed(line.split()) for line in (d / "sha256.txt").read_text().splitlines())
    assert hashlib.sha256((d / name).read_bytes()).hexdigest() == sums[name], f"checksum {d / name}"
    assert "1 passed" in (d / "vitest.log").read_text(), f"vitest {d}"
    beats = [json.loads(s) for s in (d / "heartbeat.jsonl").read_text().splitlines()]
    assert not any(b["event"] in {"error", "failed"} for b in beats), f"heartbeat {d}"
    payload = V.read_payload(d / name)
    assert payload["selfTest"]["ok"] and payload["years"] == 10 and payload["arm"] == arm, d
    assert [x["season"] for x in payload["snapshots"]] == list(range(start + 1, start + 11)), d
    return payload


def relabel(out, x):
    if x == "PD9U":
        return
    for f in out.glob("*.csv"):
        t = pd.read_csv(f, low_memory=False)
        obj = t.select_dtypes(include="object").columns
        if len(obj):
            t[obj] = t[obj].replace({"PD9U": x})
        t.to_csv(f, index=False, float_format="%.5f")
    for f in out.glob("*.parquet"):
        t = pd.read_parquet(f)
        if "arm" in t:
            t["arm"] = t.arm.replace({"PD9U": x})
            t.to_parquet(f, index=False)


def run_pair(r7_root, x):
    out = OUT / x
    out.mkdir(parents=True, exist_ok=True)
    audits = {}
    for start, seed in CELLS:
        for arm in ("OLD", x):
            p = load_cell(find_root(BASE_RUN if arm in ("OLD", "PD9U") else r7_root, arm, start, seed), arm, start, seed)
            p["arm"] = "OLD" if arm == "OLD" else "PD9U"
            audits[(start, seed, p["arm"])] = p
    study = ROOT
    # --- audit.py
    sim, trace, prospects = A.native_frames(audits)
    sim = A.box_rates(sim)
    nba = A.box_rates(A.nba_frame(study))
    era_peers = nba[nba.season.between(int(sim.season.min()), int(nba.season.max()))].copy()
    compare = pd.concat([sim[sim.season <= int(nba.season.max())], era_peers], ignore_index=True)
    compare.loc[compare.arm != "NBA", "max_game_season"] = compare.loc[
        compare.arm != "NBA", "max_game_season"].clip(upper=int(nba.season.max()))
    A.put(trace, out, "offseason_transitions")
    A.put(prospects, out, "draft_cohorts")
    sim.to_parquet(out / "sim_player_seasons.parquet", index=False)
    A.summarize_growth(trace, out)
    sample = A.paired_performance(compare, out)
    A.shooting(sample, out)
    A.careers(sim, nba, prospects, out)
    trace = pd.read_csv(out / "offseason_transitions.csv")
    # --- diagnostics.py
    frame = pd.concat([sim[sim.season.between(2011, 2025)], nba[nba.season.between(2011, 2025)]], ignore_index=True)
    frame["age_band"] = A.bands(frame.age)
    D.transition_shots(frame, out)
    D.three_role(frame, out)
    D.exposure(sim, nba, trace, out)
    D.bounds(sim, trace, out)
    D.long_careers(sim, nba, out)
    D.audit_population(sim, trace, out)
    vframe = frame.copy()
    vframe.loc[vframe.arm.ne("NBA"), "max_game_season"] = vframe.loc[
        vframe.arm.ne("NBA"), "max_game_season"].clip(upper=int(nba.season.max()))
    D.veteran_exits(vframe, out)
    # --- longitudinal.py (rank_summary needs the opening probes: not rerun)
    L.persist_native(trace, out)
    L.persist_performance(frame, out)
    L.role_mobility(frame, out)
    L.mapping(frame, trace, out)
    L.potential(sim, out)
    L.paired_cells(frame, out)
    # --- reconcile.py (published_arm_check reads the R6 archive: not rerun)
    rframe = pd.concat([sim[sim.season <= 2025], nba[nba.season >= 2011]], ignore_index=True)
    RC.role_decomposition(rframe, out)
    RC.mobility(rframe, out)
    RC.rookie_years(rframe, out)
    # --- player_paths
    rows, people = [], []
    for p in audits.values():
        r, pop, _ = BP.reconstruct(p)
        rows.extend(r)
        people.extend(pop)
    native = BP.rates_and_positions(rows)
    native.to_parquet(out / "native_player_years.parquet", index=False)
    specs = S.load_weights(BP.REPO)
    nat = S.attach_context(native, specs)
    index = pd.DataFrame(people)
    d = S.individual_screen(nat, index, out)
    S.skill_steps(d, out)
    S.annual_creation_boundary(nat, out, "native")
    S.skill_windows(nat, out, "native", (3, 4, 5))
    S.episodes(d, out)
    sim2 = E.identities(nat, True)
    real = E.identities(pd.read_parquet(PP / "tables/nba_player_years.parquet"), False)
    observed = pd.concat([sim2, real[real.season >= 2011]], ignore_index=True)
    blocks = E.evaluate_blocks(observed, out, "native")
    E.channel_summary(blocks, out, "native")
    E.link_large_moves(sim2, out)
    E.consecutive_reversals(sim2, out)
    E.free_throw_aging(pd.concat([sim2, real], ignore_index=True), out, "native")
    relabel(out, x)
    print(f"{x}: replay written to {out}")


def check_against_audit():
    """The PD9U pair must reproduce the audit's published tables."""
    pairs = [("native_technical_by_age.csv", ["arm", "age"], "rate", PP / "tables"),
             ("healthy_same_team_reversal_counts.csv", ["arm", "skill"], "reversals", PP / "tables"),
             ("five_season_careers.csv", None, "actual_mp5", AUD / "tables"),
             ("three_point_role_diagnostics.csv", None, "mean_rel_tpar", AUD / "tables"),
             ("potential_check.csv", None, None, AUD / "tables")]
    for name, keys, col, ref_dir in pairs:
        mine, ref = OUT / "PD9U" / name, ref_dir / name
        if not (mine.exists() and ref.exists()):
            print("missing", name)
            continue
        a, b = pd.read_csv(mine), pd.read_csv(ref)
        same = a.shape == b.shape and (col is None or abs(a[col].sum() - b[col].sum()) < 1e-6 * max(1, abs(b[col].sum())))
        print(f"{name}: replay {a.shape} vs audit {b.shape}  {'MATCH' if same else 'DIFF'}")


if __name__ == "__main__":
    r7 = Path(sys.argv[1])
    for x in sys.argv[2:]:
        run_pair(r7, x)
    if "PD9U" in sys.argv[2:] and CELLS == DEV and BASE_RUN == AUDIT_RUN:
        check_against_audit()
