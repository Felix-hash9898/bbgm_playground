# Local execution constraints

This workspace is used on a MacBook Air M1. Apply these limits to all work here:

- Run at most one Node/Vitest test or performance task at any time.
- Invoke Vitest with `--maxWorkers=1 --no-file-parallelism`.
- Run browser tests with exactly one browser engine at a time.
- Never run tests, builds, lint, or performance experiments concurrently with each other.
- Do not run long simulation batches. Use the smallest experiment sufficient to identify a bottleneck or validate a change.
- Preserve unrelated worktree changes and research files. Never modify the user's original league archive or push without explicit authorization.

# Standing authorization: player growth / career realism research

Given directly by the user on 2026-11-24. It applies only to `analysis/player-aging-calibration/`.

- Authorized without asking again: free GitHub Actions cloud runs, commits, pushes and tags on isolated research branches of the `personal` remote, triggering experiments, downloading results, scoring, archiving and iterating. Stage order, supplementary experiments and long runs are decided by the evidence, not by a new approval.
- Still needs the user: anything paid, production deployment, destructive operations, and changes to `main` or other shared branches.
- Run multi-season simulations in the cloud. Local work stays within the limits above (source research, static analysis, the smallest necessary tests).
- Injury mechanism work is outside this project. Do not expand into contracts, trades or other projects, and protect production source, original saves and other agents' work.
