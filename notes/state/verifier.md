# Verifier state

## Current task
Stage 2, Work Item 3 — **baseline verdict: PASS** on the Builder's Stage 2 revision. Lead's
handoff arrived at 2026-12-20T00:48:35Z naming Builder commit
`c93d37bb1ea38d1cf1dcc70347f76ca1da3f27e8` (branch `builder/stage-2`, parent `2de61bd`).

## Verified revision and branch
Branch `verifier/stage-2-verify`, created from the Builder's commit. Code revision checked in
a clean standalone clone: `0d14facdc1cb6ae2a1b44a91deb67c1a9a573000`. The final branch head
(this state/usage commit) is named in the room verdict; `git diff --stat` of stage folders
between the checked revision and the final head is empty, and `stage-1/` equals `stage-1-locked`
at `20ececc4e6c89833e8900429114b8108131e9431`. The clean clone lives at
`C:\df\work\verify-s2-final` (`/mnt/c/df/work/verify-s2-final` in WSL); raw output is under
`C:\df\work`, never in the result repository.

## Defects in my own tools — investigated and repaired
Each reported defect was tested against `C:\df\spec\stage-2.md`; all were genuine and repaired:
- `Resp.fields()` returned a pruned projection, so S2C002/S2C008/S2C011/S2C012/S2C015/S2C017
  could not read `packages`/`upgrades`; it now returns the full body after asserting fields.
- S2C012 expected `1.1.0`, which is still inside `fixed=1.2.0`; the oldest closer is `1.2.0`.
- S2C010, S2C011, S2C033 and S2C035 scanned one deployment twice; a scan replaces everything
  (§8). Each now reports both packages in one scan. S2C011/S2C035 were found by my own run 1
  after the `fields()` fix unmasked them.
- S2C013 yanked `"3.0"`, not a plain version; body validation precedes state (§4). Now uses
  valid, unreleased `"3.0.0"` → 409 unknown_release.
- S2C017 reset `d1` to all-day windows, matching its own comment; S2C019 starts plans at day 7
  after freezes raise the highest accepted day to 6 (stale_time otherwise, §3).
- `stage2_loss.py` now restricts yank candidates to versions released on or before the yank
  day, and `_audit` paginates the ecosystem-filter query and compares the whole list.

No product source was touched. After repair: `py_compile` clean, `--list` enumerates 28 checks,
`stage2_loss.py self-test` PASS at full stated volume.

## Evidence (all foreground, time-limited)
- Official checker `s2-verifier-wi3-r2` (run_id `a78228ed756644ceb568e1a11bed4e93`):
  `state=completed`, schema 2, revision `0d14fac...`, stage 1 8/8, stage 2 12/12, stage 3
  overshoot probe FAIL (0 of 6 passed), `claimed_stage=2`, `overshoot=null`.
- Own Stage 2 suite twice at `0d14fac...`: 28/28 PASS both runs, identical status sets.
  Full volume (300 deployments / 20 teams / 100 packages / 300 releases / 180 days): slowest
  0.087 s and 0.077 s; reset 0.010/0.015 s, import 0.105/0.090 s. SIGKILL restart replayed
  yank/freeze idempotency. Grader-report check accepted the same-SHA completed report.
- Stage 1 regression relevance: C001–C019 and C021 PASS, C020 SKIP (no --heavy).
- Dashboard: six states at desktop 1280×800 and phone 390×844; required elements visible and
  readable, no overflow, contrast ≥ 9.11, Tab/Enter reach and activate Open, no external loads.
  Screenshots inspected under `C:\df\work\s2-out\ui-r2`; no concrete UI defect found.
- Validation full volume, all 14 named kinds: 14/14 valid, 0 broken, 0 regressions; mean
  difference 4,381,295 (candidate lower loss), SE 1,053,339.701, mean > 2×SE, mean without
  best case 3,508,007.692, slowest request 0.187 s, verdict BETTER.
  Raw: `C:\df\work\s2-out\loss-validation-full-n14.json`.
- One post-freeze held-out run (aggregate only): 6/6 valid, 0 broken, 0 regressions; mean
  difference 2,693,340.5, SE 806,878.425, mean without best 2,293,881.8, slowest 0.099 s,
  verdict BETTER. Raw: `C:\df\work\s2-out\loss-heldout-full-n6.json`.
- No response exceeded half the 1 s limit (0.5 s) at full volume; slowest 0.187 s. No
  requirement line is broken, so no BLOCKED.

## Open items
- Stage 2 remains open for the Strategist record; a final PASS cannot be issued until that
  record is in the room.

## Next action
Baseline PASS posted tagging @azovbp/lead. Hold for a new Lead handoff; on wake-up re-read this
file and `git log`. Do not restart Stage 2 verification on an unchanged SHA.
