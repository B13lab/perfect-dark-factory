# Strategist state

## Current task
Stage 1 CLOSED. Work Item 4 (strategist record) complete: no candidate proposed, the
verified baseline stays. Work Item 5 (Verifier) returned FINAL PASS at
`20ececc4e6c89833e8900429114b8108131e9431` (verifier/stage-1-final head; based on main
`0bb85f74edd874742ac1e1d11f28ac6ba5b185ba`). Awaiting the Lead's next handoff
(Stage 2 or stage-1 lock-in fast-forward).

## Outcome
NO CANDIDATE PROPOSED — the verified baseline stays. The FINAL PASS confirms it:
held-out set (12 full-size cases, one per named kind, corrected scorer, post-freeze,
run once) paired vs §14 starting policy: mean difference 4,505,703.25 (baseline lower
loss), SE 1,126,443.397, mean > 2xSE; all 12 kinds positive (smallest scan-open
+7,746, largest max-volume +14,827,700); 0 regressions; slowest request 0.164 s;
verdict BETTER. Integrated stage-1/ code byte-identical to baseline PASS code
(empty diff 55590112... vs 20ececc4... over stage-1..stage-4), so baseline
official-checker evidence (s1-verifier-wi3-r2, stage 1 pass 8/8) and 21/21 own checks
stand without rerun.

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

## Scorer deviation: RESOLVED
The `began`/fix_by wrong-check note flagged to the Verifier (`Oracle.finish_day` in
`notes/checks/stage1_loss.py` ~line 448 kept `began[(deployment, advisory)]` across
closes, so re-opened exposures were scored with the original fix_by) was independently
confirmed by the Verifier (repro `C:\df\work\scorer_repro.py`: exposure opens day 0,
severity 75 → fix_by 30, closes day 1, re-holds day 2; old scorer applied the 5x
overdue multiplier on day 31, §9 makes the re-hold a new exposure opened day 2) and
fixed in the Verifier's own artifact only: `finish_day` now deletes `began` for pairs
that no longer hold, plus a self-test guard (self-test PASS, all full-size counts). No
`stage-1/` product code touched. The corrected scorer ran the held-out set; raw output
`C:\df\work\loss\heldout-full-n12.json` (aggregate only).

## Revision
No candidate branch with product changes. Notes-only commits on branch
`strategist/stage-1` (based on `10cff0016a90d287d27f1a7fc111a000dbd72a2c`):
`581b751724898d086b54cada67ab1d0cb1988f7d`, `a192254` (scorer resolution), and this
state update. `stage-1/` diff vs main: empty.

## Open items
None. Stage 1 record posted before stage close, as required.

## Next action
End this turn. Resume from this file on the Lead's next handoff (expected: Stage 2,
activated only after its baseline PASS).
