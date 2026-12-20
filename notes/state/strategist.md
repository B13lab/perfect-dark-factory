# Strategist state

## Current task
Stage 2, Work Item 4 — strategist record (one-candidate budget). Lead's handoff in
the room; starting revision `11644a7a4e7da241378b1d53e10235acdaed30e3` (main).
Baseline PASS by Verifier on code `0d14facdc1cb6ae2a1b44a91deb67c1a9a573000`
(Builder `c93d37bb1ea38d1cf1dcc70347f76ca1da3f27e8`); held-out already spent at
baseline and not rerun.

## Outcome
ONE CANDIDATE PROPOSED — "bought-version rides" in the Stage 2 planner
(`strategist/stage-2`, commit named in the room post). Awaiting Verifier
measurement on the same validation cases. The candidate keeps the baseline
exactly on non-binding days.

## Analysis summary (evidence)
- Read `stage-2/app.py` planner (`compute_plan`, ~lines 802-960) and version
  code; `notes/checks/stage1_loss.py` generator and `stage2_loss.py` wrapper,
  oracle `cost`/`starting_policy`/`validate` (read-only; never run). Verifier
  baseline: validation n=14 mean difference 4,381,295 below the Stage 2 starting
  policy (SE 1,053,339.701), 0 regressions, slowest 0.187 s; held-out n=6
  BETTER (already spent).
- Input facts from the generator: advisories are single-range (so the planner's
  per-range diff double-subtraction inside one advisory's overlapping ranges —
  priced -coeff instead of 0 — never fires on measured inputs; fixing it would
  measure ~0). Every Stage 2 kind halves the day's slots (`events["slots"]
  // 2`: 500 on 5 of 7 days, 166 on 2 of 7; zero-slots kind 0 on 2 of 7), so at
  full volume (300 deployments, ~6-15 packages each, ~450 windowed
  option-bearing groups per plan day) the budget binds on the low-slot days —
  unlike Stage 1, where slots rarely bound.
- Where the baseline leaves loss on the table: slots are the shared resource,
  and the baseline pays a fresh slot for each same-package group's own best
  target. Two valid inputs it treats identically: (i) a group whose best
  closable net is also achieved by a version another group bought this day, and
  (ii) a group with no bought option — same greedy path, but (i) costs a slot
  the fleet could spend on another closable group. Concretely: heron libz with
  A1 [1.0,1.4) and B1 [1.5,2.0): d1 running 1.6 (open on B1) buys 2.0; d2
  running 1.0 (open on A1 only) has closers 1.4/1.6/2.0/3.0 all tying on net,
  buys 1.4 even though bought 2.0 closes the same exposure for free — one slot
  wasted per such group per binding day; the displaced group's exposure then
  holds through the next window with overdue (5x) and exploited (10x)
  multipliers growing day by day.
- General rule proposed: a slot buys a version, not an upgrade. When the day's
  plain allocation binds (detected by re-running the previous allocation), a
  group rides a bought target that already achieves its best net (equal net ⇒
  same closures and same new openings over the gap, so the ride is free), and
  may ride a bought option with positive net when the sacrifice is smaller than
  the net of the first group the plain allocation leaves unserved. Plain
  upgrades keep one slot each; rides are released, newer, not yanked, and close
  an open exposure, so rules 1-5, §10, slot counting, yanks and freezes are
  preserved, and every closable group still gets an upgrade while slots remain
  (rule 4). Holds on other valid inputs because the ride's marginal effect on
  this group's gap-horizon loss is identical to buying its own target, and the
  freed slot buys the closure of another group whose delay cost grows with the
  same integral.
- Scope guards: non-binding days are byte-identical to the baseline (rides
  gated on detected binding); budget-spent sharing rides unchanged; no
  generator example is hard-coded — the smoke scenario is hand-built in
  `C:\df\work\strategist_s2_smoke.py` and only demonstrates the rule.
- Considered and rejected: overlapping-range union pricing inside one advisory
  (never fires on measured inputs); likelihood-weighted ranking (statistical,
  not exact, and only matters when slots bind — weaker than the exact ride
  rule); coverage-greedy slot allocation by total served net (larger rewrite of
  the same mechanism with more regression risk for the one-candidate budget).

## Revision
Branch `strategist/stage-2` based on `11644a7a4e7da241378b1d53e10235acdaed30e3`.
Changed files: `stage-2/app.py` (allocation tail of `compute_plan`), and
strategist notes (`notes/state/strategist.md`, `notes/decisions.md`,
`notes/usage/strategist.md`). `stage-1/` untouched; no edits to `notes/checks`
or `notes/requirements*.md`. Commit SHA named in the room post.

## Open items
- Verifier measures the candidate on the same validation cases (n=14 full
  volume, aggregate numbers only). Keep only if better than the baseline by
  more than two SE and still better without the best case; otherwise record
  the measured result and the baseline stays.

## Next action
End this turn after the room post and read-back. Resume from this file when the
Lead asks to finalize the record after measurement.
