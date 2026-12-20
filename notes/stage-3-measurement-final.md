# Stage 3 final baseline measurement (Work Item 3 takeover)

All figures come from full-size validation quarters (300 deployments, 20 teams, 100 packages,
3,000 releases, 600 advisories, 180 days), seeds `stage2-validation-0..16`, one case per named
kind, paired against the Stage 3 starting policy. Raw output stays under `C:\df\work`, outside
this repository. The held-out split was **not** run.

## Tool repair

`notes/checks/stage3_loss.py::_add_bundles` previously posted a second release of a version the
generator had already released (`409 already_released`, §6 of stage-1.md) in the
`requires-shared` and `requires-staggered` kinds. The retained repair posts each
(ecosystem, package, version) once and drops a later duplicate base row. Verification:
`python notes/checks/stage3_loss.py self-test` PASS; generation of cases 14/15/16 has zero
duplicate release posts and zero `unknown_release` deploy references; cases 15 and 16 now play
to completion at full size.

## Paired comparison, 17 named kinds

Source `C:\df\work\s3-loss-validation-final17.json`. Cases 0–2 are single-client attribution
runs (`s3-loss-cases/attr-*`), cases 3–13 are the Builder batch (`s3-loss-reserve2/case-*`),
case 14 uses the 5 s client-timeout run (`s3-clean/case-14-t5.json`) because the stated 1 s
client limit is breached (see below), and cases 15/16 plus clean reruns of 9/12 are
`s3-clean/case-*`. Cases 9 and 12 reproduce the Builder batch loss values exactly.

- Cases: 17, valid 17, broken 0 under the widened client timeout; at the stated 1 s client
  timeout case 14 is BROKEN (`POST /plans` timeout).
- Mean difference (starting policy − candidate): **905,577,505.765**.
- Standard error: **111,808,996.927**; mean > 2 × SE (223,617,993.854).
- Mean with the best case left out: **866,918,263.625** (best case `yanks-freezes-validation-12`).
- Largest single candidate loss: **3,492,801,140** (`null-ranges`).
- Regressions (candidate loss > starting policy loss): **none**. Every by-kind mean difference
  is positive; all 17 kinds are represented.
- Overall slowest response: **2.586 s** (`POST /releases`, case 12).

By-kind mean differences: mixed 1,134,142,921; publication-open 222,307; scan-open 93,707;
close-reopen 919,154,316; severity-bands 373,861,021; exploited-mid 1,151,527,792;
windows-change 1,178,367,732; token-rotation 970,175,750; null-ranges 380,984,809;
max-volume 1,402,662,149; zero-slots 904,170,904; max-slots 1,321,596,468;
yanks-freezes 1,524,125,380; ecosystem-orders 1,074,102,585; requires 1,027,511,585;
requires-shared 1,281,480,270; requires-staggered 750,637,902.

## Endpoint attribution and the deciding requirement

The service was built fresh from `stage-3/Dockerfile` and started with the grader's limits
(`--cpus 2 --memory 3g -e PORT=8080`), one client, sequential requests over the full 180 days,
timing every request. Normal endpoints have a 1 s limit; `POST /_test/reset` and
`POST /_test/import` have 10 s.

| Endpoint | Max observed | Case | Limit |
|---|---:|---:|---:|
| `POST /releases` | 2.586 s | 12 | 1 s |
| `POST /plans` | 1.622 s | 14 | 1 s |
| `GET /deployments/{id}` (`as_of`) | 1.408 s | 9 | 1 s |
| `POST /_test/reset` | 0.649 s | 6 | 10 s |

At the stated 1 s client timeout, `POST /plans` raised `TimeoutError: timed out` on a pristine
container at 1.005 s and again on a second pristine container at 1.011 s (raw
`s3-clean/case-14.json`, `case-14-repeat.json`). The stock client omits a timed-out call from
`slowest`, which is why the earlier batch reported 0.868 s; the diagnostic wrapper records the
failed endpoint and elapsed time.

Requirement (`C:\df\spec\stage-1.md:52`, continued into Stage 3):

> `| Per-request timeout | 1 s (10 s for POST /_test/reset and POST /_test/import) |`

A normal endpoint over half the 1 s limit at full volume is a BLOCKED. The observed normal
responses are over the full limit, so the baseline verdict is BLOCKED despite the loss gain.
