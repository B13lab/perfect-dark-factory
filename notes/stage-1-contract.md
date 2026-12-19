# Stage 1 grader contract and measurement approach

Recorded by Verifier from the provided harness (the grader), before implementation. This is the
contract the handoff gives to Builder; it is not a guess from the sample checks.

## How the grader builds, starts and probes

Source inspected: `~/darkfactory/starfield/harness/{cli,docker_driver,plugin,http,control,report}.py`
and `~/darkfactory/starfield/challenges/exposure/test/{conftest,fixtures,world_1,test_sample}.py`
in WSL distro `Ubuntu-24.04`. The job's checker command is:

```sh
wsl -d Ubuntu-24.04 -e bash -lc 'cd ~/darkfactory/starfield && .venv/bin/python -m harness run --track exposure --repo /mnt/c/df/dark-factory --stage 1 --mode isolated --out /mnt/c/df/work/checks/sN-RUN_ID'
```

With `--repo ... --stage 1`, `cli.cmd_run` selects `<repo>/stage-1/` as the build context
(`service_dir()` uses `stage-1/` directly when it contains a `Dockerfile`, otherwise
`stage-1/service/`), and runs suite 1 plus every earlier suite (only 1 here).

1. **Build.** `docker build -t <tag> -f <context>/Dockerfile <context>` with outbound network
   available and a 1,800 s timeout; network-type build failures are retried at 30 s and 120 s.
   No Dockerfile at the context root means the stage cannot be scored.
2. **Start (grading mode `isolated`).** `docker run -d --name df-svc-<hex> --cpus 2 --memory 3g
   -e PORT=8080 --network df-run-<run-id> <tag>`. There is **no published port**: the service is
   reached only by container name from a runner container on the same internal network, at
   `http://df-svc-<hex>:8080`. Outbound network is unavailable at run time. The service must
   therefore listen on `0.0.0.0:${PORT}` (the harness sets `PORT=8080` inside the container), not
   on loopback only, and must keep all dependencies in the image.
3. **Health probe.** From inside the network the harness repeatedly runs a runner container
   that does `httpx.get('<base_url>/health', timeout=2)` and requires `status_code == 200` **and**
   a JSON body with `status == "ok"`, within 60 s. A bare 200 with a different body is not ready.
   (§4 only says 200; the probe is stricter — build to the probe.)
4. **Checks.** `python -m pytest <suite> --base-url <base_url> -p harness.plugin ...` runs inside
   the `df-harness-runner` container on that network. The suite for stage 1 is
   `challenges/exposure/test/stage_1/`. The package ships only `test_sample.py` (3% of the stage
   1 checks); the rest of the suite and the held quarters are withheld. A checked run is partial
   evidence only. `report.json` needs `state: completed`, schema 2, a 32-hex `run_id`, and
   complete check counts; a running/interrupted/error report is NOT RUN.
5. **Pass criteria.** Each suite's pass rate is a weighted mean over its test files (each file
   one vote, `weight(n)` files n votes). A folder claims stage 1 when its cumulative suites each
   reach at least 50% (`PASS_BAR`). Separately, a stage-2 suite is run as an overshoot probe: if
   every stage-2 check passes, the stage-1 folder claims nothing. Builder must not implement
   stage-2 features in `stage-1/`.
6. **Restart.** `exposure` is in the harness `KILLED` set. A check writes
   `restart-<time>.request` into `--control-dir` (the harness watches `<out>/control`, mounted as
   `/out/control` in the runner) and waits for `restart-<time>.done` containing `ok`. The harness
   runs `docker restart --signal KILL <service-container>` — the process gets no shutdown chance.
   The service must restore all state, including completed idempotency responses, from its own
   disk after that.
7. **Timeouts and limits.** Client calls use 1 s (`conftest.REQUEST_LIMIT`), reset/import 10 s;
   per-suite timeout 3,600 s. Resources are 2 vCPU / 3 GiB, up to 50 requests in flight, up to
   20 teams / 300 deployments / 100 packages / 3,000 releases / 600 advisories / 30 packages per
   deployment / 180 days.

## Known specification ambiguity (NOTE, not a BLOCKED)

`POST /tokens` says the body "names exactly one of `role`, `feed` or `scanner`, and `team_id`".
The grader's own generator and sample send `{"role":"feed"}` or `{"role":"scanner"}`, or
`{"team_id":"t1"}`, alongside `token` and `day`. The checks accept that working reading and also
the literal `feed`/`scanner` key variants; a strict literal reading alone would be an edge case
the text does not settle, so it is never the sole reason for a BLOCKED.

## Measurement approach for quarter loss (§11, §14)

Tool: `notes/checks/stage1_loss.py` (self-contained, no grader imports, no implementation reads).

- **Generator.** `make_quarter(seed, size, kind)` produces a reset, day-0 installs, and one entry
  per day with all named event kinds: `releases`, `advisories`, `exploited`, `changes`, `tokens`,
  `deploys`, `slots`. `size=full` generates exactly 300 deployments, 20 teams, 100 packages,
  3,000 releases, 600 advisories, 180 days and at most 30 packages per deployment (verified by
  `--self-test`). Twelve `kind`s cover the stated families: mixed, publication-open, scan-open,
  close-reopen, severity-bands, exploited-mid, windows-change, token-rotation, null-ranges,
  max-volume, zero-slots and max-slots. Events land on arbitrary mid-period days, not only at
  period boundaries.
- **Measure.** The oracle applies §3 version/range rules, §8 changes, §9 opening/closing and
  fix-by bands, and §11 weights (`criticality × severity × 10^exploited × 5^overdue`), then
  sums each day's weights of exposures that hold after that day's plan has been carried out.
  It also validates every plan against §1 rules 3 and 4 and audits `/summary` and `/exposures`
  against what the service was told; a broken rule, late reply or misreport scores that quarter
  0, as in the grader.
- **Paired comparison.** `play()` computes the service's loss and the §14 starting policy's loss
  on the *same* generated quarter, so the difference is paired. `compare()` reports mean
  difference, standard error, split by case kind, largest single loss, mean with the best case
  left out, slowest response, and regressions where the candidate lost more than the baseline. A
  candidate is better only when the mean exceeds two standard errors and remains better without
  its best case.
- **Splits.** `tune` for development, `validation` separate from tuning inputs, and `heldout`
  run once after the code is frozen. Held-out output is an aggregate only; per-case rows are
  never reported, so it stays held out. Inputs are derived from split name and case index, so
  every compared revision sees identical cases.
- **Full-size timing.** `C020` in `notes/checks/stage1_checks.py --heavy` plays a full-volume
  fixture and records the slowest request; a response over half the 1 s limit at full volume is
  a BLOCKED. `S001` records the slowest request of every played quarter.
