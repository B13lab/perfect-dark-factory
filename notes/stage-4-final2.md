# Stage 4 Work Item 5 take 2 — FINAL verdict record

**Verdict: PASS.** Product `4bcd71129df7bfa2eb17263529ba38dc114be0e8`; integrated/frozen revision
`8990c20ecd10d314f8cba92e80bffc2e37f333f7` on `verifier/stage-4-final2` (pre-freeze prep commit cut
from Lead's `6f17c2c6f55d0210e6e697419768d78a97af9e0f` on `main`). Final branch head is named in the
room verdict. No product source edited by this seat; `git diff --stat 4bcd711 <frozen> --
stage-1 stage-2 stage-3 stage-4` and `<frozen>..<final>` are empty. Locked stage-1/2/3 byte-identical
to their tags; stage-4 tracked files exactly `.dockerignore Dockerfile RUN.md app.py`; no stage-5
path. Strategist record `31b7e89` plus addendum `a62ec58` (NO CANDIDATE, two-candidate budget
unspent) are present at the frozen SHA.

## Preconditions verified

Baseline take 4 PASS at `37df6f9` (product `4bcd711`), checker `s4-verifier-wi4b3-r1`, own checks
twice 59/0/0, 24/24 validation losses and quarter bytes identical to `s4-baseline2`, mean gain
918,562,037 SE 81,384,003, 0 regressions, 282,244 requests; stress zero reproducible normal over
0.5 s, reset max 3.166 s. Held-out was UNRUN on `4bcd711` before this item. Scorer self-test PASS
at the frozen SHA (the earlier 409-unpack repair and S2C021 restatement remain in `notes/checks/`).

## Official checker (once, frozen full SHA)

`wsl -d Ubuntu-24.04 -e bash -lc 'bash /mnt/c/df/work/s4-final2/run_checker.sh'` →
`C:\df\work\checks\s4-verifier-wi5b-final\report.json`: `state=completed`, schema 2, `run_id`
`d054b7107d9d46979b72df6ddf619ea2`, revision `8990c20ecd10d314f8cba92e80bffc2e37f333f7`,
stages 1/2/3/4 pass, `claimed_stage` 4, `overshoot` null, `implementation_stage` 4.

## Single post-freeze held-out re-measurement (n=24, full size, once)

Method: `notes/checks/stage4_loss.py` `KINDS`, `split_seed("stage2-heldout", i)`, size `full`,
`audit=True`, one case per Stage 4 kind, indices 0..23. Fresh clean clone/build of stage-4 at the
frozen SHA, one 2 CPU / 3 GiB container `s4final2-solo`, strict 1 s / 10 s timeouts, sequential
foreground two/three-case chunks. `heldout_case.py` wraps `Svc.call` so even timed-out calls are
recorded. Each case ran **once** and was never relaunched; incremental JSON per case in
`C:\df\work\s4-final2\heldout-cases\case-{i}.json`, combined report
`C:\df\work\s4-final2\heldout-full-n24.json`, raw logs under `C:\df\work\s4-final2\logs\`.

Run-once disclosures:
- Between batches, WSL reaped the container twice; `run_one.sh` restarted it before case 19 and
  case 22. Both cases produced valid results on their single attempt; no attempt was discarded and
  no case was repeated. No external lifecycle failure affected any recorded case.
- Held-out is spent by this item and will not be run again. Across the stage there are **two**
  held-out runs total: the prior one at `23bc814` (product `30be349`, BLOCKED on latency) and this
  one at the frozen `8990c20` (product `4bcd711`). No product change was ever tuned to held-out
  loss values.

Quality (from `heldout-full-n24.json`):
- 24/24 valid, 0 broken, 0 regressions; all 24 kind means positive (smallest `publication-open`
  290,726); mean difference **721,194,622.375**, SE **74,259,624.734** (mean > 2×SE =
  148,519,249.468); mean without best case **689,197,960.13** (also > 2×SE), best case
  `max-volume-heldout-9`, largest single loss **4,983,516,631** (case 8 `null-ranges`, start
  5,585,628,127). Quality verdict: **BETTER**.
- Per-case candidate/start losses and `broken` are **identical on all 24 cases** to the prior
  held-out run on `30be349` (`C:\df\work\s4-final\heldout-cases\case-*.json`): 24 MATCH, 0 DIFF.
  The aggregate numbers above also match that run exactly. The latency fix changed only how fast
  the planner answers, not what it considers.

Latency (all 1,154,756 calls timed; 1,154,732 normal, 24 reset/import):
- Slowest normal endpoint **0.3718 s** (`GET /exposures`, case 8); `POST /plans` max **0.3453 s**
  (also case 8). Zero normal calls over 0.5 s, zero over 1 s, zero timeouts on all 24 held-out
  plays. Slowest reset **2.0298 s** (<5 s). No marginal >0.5 s reading appeared, so no
  repeat/attribution measurement was needed. The prior held-out BLOCKED case 8 had
  `POST /plans` 0.7386 s (6 over-half) and `GET /exposures` 0.5752 s; both are cleared.
- Requirement R015, quoted verbatim from `C:\df\spec\stage-1.md:52`:
  `| Per-request timeout | 1 s (10 s for POST /_test/reset and POST /_test/import) |`,
  applied with the full-volume half-limit standard (normal <=0.5 s, reset/import <=5 s): met.

## Commands

- `bash /mnt/c/df/work/s4-final2/{setup,run_checker,setup_solo}.sh`
- `bash /mnt/c/df/work/s4-final2/run_batch_seq.sh <budget> <indices…>` (all 24 cases, once)
- `python3 /mnt/c/df/work/s4-final2/heldout_combine.py`
- `python3 /mnt/c/df/work/s4-final2/{summarize,compare_prior,check_cases}.py`
- `bash /mnt/c/df/work/s4-final2/cleanup.sh` (container `s4final2-solo` removed)
