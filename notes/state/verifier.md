# Verifier state

## Current task
Stage 3, Work Item 3 — baseline verdict on Builder's Stage 3 revision. Lead's handoff names
Builder commit `04f9c1847070be1e80fd621d50e9d66318bf1383` on `builder/stage-3` (parent
`d34af5285bf4bc678edad66ec6b6ad19c94b4413`). Started only after the explicit Lead handoff.

## Branch and files
Branch `verifier/stage-3-verify`, created from `04f9c184...`. Fixes to my own checks/scorer
only; no `stage-1/`, `stage-2/` or `stage-3/` product source edited. Locked folders remain
`stage-1/` = `20ececc4...` and `stage-2/` = `2a3213a1...`.

- `notes/checks/stage3_checks.py` — repaired after reproducing six reported tool defects
  against the spec: S3C003 `already_released` is 409 (§6), not 422; S3C009 raises the highest
  accepted day to 8 with an unrelated day-8 release before an `as_of=8` query (range 0..highest);
  S3C010 deployment package records carry `ecosystem: "plain"` (Stage 2 §Ecosystems); S3C011
  publishes advisories before the day-2 plan so they are not `409 stale_time` (§3); the client
  keeps the full response body so S3C014 can see dashboard `data-testid` attributes past 400
  characters.
- `notes/checks/stage3_loss.py` — `make_quarter` closure uses only versions released on or
  before the reporting scan's day (§8 `unknown_release`); `Oracle.tops` adds the top-level
  package name to `via`, not the visited node; `_audit` projects both sides to the same fields
  including `via`.
- Registry `notes/requirements-stage3.md`, contract `notes/stage-3-contract.md`, run
  instructions `notes/checks/README.md` unchanged from prep.

## Artifact self-checks (foreground, after repair)
- `python -m py_compile notes/checks/stage3_checks.py notes/checks/stage3_loss.py` clean.
- `stage3_checks.py --list` enumerates 43 checks.
- `stage3_loss.py self-test` PASS: full-size generation for all 17 kinds, full simulation,
  3,660 requirement edges, 9,905 non-empty `via` rows, 300/20/100/3,000/600/180 counts,
  68 yanks, 47 freezes, starting-policy loss 1,254,842,177.

## Verification plan
- Official checker once from a standalone clean clone at the final full SHA (a worktree's
  `.git` pointer cannot be resolved by WSL git; use a clone, as in Stages 1 and 2).
- Own checks twice at the same full SHA from a clean copy, `--heavy --ui`, SIGKILL control-dir
  watcher, stage-2→stage-3 import; dashboard inspected at desktop and phone width.
- Paired Stage 3 quarter loss on the validation split at full stated volume, all named kinds
  and mid-period events; held-out split stays UNRUN until the post-freeze final run.

## Additional repairs after check run 1
- S3C009 correct §11 weights (the severity-50 advisory is not overdue at day 8); S3C011 uses
  `--previous-base-url` and a real stage-2 export for the `as_of` floor, and asks repeat
  releases at the day floor; S3C014 unpacks the UI tuple and takes desktop + phone screenshots.
- Official checker already accepted at `5fa01ad...`: completed, schema 2, stages 1/2/3 pass
  (8/8, 12/12, 6/6), stage-4 probe fail, `claimed_stage=3`, `overshoot=null`.
  `C:\df\work\checks\s3-verifier-wi3-r1\report.json`.

## Open items
- Own checks (two full runs at the final SHA) and paired loss measurement pending. Do not carry
  a PASS from an older revision or another seat.

## Next action
Commit the repaired tools and state/usage notes, then run the official checker once and the own
checks twice, all in the foreground with time limits; post the baseline verdict with the exact
final full SHA. On wake-up re-read this file and `git log`.
