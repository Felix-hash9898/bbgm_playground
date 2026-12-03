#!/usr/bin/env bash
# Build stages of the Growth-main chain.
# usage: build_main_chain.sh <root> <stage>:<flags>...
#   stage names: m0 (main), mke6 (main + GameSim CPU + durable chain + ke6), mkc (mke6 + candidate.patch),
#                mkv (main + delivery.patch, the squashed delivery commit). A suffix after the base name
#                (m0u, mkvu) only names a separate build directory.
#   flags: t = run tests before instrumentation, r = RNG trace, p = recovery probe,
#          u = uninstrumented production build (no perf hooks at all)
set -euo pipefail
root="$1"; shift
ws="$GITHUB_WORKSPACE"
main="$RUNNER_TEMP/main-src"
if [[ ! -d "$main" ]]; then
  mkdir -p "$main"
  git -C "$main" init --quiet
  git -C "$main" fetch --quiet --depth=1 "https://github.com/$GITHUB_REPOSITORY.git" "$MAIN"
  git -C "$main" checkout --quiet --detach FETCH_HEAD
fi
mkdir -p "$root" "$ws/receipts"
for spec in "$@"; do
  stage="${spec%%:*}"; flags="${spec#*:}"
  dir="$root/$stage"
  mkdir -p "$dir"
  git -C "$main" archive HEAD .browserslistrc LICENSE.md package.json pnpm-lock.yaml \
    tsconfig.json vitest.config.ts eslint.config.js tools/pre-test.ts tools/build tools/lib \
    tools/watch tools/babel-plugin-sport-functions public data src | tar -x -C "$dir"
  git -C "$dir" init --quiet
  if [[ "$stage" == mkv* ]]; then
    # mkva, mkvb ...: delivery-<stage>.patch when present (a rerun link such as mkvar shares mkva's build).
    if [[ -f "$ws/delivery-$stage.patch" ]]; then
      git -C "$dir" apply "$ws/delivery-$stage.patch"
    else
      git -C "$dir" apply "$ws/delivery.patch"
    fi
  elif [[ "$stage" != m0* ]]; then
    git -C "$dir" apply "$ws/game-cpu-growth-k.patch"
    for patch in idb-native-candidate player-history-candidate daily-player-journal parity-day-cpu \
      parity-game-cpu parity-durable-paths parity-retained parity-view-refresh parity-substitution \
      parity-stat-fields parity-packed-history-validation parity-batch-copy; do
      git -C "$dir" apply "$ws/$patch.patch"
    done
    git -C "$dir" apply "$ws/bisect/ke6.patch"
  fi
  if [[ "$stage" == mkc ]]; then git -C "$dir" apply "$ws/candidate-growth-main.patch"; fi
  cd "$dir"
  npm exec --yes --package=pnpm@10 -- pnpm install --frozen-lockfile --ignore-scripts --prefer-offline
  if [[ ! -x "$RUNNER_TEMP/.playwright-done" ]]; then
    node_modules/.bin/playwright install --with-deps chromium
    touch "$RUNNER_TEMP/.playwright-done"; chmod +x "$RUNNER_TEMP/.playwright-done"
  fi
  if [[ "$flags" == *t* ]]; then
    node --run pre-test
    node_modules/.bin/vitest run --project basketball --maxWorkers=1 --no-file-parallelism \
      src/worker/db/Cache.test.ts src/worker/core/game/play.transaction.test.ts \
      src/worker/core/game/play.orchestration.test.ts src/worker/util/logEvent.gameDay.test.ts \
      src/worker/core/game/loadTeams.basketball.test.ts \
      src/worker/core/GameSim.basketball/performanceReuse.test.ts \
      src/worker/core/GameSim.basketball/dynamicMinutesGameSim.test.ts \
      src/worker/core/GameSim.basketball/usageOverloadIntegration.test.ts \
      src/worker/core/GameSim.basketball/injuryRotationRealRoster.test.ts \
      src/worker/core/GameSim.basketball/turnoverAttribution.test.ts \
      src/worker/core/GameSim.basketball/usageMarginalShotQuality.test.ts \
      src/worker/core/contracts/contractLimits.test.ts \
      src/worker/core/contracts/supermaxFreeAgencyLifecycle.test.ts \
      | tee "$ws/receipts/$stage-node.log"
    cp "$ws/chromium.config.ts" perf.chromium.config.ts
    node_modules/.bin/vitest run --config perf.chromium.config.ts --project browser \
      --maxWorkers=1 --no-file-parallelism \
      src/test/playerDayJournal.test.browser.ts src/test/gameAdvanceRecovery.test.browser.ts \
      | tee "$ws/receipts/$stage-native.log"
  fi
  if [[ "$flags" != *u* ]]; then
    python3 "$ws/instrument.py" "$PWD" > "$ws/receipts/$stage-instrumentation.json"
    python3 "$ws/longitudinal_instrument.py" "$PWD" > "$ws/receipts/$stage-longitudinal.json"
    python3 "$ws/four_way_instrument.py" "$PWD"
    if [[ "$flags" == *r* ]]; then python3 "$ws/rng_trace_instrument.py" "$PWD"; fi
    if [[ "$flags" == *p* ]]; then python3 "$ws/parity_recovery_probe.py" "$PWD"; fi
  fi
  node --run build
  cd "$ws"
done
