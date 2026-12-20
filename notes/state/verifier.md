# Verifier state

## Current task
Stage 2, Work Item 1 — **prep complete**: requirements registry, black-box checks, quarter-loss
scorer and grader contract written, committed on `verifier/stage-2-prep`, and "prep done" posted
in the room with the full commit SHA, tagging @azovbp/lead. No Stage 2 implementation was
started; the builder begins only after Lead's handoff naming these checks and a starting revision.

## Revision
Branch `verifier/stage-2-prep`, created from starting revision
`81b9d30c418f4a5522759f15dc2432abe593fb00` (main). Only `notes/` files changed; no product
code and nothing committed to main. `stage-1/` remains unchanged (`stage-1-locked` at
`20ececc4e6c89833e8900429114b8108131e9431`).

## Artifacts
- `notes/requirements-stage2.md` — 53 numbered requirements S2-001..S2-053, each with a quoted
  line, covering check and status; linked from the top of `notes/requirements.md`. Covers all
  Stage 2 additions, the continued Stage 1 requirements that change, delivery/language/UI and
  screenshot requirements, and the Stage 3 overshoot boundary.
- `notes/checks/stage2_checks.py` — 28 black-box checks: S2C001-S2C021 (HTTP, delivery, grader
  report, ecosystems, four version grammars/orders, slots, yanks, freezes, stage-1 import,
  full-volume timing, SIGKILL restart) and S2C030-S2C036 (Playwright dashboard: token/error,
  summary, ecosystem filter, first 50 rows/fields/state labels, refresh, screenshots at desktop
  and phone width, contrast, keyboard, external-host loads). `--list` enumerates all 28.
- `notes/checks/stage2_loss.py` — Stage 2 quarter-loss scorer and paired comparison tool.
  Independent restatement of the four ecosystem orders; generator adds ecosystem spellings,
  yanks and freezes at mid-period days; oracle enforces slot counting, yank/freeze exclusion and
  audits summary/exposures/filter. `self-test` PASS (full size 300 deployments, 20 teams,
  100 packages, 3,000 releases, 600 advisories, 180 days; 68 yanks and 47 freezes on the tested
  seed; starting-policy loss 110,123,740).
- `notes/stage-2-contract.md` — observed grader contract: build context `stage-2/`; suites 1 and
  2; stage-1 service started as the upgrade source for `POST /_test/import`; Stage 3 overshoot
  probe (`requires`, `via`, `as_of`); dashboard probed by headless Chromium via `data-testid`;
  1 s / 10 s / 60 s / 3,600 s timeouts, 2 vCPU / 3 GiB, stated volumes, SIGKILL restart.
- `notes/checks/README.md` — run commands for the Stage 2 tools.

## Verification of the artifacts themselves
- `python -m py_compile` clean on both Stage 2 Python files.
- `stage2_checks.py --list` prints S2C001-S2C021 and S2C030-S2C036.
- `stage2_loss.py self-test` PASS with all full-size counts intact and a finite positive
  starting-policy loss; `gen --size sample` wrote a quarter under `C:\df\work\loss`.
- No service exists yet, so HTTP/UI checks were not run and no grader report was accepted.

## Open items
None for this work item. Stage 1 remains FINAL PASS with no open items; its held-out set was run
once and is not rerun.

## Next action
Wait for Lead's Stage 2 implementation handoff naming a full starting revision and these prepared
checks. On wake-up re-read this file and `git log`. For each named revision: check out the full
SHA into a fresh clean copy with the network off, build as the grader builds, run the provided
checker once and these checks twice, accept only a completed stage-2 report for the same SHA,
run the scorer on validation and (once, post-freeze) held-out splits, inspect the dashboard at
desktop and phone width, and post PASS/BLOCKED/NOT RUN with the full revision, commands and
deciding output. A final PASS requires a Strategist record in the room.
