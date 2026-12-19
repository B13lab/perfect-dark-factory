# Decisions

## Stage 1

- Read `stage-1.md` fully before splitting work. Later stage specifications are not opened until the previous stage is locked on `main`.
- Stage 1 service files go in `stage-1/` (source, `Dockerfile`, `RUN.md`).
- Verifier owns `notes/requirements.md` and checks under `notes/`; builder owns `stage-1/`; lead owns `notes/state/lead.md` and this decision log.
- Per-stage order: verifier prepares registry/checks and posts `prep done`; builder implements; verifier issues baseline verdict; strategist records a measured candidate or no-better-candidate result; lead commits notes; verifier issues final verdict on the integrated revision; lead fast-forwards `main` to the final PASS commit and creates `stage-1-locked` tag pointing to the same commit.
- Verifier prep `c7ac191bec45d212c2fbb7d477a66fd59dc1dcb8` contains only notes/checks and was fast-forwarded to main after the verifier's `prep done` report in the room named that full revision.
- `POST /tokens` body wording is ambiguous. Simplest reading supported by the grader contract in `notes/stage-1-contract.md`: `{"role":"feed"|"scanner","token":...,"day":...}` or `{"team_id":...,"token":...,"day":...}`; checks accept literal key variants too. Not a reason for BLOCKED.
- Stage 1 baseline PASS accepted on `394cb4255bf9de02c09a524988f8e4c5587a6f37` (Builder code at `55590112a81861bac80f360b7b0b25a817ec9a97` plus verifier check/scorer fixes and notes). Verifier report named `394cb42`; the only later commit on its branch, `5c174b6ae9654d95ed8c3af340d2738a04ea6ce8`, touches only `notes/state/verifier.md` and `notes/usage/verifier.md` and has an empty diff for `stage-1..4`. Main was fast-forwarded to `5c174b6` as the notes-only integrated baseline.
- Stage 1 candidate budget: at most one Strategist candidate (first stage rule). Compare it to the baseline on identical validation cases; keep only if better by more than two standard errors and still better with the best case left out; preserve held-out cases unrun until post-freeze.

