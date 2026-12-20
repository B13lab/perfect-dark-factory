# Builder usage log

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
