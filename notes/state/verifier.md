# Verifier state

## Current task (Stage 4, Work Item 5 — final verdict on the integrated revision)

Lead handoff arrived 2026-12-20T19:19:49Z. Integrated revision to verify:
`f6678ab533b92d17729b813425cf1675cf6cc4f7` on `main` (contains Strategist record `31b7e89`
and Lead notes `f6678ab`). Working branch `verifier/stage-4-final` cut from that SHA; this seat
edits only `notes/`. Product code is byte-identical to the verified baseline
`30be349fbd929c801023d13fd747536177153828`.

### Preconditions verified (before freeze)

- `git diff --stat 30be349 f6678ab -- stage-1 stage-2 stage-3 stage-4` is empty.
- Locked folders byte-identical to their tags (tree ids): `stage-1` `fcc7ceba…` =
  `20ececc4…`; `stage-2` `f15a33d8…` = `2a3213a1…`; `stage-3` `106096fa…` = `8219703…`.
- `stage-4/` tracked files exactly `.dockerignore`, `Dockerfile`, `RUN.md`, `app.py`; no
  `stage-5` path in the tree.
- Strategist record `31b7e89` is in the room and in the integrated revision: NO CANDIDATE,
  two-candidate budget unspent, notes-only. No product code may land after final PASS.
- Baseline-PASS evidence stands at `f122017` / product `30be349`: official checker
  `s4-verifier-wi3b-r1` completed schema 2, stages 1-4 pass (8/12/6/6), claimed 4, overshoot
  null; own checks twice 59 PASS / 0 FAIL / 0 SKIP; 24 full-size validation kinds valid;
  held-out UNRUN. No own-check rerun needed on unchanged code.
- Scorer/check review: the strategist's carried tool note about
  `stage3_loss._add_bundles` is stale. The committed `notes/checks/stage3_loss.py` already
  carries the repair (a `referenced` set of installed `(package, version)` pairs keeps late
  swaps to unreferenced rows, lines 171-195), so the tune-seed `409 unknown_release` defect is
  gone at the integrated revision; validation and held-out were never affected.
  `stage4_loss.py self-test` PASS. No check or scorer repair is required before the freeze.

### Freeze point

Frozen head SHA is the pre-measurement commit on `verifier/stage-4-final` (recorded below once
made). The official checker and the single held-out split both run from a clean standalone
clone at that exact full SHA.

### Measurement plan

1. Official checker ONCE from the clean clone, fresh `RUN_ID`, `--stage 4 --mode isolated`.
   Accept only `state=completed`, schema 2, exact revision, stages 1-4 pass, `claimed_stage 4`,
   `overshoot null`.
2. Held-out split ONCE, post-freeze, full size, n=24 (one case per `KINDS` index 0..23,
   `s1.split_seed("stage2-heldout", i)`), one case per limited container (2 CPU / 3 GiB,
   1 s / 10 s timeouts), incremental per-case JSON for resume honesty, combined aggregate only.
3. Judge: 24/24 valid, 0 broken, 0 regressions; paired mean/SE, by-kind means, mean without
   best case, largest single loss; mean > 2×SE and BETTER/not-worse. Latency half-limits:
   normal endpoints <= 0.5 s, 0 over-half, 0 timeouts; reset/import < 5 s.
4. Commit notes-only final record, verify empty product diff checker-rev..final-head, post
   FINAL PASS/BLOCKED tagging `@azovbp/lead`, read room back, remove all containers.

## Prior item (Stage 4, Work Item 3 — BASELINE PASS)

Baseline verdict on committed latency fix `30be349fbd929c801023d13fd747536177153828`
(branch `builder/stage-4-latency`, parent `1a8cc959…`), accepted at `f122017`. Branch
`verifier/stage-4-baseline2` cut from that SHA; only `notes/` edited.

- Checker once: `s4-verifier-wi3b-r1`, run id `9b3abf8f9e834718a85c470d0370315b`, built from
  a standalone clean clone at the full SHA. `state=completed`, schema 2, `revision=30be349…`,
  stages 1-4 PASS (8/12/6/6), `claimed_stage 4`, `overshoot null`.
- Own checks twice: repaired inherited S2C021 in `stage4_checks.py` (it asserted a stage-3
  report on a stage-4 run) and documented it in `notes/checks/README.md`. Both runs from the
  clean clone with locked stage-3 previous, `--skip-s2-import --skip-overshoot --heavy --ui
  --control-dir --report`: **59 PASS / 0 FAIL / 0 SKIP each**, identical.
- Latency BLOCKED fixed: full 180-day plays at 300 deployments / 20 teams / 3,000 releases /
  600 advisories on 2 CPUs / 3 GiB with strict 1 s / 10 s timeouts. Slowest normal endpoint
  0.292 s (`POST /plans`), far under the 0.5 s half-limit; reset max 2.073 s, import 0.880 s;
  zero normal requests over 1 s. Requirement: `| Per-request timeout | 1 s (10 s for
  POST /_test/reset and POST /_test/import) |` (`C:\df\spec\stage-1.md:52`).
- Quality: all 24 full-size validation kinds run fresh, 24 valid / 0 broken, per-case losses
  identical to the previous baseline; mean gain 918,562,037, SE 81,384,003, no regressions.
- Raw output: `C:\df\work\s4-baseline2\`; checker `C:\df\work\checks\s4-verifier-wi3b-r1\`.
  All containers started for that item were removed.

## Starting identity (verified)

- HEAD at branch creation: `7e801659897f00d301d2e594fbead6e02a0e1652`.
- `stage-1/` empty diff vs `20ececc4…`; `stage-2/` vs `2a3213a1…`; `stage-3/` vs
  `8219703…`. No `stage-4/` path existed then; no product source edited by this seat.

## Grader contract summary (for the handoff)

- **Build context.** `--repo … --stage 4` selects `<repo>/stage-4/`; `Dockerfile` + `RUN.md`
  required. `docker build` 1,800 s timeout, network only during build. Listen on
  `0.0.0.0:${PORT}`. Locked stage-1/2/3 stay byte-identical.
- **Suites.** stages 1-4 all run against the stage-4 service with `implementation_stage=4`;
  only `test_sample.py` ships for stage 4. Suite passes on pytest exit 0 plus
  `complete_counts()`; folder claims stage on every cumulative suite >= 50%. Suite timeout
  3,600 s.
- **Previous stage.** Upgrade source is locked `stage-3/` (`8219703`) on the same internal
  network via `--previous-base-url`; `POST /_test/import` accepts a stage-3 export, continues
  the quarter, repeats completed responses, and enforces the scan `stale_time` and `known`
  floors after import.
- **Stage 4 surfaces (graded).** amendments/withdrawals, late exploits with `since`, by-moment
  exposures, late scans, `known`/`as_of`, acceptances, failed upgrades, stage-3 import, and the
  Stage 4 starting policy. No Stage 5.
- **No overshoot probe.** `probe_stage()` returns `None` for a stage-4 folder; `overshoot`
  stays `null`. Continued S3C015 necessarily fails on a correct build; recorded N/A (S4-055)
  and excluded with `--skip-overshoot`.
- **Restart.** `exposure` is in the harness `KILLED` set; a control-dir `restart-<id>.request`
  triggers `docker restart --signal KILL`. State survives from the service's own disk.
- **Limits.** 1 s per request, 10 s for reset/import, 60 s to first healthy response, 3,600 s
  per suite; 2 vCPU / 3 GiB; up to 20 teams / 300 deployments / 100 packages / 3,000 releases
  / 600 advisories / 30 packages per deployment / 180 days.
- **Exact checker command** (fresh `RUN_ID` per run):
  `wsl -d Ubuntu-24.04 -e bash -lc 'cd ~/darkfactory/starfield && .venv/bin/python -m harness run --track exposure --repo /mnt/c/df/work/s4-final/repo --stage 4 --mode isolated --out /mnt/c/df/work/checks/s4-RUN_ID'`
- **Report acceptance.** Only `state: completed`, schema 2, for the exact full SHA and stage 4;
  a running/interrupted/error or missing report is NOT RUN.

## Decisions and boundaries

- Prep-only reasoning carried forward; no Stage 4 product source created or changed by this
  seat. Held-out is spent exactly once by Work Item 5 and never rerun.
- Raw output stays under `C:\df\work`, never inside the result repository.

## Open items

- Complete the Work Item 5 measurements and post the FINAL verdict. No Stage 5 exists, so no
  overshoot probe applies.

## Next action

Run the official checker once and the single held-out split once at the frozen SHA, judge the
numbers, commit the notes-only final record, post the verdict tagging `@azovbp/lead`, read the
room back, remove all containers, and end the turn. Do not restart; the Lead starts a new
conversation for any next item.
