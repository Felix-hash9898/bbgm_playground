#!/bin/bash
# Growth R6: download a native run, verify per-cell hashes / self-tests / spec names, and rebuild the panel.
# usage: scripts/364_g6_ingest.sh <run id>
set -euo pipefail
RUN="$1"
ST="/Users/felixhuang/Desktop/bbgm/zengm - playground/analysis/player-aging-calibration"
OUT="$ST/results/g6_native/run_$RUN"
mkdir -p "$OUT"
gh run download "$RUN" -R Felix-hash9898/bbgm_playground -D "$OUT"
PY=/private/tmp/claude-501/s/715197378878/scratchpad/venv/bin/python
for d in "$OUT"/*__*__*; do
  (cd "$d" && shasum -a 256 -c sha256.txt >/dev/null && echo "ok  $(basename "$d")") || echo "BAD $(basename "$d")"
done
"$PY" - "$OUT" <<'PYEOF'
import glob, json, sys, os
for d in sorted(glob.glob(sys.argv[1] + "/*__*__*")):
    s = json.load(open(d + "/selftest.json"))
    src = open(d + "/source.txt").read()
    print(os.path.basename(d), "selftest", s["ok"], s.get("specName"), "corrFtTp", round(s["corrFtTp"], 3), "growthPD in source:", "growthPD" in src)
PYEOF
"$PY" "$ST/scripts/350_g6_panel.py" | tail -30
