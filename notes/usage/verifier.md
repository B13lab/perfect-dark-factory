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
- Official checker run 1 (`s1-verifier-wi3-r1`, worktree source) produced `state=completed`,
  stage 1 pass 8/8, stage 2 overshoot fail, but `revision` was empty because WSL git could not
  resolve the worktree's `.git` pointer (`gitdir: C:\...`). That report was NOT RUN and was
  not accepted. A standalone clean clone `C:\df\work\verify-clean` at the same full SHA fixed
  SHA resolution.
- Official checker run 2 (`s1-verifier-wi3-r2`, clone source, run_id
  `14cba8b962404a3f9ccc14af6f5a8e69`): `state=completed`, `revision=8dfb499547e1ddb1f61b2074bdd21da11e1d2acf`,
  schema 2, stage 1 pass 8/8 (`test_sample.py`), stage 2 overshoot probe fail. Accepted.
- Own checks run 1 (internal no-outbound network, `--heavy`, control-dir watcher): C001–C017,
  C019–C021 PASS; C018 FAIL because my check omitted `ctx.reset()` after C017 left day 5, so
  its day-0 setup hit `409 stale_time`. Reproduced the cause, fixed C018 with `ctx.reset()`,
  and confirmed `--only C002 C018` passes the kill/restart persistence check. C020 full-volume
  evidence: 300 deployments, 20 teams, 100 packages, 3,000 releases, 600 advisories, 180 days,
  slowest aggregate request 0.772 s, reset 0.008 s, import 0.866 s.
- Slowest-request attribution and quarter-loss measurement are still to be recorded.
