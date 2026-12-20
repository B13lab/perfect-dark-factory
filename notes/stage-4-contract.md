# Stage 4 grader contract and measurement approach

Recorded by Verifier from the provided harness before any `stage-4/` implementation existed. This
is the contract the handoff gives to Builder; it is observed from harness source, not guessed
from the shipped smoke checks. Stage 1, 2 and 3 contracts (`notes/stage-1-contract.md`,
`notes/stage-2-contract.md`, `notes/stage-3-contract.md`) continue to apply where Stage 4 does
not change them. **Stage 4 is the final stage.**

## Sources inspected

In WSL `Ubuntu-24.04`, under `~/darkfactory/starfield`:
`harness/{cli,plugin,report,docker_driver}.py`,
`challenges/exposure/test/{conftest,fixtures,held,world_1,world_2,world_3,world_4}.py`,
`challenges/exposure/test/stage_4/test_sample.py` (and earlier stage suites for the cumulative
run). `C:\df\spec\stage-4.md` is the stage specification.

The job's checker command (fresh `RUN_ID` per run):

```sh
wsl -d Ubuntu-24.04 -e bash -lc 'cd ~/darkfactory/starfield && .venv/bin/python -m harness run --track exposure --repo /mnt/c/df/dark-factory --stage 4 --mode isolated --out /mnt/c/df/work/checks/s4-RUN_ID'
```

## How the grader builds, starts and probes

1. **Build context.** With `--repo … --stage 4` the harness selects `<repo>/stage-4/`
   (`cli.py:391-395, 417-425`): `service_dir()` uses the folder itself when it contains a
   `Dockerfile`, otherwise `<folder>/service`. Both `Dockerfile` and `RUN.md` must be present.
   Build is `docker build -t <tag> -f <context>/Dockerfile <context>` with a 1,800 s timeout
   and network available during build only (`docker_driver.py:77-94`); network-failure lines
   trigger retries at 30 s and 120 s. `--repo` cannot be combined with `--stages`,
   `--previous-build` or `--previous-base-url` (`cli.py:370-381`). `stage-4/` is copied from
   locked `stage-3/` and extended; the three locked folders stay byte-identical.
2. **Suites run.** `args.stages = [s for s in published if s <= args.stage]`, so suites 1, 2, 3
   and 4 all run against the **stage-4** service with `implementation_stage=4`. Only
   `test_sample.py` ships for stage 4; graded checks and held quarters are withheld. A checked
   run is partial evidence only.
3. **Previous stage.** For stage N ≥ 2 the harness builds and starts `<repo>/stage-N-1/` as an
   upgrade source on the same internal network and passes `--previous-base-url`
   (`cli.py:504-545`). For `--stage 4` that source is `stage-3/` (locked at `8219703`). Isolated
   mode rejects an externally supplied `--previous-base-url` (`cli.py:437-439`). The `previous`
   and `upgraded` fixtures exist (`conftest.py:104-129`; `upgraded` exports the previous service
   with `GET /_test/export`, imports it with `POST /_test/import` (10 s), then continues the
   world); **no shipped stage-4 smoke test calls them** — the withheld graded checks may. Stage 4
   requires the service to accept a stage-3 export, continue the quarter, repeat completed
   responses, and enforce the scan `stale_time` and `known` floors after import.
4. **Start (isolated mode).** `docker run -d --cpus 2 --memory 3g -e PORT=8080` on an internal
   network, no published port; the runner reaches the service by container name. No outbound
   network at run time. The service must listen on `0.0.0.0:${PORT}` and keep dependencies in the
   image.
5. **Health probe.** `GET /health` must return 200 with JSON `status == "ok"` within 60 s, also
   after a restart.
6. **Stage 4 surfaces exercised by the shipped smoke checks** (`stage_4/test_sample.py`):
   an amendment returns 200 with `advisory.amended_day == 3` and `withdrawn_day is null`, and
   moves the exposure's `opened_day`; a withdrawal returns 200 with `withdrawn_day == 4`, empties
   `/exposures`, leaves `?as_of=3` at one row, and makes a later flag `409 withdrawn`; a late
   scan dated day 6 opens an exposure with `fix_by == 96`, `?as_of=6` shows it and `?as_of=5`
   does not, and a day-5 scan is `409 stale_time`; an acceptance returns 201 with
   `{from: 5, until: 20}`, sets `accepted_until == 20`, makes `summary.risk == 0` while
   `?as_of=4` still has `risk == 50`; an exploited flag with `since: 2` returns 200 with
   `exploited_day == 2`. A 28-day quarter uses `world_4.World` with 24 deployments, 3 teams,
   14 packages and 50 advisories. Failed upgrades and `known` are exercised by the simulator,
   not by the visible sample: `world_4.py` uses `FAILED_SHARE=0.1`, `LATE=14`,
   `LATE_SHARE=0.08`, `ACCEPTED_SHARE=0.15`, `LATE_FLAG_SHARE=0.35`, and snapshots `known` at
   days with `known % 7 == 3` and offsets `(0, 4, 9)`. The withheld graded checks cover the full
   specification; passing the sample alone is not a pass.
7. **Pass criteria.** A suite passes only when pytest exits 0 **and** `complete_counts()` holds:
   `collected > 0`, `passed == collected`, and zero failed/errors/skipped/deselected/xfailed
   (`report.py:116-127`). A folder claims its stage when every cumulative suite 1..N reaches at
   least 50% (`PASS_BAR=0.5`, `report.py:33-51`); `claimed_stage` is set in `finally` only when
   the claim holds and there is no overshoot (`cli.py:596-599`). `probe_stage()` computes `"5"`
   for a stage-4 folder but returns `None` because Stage 5 is not an available stage — **no
   overshoot probe runs at Stage 4**, and `overshoot` stays `null`. Suites have a 3,600 s timeout;
   a timeout is `error`, never `pass`.
8. **Restart.** `exposure` is in the harness `KILLED` set: a control-dir `restart-<id>.request`
   leads to `docker restart --signal KILL`, with no shutdown chance. All state (amendments,
   withdrawals, late scans, acceptances, completed idempotency responses, the stage-3 import) must
   survive from the service's own disk.
9. **Timeouts and limits.** 1 s per request, 10 s for reset/import, 60 s to first healthy
   response, per-suite 3,600 s. Resources: 2 vCPU / 3 GiB, up to 50 in flight, up to 20 teams /
   300 deployments / 100 packages / 3,000 releases / 600 advisories / 30 packages per deployment /
   180 days. Every Stage 1, 2 and 3 limit continues to apply.
10. **Report acceptance.** `report.json` (`report.py:88-105`, `cli.py:449-457, 586-594`) carries
    `revision`, `track`, ordered `stages` with statuses in `pass/fail/skip/error`,
    `highest_contiguous`, `started_at`/`finished_at`, and metadata `schema_version: 2`, a 32-hex
    `run_id`, `mode`, `provenance`, `state`, `implementation_stage`, `checks`, `probe`,
    `overshoot`, `claimed_stage` and `upgrade_sources`. `state` becomes `completed` only after all
    suites and any probe succeed; it is `interrupted`/`error` otherwise. Validation requires a
    valid `run_id`, timezone-aware timestamps with `end >= start`, consistent
    `highest_contiguous`, and (when no `pytest_args` were used) full counts and the shipped suite
    digest for every `pass` stage. Accept only `state: completed`, schema 2, for the exact full SHA
    and stage under verdict; a running/interrupted/error report is NOT RUN.

## Builder obligations (what must be satisfied)

- Amendments and withdrawals use the feed role and `Idempotency-Key`; a withdrawn advisory
  exposes nothing and refuses amend/withdraw/flag with `409 withdrawn`; the advisory record
  always shows `amended_day` and `withdrawn_day`.
- Exploited `since` is validated 0..flag day and against `published_day`; `exploited_day` becomes
  `since`.
- Exposures are computed by moment (day, then acceptance order), with last scan up to the moment,
  the last amendment up to the moment, and severity on the day read for `fix_by`.
- A scan may be up to 14 days late; lower is `409 stale_time`; a late scan changes runs only until
  the later scan; `last_scan_day` stays the highest scan day.
- `known` requires `as_of`, is validated after `as_of`, and reconstructs day `as_of` as known at
  the end of day `known`.
- Acceptances are scoped per deployment/advisory with `from`/`until`, produce `accepted_until`,
  zero weight and no overdue on accepted days, and are ignored by rule 4 on the plan day.
- A team may fail a plan upgrade; the deployment keeps its previous version and the scanner
  reports a change only when there is one.
- A stage-3 export imports cleanly, continues the quarter, repeats prior responses, and enforces
  the import scan and `known` floors.
- No Stage 5 concept is present. Do not implement anything beyond Stage 4.

## Measurement approach for quarter loss (Stage 4)

Tool: `notes/checks/stage4_loss.py` — reuses `stage1_loss.py`, `stage2_loss.py` and
`stage3_loss.py` helpers; no grader imports and no implementation reads.

- **Generator.** `make_quarter(seed, size, kind)` starts from the Stage 3 generator and injects
  Stage 4 events (amendments, withdrawals, late exploited `since`, late scans, acceptances,
  failed upgrades, stage-3-export markers) at mid-period days, inside the stated volume. Full
  size is 300 deployments, 20 teams, 100 packages, 3,000 releases, 600 advisories and 180 days.
- **Oracle.** Models exposures by moment, the new amendment/withdrawal/exploit/late-scan state,
  acceptances and `accepted_until`, failed upgrades, the import floors, and the Stage 4 starting
  policy (Stage 3 policy with accepted-on-plan-day exposures left off the list).
- **Paired comparison.** Mean difference, standard error, by-kind split, largest single loss,
  mean with the best case left out, slowest response with endpoint attribution including
  timed-out calls, and regressions. Better only when the mean exceeds two standard errors and the
  result stays better without the best case.
- **Splits.** `tune`, `validation` (separate from tuning inputs) and `heldout` (once, after the
  code is frozen, aggregate only). Seeds derive from the split name and case index, so every
  compared revision sees identical cases. Prep runs no validation or held-out cases.
- **Latency rule.** No normal endpoint may exceed half the 1 s limit (0.5 s) at full volume and no
  reset/import may exceed half the 10 s limit (5 s); a breach is BLOCKED quoting
  `C:\df\spec\stage-1.md:52`.

## Raw output

All raw output, quarters, plays, comparisons and screenshots go under `C:\df\work`
(`/mnt/c/df/work` in WSL), never inside the result repository.
