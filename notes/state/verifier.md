# Verifier state

## Current task
Stage 4, Work Item 3 — **baseline verdict** on Builder's committed Stage 4 revision
`eee0c68e1772479dfeb7fcc651e26f56ead67d76` (branch `builder/stage-4`, parent `0f40508`).
Lead's handoff arrived 2026-12-20T15:20Z. Branch `verifier/stage-4-verify` was created from
`eee0c68`; this seat edits only `notes/`. Result repository `C:\df\dark-factory`; WSL
`/mnt/c/df/dark-factory`. State at handoff: locked stage-1/2/3 byte-identical to their tags.

### Work Item 3 result: BLOCKED (latency)
- Repaired all Builder-flagged defects in this seat's own prepared artifacts: S4C004, S4C006,
  S4C008, S4C018 in `notes/checks/stage4_checks.py`; and in `notes/checks/stage4_loss.py` the
  `begun_at` replay clamp, the 400-pair holding cap, acceptance note 6, the withdrawn-exploit
  generator case, plus an LRU cache on pure version comparison for tractability. Resolved the
  amendment/withdrawal timing question against `world_4.py`: those events are sent at the
  current day, so §3's strict rule holds; no product change is implied. Two more latent S4C018
  defects (timing a dict instead of a `Resp`, stale exercise days) were also repaired.
- Official checker once (`s4-verifier-wi3-r1`, run id `083c3d4c23f145bea8f11c54983111c9`,
  clone at `fa1b874…`): `state=completed`, schema 2, stages 1-4 pass, `claimed_stage 4`,
  `overshoot null`. Own checks twice from a fresh clone: 58 PASS / 0 FAIL / 1 SKIP each;
  full-volume slowest normal endpoint 0.134 s / 0.169 s (S4C018), reset 0.01/0.007 s,
  import 0.878/0.871 s; SIGKILL restart, locked-stage-3 import floors and dashboard
  desktop/phone screenshots all checked.
- Validation loss, 24 cases at full stated volume, all kinds mid-period Stage 4 events:
  24 valid, 0 broken; mean difference 918,562,037, SE 81,384,003 (better by >2 SE), mean
  without best case 891,813,691, no regressions. Held-out split UNRUN.
- **BLOCKED on latency:** a full 180-day play at 300 deployments/600 advisories shows
  `POST /plans` at 0.8–0.99 s from day ~165 onward (e.g. `null-ranges` case max 0.989 s;
  `max-volume` 0.563 s), breaching the 0.5 s half-limit. Reproduced with the official
  S4C018 probe absent because that probe uses slots=5 and a lighter state. Confirmed from
  inside the container after the play: days 180/181/182 = 0.818/0.816/0.812 s.
  Requirement line: `| Per-request timeout | 1 s (10 s for POST /_test/reset and POST /_test/import) |`
  (`C:\df\spec\stage-1.md:52`).
- Raw output under `C:\df\work\s4-baseline\` and `C:\df\work\checks\s4-verifier-wi3-r1\`.
  All containers started for this item were removed.


## Starting identity (verified)
- HEAD at branch creation: `7e801659897f00d301d2e594fbead6e02a0e1652`.
- `stage-1/` empty diff vs `20ececc4e6c89833e8900429114b8108131e9431` (stage-1-locked).
- `stage-2/` empty diff vs `2a3213a1b31375605711bfae55a967d359614d3e` (stage-2-locked).
- `stage-3/` empty diff vs `8219703876fcdce596c6739c935a66bbdaa86125` (stage-3-locked).
- No `stage-4/` path in the tree; no product source edited by this seat.

## Prep status (COMPLETE)
- `notes/requirements-stage4.md` — Stage 4 registry S4-001…S4-055 written from
  `C:\df\spec\stage-4.md`, with continued Stage 1-3 requirements, interpretative notes and
  measurement verdict rules. Statuses `PENDING` (or `N/A` for the Stage 4 overshoot item S4-055).
- `notes/checks/stage4_checks.py` — reuses the `stage3_checks.py` framework; registers all 43
  continued S2C*/S3C* checks by reference and adds S4C001–S4C018 from the Stage 4 text. `--list`
  enumerates 61 checks. Foreground self-tests: `py_compile` OK and `--list` clean (61 checks).
  Raw output `C:\df\work\checks\s4-prep\s4-list.txt`.
- `notes/checks/stage4_loss.py` — Stage 4 quarter-loss scorer / starting policy. `self-test`
  PASS in 9.001 s: generation checked for all 24 kinds at sample size; one medium-size
  (60 deployments / 60 days, amend-withdraw) Oracle run validated the starting policy, loss
  5,638,929 (finite), accepted-risk path hit (9 accepted-exposure-days), known/as_of and
  compare/verdict paths exercised. Bounds MAX_REPLAY_DAYS=20, MAX_HOLDING_SCAN=400,
  MAX_CLOSING_BUDGET=12. Raw output `C:\df\work\loss\s4-selftest.txt`.
- `notes/stage-4-contract.md` — grader contract from harness source (cli/plugin/report/
  docker_driver, conftest/world_4/stage_4 sample), reconciled with the observed facts.
- `notes/checks/README.md` — Stage 4 section with exact commands and option semantics.
- `notes/usage/verifier.md` — prep work log with model/token note.
- Validation and held-out splits remain unspent: validation reserved for the Builder baseline,
  the single held-out set for the one post-freeze final run.

## Grader contract summary (for the Builder handoff)
- **Build context.** `--repo … --stage 4` selects `<repo>/stage-4/`; `Dockerfile` + `RUN.md`
  required in the folder (or `<folder>/service`). `docker build` 1,800 s timeout, network only
  during build. `stage-4/` is copied from locked `stage-3/` and extended; the three locked
  folders stay byte-identical. Image must keep dependencies; listen on `0.0.0.0:${PORT}`.
- **Suites.** `stages = [s in 1..4]` all run against the stage-4 service with
  `implementation_stage=4`; only `test_sample.py` ships for stage 4. A suite passes only on
  pytest exit 0 plus `complete_counts()` (collected>0, all passed, zero fail/error/skip/deselect/
  xfail). Folder claims stage on every cumulative suite ≥ 50% (`PASS_BAR=0.5`). Suite timeout
  3,600 s (timeout = error, never pass).
- **Previous stage.** For stage 4 the upgrade source is locked `stage-3/` (`8219703`) on the
  same internal network via `--previous-base-url`; isolated mode rejects an external one.
  `POST /_test/import` must accept a stage-3 export (`GET /_test/export`), continue the quarter,
  repeat completed responses, and enforce the scan `stale_time` floor and `known` floor after
  import.
- **Stage 4 surfaces (graded, beyond the sample).** amendments and withdrawals (feed,
  Idempotency-Key, `409 withdrawn`, `amended_day`/`withdrawn_day`), late exploits with `since`
  (`422` outside 0..day, `409 before_publication`), by-moment exposures (last scan and last
  amendment up to the moment, `opened_day`, severity on the day read for `fix_by`), late scans
  (up to 14 days, `409 stale_time`, change only until the later scan, `last_scan_day` highest),
  `known` with `as_of` (`422` checked after `as_of`, reconstruct day `as_of` as known at end of
  `known`), acceptances (`from`/`until`, `accepted_until`, zero weight, no overdue, ignored by
  rule 4 on the plan day), failed upgrades (deployment keeps its version; scanner reports a
  change only when there is one), and the Stage 4 starting policy (Stage 3 policy with exposures
  accepted on the plan day left off the list). No Stage 5 concept — Stage 4 is the final stage.
- **No overshoot probe.** `probe_stage()` computes `"5"` for a stage-4 folder but returns
  `None` (no Stage 5), so no overshoot probe runs and `overshoot` stays `null`. Continued S3C015
  expects Stage 4 surfaces absent and necessarily FAILs on a correct build; recorded N/A
  (S4-055) and excluded with `--skip-overshoot`.
- **Restart.** `exposure` is in the harness `KILLED` set: a control-dir `restart-<id>.request`
  triggers `docker restart --signal KILL` with no shutdown chance. All state (amendments,
  withdrawals, late scans, acceptances, idempotency responses, import) survives from the
  service's own disk.
- **Limits.** 1 s per request, 10 s for reset/import, 60 s to first healthy response, 3,600 s
  per suite; 2 vCPU / 3 GiB; up to 20 teams / 300 deployments / 100 packages / 3,000 releases /
  600 advisories / 30 packages per deployment / 180 days. All Stage 1-3 limits continue.
- **Exact checker command** (fresh `RUN_ID` per run):
  `wsl -d Ubuntu-24.04 -e bash -lc 'cd ~/darkfactory/starfield && .venv/bin/python -m harness run --track exposure --repo /mnt/c/df/dark-factory --stage 4 --mode isolated --out /mnt/c/df/work/checks/s4-RUN_ID'`
- **Our check command:** `python notes/checks/stage4_checks.py --base-url http://svc:8080
  --repo /mnt/c/df/dark-factory --report <report.json> --previous-base-url http://stage3:8080
  --skip-s2-import --skip-overshoot --control-dir /out/control --heavy --ui
  --ui-out /mnt/c/df/work/s4-ui --out /mnt/c/df/work/own/s4-own-final.json`.
  `--previous-base-url` must be a locked stage-3 service for S4C015/S4C016; `--skip-s2-import`
  excludes continued S3C011 (which needs a locked stage-2 export). `--heavy` enables S4C018
  timing, `--control-dir` the SIGKILL watchers, `--ui` the browser checks, `--report` the
  grader-report check. SKIP never counts as a pass; exit 1 on FAIL.
- **Report acceptance.** Only `state: completed`, schema 2, for the exact full SHA and stage;
  a running/interrupted/error or missing-report is NOT RUN.

## Decisions and boundaries
- Prep only. No Stage 4 product source created or changed; no candidate or grader run requested
  in this item; validation and held-out splits remain unspent for the Builder baseline and the
  single post-freeze final run respectively.
- Scorer self-tests used only small tune/synthetic seeds (sample, plus one medium run); no
  validation/held-out cases and no service contacted. Raw output stays under `C:\df\work`,
  never inside the result repository. No containers were started.

## Open items
- None within this work item. Commit the prep notes/checks on `verifier/stage-4-prep`, post
  `prep done` with the full SHA tagging `@azovbp/lead`, read the room back, end the turn.

## Next action
Wait for Lead to merge prep and send the Stage 4 implementation handoff to Builder. On a new work
item, re-read this file and `git log` first.
