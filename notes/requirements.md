# Stage 1 requirement registry (Exposure)

Stage 2 continues from this registry: the Stage 2 additions and the Stage 1 requirements the
Stage 2 text changes are numbered in the clearly linked `notes/requirements-stage2.md`
(S2-001 onward). Stage 1 requirements R001–R102 remain authoritative where Stage 2 does not
change them.

Prepared by Verifier before any `stage-1/` implementation code existed.

Source of every quoted line: `C:\df\spec\stage-1.md` (the full Stage 1 specification supplied with
this job), plus the job's delivery/language instructions where noted. This registry is the
authoritative list of what a Stage 1 verdict must verify. Checks are black box: they decide only
from HTTP responses, grader build/startup behaviour and file presence — never from reading the
implementation's source.

Status meanings:

- `PENDING` — check is written and committed; no candidate revision has been verified yet.
- `PASS` — verified on the named full revision.
- `BLOCKED` — verified and found to break the quoted requirement.
- `N/A` — recorded for completeness; Stage 1 has no surface for it (see note).

Check ids `C*` are in `notes/checks/stage1_checks.py`. Scorer id `S001` is
`notes/checks/stage1_loss.py`. Running `python notes/checks/stage1_checks.py --list` prints the
concrete check names; every `C*` below is one of those names (or a named variant within it).

---

## 1. Scope (§1)

### R001
> "Only the HTTP API is required."
- Check: C001 health, C021 delivery files
- Status: PENDING

### R002
> "What a deployment runs is what its latest scan reported. Nothing else changes it."
- Check: C011 scan replaces state, C014 plan does not change what runs
- Status: PENDING

### R003
> "A deployment is exposed to an advisory exactly while it runs the advisory's package at a version inside one of the advisory's ranges."
- Check: C006 ranges and version compare, C013 open/close exposure
- Status: PENDING

### R004
> "A plan upgrades only deployments whose windows include the plan's day, only packages the deployment runs, and only to a released version newer than the one it runs. It makes at most `slots` upgrades and at most one per deployment and package."
- Check: C014 plan legality
- Status: PENDING

### R005
> "A plan makes fewer than `slots` upgrades only when no further upgrade allowed by 3 would close an open exposure."
- Check: C014 plan completeness, S001 rule validation
- Status: PENDING

### R006
> "An exposure's fix-by day is set when the exposure opens and never changes."
- Check: C012 change does not move fix-by, C013 fix-by stability
- Status: PENDING

### R007
> "Days are integers and all arithmetic is exact."
- Check: C008 day arithmetic, C015 weight arithmetic
- Status: PENDING

## 2. Delivery and deployment (§2)

### R008
> "Deliver an HTTP service, a `Dockerfile` and a `RUN.md` with a command that builds and starts the service without manual setup."
- Check: C021 delivery files, harness `--repo --stage 1` build
- Status: PENDING

### R009
> "The submitted `Dockerfile` is built, the resulting image is started with `-e PORT=<port>` and a port mapping, and only its HTTP behaviour is exercised."
- Check: C021, C001; grader contract in `notes/stage-1-contract.md`
- Status: PENDING

### R010
> "Runtime networking has no outbound access."
- Check: C021 (contract); isolated-mode harness run
- Status: PENDING

### R011
> "CPU | 2 vCPU" and "Memory | 3 GiB"
- Check: C019 concurrency, C020 volume; grader `docker run --cpus 2 --memory 3g`
- Status: PENDING

### R012
> "Start to first healthy response | 60 s"
- Check: C001 health
- Status: PENDING

### R013
> "Concurrent requests | up to 50 in flight"
- Check: C019 50 concurrent requests
- Status: PENDING

### R014
> "Data volume | up to 20 teams, 300 deployments, 100 packages, 3,000 releases, 600 advisories, 30 packages per deployment and 180 days"
- Check: C020 volume probe, S001 full-size generator
- Status: PENDING

### R015
> "Per-request timeout | 1 s (10 s for `POST /_test/reset` and `POST /_test/import`)"
- Check: C019, C020 timing; S001 records slowest request
- Status: PENDING

### R016
> "Disk | kept across a restart of the container"
- Check: C018 restart persistence
- Status: PENDING

### R017
> "State survives a restart of the container, including one that gives the process no chance to shut down: every response the service has sent stays true after it."
- Check: C018 kill-and-restart persistence
- Status: PENDING

## 3. Days and versions (§3)

### R018
> "Every request that changes state carries `day`, an integer 0 or more. The service takes the day from the request and never from its own clock."
- Check: C008 day taken from request
- Status: PENDING

### R019
> "A request whose `day` is lower than the highest `day` the service has accepted is refused with `409 stale_time`, changing nothing."
- Check: C008 stale refusal, C016 retry before stale
- Status: PENDING

### R020
> "The highest accepted `day` rises only with a `200` or `201` response."
- Check: C008 highest-day tracking
- Status: PENDING

### R021
> "A day `d` is in a deployment's windows when `d mod 7` is one of its `windows`."
- Check: C014 window membership (day 7, 8, 14 mid-period)
- Status: PENDING

### R022
> "A version is `MAJOR.MINOR.PATCH`: three non-negative integers of at most 9 digits each, separated by dots, with no leading zero (`0` itself is allowed) and nothing else."
- Check: C005 version grammar
- Status: PENDING

### R023
> "Versions compare component by component, as numbers: `1.10.0` is newer than `1.9.0`."
- Check: C006 numeric ordering, C014 newest-closer choice
- Status: PENDING

### R024
> "Any other text where a version is expected is `422 validation_failed`."
- Check: C005 invalid-version table
- Status: PENDING

### R025
> "A version `v` is inside it when `introduced` is null or `v` is at least `introduced`, and `fixed` is null or `v` is older than `fixed`."
- Check: C006 range containment with null bounds
- Status: PENDING

### R026
> "When both are versions, `introduced` is older than `fixed`."
- Check: C006 invalid range bounds
- Status: PENDING

### R027
> "A package name matches `^[a-z0-9][a-z0-9-]{0,63}$`."
- Check: C007 package-name table
- Status: PENDING

### R028
> "Ids (`team_id`, `deployment_id`, `advisory_id`) match `^[A-Za-z0-9_.:-]{1,64}$`."
- Check: C007 id table
- Status: PENDING

### R029
> "Wherever names or ids give an order, they compare as strings, character by character."
- Check: C011 package ordering, C013 deployment/advisory ordering
- Status: PENDING

## 4. Runtime contract (§4)

### R030
> "`GET /health` returns `200` once the service is ready."
- Check: C001 (the harness additionally requires body `{"status": "ok"}`; see contract note)
- Status: PENDING

### R031
> "Errors are `{\"error\": {\"code\": \"<code>\", \"message\": \"<text>\"}}` with the status given in this document."
- Check: C003, C004 error-envelope assertion
- Status: PENDING

### R032
> "A malformed body, a missing field, a wrong type or a value out of range is `422 validation_failed`."
- Check: C003, C005, C007, C010, C014 validation tables
- Status: PENDING

### R033
> "A request body, or an object inside it, with a field that is not named for it is `422 validation_failed`."
- Check: C003 extra fields, C010 extra fields inside a range
- Status: PENDING

### R034
> "An unknown id in a path is `404 not_found`."
- Check: C004, C010 unknown path ids
- Status: PENDING

### R035
> "A request is checked in this order, and the first failure is the response: the token, what the caller may do, the ids in the path, the body, a repeated key (§12), `stale_time` (§3), then the state the request needs."
- Check: C016 precedence table, C004 auth-before-body
- Status: PENDING

### R036
> "`POST /_test/reset` replaces all state with the body below and returns `204`."
- Check: C002 reset
- Status: PENDING

### R037
> "An invalid body is `422 validation_failed` and changes nothing."
- Check: C003 invalid reset leaves state intact
- Status: PENDING

### R038
> "Ids and tokens are unique non-empty strings."
- Check: C003 duplicate/empty ids and tokens
- Status: PENDING

### R039
> "`criticality` is an integer from 1 to 5."
- Check: C003 criticality bounds
- Status: PENDING

### R040
> "`windows` is a non-empty list of distinct integers from 0 to 6."
- Check: C003 windows bounds
- Status: PENDING

### R041
> "Every deployment's `team_id` is a listed team."
- Check: C003 unknown team in reset
- Status: PENDING

### R042
> "After a reset the highest accepted `day` is 0 and there are no releases, advisories, scans or plans."
- Check: C002 post-reset emptiness
- Status: PENDING

## 5. Callers (§5)

### R043
> "Every endpoint except `/health` and the `/_test/` endpoints requires `Authorization: Bearer <token>`."
- Check: C004 auth matrix
- Status: PENDING

### R044
> "A missing or unknown token is `401 unauthenticated`."
- Check: C004 auth matrix
- Status: PENDING

### R045
> "A token that is known but not allowed to make the call is `403 forbidden`."
- Check: C004 caller capability matrix
- Status: PENDING

### R046
> Caller table: "feed | publish releases and advisories; flag an advisory exploited", "scanner | report scans", "team | read its own deployments and their exposures", "ops | ask for plans; change deployments; give new tokens; read every deployment, exposure and advisory, and the summary".
- Check: C004 caller capability matrix
- Status: PENDING

### R047
> "Another team's deployment is `404 not_found` to a team, not `403`."
- Check: C004 cross-team access
- Status: PENDING

### R048
> "Ops gives the feed, the scanner or a team a new token. The body names exactly one of `role`, `feed` or `scanner`, and `team_id`; anything else is `422 validation_failed`."
- Check: C016 new-token bodies
- Status: PENDING
- NOTE: the body-name phrase is ambiguous. The supplied grader sends `{"role":"feed"}` / `{"role":"scanner"}` or `{"team_id":...}` together with `token` and `day`. C016 checks that working interpretation and also accepts the literal `feed`/`scanner` key variants; ambiguity is not a BLOCKED by itself.

### R049
> "An unknown team is `404 not_found`."
- Check: C016 new token for an unknown team
- Status: PENDING

### R050
> "A token that any caller holds or has held is `409 token_taken`."
- Check: C016 token-taken (held and previously held)
- Status: PENDING

### R051
> "From then on the caller's old token is unknown and the new one acts as that caller."
- Check: C016 token rotation
- Status: PENDING

### R052
> "The answer does not repeat the token."
- Check: C016 response body of /tokens
- Status: PENDING

## 6. Releases (§6)

### R053
> "A package exists once it has a release."
- Check: C009 package creation via release
- Status: PENDING

### R054
> "Releasing a package and version that are already released is `409 already_released`."
- Check: C009 duplicate release
- Status: PENDING

## 7. Advisories (§7)

### R055
> "`ranges` holds 1 to 10 ranges. `severity` is an integer from 0 to 100 and `likelihood` an integer from 0 to 1,000 (per mille)."
- Check: C010 bounds table
- Status: PENDING

### R056
> "The package need not have a release yet."
- Check: C010 advisory before any release
- Status: PENDING

### R057
> "A known `advisory_id` is `409 already_exists`."
- Check: C010 duplicate advisory
- Status: PENDING

### R058
> `{"advisory": {"advisory_id": "A1", "package": "libz", "ranges": [...], "severity": 75, "likelihood": 120, "published_day": 3, "exploited_day": null}}`
- Check: C010 accepted response fields
- Status: PENDING

### R059
> "An advisory already flagged is `409 already_exploited`."
- Check: C010 repeated exploited flag
- Status: PENDING

### R060
> "`GET /advisories/{advisory_id}` (ops) returns `{\"advisory\": {...}}`."
- Check: C010 advisory read
- Status: PENDING

## 8. Deployments and scans (§8)

### R061
> "The list replaces everything the deployment runs; an empty list means it runs nothing."
- Check: C011 replacement and empty scan
- Status: PENDING

### R062
> "A package listed twice is `422 validation_failed`."
- Check: C011 duplicate package
- Status: PENDING

### R063
> "A package and version that have not been released is `409 unknown_release`."
- Check: C011 unknown release
- Status: PENDING

### R064
> "`packages` is in package order. `last_scan_day` is `null` before the first scan."
- Check: C011 deployment record
- Status: PENDING

### R065
> "A change carries `day` and at least one of `criticality` and `windows`, each as in §4."
- Check: C012 change validation
- Status: PENDING

### R066
> "From the change's `day` on, the deployment has the new values: its record, its weights (§11) and the plans asked for after the change (§10) use them."
- Check: C012 effective-from-day, C015 weight after change
- Status: PENDING

### R067
> "A change does not move the fix-by day of an exposure already open."
- Check: C012 fix-by stability across change
- Status: PENDING

### R068
> "The scanner reports a deployment on the first day it sees a change in what it runs."
- Check: C011 scan after carried upgrade / own deploy
- Status: PENDING

### R069
> "What runs changes when a team carries out an upgrade from a plan, and when a team deploys on its own."
- Check: C014 carried upgrade, C011 own deploy
- Status: PENDING

## 9. Exposures (§9)

### R070
> "An exposure is one deployment exposed to one advisory (§1, rule 2)."
- Check: C013 exposure identity
- Status: PENDING

### R071
> "It opens on the day rule 2 starts to hold, through a scan or through the advisory's publication, and closes on the day it stops holding. An exposure that closes and later holds again is a new exposure."
- Check: C013 open via scan, open via publication, close, reopen with new opened_day
- Status: PENDING

### R072
> "`version` is the version the deployment runs."
- Check: C013 exposure fields
- Status: PENDING

### R073
> "`fix_by = opened_day + 7` for `severity` 90 or more, `+ 30` for 70 to 89, `+ 90` for 40 to 69 and `+ 180` below 40."
- Check: C013 all four severity bands
- Status: PENDING

### R074
> "`exploited` is true once the advisory has an `exploited_day`."
- Check: C013 exploited flag
- Status: PENDING

### R075
> "`overdue` is true when the highest accepted `day` is greater than `fix_by`."
- Check: C013 overdue boundary
- Status: PENDING

### R076
> "the open exposures in `deployment_id` order, then `advisory_id`."
- Check: C013 ordering
- Status: PENDING

### R077
> "A team sees only its own deployments' exposures; ops sees all."
- Check: C013 team/ops visibility
- Status: PENDING

### R078
> "Optional query parameters: `deployment_id` (only that deployment's), `limit` (1 to 500, default 100) and `after` (`<deployment_id>/<advisory_id>`: the list continues with the exposures that sort after it)."
- Check: C013 filter, limit, pagination
- Status: PENDING

### R079
> "A `deployment_id` that is unknown, or is another team's to a team, is `404 not_found`."
- Check: C013 filter error
- Status: PENDING

### R080
> "A `limit` outside its range or an `after` that is not two ids joined by `/` is `422 validation_failed`."
- Check: C013 bad query validation
- Status: PENDING

## 10. Plans (§10)

### R081
> "`slots` is an integer from 0 to 1,000."
- Check: C014 slots bounds
- Status: PENDING

### R082
> "There is one plan per day: asking for a plan for a day that already has one is `409 already_planned`."
- Check: C014 duplicate plan
- Status: PENDING

### R083
> "An upgrade closes an exposure when the advisory's ranges do not contain the upgrade's version."
- Check: C014 closer choice
- Status: PENDING

### R084
> "A plan changes nothing a deployment runs (§1, rule 1)."
- Check: C014 post-plan deployment record
- Status: PENDING

### R085
> "Each deployment's team carries out the plan's upgrades for it on the plan's day, and the scanner reports the result (§8)."
- Check: C014 carried upgrade then scan, S001 simulator
- Status: PENDING

## 11. Risk and the quarter's loss (§11)

### R086
> "weight = criticality × severity × (10 if the advisory's exploited_day ≤ d else 1) × (5 if d > fix_by else 1)"
- Check: C015 weight factors, S001 oracle
- Status: PENDING

### R087
> "with the criticality the deployment has on day `d` (§8)."
- Check: C015 after a change, S001 oracle
- Status: PENDING

### R088
> "`GET /summary` (ops) returns the fleet as of the highest accepted `day`."
- Check: C015 summary fields
- Status: PENDING

### R089
> "`exploited_open` counts open exposures whose `exploited` is true. `risk` is the sum of the weights of the open exposures on that day."
- Check: C015 counters and risk
- Status: PENDING

### R090
> "A quarter's loss is the sum, over its days, of the weights of the exposures that hold once that day's plan has been carried out."
- Check: S001 loss scorer on full-size generated quarters
- Status: PENDING

## 12. Retries (§12)

### R091
> "`POST /releases`, `POST /advisories`, `POST /advisories/{id}/exploited`, `POST /deployments/{id}/scans`, `POST /deployments/{id}/changes`, `POST /tokens` and `POST /plans` require an `Idempotency-Key` header of 1 to 200 characters; a missing or invalid one is `422 validation_failed`."
- Check: C016 idempotency-key requirement on every listed path
- Status: PENDING

### R092
> "Keys are scoped to the caller, not to its token: a caller keeps its keys when it gets a new token."
- Check: C016 key scope across token rotation
- Status: PENDING

### R093
> "Repeating a request with the same key and the same body returns the first response again, status and body, and changes nothing: no second release, advisory, scan, change or plan. That includes a first response that was a refusal."
- Check: C016 replay of success and refusal
- Status: PENDING

### R094
> "The same key with a different body or on a different path is `409 idempotency_key_reuse`."
- Check: C016 key reuse
- Status: PENDING

### R095
> "A repeat is recognised before the `stale_time` check, so a retry of an earlier request still returns its response."
- Check: C016 retry at a later highest day
- Status: PENDING

### R096
> "A repeat is recognised after a restart of the container (§2)."
- Check: C018 retry after kill-and-restart
- Status: PENDING

## 13. State transfer (§13)

### R097
> "`GET /_test/export` returns a JSON document from which `POST /_test/import` restores the service: the teams, deployments and tokens of the reset, every release, advisory, scan, change, new token, exposure and plan, the highest accepted `day`, and the completed responses of §12."
- Check: C017 export/import round trip
- Status: PENDING

### R098
> "A successful import returns `204`. After an import, the service behaves as the exporting one would."
- Check: C017 import status and behaviour equivalence
- Status: PENDING

### R099
> "An import of a document the service did not produce is `422 validation_failed` and changes nothing."
- Check: C017 foreign document
- Status: PENDING

## 14. A starting policy (§14)

### R100
> "The following policy satisfies this document. It is a starting point, not a requirement."
- Check: S001 (recorded as the reference policy, not as a pass/fail requirement)
- Status: N/A

### R101
> "A service that plans better than this policy ends the same quarter with a lower one."
- Check: S001 paired loss comparison (validation and held-out splits)
- Status: PENDING

## Job-level instructions

### R102
> "Use English for every room message, handoff, verdict, final report, and submission artifact, even when the operator writes in another language. Use English for user-facing interface text."
- Check: C021 note; Stage 1 has no browser UI and error `message` text is unspecified by §4 — no UI check applies.
- Status: N/A
