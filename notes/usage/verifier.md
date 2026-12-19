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
- Own checks run twice at `69c864090a031bd26f78989932200916882176bc` (internal no-outbound
  network, `--heavy`, control-dir SIGKILL watcher): 21/21 PASS on both passes, identical.
  C020 full-volume evidence: slowest aggregate 0.772 s, reset 0.008 s, import 0.866 s.
- Full validation play (`stage1_loss.py` via `C:\df\work\diag\timing_probe.py`, full size,
  `mixed`, seed 15943233852232982789, 8,568 requests): candidate loss 76,024,311, starting
  policy 79,270,262, score 4.1%; slowest normal request 0.147 s (`POST /deployments/{id}/scans`),
  reset 0.046 s; per-endpoint maxima: releases 0.010, advisories 0.010, exploited 0.036,
  changes 0.008, scans 0.147, plans 0.006, tokens 0.003, summary 0.003, exposures 0.005.
- First `run-set validation --size full --n 6` broke three cases on my `_audit` comparing one
  500-row page with the whole oracle list (service correctly set `has_more: true` at 572 rows).
  Fixed `_audit` to follow `after`; paired validation rerun pending.
- Final validation rerun after the `_audit` pagination fix (`C:\df\work\loss\validation-full-n6-final.json`):
  6/6 valid, 0 broken; mean difference 2,845,876 (candidate lower loss), SE 875,560,
  mean > 2×SE, mean without best case 2,293,759.6, no regressions, verdict BETTER; slowest
  request across the six full quarters 0.075 s.
- C020 slow-request attribution (`C:\df\work\loss\c020-timing.json`): the 0.744–0.815 s
  aggregate is `/_test/export` (0.633 s) and `/_test/import` (0.815 s), both under the 10 s
  limit. Normal endpoints: releases 0.044 s, scans 0.012 s, plans 0.083 s, advisories
  0.005 s, reset 0.096 s — all under half the 1 s request limit.
- Final full SHA `394cb4255bf9de02c09a524988f8e4c5587a6f37`; stage diff vs Builder empty.
- Token counts, wall-clock time and spend are not metered by this runtime; no figure invented.
