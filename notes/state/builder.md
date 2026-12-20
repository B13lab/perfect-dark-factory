# Builder state

- Task: Stage 4 Work Item 2 REVISION — fix the Stage 4 late-period
  `POST /plans` latency BLOCKED on branch `builder/stage-4-latency`
  from `1a8cc959c34bd2a018e70c43d59aa8f46a3a927f`. Changed only
  `stage-4/app.py` (plus these notes); stage-1/, stage-2/, stage-3/
  byte-identical (empty diff vs starting revision), `notes/checks/`
  untouched, no Stage 5 features.
- Cause: every accepted request bumps the replay event version, so each
  late `POST /plans` re-derived all open exposures by re-walking every
  holding pair's full scan history, re-searching each scan listing for
  the pair's package and re-parsing the advisory ranges at every
  moment. Cost grew with history length (days 165-179 at 0.79-0.91 s).
- Fix (general rules, no example branches):
  - `opened_day` results are cached across requests under a history
    fingerprint (included scan count + acceptance-sequence sum for the
    deployment, likewise for the advisory's revisions). Scans and
    revisions are only inserted within a state lifetime, so any late
    scan, amendment or withdrawal changes the fingerprint and forces
    recomputation; unchanged pairs are not re-walked.
  - Within one replay, per-(deployment, package) scan-version lists and
    per-advisory revision segments (active flag + parsed ranges) are
    built once and shared across pairs; moments that change neither
    the running version nor the advisory state are skipped.
  - `advisory_state_at` results are cached per (advisory, day,
    seq_limit, event version) and cleared on amendment/withdrawal/
    exploit; `known_limit` is cached per (known, seq_counter);
    `GET /summary` reuses one advisory state per advisory instead of
    recomputing it up to three times per exposure.
- Checks run (fresh Docker builds, `--cpus 2 --memory 3g`, raw logs
  under `C:\df\work\s4-lat\`):
  - Official checker `--stage 4` RUN_ID `s4-bldlat1` on this tree:
    stages 1/2/3/4 PASS, claimed_stage 4, overshoot null. A fresh run
    on the committed revision follows in the same turn.
  - Repaired own checks (locked stage-3 as previous,
    `--skip-s2-import --skip-overshoot --heavy --ui`, SIGKILL watcher
    in WSL): 58 PASS / 0 FAIL / 1 SKIP (S2C021 needs a grader report
    path). S4C018 slowest normal endpoint 0.144 s; S3C013 slowest
    0.193 s.
  - Full-volume loss plays with per-endpoint timing, before -> after:
    case 8 (null-ranges): `POST /plans` days 165-179 0.79-0.91 s ->
    0.17-0.25 s, play max 0.35 s (day 133); post-play days 180/181/182
    0.818/0.816/0.812 s -> 0.165/0.147/0.123 s. Case 9 (max-volume):
    play max 0.563 s -> 0.339 s, days 175-179 0.25-0.29 s; post-play
    0.193/0.159/0.175 s. No normal endpoint over 0.5 s in either play
    (only `/_test/reset`/`/_test/import`, 10 s budget).
  - Quality identical: candidate/start losses and broken=null match
    the verifier's baseline plays exactly on cases 8, 9, 17
    (amend-withdraw), 19 (late-scans) and 20 (known).
  - Held-out split not run (reserved for the single post-freeze run).
  - All containers started for this item were removed in both Docker
    daemons (`docker ps` shows none of mine).
- Open items: none known. `notes/checks/` untouched.
- Next action: wait for the Lead's Stage 4 baseline verification
  handoff naming this revision. Do not merge to main; lead merges
  after the verifier's verdict.
