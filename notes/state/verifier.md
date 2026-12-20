# Verifier state

## Current task
Stage 2, Work Item 6 — final verdict on the integrated Stage 2 revision. Lead's handoff named
starting revision `ef593264b2ee133570355328366ae9d8a52b213d` on `main`. This is a final verdict,
issued only after the Strategist record was finalized in the room and committed in the revision.

## Verified revision and branch
Branch `verifier/stage-2-final`, created from `ef593264b2ee133570355328366ae9d8a52b213d`.
The exact final branch head (this notes commit) is named in the room verdict; it is the last
commit on the branch, so Lead can fast-forward `main` to it and tag `stage-2-locked` on the same
commit. Only `notes/state/verifier.md` and `notes/usage/verifier.md` were edited by me; no
`stage-1/` or `stage-2/` product source was touched.

## Integration confirmation (deciding output)
- `git diff --stat 0d14facdc1cb6ae2a1b44a91deb67c1a9a573000 ef593264b2ee133570355328366ae9d8a52b213d -- stage-1 stage-2 stage-3 stage-4` → empty (no output).
- `git diff --stat stage-1-locked ef593264b2ee133570355328366ae9d8a52b213d -- stage-1` → empty (no output).
- `git rev-parse ef593264...:stage-2/app.py` = `91a85900ef825b0ff1756438678ab789df35f156`, identical to baseline code `0d14fac...` and different from the rejected candidate `6cb24d7...` blob `672f56e1f1c0853fb0fb0bea3ba9986b548164a2`. The candidate is NOT in the integrated revision.
- `stage-1-locked` = `20ececc4e6c89833e8900429114b8108131e9431`; stage-1/ in the integrated revision is identical.
- The Strategist record is in the room (messages `4697de4b`, `5ba0d792`) and committed in the revision: `notes/state/strategist.md`, `notes/decisions.md`, `notes/usage/strategist.md` at `ef593264` state CANDIDATE NOT BETTER, baseline `11644a7` stays, one-candidate budget spent, no further candidate. Lead's integration notes are committed at `ef593264`.

## Baseline PASS evidence (referenced, not rerun on unchanged code)
Per the avoid-duplicate-reruns rule, no full official checker, no full check suite and no spent
held-out split were rerun on the unchanged code; the baseline PASS report and revision stand.
- Baseline code `0d14facdc1cb6ae2a1b44a91deb67c1a9a573000` (Builder `c93d37bb...`, notes head
  `6969223a00877e5a4e552cd3e45dce081316a323`): `stage-1/` equals `stage-1-locked`; stage-folder
  diff from Builder's commit empty.
- Official checker `s2-verifier-wi3-r2` (run_id `a78228ed756644ceb568e1a11bed4e93`, WSL isolated,
  clean clone `C:\df\work\verify-s2-final`): `state=completed`, schema 2, revision `0d14fac...`,
  stage 1 8/8 PASS, stage 2 12/12 PASS, stage 3 overshoot probe FAIL (0 of 6), `claimed_stage=2`,
  `overshoot=null`. Raw: `C:\df\work\checks\s2-verifier-wi3-r2`.
- Own Stage 2 suite twice at `0d14fac...`: 28/28 PASS both, no SKIP, identical status sets;
  slowest aggregate 0.087 s and 0.077 s, reset 0.010/0.015 s, import 0.105/0.090 s; S2C020
  SIGKILL yank/freeze replay PASS; S2C021 accepted the same-SHA completed report. Raw:
  `C:\df\work\s2-out\own-r2.json`, `own-r3.json`.
- Stage 1 regression on the stage-2 service: C001–C019 and C021 PASS, C020 SKIP (no --heavy).
- Dashboard: six states at desktop 1280×800 and phone 390×844; required elements visible and
  readable, no overflow, contrast ≥ 9.11, Tab/Enter reach and activate Open, no external loads;
  no concrete UI defect. Screenshots inspected under `C:\df\work\s2-out\ui-r2`.
- Validation full volume, all 14 named kinds: 14/14 valid, 0 broken, 0 regressions; mean
  difference 4,381,295 below the starting policy, SE 1,053,339.701, mean without best 3,508,007.692,
  largest single quarter loss 1,457,196,294, slowest 0.187 s, verdict BETTER.
  Raw: `C:\df\work\s2-out\loss-validation-full-n14.json`.
- One post-freeze held-out run at baseline (aggregate only): 6/6 valid, 0 broken, 0 regressions;
  mean difference 2,693,340.5, SE 806,878.425, mean without best 2,293,881.8, slowest 0.099 s,
  verdict BETTER. Raw: `C:\df\work\s2-out\loss-heldout-full-n6.json`. Not rerun.
- No response exceeded half the 1 s limit at full volume (slowest 0.187 s). No requirement line
  is broken, so no BLOCKED.

## Candidate measurement (referenced, from Work Item 5)
Candidate `6cb24d7bc4aba72c661dce4bec18406663994104` measured NOT BETTER on the same 14 cases:
mean paired difference (baseline minus candidate) 0.0, SE 0.0, every by-kind mean 0.0, 14/14
valid, 0 broken, 0 regressions, largest single quarter loss 1,457,196,294, mean without best 0.0,
slowest 0.18 s. Verdict recorded in room message `23282f45`, notes commit `56c6e072...` on
`verifier/stage-2-candidate`, raw `C:\df\work\s2-out\loss-candidate-vs-baseline-n14.json`.
There is no measured gain, so the baseline stays; the candidate code is absent from the
integrated revision.

## Verdict
**FINAL PASS** for Stage 2 on the final branch head named in the room post. Stage 2 is ready for
the Lead to fast-forward `main`, create `stage-2-locked` on the same commit, verify both hashes,
and open Stage 3.

## Open items
- None for Verifier. No BLOCKED: every applicable requirement was satisfied, no regression, all
  response times below half the limit, and the strategist record is in the room and the revision.

## Next action
Hold for the next Lead handoff; on wake-up re-read this file and `git log`. Do not rerun
unchanged-SHA suites or the spent held-out split.
