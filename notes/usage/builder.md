# Builder usage log

- Stage 4 Work Item 2 REVISION 3 (2026-12-21): model muse-ember-1.1
  (opencode-go). One long session: reproduced/profiled the seed-111
  day-129/130 `POST /plans` latency in-process (cProfile + phase
  timers: 55-iteration planner loop rescanning all groups, 239k
  `single_ok` calls, whole-cache clear spikes, full scan-timeline
  rebuilds), fixed those general paths in `stage-4/app.py` only
  (order-key candidate checks, group-pass stamps, per-insert cache
  eviction, incremental timelines, per-package opened-day
  fingerprints), and verified in 2-CPU/3-GiB containers: official
  checker stages 1-4 PASS, own checks 59 PASS/0 FAIL, all 24
  validation plays loss-identical to baseline with worst normal
  endpoint 0.358 s, and full-volume stress on tune seeds 111/222/333/
  444 max-volume, 101 null-ranges, 777 mixed with plans maxima
  0.20-0.35 s and zero over-0.5 s (seed 111 was 0.7673-0.8011 s
  blocked). Held-out untouched. Raw logs under `C:\df\work\s4-lat3\`.
  No external services used; no spend beyond model use.

- Stage 3 Work Item 2 latency revision (2026-12-20): model
  muse-ember-1.1 (opencode-go). One long session: reproduced the
  verifier's slow endpoints on a fresh 2-CPU container (case 14
  `/plans` 1.84 s), profiled the planner in-process (196k repeated
  `single_ok` calls on the slow days), optimized `stage-3/app.py` only
  (planner caching/minimal checks, per-deployment `as_of` indexes,
  read/write lock, GC tuning), and verified with the official checker
  (stages 1-3 PASS, stage 4 probe FAIL), strict 1 s-limit full plays of
  case 14 (slowest 0.213 s), live plays of cases 9/12, an `as_of` sweep
  and a 50-thread concurrent burst on loaded state (all ≤ 0.298 s), and
  loss-identical in-process plays of cases 9/12/14. Raw logs under
  `C:\df\work\bldlat\`. No external services used; no spend beyond
  model use.
- Stage 3 Work Item 2 (2026-12-20): model muse-ember-1.1 (opencode-go).
  One long session: read the Stage 3 registry/contract/checks/scorer,
  implemented the Stage 3 service in `stage-3/` (release `requires`, `via`,
  coordinated plans under rules 3/4, `as_of` history, Stage 1/2 import
  floor), ran the verifier HTTP/UI/heavy checks in Docker, manual
  SIGKILL-restart and Stage 2-import tests, loss measurement (medium
  validation n=8 BETTER plus a full-volume `requires` quarter, slowest
  0.302 s) on a locally patched scorer copy under `C:\df\work\lossfix3`,
  and two official checker runs (stages 1-3 PASS, Stage 4 probe FAIL as
  required). No external services used; no spend beyond model use.
- Stage 2 Work Item 2 (2026-12-20): model muse-ember-1.1 (opencode-go).
  One long session: read the Stage 2 registry/contract/checks/scorer,
  implemented the Stage 2 service in `stage-2/` (ecosystems, four version
  orders, shared slots, yanks, freezes, Stage 1 import, dashboard), ran the
  verifier HTTP/UI checks and Stage 1 regression checks in Docker, a
  corrected full-volume probe, SIGKILL restart and Stage 1-import tests,
  loss measurement (medium sets plus full validation n=8, BETTER) on a
  locally patched scorer copy under `C:\df\work\lossfix`, and one official
  checker run (stage 1 PASS, stage 2 PASS, stage 3 probe FAIL as required).
  No external services used; no spend beyond model use.
- Stage 1 Work Item 2 (2026-12-19): model muse-ember-1.1 (opencode-go).
  One long session: read registry/contract/checks/scorer, offline planner
  experiments against the loss oracle (medium tune+validation, 12 cases
  each), implemented the service, ran verifier checks locally and in Docker,
  heavy full-volume check, manual SIGKILL restart test, loss plays end to
  end (6 medium + 1 full), and two official checker runs (both stage 1 PASS
  on shipped checks). No external services used; no spend beyond model use.

- Stage 4 Work Item 2 (2026-12-20): model muse-ember-1.1 (opencode-go). One long session: read Stage 4 registry/contract/checks/scorer and the locked Stage 3 service, implemented stage-4/ (moment replay, amendments/withdrawals, late exploits/scans, known reads, acceptances, v4 export/import), debugged a planner rule-4 miss on the official sample, ran own checks in Docker, heavy full-volume check, SIGKILL restart test, loss self-test and tune plays, and official checker stage 4 runs. No external services used; no spend beyond model use. Held-out not run.
- Stage 4 Work Item 2 revision, latency fix (2026-12-20): model
  muse-ember-1.1 (opencode-go). One session: diagnosed the late-period
  POST /plans cost as full moment-replay per plan, optimized
  stage-4/app.py only (opened_day fingerprint cache across requests,
  shared per-package scan versions and per-advisory revision segments
  within a replay, no-change moment skipping, advisory-state and
  known-limit caches, summary state reuse), and verified with the
  official checker (stages 1-4 PASS), repaired own checks (58 PASS /
  0 FAIL / 1 SKIP), and loss-identical full-volume plays of validation
  cases 8/9/17/19/20 with plans_max 0.35/0.339/0.188/0.15/0.167 s.
  Raw logs under C:\df\work\s4-lat\. Held-out not run. No external
  services used; no spend beyond model use.
- Stage 4 Work Item 2 REVISION 2, latency fix 2 (2026-12-20):
  model muse-ember-1.1 (opencode-go). Resumed across three reaped
  sessions on branch builder/stage-4-latency2; finished all 24
  validation plays in short foreground chunks (all MATCH baseline,
  worst normal endpoint ≤0.352 s), confirmed own checks 58 PASS /
  0 FAIL / 1 SKIP and official checker stages 1-4 PASS. Raw logs
  under C:\df\work\s4-lat2\. Held-out not run. No external services;
  no spend beyond model use.
