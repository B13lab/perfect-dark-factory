# Builder state

- Task: Stage 1 Work Item 2 — implement the complete Stage 1 Exposure service
  in `stage-1/` (lead handoff at starting revision
  `702aed6e7b9c0d3d7ae3d226a6eefffd7aaed38f`).
- Branch: `builder/stage-1`, based on that revision.
- Last verified revision: this commit (see git log). Official checker on the
  same working tree before commit: stage 1 PASS on shipped checks (8/8),
  stage 2 probe FAIL as required (no Stage 2 features implemented).
- Implemented: `stage-1/app.py` (stdlib-only HTTP service, SQLite/WAL durable
  state, per-caller idempotency committed with each mutation, export/import
  with checksum), `stage-1/Dockerfile`, `stage-1/RUN.md`.
- Planner: per (deployment, package) chooses the released newer version that
  maximises closed-exposure weight minus newly-opened-exposure weight over
  the days until that deployment's next window day (oldest version on ties);
  candidates ranked by that net value. This beat the §14 starting policy in
  offline oracle simulation (tune and validation splits) and end-to-end.
- Checks run: verifier black-box checks (all PASS except C014, which fails in
  the check itself — see below), heavy C020 PASS (slowest request 0.83 s
  local Windows run), manual SIGKILL-restart persistence PASS in Docker,
  loss-scorer replication PASS (see report to lead for scorer bugs found).
- Open items:
  - Verifier-check bug: C014 reads `upgrades` from the subset dict returned
    by its own `fields()` helper, so it raises KeyError for any server. The
    same plan assertions pass when read from the response body directly.
  - Verifier-scorer bugs: `stage1_loss.play()` unpacks the plan response in
    the wrong order (always "upgrades is not a list"), and its generator can
    install versions on day 0 that are only released later (mixed kinds).
    The verifier seat owns `notes/checks/`; builder did not edit it.
- Next action: wait for verifier verdict on this revision. Do not merge to
  main; lead merges after the verdict.
