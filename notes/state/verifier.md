# Verifier state

## Current task
Stage 3, Work Item 3 — fresh baseline verdict on Builder's latency fix. Lead's fresh
handoff (2026-12-20T10:07:45Z) named Builder revision
`30f6f13133d96530afd39e5d6f3fc884bd51a9e4` (branch `builder/stage-3-latency`, parent
`8245fbfe3d97e8aac5d767e5fb8304e3887daa57`). Branch `verifier/stage-3-baseline2`
created from that revision. Result repository `C:\df\dark-factory`; WSL
`/mnt/c/df/dark-factory`.

## Verdict
**BASELINE PASS** (stage stays open for the Strategist record). Verified revision:
`30f6f13133d96530afd39e5d6f3fc884bd51a9e4` for all product evidence; the room post
names the exact final branch-head SHA including these notes commits. No requirement is
broken. The previous BLOCKED on `| Per-request timeout | 1 s (10 s for POST /_test/reset
and POST /_test/import) |` (`C:\df\spec\stage-1.md:52`, continued into Stage 3) is
cleared at full stated volume.

Deciding evidence (all foreground, fresh build from `stage-3/Dockerfile`,
`docker run -d --cpus 2 --memory 3g -e PORT=8080`, single client with the stated 1 s /
10 s timeouts, whole 180-day period, every request timed with endpoint attribution
including timed-out calls):

- Official checker, RUN_ID `s3-vbl2`: `state=completed`, schema 2, `revision=30f6f13`,
  stages 1/2/3 pass, stage 4 overshoot fail, `claimed_stage=3`, `overshoot=null`.
  Raw `C:\df\work\checks\s3-vbl2\report.json`.
- Own Stage 3 checks twice: 43/43 PASS each, identical status sets, no SKIP. Full-volume
  S2C019 slowest 0.144/0.152 s; S3C013 slowest 0.167/0.238 s; SIGKILL restarts
  S2C020/S3C012 PASS; genuine locked-stage-2 import S3C011 PASS (day floor 3); UI
  desktop+phone screenshots inspected in before-open, open, error and dashboard states
  (visible/readable, good contrast, no overflow); keyboard/contrast checks PASS.
  Raw `C:\df\work\s3-b2-out\own-r1.json`, `own-r2.json`, `s3-b2-ui\`.
- Previously slow cases, strict 1 s: case 14 (`requires`) no timeout/broken, slowest
  normal 0.175 s (`POST /plans` 0.173 s), loss 695,533,291; case 12 (`yanks-freezes`)
  no timeout, slowest normal 0.247 s (`POST /releases` 0.156 s, was 2.586 s), loss
  479,617,170; case 9 (`max-volume`) no timeout, slowest normal 0.262 s (`POST /plans`
  0.168 s), loss 635,583,738. `POST /_test/reset` max 1.39 s over all runs (10 s
  limit, far under the 5 s half-limit).
- `as_of` sweep on a full-volume export from my own play (300 deployments / 3,000
  releases / 600 advisories / highest day 179): `GET /deployments/{id}?as_of` 0.0845 s,
  `GET /summary?as_of` 0.0455 s, `GET /exposures?as_of` 0.0336 s. 50-thread mixed
  read/write/as_of burst plus one plan: max 0.2958 s, plan 0.2726 s, nothing over
  0.5 s. No requirement to support concurrency is broken.
- Slowest normal endpoint anywhere in the 17 full-size plays: 0.423 s on case 8
  (`GET /exposures`, under four-way parallel load), still below the 0.5 s half-limit.

Every normal 1 s endpoint stayed at or below 0.423 s at full stated volume, well under
half the stated limit; reset/import stayed below 1.4 s against their 10 s limit. This
clears the latency BLOCKED without any functional or quality regression:

- All 17 named full-size validation kinds rerun fresh on `30f6f13`: 17 valid, 0 broken,
  0 failed calls, 0 regressions; every by-kind difference equals the value recorded on
  the earlier revision. Mean difference vs the Stage 3 starting policy 905,577,505.765,
  SE 111,808,996.927 (mean > 2×SE), mean with best case left out 866,918,263.625,
  largest single candidate loss 3,492,801,140 (`null-ranges`). Held-out split UNRUN.
  Raw `C:\df\work\s3-b2-timing\loss-validation-all17.json`.

## Branch and files
Branch `verifier/stage-3-baseline2` from `30f6f13`; only `notes/` changed; no
`stage-1/`, `stage-2/`, `stage-3/` or `stage-4/` product source was edited.
`git diff --stat 30f6f13133d96530afd39e5d6f3fc884bd51a9e4 HEAD -- stage-1 stage-2
stage-3 stage-4` is empty; `stage-1/` = `20ececc4...` and `stage-2/` = `2a3213a1...`
unchanged. `notes/checks/`, requirements registries and the Stage 3 contract are
byte-identical to parent `8245fbfe...` — no tool or scorer defect found this round.

- `notes/state/verifier.md` — this state.
- `notes/usage/verifier.md` — usage record, including this item.
- `notes/stage-3-measurement-baseline2.md` — fresh full-volume latency and paired-loss
  evidence with the deciding requirement and commands.

## Open items
- Held-out split remains **UNRUN** (reserved for the single post-freeze final run).
- Strategist record for Stage 3 still needed for a final PASS.

## Next action
On a new handoff from the Lead: if it is the integrated revision after the Strategist
record, confirm the record is in the room, check integration identity on unchanged code
and issue the final PASS without duplicating this run's full suite. Re-read this file
and `git log` first. Do not carry this revision's checker acceptance to a newer SHA with
changed product source.
