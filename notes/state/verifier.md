# Verifier state

## Current task (Stage 4, Work Item 5 take 2 — FINAL verdict, in progress)

Lead handoff named integrated revision `6f17c2c6f55d0210e6e697419768d78a97af9e0f` on `main`
(product byte-identical to latency fix 3 `4bcd711`), with the Stage 4 Strategist record `31b7e89`
and addendum `a62ec58` (NO CANDIDATE, two-candidate budget unspent) and the baseline take-4 PASS at
`37df6f9`. Branch `verifier/stage-4-final2` cut from `6f17c2c`; no product source touched.
Measurement tree `C:\df\work\s4-final2`. This section will be completed with the final record after
the frozen-SHA checker and the single post-freeze held-out re-measurement (n=24, full size, once).

## Prior item (Stage 4, Work Item 3 fresh baseline, take 4 — verdict: PASS)

Lead handoff named Builder revision `4bcd71129df7bfa2eb17263529ba38dc114be0e8` on
`builder/stage-4-latency3` (the third latency-fix attempt). Branch `verifier/stage-4-baseline4`
cut from that SHA; product byte-identical to it, only `notes/` edited by this seat. Measurement
clone `C:\df\work\s4-baseline4\repo`, built as the grader builds (`--cpus 2 --memory 3g`).

**Verdict: PASS (baseline)** — no requirement shown broken. Requirement registry R015 quoted verbatim
from `C:\df\spec\stage-1.md:52`:

> `| Per-request timeout | 1 s (10 s for `POST /_test/reset` and `POST /_test/import`) |`

applied with the operator/Lead full-volume half-limit standard (normal endpoint <= 0.5 s at the
largest stated volume; reset/import <= 5 s). The take-3 0.767–0.801 s `POST /plans` breach on max-volume
tune seed 111 is cleared: four full-size plays of that seed on 2 CPU / 3 GiB measure plans max
0.2996–0.3783 s with zero calls over 0.5 s, including a fresh container. Held-out left UNRUN.

Deciding evidence (all from the fresh clone at `4bcd711`):
- Official checker once: `s4-verifier-wi4b3-r1`; `state=completed`, schema 2, revision `4bcd711…`,
  stages 1/2/3/4 pass, claimed_stage 4, overshoot null. `C:\df\work\checks\s4-verifier-wi4b3-r1\report.json`.
- Own checks twice from the fresh clone with locked stage-3 previous, `--skip-s2-import
  --skip-overshoot --heavy --ui --control-dir --report`: **59 PASS / 0 FAIL / 0 SKIP** both runs,
  identical verdicts. S4C018 slowest normal 0.142 s, reset 0.011 s, import 0.936 s; SIGKILL restart,
  stage-3 import floors, desktop+phone dashboard screenshots inspected (byte-identical to the
  previously inspected set) — no visible, readability, layout, contrast or state defects.
- Validation: all 24 full-size `stage2-validation` kinds (indices 0–23) 24/24 valid, 0 broken; every
  candidate/start loss **and quarter bytes** identical to `s4-baseline2`; mean gain 918,562,037,
  SE 81,384,003 (mean > 2×SE), mean without best 891,813,691, 0 regressions; 282,244 requests.
  Raw `C:\df\work\s4-baseline4\timing\`.
- Latency stress (2 CPU / 3 GiB, strict 1 s / 10 s timeouts, every request timed): max-volume seeds
  111 (0.2996/0.329/0.3465/0.3783 s), 222 (0.2397 s), 333 (0.388 s), 444 (0.320 s); null-ranges
  101 (0.336 s), 202 (0.351–0.469 s over eight clean replays), 303 (0.360 s), 404 (0.270 s),
  505 (0.327 s); mixed 777 (plans 0.066 s, slowest normal 0.224 s). Zero reproducible normal
  endpoint over 0.5 s; reset max 3.166 s, all < 5 s. Raw `C:\df\work\s4-baseline4\stress\`,
  `diag\`.
- NOTE (not a BLOCKED): two marginal `POST /plans` readings over 0.5 s (validation case 9 0.5335 s
  at day 165; null-ranges 202 0.5331/0.5449 s) did not reproduce — case 9 on four later replays
  (including a fresh container) measured 0.251–0.279 s, and seed 202 on eight clean replays
  measured 0.351–0.469 s. Black-box pause attribution (`attribute.py`) timed `GET /health`
  immediately around the slowest plan calls: 0.001–0.003 s, so those costs were inside plan
  processing, not host pauses; different endpoints spiked across the outlier runs, consistent with
  host scheduling noise on a ~0.35–0.47 s service path. No requirement line is broken by a
  non-reproducing measurement artifact.

## Prior items (referenced, not rerun)

- Stage 4 WI3 take 3 BLOCKED at `edf2795` (product `e721f09`) on full-volume `POST /plans` 0.8011 s;
  `s4-verifier-wi3b3-r1`, own 59/59 twice. Full record kept in prior usage/state entries.
- Stage 4 WI5 FINAL BLOCKED at `23bc814` (product `30be349`) on held-out `POST /plans` 0.7386 s;
  quality BETTER (mean 721,194,622.375, SE 74,259,624.734). Full record `notes/stage-4-final.md`.
- Stage 4 WI3 baseline PASS at `f122017` on `30be349`; `s4-verifier-wi3b-r1`, own 59/59 twice.
- Stage 1–3 locked at `20ececc4`, `2a3213a1`, `82197038`.

## Decisions and boundaries

- No product source created or edited by this seat; `git diff --stat 4bcd711 <final> -- stage-1
  stage-2 stage-3 stage-4` is empty; locked folders byte-identical; stage-4 files exactly
  `.dockerignore Dockerfile RUN.md app.py`; no stage-5 path.
- `notes/checks/` needed no repair for this item (prior 409-unpack and S2C021 restatement retained).
- Raw output stays under `C:\df\work`; never inside the repository.
- Held-out split remains UNRUN on this revision; reserved for the final re-measurement after a fixed
  revision passes baseline, per `notes/decisions.md`.

## Open items

- Lead to confirm the Stage 4 Strategist record still applies and request the final verdict
  (single post-freeze held-out re-measurement on this fixed revision, two runs total disclosed).

## Next action

None for this seat: baseline PASS posted and read back, containers removed, turn ends. Lead opens the
final-verdict handoff in a new conversation.
