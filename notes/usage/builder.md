# Builder usage log

- Stage 1 Work Item 2 (2026-12-19): model muse-ember-1.1 (opencode-go).
  One long session: read registry/contract/checks/scorer, offline planner
  experiments against the loss oracle (medium tune+validation, 12 cases
  each), implemented the service, ran verifier checks locally and in Docker,
  heavy full-volume check, manual SIGKILL restart test, loss plays end to
  end (6 medium + 1 full), and two official checker runs (both stage 1 PASS
  on shipped checks). No external services used; no spend beyond model use.
