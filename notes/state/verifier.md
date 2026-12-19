# Verifier state

## Current task
Stage 1, Work Item 5 — **FINAL verdict complete: FINAL PASS**, posted in the room on the Lead's
handoff (2026-12-19T22:34:37Z) that named `0bb85f74edd874742ac1e1d11f28ac6ba5b185ba` on `main`
and carried the full Stage 1 specification. This note is on the last commit of
`verifier/stage-1-final`; no commits follow it.

## Revision
Final full SHA: HEAD of `verifier/stage-1-final` carrying this note and the scorer fix — the exact
SHA is named in the room verdict. Based on `0bb85f74edd874742ac1e1d11f28ac6ba5b185ba`; only
`notes/` changes were made by me.

`git diff --stat 55590112a81861bac80f360b7b0b25a817ec9a97 <final-sha> -- stage-1 stage-2 stage-3
stage-4` is empty, so the integrated service code is byte-identical to the baseline PASS code.
No `stage-1/` product source was read or edited for a decision or changed by me.

## Why no duplicate full rerun
Per the avoid-duplicate-reruns rule and the Lead's instruction, the official checker and the
21-check suite were not run again on unchanged code. The baseline PASS evidence is referenced:
- Official checker `s1-verifier-wi3-r2`, run_id `14cba8b962404a3f9ccc14af6f5a8e69`,
  `state=completed`, `revision=8dfb499547e1ddb1f61b2074bdd21da11e1d2acf`, schema 2;
  stage 1 pass 8/8 (`test_sample.py`), stage 2 overshoot probe fail.
- Own checks twice at `69c864090a031bd26f78989932200916882176bc`: 21/21 PASS both runs,
  identical, including SIGKILL restart (C018) and full volume (C020). Slowest normal request
  0.147 s; `/_test/export` 0.633 s and `/_test/import` 0.815 s under the 10 s limit.
- Baseline PASS revision `394cb4255bf9de02c09a524988f8e4c5587a6f37`; requirements R001–R102 and
  checks C001–C021 cover every applicable requirement with no gaps.

## Strategist scorer note — verified and repaired
The note on `Oracle.finish_day` was independently confirmed, not accepted on trust.
Reproduction `C:\df\work\scorer_repro.py`: exposure opens day 0 (severity 75, `fix_by` 30),
closes day 1, re-holds day 2. The old code kept `began[(d,a)]=0`, so day 31 applied the §11 5x
overdue multiplier (weight 1125). §9 makes the re-hold a new exposure opened day 2 (`fix_by`
32, weight 225). Fix: `finish_day` now deletes `began` entries for pairs that no longer hold,
so a re-hold restarts the clock; a self-test guard was added. `stage1_loss.py self-test` PASS
with all full-size counts intact. Only `notes/checks/stage1_loss.py` changed.

## Held-out run (once, post-freeze, corrected scorer)
- Service built fresh as the grader builds: `docker build -t df-heldout-s1 -f
  C:\df\work\heldout-clean\stage-1\Dockerfile C:\df\work\heldout-clean\stage-1`, clean clone at
  `0bb85f74edd874742ac1e1d11f28ac6ba5b185ba`; started with `--cpus 2 --memory 3g -e PORT=8080
  --network df-heldout-net` (`--internal`, no outbound); health `200 {"status":"ok"}`.
- Command: `docker run --rm --network df-heldout-net -v C:\df\dark-factory:/repo:ro -v
  C:\df\work\loss:/out python:3.12-slim python /repo/notes/checks/stage1_loss.py run-set
  --base-url http://df-heldout-svc:8080 --split heldout --size full --n 12
  --out /out/heldout-full-n12.json`. Run once; 12 full-size cases, one per named kind.
- Raw output: `C:\df\work\loss\heldout-full-n12.json` (aggregate only; no per-case rows).
- Result: 12 valid, 0 broken; mean difference 4,505,703.25 (candidate lower loss than §14),
  SE 1,126,443.397; 2xSE = 2,252,886.794, mean > 2xSE; mean without best case 3,567,339.909
  (> 0); largest single loss 2,908,667,164 (null-ranges, absolute, not a regression);
  slowest request 0.164 s (< 1 s limit). Regressions: none. All 12 kinds positive
  (smallest scan-open +7,746; largest max-volume +14,827,700). Verdict BETTER.

## Open items
None for Stage 1. Held-out set has been run once and will not be rerun.

## Next action
None for this seat. Lead fast-forwards `main` to the final PASS SHA, creates `stage-1-locked`
on the same commit, verifies both hashes, posts them, then opens Stage 2.
