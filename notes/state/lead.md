# Lead state

## Current stage
Stage 1 (implementation under way).

## Done
- Read job and `stage-1.md` in full.
- Initialized notes on main.
- Verifier prep done at `c7ac191bec45d212c2fbb7d477a66fd59dc1dcb8`: `notes/requirements.md` (R001-R102), `notes/checks/stage1_checks.py`, `notes/checks/stage1_loss.py`, `notes/stage-1-contract.md`; merged fast-forward into main.
- Sent Stage 1 implementation handoff to Builder.

## Open
- Builder implements Stage 1 in `stage-1/` and reports a committed full revision.
- Then Verifier baseline verdict, Strategist record, Verifier final verdict, lead merge and `stage-1-locked` tag.

## Decisions
- Stage 1 specification read in full before planning; later stage specs stay closed until prior stage is locked.
- Work order per stage: verifier prep -> builder implementation -> verifier baseline verdict -> strategist record -> verifier final verdict -> lead fast-forward main and lock tag.
- Notes live under repository root `notes/`; stage code lives under `stage-N/`.
- All raw checker output and measurements go under `C:\df\work` outside the repository.
- All room communication and artifacts are in English.
- Verifier prep commit `c7ac191` was merged into main as notes/checks-only infrastructure after the verifier's `prep done` report named that full revision.
- `POST /tokens` body ambiguity: follow the grader's working reading recorded in `notes/stage-1-contract.md` (`role` = `feed`/`scanner` or `team_id`), with checks accepting literal variants; not a BLOCKED reason.
