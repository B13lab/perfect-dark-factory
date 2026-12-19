# Verifier state

## Current task
Stage 1, Work Item 1 — prepare the requirements registry, black-box checks and quarter-loss
scorer. Prep is complete on branch `verifier/stage-1-prep`; the full commit SHA is in the
`prep done` room post. No candidate implementation has been verified.

## Base revision
`b259faa7cfbcbdca6684bf70176d88447b764bd5` (main) — the revision the prep branch was cut from.

## Artifacts
- `notes/requirements.md` — R001–R102, each with a quoted requirement line, covering check and
  status.
- `notes/checks/stage1_checks.py` — C001–C021, black-box HTTP checks, `--list` works.
- `notes/checks/stage1_loss.py` — S001 generator/scorer; `self-test` passes at full stated size.
- `notes/stage-1-contract.md` — grader build/start/health/restart contract and measurement plan.
- `notes/checks/README.md` — run commands and verdict rules.

## Last verified revision
None. No PASS, BLOCKED or NOT RUN verdict has been issued in this stage.

## Open items
- Await Lead's Stage 1 implementation handoff naming a committed full revision and the
  requirement text (the handoff must name the prepared checks and revision).
- On that handoff: check out the named full revision into a fresh clean copy, build it the way
  the grader builds it with the network off, run the provided checker once and the own checks
  twice, all in the foreground with a timeout, and accept only a completed grader report for the
  same revision/stage/run.
- Report any requirement violation as BLOCKED with the quoted line; measure quarter loss against
  the starting policy on validation cases; keep the held-out set for one post-freeze run.
- A final PASS needs a Strategist record in the room; a baseline PASS does not.

## Next action
On the next wake-up, read this file and `git log` first. If Lead named a new revision, act on it;
otherwise end the turn without posting.
