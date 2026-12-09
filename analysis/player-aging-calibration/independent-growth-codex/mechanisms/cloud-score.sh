#!/usr/bin/env bash
set -euo pipefail

score_root=$1
study=analysis/player-aging-calibration/independent-growth-codex
audit="$study/mechanisms"
request="$audit/CLOUD_SCORE_REQUEST.json"
[[ "${GITHUB_ACTIONS:-}" == "true" && "$PWD" == "$GITHUB_WORKSPACE" ]]
(cd "$audit" && sha256sum --check cloud-scoring-inputs.sha256)
tar -xzf "$audit/cloud-scoring-inputs.tar.gz"
mapfile -t cells < <(jq -r '.cells[]' "$request")
mapfile -t arms < <(jq -r '.arms[]' "$request")
out="$score_root/results"
python "$audit/score_leagues.py" --git "$PWD" --native "$score_root/candidate" --control "$score_root/control" \
  --commit "$(jq -r .candidate_commit "$request")" --c4-commit "$(jq -r .control_commit "$request")" \
  --cells "${cells[@]}" --arms "${arms[@]}" --out "$out"
python "$audit/audit_native.py" --only-explicit --native "$out/native_ratings_and_stats.parquet" --out "$out/trajectories"
python "$audit/scorecard.py" "$out" --arms "${arms[@]}"
python "$audit/interpret_paths.py" --native "$out/native_ratings_and_stats.parquet" \
  --observational "$out/trajectories" --out "$out/context"
python "$audit/score_cases.py" --native "$out/native_ratings_and_stats.parquet" --out "$out/context"
cp "$request" "$out/score_request.json"
git rev-parse HEAD HEAD:src > "$out/source.txt"
(
  cd "$out"
  find . -name '*.csv' -o -name '*.json' -o -name '*.parquet' | LC_ALL=C sort |
    while IFS= read -r file; do sha256sum "$file"; done > sha256.txt
)
