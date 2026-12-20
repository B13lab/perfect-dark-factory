# Verifier state

## Current task
Stage 2, Work Item 5 — measure the Strategist's single candidate on the same validation cases.
Lead's handoff arrived at 2026-12-20T02:02:45Z naming candidate commit
`6cb24d7bc4aba72c661dce4bec18406663994104` (branch `strategist/stage-2`, parent `11644a7a4e7da241378b1d53e10235acdaed30e3`). This is candidate measurement, not a final verdict.

## Verified revision and branch
Candidate code `6cb24d7bc4aba72c661dce4bec18406663994104` (`stage-2/app.py` SHA256
`758bc6a67b288fba7e053457ecfffa5a735274a120dfbea2168a8e44d1de7757`, verified inside the
running container). Clean standalone clone `C:\df\work\verify-s2-candidate` at the exact SHA;
notes committed on branch `verifier/stage-2-candidate` based on the candidate.
`git diff --stat stage-1-locked 6cb24d7 -- stage-1` is empty (stage-1/ unchanged); the only
stage-folder change from baseline head `6969223a00877e5a4e552cd3e45dce081316a323` is
`stage-2/app.py`. No product source was edited by me.

## Prior baseline (unchanged)
Baseline PASS on code `0d14facdc1cb6ae2a1b44a91deb67c1a9a573000` (builder `c93d37bb`,
notes head `6969223`); baseline validation n=14 mean difference 4,381,295 below the Stage 2
starting policy, SE 1,053,339.701, 0 regressions, slowest 0.187 s, verdict BETTER. Held-out
was spent once at baseline and was not rerun.

## Defects in my own tools — investigated and repaired (baseline item, retained for record)
Each reported defect was tested against `C:\df\spec\stage-2.md`; all were genuine and repaired:
- `Resp.fields()` returned a pruned projection; it now returns the full body after asserting.
- S2C012 expected `1.1.0`, still inside `fixed=1.2.0`; the oldest closer is `1.2.0`.
- S2C010, S2C011, S2C033 and S2C035 scanned one deployment twice; a scan replaces everything
  (§8). Each now reports both packages in one scan.
- S2C013 yanked `"3.0"`, not a plain version; body validation precedes state (§4).
- S2C017 reset `d1` to all-day windows; S2C019 starts plans at day 7 after freezes.
- `stage2_loss.py` restricts yank candidates to versions released on or before the yank day;
  `_audit` paginates the ecosystem-filter query and compares the whole list.
No new tool defect appeared during Work Item 5, so no repair was needed there.

## Evidence (Work Item 5, all foreground, time-limited)
- Official checker `s2-cand-wi5-r1` (run_id `7b9f2ab4cce84b71b0957bb8f7481b4a`, clean clone,
  WSL isolated): `state=completed`, schema 2, revision `6cb24d7...`, stage 1 8/8 PASS,
  stage 2 12/12 PASS, stage 3 overshoot probe FAIL (0/6), `claimed_stage=2`, `overshoot=null`.
  Raw: `C:\df\work\checks\s2-cand-wi5-r1`.
- Own Stage 2 suite twice at `6cb24d7` (Docker image built from the clean clone; `--heavy`,
  `--ui`, control-dir SIGKILL watcher, same-SHA completed grader report): 28/28 PASS both,
  no SKIP, identical status sets; slowest aggregate request 0.081 s and 0.095 s. Raw:
  `C:\df\work\s2-out\cand-own-r1.json`, `cand-own-r2.json`.
- Paired candidate vs baseline on the SAME 14 full-size validation cases (seeds derived from
  split `stage2-validation`, all 14 named kinds, drawn once): 14/14 valid, 0 broken,
  0 regressions. Mean paired difference (baseline − candidate) **0.0**, SE **0.0**, every
  by-kind mean 0.0, largest single quarter loss 1,457,196,294, mean without best case 0.0,
  slowest response 0.18 s (below the 0.5 s half-limit). Verdict **NOT BETTER**: the candidate
  is not better by more than two SE, and there is no measured gain to survive dropping the
  best case. Raw: `C:\df\work\s2-out\loss-candidate-vs-baseline-n14.json`.
- Baseline reference losses came from the completed baseline validation run
  (`C:\df\work\s2-out\loss-validation-full-n14.json`) at the verified baseline code (git blob
  `91a85900...`, equal at `0d14fac` and `11644a7`). Cases 0 and 1 were independently
  re-measured this session against both services and matched exactly (99,602,819 and
  551,878). The candidate container's `app.py` hash was confirmed to differ from baseline.
  The spent held-out split was not used.

## Open items
- Stage 2 remains open for the Strategist's final record. The measured result is NOT BETTER,
  so under the agreed rule the baseline stays unless the Strategist finalizes otherwise.
- A final PASS cannot be issued until the Strategist record is finalized and Lead requests it.

## Next action
Candidate measurement report posted tagging Lead and Strategist. Hold for the next Lead
handoff; on wake-up re-read this file and `git log`. Do not rerun unchanged-SHA suites.
