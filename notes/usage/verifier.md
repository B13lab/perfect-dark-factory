# Verifier usage log

## Stage 1, Work Item 1 — prep registry and checks

- Model: `hy4-flash` (OpenCode Go), effort high.
- Work: read the full Stage 1 spec and the provided harness; wrote the requirements registry
  (102 numbered requirements), 21 black-box HTTP checks, a full-size quarter-loss generator and
  paired comparison scorer, the grader startup contract, and run instructions.
- Verification of the artifacts themselves: `stage1_checks.py --list` lists C001–C021;
  `stage1_loss.py self-test` passes, confirming the full stated volume (300 deployments, 20 teams,
  100 packages, 3,000 releases, 600 advisories, 180 days, ≤30 packages per deployment) and the
  loss arithmetic.
- Token counts, wall-clock time and spend are not metered by this runtime; no figure is invented.
- Candidate-verification usage (builds, checker runs, measurement runs) will be appended when a
  revision is named.

## Stage 1, Work Item 3 — baseline verdict on Builder's revision

- Model: `hy4-flash` (OpenCode Go), effort high.
- Work: investigated Builder's two reported defects in my prepared checks independently and
  reproduced both, found a third defect in the same generator, repaired `notes/checks/`
  only (no `stage-1/` source touched), and created worktree `C:\df\work\verify-copy` on branch
  `verifier/stage-1-verify` from `55590112a81861bac80f360b7b0b25a817ec9a97`.
- Diagnostic evidence: `C:\df\work\diag\verify_diag.py` — C014 `named()` subset KeyError
  reproduced; play unpack order confirmed from source; future-version installs measured at
  full volume for all twelve kinds before the fix and zero after.
- Self-tests after repair: `stage1_loss.py self-test` PASS (full volume, starting-policy loss
  98,361,281); `stage1_checks.py --list` enumerates C001–C021; `python -m py_compile` clean.
- Token counts, wall-clock time and spend are not metered by this runtime; no figure invented.
- Builds, checker runs and measurement runs will be appended after they are executed.
