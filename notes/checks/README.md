# Stage 1 verifier checks (black box)

These files are written from the words of `stage-1.md`. They never read the implementation to
decide anything. All raw output belongs under `C:\df\work` (`/mnt/c/df/work` in WSL), never inside
this repository.

## `stage1_checks.py`

```sh
PY=~/darkfactory/starfield/.venv/bin/python

$PY notes/checks/stage1_checks.py --list
$PY notes/checks/stage1_checks.py --base-url http://127.0.0.1:8080 \
    --out /mnt/c/df/work/own/s1-own-01.json
# In isolated grader mode, from inside the runner network:
$PY notes/checks/stage1_checks.py --base-url http://<service-container>:8080 \
    --control-dir /out/control --repo /mnt/c/df/dark-factory --heavy \
    --out /mnt/c/df/work/own/s1-own-final.json
```

`--control-dir` enables the kill-and-restart persistence check (C018); otherwise it is SKIP,
never assumed. `--heavy` enables the full-volume timing probe (C020). `--repo` enables the
delivery-file check (C021). `--only C001 C002 ...` runs a subset. Exit code is 1 if any check
FAILs, 0 otherwise; SKIP is reported explicitly and is never counted as a pass.

## `stage1_loss.py`

```sh
$PY notes/checks/stage1_loss.py self-test
$PY notes/checks/stage1_loss.py gen --seed 7 --kind mixed --size full --out /mnt/c/df/work/loss/q7.json
$PY notes/checks/stage1_loss.py play --base-url http://127.0.0.1:8080 \
    --quarter /mnt/c/df/work/loss/q7.json --out /mnt/c/df/work/loss/p7.json
$PY notes/checks/stage1_loss.py compare --plays /mnt/c/df/work/loss/p7.json ... \
    --out /mnt/c/df/work/loss/compare.json
$PY notes/checks/stage1_loss.py run-set --base-url http://<service-container>:8080 \
    --split validation --size full --n 6 --out /mnt/c/df/work/loss/validation.json
```

`self-test` was run on the prep commit: full-size generation produced 300 deployments, 20 teams,
100 packages, 3,000 releases, 600 advisories and 180 days, and the starting-policy oracle
validated all of its own plans.

## Stage 2 files

`stage2_checks.py` and `stage2_loss.py` mirror the Stage 1 tools for the Stage 2 text. Run them
from the same WSL venv; raw output and screenshots stay under `/mnt/c/df/work`.

```sh
$PY notes/checks/stage2_checks.py --list
$PY notes/checks/stage2_checks.py --base-url http://127.0.0.1:8080 \
    --out /mnt/c/df/work/own/s2-own-01.json
# Grader-style run: full-volume timing, SIGKILL restart watcher, browser checks:
$PY notes/checks/stage2_checks.py --base-url http://<service-container>:8080 \
    --repo /mnt/c/df/dark-factory --report /mnt/c/df/work/checks/s2-RUN_ID/report.json \
    --control-dir /out/control --heavy --ui --ui-out /mnt/c/df/work/ui \
    --out /mnt/c/df/work/own/s2-own-final.json
$PY notes/checks/stage2_loss.py self-test
$PY notes/checks/stage2_loss.py gen --seed 7 --kind yanks-freezes --size full \
    --out /mnt/c/df/work/loss/s2-q7.json
$PY notes/checks/stage2_loss.py run-set --base-url http://<service-container>:8080 \
    --split validation --size full --n 6 --out /mnt/c/df/work/loss/s2-validation.json
```

`stage2_checks.py --list` enumerates 28 checks (S2C001-S2C021 and S2C030-S2C036).
`--ui` enables S2C030–S2C036 (Playwright; screenshots under `--ui-out`). Without `--control-dir`,
`--heavy`, `--ui` or a grader `--report`, their checks report SKIP, never a pass. The Stage 2
starting-policy scorer reuses `stage1_loss.py` helpers but restates all four ecosystem orders;
`self-test` was run on the prep commit (full volume 300/20/100/3,000/600/180, with 68 yanks and
47 freezes on the tested seed, starting-policy loss 110,123,740).

## Stage 3 files

`stage3_checks.py` and `stage3_loss.py` extend the Stage 2 tools for the Stage 3 text. They carry
the S2C* checks for the continued Stage 1/2 requirements and add S3C001–S3C015. Run them from
the same WSL venv; raw output and screenshots stay under `/mnt/c/df/work`.

```sh
$PY notes/checks/stage3_checks.py --list
$PY notes/checks/stage3_checks.py --base-url http://127.0.0.1:8080 \
    --out /mnt/c/df/work/own/s3-own-01.json
$PY notes/checks/stage3_checks.py --base-url http://<service-container>:8080 \
    --repo /mnt/c/df/dark-factory --report /mnt/c/df/work/checks/s3-RUN/report.json \
    --previous-base-url http://<locked-stage-2-container>:8080 \
    --control-dir /out/control --heavy --ui --ui-out /mnt/c/df/work/s3-ui \
    --out /mnt/c/df/work/own/s3-own-final.json
$PY notes/checks/stage3_loss.py self-test
$PY notes/checks/stage3_loss.py gen --seed 7 --kind requires-shared --size full \
    --out /mnt/c/df/work/loss/s3-q7.json
$PY notes/checks/stage3_loss.py run-set --base-url http://<service-container>:8080 \
    --split validation --size full --n 14 --out /mnt/c/df/work/loss/s3-validation.json
```

`stage3_checks.py --list` enumerates 43 checks (28 continued S2C* and 15 S3C*). `--control-dir`
enables the SIGKILL persistence check S3C012, `--heavy` the full-volume timing check S3C013,
`--ui` the dashboard check S3C014; without them those checks SKIP. `--previous-base-url` points
at a locked stage-2 service so S3C011 imports a genuine `exposure-stage2-export-v2` document;
without it S3C011 SKIPs, because a stage-3 export has no `as_of` day floor (the floor is a
requirement only for imports of stage-2 documents). S3C015 checks the Stage 4 overshoot
boundary. `stage3_loss.py self-test` PASS at full volume on the prep commit; see
`notes/stage-3-contract.md` for the grader contract and the recorded tractability bounds.

## Verdict rules remembered by this seat

- Run the provided checker once and these checks twice on a fresh clean copy of the full named
  revision, built the way the grader builds it, network off. A result that changes between runs
  is not a pass.
- Accept only a completed grader report for the same revision, stage and run.
- Baseline PASS = first correct revision, stage stays open. Final PASS = integrated revision
  after the Strategist record is in the room.
- A requirement violation is BLOCKED with the quoted line. An unspecified edge case is a NOTE.
  A merely worse-than-best result is an experiment, not a BLOCKED.
