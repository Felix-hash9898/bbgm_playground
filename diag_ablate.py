"""Diagnostic upper-bound builds. NEVER shipped: they break durability on purpose.

usage: diag_ablate.py <root> <knob>[,<knob>...]

  nodurable   game days are not committed one by one; everything reaches IndexedDB
              in the single flush that ends the command (like Official).
              Upper bound of any per-day storage architecture.
  nockpt      game days take no rollback checkpoint (no snapshots, no journal capture).
              Combined with nodurable: the in-memory compute floor of the product.
"""
from pathlib import Path
import sys

root = Path(sys.argv[1]) / "src/worker"
knobs = set(sys.argv[2].split(","))


def patch(path, old, new):
    text = path.read_text()
    if text.count(old) != 1:
        raise ValueError(f"{path}: anchor found {text.count(old)} times: {old[:60]!r}")
    path.write_text(text.replace(old, new))


if "nodurable" in knobs:
    patch(root / "core/game/runDay.ts",
          """		await cache.flush(undefined, {
			checkpointToCommit: checkpoint,
			updateLastPlayed: false,
			overlapCommit,
		});""",
          """		// DIAGNOSTIC nodurable: no per-day commit.
		void overlapCommit;""")

if "nockpt" in knobs:
    patch(root / "db/Cache.ts",
          """		this._mutationCheckpoint = checkpoint;
		let completed = false;""",
          """		// DIAGNOSTIC nockpt: nothing is captured.
		checkpoint.active = false;
		let completed = false;""")

unknown = knobs - {"nodurable", "nockpt"}
if unknown:
    raise ValueError(f"unknown knobs {unknown}")
print(f"diagnostic build: {sorted(knobs)}")
