# Builder state

- Task: Stage 4 Work Item 2 — implement the complete Stage 4 Exposure
  service in `stage-4/` (copied from locked `stage-3/`, extended), starting
  revision `0f40508bfaa41b1f412485357d65bd2d6ccbf3e3` on branch
  `builder/stage-4`.
- Last verified revision: this commit (see git log). Official checker on
  this working tree before commit: stage 1 PASS, stage 2 PASS, stage 3
  PASS, stage 4 PASS (report at `C:\df\work\checks\s4-bld2\report.json`;
  a fresh run on the committed revision follows in the same turn and is
  reported to the room with the commit id).
- Changed: `stage-4/` only (stage-1/, stage-2/, stage-3/ byte-identical,
  verified by empty diff against `0f40508`).
  - Exposures are now derived by moment replay: every accepted request
    takes an acceptance sequence; a pair's scan and advisory-revision
    moments are walked in (day, seq) order to find `opened_day`; `fix_by`
    uses the severity on the day read. `as_of` replays with current
    knowledge (late scans included); `known` truncates sequences at the
    first accepted request with day > known (`GET /exposures`,
    `GET /summary`, and also `GET /deployments/{id}` — see below).
  - New surfaces: `POST /advisories/{id}/amendments` and `/withdrawal`
    (feed, Idempotency-Key, `409 withdrawn`, `amended_day`/`withdrawn_day`
    on every advisory record), exploited `since` (422 outside 0..day,
    `409 before_publication`), late scans (up to 14 days below the highest
    accepted day, `last_scan_day` is the highest scan day, runs change only
    until the later scan), `POST /acceptances` (team own/ops, 404/409
    rules, `accepted_until`, zero weight, not overdue, rule 4 excludes
    accepted exposures; planner also leaves them off).
  - Amendments/withdrawals may be inserted at their moment within the
    same 14-day window as late scans (exclusively: day > highest-14);
    every other request keeps the strict §3 rule. Assumption recorded
    because the prepared checks require both (S4C007: amendment at
    highest-14 is `409 stale_time`; S4C010: amendment 4 days back is
    accepted and excluded again by `known`).
  - Failed plan upgrades need no endpoint: the scanner simply reports no
    change, and exposures/runs are unchanged (S4C014 model).
  - Imports: stage-4 format v4 (revisions, acceptances, exploit events,
    acceptance log) round-trips; stage-3/v2/v1 documents convert with
    synthetic sequences, completed responses repeated verbatim, and the
    document's highest day as the scan/`known` floor.
  - Planner search fix (found via the official sample): coordinated-set
    DFS now tries best-net closers first and ranks holder/target
    candidates by how few requirements they break (then version), with
    the per-exposure node budget raised 36 -> 144 under the unchanged
    global 900-node cap. Without this a valid closing set was missed
    (rule 4) on the shipped sample quarter at day 25.
- Checks run (fresh Docker builds, `--cpus 2 --memory 3g`, raw logs under
  `C:\df\work`):
  - Official checker `--stage 4` RUN_ID `s4-bld2`: stages 1/2/3/4 PASS.
  - Own checks (stage4_checks, locked stage-3 as previous, skip overshoot
    and s2-import): all continued S2C*/S3C* PASS; S4C001,002,003,005,007,
    009,010,011,012,013,014,015,016,017 PASS. Four prepared-check defects
    found, left to the verifier (requirement built to, checks disagree):
    S4C004 creates A2..A4 at day 0 after A1 raised the highest day to 5
    (409 stale_time per §3); S4C006 calls `release(..., requires=...)`
    which the stage3 helper does not accept (TypeError in the check);
    S4C008 expects `opened_day == 7` after a late day-7 scan that reruns
    the version already running since day 5 (moment rules and the loss
    oracle both say 5); S4C018 loops its Stage 4 endpoint exercises at
    days 30..150 after the main loop has reached day 179, so every
    exercise is stale_time under §3/14-day rules.
  - Heavy: continued S3C013 full-volume play PASS (slowest < 0.5 s).
    S4C018 itself fails on the stale-loop defect above before timing.
  - Loss scorer: self-test PASS; tune medium run-set — 1 of 4 cases
    valid (the rest break in the oracle: `begun_at` clamps opened_day to
    a 20-day replay window, and one generated acceptance targets an
    exposure the service's plans had already closed — the scorer's own
    note 6). Deployment reads with `known` are supported (superset of
    the spec text) because the loss audit reads them that way.
  - SIGKILL: state (amendment, acceptance, late exploit `since`,
    idempotent responses) verified intact after `docker kill --signal
    KILL` + restart.
  - Held-out split not run (reserved for the single post-freeze run).
  - All containers started for this item were removed (`docker ps` empty).
- Open items: the four check defects and two oracle defects above, for
  the verifier to repair; no known product defects. `notes/checks/`
  untouched.
- Next action: wait for the Lead's Stage 4 baseline verification handoff
  naming this revision. Do not merge to main; lead merges after the
  verifier's verdict.
