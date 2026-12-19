# Decisions

## Stage 1

- Read `stage-1.md` fully before splitting work. Later stage specifications are not opened until the previous stage is locked on `main`.
- Stage 1 service files go in `stage-1/` (source, `Dockerfile`, `RUN.md`).
- Verifier owns `notes/requirements.md` and checks under `notes/`; builder owns `stage-1/`; lead owns `notes/state/lead.md` and this decision log.
- Per-stage order: verifier prepares registry/checks and posts `prep done`; builder implements; verifier issues baseline verdict; strategist records a measured candidate or no-better-candidate result; lead commits notes; verifier issues final verdict on the integrated revision; lead fast-forwards `main` to the final PASS commit and creates `stage-1-locked` tag pointing to the same commit.
