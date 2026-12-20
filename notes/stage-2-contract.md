# Stage 2 grader contract and measurement approach

Recorded by Verifier from the provided harness (the grader), before Stage 2 implementation. This
is the contract the handoff gives to Builder; it is observed from the harness source, not guessed
from the sample checks. It extends `notes/stage-1-contract.md`, which still applies to the
continued Stage 1 requirements.

## Sources inspected

In WSL distro `Ubuntu-24.04`, under `~/darkfactory/starfield`:
`harness/{cli,docker_driver,plugin,report,challenges}.py`,
`challenges/exposure/test/{conftest,fixtures,held,world_2}.py` and
`challenges/exposure/test/stage_2/test_sample.py` (plus `stage_3/test_sample.py` for the
overshoot surface).

The job's checker command (fresh `RUN_ID` per run):

```sh
wsl -d Ubuntu-24.04 -e bash -lc 'cd ~/darkfactory/starfield && .venv/bin/python -m harness run --track exposure --repo /mnt/c/df/dark-factory --stage 2 --mode isolated --out /mnt/c/df/work/checks/s2-RUN_ID'
```

## How the grader builds, starts and probes

1. **Build context.** With `--repo ... --stage 2`, `harness/cli.py` selects `<repo>/stage-2/`
   as the build context: `service_dir()` returns `stage-2/` itself when it contains a
   `Dockerfile`, otherwise `stage-2/service/`. The folder must contain `Dockerfile` and `RUN.md`
   (job instruction); a missing Dockerfile at the context root means the stage cannot be scored.
   Build is `docker build -t <tag> -f <context>/Dockerfile <context>` with outbound network and a
   1,800 s timeout; network-type failures are retried at 30 s and 120 s.
2. **Suites run.** `args.stages = [s for s in published if s <= args.stage]`, so with `--stage 2`
   the suite for stage 1 **and** stage 2 both run against the stage-2 service (`implementation_stage=2`).
   The suite for stage 2 is `challenges/exposure/test/stage_2/`. Only `test_sample.py` ships
   (a smoke check); the graded checks and held quarters are withheld. A checked run is partial
   evidence only.
3. **Preceding stage.** For stage N ≥ 2 the harness builds and starts `<repo>/stage-1/` as a
   second container on the same internal network and passes `--previous-base-url` to the suite.
   This is what the `upgraded`/`previous` fixtures use to export stage-1 state and import it into
   the stage-2 service (§ "Upgrades"). Build the stage-1 side from the locked folder; do not
   modify `stage-1/`.
4. **Start (isolated mode).** `docker run -d --name df-svc-<hex> --cpus 2 --memory 3g -e PORT=8080
   --network df-run-<run-id> <tag>`. There is no published port; the service is reached only by
   container name at `http://df-svc-<hex>:8080` from a runner container on that internal network.
   Outbound network is unavailable at run time. The service must listen on `0.0.0.0:${PORT}` and
   keep all dependencies in the image.
5. **Health probe.** A runner repeatedly requires `GET /health` to return `200` **and** a JSON
   body with `status == "ok"` within 60 s. A bare 200 with a different body is not ready.
6. **Dashboard probe.** Stage 2 adds a browser surface. `harness/plugin.py` supplies a
   session-scoped `browser` (headless Chromium, `channel="chromium"`, launched with
   `--unsafely-treat-insecure-origin-as-secure=<origin>` so the container-name plain-HTTP origin
   is a secure context), a per-test `page` (`new_context(base_url=...)`, default timeout 30 s),
   and `tid = lambda name: "[data-testid='<name>']"`. The `dashboard` fixture does
   `page.goto("/dashboard")`, `page.fill(tid("dashboard-token"), token)`,
   `page.click(tid("dashboard-open"))`, then waits for `summary-day:visible` **or**
   `dashboard-error:visible`. The suite finds elements only by `data-testid`, at desktop and
   phone viewports; there is no visual-design requirement, but elements must be visible,
   readable and reachable by keyboard. The page must load nothing from any other host.
7. **Pass criteria.** Each suite's pass rate is a weighted mean over its test files (each file
   one vote, `weight(n)` files n votes). A folder claims its stage when its cumulative suites
   each reach at least 50% (`PASS_BAR`). Separately, the **Stage 3 overshoot probe** runs the
   stage-3 suite against the stage-2 service; if *every* stage-3 check passes, the stage-2
   folder claims nothing. Stage 3's new surfaces are `requires` on releases, `via` on exposures,
   and `as_of` on `/exposures`, `/summary` and `/deployments/{id}`. **Builder must not implement
   Stage 3 features in `stage-2/`.**
8. **Restart.** `exposure` is in the harness `KILLED` set. A check writes
   `restart-<time>.request` into `--control-dir` (mounted as `/out/control` in the runner) and
   waits for `restart-<time>.done` containing `ok`; the harness runs
   `docker restart --signal KILL <service-container>`. The process gets no shutdown chance; all
   state (including completed idempotency responses, yanks and freezes) must be restored from the
   service's own disk.
9. **Timeouts and limits.** Client calls 1 s (`conftest.REQUEST_LIMIT`), reset/import 10 s,
   60 s to first healthy response (also after a restart), per-suite timeout 3,600 s, browser
   default 30 s. Resources: 2 vCPU / 3 GiB, up to 50 requests in flight, up to 20 teams /
   300 deployments / 100 packages / 3,000 releases / 600 advisories / 30 packages per
   deployment / 180 days. Stage 2 halves the per-day `slots` relative to Stage 1 because
   upgrades of one non-plain package to one version share a slot.
10. **Report acceptance.** `report.json` needs `state: completed`, schema 2, a 32-hex `run_id`,
    complete check counts, and a revision that resolves to the exact full SHA under verdict.
    A running/interrupted/error report is NOT RUN. A report is accepted only for the same
    revision, stage and run.

## Known specification ambiguity (NOTE, not a BLOCKED)

As in Stage 1, `POST /tokens` says the body "names exactly one of `role`, `feed` or `scanner`,
and `team_id`"; the harness generator and sample send `{"role":"feed"}` / `{"role":"scanner"}`
or `{"team_id":"t1"}` with `token` and `day`. The checks accept that working reading and the
literal `feed`/`scanner` variants; a strict literal reading alone is never the sole BLOCKED.

## Measurement approach for quarter loss (Stage 2)

Tool: `notes/checks/stage2_loss.py` (self-contained apart from reusing `stage1_loss.py` helpers;
no grader imports and no implementation reads).

- **Generator.** `make_quarter(seed, size, kind)` extends the Stage 1 generator: each package is
  an (ecosystem, name) pair, the same name appears in all four ecosystems, versions are written
  in each ecosystem's grammar (including build metadata, epoch 0 and revision 0 spellings that
  are the *same* version), per-day slots are halved, and mid-period `yanks` and `freezes` events
  are added. `size=full` produces exactly 300 deployments, 20 teams, 100 packages, 3,000
  releases, 600 advisories, 180 days and at most 30 packages per deployment; `self-test` verifies
  all counts plus a non-zero number of yanks and freezes. Fourteen `kind`s cover the Stage 1
  families plus `yanks-freezes` and `ecosystem-orders`; events land on arbitrary mid-period days.
- **Measure.** The oracle applies the four ecosystem orders, same-version comparison, ranges in
  the advisory's ecosystem, §8 changes, §9 open/close/fix-by, §11 weights, slot counting
  (one slot for upgrades of one non-plain package to the same version, one slot per plain
  upgrade), yanked-release exclusion and freeze exclusion. It validates every plan against the
  Stage 2 rules and audits `/summary`, `/exposures` and the ecosystem filter; a broken rule,
  late reply or misreport scores that quarter 0, as in the grader.
- **Paired comparison.** `play()` computes the service's loss and the Stage 2 starting policy's
  loss on the *same* quarter. `compare()` reports mean difference, standard error, split by
  case kind, largest single loss, mean with the best case left out, slowest response and
  regressions. A candidate is better only when the mean exceeds two standard errors and remains
  better without its best case; widen the sample when unclear.
- **Splits.** `tune`, `validation` (separate from tuning inputs) and `heldout` (run once after the
  code is frozen, aggregate only — per-case rows never reported). Seeds derive from split name
  and index, so every compared revision sees identical cases.
- **Timing.** `S2C019` (`--heavy`) plays a full-volume stage-2 period and records the slowest
  request; over half the 1 s limit at full volume is a BLOCKED. `stage2_loss.py` also records
  the slowest request of every played quarter. At most two timing runs per unchanged build.

## Raw output

All raw output, quarters, plays, comparisons and dashboard screenshots go under
`C:\df\work` (`/mnt/c/df/work` in WSL), never inside the result repository.
