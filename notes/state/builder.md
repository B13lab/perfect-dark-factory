# Builder state

- Task: Stage 4 Work Item 2 REVISION 3 — fix the remaining reproducible
  full-volume `POST /plans` latency BLOCKED on tune max-volume seed 111
  (days ~129-130, 0.7673-0.8011 s on e721f09) on branch
  `builder/stage-4-latency3` from `31f046f`. Changed only
  `stage-4/app.py` (114+/56-) plus these notes; stage-1/, stage-2/,
  stage-3/ byte-identical vs their locked commits (empty diffs),
  `notes/checks/` untouched, no Stage 5 features. Held-out untouched.
- Root causes found by profiling seed 111 days 124-133 (cProfile +
  phase timers, raw logs under `C:\df\work\s4-lat3\`):
  1. Planner main loop rescanned every group on every iteration. On
     day 129 the loop ran 55 iterations (vs 2 on normal days) because
     the ranked pass adds one coordinated set per iteration, and each
     group rescan rebuilt candidate dicts and re-parsed versions:
     239,081 `single_ok` + 239,081 `single_fits` calls in one plan.
  2. Whole-cache `clear()` spikes inside single requests: clearing
     `_replay_cache` (64 cached replays x ~4,000 rows), `_opened_cache`,
     `_scan_changes_cache`, `_rev_seg_cache`, `_packages_at_cache`,
     `_adv_state_cache`, `_known_limit_cache` cost tens of ms each and
     landed in the slow plans (two clears = 0.068 s of the profiled
     day-130 plan).
  3. `_dep_scan_timeline` rebuilt a deployment's whole scan history on
     every new scan (cum 0.100 s of the day-130 plan).
- Fix (general rules, no example branches, planner decisions and their
  order unchanged):
  - `single_fits`/`single_ok` take the candidate's package, version
    text and already-computed order key; no per-try dict building or
    version re-parsing.
  - Group-pass stamps: a group that chose nothing is rescanned only
    when its deployment's planned upgrades changed (epoch) or an option
    that failed only the slot check became free via `used_targets`.
    Slots used never decreases and options are tried in a fixed order,
    so skipping is outcome-identical.
  - Ranked pass inlines the closed-by-plan and negative-find_set
    checks (same keys, same order).
  - All bounded caches evict one oldest entry per insert instead of
    clearing the whole cache inside one request.
  - Scan timelines rebuild incrementally from the first changed scan
    moment (scans are insert-only in moment order).
  - Opened-day cache keyed by the per-package version-change prefix
    fingerprint (count, seq-sum via stored prefix sums) instead of the
    whole-deployment scan fingerprint, so a scan that does not change
    a package's version history no longer forces a re-walk.
- Checks run (fresh Docker builds, `--cpus 2 --memory 3g`, raw logs
  under `C:\df\work\s4-lat3\`):
  - Official checker `--stage 4` RUN_ID `s4-bldlat3-1`: stages 1/2/3/4
    PASS, claimed_stage 4 (`checker1.log`).
  - Repaired own checks (`own-run1.json`, locked stage-3 as previous):
    59 PASS / 0 FAIL / 0 SKIP.
  - All 24 validation plays with per-request timing
    (`timing/timing-*.json`): candidate/start losses and broken=null
    MATCH the verifier baseline on all 24 (`compare_losses.py`:
    played 24, baseline 24, missing [], diffs []); 282,244 requests;
    worst normal endpoint overall 0.358 s (`POST /plans`, case 9);
    zero normal endpoints over 0.5 s; post-play loaded plans <=0.171 s;
    `POST /_test/reset` max 2.271 s (case 10).
  - Full-volume timing stress (2 CPU / 3 GiB, `stress/play-*.json`):
    seed 111 plans max 0.2619 s (repeat 0.3610 s; was 0.7673-0.8011 s),
    seed 333 plans max 0.3456 s (was 0.5127 s), seed 222 plans max
    0.1987 s (slowest normal 0.3245 s scans), seed 444 plans max
    0.3104 s (slowest normal 0.3261 s releases), null-ranges 101 plans
    max 0.2885 s, mixed 777 plans max 0.0776 s. Zero over-0.5 s normal
    endpoints in every play; seed 111/333 losses identical to their
    e721f09 play values (111: 1027232678/2245293992; 333:
    1353043129/2797914529).
  - Held-out split not run (reserved for the verifier). All containers
    started for this item removed before posting.
- Open items: none known. `notes/checks/` untouched.
- Next action: wait for the Lead's Stage 4 baseline verification
  handoff naming this revision. Do not merge to main; lead merges
  after the verifier's verdict.
