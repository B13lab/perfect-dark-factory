# Verifier state

## Current task
Stage 3, Work Item 1 — prepare the Stage 3 requirements registry, checks and measurement
contract. Lead's handoff named starting revision `8c83f7647fc1019c8aa81115c0092016a22b41b0`
(`main`). This is prep only: no Stage 3 implementation has started.

## Branch and files
Branch `verifier/stage-3-prep`, created from `8c83f7647fc1019c8aa81115c0092016a22b41b0`;
notes only, no product code and no commit to `main`. `stage-1/` (locked `20ececc4...`) and
`stage-2/` (locked `2a3213a1...`) must stay unchanged; no stage product source was edited.

- Registry: `notes/requirements-stage3.md` — S3-001..S3-044, each with a quoted specification
  line, covering check and status (`PENDING`); continued Stage 1/2 requirements are referenced,
  with their S2C* checks carried into the Stage 3 suite.
- Checks: `notes/checks/stage3_checks.py` — 43 checks (28 continued S2C* + S3C001–S3C015).
  S3C001 release `requires`; S3C002/S3C003 `via`; S3C004 rule 3; S3C005 rule 4 coordinated sets;
  S3C006 yanks/freezes; S3C007 `as_of` validation; S3C008–S3C010 `as_of` exposures/summary/
  deployments; S3C011 stage-2 import; S3C012 SIGKILL persistence; S3C013 full-volume timing;
  S3C014 dashboard continuation; S3C015 Stage 4 overshoot boundary.
- Scorer: `notes/checks/stage3_loss.py` — generator with requirements, bundle profiles and
  closure, Oracle with `needs`/`tops`/`via`, requirement-closure validation, Stage 3 rule 4 and
  `as_of` audit; `compare` reuses the paired statistics.
- Contract: `notes/stage-3-contract.md`; commands in `notes/checks/README.md`.

## Artifact self-checks (foreground)
- `python -m py_compile notes/checks/stage3_checks.py notes/checks/stage3_loss.py` clean.
- `stage3_checks.py --list` enumerates 43 checks.
- `stage3_loss.py self-test` PASS: generation at full stated volume for all 17 named kinds;
  full simulation on `mixed`, `requires` and `yanks-freezes`; 3,660 requirement edges, non-empty
  `via` and `as_of` snapshots; every starting-policy plan valid. Counts: 300 deployments, 20
  teams, 100 packages, 3,000 releases, 600 advisories, 180 days, 68 yanks, 47 freezes.
- No service existed, so no HTTP/UI/grader run was made. The tractability bounds in the scorer
  are recorded in `notes/stage-3-contract.md`.

## Grader contract (observed from the harness)
`--stage 3` builds `stage-3/` as the service, builds locked `stage-2/` as the upgrade source
(`--previous-base-url`), runs cumulative suites 1–3 against the stage-3 service, and runs the
stage-4 overshoot probe (amendments, withdrawals, late scans, acceptances, `since`, `known`).
Health 200 with `status=ok` in 60 s; isolated network with no outbound access; SIGKILL restart
from control dir; 1 s per request / 10 s reset and import; 2 vCPU / 3 GiB; full volume as above.
A verdict needs a completed schema-2 report for the exact SHA with `overshoot=null` and
`claimed_stage=3`. Stage 4 features must not be implemented in `stage-3/`.

## Open items
- Builder starts only on the Lead's implementation handoff naming the prepared checks and the
  starting revision. Do not run any Stage 3 verdict before that handoff.

## Next action
Post "prep done" in the room with the full commit SHA, registry path and contract summary,
tagging Lead; read the room back once; then hold for the next Lead handoff. On wake-up re-read
this file and `git log`.
