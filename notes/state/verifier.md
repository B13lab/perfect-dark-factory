# Verifier state

## Current task
Stage 1, Work Item 3 — baseline verdict on Builder's Stage 1 revision. Lead's handoff is in the
room and names Builder's commit `55590112a81861bac80f360b7b0b25a817ec9a97` on
`builder/stage-1`. This is a **baseline** verdict; a final PASS would additionally need a
Strategist record in the room.

## Revision under test
Fresh git worktree `C:\df\work\verify-copy` on branch `verifier/stage-1-verify`, cut from
`55590112a81861bac80f360b7b0b25a817ec9a97`. Nothing in `stage-1/` is edited by me. The
commit that repairs my own checks/scorer is the revision verified; its full SHA is in the
room verdict.

## Defects in my own artifacts — investigated and repaired
Builder reported two defects; I independently reproduced both and found a third in the same
generator, then repaired only `notes/checks/`:

1. **C014** (`notes/checks/stage1_checks.py`): `r.fields({...})["plan"]` returned only the
   requested subset `{day, slots}`, so `p["upgrades"]` raised `KeyError` for every service.
   Reproduced with `named()` directly. Fixed by asserting the subset through `fields()` and
   reading `upgrades` from `r.body["plan"]["upgrades"]`, matching C014's other plan reads.
2. **`stage1_loss.play()`**: `status, _, body = svc.post(...)` bound the raw response text
   (third element of `Svc.call`'s `(status, parsed, text)` tuple) to `body`, so
   `body.get("plan")` was `None` and every plan broke with "upgrades is not a list". Fixed to
   `status, body, _ = svc.post(...)`, matching `_audit`'s correct unpacking.
3. **quarter generator**: `initial` day-0 installs and mid-period self-deploys chose from the
   *full* version history, including versions whose release day is in the future; a scanner
   scan would then be a `409 unknown_release` and break every quarter. Diagnostic at full
   volume showed 2,400 future day-0 installs for most kinds (9,000 for `max-volume`) and up
   to 741 future mid-period deploys. Fixed with a `release_day` map and an `available(name,
   day)` helper; both families now install only versions released by that day. Re-running
   the diagnostic shows zero future installs for all twelve named kinds.

Self-tests after repair: `stage1_loss.py self-test` PASS at full stated size (starting-policy
loss 98,361,281); `stage1_checks.py --list` still enumerates C001–C021.

Further defect found in my own checks during verification: C018 omitted `ctx.reset()`, so it
inherited day 5 from C017 and its day-0 setup was refused `409 stale_time` (my check bug, not
a service defect). Fixed with `ctx.reset()`; `--only C002 C018` confirmed the SIGKILL restart,
state and idempotency replay all pass. Official checker run 2 from a standalone clean clone is
a valid completed report for the fixed SHA (stage 1 pass 8/8, stage 2 overshoot fail).

## Further measurement-tool defects found and repaired
- The generator emitted changes with neither `criticality` nor `windows` (§8 requires at least
  one); a full play broke at day 14 with `422 validation_failed`. Fixed and guarded in
  `self_test`; diagnostics now show zero invalid changes for all twelve kinds.
- `_audit()` compared one 500-row `/exposures` page against every oracle row. At full volume a
  quarter can hold 572 rows with `has_more: true`, so three validation cases reported a false
  "exposures differ" break. Fixed to follow `after` until `has_more` is false.

## Evidence collected so far (Work Item 3)
- Own checks run twice at commit `69c864090a031bd26f78989932200916882176bc`: 21/21 PASS both
  times, including C014, C018 SIGKILL restart persistence and C020 full volume (slowest
  aggregate request 0.772 s, reset 0.008 s, import 0.866 s).
- Full 180-day full-volume validation play (`mixed`, seed 15943233852232982789): 8,568
  requests, candidate loss 76,024,311 vs §14 starting policy 79,270,262 (4.1% lower);
  slowest normal request 0.147 s (a scan), reset 0.046 s; per-endpoint maxima all ≤0.147 s.
- Official checker: valid completed report at `8dfb499547e1ddb1f61b2074bdd21da11e1d2acf`
  (stage 1 pass 8/8, stage 2 overshoot fail). All later commits are notes-only with an empty
  `stage-1` diff.

## Checks still to run in this item
- Official checker once, in the foreground with `timeout`, from the fixed full revision with
  the network off; accept only a completed `report.json` for the same full SHA/stage/run.
- My own checks twice against a fresh build of the same revision (no rerun on an unchanged
  SHA beyond the two required passes).
- Baseline quarter loss vs the §14 starting policy on the validation split (and tune split if
  useful); keep `heldout` for the single post-freeze run. Report paired statistics and the
  slowest request. Raw output under `C:\df\work`.

## Last verified revision
None yet for Work Item 3. No PASS, BLOCKED or NOT RUN has been issued on a Stage 1 candidate.

## Next action
Run the checks above in the foreground, then commit a notes-only result update, confirm
`git diff --stat <verified-sha> HEAD -- stage-1 stage-2 stage-3 stage-4` is empty, post the
baseline verdict naming the full SHA and tagging @azovbp/lead, and read the room back once.
