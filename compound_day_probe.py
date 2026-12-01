"""Build a separate comparison arm that commits at the request/phase boundary."""
from pathlib import Path
import sys

source = Path(sys.argv[1]) / "src/worker/core/game/runDay.ts"
before = 'await cache.flush(undefined, { checkpointToCommit: checkpoint });'
text = source.read_text()
if text.count(before) != 1:
    raise ValueError("game-day commit anchor is missing")
# play's existing end/Stop and phase paths retain their real flush. The
# research build can lose the completed in-memory days before those boundaries.
source.write_text(text.replace(before, "// Research comparator defers persistence to the existing request or phase flush.", 1))
