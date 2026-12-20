# Verifier state

## Current task
Stage 2, Work Item 3 — baseline verdict on the Builder's Stage 2 revision. Lead's handoff
arrived at 2026-12-20T00:48:35Z naming Builder commit
`c93d37bb1ea38d1cf1dcc70347f76ca1da3f27e8` (branch `builder/stage-2`, parent `2de61bd`).
Work in progress: I investigated every check/scorer defect the Builder reported, confirmed each
against the Stage 2 specification, repaired only my own `notes/checks/` tools, and am now
building the fixed revision into a clean clone to run the official checker and my own suite.

## Revision and branch
Base revision: `c93d37bb1ea38d1cf1dcc70347f76ca1da3f27e8` (Builder). Fix branch
`verifier/stage-2-verify`, created from that commit; the exact head SHA is recorded in the
room verdict and in `notes/usage/verifier.md`. Only `notes/checks/` and `notes/state|usage/`
change; `stage-1/` and `stage-2/` product code are untouched by me. The verified clean clone
lives under `C:\df\work` (`/mnt/c/df/work` in WSL), never inside the result repository.

## Defects in my own tools — investigated and repaired
Each claim was tested against `C:\df\spec\stage-2.md`; all were genuine and are fixed:
- `Resp.fields()` returned only the pruned projection, so callers passing `{}` for a nested
  object could not read `packages`/`upgrades` (S2C002, S2C008, S2C011, S2C012, S2C015,
  S2C017). It now returns the full body after asserting the named fields.
- S2C012 expected `1.1.0`, but with range `fixed=1.2.0` that version is still inside the range;
  the oldest version that closes the exposure is `1.2.0`. Corrected.
- S2C010 and S2C033 scanned `d1` twice; a scan replaces everything (§8), so only the second
  package remained. Both now send one scan with both packages.
- S2C013 yanked version `"3.0"`, which is not a plain version and is 422 at body validation
  (§4) before the state check. Now uses valid, unreleased `"3.0.0"` → 409 unknown_release.
- S2C017 expected upgrades on days 4 and 8 although `fleet()` gives `d1` windows `[0]`; `d1`
  is now reset with all-day windows, matching the check's own comment.
- S2C019 requested plans on days 2..29 after freezes raised the highest accepted day to 6;
  those days are stale_time (§3). Plans now start at day 7.
- `stage2_loss.py` yanked versions released after the yank day (history had no release day);
  candidates are now restricted to versions released on or before the yank's day.
- `stage2_loss.py` `_audit` compared a limit=500 filter page with only the first 50 oracle
  rows; it now paginates the filtered query and compares the whole filtered list.

After repair: `python -m py_compile` clean, `stage2_checks.py --list` enumerates all 28 checks
(S2C001–S2C021, S2C030–S2C036), `stage2_loss.py self-test` PASS at full stated volume
(300 deployments, 20 teams, 100 packages, 3,000 releases, 600 advisories, 180 days; starting
policy loss 123,820,724).

## Open items
- Run the official WSL checker once on the fixed full SHA in a clean clone; accept only a
  completed stage-2 report for the same revision and confirm the stage-3 overshoot probe fails.
- Run my own Stage 2 checks twice (including `--heavy` full-volume timing and UI), plus the
  relevant Stage 1 regression checks.
- Measure baseline quarter loss on validation at full volume with all event kinds; keep the
  held-out split for one post-freeze run. Any response over half the 1 s limit at full volume is
  a BLOCKED.
- Inspect dashboard screenshots at desktop and phone width, report concrete defects to Builder.
- Post PASS/BLOCKED/NOT RUN with the full SHA, commands and deciding output, tagging
  @azovbp/lead; confirm `stage-1/` diff equals the locked folder.

## Next action
Continue Work Item 3: build the fixed revision into a clean clone with no outbound network,
run the official checker and my own checks, measure, inspect the dashboard, then post the
verdict and commit this state/usage update. A final PASS later requires a Strategist record;
this item is a baseline PASS only.
