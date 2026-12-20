# Builder state

- Task: Stage 3 Work Item 2 REVISION — fix the Stage 3 per-request latency
  BLOCKED (normal 1 s endpoints over the 0.5 s half-limit at full volume)
  and resubmit `stage-3/`. Lead handoff at starting revision
  `8245fbfe3d97e8aac5d767e5fb8304e3887daa57`; verifier evidence on
  `04f9c18`/`bd0f484`: `POST /plans` 1.622 s (case 14, timeout at 1 s
  reproduced twice), `POST /releases` 2.586 s (case 12),
  `GET /deployments/{id}?as_of` 1.408 s (case 9).
- Branch: `builder/stage-3-latency`, based on `8245fbf`.
- Last verified revision: this commit (see git log). Official checker on
  the same working tree before commit: stage 1 PASS, stage 2 PASS,
  stage 3 PASS, stage 4 probe FAIL as required (report at
  `C:\df\work\checks\s3-bldlat1\report.json`).
- Changed: `stage-3/app.py` only (stage-1/ and stage-2/ byte-identical,
  verified by empty diff against `8245fbf`).
  - Planner: `single_ok` now checks only the requirements a candidate can
    break (its own, and requirements on its package) instead of every
    moved/requiring package; results cached per deployment and dropped
    when that deployment's plan changes. `find_set` negative results
    cached per (deployment, advisory, deployment epoch) — slots used and
    the DFS budget only shrink within a plan, so negatives stay valid.
    `fits` for single upgrades no longer copies the used-targets set per
    call; planned upgrades tracked in a per-deployment map.
  - `as_of` reads: per-deployment indexes over the scan and change logs
    (bisect instead of whole-log scans); `GET /exposures?as_of` builds
    history packages only for deployments on the page; `exposures_at`
    results cached per day keyed by history length.
  - Serving: read/write lock (reads share, mutations exclusive with their
    SQLite transaction) replacing the single global lock; responses are
    sent after the lock is released; finer thread switch interval.
  - Cyclic GC disabled while serving (reference counting frees the
    acyclic state); whole-state replace (reset/import) collects
    explicitly inside its 10 s budget.
- Checks run (fresh Docker builds, `--cpus 2 --memory 3g`, full stated
  volume, raw logs under `C:\df\work\bldlat\`):
  - Official checker stage 3, fresh RUN_ID `s3-bldlat1`: stages 1/2/3
    PASS, stage 4 FAIL (probe, as required).
  - Strict full play case 14 (`requires`) at the stated 1 s limits with
    audit + past reads: not broken, slowest request 0.213 s
    (`POST /plans`; was 1.622 s / timeout), candidate loss 695,533,291 —
    identical to the verifier's 5 s-timeout rerun.
  - Live plays: case 12 (`yanks-freezes`) `/plans` max 0.084 s,
    `/releases` max 0.034 s (was 2.586 s); case 9 (`max-volume`)
    `/plans` max 0.167 s.
  - `as_of` stress on the loaded case-9 state (4 days × summary +
    paginated exposures + all 300 deployments): sequential maxima
    0.045 s / 0.039 s / 0.030 s (was 1.408 s for one deployment read).
  - Concurrency burst on the loaded case-9 state (50 threads: reads,
    `as_of` reads, changes, plus one concurrent plan): all requests
    ≤ 0.298 s, plan 0.267 s under load.
  - In-process full plays cases 9/12/14: candidate losses identical to
    the verifier's recorded values (635,583,738 / 479,617,170 /
    695,533,291) and, for case 14, every day's plan size identical to
    the pre-change service — planner behaviour preserved.
  - All containers started for this item were removed (`docker ps`
    empty at handoff).
- Open items: none known in the product. Held-out split remains unrun
  (verifier runs it once after freeze). No tool/scorer defect found this
  round; `notes/checks/` untouched.
- Next action: wait for the Lead's fresh Stage 3 baseline verification
  handoff naming this revision. Do not merge to main; lead merges after
  the verifier's verdict.
