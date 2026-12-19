# Strategist state

## Current task
Stage 1, Work Item 4 — strategist record for Stage 1 (one-candidate budget).
Lead's handoff in the room; starting revision `10cff0016a90d287d27f1a7fc111a000dbd72a2c`
(main), baseline PASS on `394cb4255bf9de02c09a524988f8e4c5587a6f37` (Builder code
`55590112a81861bac80f360b7b0b25a817ec9a97`).

## Outcome
NO CANDIDATE PROPOSED — the verified baseline stays. Reasoning and evidence were posted
to the room as the Work Item 4 record and are summarized here.

## Analysis summary (evidence)
- Read `stage-1/app.py` planner (`compute_plan`, ~lines 605-692) and the verifier's
  oracle/scorer/generator (`notes/checks/stage1_loss.py`). Verifier baseline: paired n=6
  mean difference 2,845,876 below §14 (SE 875,560), 0 regressions; timing play
  76,024,311 vs 79,270,262.
- The planner is per-plan exact on the measured inputs:
  - Plans are requested every day; full-volume slots (1000 on 5 of 7 days, ~333 on the
    other 2) exceed the typical number of closable (deployment, package) candidates, so
    every closable candidate is taken each day.
  - When slots bind, ranking by the gap-window integral is each candidate's exact
    marginal: the exposure's weight over exactly the days it would otherwise hold until
    the deployment's next windowed plan day (exploited 10x and overdue 5x handled
    day-by-day, fix_by from each exposure's own opened_day, current criticality, the
    plan day itself included).
  - The max-net target-version choice is exact for single-range advisories (the
    generator emits exactly one range per advisory): the closing set and the
    new-exposure cost are both exact in the diff model.
- Remaining loss is structurally unavoidable:
  (a) lag from an exposure's open day to the deployment's next window day (§1 rule 3
  forbids earlier upgrades);
  (b) an exposure waiting for its advisory's `fixed` version to be released (no legal
  closer exists before that, §1 rule 3);
  (c) exogenous team deploys (they move packages to the newest available version) and
  package removals/re-adds, which open exposures no plan can prevent.
- Version placement against future advisories has no general rule. "Always target the
  newest released version" has no dominance on valid inputs, and under the generator's
  uniform range structure over each package's version history its expected re-exposure
  probability is ≈0.32 vs ≈0.31 for the baseline's oldest-max-net targets — worse
  mid-quarter, because the newest release sits in the most-covered mid-history band for
  most of the quarter. Phase-dependent rules that win only late in the release calendar
  are not general. The same applies to idle-slot proactive top-ups.
- Two-valid-inputs test: the visible-state differences the baseline treats identically
  are (i) differences in future publications — unknowable at plan time, no rule can
  condition on them; and (ii) overlapping ranges inside one advisory, where the diff
  model prices a target inside two ranges of the same advisory at -coeff instead of 0.
  (ii) is real but never fires on these inputs (single-range advisories); fixing it
  alone would measure zero and cannot clear two SE, so the stage's one-candidate
  budget was not spent on it.
- Likelihood/flag-window observation: advisory likelihood and elapsed publication age
  predict future 10x exploitation, but coefficient rescaling changes ranking only when
  slots bind and cannot move the within-(deployment, package) target off argmax;
  expected measured effect ≈ 0.
- Wrong-check note for the verifier (not product code): `notes/checks/stage1_loss.py`
  `Oracle.finish_day` (~line 448) keeps `began[(deployment, advisory)]` from the pair's
  first hold in truth and never resets it when the exposure closes. Per §9 a re-hold is
  a new exposure with a new fix_by, so the loss series applies the 5x overdue
  multiplier earlier than §11 states for re-opened exposures (close-reopen kinds). The
  same oracle scores both policies, so paired comparisons stay fair; absolute loss and
  per-kind numbers deviate from the stated measure.

## Revision
No candidate branch with product changes. Notes-only commits on branch
`strategist/stage-1` (based on `10cff0016a90d287d27f1a7fc111a000dbd72a2c`):
commit recorded in the room post. `stage-1/` diff vs main: empty.

## Open items
- Verifier may want to review the `began`/fix_by scorer deviation before the held-out
  run.

## Next action
End this turn. Lead proceeds with the verified baseline; resume from this file on the
next handoff.
