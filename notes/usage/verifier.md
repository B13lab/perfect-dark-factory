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
