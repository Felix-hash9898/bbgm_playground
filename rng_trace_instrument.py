"""Attribute seeded random draws to instrumented stages, game days and games.

Run after instrument.py, longitudinal_instrument.py and four_way_instrument.py.
Benchmark-only: it edits the scratch tap module and never changes game logic.
"""
from pathlib import Path
import sys


def replace(path, before, after):
    source = path.read_text()
    if source.count(before) != 1:
        raise ValueError(f"{path}: expected one anchor {before!r}, found {source.count(before)}")
    path.write_text(source.replace(before, after))


tap = Path(sys.argv[1]) / "src/worker/util/performanceAuditTap.ts"
replace(tap, "let draws = 0;", "let draws = 0;\nlet gameDraws: number[] = [];\n"
        "function recordDraws(label: string, count: number) {\n"
        "    if (!active) return;\n"
        "    const value = active[label] as any;\n"
        "    if (value) value.draws = (value.draws ?? 0) + count;\n"
        "    if (label === \"GameSim\") gameDraws.push(count);\n"
        "}")
replace(tap, """    const start = performance.now();
    try { return run(); } finally { record(label, performance.now() - start); }""",
        """    const start = performance.now();
    const before = draws;
    try { return run(); } finally { record(label, performance.now() - start); recordDraws(label, draws - before); }""")
replace(tap, """    const start = performance.now();
    try { return await run(); } finally { record(label, performance.now() - start); }""",
        """    const start = performance.now();
    const before = draws;
    try { return await run(); } finally { record(label, performance.now() - start); recordDraws(label, draws - before); }""")
replace(tap, "    draws = 0;\n", "    draws = 0;\n    gameDraws = [];\n")
replace(tap, "stages: active, draws, seed: nextSeed,", "stages: active, draws, gameDraws, seed: nextSeed,")
replace(tap, "boundaries.push({at: performance.now() - measuredStart, games: active.GameSim?.calls ?? 0});",
        "boundaries.push({at: performance.now() - measuredStart, games: active.GameSim?.calls ?? 0, draws});")
print('{"rngTrace": true}')
