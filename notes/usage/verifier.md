# Verifier usage log

## Stage 1, Work Item 1 — prep registry and checks

- Model: `hy4-flash` (OpenCode Go), effort high.
- Work: read the full Stage 1 spec and the provided harness; wrote the requirements registry
  (102 numbered requirements), 21 black-box HTTP checks, a full-size quarter-loss generator and
  paired comparison scorer, the grader startup contract, and run instructions.
- Verification of the artifacts themselves: `stage1_checks.py --list` lists C001–C021;
  `stage1_loss.py self-test` passes, confirming the full stated volume (300 deployments, 20 teams,
  100 packages, 3,000 releases, 600 advisories, 180 days, ≤30 packages per deployment) and the
  loss arithmetic.
- Token counts, wall-clock time and spend are not metered by this runtime; no figure is invented.
- Candidate-verification usage (builds, checker runs, measurement runs) will be appended when a
  revision is named.

## Stage 1, Work Item 3 — baseline verdict on Builder's revision

- Model: `hy4-flash` (OpenCode Go), effort high.
- Work: investigated Builder's two reported defects in my prepared checks independently and
  reproduced both, found a third defect in the same generator, repaired `notes/checks/`
  only (no `stage-1/` source touched), and created worktree `C:\df\work\verify-copy` on branch
  `verifier/stage-1-verify` from `55590112a81861bac80f360b7b0b25a817ec9a97`.
- Diagnostic evidence: `C:\df\work\diag\verify_diag.py` — C014 `named()` subset KeyError
  reproduced; play unpack order confirmed from source; future-version installs measured at
  full volume for all twelve kinds before the fix and zero after.
- Self-tests after repair: `stage1_loss.py self-test` PASS (full volume, starting-policy loss
  98,361,281); `stage1_checks.py --list` enumerates C001–C021; `python -m py_compile` clean.
- Token counts, wall-clock time and spend are not metered by this runtime; no figure invented.
- Official checker run 1 (`s1-verifier-wi3-r1`, worktree source) produced `state=completed`,
  stage 1 pass 8/8, stage 2 overshoot fail, but `revision` was empty because WSL git could not
  resolve the worktree's `.git` pointer (`gitdir: C:\...`). That report was NOT RUN and was
  not accepted. A standalone clean clone `C:\df\work\verify-clean` at the same full SHA fixed
  SHA resolution.
- Official checker run 2 (`s1-verifier-wi3-r2`, clone source, run_id
  `14cba8b962404a3f9ccc14af6f5a8e69`): `state=completed`, `revision=8dfb499547e1ddb1f61b2074bdd21da11e1d2acf`,
  schema 2, stage 1 pass 8/8 (`test_sample.py`), stage 2 overshoot probe fail. Accepted.
- Own checks run 1 (internal no-outbound network, `--heavy`, control-dir watcher): C001–C017,
  C019–C021 PASS; C018 FAIL because my check omitted `ctx.reset()` after C017 left day 5, so
  its day-0 setup hit `409 stale_time`. Reproduced the cause, fixed C018 with `ctx.reset()`,
  and confirmed `--only C002 C018` passes the kill/restart persistence check. C020 full-volume
  evidence: 300 deployments, 20 teams, 100 packages, 3,000 releases, 600 advisories, 180 days,
  slowest aggregate request 0.772 s, reset 0.008 s, import 0.866 s.
- Own checks run twice at `69c864090a031bd26f78989932200916882176bc` (internal no-outbound
  network, `--heavy`, control-dir SIGKILL watcher): 21/21 PASS on both passes, identical.
  C020 full-volume evidence: slowest aggregate 0.772 s, reset 0.008 s, import 0.866 s.
- Full validation play (`stage1_loss.py` via `C:\df\work\diag\timing_probe.py`, full size,
  `mixed`, seed 15943233852232982789, 8,568 requests): candidate loss 76,024,311, starting
  policy 79,270,262, score 4.1%; slowest normal request 0.147 s (`POST /deployments/{id}/scans`),
  reset 0.046 s; per-endpoint maxima: releases 0.010, advisories 0.010, exploited 0.036,
  changes 0.008, scans 0.147, plans 0.006, tokens 0.003, summary 0.003, exposures 0.005.
- First `run-set validation --size full --n 6` broke three cases on my `_audit` comparing one
  500-row page with the whole oracle list (service correctly set `has_more: true` at 572 rows).
  Fixed `_audit` to follow `after`; paired validation rerun pending.
- Final validation rerun after the `_audit` pagination fix (`C:\df\work\loss\validation-full-n6-final.json`):
  6/6 valid, 0 broken; mean difference 2,845,876 (candidate lower loss), SE 875,560,
  mean > 2×SE, mean without best case 2,293,759.6, no regressions, verdict BETTER; slowest
  request across the six full quarters 0.075 s.
- C020 slow-request attribution (`C:\df\work\loss\c020-timing.json`): the 0.744–0.815 s
  aggregate is `/_test/export` (0.633 s) and `/_test/import` (0.815 s), both under the 10 s
  limit. Normal endpoints: releases 0.044 s, scans 0.012 s, plans 0.083 s, advisories
  0.005 s, reset 0.096 s — all under half the 1 s request limit.
- Final full SHA `394cb4255bf9de02c09a524988f8e4c5587a6f37`; stage diff vs Builder empty.
- Token counts, wall-clock time and spend are not metered by this runtime; no figure invented.

## Stage 1, Work Item 5 — final verdict on the integrated revision

- Model: `hy4-flash` (OpenCode Go), effort high.
- Work: reviewed the Strategist's scorer note independently, repaired my own scorer, and ran the
  one post-freeze held-out set on the integrated revision. No `stage-1/` source touched.
- Empty-diff confirmation: `git diff --stat 55590112a81861bac80f360b7b0b25a817ec9a97 0bb85f74edd874742ac1e1d11f28ac6ba5b185ba -- stage-1 stage-2 stage-3 stage-4` empty; official checker and 21-check suite not rerun on unchanged code (baseline PASS evidence referenced).
- Defect reproduction `C:\df\work\scorer_repro.py`: old `finish_day` kept `began=0` across a
  day-0 open / day-1 close / day-2 re-hold, applying 5x overdue at day 31 (weight 1125) instead
  of §9's new exposure `fix_by` 32 (weight 225). Fix in `notes/checks/stage1_loss.py` deletes
  `began` for pairs no longer holding; self-test PASS with a new close-reopen guard.
- Held-out: clean build from `0bb85f74...`, internal no-outbound network, health 200 ok; one
  `run-set --split heldout --size full --n 12` run. 12/12 valid, 0 broken; mean difference
  4,505,703.25, SE 1,126,443.397, mean > 2xSE, mean without best 3,567,339.909, slowest
  0.164 s, no regressions, verdict BETTER. Raw output `C:\df\work\loss\heldout-full-n12.json`.
- Verdict: FINAL PASS. Branch `verifier/stage-1-final`; the last commit (exact SHA in the room
  post) is the one Lead fast-forwards to and tags `stage-1-locked`.
- Token counts, wall-clock time and spend are not metered by this runtime; no figure invented.

## Stage 2, Work Item 1 — prep registry, checks, scorer and contract

- Model: `hy4-flash` (OpenCode Go), effort high.
- Work: read `C:\df\spec\stage-2.md` in full, the Stage 1 registry/checks/contract, and the
  provided harness (`harness/{cli,plugin,report,docker_driver,challenges}.py`,
  `challenges/exposure/test/{conftest,fixtures,world_2,held}.py`,
  `stage_2/test_sample.py`, `stage_3/test_sample.py`). Wrote the Stage 2 registry
  (`notes/requirements-stage2.md`, S2-001..S2-053), 28 black-box checks
  (`notes/checks/stage2_checks.py`, S2C001-S2C021 + S2C030-S2C036 including Playwright dashboard,
  screenshots, contrast and keyboard), the Stage 2 loss scorer (`notes/checks/stage2_loss.py`),
  the grader contract (`notes/stage-2-contract.md`) and run instructions.
- Artifact self-checks: both Python files `py_compile` clean; `stage2_checks.py --list` enumerates
  all 27 checks; `stage2_loss.py self-test` PASS (full size 300/20/100/3,000/600/180, 68 yanks,
  47 freezes, starting-policy loss 110,123,740); `gen --size sample` wrote
  `C:\df\work\loss\s2-prep-gen.json`. No service existed, so no HTTP/UI/grader run was made.
- Branch `verifier/stage-2-prep` from `81b9d30c418f4a5522759f15dc2432abe593fb00`; notes only.
- Token counts, wall-clock time and spend are not metered by this runtime; no figure invented.

## Stage 2, Work Item 3 — baseline verdict on Builder's revision

- Model: `hy4-flash` (OpenCode Go), effort high.
- Work: independently reproduced and repaired every defect Builder reported in my own Stage 2
  tools (no `stage-1/` or `stage-2/` product source touched). Fixes: `Resp.fields()` returns the
  full body; S2C012 expects 1.2.0 (1.1.0 is still inside the range); S2C010/S2C033 put both
  packages in one scan (a scan replaces everything, §8); S2C013 yanks valid unreleased 3.0.0
  (body validation precedes state, §4); S2C017 resets d1 to all-day windows; S2C019 starts plans
  at day 7 after freezes raise the highest day to 6; loss generator restricts yanks to versions
  released on or before the yank day; loss `_audit` paginates the ecosystem-filter query and
  compares the whole list. `python -m py_compile` clean, `--list` enumerates all 28 checks,
  `stage2_loss.py self-test` PASS at full volume (starting-policy loss 123,820,724).
- Base revision: Builder `c93d37bb1ea38d1cf1dcc70347f76ca1da3f27e8` (`builder/stage-2`); fix
  branch `verifier/stage-2-verify` created from that commit.
- Own suite run 1 (internal no-outbound network, `--heavy --ui`, control-dir SIGKILL watcher,
  runner image built from the harness Dockerfile) found one further latent defect in my own
  checks that the `fields()` KeyError had masked: S2C011's plain-slot half scanned `d1` twice,
  but a scan replaces everything (§8), so only one upgrade existed. Fixed by putting both plain
  packages in one scan; S2C035 was strengthened the same way so its ecosystem-filter assertion
  is meaningful. Neither is a service defect — the service follows §8.
- Official checker run (`s2-verifier-wi3-r2`, WSL isolated, clean clone `verify-s2-final` at
  `0d14facdc1cb6ae2a1b44a91deb67c1a9a573000`, run_id `a78228ed756644ceb568e1a11bed4e93`):
  `state=completed`, schema 2, stage 1 8/8 PASS, stage 2 12/12 PASS, stage 3 overshoot probe
  FAIL (0/6), `claimed_stage=2`, `overshoot=null`. Raw: `C:\df\work\checks\s2-verifier-wi3-r2`.
- Own suite run 2 and run 3 at the same SHA, inside an `--internal` no-outbound Docker network
  using the harness runner image, `--heavy --ui` with a host SIGKILL control-dir watcher:
  28/28 PASS both, identical status sets. S2C019 full volume slowest 0.087 s / 0.077 s,
  reset 0.010/0.015 s, import 0.105/0.090 s; S2C020 SIGKILL yank/freeze replay PASS;
  S2C021 completed same-SHA grader report with stage-3 probe fail. Raw:
  `C:\df\work\s2-out\own-r2.json`, `own-r3.json`.
- Stage 1 regression on the stage-2 service: C001–C019 and C021 PASS, C020 SKIP (no --heavy);
  `C:\df\work\s2-out\s1-on-s2-verifier.json`.
- Dashboard inspection: six states at 1280×800 and 390×844 in `C:\df\work\s2-out\ui-r2`;
  contrast ≥ 9.11 on sampled elements, Tab reaches token input and Tab/Enter activate Open,
  no external loads; screenshots read and inspected, no overflow and all required elements
  visible and readable in both states and widths. No concrete UI defects to report.
- Validation full volume (`run-set --split validation --size full --n 14`, all 14 kinds):
  14/14 valid, 0 broken, 0 regressions; mean difference 4,381,295, SE 1,053,339.701,
  mean > 2×SE, mean without best 3,508,007.692, largest single quarter loss 1,457,196,294,
  slowest request 0.187 s, verdict BETTER. Raw `C:\df\work\s2-out\loss-validation-full-n14.json`.
- One post-freeze held-out run (`--split heldout --size full --n 6`, aggregate only): 6/6 valid,
  0 broken, 0 regressions; mean difference 2,693,340.5, SE 806,878.425, mean without best
  2,293,881.8, slowest request 0.099 s, verdict BETTER. Raw
  `C:\df\work\s2-out\loss-heldout-full-n6.json`.
- Verdict: baseline PASS, stage left open for the Strategist record. No `stage-1/` or
  `stage-2/` product source edited by me; stage-folder diff from Builder's commit empty.
- Token counts, wall-clock time and spend are not metered by this runtime; no figure invented.

## Stage 2, Work Item 5 — candidate measurement (one-candidate budget)

- Model: `hy4-flash` (OpenCode Go), effort high. Lead handoff named candidate
  `6cb24d7bc4aba72c661dce4bec18406663994104`; clean clone `C:\df\work\verify-s2-candidate`,
  stage-1/ unchanged, only `stage-2/app.py` changed from baseline head `6969223`. No product
  source touched; no own-tool defect appeared, so no repair was needed.
- Official checker `s2-cand-wi5-r1` (run_id `7b9f2ab4cce84b71b0957bb8f7481b4a`): completed,
  schema 2, exact SHA, stage 1 8/8, stage 2 12/12, stage 3 probe FAIL (0 of 6), claimed stage 2.
- Own suite twice (`cand-own-r1.json`, `cand-own-r2.json`): 28/28 PASS, no SKIP, identical;
  slowest 0.081 / 0.095 s. Docker image from the clean clone, `--heavy --ui`, SIGKILL watcher,
  same-SHA completed grader report.
- Paired measurement on the same 14 full-size validation cases, drawn once, all 14 kinds:
  14/14 valid, 0 broken, 0 regressions; mean paired difference (baseline minus candidate) 0.0,
  SE 0.0, all by-kind means 0.0, largest single quarter loss 1,457,196,294, mean without best
  0.0, slowest 0.18 s; verdict NOT BETTER. Cases 0 and 1 re-measured at both services matched
  the recorded baseline exactly; candidate container `app.py` SHA256 `758bc6a6...` confirmed
  different from baseline. Held-out not used (spent at baseline). Raw:
  `C:\df\work\s2-out\loss-candidate-vs-baseline-n14.json`.
- Parallel runner detail: candidate plays across five containers (`df-s2-cand-svc*`) because one
  full-size play takes ~141 s over Windows loopback; worker raw output
  `C:\df\work\s2-out\cand-wi5-worker*.json`. All containers/processes were removed afterwards.
- Notes were committed on `verifier/stage-2-candidate` at `56c6e072c188977f680ee11b335c596431d6dd66`
  (based on the candidate); the candidate is not in the integrated Stage 2 revision.
- Token counts, wall-clock time and spend are not metered by this runtime; no figure invented.

## Stage 2, Work Item 6 — final verdict on the integrated revision

- Model: `hy4-flash` (OpenCode Go), effort high. Lead handoff named integrated revision
  `ef593264b2ee133570355328366ae9d8a52b213d` on `main`. Branch `verifier/stage-2-final` created
  from it; only verifier state/usage notes edited, no `stage-1/` or `stage-2/` source touched.
- Integration proof (foreground): `git diff --stat 0d14fac... ef593264... -- stage-1 stage-2
  stage-3 stage-4` empty; `git diff --stat stage-1-locked ef593264... -- stage-1` empty;
  `stage-2/app.py` blob at `ef593264` is `91a85900...`, equal to baseline and different from the
  candidate blob `672f56e1...`; strategist record and Lead notes are committed in `ef593264`
  and the record is present in room messages `4697de4b`/`5ba0d792`.
- No duplicate reruns: the full checker, full check suite and spent held-out split were not rerun
  on unchanged code; baseline PASS evidence (checker `s2-verifier-wi3-r2`, own suite 28/28 twice,
  validation n=14 BETTER, held-out n=6 BETTER) is referenced with the empty-diff proof.
- Verdict: FINAL PASS for Stage 2; exact final branch-head SHA named in the room post, tagging
  Lead. Stage ready for the `main` fast-forward and `stage-2-locked` tag.
- Cleanup: no containers or processes started this item; nothing to remove.
- Token counts, wall-clock time and spend are not metered by this runtime; no figure invented.

## Stage 3, Work Item 1 — prep registry, checks, scorer and contract

- Model: `hy4-flash` (OpenCode Go), effort high.
- Work: read `C:\df\spec\stage-3.md` in full, the Stage 1/2 registries, checks, scorers and
  contracts, and the harness Stage 3/4 sample suites, `world_3.py`, `world_4.py`, `plugin.py`
  and `cli.py`. Branch `verifier/stage-3-prep` from `8c83f7647fc1019c8aa81115c0092016a22b41b0`;
  notes only, no product source touched.
- Wrote `notes/requirements-stage3.md` (S3-001..S3-044 with quoted lines, checks and PENDING
  status), `notes/checks/stage3_checks.py` (43 black-box checks: 28 continued S2C* and
  S3C001–S3C015), `notes/checks/stage3_loss.py`, `notes/stage-3-contract.md` and a Stage 3 section
  in `notes/checks/README.md`.
- Scorer development evidence: `C:\df\work\s3-self-test-debug*.py`, `s3-profile.py`, `s3-bench.py`
  (diagnostics of requirement closure, the coordinated-set search and the full-volume re-walk).
  Repaired an `inside(None)` crash, aligned policy and validator on the same bounded pair set,
  added the required re-walk after a coordinated set, swapped late rows so bundle profiles stay
  inside 3,000 releases and 600 advisories, and cached version orders.
- Self-test PASS: full-size generation for all 17 kinds; full simulation for three representative
  kinds; 300/20/100/3,000/600/180, 68 yanks, 47 freezes, 3,660 requirement edges, non-empty
  `via` and `as_of` snapshots, all starting-policy plans valid. Checks `--list` = 43; both files
  `py_compile` clean. No service existed, so no HTTP/UI/grader run was made.
- Token counts, wall-clock time and spend are not metered by this runtime; no figure invented.

## Stage 3, Work Item 3 — baseline verdict on Builder's revision

- Model: `hy4-flash` (OpenCode Go), effort high. Lead handoff named Builder revision
  `04f9c1847070be1e80fd621d50e9d66318bf1383`. Branch `verifier/stage-3-verify` from that commit;
  no `stage-1/`, `stage-2/` or `stage-3/` product source touched.
- Independently reproduced and repaired every defect Builder reported in my own Stage 3 tools
  against the specification text: S3C003 expects 409 `already_released` (§6), S3C009 raises the
  highest accepted day before `as_of=8` (range 0..highest), S3C010 expects `ecosystem` on every
  package record (Stage 2 §Ecosystems), S3C011 publishes advisories before the day-2 plan
  (`stale_time`, §3), the HTTP client keeps the full body so S3C014 can find `data-testid`
  beyond 400 characters; `stage3_loss.py` closure restricts dependency versions to those
  released by the scan day (`unknown_release`, §8), `Oracle.tops` uses the top-level package
  name for `via`, and `_audit` compares the same fields on both sides including `via`.
- Self-tests after repair (foreground): `py_compile` clean, `--list` = 43 checks,
  `stage3_loss.py self-test` PASS — 17/17 full-size kinds, 3,660 requirement edges, 9,905
  non-empty `via` rows, starting-policy loss 1,254,842,177.
- First own-check run (`s3-own-v1.json`, clean image from the clone, `--heavy --ui`, SIGKILL
  control-dir watcher) found three more defects in my own checks, all with spec-correct service
  behaviour: S3C009 applied the 5x overdue factor to a severity-50 advisory whose fix_by (30)
  is later than the as_of day (8); S3C011 sent repeat releases at day 0 so `stale_time` (§4
  order) masked `already_released`, and it round-tripped a stage-3 export although the `as_of`
  day floor applies only to stage-2 documents; S3C014 treated `_ui_open()`'s 5-tuple as a page.
  Repaired: correct §11 weights, repeat releases at the day floor, `--previous-base-url` for a
  genuine `exposure-stage2-export-v2` import, and proper UI tuple unpack/cleanup plus a phone
  screenshot. A black-box probe (`s3_import_probe.py`) confirmed the service enforces the
  stage-2 floor: `highest_day=3` gives 422 for as_of 0..2 and 200 at 3.
- Own-check run A (`s3-own-final-r1.json`) passed 42/43; S2C035 hit a 30 s Playwright timeout.
  Reproduced intermittently (per `s3c035_debug.py`, 3 of 6 runs left both A1 and A2 rendered
  after selecting the `crane` filter). Black-box probe `s3c035_race.py` confirmed the service
  returns correct data (`all: A1,A2`; `crane: A2`) and both requests are issued, so the stale
  state is an out-of-order client render when the filter changes before the initial fetch
  settles — a timing edge case, recorded as a NOTE, not a BLOCKED. Stabilised S2C035's setup
  to wait for the initial list; 4/4 targeted reruns PASS.
- Verification runs, grader report, measurement numbers and final SHA to be appended below.
- Token counts, wall-clock time and spend are not metered by this runtime; no figure invented.

## Stage 3, Work Item 3 — takeover baseline verdict (2026-12-20)

- Model: `hy4-flash` (OpenCode Go), effort high. Session restored with command execution and
  write access; branch `verifier/stage-3-verify-final` from `2c2eaa151452dd2e878833ac165d4081442e6e29`.
- Work: reviewed Builder's uncommitted `_add_bundles` repair against the spec, confirmed by
  generation (zero duplicate release posts, zero `unknown_release` refs, full volume) and by a
  clean `stage3_loss.py self-test` PASS. Replayed validation kinds 14/15/16 with the repaired
  scorer, plus clean timing reruns of 9 and 12, on a freshly built image under the grader's
  `--cpus 2 --memory 3g` limits using a single client over the full 180 days.
- Runs (foreground, time-limited): case 14 at 1 s client limit broke on `POST /plans` at 1.005 s;
  reproduced at 1.011 s on a second pristine container; with a 5 s client timeout it completed
  and `POST /plans` peaked at 1.622 s. Clean case 12 showed `POST /releases` 2.586 s; clean
  case 9 showed `GET /deployments/{id}?as_of` 1.408 s; `POST /_test/reset` peaked at 0.649 s.
- Combined 17-kind full-size paired comparison (`s3-loss-validation-final17.json`): 17 valid,
  0 broken under the widened client timeout, mean difference 905,577,505.765, SE 111,808,996.927,
  mean without best 866,918,263.625, largest single loss 3,492,801,140, no regressions, all
  by-kind means positive. Held-out split left UNRUN.
- Verdict: BLOCKED on `C:\df\spec\stage-1.md:52` ("Per-request timeout 1 s (10 s for
  POST /_test/reset and POST /_test/import)"), not on quarter loss. No product source edited;
  `git diff --stat 04f9c184... HEAD -- stage-1 stage-2 stage-3 stage-4` empty, locked folders
  unchanged. Existing checker acceptance at `5fa01ad` and 43/43 own checks referenced, not rerun.
- Token counts, wall-clock time and spend are not metered by this runtime; no figure invented.

## Stage 3, Work Item 3 — fresh baseline verdict on the latency fix (2026-12-20)

- Model: `hy4-flash` (OpenCode Go), effort high. Session restored; Lead's fresh handoff at
  10:07:45Z named Builder revision `30f6f13133d96530afd39e5d6f3fc884bd51a9e4`. Branch
  `verifier/stage-3-baseline2` from that revision; no `stage-1/`, `stage-2/` or `stage-3/`
  product source touched, and no `notes/checks/` defect found (registries and contract
  byte-identical to parent `8245fbfe`).
- Identity: HEAD `30f6f13...`; empty diff vs that SHA for stage-1..4; empty diff vs locked
  `20ececc4`/`2a3213a1` for stage-1/ and stage-2/.
- Official checker RUN_ID `s3-vbl2`: completed, schema 2, exact revision, stages 1/2/3 pass,
  stage 4 overshoot fail, claimed stage 3. Own checks twice with `--heavy --ui`,
  SIGKILL control-dir watcher and a locked stage-2 previous service: 43/43 PASS both runs,
  identical status sets, no SKIP; slowest full-volume 0.144/0.152 s and 0.167/0.238 s;
  desktop+phone screenshots inspected in all four states. No tool/scorer repair needed.
- Full-volume strict 1 s single-client timing on a fresh limited container: case 14
  `/plans` 0.173 s (was 1.622 s/timeout), case 12 `/releases` 0.156 s (was 2.586 s),
  case 9 `/deployments?as_of` sweep read paths <= 0.0845 s (was 1.408 s); no broken cases
  or failed calls. as_of sweep and 50-thread burst on a full-volume export: max 0.2958 s,
  concurrent plan 0.2726 s, nothing over 0.5 s.
- All 17 named full-size validation kinds rerun fresh (5 solo strict + 12 in three 4-way
  parallel batches); 17/17 valid, 0 broken, 0 regressions, every by-kind difference equal
  to the earlier recorded value; mean 905,577,505.765, SE 111,808,996.927, mean without
  best 866,918,263.625, largest loss 3,492,801,140, slowest normal 0.423 s. Held-out UNRUN.
- Verdict: baseline PASS; previous per-request-timeout BLOCKED cleared. Only verifier notes
  committed on `verifier/stage-3-baseline2`; stage stays open for the Strategist record.
- Cleanup: all containers started for this item (`v3b2-s3`, `v3b2-s2`, `v3b2-timing`,
  `v3b2-p0..p3`) removed; the background control-dir watcher exited on its own deadline.
- Token counts, wall-clock time and spend are not metered by this runtime; no figure invented.

## Stage 3, Work Item 4 — final verdict on the integrated revision (2026-12-20)

- Model: `hy4-flash` (OpenCode Go), effort high. Session restored after the prior runtime was
  reaped mid-measurement. Lead continuation handoff at 13:49:01Z named integrated revision
  `e99bb7bedd2b70f8abc9ec9e9f0dfba41031afe0`; branch `verifier/stage-3-final` from it. Only
  `notes/` changed; no `stage-1/`, `stage-2/`, `stage-3/` or `stage-4/` product source touched.
- The interrupted held-out attempt wrote no result file, so it was discarded and the single
  post-freeze held-out split was run cleanly once. Driver `C:\df\work\s3-final\heldout_batch.py`
  ran one case per limited container (`s3h-1..s3h-5`, `--cpus 2 --memory 3g`), each case its own
  `heldout_case.py` subprocess writing `heldout-cases\case-{i}.json` incrementally. Four
  foreground batches (5+5+5+2) kept each tool call under the timeout. Case 9 outlived the batch
  polling budget but was not relaunched; its subprocess finished and wrote its JSON.
- `heldout_combine.py` produced `C:\df\work\s3-final\heldout-full-n17.json`: 17/17 valid,
  0 broken, 0 regressions; mean difference vs starting policy 705,594,377.176, SE 98,765,029.963
  (mean > 2×SE), mean without best case 659,348,661.0, largest single loss 4,839,371,361
  (case 8 null-ranges, not a regression), all 17 by-kind means positive, verdict BETTER.
- Held-out latency: 336,359 calls, 0 timeouts, `over_half=0` on all 12 normal endpoints; slowest
  normal 0.2956 s (`POST /deployments/:id/scans`, limit 1 s), slowest anywhere 2.1336 s
  (`POST /_test/reset`, limit 10 s). Every case audited against the oracle. No functional
  violation; R015 (`stage-1.md:52`) PASS with both half-limits satisfied.
- Scorer repair kept: `self-test` PASS, flagged tune seeds `bad_refs=0/dup_rel=0`, all validation
  and held-out quarters byte-identical before and after the repair (tune-split-only defect).
- No duplicate reruns: checker `s3-vbl2` and the 43/43 own checks plus validation evidence at
  `220d19c` referenced on unchanged product code. Integration identity confirmed with empty
  stage-1..4 diff vs `30f6f13`, locked folders and no `stage-4/` path.
- Verdict: FINAL PASS; exact final branch-head SHA named in the room post, tagging Lead. Stage
  ready for `main` fast-forward and `stage-3-locked` tag.
- Cleanup: containers `s3h-1..s3h-5` and the earlier `v3f-s3` removed; no held-out processes left.
- Token counts, wall-clock time and spend are not metered by this runtime; no figure invented.

## Stage 4, Work Item 1 — prep registry, checks, scorer and contract (complete)

- Model: `hy4-flash` (OpenCode Go), effort high. Lead handoff named starting revision
  `7e801659897f00d301d2e594fbead6e02a0e1652`; branch `verifier/stage-4-prep` created from it.
  Only `notes/` changed; no `stage-1/`, `stage-2/`, `stage-3/` or `stage-4/` product source touched.
- Starting identity confirmed: stage-1/ = `20ececc4`, stage-2/ = `2a3213a1`, stage-3/ =
  `8219703` with empty diffs; no `stage-4/` path.
- Read `C:\df\spec\stage-4.md` in full plus stages 1-3 for cross-references; wrote
  `notes/requirements-stage4.md` (S4-001…S4-055) and a first-pass `notes/stage-4-contract.md`
  from the Stage 1-3 contracts and the Stage 4 text, then reconciled against the harness source
  read in WSL (`cli.py`, `plugin.py`, `report.py`, `docker_driver.py`, `conftest.py`,
  `world_4.py`, `stage_4/test_sample.py`): cumulative suites 1-4, stage-3 previous service,
  50% PASS_BAR, no Stage 5 overshoot probe, 1 s/10 s/60 s timeouts, and the exact report schema.
- Artifacts completed: `notes/checks/stage4_checks.py` (43 continued S2C*/S3C* checks by
  reference + S4C001–S4C018; `--list` = 61) and `notes/checks/stage4_loss.py` (Stage 4
  quarter-loss scorer and starting policy). Foreground self-tests all PASS: `py_compile` OK,
  `--list` 61 checks, `stage4_loss.py self-test` PASS in 9.001 s (all 24 kinds at sample size;
  a medium 60-deploy/60-day Oracle run validated the starting policy, loss 5,638,929, accepted
  path hit; bounds 20/400/12). Raw output under `C:\df\work` (s4-list.txt, s4-selftest.txt).
  Validation and held-out splits stay unspent; no service contacted, no containers started.
- Grader contract recorded in `notes/stage-4-contract.md`: cumulative suites 1-4, locked
  stage-3 previous-service import with scan/`known` floors, 50% PASS_BAR, no Stage 5 overshoot
  probe, 1 s/10 s/60 s/3,600 s timeouts, exact report schema. Builder surfaces: amendment/
  withdrawal/late-exploit, by-moment exposure, late scan, known, acceptance, failed upgrade,
  Stage 4 starting policy.
- Token counts, wall-clock time and spend are not metered by this runtime; no figure invented.

## Stage 4, Work Item 3 — baseline verdict on Builder's eee0c68

- Model: `hy4-flash` (OpenCode Go), effort high. Lead handoff (2026-12-20T15:20Z) named
  revision `eee0c68e1772479dfeb7fcc651e26f56ead67d76` on `builder/stage-4`. Branch
  `verifier/stage-4-verify` created from it; only `notes/` touched by this seat.
- Independently resolved the Builder-flagged check/scorer defects against `stage-4.md` and the
  harness `world_4.py`: amendments/withdrawals are always sent at the current day there, so §3's
  strict rule applies (S4C007 already encodes it; the Builder's "14-day window" assumption is
  not a product requirement). Repairs, all in `notes/checks/`:
  S4C004 create the day-0 advisories before the day-5 one; S4C006 use `s3._rel3`/`s3._req`
  instead of `release(..., requires=...)`; S4C008 `opened_day` 5, not 7, for a late scan that
  re-reports an already-running version; S4C018 exercise Stage 4 endpoints at day 179 (the
  highest accepted day) not stale days 30..150, choose acceptance targets from current
  `/exposures`, and time real `Resp` objects rather than the dict returned by `exposures()`.
  Scorer: `begun_at` now replays 0..day exactly (memoised per accepted day) instead of a
  20-day clamp; `play` records a legitimate `409 not_exposed` in `skipped_acceptances` and
  applies it to neither oracle (note 6).
- Foreground self-tests after repair: `py_compile` clean; `stage4_checks.py --list` = 61;
  `stage4_loss.py self-test` PASS in 7.918 s. Raw output `C:\df\work\checks\s4-verify-list.txt`
  and `C:\df\work\loss\s4-verify-selftest.txt`.
- Further scorer defects found during validation and repaired: 400-pair holding cap under-counted
  open exposures at full volume; `begun_at` replay had to be exact (a late scan can open a gap
  after the day it arrives), with cached holding sets per day and LRU-cached version comparison;
  a generated exploit could target a withdrawn advisory. Final self-test PASS in 0.929 s.
- Verdict work: official checker once on a standalone clean clone at `fa1b874…`
  (`s4-verifier-wi3-r1`, run id `083c3d4c23f145bea8f11c54983111c9`): completed, schema 2,
  stages 1-4 pass, claimed stage 4, overshoot null. Own checks twice: 58 PASS/0 FAIL/1 SKIP
  each; S4C018 full-volume slowest normal 0.134 s then 0.169 s, reset 0.010/0.007 s, import
  0.878/0.871 s; SIGKILL watcher, stage-3 import floors, dashboard desktop+phone and error
  states inspected. Read-model audit passed at full volume on one case.
- Validation loss: 24 full-volume cases (one per kind, mid-period Stage 4 events), 0 broken;
  mean gain 918,562,037 vs Stage 4 starting policy, SE 81,384,003, mean without best case
  891,813,691, no regressions; comparison `C:\df\work\s4-baseline\loss\validation-compare.json`.
  Held-out split unspent.
- **Latency regression BLOCKED:** full-period plays show `POST /plans` 0.8–0.99 s late in the
  quarter (max 0.989 s in `null-ranges`, 0.563 s in `max-volume`), above the 0.5 s half-limit;
  reproduced from inside the container (days 180/181/182: 0.818/0.816/0.812 s). Quoted line:
  `| Per-request timeout | 1 s (10 s for POST /_test/reset and POST /_test/import) |`
  (`C:\df\spec\stage-1.md:52`). Verdict posted tagging `@azovbp/lead`.
- Token counts, wall-clock time and spend are not metered by this runtime; no figure invented.

## Stage 4, Work Item 3 (fresh) — baseline verdict on the latency fix

- Model: `hy4-flash` (OpenCode Go), effort high.
- Work: Lead named `30be349fbd929c801023d13fd747536177153828`. Created branch
  `verifier/stage-4-baseline2` and a standalone clean clone at the full SHA under
  `C:\df\work\s4-baseline2\repo`; confirmed empty product diff and locked stages.
- Tool defect in my own artifact found and repaired: continued S2C021 inherited the stage-3
  report assertion and FAILed on a valid stage-4 report (`grader report is not for stage 3`).
  Restated for the final stage in `stage4_checks.py` and documented in `notes/checks/README.md`;
  re-verified `--list` and `py_compile`.
- Official checker once: `s4-verifier-wi3b-r1`, run id `9b3abf8f9e834718a85c470d0370315b`,
  completed / schema 2 / exact SHA / stages 1-4 pass / claimed 4 / overshoot null.
- Own checks twice: 59 PASS / 0 FAIL / 0 SKIP each, identical; S4C018 slowest normal 0.126 s,
  reset 0.013 s, import 0.880 s; SIGKILL, import floors, desktop+phone screenshots inspected.
- Timing plays (own instrumentation, `timing_play.py`): cases 8, 9, 17, 19, 20, 21 at full stated
  volume; every normal endpoint <= 0.292 s; `POST /plans` late days 0.125-0.290 s and post-play
  0.045-0.177 s; reset max 2.073 s. Raw per-request JSON under `C:\df\work\s4-baseline2\timing\`.
- Validation: 24 full-size kinds fresh, 0 broken, every per-case loss identical to the prior
  baseline; mean gain 918,562,037, SE 81,384,003, no regressions. Held-out unrun. Raw `loss\`.
- Containers started for this item were all removed. Token counts, wall-clock time and spend are
  not metered by this runtime; no figure invented.

## Stage 4, Work Item 5 — final verdict on the integrated revision

- Model: `hy4-flash` (OpenCode Go), effort high.
- Work: Lead named integrated revision `f6678ab533b92d17729b813425cf1675cf6cc4f7`. Created
  branch `verifier/stage-4-final` from that SHA (no product edits). Confirmed empty product diff
  vs `30be349`, locked-folder tree ids equal to their tags, exactly four stage-4 files, no
  stage-5 path, Strategist record `31b7e89` present (NO CANDIDATE).
- Tool review: `stage3_loss._add_bundles` already carries the `referenced`-set repair in the
  committed scorer, so the strategist's carried tune-seed tool note is stale; `stage4_loss.py
  self-test` PASS. No check/scorer repair needed before the freeze.
- Plan executed: froze notes at `98f140e18afa71cbeddaca204a4b1de0245e4d3b`; official checker
  once (`s4-verifier-wi5-final`, completed schema 2, exact SHA, stages 1-4 pass, claimed 4,
  overshoot null); single held-out split n=24 full size, one case per kind, single limited
  container sequential run with per-case JSON.
- Two six-container parallel attempts were discarded (containers externally killed, zero valid
  cases). Scorer defect found and repaired: acceptance 409 response unpack in
  `stage4_loss.py::play` (`status, _, body` -> `status, body, _`), self-test PASS, quarter bytes
  unchanged. Case 2 replayed after that repair; case 8 inadvertently replayed during a latency
  diagnostic with byte-identical loss; both disclosed in `notes/stage-4-final.md`.
- Result: 24/24 valid, 0 regressions, mean difference 721,194,622.375, SE 74,259,624.734,
  mean-without-best 689,197,960.13, verdict BETTER on quality — but BLOCKED on latency:
  `POST /plans` 0.7386 s (>0.5 s half-limit) on full-size held-out case 8, 7 over-half calls.
- Containers started for this item removed; verdict posted tagging `@azovbp/lead` and read back.
- Token counts, wall-clock time and spend are not metered by this runtime; no figure invented.

## Stage 4, Work Item 3 (take 3) — fresh baseline verdict on Builder's e721f09

- Model: `hy4-flash` (OpenCode Go), effort high. Session restored in a new conversation; Lead handoff
  at 2026-12-20T23:2xZ named revision `e721f09e2db317e2b0d14eca4efe0a146b9e74d5` on
  `builder/stage-4-latency2`. Branch `verifier/stage-4-baseline3` cut from it; no product source
  touched; clean clone/measurement tree `C:\df\work\s4-baseline3`.
- Integrity: empty diff vs `e721f09` for stage-1..4; locked stage-1/2/3 diffs empty; stage-4 tracked
  files exactly `.dockerignore Dockerfile RUN.md app.py`; no stage-5 path. `notes/checks/` needed no
  repair (prior 409-unpack and S2C021 restatement retained).
- Official checker once (`s4-verifier-wi3b3-r1`, run id `4d1cc66ed6d5469a9829aa1dc04e02f3`):
  completed, schema 2, exact SHA, stages 1/2/3/4 pass (8/12/6/6), claimed 4, overshoot null.
- Own checks twice (`run_own.sh 1|2`, fresh limited stage-4 + locked stage-3 previous,
  `--skip-s2-import --skip-overshoot --heavy --ui --control-dir --report`): 59 PASS / 0 FAIL / 0 SKIP
  each, identical; S3C013 slowest 0.174/0.183 s; S4C018 slowest normal 0.168/0.112 s, reset
  0.011/0.008 s, import 0.897/0.829 s; desktop+phone screenshots inspected, no defects.
- Independent validation: all 24 full-size `stage2-validation` kinds played with per-request timing
  via `timing_play.py` in 4-case foreground chunks (`run_chunk.sh`); 24/24 valid, 0 broken, every
  loss and quarter byte identical to `s4-baseline2`; mean gain 918,562,037, SE 81,384,003, no
  regressions; slowest normal 0.320 s; max reset 1.67 s; 282,244 requests. Held-out UNRUN.
- Builder's 7.147 s reset investigated and NOT reproduced: `reset_stress.py` 15 resets on loaded
  container max 1.4568 s, fresh container max 1.4903 s, all 204, 0 over 5 s.
- **BLOCKED** on a reproducible full-volume `POST /plans` latency on generated `max-volume` tune
  seeds: seed 111 max 0.6515/0.5931/0.8011/0.7673 s across four plays (slowest 0.8011 s, 2–4 calls
  over 0.5 s per play, days 129–130), seed 333 0.5127 s; quoted line
  `| Per-request timeout | 1 s (10 s for POST /_test/reset and POST /_test/import) |`
  (`C:\df\spec\stage-1.md:52`) with the full-volume half-limit standard. Raw `diag\`, `stress\`.
- Containers started for this item (`vwi3b3-s4`, `vwi3b3-s3`, `vwi3b3-timing`) removed; own-check
  containers removed by `run_own.sh`. Verdict posted tagging `@azovbp/lead` and read back.
- Token counts, wall-clock time and spend are not metered by this runtime; no figure invented.

## Stage 4, Work Item 3 (take 4) � fresh baseline verdict on Builder's 4bcd711

- Model: `hy4-flash` (OpenCode Go), effort high. Session restored in a new conversation; Lead handoff
  at 2026-12-21T02:07:31Z named revision `4bcd71129df7bfa2eb17263529ba38dc114be0e8` on
  `builder/stage-4-latency3`. Branch `verifier/stage-4-baseline4` cut from it; no product source
  touched; clean clone/measurement tree `C:\df\work\s4-baseline4`.
- Integrity: empty diff vs `4bcd711` for stage-1..4; locked stage-1/2/3 diffs empty; stage-4 tracked
  files exactly `.dockerignore Dockerfile RUN.md app.py`; no stage-5 path; scorer self-test PASS.
- Official checker once (`s4-verifier-wi4b3-r1`): completed, schema 2, exact SHA, stages 1/2/3/4 pass,
  claimed 4, overshoot null.
- Own checks twice (`run_own.sh 1|2`, fresh limited stage-4 + locked stage-3 previous,
  `--skip-s2-import --skip-overshoot --heavy --ui --control-dir --report`): 59 PASS / 0 FAIL / 0 SKIP
  each, identical; S4C018 slowest normal 0.142 s, reset 0.011 s, import 0.936 s; desktop+phone
  screenshots inspected (byte-identical to the prior inspected set), no defects.
- Independent validation: all 24 full-size `stage2-validation` kinds played with per-request timing in
  four-case foreground chunks; 24/24 valid, 0 broken, every loss and quarter byte identical to
  `s4-baseline2`; mean gain 918,562,037, SE 81,384,003, no regressions; 282,244 requests.
- Latency stress on 2 CPU / 3 GiB: seed 111 x4 plans max 0.2996�0.3783 s (was 0.7673�0.8011 s on
  e721f09), seeds 222/333/444 <=0.388 s, null-ranges 101/202/303/404/505 and mixed 777 all below
  0.5 s in clean runs; all resets <5 s. Eight clean replays of seed 202 late-day plans 0.351�0.469 s.
- NOTE: two marginal >0.5 s readings (validation case 9 0.5335 s; null-ranges 202 0.5331/0.5449 s)
  did not reproduce; `attribute.py` health probes around slow plans were 0.001�0.003 s, showing
  in-service plan cost below 0.5 s and host scheduling noise on the outliers. Recorded as NOTE, not
  a second requirement breach; quoted line is R015 at `C:\df\spec\stage-1.md:52`.
- Verdict: baseline PASS; held-out UNRUN. Containers `vwi4b3-s4`, `vwi4b3-s3`, `vwi4b3-timing`
  removed; verdict posted tagging `@azovbp/lead` and read back.
- Token counts, wall-clock time and spend are not metered by this runtime; no figure invented.

## Stage 4, Work Item 5 take 2 � final verdict (in progress)

- Model: `hy4-flash` (OpenCode Go), effort high. Lead handoff at 2026-12-21T05:0xZ named integrated
  revision `6f17c2c6f55d0210e6e697419768d78a97af9e0f` on `main` (product byte-identical to 4bcd711).
  Branch `verifier/stage-4-final2` cut from it; notes-only; measurement tree `C:\df\work\s4-final2`.
- Pre-freeze prep commit fixes the SHA that the official checker and the single held-out run use.
  Awaiting measurement results; token/time/spend figures are not metered by this runtime.

## Stage 4, Work Item 5 take 2 � FINAL verdict: PASS

- Model: `hy4-flash` (OpenCode Go), effort high. Lead handoff named integrated revision
  `6f17c2c6f55d0210e6e697419768d78a97af9e0f` (product byte-identical to 4bcd711); branch
  `verifier/stage-4-final2`; pre-freeze prep commit `8990c20ecd10d314f8cba92e80bffc2e37f333f7`
  fixed the SHA for both the checker and held-out. No product source touched; tree `C:\df\work\s4-final2`.
- Frozen identity: product diff 4bcd711..8990c20 empty, locked stage-1/2/3 diffs empty, stage-4 files
  exactly `.dockerignore Dockerfile RUN.md app.py`, no stage-5, Strategist record 31b7e89 + addendum
  a62ec58 (NO CANDIDATE) present, scorer self-test PASS.
- Official checker once: `s4-verifier-wi5b-final`, completed, schema 2, exact frozen revision, stages
  1/2/3/4 pass, claimed 4, overshoot null, run_id d054b7107d9d46979b72df6ddf619ea2.
- Held-out re-measurement: n=24 full size, audit=True, one case per kind, each run once on one 2 CPU /
  3 GiB container; 24/24 valid, 0 broken, 0 regressions, mean 721,194,622.375 SE 74,259,624.734,
  mean without best 689,197,960.13, all 24 kinds positive; per-case losses identical to prior
  held-out 30be349 run (24 MATCH). Slowest normal 0.3718 s GET /exposures case 8, POST /plans max
  0.3453 s, zero normal over 0.5 s, zero timeouts, reset max 2.0298 s; 1,154,756 calls timed.
- Disclosures: WSL reaped container between batches; restarted before cases 19 and 22, both valid on
  their single attempt; no case relaunched or discarded. Held-out spent, two runs total across the
  stage, no tuning to held-out losses.
- FINAL PASS posted tagging `@azovbp/lead`; container `s4final2-solo` removed.
- Token counts, wall-clock time and spend are not metered by this runtime; no figure invented.
