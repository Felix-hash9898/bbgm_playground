# Player UX verification (branch `feature/player-ux-20261210`)

Everything here runs in GitHub Actions (`.github/workflows/player-ux-verify.yml`),
never on the local M1.

- `compare-errors.mjs`: ESLint/TypeScript results compared with the base
  commit `fb38275a0`; only errors new on the branch fail the job.
- `compare-format.mjs`: oxfmt, failing only on lines the branch newly leaves
  unformatted (some files were not oxfmt-clean at base).
- `vitest-files.txt`: targeted Vitest files (basketball project, one worker).
- `e2e/`: real Chromium scenarios that click the built game UI in a fresh
  browser profile (separate IndexedDB, no real saves). Each scenario writes
  screenshots, state dumps and a result file to the `player-ux-verification`
  artifact.
  - `f1-deadline.mjs`: One Day across the trade deadline. Must pass on the
    branch build and is expected to fail on the base build (reproduction).
  - `f2-rest.mjs`: Rest a starter from the Roster page, cancel and rest again,
    reload, play the next game, check the box score ("DNP - Rest"), the
    rotation plan and the five-player limit.
  - `f3-regrow.mjs`: God Mode Regrow. Plays a short season to the next
    preseason so the real yearly growth runs, regrows one player in the
    preseason and another in the regular season after games, and checks what
    must and must not change, the 2-per-season limit and a reload.
