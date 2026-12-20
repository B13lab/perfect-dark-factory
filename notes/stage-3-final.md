# Stage 3 final verdict — evidence and commands

Status: **FINAL PASS** on the integrated revision. The single post-freeze held-out split has
been run once and is now spent.

## Revision checked

Integrated starting revision `e99bb7bedd2b70f8abc9ec9e9f0dfba41031afe0` (lead notes on `main`,
parent strategist record `2b831c4b81bffabf32ad1c123f1143d052c708aa`). Final branch
`verifier/stage-3-final` is based on `e99bb7b`; the exact final branch-head SHA (including these
notes commits) is named in the room verdict post.

Integration identity (foreground, result repository; `<final-sha>` is the final branch head):

```sh
git diff --stat 30f6f13133d96530afd39e5d6f3fc884bd51a9e4 <final-sha> -- stage-1 stage-2 stage-3 stage-4
git diff --stat 20ececc4e6c89833e8900429114b8108131e9431 <final-sha> -- stage-1
git diff --stat 2a3213a1b31375605711bfae55a967d359614d3e <final-sha> -- stage-2
git ls-tree -r --name-only <final-sha> -- stage-3
git ls-tree -r --name-only <final-sha> -- stage-4
```

All three diffs are empty. `stage-3/` contains exactly `.dockerignore`, `Dockerfile`, `RUN.md`
and `app.py`; `stage-4/` has no paths, so no Stage 4 feature is present. `stage-3/app.py` SHA256
is `96895146bd7c5c0d92e9c9baa8684339da246dbd928bed11c4af19f1bf441603` both on the host at the
integrated revision and inside the freshly built image (`exposure-stage3-final:e99bb7b`, 2 CPUs /
3 GB, `PORT=8080`), matching the baseline-PASS build.

Because the product source is unchanged from the baseline-PASS revision `30f6f13`, the official
checker report `s3-vbl2` (`state=completed`, schema 2, stages 1/2/3 pass, stage 4 overshoot fail,
`claimed_stage=3`, `overshoot=null`) and the 43/43 own checks, 17-kind validation comparison and
timing evidence at `220d19c` are referenced, not re-run.

No candidate was proposed by the Strategist (record `2b831c4`), so the two-candidate budget is
unspent and the baseline stays. The strategist-record precondition for a final PASS is satisfied.

## Scorer repair (notes only)

`notes/checks/stage3_loss.py::_add_bundles` swapped out eight late release rows without
checking whether a deployment still referenced them. On tune seeds of
`requires-shared`/`requires-staggered` (e.g. `stage2-tune` indices 15/16) that produced a
deploy row whose version had no release by its scan day — a `409 unknown_release` at day 179
(d213/d235 `crane/lib020 1.2.7-1`, d143 `heron/lib009 1.2.4`). The repair collects every
`(package, normalized version)` installed by the fleet (`initial` plus all day deploys)
before swapping rows, and only swaps late rows nothing references.

Verification (foreground):

```sh
python notes/checks/stage3_loss.py self-test
python C:\df\work\s3-final\diag_gen.py
python C:\df\work\s3-final\hash_quarters.py
```

- `self-test` PASS after the repair (300 deployments, 20 teams, 100 packages, 3,000 releases,
  600 advisories, 180 days; 3,660 requirement edges; non-empty `via` and `as_of`).
- Diagnostic on the flagged tune seeds: `bad_refs=0`, `dup_rel=0` for all four seed/kind
  combinations (was 2/2/1/1).
- Generated quarters for all 17 validation and all 17 held-out cases are byte-identical before
  and after the repair (SHA256 comparison), so the validation evidence and the held-out set are
  unchanged. The defect is tune-split only; validation and held-out cases are unaffected.

## Held-out split (single post-freeze run)

Seeds `stage2-heldout` indices 0..16, size full, `kind = KINDS[i % len(KINDS)]` (17 cases,
one per named kind), generated and played exactly as `run-set --split heldout --size full`
does, using the committed (repaired) scorer. Each case was played once against a fresh limited
container (`--cpus 2 --memory 3g`, `--heavy` audit on, single client, 1 s / 10 s timeouts) with
the full 180-day period and per-endpoint attribution including timed-out calls. To survive the
tool timeout, cases ran in four foreground batches (5 + 5 + 5 + 2), one case per container, each
writing its own JSON incrementally; no case was launched twice. The interrupted earlier attempt
produced no result file and was discarded and re-run cleanly, as recorded by the Lead.

```sh
python C:\df\work\s3-final\heldout_batch.py --cases 0:8261 1:8262 2:8263 3:8264 4:8265 --out C:\df\work\s3-final\heldout-cases --budget 560
python C:\df\work\s3-final\heldout_batch.py --cases 5:8261 6:8262 7:8263 8:8264 9:8265 --out C:\df\work\s3-final\heldout-cases --budget 560
python C:\df\work\s3-final\heldout_batch.py --cases 10:8261 11:8262 12:8263 13:8264 14:8265 --out C:\df\work\s3-final\heldout-cases --budget 585
python C:\df\work\s3-final\heldout_batch.py --cases 15:8261 16:8262 --out C:\df\work\s3-final\heldout-cases --budget 585
python C:\df\work\s3-final\heldout_combine.py
```

Case 9 outlived the batch-2 polling budget but was never relaunched; its own subprocess finished
and wrote `case-9.json` (wall 586 s, valid). Raw output:
`C:\df\work\s3-final\heldout-full-n17.json` and the 17 per-case files
`C:\df\work\s3-final\heldout-cases\case-{i}.json`. Held-out is now spent; it is not rerun.

### Comparison (candidate = service plans, reference = Stage 3 starting policy)

- `n = 17`, `valid = 17`, `broken = 0`, `regressions = 0`, verdict **BETTER**.
- Mean difference `705,594,377.176`, SE `98,765,029.963`. Mean is greater than two SE
  (`705.6M > 197.5M`).
- Best case `max-volume-heldout-9` (difference `1,445,525,836`); mean with the best case left
  out `659,348,661.0`, still positive and still greater than two SE.
- Largest single loss `4,839,371,361` (case 8, `null-ranges`): the worst candidate loss value,
  still below that case's starting-policy loss of `5,436,554,111`, so not a regression.
- By kind (one case each; `start_loss - candidate_loss`, all positive):
  `close-reopen 950,225,274`; `ecosystem-orders 593,456,739`; `exploited-mid 1,112,559,740`;
  `max-slots 637,216,607`; `max-volume 1,445,525,836`; `mixed 377,536,803`;
  `null-ranges 597,182,750`; `publication-open 290,726`; `requires 1,131,799,142`;
  `requires-shared 643,559,387`; `requires-staggered 498,614,248`; `scan-open 1,462,779`;
  `severity-bands 984,954,955`; `token-rotation 872,291,185`; `windows-change 258,942,187`;
  `yanks-freezes 1,170,947,524`; `zero-slots 718,538,530`.

### Latency, timeouts and functional state

- 336,359 calls: 336,342 normal, 17 `POST /_test/reset` (one per case); **0 timed-out calls**,
  `over_half = 0` on every one of the 12 normal endpoints.
- Slowest normal response `0.2956 s` — `POST /deployments/:id/scans`, case 14, limit 1 s.
  Per-endpoint maxima (s): releases 0.1861, advisories 0.2648, scans 0.2956, plans 0.2874,
  summary 0.1153, exposures 0.2321, freezes 0.0298, exploited 0.0377, yanks 0.0497,
  changes 0.1445, tokens 0.0281, deployments 0.1201 — all below the 0.5 s half-limit.
- Slowest response anywhere `2.1336 s` — `POST /_test/reset`, limit 10 s, below the 5 s
  half-limit. No `POST /_test/import` call in this split.
- No normal endpoint exceeded half its stated 1 s limit at full volume; reset stayed under half
  its 10 s limit. Requirement R015 (`C:\df\spec\stage-1.md:52`): "Per-request timeout | 1 s
  (10 s for `POST /_test/reset` and `POST /_test/import`)" — **PASS**, not BLOCKED.
- Every case ran with `audit = True`, which checks `/summary`, paginated `/exposures` (including
  `via`) and `as_of` reads of exposures, summary and deployments against the oracle throughout
  the period. All 17 cases valid: no functional violation.

## Verdict

**FINAL PASS** on the integrated revision `e99bb7b` (final branch head including these notes
commits is named in the room post). No requirement broken, no regression on held-out data, all
17 held-out cases valid, latency within both half-limits. Product source unchanged from the
baseline PASS `30f6f13`; locked folders intact; no Stage 4 feature. Stage 3 is ready for the
Lead to fast-forward `main`, tag `stage-3-locked`, and then open Stage 4.
