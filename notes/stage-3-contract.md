# Stage 3 grader contract and measurement approach

Recorded by Verifier from the provided harness before any `stage-3/` implementation existed. This
is the contract the handoff gives to Builder; it is observed from the harness source, not guessed
from the shipped smoke checks. Stage 1 and Stage 2 contracts (`notes/stage-1-contract.md`,
`notes/stage-2-contract.md`) continue to apply where Stage 3 does not change them.

## Sources inspected

In WSL `Ubuntu-24.04`, under `~/darkfactory/starfield`:
`harness/{cli,plugin,report,docker_driver}.py`,
`challenges/exposure/test/{conftest,fixtures,held,world_1,world_2,world_3,world_4}.py`,
`challenges/exposure/test/stage_3/test_sample.py` and
`challenges/exposure/test/stage_4/test_sample.py` (the overshoot surface).

The job's checker command (fresh `RUN_ID` per run):

```sh
wsl -d Ubuntu-24.04 -e bash -lc 'cd ~/darkfactory/starfield && .venv/bin/python -m harness run --track exposure --repo /mnt/c/df/dark-factory --stage 3 --mode isolated --out /mnt/c/df/work/checks/s3-RUN_ID'
```

## How the grader builds, starts and probes

1. **Build context.** With `--stage 3`, `harness/cli.py` selects `<repo>/stage-3/`: `service_dir()`
   picks the folder itself when it has a `Dockerfile`, otherwise `stage-3/service/`. Both
   `Dockerfile` and `RUN.md` must be present (`docker build -f <context>/Dockerfile <context>`,
   1,800 s, network during build only).
2. **Suites run.** `args.stages = [s for s in published if s <= args.stage]`, so suites 1, 2 and 3
   all run against the **stage-3** service with `implementation_stage=3`. Only `test_sample.py`
   ships for stage 3; the graded checks and held quarters are withheld. A checked run is partial
   evidence only.
3. **Previous stage.** For stage N ≥ 2 the harness builds and starts `<repo>/stage-N-1/` as an
   upgrade source on the same internal network and passes `--previous-base-url`. For `--stage 3`
   that source is `stage-2/` (locked, unchanged). The `upgraded`/`previous` fixtures export its
   state and import it into the stage-3 service (Stage 3 "Upgrades"). Stage 1 behaviour is still
   exercised by the cumulative stage-1 suite against the stage-3 service, not by a second
   previous container.
4. **Start (isolated mode).** `docker run -d --cpus 2 --memory 3g -e PORT=8080` on an internal
   network, no published port; the runner reaches the service by container name. No outbound
   network at run time. Service must listen on `0.0.0.0:${PORT}` and keep dependencies in the
   image.
5. **Health probe.** `GET /health` must return 200 with JSON `status == "ok"` within 60 s, also
   after a restart.
6. **Stage 3 surfaces exercised.** Releases with `requires` (same ecosystem, other package, up
   to 10, valid range, `[]` when absent); `via` on every exposure (top-level closure, package
   order, dedup, empty for a cycle); rule 3's requirement sentence and rule 4's coordinated
   minimal sets (the sample's three-slot bundle decision); `as_of` on `GET /exposures`,
   `GET /summary` and `GET /deployments/{id}`; stage-2 export/import with the `as_of` day floor.
   `world_3.past()` is the exact oracle comparison: it pages `/exposures?as_of=day` with limit and
   `after`, compares summary day/counts/risk with weights on that day, and compares each
   deployment's criticality, windows, packages and `last_scan_day` at that day.
7. **Pass criteria.** A suite's pass rate is a weighted mean over its check files. A folder claims
   its stage when its cumulative suites each reach at least 50% (`PASS_BAR`). The **Stage 4
   overshoot probe** runs stage 4's suite against the stage-3 service; if every stage-4 check
   passes, stage-3/ claims nothing. Stage 4's new surfaces are amendments
   (`POST /advisories/{id}/amendments`), withdrawals (`POST /advisories/{id}/withdrawal`), late
   scans (a scan dated earlier than the highest accepted day), acceptances
   (`POST /acceptances`, `accepted_until`, zero risk), exploited `since`, and `known` on reads.
   **Builder must not implement Stage 4 features in stage-3/.**
8. **Restart.** `exposure` is in the harness `KILLED` set: a control-dir `restart-<id>.request`
   leads to `docker restart --signal KILL`, with no shutdown chance. All state (requires, `via`,
   as-of history, completed idempotency responses) must survive from the service's own disk.
9. **Timeouts and limits.** 1 s per request, 10 s for reset/import, 60 s to first healthy
   response, per-suite 3,600 s. Resources: 2 vCPU / 3 GiB, up to 50 in flight, up to 20 teams /
   300 deployments / 100 packages / 3,000 releases / 600 advisories / 30 packages per deployment
   / 180 days. Every Stage 1 and Stage 2 limit continues to apply.
10. **Report acceptance.** `report.json` needs `state: completed`, schema 2, a 32-hex `run_id`,
    complete check counts, and a revision resolving to the exact full SHA under verdict. A
    running/interrupted/error report is NOT RUN.

## Known specification ambiguity (NOTE, not a BLOCKED)

As in Stages 1 and 2, `POST /tokens` says the body "names exactly one of `role`, `feed` or
`scanner`, and `team_id`"; checks accept the grader's working reading and literal variants. A
strict literal reading alone is never the sole BLOCKED. A requirement range with both bounds
null (`{"introduced": null, "fixed": null}`) is treated as holding for any running version of
the required package, as in "Ranges are as in §3".

## Measurement approach for quarter loss (Stage 3)

Tool: `notes/checks/stage3_loss.py` (self-contained apart from reusing `stage1_loss.py` and
`stage2_loss.py` helpers; no grader imports and no implementation reads).

- **Generator.** `make_quarter(seed, size, kind)` extends the Stage 2 generator: releases carry
  `requires` (same ecosystem, other package, 0–3 deterministic dependencies, spec-valid ranges),
  deployments install the closure of what they run, and `requires-shared`/`requires-staggered`
  add a mid-period bundle wave with a coordinated fix. `size=full` keeps exactly 300 deployments,
  20 teams, 100 packages, 3,000 releases, 600 advisories and 180 days (bundle waves swap late
  rows rather than adding above the stated volume). 17 named kinds cover the Stage 1/2 families,
  yanks/freezes, ecosystem orders and the three requirement profiles. Events land on arbitrary
  mid-period days.
- **Oracle.** Adds `needs`, `tops`/`via`, requirement-closure validation after a deployment's
  upgrades are carried together, Stage 3 rule 4's coordinated closing sets, and `as_of`
  snapshots of exposures and deployments. `play()` audits `/summary`, `/exposures` (including the
  ecosystem filter) and the past at the first day, every seventh day and the day before the last.
- **Paired comparison.** `compare()` reports mean difference, standard error, by-kind split,
  largest single loss, mean with the best case left out, slowest response and regressions. A
  candidate is better only when the mean exceeds two standard errors and remains better without
  its best case; widen the sample when unclear.
- **Splits.** `tune`, `validation` (separate from tuning inputs) and `heldout` (run once after the
  code is frozen, aggregate only). Seeds derive from split name and index, so every compared
  revision sees identical cases.
- **Tractability bounds (recorded, not hidden).** At the full stated volume the starting policy
  and validator bound the re-walk to six rounds, at most two single additions and a 40-entry
  ranked window per round, and bound coordinated search to 12 nodes, 3 targets and 4 newer
  versions per package. Both use the same bounds, so their judgments stay consistent; the
  black-box checks (S3C004–S3C006) verify the exact rules on small deterministic cases.
- **Self-test result (prep commit).** PASS: generation at full volume for all 17 kinds;
  full simulation for `mixed`, `requires` and `yanks-freezes` with 3,660 requirement edges,
  non-empty `via`, non-empty `as_of` snapshots, every starting-policy plan valid. Representative
  full-size counts: 300 deployments, 20 teams, 100 packages, 3,000 releases, 600 advisories,
  180 days, 68 yanks, 47 freezes. `stage3_checks.py --list` enumerates 43 checks.

## Raw output

All raw output, quarters, plays, comparisons and screenshots go under `C:\df\work`
(`/mnt/c/df/work` in WSL), never inside the result repository.
