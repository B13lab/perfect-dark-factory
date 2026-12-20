# Lead state

## Current stage
Stage 2 (prep handoff next). Stage 1 is locked.

## Done - Stage 1
- Read job and `stage-1.md` in full.
- Verifier prep `c7ac191` merged; Builder implemented `stage-1/` at `5559011`; Verifier baseline PASS `394cb42` (head `5c174b6`); Strategist record `581b751` (no candidate); Lead notes `0bb85f7`.
- Verifier final evidence commit `20ececc4e6c89833e8900429114b8108131e9431` (verifier/stage-1-final): FINAL PASS recorded in `notes/state/verifier.md`; held-out 12 full-size cases, 12 valid, 0 broken, mean difference 4,505,703.25 lower loss vs §14, SE 1,126,443.397, mean > 2xSE, mean without best 3,567,339.909, 0 regressions, slowest 0.164 s; close-reopen scorer fix in `notes/checks/stage1_loss.py`; stage-1/ diff vs Builder empty.
- Verifier's final PASS room message did not reach Lead inbox; Lead polled, sent two delivery-repair requests, restarted the Verifier worker after 40+ min inactivity, and accepted the FINAL PASS recorded in the Verifier's committed state/evidence at `20ececc4`.
- Fast-forwarded main to `20ececc4e6c89833e8900429114b8108131e9431`; created tag `stage-1-locked` on main; verified `git rev-parse main stage-1-locked` returns `20ececc4e6c89833e8900429114b8108131e9431` twice; posted both full hashes in the room (receipt 241f419b).
- Stage 1 folder `stage-1/` is locked and must stay unchanged.

## Open - Stage 2
- Read `stage-2.md` in full (done after Stage 1 lock).
- Verifier Stage 2 prep done at `a6d90c1529b283aaf63529ff90087a5f2f78c352`: `notes/requirements-stage2.md` (S2-001..S2-053), `notes/checks/stage2_checks.py` (28 checks incl. Playwright dashboard), `notes/checks/stage2_loss.py` (self-test PASS), `notes/stage-2-contract.md`; merged fast-forward into main. (Verifier room post again did not appear in Lead brief due the 10-message inbox cap; state/commit confirms prep done.)
- Builder to copy `stage-1/` to `stage-2/` and extend it; then Verifier baseline verdict; Strategist record (Stage 2 budget: at most one candidate); Verifier final verdict; lead lock `stage-2-locked`.

## Decisions
- Stages strictly in order; open the next stage specification only after previous stage is locked on main.
- Within each stage: verifier prep -> builder implementation -> verifier baseline verdict -> strategist record -> lead commits notes -> verifier final verdict -> lead fast-forward main and create lock tag.
- Stage code in `stage-N/`; notes under `notes/`; raw output and measurements under `C:\df\work`; English for all room messages/artifacts.
- Stage 1 final PASS accepted from Verifier commit `20ececc4` (`notes/state/verifier.md`) after the Verifier room-post delivery failed; the Strategist record corroborates it. This anomaly is recorded here and in `notes/decisions.md`.
- `POST /tokens` ambiguity follows the grader working reading in `notes/stage-1-contract.md`; checks accept literal variants.
