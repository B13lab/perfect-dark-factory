# Stage 4 requirement registry (Exposure — revisions, late scans and accepted risk)

Prepared by Verifier before any `stage-4/` implementation existed. Every quoted line comes from
`C:\df\spec\stage-4.md` (the full specification supplied with this job), except the delivery and
language lines quoted from the job handoff. Numbered section references such as §3, §7, §8, §9,
§11 and §12 refer to `stage-1.md`; named sections such as "Reading the past" refer to
`stage-3.md`; "Versions" refers to `stage-2.md`.

The requirements of stages 1 to 3 continue to apply: `notes/requirements.md` (R001–R102),
`notes/requirements-stage2.md` (S2-001–S2-053) and `notes/requirements-stage3.md` (S3-001…).
This registry numbers only the Stage 4 additions and the Stage 1/2/3 requirements Stage 4
changes, plus delivery/verification requirements. The continued checks are carried unchanged by
`notes/checks/stage4_checks.py` (the S2C*/S3C* series from `stage3_checks.py`); new checks are
`S4C*` in the same file. The quarter-loss scorer is `S4S001` (`notes/checks/stage4_loss.py`).
Checks are black box: they decide from HTTP responses, rendered browser output and file
presence — never from implementation source.

Status meanings: `PENDING` (check written and committed, no candidate verified), `PASS`,
`BLOCKED`, `N/A` (recorded for completeness; decided by the grader probe). `python
notes/checks/stage4_checks.py --list` prints the concrete check names. S4C checks that need a
locked stage-3 service (`--previous-base-url`), SIGKILL control (`--control-dir`), full-volume
timing (`--heavy`) or browser rendering (`--ui`) report SKIP without those options; SKIP is
never counted as a pass.

Interpretative notes (carried, not guessed): a range with both bounds null is treated as holding
for any running version, as in §3; `POST /tokens`'s "exactly one of `role`, `feed` or `scanner`,
and `team_id`" has the same working reading as in earlier stages; the moment ordering of Stage 4
applies to *all* exposures, including those with Stage 1/2/3 `via`, ranges and ecosystems.

---

## 1. Amendments and withdrawals

### S4-001
> "POST /advisories/{advisory_id}/amendments      feed"
- Check: S4C001
- Status: PENDING

### S4-002
> "{\"day\": 12, \"ranges\": [{\"introduced\": \"1.0.0\", \"fixed\": \"1.3.0\"}], \"severity\": 85}"
> "→ 200 {\"advisory\": {...}}"
- Check: S4C001
- Status: PENDING

### S4-003
> "An amendment carries `day` and at least one of `ranges` and `severity`, each as in §7."
- Check: S4C001
- Status: PENDING

### S4-004
> "From then on, the advisory has the new values."
- Check: S4C002, S4C005
- Status: PENDING

### S4-005
> "A withdrawal carries `day` only. From then on, the advisory exposes nothing."
- Check: S4C003, S4C005
- Status: PENDING

### S4-006
> "Both take an `Idempotency-Key` as in §12."
- Check: S4C001, S4C003
- Status: PENDING

### S4-007
> "Amending, withdrawing or flagging (§7) a withdrawn advisory is `409 withdrawn`."
- Check: S4C002, S4C003, S4C004
- Status: PENDING

### S4-008
> "The advisory record shows its current `ranges` and `severity`, and always carries `amended_day` (the day of its last amendment, or `null`) and `withdrawn_day` (or `null`)."
- Check: S4C001, S4C003
- Status: PENDING

## 2. Exploits found late

### S4-009
> "POST /advisories/{advisory_id}/exploited      feed"
> "{\"day\": 30, \"since\": 24}"
> "→ 200 {\"advisory\": {..., \"exploited_day\": 24}}"
- Check: S4C004
- Status: PENDING

### S4-010
> "A flag may carry `since`: the day from which the advisory has been exploited, an integer from 0 to the flag's `day`. Anything else is `422 validation_failed`."
- Check: S4C004
- Status: PENDING

### S4-011
> "A `since` earlier than the advisory's `published_day` is `409 before_publication`."
- Check: S4C004
- Status: PENDING

### S4-012
> "The advisory's `exploited_day` becomes `since`; without it, the flag's `day`, as in §7."
- Check: S4C004
- Status: PENDING

## 3. Exposures over time

### S4-013
> "Requests are ordered by `day`, and requests with the same `day` by the order the service accepted them."
- Check: S4C005, S4C006
- Status: PENDING

### S4-014
> "A deployment runs, at a moment, what its last scan up to that moment reported."
- Check: S4C005, S4C007
- Status: PENDING

### S4-015
> "An advisory has, at a moment, the `ranges` and `severity` of its last amendment up to that moment, or those it was published with. It covers nothing before its publication or after its withdrawal."
- Check: S4C005, S4C006
- Status: PENDING

### S4-016
> "An exposure of a deployment to an advisory runs from the moment rule 2 starts to hold until the moment it stops. Its `opened_day` is the day of its first moment."
- Check: S4C005, S4C009
- Status: PENDING

### S4-017
> "Rule 5 becomes: an exposure's `fix_by` is its `opened_day` plus the days §9 gives for the advisory's `severity` on the day read: the highest accepted `day`, or `as_of`."
- Check: S4C005, S4C010
- Status: PENDING

### S4-018
> "An open exposure is one that holds now."
- Check: S4C005
- Status: PENDING

### S4-019
> "'Reading the past' shows each day as it is known now, including what a late scan received afterwards says about it."
- Check: S4C009, S4C010
- Status: PENDING

### S4-020
> (Continued Stage 1/2/3 exposure fields, `via`, pagination and filters apply at every moment.)
- Check: S4C005, S4C006
- Status: PENDING

## 4. Late scans

### S4-021
> "A scan's `day` may be up to 14 lower than the highest accepted `day`. Any lower is `409 stale_time`."
- Check: S4C007
- Status: PENDING

### S4-022
> "Every other request keeps §3's rule."
- Check: S4C007
- Status: PENDING

### S4-023
> "A scan with a lower `day` than another scan of the same deployment changes what that deployment runs only until the later scan."
- Check: S4C007, S4C008
- Status: PENDING

### S4-024
> "`last_scan_day` is the highest `day` among the deployment's scans."
- Check: S4C008
- Status: PENDING

### S4-025
> "The scanner reports a change only when there is one (§8)."
- Check: S4C014
- Status: PENDING

## 5. Reading what was known

### S4-026
> "`GET /exposures` and `GET /summary` also accept `known` together with `as_of`: a day from `as_of` up to the highest accepted `day`."
- Check: S4C009, S4C010
- Status: PENDING

### S4-027
> "Anything else, or `known` without `as_of`, is `422 validation_failed`, checked after `as_of`."
- Check: S4C009, S4C010
- Status: PENDING

### S4-028
> "With `known`, the response shows day `as_of` as the service knew it at the end of day `known`: as if the only requests made were those it accepted before it first accepted a request with a `day` greater than `known`."
- Check: S4C009, S4C010
- Status: PENDING

### S4-029
> "After such an import, ... `known` must also be at least that day; earlier is `422 validation_failed`."
- Check: S4C016
- Status: PENDING

## 6. Accepted risk

### S4-030
> "POST /acceptances       team (own deployments), ops"
> "{\"deployment_id\": \"d1\", \"advisory_id\": \"A1\", \"until\": 40, \"day\": 12}"
> "→ 201 {\"acceptance\": {\"deployment_id\": \"d1\", \"advisory_id\": \"A1\", \"from\": 12, \"until\": 40}}"
- Check: S4C011
- Status: PENDING

### S4-031
> "`until` is a day, at least `day`."
- Check: S4C011
- Status: PENDING

### S4-032
> "An unknown deployment, or another team's to a team, is `404 not_found`."
- Check: S4C012
- Status: PENDING

### S4-033
> "An advisory to which the deployment has no open exposure, including an unknown one, is `409 not_exposed`."
- Check: S4C012
- Status: PENDING

### S4-034
> "An acceptance is idempotent as in §12."
- Check: S4C011
- Status: PENDING

### S4-035
> "An exposure is **accepted** on a day when an acceptance of its deployment and advisory has `from` at most that day and `until` at least that day."
- Check: S4C013
- Status: PENDING

### S4-036
> "Every exposure record carries `accepted_until`: the highest `until` among the acceptances covering the day read, or `null`."
- Check: S4C013
- Status: PENDING

### S4-037
> "On a day it is accepted, an exposure is not `overdue` and its weight (§11) is 0."
- Check: S4C013
- Status: PENDING

### S4-038
> "Rule 4 does not count an exposure accepted on the plan's day."
- Check: S4C013
- Status: PENDING

### S4-039
> (Continued §11 weight and §9 `fix_by` bands apply with the accepted-risk change on the day read.)
- Check: S4C013
- Status: PENDING

## 7. Upgrades that fail

### S4-040
> "A team may fail to carry out an upgrade of a plan."
- Check: S4C014
- Status: PENDING

### S4-041
> "The deployment then runs what it ran before, and the scanner reports a change only when there is one (§8)."
- Check: S4C014
- Status: PENDING

## 8. Upgrades — importing a stage-3 export

### S4-042
> "`POST /_test/import` also accepts a document exported by the stage-3 service."
- Check: S4C015
- Status: PENDING

### S4-043
> "Its advisories were never amended or withdrawn, there are no acceptances, and the quarter continues from where the export left it."
- Check: S4C015
- Status: PENDING

### S4-044
> "A response completed before the export is repeated exactly as it was."
- Check: S4C015
- Status: PENDING

### S4-045
> "After such an import, a scan dated before the highest `day` the document records is `409 stale_time`."
- Check: S4C015, S4C016
- Status: PENDING

### S4-046
> "After such an import, `known` must also be at least that day; earlier is `422 validation_failed`."
- Check: S4C016
- Status: PENDING

## 9. A starting policy

### S4-047
> "The policy of stage 3 applies, with every open exposure accepted on the plan's day left off the list."
- Check: S4C013, S4S001
- Status: PENDING

## 10. Delivery, measurement and verification requirements

### S4-048
> "The requirements of stages 1 to 3 continue to apply, with the changes below."
- Check: all continued S2C*/S3C* in `stage4_checks.py`
- Status: PENDING

### S4-049
> "Each stage folder must contain its source files, `Dockerfile`, and `RUN.md`."
- Check: S2C001, S2C021 (continued)
- Status: PENDING

### S4-050
> "Use English for every room message, handoff, verdict, final report, and submission artifact, even when the operator writes in another language. Use English for user-facing interface text."
- Check: S4C017 (continued S2C030–S2C036)
- Status: PENDING

### S4-051
> "Per-request timeout | 1 s (10 s for `POST /_test/reset` and `POST /_test/import`)" (stage-1.md:52, continued)
- Check: S4C018, S4S001 endpoint attribution; half-limits 0.5 s and 5 s
- Status: PENDING

### S4-052
> "Data volume | up to 20 teams, 300 deployments, 100 packages, 3,000 releases, 600 advisories, 30 packages per deployment and 180 days" (stage-1.md:51, continued)
- Check: S4C018, S4S001 full-size generator
- Status: PENDING

### S4-053
> "State survives a restart of the container, including one that gives the process no chance to shut down" (stage-1.md:56, continued)
- Check: S4C015 (idempotent responses after import), S3C012 (continued SIGKILL watcher)
- Status: PENDING

### S4-054
> "How well a quarter went is its loss (§11). A service that plans better than this policy ends the same quarter with a lower one." (stage-1.md:313, continued with the Stage 4 starting policy)
- Check: S4S001 paired comparison on validation, then the single post-freeze held-out set
- Status: PENDING

### S4-055
> Observed harness fact: `PUBLISHED_STAGES=("1","2","3","4")`; `probe_stage()` computes `"5"` for a stage-4 folder but returns `None`, so no overshoot probe runs and `overshoot` stays `null` (see `notes/stage-4-contract.md`).
- Check: S3C015 (continued Stage 3 overshoot probe; N/A on a Stage 4 build — exclude with `--skip-overshoot`), S4C017
- Status: N/A

## Measurement verdict rules (carried from earlier stages)

`S4S001` reports, for paired validation cases, the mean difference from the Stage 4 starting
policy, its standard error and the by-kind split, the largest single loss, the mean with the best
case left out, the slowest response with endpoint attribution (including timed-out calls), and
regressions. A candidate is better only when the mean is better by more than two standard errors
and the result stays better with the best case left out. Validation and held-out splits are kept
unspent during prep: validation is for the Builder baseline, held-out is run once after the code
is frozen. A normal endpoint over half the 1 s limit at full volume, or a reset/import over half
the 10 s limit, is BLOCKED quoting S4-051; an unspecified edge case is a NOTE.
