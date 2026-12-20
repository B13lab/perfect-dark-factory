# Builder state

- Task: Stage 3 Work Item 2 — implement the complete Stage 3 Exposure service
  in `stage-3/`, copied from locked `stage-2/` and extended (lead handoff at
  starting revision `d34af5285bf4bc678edad66ec6b6ad19c94b4413`).
- Branch: `builder/stage-3`, based on that revision.
- Last verified revision: this commit (see git log). Official checker on the
  same working tree before commit: stage 1 PASS, stage 2 PASS, stage 3 PASS,
  stage 4 probe FAIL as required (claimed stage 3 on shipped checks, report
  at `C:\df\work\checks\s3-bld2\report.json`).
- Implemented: `stage-3/app.py` (stdlib-only HTTP service extending the locked
  Stage 2 service unchanged in behaviour; release `requires` with shape,
  bounds, uniqueness and size validation and `requires` always echoed;
  `via` on every exposure from top-level packages following requirements
  between running packages; rule 3's requirement sentence and rule 4's
  coordinated minimal sets in the planner; `as_of` on `GET /exposures`,
  `GET /summary` and `GET /deployments/{id}` reconstructed from persisted
  scan/exposure-history logs; stage-1/stage-2 export documents accepted by
  `/_test/import` with the `as_of` floor at the document's highest recorded
  day; Stage 4 surfaces not implemented), `stage-3/Dockerfile`,
  `stage-3/RUN.md`.
- Planner: Stage 2 per-group net scoring (closed minus newly opened weight
  until the next upgrade opportunity) for single upgrades with positive net,
  each added only when rule 3 allows it to join the plan so far; when no
  positive single can be added, the first exposure in weight order that a
  coordinated set would close is taken with a smallest such set (bounded
  search: singles exact for every ranked exposure, coordinated DFS bounded
  per the contract's tractability bounds), and the walk repeats.
- Checks run: verifier Stage 3 checks against a fresh Docker build (all PASS
  except the defects listed below; UI S2C030-S2C036 PASS with screenshots
  under `C:\df\work\ui-s3`), S2C019 heavy PASS, manual SIGKILL-restart
  persistence PASS (yank replay, `via`, `as_of`), manual Stage 2→Stage 3
  import PASS (ecosystems kept, releases require nothing, pre-export plan
  response repeated exactly, `as_of` floor enforced), and loss measurement
  on a locally patched scorer copy under `C:\df\work\lossfix3` (see below):
  medium validation n=8 BETTER (mean difference 1,156,873, SE 342,560, no
  regressions, slowest 0.34 s incl. reset), full-volume `requires` quarter
  valid with slowest request 0.302 s and candidate loss well below the
  starting policy.
- Open items (defects in the verifier's own Stage 3 checks/scorer, not edited
  by builder; each reproduced against a spec-correct response ):
  - S3C003 calls `.require(422, "already_released")`; the status for
    `already_released` is 409 (§6), which the service returns.
  - S3C009 asks for `GET /summary?as_of=8` while the highest accepted day is
    2; the specification limits `as_of` to 0..highest accepted day, so 422
    is correct.
  - S3C010 expects plain deployment `packages` without `"ecosystem"`; Stage 2
    requires every record to carry its ecosystem, and the service does.
  - S3C011 creates a plan on day 2 and then publishes advisories on day 0,
    which is `409 stale_time`; with the advisories published first the same
    scenario passes (verified manually against a locked Stage 2 export).
  - S3C014 inspects `Resp.text`, which the check's own client truncates to
    400 characters, so it cannot see any `data-testid` in the dashboard
    head/CSS; the rendered dashboard passes S2C030-S2C036.
  - `stage3_loss.py` (repo copy): `make_quarter`'s requirement closure picks
    versions released after the scan day that reports them (day-0 scans are
    refused `409 unknown_release` by any correct service, so S3C013 cannot
    pass as written); `_audit` compares field-subset rows against full
    oracle rows including `via`; and `Oracle.tops` adds the visited node's
    name instead of the top-level package's name to `via`. Builder measured
    loss on a copy under `C:\df\work\lossfix3` with only those three defects
    patched; the repository copies are untouched.
- Next action: wait for verifier verdict on this revision. Do not merge to
  main; lead merges after the verdict.
