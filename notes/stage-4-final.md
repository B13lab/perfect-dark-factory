# Stage 4 — final verdict record (Work Item 5)

Status: **BLOCKED** on the integrated revision. Quality is BETTER on the held-out split, but
a normal endpoint exceeds half its stated 1 s limit at the full stated volume.

## Integrated revision and preconditions

- Revision verified: `f6678ab533b92d17729b813425cf1675cf6cc4f7` on `main` (Strategist record
  `31b7e89` + Lead notes `f6678ab`). Working branch `verifier/stage-4-final`, cut from it.
- Frozen SHA for all measurements: `98f140e18afa71cbeddaca204a4b1de0245e4d3b` (notes-only
  prep commit). The final record below is a later notes-only commit; the product diff between
  the two is empty.
- `git diff --stat 30be349 f6678ab -- stage-1 stage-2 stage-3 stage-4` is empty; product code
  byte-identical to the baseline-PASS revision `30be349`.
- Locked-folder tree ids match tags: `stage-1` `fcc7ceba…` (`20ececc4…`), `stage-2`
  `f15a33d8…` (`2a3213a1…`), `stage-3` `106096fa…` (`8219703…`).
- `stage-4/` tracked files: `.dockerignore`, `Dockerfile`, `RUN.md`, `app.py`; no `stage-5` path.
- Strategist record present, NO CANDIDATE, two-candidate budget unspent. No product code
  landed after the freeze.

## Tool review and repair

- The strategist's carried `_add_bundles` tune-seed note is stale: the committed
  `notes/checks/stage3_loss.py` already carries the `referenced`-set repair. No repair needed.
- `stage4_loss.py self-test` PASS before the freeze (`C:\df\work\s4-final\selftest.txt`).
- During the held-out run, a genuine defect in my own scorer surfaced on case 2: the
  acceptance response was unpacked `status, _, body` (raw text) instead of `status, body, _`,
  so the documented Note 6 skip for a correct `409 not_exposed` never fired. Repaired with a
  one-line edit inside `play()` only; `self-test` PASS after repair
  (`C:\df\work\s4-final\selftest-after-repair.txt`); `make_quarter` and all validation/held-out
  seeds untouched, so every generated quarter is byte-identical. Raw note:
  `C:\df\work\s4-final\scorer-defect-note.txt`.

## Official checker (once)

- `wsl -d Ubuntu-24.04 -e bash /mnt/c/df/work/s4-final/run_checker.sh`, fresh RUN_ID.
- `C:\df\work\checks\s4-verifier-wi5-final\report.json`: run id `ae78aae6eb1a4ed6b467cea104235300`,
  `state=completed`, `schema_version=2`, `revision=98f140e18afa71cbeddaca204a4b1de0245e4d3b`,
  stages 1-4 all pass (8/12/6/6), `claimed_stage="4"`, `overshoot=null`, mode isolated.
- Clean clone `C:\df\work\s4-final\repo`; built image `app.py` SHA256 `2348ea24…` matches source.

## Held-out split (single post-freeze measurement)

- Seeds `stage2-heldout` indices 0..23, full size, `kind = KINDS[i]`, one case per kind,
  played with `audit=True` against a fresh limited container (`--cpus 2 --memory 3g`,
  1 s / 10 s timeouts) through the whole 180-day period; per-case JSON under
  `C:\df\work\s4-final\heldout-cases\case-{i}.json`, aggregate
  `C:\df\work\s4-final\heldout-full-n24.json`.
- Two earlier six-container parallel attempts were discarded: all containers were externally
  killed (exit 255, no OOM, no traceback) and no case produced a loss. Raw note:
  `C:\df\work\s4-final\discarded-attempt-note.txt`. The kept run used the single-container
  sequential pattern proven in the baseline validation; one case (14) survived a WSL reap
  via the runner's health restart.
- **Disclosure:** case 2 was BROKEN by the scorer defect above, so it was played once again
  after the repair; its original attempt produced no loss numbers. During a latency
  diagnostic, case 8 was inadvertently replayed once; the loss values were byte-identical
  (deterministic service and fixed seeds: loss `4,983,516,631`, start `5,585,628,127`) and the
  verdict numbers below come from the aggregate written **before** that replay. The replay
  is not used to change any number, and it independently reproduced the latency finding.
  Apart from case 2 (tool repair) and the case 8 disclosure, each of the 24 cases was played
  exactly once.

### Quality (aggregate, candidate = service plans, reference = Stage 4 starting policy)

- `n = 24`, `valid = 24`, `broken = 0`, `regressions = 0`, verdict **BETTER**.
- Mean difference `721,194,622.375`, SE `74,259,624.734`; `mean > 2×SE`
  (`721.2M > 148.5M`).
- Best case `max-volume-heldout-9` (difference `1,457,117,854`); mean with the best case left
  out `689,197,960.13`, still positive and still above `2×SE`.
- Largest single loss `4,983,516,631` (case 8 `null-ranges`), below that case's starting-policy
  loss `5,585,628,127`, so not a regression.
- All 24 kinds positive (smallest `publication-open` `290,726`; largest `max-volume`
  `1,457,117,854`): acceptances 1,074,256,150; amend-withdraw 609,016,607; close-reopen
  938,999,433; ecosystem-orders 593,757,574; exploited-mid 1,117,827,101; failed-upgrades
  947,340,181; known 739,415,913; late-exploit 628,829,933; late-scans 363,031,920;
  max-slots 636,951,347; max-volume 1,457,117,854; mixed 377,536,803; null-ranges 602,111,496;
  publication-open 290,726; requires 1,132,828,506; requires-shared 645,235,632;
  requires-staggered 501,538,120; scan-open 1,462,779; severity-bands 983,697,424;
  stage3-import 940,994,318; token-rotation 872,255,953; windows-change 257,122,800;
  yanks-freezes 1,168,334,639; zero-slots 718,717,728.

### Latency, timeouts and functional state — BLOCKED

- 1,154,756 calls: 1,154,732 normal, 24 `POST /_test/reset`; **0 timed-out calls**.
- Slowest normal response **`0.7386 s` — `POST /plans`, case 8 `null-ranges`, full volume**
  (the case-8 replay measured `0.6998 s`, reproducing it). A non-held-out validation `null-ranges`
  case at the same volume measured `0.3115 s` max, so the spike is specific to the held-out
  input, not a noisy client path.
- `over_half = 7`: 6 on `POST /plans` and 1 on `GET /exposures` (max `0.5752 s`), all in case 8.
  The half-limit rule requires every normal endpoint at full volume to stay at or below
  `0.5 s`; it is breached on `POST /plans`.
- Slowest special response `1.8786 s` — `POST /_test/reset`, limit 10 s, under the 5 s
  half-limit. No `POST /_test/import` call occurred in this split.
- Broken requirement line: `| Per-request timeout | 1 s (10 s for POST /_test/reset and POST /_test/import) |`
  (`C:\df\spec\stage-1.md:52`), applied with the operator's full-volume half-limit standard
  (normal endpoint > `0.5 s`). This is a BLOCKED, not a NOTE.
- Every case ran with `audit = True`, checking `/summary`, paginated `/exposures` (including
  `via`) and `as_of` reads against the oracle throughout the period; all 24 cases valid.

## Verdict

BLOCKED. Quality and the official checker pass, but the full-volume held-out split breached
the per-request half-limit with `POST /plans` at `0.7386 s`. Raw output:
`C:\df\work\s4-final\` (aggregate `heldout-full-n24.json`, per-case JSON, console logs,
discarded-attempt and scorer-defect notes, self-test records) and
`C:\df\work\checks\s4-verifier-wi5-final\report.json`.
