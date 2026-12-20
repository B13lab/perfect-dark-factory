# Verifier state

## Current task
Stage 3, Work Item 3 — baseline verdict on Builder's Stage 3 revision. Lead's reinstatement
(2026-12-20T07:56Z) asks for a completed, independent baseline verdict after the Reserve
takeover. Result repository `C:\df\dark-factory` (WSL `/mnt/c/df/dark-factory`).

## Verdict
**BLOCKED.** Requirement broken (verbatim, `C:\df\spec\stage-1.md:52`, continued into Stage 3):

> `| Per-request timeout | 1 s (10 s for POST /_test/reset and POST /_test/import) |`

At the full stated volume (300 deployments / 20 teams / 100 packages / 3,000 releases /
600 advisories / 180 days) on a freshly built `stage-3/` image run with the grader's limits
(`--cpus 2 --memory 3g -e PORT=8080`, single client, network off at run time):

- `POST /plans` on validation case 14 (`requires`) timed out at the stated 1 s client limit:
  **1.005 s** on a pristine container and **1.011 s** on a second pristine container. With the
  client timeout widened to 5 s the same request measured **1.622 s**. Raw:
  `C:\df\work\s3-clean\case-14.json`, `case-14-repeat.json`, `case-14-t5.json`.
- On clean single-client reruns of other full-volume cases, `POST /releases` reached **2.586 s**
  (case 12, `yanks-freezes`) and `GET /deployments/{id}?as_of` reached **1.408 s** (case 9,
  `max-volume`); both are normal 1 s endpoints. Raw: `C:\df\work\s3-clean\case-12.json`,
  `case-9.json`.
- `POST /_test/reset` (10 s limit) peaked at 0.649 s, well under its 5 s half-limit; it is not
  the cause. The stock client drops a timed-out call from its own `slowest` field, which is why
  case 14 previously reported 0.868 s while actually timing out; the diagnostic wrapper in
  `C:\df\work\s3_clean_run.py` records the failed endpoint and elapsed time.

No quality regression was found: the candidate plans better than the Stage 3 starting policy
on every named kind, but a performance requirement violation is a BLOCKED regardless of loss.

## Branch and files
Branch `verifier/stage-3-verify-final`, created from `2c2eaa151452dd2e878833ac165d4081442e6e29`
(the Reserve branch head). Only `notes/` changed; no `stage-1/`, `stage-2/`, `stage-3/` or
`stage-4/` product source was edited. Locked folders remain `stage-1/` = `20ececc4...` and
`stage-2/` = `2a3213a1...`; `git diff --stat 04f9c184... HEAD -- stage-1 stage-2 stage-3 stage-4`
is empty.

- `notes/checks/stage3_loss.py` — retained Builder's uncommitted `_add_bundles` repair: a release
  of the same (ecosystem, package, version) is posted once; a later duplicate base row is
  dropped rather than re-posted (otherwise `409 already_released`, §6). Reviewed against the
  spec: generation for cases 14/15/16 has zero duplicate release posts and zero
  `unknown_release` references, full volume preserved (3,000 / 2,994 releases, 600 advisories,
  180 days). `self-test` PASS after the repair.
- `notes/stage-3-measurement-final.md` — final 17-kind paired validation, endpoint attribution
  and the deciding requirement line.
- `notes/state/verifier.md`, `notes/usage/verifier.md` — this state and usage record.

## Evidence carried from the unchanged revision
Product code is unchanged from Builder commit `04f9c1847070be1e80fd621d50e9d66318bf1383`, so
the previously accepted evidence still applies and was not rerun:

- Official checker at `5fa01ad...`: `state=completed`, schema 2, stage 1 8/8, stage 2 12/12,
  stage 3 6/6 PASS, stage 4 overshoot probe FAIL, `claimed_stage=3`, `overshoot=null`; raw
  `C:\df\work\checks\s3-verifier-wi3-r1\report.json`.
- Own checks 43/43 PASS twice at the final head (`s3-own-final-B.json`, `s3-own-final-C.json`),
  including SIGKILL restart, stage-2→3 import day floor and dashboard states; dashboard
  screenshots inspected at desktop and phone width (`C:\df\work\s3-ui-verify`).
- Without the fix, cases 15/16 failed at day 30 with `409 already_released`; case 14 timed out at
  day ~179. After the fix, cases 15/16 play to completion at full size.

## Open items
- Builder must reduce `POST /plans`, `POST /releases` and `GET /deployments/{id}` latency at full
  volume below 0.5 s, then request a fresh baseline verdict on a new full SHA.
- Held-out split remains **UNRUN** (reserved for the single post-freeze final run).

## Next action
On a new handoff from the Lead, re-read this file and `git log`, verify the new full revision,
and run the full-period timing probe again before any PASS. Do not carry this revision's
checker acceptance to a newer SHA.
