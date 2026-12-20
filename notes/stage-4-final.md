# Stage 4 — final verdict record (Work Item 5)

Status: IN PROGRESS. Completed values are filled after the frozen measurements.

## Integrated revision and preconditions

- Revision to verify: `f6678ab533b92d17729b813425cf1675cf6cc4f7` on `main`.
- Branch: `verifier/stage-4-final`, cut from that SHA; only `notes/` edited by this seat.
- `git diff --stat 30be349 f6678ab -- stage-1 stage-2 stage-3 stage-4` is empty; the product
  code is byte-identical to the baseline-PASS revision `30be349`.
- Locked-folder tree ids match their tags: `stage-1` `fcc7ceba…` (`20ececc4…`), `stage-2`
  `f15a33d8…` (`2a3213a1…`), `stage-3` `106096fa…` (`8219703…`).
- `stage-4/` tracked files: `.dockerignore`, `Dockerfile`, `RUN.md`, `app.py`; no `stage-5` path.
- Strategist record `31b7e89` is in the room and the integrated revision: NO CANDIDATE, budget
  unspent. Final-PASS precondition satisfied.

## Tool review before freeze

- `notes/checks/stage3_loss.py::_add_bundles` already carries the repair (a `referenced` set of
  installed `(package, version)` pairs, lines 171-195). The strategist's carried note about a
  tune-seed `409 unknown_release` defect is stale at the integrated revision; held-out and
  validation were never affected. No repair applied.
- `python notes/checks/stage4_loss.py self-test` PASS (all 24 kinds at sample size, one
  medium-size Oracle run, full-volume counts).
- No `stage-4/`, `stage-1/`, `stage-2/`, `stage-3/` or `notes/checks/` source changed by this
  seat in this item.

## Freeze point

- Pre-measurement commit on `verifier/stage-4-final`: (recorded after commit).
- All measurements below run from a clean standalone clone at that exact full SHA.

## Official checker (once)

(to be filled: fresh RUN_ID, state/schema/revision/stages/claimed/overshoot, raw path)

## Held-out split (single post-freeze run)

(to be filled: seeds, n, per-case JSON, aggregate, run-once status, raw paths)

## Quality and latency judgement

(to be filled: valid/broken/regressions, paired mean/SE, by-kind, mean without best case,
largest single loss, verdict; endpoint maxima, over-half, timeouts, reset/import)

## Verdict

(to be filled after posting to the room)
