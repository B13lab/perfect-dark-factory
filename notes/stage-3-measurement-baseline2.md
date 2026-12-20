# Stage 3 fresh baseline measurement (latency-fix revision)

Product revision: `30f6f13133d96530afd39e5d6f3fc884bd51a9e4`. All product evidence was
collected from a fresh build of `stage-3/Dockerfile` run with the grader's limits
(`docker run -d --cpus 2 --memory 3g -e PORT=8080`), single client except the explicit
concurrency burst, over the full stated volume (300 deployments, 20 teams, 100 packages,
3,000 releases, 600 advisories, 180 days) and the whole 180-day period. Raw output stays
under `C:\df\work`, outside the repository. Held-out split was not run.

## Deciding requirement

`C:\df\spec\stage-1.md:52`, continued into Stage 3:

> `| Per-request timeout | 1 s (10 s for POST /_test/reset and POST /_test/import) |`

A normal 1 s endpoint over half its limit at full volume is BLOCKED. The slowest normal
response observed in this round was **0.423 s**; the slowest reset/import response was
**1.39 s** against the 10 s limit. The earlier BLOCKED is cleared.

## Endpoint attribution, previously slow cases (strict 1 s client timeout)

| Case | Kind | Broken / failed | Slowest normal | Key endpoints | Loss | Difference |
|---|---|---|---:|---|---:|---:|
| 14 | requires | none / none | 0.175 s | `/plans` 0.173 s, `/exposures` 0.175 s | 695,533,291 | 1,027,511,585 |
| 12 | yanks-freezes | none / none | 0.247 s | `/releases` 0.156 s, `/plans` 0.084 s | 479,617,170 | 1,524,125,380 |
| 9 | max-volume | none / none | 0.262 s | `/plans` 0.168 s, scans 0.262 s | 635,583,738 | 1,402,662,149 |
| 15 | requires-shared | none / none | 0.278 s | coordinated plan paths | 354,523,493 | 1,281,480,270 |
| 16 | requires-staggered | none / none | 0.153 s | coordinated plan paths | 439,987,619 | 750,637,902 |

Before the fix these were: case 14 `POST /plans` 1.622 s (timeout at the stated 1 s),
case 12 `POST /releases` 2.586 s, case 9 `GET /deployments/{id}?as_of` 1.408 s.

## as_of and concurrency on a loaded service

A full-volume case-9 play was exported (`exposure-stage3-export-v3`, 300 deployments,
3,000 releases, 600 advisories, highest day 179) and read back with a sequential sweep
over four days (summary, paginated exposures, every deployment) and a 50-thread mixed
burst with one concurrent plan:

| Request | Max observed | Limit |
|---|---:|---:|
| `GET /deployments/{id}?as_of` (sequential) | 0.0845 s | 1 s |
| `GET /summary?as_of` (sequential) | 0.0455 s | 1 s |
| `GET /exposures?as_of` (sequential) | 0.0336 s | 1 s |
| any of 50 concurrent mixed requests | 0.2958 s | 1 s |
| concurrent `POST /plans` under load | 0.2726 s | 1 s |

No request exceeded 0.5 s in the as_of sweep or the burst.

## Paired loss over all 17 named full-size kinds

All 17 kinds were rerun fresh on this revision: cases 9/12/14/15/16 solo and strict,
cases 0–8, 10, 11, 13 in three four-way parallel batches (one limited container each).
Seeds and parameters match the validation split used on the earlier revision.

- Cases 17, valid 17, broken 0, failed calls 0, regressions 0.
- Mean difference (starting policy − candidate): **905,577,505.765**.
- Standard error: **111,808,996.927**; mean > 2×SE (223,617,993.854).
- Mean with the best case (`yanks-freezes`) left out: **866,918,263.625**.
- Largest single candidate loss: **3,492,801,140** (`null-ranges`).
- Slowest normal response: **0.423 s** (`GET /exposures`, `null-ranges`).
- Every by-kind difference equals the value recorded on the earlier revision, so
  planner results are unchanged on all 17 kinds.

## Own checks and checker

- Official checker RUN_ID `s3-vbl2`: completed, schema 2, exact revision, stages 1/2/3
  pass, stage 4 overshoot fail, `claimed_stage=3`, `overshoot=null`.
- Own Stage 3 checks twice on the same revision: 43/43 PASS both, identical status sets,
  no SKIP. Heavy full-volume slowest 0.144/0.152 s (S2C019) and 0.167/0.238 s (S3C013);
  SIGKILL restart replay PASS; locked-stage-2 import day floor 3 PASS; dashboard
  screenshots inspected at desktop and phone width in all four states, keyboard and
  contrast checks PASS.

## Commands

```sh
wsl -d Ubuntu-24.04 -e bash -lc 'cd ~/darkfactory/starfield && .venv/bin/python -m harness run --track exposure --repo /mnt/c/df/dark-factory --stage 3 --mode isolated --out /mnt/c/df/work/checks/s3-vbl2'
docker build -f stage-3\Dockerfile stage-3 -t verify-s3-baseline2:30f6f13
docker run -d --name v3b2-timing --cpus 2 --memory 3g -e PORT=8080 -p 18313:8080 verify-s3-baseline2:30f6f13
python C:\df\work\s3_clean_run.py --i 14 --port 18313 --out C:\df\work\s3-b2-timing\case14-strict.json
python C:\df\work\s3_clean_run.py --i 12|9|15|16 --port 18313 --out ...
python C:\df\work\s3_b2_export.py --port 18313 --out C:\df\work\s3-b2-timing\c9-export.json
python C:\df\work\bldlat_stress.py --port 18313 --export C:\df\work\s3-b2-timing\c9-export.json
python C:\df\work\s3_b2_parallel.py --cases 0:18314 1:18315 2:18316 3:18317 --out C:\df\work\s3-b2-timing\batch1
python C:\df\work\s3_b2_parallel.py --cases 4:18314 5:18315 6:18316 7:18317 --out C:\df\work\s3-b2-timing\batch2
python C:\df\work\s3_b2_parallel.py --cases 8:18314 10:18315 11:18316 13:18317 --out C:\df\work\s3-b2-timing\batch3
python C:\df\work\s3_b2_combine.py
python C:\df\dark-factory\notes\checks\stage3_checks.py --base-url http://127.0.0.1:18311 --repo C:/df/dark-factory --report C:/df/work/checks/s3-vbl2/report.json --previous-base-url http://127.0.0.1:18312 --control-dir C:/df/work/s3-b2-control --heavy --ui --ui-out C:/df/work/s3-b2-ui --out C:/df/work/s3-b2-out/own-r1.json
```
