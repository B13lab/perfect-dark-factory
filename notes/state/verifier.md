# Verifier state

## Current task (Stage 4, Work Item 3 fresh baseline, take 3 — verdict: BLOCKED)

Lead handoff named Builder revision `e721f09e2db317e2b0d14eca4efe0a146b9e74d5` on
`builder/stage-4-latency2` (the second latency-fix attempt). Branch `verifier/stage-4-baseline3`
cut from that SHA; product byte-identical to it, only `notes/` edited by this seat. Measurement
clone `C:\df\work\s4-baseline3\repo`, built as the grader builds (`--cpus 2 --memory 3g`).

**Verdict: BLOCKED** — reproducible full-volume `POST /plans` latency above the half-limit on
generated `max-volume` tune seeds. Requirement broken, quoted verbatim from
`C:\df\spec\stage-1.md:52`:

> `| Per-request timeout | 1 s (10 s for POST /_test/reset and POST /_test/import) |`

applied with the operator/Lead full-volume half-limit standard (normal endpoint ≤ 0.5 s at the
largest stated volume; reset/import ≤ 5 s).

Deciding output:
- Full-size `max-volume` tune seed 111 (300 deployments / 20 teams / 100 packages / 3,000 releases /
  600 advisories / 180 days, strict 1 s / 10 s client timeouts), whole 180-day period on one limited
  container, every request timed: `POST /plans` max **0.7673 s** at day 129 with 2 plans over 0.5 s
  (days 129/130). Three further plays of the same seed: **0.6515 s** (day 130), **0.5931 s** (day 130),
  **0.8011 s** (day 130, 4 calls over 0.5 s) — slowest observed **0.8011 s**, reproducible on a
  reaped/restarted and a fresh container. Max-volume tune seed 333: **0.5127 s**, 1 plan over 0.5 s.
  Seed 111 days 124–133 contain only ordinary releases/advisories/scans/changes — no amendments,
  withdrawals, late scans or acceptances — so this is cumulative state-dependent cost, not a
  special event. Raw: `C:\df\work\s4-baseline3\diag\diag-max-volume-111.json`, `stress\`.
- All 24 validation plays pass (slowest normal endpoint 0.320 s), and the prior held-out BLOCKED
  case 8 (`null-ranges`) now measures 0.297 s — the fix reduced those paths, but a general
  seed-dependent plan path still exceeds the half-limit at full volume.

Supporting evidence (all pass):
- Official checker once: `s4-verifier-wi3b3-r1`, run id `4d1cc66ed6d5469a9829aa1dc04e02f3`;
  `state=completed`, schema 2, revision `e721f09…`, stages 1–4 pass (8/12/6/6), claimed 4,
  overshoot null. `C:\df\work\checks\s4-verifier-wi3b3-r1\report.json`.
- Own checks twice from the fresh clone with locked stage-3 previous, `--skip-s2-import
  --skip-overshoot --heavy --ui --control-dir --report`: **59 PASS / 0 FAIL / 0 SKIP** both runs,
  identical. S3C013 slowest 0.174/0.183 s; S4C018 slowest normal 0.168/0.112 s, reset 0.011/0.008 s,
  import 0.897/0.829 s; SIGKILL restart, stage-3 import floors, desktop+phone dashboard screenshots
  inspected — no visible, readability, layout, contrast or state defects.
- Validation: all 24 full-size kinds (`stage2-validation`, indices 0–23) 24/24 valid, 0 broken;
  every candidate/start loss **and quarter bytes** identical to `s4-baseline2`; mean gain
  918,562,037, SE 81,384,003 (mean > 2×SE), mean without best 891,813,691, 0 regressions;
  282,244 requests; no normal endpoint over 0.5 s. Raw `C:\df\work\s4-baseline3\timing\`.
- Builder's reported 7.147 s reset did **not** reproduce: dedicated `reset_stress.py` 15 resets on
  the loaded container max 1.4568 s, fresh-container run max 1.4903 s, all 204, 0 over 5 s; max
  reset across the 24 validation plays 1.67 s; S4C018 reset 0.008–0.011 s. Recorded as a NOTE,
  not a second BLOCKED.
- Held-out split **UNRUN** on this revision — Lead reserves it for the final re-measurement once a
  fixed revision passes baseline.

## Prior items (referenced, not rerun)

- Stage 4 WI5 FINAL BLOCKED at `23bc814` (product `30be349`) on held-out `POST /plans` 0.7386 s;
  quality BETTER (mean 721,194,622.375, SE 74,259,624.734). Full record `notes/stage-4-final.md`.
- Stage 4 WI3 baseline PASS at `f122017` on `30be349`; `s4-verifier-wi3b-r1`, own 59/59 twice.
- Stage 1–3 locked at `20ececc4`, `2a3213a1`, `82197038`.

## Decisions and boundaries

- No product source created or edited by this seat; `git diff --stat e721f09 <final> -- stage-1
  stage-2 stage-3 stage-4` is empty; locked folders byte-identical; stage-4 files exactly
  `.dockerignore Dockerfile RUN.md app.py`; no stage-5 path.
- `notes/checks/` needed no repair for this item (prior 409-unpack and S2C021 restatement retained).
- Raw output stays under `C:\df\work`; never inside the repository.

## Open items

- Lead to dispatch Builder a further general latency fix for the reproducible full-volume
  `POST /plans` path (seed-dependent, ~day 129–130 on max-volume full-size quarters).

## Next action

None for this seat: verdict posted and read back, containers removed, turn ends. Lead opens the
next item in a new conversation.
