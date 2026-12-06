#!/bin/bash
# Ingest one PD-restart cloud run: download, verify (self-test, spec hash, OLD = untouched fb38275a0 file), panel,
# audit transitions, lasting-variance split per arm, PD readout. Sequential (M1 limits). Run from the study dir.
# usage: scripts/309_pd_ingest.sh <run_id> <arm> [<arm> ...]
set -euo pipefail
RUN=$1; shift; ARMS="$@"
PY=/private/tmp/claude-501/s/715197378878/scratchpad/venv/bin/python
D=results/pd_restart/run_$RUN
mkdir -p $D/cells
[ -n "$(ls -A $D/cells 2>/dev/null)" ] || gh run download $RUN -R Felix-hash9898/bbgm_playground -D $D/cells
OLDSHA=$(git -C ../.. show fb38275a0:src/worker/core/player/developSeason.basketball.ts | shasum -a 256 | cut -d' ' -f1)
"$PY" -B - "$D" "$OLDSHA" $ARMS <<'PY'
import sys, json, glob, hashlib
d, oldsha, arms = sys.argv[1], sys.argv[2], sys.argv[3:]
bad = []
for arm in arms:
    import re
    base = re.sub(r"[EG]\d+", "", arm)
    entry = "".join(re.findall(r"E\d+", arm[len(base):])); gen = "".join(re.findall(r"G\d+", arm[len(base):]))
    h = lambda f: hashlib.sha256(open(f"cloud/pd/{f}.json", "rb").read()).hexdigest()
    wants = [oldsha] if arm == "OLD" else [h(base)] + ([h(entry)] if entry else []) + ([h(gen)] if gen else [])
    cells = sorted(glob.glob(f"{d}/cells/{arm}__*"))
    for c in cells:
        st = json.load(open(f"{c}/selftest.json"))
        src = open(f"{c}/source.txt").read()
        if not st.get("ok") or any(w not in src for w in wants) or not glob.glob(f"{c}/full__*.json.gz"):
            bad.append(c)
    print(arm, len(cells), "cells; ok:", len(cells) - len([b for b in bad if f"/{arm}__" in b]))
if bad:
    print("BAD", bad); sys.exit(1)
PY
"$PY" -B scripts/198_rd_perf_panel.py rd$RUN "$D/cells/*/full__*.json.gz" 2>&1 | grep -v -i warn | tail -2
AUDIT_ONLY_NEW=1 AUDIT_TAG=_rd$RUN "$PY" -B scripts/180_growth_audit_panel.py "$D/cells/*/full__*.json.gz" 2>&1 | grep -v -i warn | tail -2
for a in $ARMS; do
  echo "== $a 225"; RD_IND_RUN=$RUN "$PY" -W ignore scripts/225_rd_physical.py $a 2>&1 | tail -2 || echo "225 $a failed"
  echo "== $a 226"; RD_IND_RUN=$RUN "$PY" -W ignore scripts/226_rd_permanence.py $a 2>&1 | grep -v "j = " | tail -2 || echo "226 $a failed"
  mkdir -p "$D/physical_$a"; cp -R "results/growth_rd/physical/$a/." "$D/physical_$a/" 2>/dev/null || true
done
"$PY" -W ignore scripts/310_pd_score.py $RUN > $D/score.txt 2>&1 || { tail -5 $D/score.txt; exit 1; }
echo "ingested $RUN -> $D"
