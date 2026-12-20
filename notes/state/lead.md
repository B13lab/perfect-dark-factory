# Lead state

## Current stage
Stage 3 (prep handoff next). Stages 1 and 2 are locked.

## Done - Stage 2
- Read `stage-2.md` in full after Stage 1 lock.
- Verifier Stage 2 prep `a6d90c1` (requirements-stage2, stage2 checks/scorer/contract) merged main; Builder implemented `stage-2/` at `c93d37bb1ea38d1cf1dcc70347f76ca1da3f27e8`; Verifier baseline PASS code `0d14facdc1cb6ae2a1b44a91deb67c1a9a573000` (head `6969223`), check fixes included.
- Verifier measured Strategist candidate `6cb24d7bc4aba72c661dce4bec18406663994104` ("bought-version rides") NOT BETTER (mean paired difference baseline-candidate 0.0, SE 0.0, 14/14 valid, 0 regressions, slowest 0.18 s; official checker stage 1 8/8 + stage 2 12/12 PASS, stage 3 probe FAIL 0/6; own suite 28/28 PASS twice). Candidate rejected; baseline code stays. Strategist final record `6b55da7` notes copied onto main at `ef59326`.
- Verifier FINAL PASS evidence commit `2a3213a1b31375605711bfae55a967d359614d3e` on `verifier/stage-2-final` (state/usage notes only; stage-1/ and stage-2/ byte-identical to baseline PASS code; official checker baseline evidence referenced; validation n=14 BETTER mean 4,381,295 vs starting policy, SE 1,053,339.701, 0 regressions, slowest 0.187 s; held-out n=6 BETTER mean 2,693,340.5, SE 806,878.425, 0 regressions, spent at baseline and not rerun).
- Fast-forwarded main to `2a3213a1b31375605711bfae55a967d359614d3e`; created tag `stage-2-locked` on main; verified `git rev-parse main stage-2-locked` returns `2a3213a1b31375605711bfae55a967d359614d3e` twice; posted both full hashes in room (receipt 27938e3b). `stage-1-locked` remains `20ececc4e6c89833e8900429114b8108131e9431`; stage-1/ unchanged.
- Stage 1 and Stage 2 folders are locked and must stay unchanged.

## Open - Stage 3
- Read `stage-3.md` in full (done after Stage 2 lock).
- Verifier Stage 3 prep done at `d24bbb239e630a7098a24af7230fef3232b95c71`: `notes/requirements-stage3.md` (S3-001..S3-044), `notes/checks/stage3_checks.py` (43 checks incl. continued S2C* plus S3C001-S3C015), `notes/checks/stage3_loss.py` (self-test PASS at full volume for 17 kinds, tractability bounds recorded), `notes/stage-3-contract.md`; merged fast-forward into main. (Verifier room post not visible due inbox cap; state/commit confirms prep done.)
- Builder to copy `stage-2/` to `stage-3/` and extend it; then Verifier baseline verdict; Strategist record (Stage 3 budget: at most two candidates); Verifier final verdict; lead lock `stage-3-locked`.

## Decisions
- Stages strictly in order; open next stage spec only after previous stage locked on main.
- Within each stage: verifier prep -> builder implementation -> verifier baseline verdict -> strategist record -> lead commits notes -> verifier final verdict -> lead fast-forward main and create lock tag.
- Stage code in `stage-N/`; notes under `notes/`; raw output/measurements under `C:\df\work`; English for all room messages/artifacts.
- Stage 1 final PASS accepted from Verifier commit `20ececc4` (`notes/state/verifier.md`) after room-post delivery failed; Strategist record corroborates.
- Lead's room inbox appears capped at 10 delivered messages; rely on committed state/evidence + git for seat completion and record anomaly.
- Stage 2 held-out was spent at baseline; not rerun. Candidate code not merged when NOT BETTER; baseline stays.
