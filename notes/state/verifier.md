# Verifier state

## Current task (Stage 4, Work Item 5 — final verdict: BLOCKED)

Lead handoff arrived 2026-12-20T19:19:49Z. Integrated revision verified:
`f6678ab533b92d17729b813425cf1675cf6cc4f7` on `main`. Working branch `verifier/stage-4-final`.
Frozen measurement SHA `98f140e18afa71cbeddaca204a4b1de0245e4d3b`; final branch head is the
notes-only commit of this record and the scorer repair. Product code is byte-identical to the
baseline-PASS revision `30be349fbd929c801023d13fd747536177153828`.

**Verdict: BLOCKED** (latency on the held-out split). Requirement broken:
`| Per-request timeout | 1 s (10 s for POST /_test/reset and POST /_test/import) |`
(`C:\df\spec\stage-1.md:52`), applied with the operator's full-volume half-limit standard.
Deciding output: `POST /plans` slowest normal `0.7386 s` on full-size held-out case 8
(`null-ranges`), `over_half = 7` (6 plans, 1 exposures at `0.5752 s`), replay `0.6998 s`.
Quality is BETTER: 24/24 valid, 0 broken, 0 regressions, mean difference `721,194,622.375`,
SE `74,259,624.734` (mean > 2×SE), mean without best `689,197,960.13`. Official checker
`s4-verifier-wi5-final` completed schema 2 for the exact frozen SHA, stages 1-4 pass,
claimed 4, overshoot null. Full record: `notes/stage-4-final.md`.

### Measurements completed

- Checker once from clean clone at frozen SHA: `C:\df\work\checks\s4-verifier-wi5-final\report.json`.
- Held-out once, n=24 full size, one case per kind, single limited container sequential run;
  aggregate `C:\df\work\s4-final\heldout-full-n24.json`, per-case `heldout-cases\case-{i}.json`.
- Scorer defect found and repaired in `notes/checks/stage4_loss.py` (acceptance 409 unpack);
  self-test PASS after, quarter bytes unchanged. Raw notes in `C:\df\work\s4-final\`.
- Disclosures recorded in `notes/stage-4-final.md`: two discarded parallel attempts (no valid
  cases), case 2 replayed after the tool repair, case 8 inadvertently replayed during a
  latency diagnostic with identical loss numbers and reproduced latency.
- Containers started for this item are to be removed before the final room post.

## Prior item (Stage 4, Work Item 3 — BASELINE PASS)

Baseline verdict on committed latency fix `30be349fbd929c801023d13fd747536177153828`
(branch `builder/stage-4-latency`, parent `1a8cc959…`), accepted at `f122017`. Branch
`verifier/stage-4-baseline2` cut from that SHA; only `notes/` edited.

- Checker once: `s4-verifier-wi3b-r1`, run id `9b3abf8f9e834718a85c470d0370315b`, built from
  a standalone clean clone at the full SHA. `state=completed`, schema 2, `revision=30be349…`,
  stages 1-4 PASS (8/12/6/6), `claimed_stage 4`, `overshoot null`.
- Own checks twice: repaired inherited S2C021 in `stage4_checks.py` and documented it. Both
  runs from the clean clone: **59 PASS / 0 FAIL / 0 SKIP each**, identical.
- Latency BLOCKED fixed there: full 180-day plays at full volume; slowest normal endpoint
  0.292 s (`POST /plans`), reset max 2.073 s, import 0.880 s, zero normal requests over 1 s.
- Quality: all 24 full-size validation kinds valid, per-case losses identical to the previous
  baseline; mean gain 918,562,037, SE 81,384,003, no regressions. Held-out was UNRUN then.
- Raw output: `C:\df\work\s4-baseline2\`; checker `C:\df\work\checks\s4-verifier-wi3b-r1\`.

## Starting identity (verified)

- HEAD at branch creation: `7e801659897f00d301d2e594fbead6e02a0e1652`.
- `stage-1/` empty diff vs `20ececc4…`; `stage-2/` vs `2a3213a1…`; `stage-3/` vs
  `8219703…`. No `stage-4/` path existed then; no product source edited by this seat.

## Grader contract summary (for the handoff)

- **Build context.** `--repo … --stage 4` selects `<repo>/stage-4/`; `Dockerfile` + `RUN.md`
  required. `docker build` 1,800 s timeout, network only during build. Listen on
  `0.0.0.0:${PORT}`. Locked stage-1/2/3 stay byte-identical.
- **Suites.** stages 1-4 all run against the stage-4 service with `implementation_stage=4`;
  only `test_sample.py` ships for stage 4. Suite passes on pytest exit 0 plus
  `complete_counts()`; folder claims stage on every cumulative suite >= 50%. Suite timeout
  3,600 s.
- **Previous stage.** Upgrade source is locked `stage-3/` (`8219703`) on the same internal
  network via `--previous-base-url`; `POST /_test/import` accepts a stage-3 export, continues
  the quarter, repeats completed responses, and enforces the scan `stale_time` and `known`
  floors after import.
- **Stage 4 surfaces (graded).** amendments/withdrawals, late exploits with `since`, by-moment
  exposures, late scans, `known`/`as_of`, acceptances, failed upgrades, stage-3 import, and the
  Stage 4 starting policy. No Stage 5.
- **No overshoot probe.** `probe_stage()` returns `None` for a stage-4 folder; `overshoot`
  stays `null`. Continued S3C015 necessarily fails on a correct build; recorded N/A (S4-055)
  and excluded with `--skip-overshoot`.
- **Restart.** `exposure` is in the harness `KILLED` set; a control-dir `restart-<id>.request`
  triggers `docker restart --signal KILL`. State survives from the service's own disk.
- **Limits.** 1 s per request, 10 s for reset/import, 60 s to first healthy response, 3,600 s
  per suite; 2 vCPU / 3 GiB; up to 20 teams / 300 deployments / 100 packages / 3,000 releases
  / 600 advisories / 30 packages per deployment / 180 days.
- **Exact checker command** (fresh `RUN_ID` per run):
  `wsl -d Ubuntu-24.04 -e bash -lc 'cd ~/darkfactory/starfield && .venv/bin/python -m harness run --track exposure --repo /mnt/c/df/work/s4-final/repo --stage 4 --mode isolated --out /mnt/c/df/work/checks/s4-RUN_ID'`
- **Report acceptance.** Only `state: completed`, schema 2, for the exact full SHA and stage 4;
  a running/interrupted/error or missing report is NOT RUN.

## Decisions and boundaries

- No Stage 4 product source created or changed by this seat. Held-out was spent by Work Item 5
  (with the disclosed replays); it is not run again. No Stage 5 exists, so no overshoot probe.
- Raw output stays under `C:\df\work`, never inside the result repository.

## Open items

- Lead decides how to handle the BLOCKED latency finding; Stage 4 is not ready to lock. No
  further Verifier work is pending in this room without a new handoff.

## Next action

Remove all containers started for this item, then post the BLOCKED verdict to the room tagging
`@azovbp/lead` with the final branch-head SHA, the checker report revision, held-out n and
run-once disclosures, the exact numbers, the quoted requirement line and raw paths. Read the
room back once to confirm the post, then end the turn. Do not restart; the Lead opens the next
item in a new conversation.
