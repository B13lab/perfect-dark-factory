# Verifier state

## Current task
Stage 3, final verdict on the integrated revision (Work Item 4). Lead's continuation handoff
(2026-12-20T13:49:01Z) instructed resuming the interrupted post-freeze held-out measurement and
finishing the final verdict. Integrated revision `e99bb7bedd2b70f8abc9ec9e9f0dfba41031afe0`
(`main`, parent strategist record `2b831c4`). Branch `verifier/stage-3-final` from `e99bb7b`.
Result repository `C:\df\dark-factory`; WSL `/mnt/c/df/dark-factory`.

## Verdict
**FINAL PASS**. Verified revision is the integrated `e99bb7b` product code; the room post names
the exact final branch-head SHA including the notes commits made for this item. No requirement is
broken, there are no held-out regressions, and both latency half-limits hold. The previous
per-request-timeout BLOCKED on `C:\df\spec\stage-1.md:52` was already cleared at the baseline
PASS `30f6f13` and is confirmed again on the held-out set.

Deciding evidence for this final item:
- Integration identity: product diff `30f6f13 → e99bb7b` for stage-1..4 empty; stage-1 equals
  locked `20ececc4`, stage-2 equals locked `2a3213a1`; `stage-3/` has exactly `.dockerignore`,
  `Dockerfile`, `RUN.md`, `app.py`; no `stage-4/` path. `stage-3/app.py` SHA256
  `96895146...` matches host and fresh image.
- Strategist record `2b831c4` (NO CANDIDATE, two-candidate budget unspent) is committed in the
  integrated revision and present in the room, satisfying the final-PASS precondition. No
  verifier paired comparison of a candidate is required.
- Scorer repair `notes/checks/stage3_loss.py::_add_bundles` kept (tune-split `409
  unknown_release` defect): `self-test` PASS, flagged tune seeds `bad_refs=0/dup_rel=0`, and
  all 17 validation and 17 held-out quarters byte-identical before and after the repair.
  Validation and held-out cases are unaffected.
- Single post-freeze held-out split, run once (4 foreground batches of 5+5+5+2, one case per
  limited container, incremental per-case JSON; no case relaunched), 17/17 valid, 0 broken,
  0 regressions: mean difference vs starting policy `705,594,377.176`, SE `98,765,029.963`
  (mean > 2×SE), mean without best case `659,348,661.0`, largest single loss `4,839,371,361`
  (case 8, not a regression), all 17 by-kind means positive, verdict BETTER.
- Held-out latency: 336,359 calls (336,342 normal + 17 reset), 0 timeouts, `over_half=0` on all
  12 normal endpoints; slowest normal `0.2956 s` (`POST /deployments/:id/scans`, limit 1 s,
  half-limit 0.5 s); slowest anywhere `2.1336 s` (`POST /_test/reset`, limit 10 s, half-limit
  5 s). All 17 cases audited (summary, exposures+`via`, `as_of` reads) against the oracle.
- Raw output: `C:\df\work\s3-final\heldout-full-n17.json` and per-case
  `C:\df\work\s3-final\heldout-cases\case-{i}.json`; full method in `notes/stage-3-final.md`.

Baseline-PASS evidence at `30f6f13` / `220d19c` is referenced, not re-run on unchanged product
code: checker `s3-vbl2` completed (stages 1/2/3 pass, claimed stage 3), own checks 43/43 twice,
17-kind validation comparison and full-volume timing.

## Branch and files
Branch `verifier/stage-3-final` from `e99bb7b`; only `notes/` changed. No `stage-1/`, `stage-2/`,
`stage-3/` or `stage-4/` product source was edited. `git diff --stat 30f6f13 <final-sha> --
stage-1 stage-2 stage-3 stage-4` is empty; locked folders are unchanged.

- `notes/state/verifier.md` — this state.
- `notes/usage/verifier.md` — usage record, including this item.
- `notes/stage-3-final.md` — final held-out evidence, commands and verdict.
- `notes/checks/stage3_loss.py` — retained scorer repair (notes only).

## Open items
- None. Held-out split is spent; final verdict posted.

## Next action
None for this stage. Lead fast-forwards `main`, tags `stage-3-locked`, verifies hashes, then opens
Stage 4. On a new work item, re-read this file and `git log` first.
