# Builder state

- Task: Stage 4 Work Item 2 REVISION 2 — fix the held-out full-volume
  latency BLOCKED (`POST /plans` and `GET /exposures` over the 0.5 s
  half-limit) on branch `builder/stage-4-latency2` from
  `c0332c9`. Changed only `stage-4/app.py` (390+/137-) plus these
  notes; stage-1/, stage-2/, stage-3/ byte-identical (empty diff vs
  `c0332c9`), `notes/checks/` untouched, no Stage 5 features.
- Fix (general rules, no example branches): replay results are cached
  per (day, seq_limit, replay version); the replay version bumps only
  on scan/revision inserts (amendment, withdrawal, late scan), the
  replay's only inputs, so acceptances/exploit-only/derived writes no
  longer invalidate it. A cached sorted key list serves paged
  `GET /exposures` without re-sorting; per-pair opened-day results are
  reused across replays under history fingerprints. Shared
  per-(deployment,package) scan-version lists and per-advisory
  revision segments are built once per replay.
- Checks run (fresh Docker builds, `--cpus 2 --memory 3g`, raw logs
  under `C:\df\work\s4-lat2\`):
  - Official checker `--stage 4` RUN_ID `s4-bldlat2-1`: stages 1/2/3/4
    PASS, claimed_stage 4 (`checker1.log`).
  - Repaired own checks (`own-run2.json`): 58 PASS / 0 FAIL / 1 SKIP
    (S2C021 needs a grader report path).
  - All 24 validation-quarter plays (audit on, per-endpoint timing,
    `plays/play-*.json`): candidate/start losses and broken=null
    MATCH the verifier baseline plays exactly on all 24
    (`compare_losses.py`: played 24, baseline 24, missing [], diffs []).
  - Timing across the 24 plays: worst normal endpoint per play ranged
    0.148-0.352 s. Case 8 null-ranges: `POST /plans` max 0.277 s,
    `GET /exposures` max 0.308 s. Case 9 max-volume: `POST /plans`
    max 0.352 s, `GET /exposures` max 0.256 s. No normal endpoint over
    0.5 s in any play. `POST /_test/reset` (10 s budget) max 7.147 s
    on case 8, otherwise ≤1.95 s.
  - Held-out split not run (reserved for the verifier).
  - All containers started for this item removed before posting.
- Open items: none known. `notes/checks/` untouched.
- Next action: wait for the Lead's Stage 4 baseline verification
  handoff naming this revision. Do not merge to main; lead merges
  after the verifier's verdict.
