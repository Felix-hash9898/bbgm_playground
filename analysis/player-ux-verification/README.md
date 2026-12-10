# Player UX verification (branch `feature/player-ux-20261210`)

Everything here runs in GitHub Actions (`.github/workflows/player-ux-verify.yml`),
never on the local M1.

- `compare-errors.mjs`: ESLint/TypeScript results compared with the base
  commit `fb38275a0`; only errors new on the branch fail the job.
- `vitest-files.txt`: targeted Vitest files (basketball project, one worker).
- `e2e/`: real Chromium scenarios that click the built game UI in a fresh
  browser profile (separate IndexedDB, no real saves). Each scenario writes
  frame logs, screenshots and a result file to the `player-ux-verification`
  artifact.
  - `f1-deadline.mjs`: One Day across the trade deadline. Must pass on the
    branch build and is expected to fail on the base build (reproduction).
