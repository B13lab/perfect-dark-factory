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

## Verdict rules remembered by this seat

- Run the provided checker once and these checks twice on a fresh clean copy of the full named
  revision, built the way the grader builds it, network off. A result that changes between runs
  is not a pass.
- Accept only a completed grader report for the same revision, stage and run.
- Baseline PASS = first correct revision, stage stays open. Final PASS = integrated revision
  after the Strategist record is in the room.
- A requirement violation is BLOCKED with the quoted line. An unspecified edge case is a NOTE.
  A merely worse-than-best result is an experiment, not a BLOCKED.
