# Stage 3 requirement registry (Exposure — dependencies and reading the past)

Prepared by Verifier before any `stage-3/` implementation existed. Every quoted line comes from
`C:\df\spec\stage-3.md` (the full specification supplied with this job); delivery and language
lines come from the job instructions. Section references such as §3 and §10 refer to
`stage-1.md`; named sections such as "Versions" refer to `stage-2.md`.

Stage 1 and Stage 2 requirements continue to apply: `notes/requirements.md` (R001–R102) and
`notes/requirements-stage2.md` (S2-001–S2-053). This registry numbers only the Stage 3 additions,
the Stage 1/2 requirements Stage 3 changes, and the delivery/verification requirements. The
continued Stage 1/2 checks are carried unchanged in `notes/checks/stage3_checks.py` as S2C*, so
they are part of the Stage 3 verdict too. Checks are black box: they decide from HTTP responses,
rendered browser output and file presence — never from implementation source.

Status meanings: `PENDING` (check written and committed, no candidate verified), `PASS`,
`BLOCKED`, `N/A` (recorded for completeness; decided by the grader probe). Check ids `S3C*` are
in `notes/checks/stage3_checks.py`; `S3S001` is `notes/checks/stage3_loss.py`.
`python notes/checks/stage3_checks.py --list` prints the concrete names. S3C012 needs
`--control-dir`; S3C013 needs `--heavy`; the dashboard checks need `--ui`.

---

## 1. Requirements on releases

### S3-001
> "A release may carry `"requires"`: a list of up to 10 requirements, each naming another package of the same ecosystem and a range of its versions"
- Check: S3C001
- Status: PENDING

### S3-002
> "A release without `requires` requires nothing."
- Check: S3C001
- Status: PENDING

### S3-003
> "Ranges are as in §3, in the ecosystem's order ("Versions")."
- Check: S3C001
- Status: PENDING

### S3-004
> "A requirement names a package other than the release's own, at most once per release."
- Check: S3C001
- Status: PENDING

### S3-005
> "The package it names need not have a release yet. The release record always shows `requires`, `[]` when there is none."
- Check: S3C001
- Status: PENDING

### S3-006
> "A package **requires** another on a deployment when the release of the version the deployment runs lists it."
- Check: S3C002, S3C003
- Status: PENDING

### S3-007
> "The requirement **holds** when the deployment runs the required package at a version inside the requirement's range."
- Check: S3C002, S3C003, S3C004
- Status: PENDING

## 2. Top-level packages and `via`

### S3-008
> "A package a deployment runs is **top-level** when no other package the deployment runs requires it."
- Check: S3C002, S3C003
- Status: PENDING

### S3-009
> "Every exposure gains `via`: the top-level packages from which the exposure's package can be reached by following requirements between packages the deployment runs, including the package itself when it is top-level."
- Check: S3C002, S3C003
- Status: PENDING

### S3-010
> "Each is named by its package name, in package order, without repeats; the list is empty when no top-level package reaches it."
- Check: S3C002, S3C003
- Status: PENDING

### S3-011
> "`via` is carried on every exposure beside ecosystem, package, version and the §9 fields."
- Check: S3C002, S3C008
- Status: PENDING

## 3. Plans

### S3-012
> "Rule 3 of §1 gains a third sentence, and rule 4 is replaced" (the Stage 1/2 rule 3 and rule 4 checks continue to apply where unchanged).
- Check: S3C004, S3C005, S3C006
- Status: PENDING

### S3-013
> "After a deployment's upgrades in a plan are carried out together, every requirement of an upgraded package holds, and so does every requirement on an upgraded package."
- Check: S3C004, S3C006
- Status: PENDING

### S3-014
> "A plan's upgrades take fewer than `slots` slots only when no set of upgrades of one deployment, which rule 3 allows to be added to the plan together, would close an open exposure."
- Check: S3C005
- Status: PENDING

### S3-015
> "A deployment's upgrades on one day are carried out at the same time."
- Check: S3C004, S3C005
- Status: PENDING

### S3-016
> The Plans example: a three-slot coordinated set (both clients to `2.0.0`, `libz` to `1.1.0`) must close the exposure; `libz 2.0.0` would break the worker's requirement; with two slots no set fits.
- Check: S3C005
- Status: PENDING

### S3-017
> Continued Stage 2 slot counting, yanks, freezes, windows and one-upgrade-per-package rules apply to coordinated sets.
- Check: S3C006, S2C009, S2C011, S2C013
- Status: PENDING

## 4. Reading the past

### S3-018
> "`GET /exposures` and `GET /summary` accept an `as_of` query parameter: a day, an integer from 0 to the highest accepted `day`."
- Check: S3C007
- Status: PENDING

### S3-019
> "Anything else is `422 validation_failed`, checked after `limit` and `after`."
- Check: S3C007
- Status: PENDING

### S3-020
> "With `as_of`, the response shows the fleet as it stood at the end of that day, after every request whose `day` was at most `as_of`, and nothing later"
- Check: S3C008, S3C009, S3C010
- Status: PENDING

### S3-021
> "The exposures are those open at the end of that day, with the `version` and `via` they had then."
- Check: S3C008
- Status: PENDING

### S3-022
> "`exploited` is whether the advisory's `exploited_day` is at most `as_of`, and `overdue` whether `as_of` is greater than `fix_by`."
- Check: S3C008
- Status: PENDING

### S3-023
> "The summary's `day` is `as_of`, and its counts and `risk` are worked out from those exposures with weights on that day (§11)."
- Check: S3C009
- Status: PENDING

### S3-024
> "Every other query parameter of `GET /exposures` applies as without `as_of`."
- Check: S3C007, S3C008, S2C010, S2C033
- Status: PENDING

### S3-025
> "`GET /deployments/{deployment_id}` accepts `as_of` too, with the same rule, and shows the deployment as it stood at the end of that day"
- Check: S3C007, S3C010
- Status: PENDING

### S3-026
> "the criticality and windows it had then, what its latest scan up to that day reported, and that scan's `day` as `last_scan_day` (`null` when there was none)."
- Check: S3C010
- Status: PENDING

## 5. Upgrades and state transfer

### S3-027
> "`POST /_test/import` also accepts a document exported by the stage-2 service."
- Check: S3C011
- Status: PENDING

### S3-028
> "Its releases require nothing, every package keeps its ecosystem, and the quarter continues from where the export left it."
- Check: S3C011
- Status: PENDING

### S3-029
> "A response completed before the export is repeated exactly as it was."
- Check: S3C011
- Status: PENDING

### S3-030
> "After such an import, `as_of` must also be at least the highest `day` the document records; earlier is `422 validation_failed`."
- Check: S3C011
- Status: PENDING

## 6. Starting policy and measurement

### S3-031
> "The policy of §14 applies, with one change: an upgrade is added only when rule 3 allows it to be added to the plan; the version it moves to is the oldest that closes the exposure and that rule 3 allows."
- Check: S3S001
- Status: PENDING

### S3-032
> "An exposure that no such version closes is passed over. When a walk adds an upgrade, walk the list again."
- Check: S3S001, S3C005
- Status: PENDING

### S3-033
> "When a walk adds nothing, take the first exposure on the list that a set of upgrades of its deployment, which rule 3 allows to be added to the plan together, would close; add such a set with the fewest upgrades and walk again. Stop when there is none."
- Check: S3S001, S3C005
- Status: PENDING

### S3-034
> "How well a quarter went is its loss (§11). A service that plans better than this policy ends the same quarter with a lower one." (continued from §14)
- Check: S3S001
- Status: PENDING

## 7. Delivery, retries, persistence and interface (continued and Stage 3-specific)

### S3-035
> "Deliver an HTTP service, a `Dockerfile` and a `RUN.md` with a command that builds and starts the service without manual setup." — for `stage-3/`.
- Check: S2C001
- Status: PENDING

### S3-036
> "Use English for every room message, handoff, verdict, final report, and submission artifact ... Use English for user-facing interface text."
- Check: S2C001, S2C030–S2C036
- Status: PENDING

### S3-037
> "`GET /dashboard` serves a page for the operations team and needs no token. It is served by the service itself and loads nothing from any other host." (continued Stage 2 dashboard)
- Check: S3C014, S2C030–S2C036
- Status: PENDING

### S3-038
> The `data-testid` table of Stage 2's "Dashboard" continues to apply to the Stage 3 dashboard.
- Check: S3C014, S2C030–S2C036
- Status: PENDING

### S3-039
> "A repeat is recognised after a restart of the container (§2)." — including requires and completed idempotency responses.
- Check: S3C012, S2C020
- Status: PENDING

### S3-040
> "State survives a restart of the container, including one that gives the process no chance to shut down: every response the service has sent stays true after it." (continued)
- Check: S3C012, S2C020
- Status: PENDING

### S3-041
> "Per-request timeout 1 s (10 s for `POST /_test/reset` and `POST /_test/import`)" at the full stated volume, with requirements.
- Check: S3C013, S2C019
- Status: PENDING

### S3-042
> Mid-period events and all named event kinds are exercised at the full stated volume for the Stage 3 quarter-loss measure.
- Check: S3S001
- Status: PENDING

### S3-043
> Stage 4 overshoot boundary: Stage 4 surfaces (amendments, withdrawals, late scans, acceptances, `known`, `since`) must not be implemented in `stage-3/`.
- Check: S3C015, S2C021
- Status: PENDING

### S3-044
> Locked folders stay unchanged: `stage-1/` and `stage-2/` must not be edited by Stage 3 work.
- Check: git diff in the final verdict (not a black-box check)
- Status: PENDING
