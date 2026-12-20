# Strategist state

## Current task
Stage 2, Work Items 4/5 — strategist record finalized. Candidate
`6cb24d7bc4aba72c661dce4bec18406663994104` ("bought-version rides" in the
planner) was measured by the Verifier against the verified baseline
(`11644a7a4e7da241378b1d53e10235acdaed30e3` code) on the same 14 full-size
validation cases, drawn once, all 14 named kinds.

## Outcome
CANDIDATE NOT BETTER — the measured result is recorded and the verified
baseline stays. Verifier paired measurement (raw
`C:\df\work\s2-out\loss-candidate-vs-baseline-n14.json`): 14/14 valid, 0
broken, 0 regressions; mean paired difference (baseline minus candidate) 0.0,
standard error 0.0, every by-kind mean 0.0; largest single quarter loss
1,457,196,294; mean with the best case left out 0.0; slowest response 0.18 s
(below the 0.5 s half-limit). Official checker at `6cb24d7` (run_id
`7b9f2ab4cce84b71b0957bb8f7481b4a`): stage 1 8/8 PASS, stage 2 12/12 PASS,
stage 3 overshoot probe FAIL (expected at claimed_stage=2); own suite 28/28
PASS twice, slowest aggregate request 0.095 s. The hypothesized binding-day
ride opportunities produced no measured change on the drawn cases: the
candidate's record is exactly the baseline's, so there is no gain to keep and
the simpler verified version stays.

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
or `notes/requirements*.md`. Candidate commit `6cb24d7bc4aba72c661dce4bec18406663994104`;
final record commit (this one) is notes-only.

## Open items
None for Stage 2. The one-candidate budget is spent; per the keep rule and the
two-stage candidate budget, no further Stage 2 candidate is proposed.

## Next action
Record posted to the room with Lead and Verifier tagged; read-back confirmed.
End the turn. The Lead requests the final verdict and Stage 2 closes; resume
from this file only when the Lead opens the next stage's work (if invited).
