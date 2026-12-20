# Stage 2 requirement registry (Exposure — ecosystems and the dashboard)

Prepared by Verifier before any `stage-2/` implementation existed. Source of every quoted line:
`C:\df\spec\stage-2.md` (the full Stage 2 specification supplied with this job), plus the job's
delivery/language instructions where noted. Section references such as §3 and §9 are to
`stage-1.md`, as the Stage 2 text states.

Stage 1 requirements continue to apply (`notes/requirements.md`, R001–R102). This registry numbers
only the Stage 2 additions and the Stage 1 requirements the Stage 2 text changes. Checks are black
box: they decide from HTTP responses, the grader build/startup behaviour, rendered browser output
and file presence — never from reading implementation source.

Status meanings: `PENDING` (check written and committed, no candidate verified), `PASS`, `BLOCKED`,
`N/A` (recorded for completeness; no surface or decided by the grader probe).

Check ids `S2C*` are in `notes/checks/stage2_checks.py`; `S2S001` is `notes/checks/stage2_loss.py`.
`python notes/checks/stage2_checks.py --list` prints the concrete check names. UI checks
`S2C030`–`S2C036` use the Playwright browser in `notes/checks/stage2_checks.py --ui`.

---

## 1. Ecosystems

### S2-001
> "Every package belongs to an **ecosystem**: `plain`, `wren`, `heron` or `crane`. A package is its ecosystem and its name together: `libz` in `wren` and `libz` in `crane` are two packages, each with its own releases and advisories. A deployment may run both."
- Check: S2C002
- Status: PENDING

### S2-002
> "A release, an advisory and each entry of a scan's `packages` may carry `"ecosystem"`. Without it, the package is in `plain`. Any other value is `422 validation_failed`."
- Check: S2C002, S2C003
- Status: PENDING

### S2-003
> "Wherever §1-§14 speak of a package, they mean a package in its ecosystem."
- Check: S2C002, S2C009, S2C011
- Status: PENDING

### S2-004
> "Every record that names a package carries its ecosystem beside it" (release, advisory, deployment `packages`, exposure, plan upgrade).
- Check: S2C002, S2C011, S2C013, S2C016, S2C034
- Status: PENDING

### S2-005
> "A deployment's `packages` are in order of ecosystem name, then package name, each compared as a string (§3)."
- Check: S2C002
- Status: PENDING

### S2-006
> "`GET /exposures` takes one more optional query parameter, `ecosystem`: only the exposures of packages in that ecosystem. Any other value is `422 validation_failed`."
- Check: S2C010, S2C033
- Status: PENDING

## 2. Versions

### S2-007
> "Each ecosystem has its own version text and its own order, below. Where a version is expected (a release, a range, a scan), text that is not a version of the package's ecosystem, or is longer than 64 characters, is `422 validation_failed`. A range's bounds are in its advisory's ecosystem."
- Check: S2C004, S2C005, S2C006, S2C007, S2C009
- Status: PENDING

### S2-008
> "Two versions are **the same version** when neither is older than the other, even when they are written differently. Every rule that compares versions uses this order, and every rule about a released version means the same version, not the same text."
- Check: S2C005, S2C006, S2C007, S2C008, S2C013
- Status: PENDING

### S2-009
> "Records keep a version as the request that gave it wrote it: a release as released, ranges as published, a deployment's `packages` and an exposure's `version` as the latest scan wrote them, and an upgrade as the plan wrote it."
- Check: S2C008, S2C013
- Status: PENDING

### S2-010
> "Below, a **number** is a non-negative integer written in decimal with at most 9 digits and no leading zero (`0` itself is allowed). Strings compare character by character as in §3."
- Check: S2C004, S2C005, S2C006, S2C007
- Status: PENDING

### S2-011
> "plain — As §3: `MAJOR.MINOR.PATCH`, three numbers separated by dots, compared component by component." (changed: plain is now one of four ecosystems)
- Check: S2C004
- Status: PENDING

### S2-012
> "wren — `MAJOR.MINOR.PATCH`, optionally followed by `-` and a pre-release, optionally followed by `+` and build metadata … A pre-release identifier made only of digits is numeric and must be a number … Two `wren` versions compare by these rules, in order: 1. `MAJOR.MINOR.PATCH` … 2. A version without a pre-release is newer than one with a pre-release. 3. Two pre-releases compare identifier by identifier … a numeric identifier is newer than an alphanumeric one. A pre-release whose identifiers are all equal to the first identifiers of a longer one is older than it. 4. Build metadata is ignored."
- Check: S2C005
- Status: PENDING

### S2-013
> "heron — An optional epoch and `!`, then a release, then at most one suffix: `2.0`, `1.4.2`, `1!0.3`, `2.0rc1`, `2.0.post3`, `3.1.dev0` … The release is one to five numbers separated by dots … The suffix is one of `a`, `b` or `rc` followed by a number, or `.post` or `.dev` followed by a number … compare by: 1. epoch 2. release componentwise, shorter taken as followed by zeros 3. `.dev` < `a` < `b` < `rc` < no suffix < `.post` 4. same kind, by number."
- Check: S2C006
- Status: PENDING

### S2-014
> "crane — An optional epoch and `:`, then an upstream part, then optionally `-` and a revision: `1.2`, `1.2-3`, `2:0.9~rc1-1`, `1.10+dfsg.1` … The upstream part starts with a digit … one or more of `0-9`, `A-Z`, `a-z`, `.`, `+` and `~`. A run of digits in either is at most 9 digits long and may have leading zeros … Two parts compare by splitting each … into alternating runs … `~` is older than the end of a run, which is older than any letter; letters are older than `.`, which is older than `+`. Letters compare as strings."
- Check: S2C007
- Status: PENDING

## 3. Plans and slots

### S2-015
> "In a plan, the upgrades of one `wren`, `heron` or `crane` package to the same version take one slot together, on however many deployments. Each upgrade of a `plain` package takes a slot of its own."
- Check: S2C011, S2S001
- Status: PENDING

### S2-016
> "Rules 3 and 4 of §1 count slots, not upgrades" — "at most `slots` slots, with at most one upgrade per deployment and package" and "fewer than `slots` slots only when no further upgrade allowed by 3 would close an open exposure."
- Check: S2C011, S2C012, S2S001
- Status: PENDING

### S2-017
> "Upgrades of `heron libz` to `2.0` on `d1`, `d2` and `d3` take one slot; an upgrade of `heron libz` to `2.1` on `d4` takes a second, and one of `crane libz` to `2.0` a third."
- Check: S2C011
- Status: PENDING

## 4. Yanked releases

### S2-018
> "The feed yanks a release that should no longer be installed … `ecosystem` is optional, as for a release; `version` names a released version, and the answer names that release as it was released."
- Check: S2C013
- Status: PENDING

### S2-019
> "A version that has not been released is `409 unknown_release`; a release already yanked is `409 already_yanked`."
- Check: S2C013
- Status: PENDING

### S2-020
> "A yank takes an `Idempotency-Key` as in §12." (1–200 chars; replay returns the first response; same key with a different body/path is `409 idempotency_key_reuse`; recognised before `stale_time` and after a restart)
- Check: S2C014, S2C020
- Status: PENDING

### S2-021
> "From the yank on, no plan upgrades to the yanked release: rule 3 of §1 allows only released versions that are not yanked. A scan may still report a yanked release."
- Check: S2C015, S2S001
- Status: PENDING

## 5. Freezes

### S2-022
> "`POST /freezes` team (own deployments), ops … `{"deployment_id": "d1", "from": 12, "until": 15, "day": 10}` → `201 {"freeze": {...}}`"
- Check: S2C016
- Status: PENDING

### S2-023
> "`from` is a day, at least `day`; `until` is a day, at least `from`. An unknown deployment, or another team's to a team, is `404 not_found`. A freeze takes an `Idempotency-Key` as in §12."
- Check: S2C016, S2C020
- Status: PENDING

### S2-024
> "A deployment is frozen on every day from `from` to `until` of each of its freezes. On a day it is frozen, a plan has no upgrade of it, whatever its windows (rule 3 of §1)."
- Check: S2C017, S2S001
- Status: PENDING

## 6. State transfer

### S2-025
> "`POST /_test/import` also accepts a document exported by the stage-1 service. Every package in it is in `plain`, and the quarter continues from where the export left it."
- Check: S2C018
- Status: PENDING

### S2-026
> "A response completed before the export is repeated exactly as it was." (completed §12 responses survive the import and replay, including before a later `stale_time`)
- Check: S2C018
- Status: PENDING

## 7. Dashboard

### S2-027
> "`GET /dashboard` serves a page for the operations team and needs no token. It is served by the service itself and loads nothing from any other host. Server-side and client-side rendering are both permitted."
- Check: S2C030
- Status: PENDING

### S2-028
> `dashboard-token` — "Text input for the ops token"; `dashboard-open` — "Button. Reads the fleet with the token in `dashboard-token` and shows it"; `dashboard-refresh` — "Button. Reads the fleet again, keeping the token and the ecosystem filter".
- Check: S2C030, S2C032, S2C035
- Status: PENDING

### S2-029
> `dashboard-error` — "Visible, with a message, when the token is not the ops token. No part of the fleet is shown with it. Absent or hidden otherwise".
- Check: S2C031
- Status: PENDING

### S2-030
> `summary-day`, `summary-open-exposures`, `summary-overdue`, `summary-exploited-open`, `summary-risk` — "The five fields of `GET /summary`, each as a plain decimal integer".
- Check: S2C032
- Status: PENDING

### S2-031
> `exposures-ecosystem` — "`select` with five options, whose values are the empty string (every ecosystem) and the four ecosystems. Choosing one shows the matching exposures".
- Check: S2C033
- Status: PENDING

### S2-032
> `exposures` — "Container. Its children are the exposure rows: the first 50 exposures of `GET /exposures` in the chosen ecosystem, in that order".
- Check: S2C034
- Status: PENDING

### S2-033
> `exposure-{deployment_id}/{advisory_id}` — "One exposure's row"; `-package` — "The ecosystem and the package, as `heron libz`"; `-version` — "The exposure's `version`"; `-due` — "The exposure's `fix_by`, as a plain decimal integer"; `-state` — "`exploited` when the exposure is exploited, else `overdue` when it is overdue, else `open`".
- Check: S2C034
- Status: PENDING

### S2-034
> "Before `dashboard-open` succeeds, no `summary-*` or `exposure-*` element is visible."
- Check: S2C030
- Status: PENDING

### S2-035
> Interface inspection: open the dashboard at desktop and phone width, save screenshots, inspect rendered screenshots for visible and readable required elements, layout, contrast and every applicable interface state; check keyboard use.
- Check: S2C036
- Status: PENDING

### S2-036
> "Use English for every room message, handoff, verdict, final report, and submission artifact … Use English for user-facing interface text."
- Check: S2C030, S2C036, S2C001 (delivery note)
- Status: PENDING

## 8. Starting policy

### S2-037
> "The policy of §14 applies, with every package in its ecosystem, every version compared in that ecosystem's order, slots counted as in 'Plans', no deployment frozen on the plan's day and no yanked release."
- Check: S2S001
- Status: PENDING

### S2-038
> "The version an upgrade moves to is the oldest that closes the exposure and leaves the plan's upgrades taking at most `slots` slots; an exposure that no such version closes is passed over, and the walk goes on to the end of the list. The upgrade it adds names the release as it was released."
- Check: S2S001
- Status: PENDING

## 9. Continued Stage 1 requirements that change

### S2-039
> R003 (§1 rule 2): exposure while running the advisory's package at a version in one of its ranges — now the package *in its ecosystem*, compared in that ecosystem's order and kept by same-version, not same-text.
- Check: S2C002, S2C008, S2C009, S2S001
- Status: PENDING

### S2-040
> R004/R005 (§1 rules 3–4): plan legality and completeness now count slots, with one slot shared by upgrades of one non-`plain` package to the same version and one slot per `plain` upgrade.
- Check: S2C011, S2C012, S2S001
- Status: PENDING

### S2-041
> R022–R026 (§3): plain versions are one of four grammars; a version of the wrong ecosystem, or longer than 64 characters, is `422`; range bounds are in the advisory's ecosystem; "introduced older than fixed" uses that ecosystem's order.
- Check: S2C004, S2C005, S2C006, S2C007, S2C009
- Status: PENDING

### S2-042
> R029 (§3): wherever names or ids give an order, they compare as strings — deployment `packages` now order by ecosystem name, then package name.
- Check: S2C002
- Status: PENDING

### S2-043
> R063 (§8): a package and version that have not been released is `409 unknown_release`; for a non-`plain` package this is the (ecosystem, package, version) triple, compared by same-version.
- Check: S2C002, S2C013
- Status: PENDING

### S2-044
> R078 (§9): optional query parameters of `GET /exposures` now include `ecosystem`; the continued `deployment_id`, `limit` and `after` still apply.
- Check: S2C010
- Status: PENDING

### S2-045
> R091 (§12): `POST /yanks` and `POST /freezes` now also require an `Idempotency-Key` of 1–200 characters and follow the §12 replay/reuse/stale/restart rules.
- Check: S2C014, S2C016, S2C020
- Status: PENDING

### S2-046
> R097/R098 (§13): export/import round trip now also accepts a stage-1 document; all its packages are `plain` and the quarter continues from where the export left it.
- Check: S2C018
- Status: PENDING

### S2-047
> R100/R101 (§14): the starting policy of §14 is redefined by the Stage 2 "A starting policy" section; a service that plans better ends the same quarter with a lower loss.
- Check: S2S001
- Status: PENDING

### S2-048
> R102 (job): English for user-facing interface text — the dashboard's error message and any visible labels must be English.
- Check: S2C031, S2C036
- Status: PENDING

## 10. Delivery, grader and overshoot

### S2-049
> "Stage 2 goes in `stage-2/`, copied from locked `stage-1/` and extended. Keep every locked stage folder unchanged (`stage-1/` must not change). Each stage folder must contain its source files, `Dockerfile`, and `RUN.md`. Make all work commits in the result repository." (job instruction)
- Check: S2C001 (empty diff vs `stage-1-locked` is the grader's concern; recorded in the contract `notes/stage-2-contract.md`)
- Status: PENDING

### S2-050
> "stage-2/ must not implement Stage 3 features" (`requires` on releases, `via` on exposures, `as_of` on `/exposures`, `/summary` and `/deployments/{id}`). Enforced by the grader's Stage 3 overshoot probe: if every Stage 3 check passes, the folder claims nothing.
- Check: grader overshoot probe (contract `notes/stage-2-contract.md`); S2C021 records the probe result when a grader report is supplied
- Status: PENDING

### S2-051
> Grader contract: build context `stage-2/`; suites 1 and 2 (plus earlier) run; Stage 3 overshoot probe; dashboard probed by headless Chromium at the service origin with `data-testid` selectors; 1 s per request, 10 s reset/import, 60 s health, 2 vCPU/3 GiB, up to 50 in flight, 20 teams/300 deployments/100 packages/3,000 releases/600 advisories/30 packages per deployment/180 days; SIGKILL restart with disk persistence.
- Check: `notes/stage-2-contract.md`, S2C019, S2C020
- Status: PENDING

### S2-052
> "Keep raw output and measurement files under `C:\df\work` … outside the result repository." (job instruction)
- Check: S2C019, S2C036 (screenshots under `C:\df\work\ui`)
- Status: PENDING

### S2-053
> "Do not start Stage 2 implementation work" by Verifier; the builder starts only after Lead's handoff names these prepared checks and the starting revision.
- Check: N/A — workflow, recorded in `notes/state/verifier.md`
- Status: N/A
