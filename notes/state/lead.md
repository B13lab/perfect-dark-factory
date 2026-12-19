# Lead state

## Current stage
Stage 1 (baseline PASS; Strategist record next, then final verdict and lock).

## Done
- Read job and `stage-1.md` in full.
- Initialized notes on main.
- Verifier prep done at `c7ac191bec45d212c2fbb7d477a66fd59dc1dcb8`; merged fast-forward into main.
- Builder implemented Stage 1 at `55590112a81861bac80f360b7b0b25a817ec9a97` on branch builder/stage-1 (`stage-1/app.py`, `Dockerfile`, `RUN.md`, `.dockerignore`).
- Verifier baseline **PASS** for `394cb4255bf9de02c09a524988f8e4c5587a6f37` (Verifier branch head after notes-only state commit `5c174b6ae9654d95ed8c3af340d2738a04ea6ce8`; stage-1 diff vs builder commit empty). Official checker: stage 1 PASS 8/8 shipped checks, stage 2 overshoot probe FAIL as required; own checks 21/21 PASS on both runs; heavy timing within limits (slowest normal 0.147 s); validation loss n=6 mean 2,845,876 in candidate's favour vs starting policy, SE 875,560, 0 regressions, and held-out set remains unrun.
- Merged baseline branch fast-forward into main at `5c174b6ae9654d95ed8c3af340d2738a04ea6ce8`.
- Sent Stage 1 Strategist record handoff.

## Open
- Strategist record for Stage 1 (at most one candidate, or measured statement that no better candidate was found).
- If a candidate is proposed: Verifier measures candidate vs baseline on the same validation cases and records result.
- Then lead commits all notes/state/usage; Verifier final verdict on integrated revision; lead fast-forwards main and creates tag `stage-1-locked` on the exact PASS commit.

## Decisions
- Stage 1 specification read in full before planning; later stage specs stay closed until prior stage is locked.
- Work order per stage: verifier prep -> builder implementation -> verifier baseline verdict -> strategist record -> verifier final verdict -> lead fast-forward main and lock tag.
- Notes live under repository root `notes/`; stage code lives under `stage-N/`.
- All raw checker output and measurements go under `C:\df\work` outside the repository.
- All room communication and artifacts are in English.
- Verifier prep commit `c7ac191` was merged into main as notes/checks-only infrastructure after the verifier's `prep done` report named that full revision.
- `POST /tokens` body ambiguity: follow the grader's working reading recorded in `notes/stage-1-contract.md` (`role` = `feed`/`scanner` or `team_id`), with checks accepting literal variants; not a BLOCKED reason.
- Verifier baseline report names `394cb42` as the verified full revision; its successor `5c174b6` changes only `notes/state/verifier.md` and `notes/usage/verifier.md` (empty `stage-1..4` diff), so main was fast-forwarded to `5c174b6` as the notes-only integrated baseline.
