# Verifier state

## Current task
Stage 1, Work Item 3 — **baseline verdict on Builder's Stage 1 revision is ready to post**.
Lead's handoff is in the room and named Builder's commit
`55590112a81861bac80f360b7b0b25a817ec9a97` on `builder/stage-1`. This is a **baseline PASS**:
the stage stays open for the Strategist record; a final PASS would need that record.

## Revision
Final full SHA: `394cb4255bf9de02c09a524988f8e4c5587a6f37` on `verifier/stage-1-verify`.
Cut from Builder's `55590112a81861bac80f360b7b0b25a817ec9a97`; every verifier commit after
that is notes-only for `notes/checks/` and `notes/state|usage/`. Verified with standalone
clean clones (`C:\df\work\verify-clean`, `verify-clean2`, `verify-final`, `verify-final2`) so
WSL git resolves `HEAD`; a git-worktree checkout could not, and its report was rejected.

`git diff --stat 55590112a81861bac80f360b7b0b25a817ec9a97 HEAD -- stage-1 stage-2 stage-3
stage-4` is empty. `stage-1/` is unchanged by me.

## Service code and startup
`stage-1/` is a stdlib-only Python HTTP service in a `python:3.12-slim` image. Built as the
grader builds it, run on an internal Docker bridge with `--internal` (no outbound network),
`--cpus 2 --memory 3g -e PORT=8080`. Health `GET /health` -> 200 `{"status":"ok"}`.

## Requirement/check coverage
`notes/requirements.md` numbers R001–R102. `notes/checks/stage1_checks.py` enumerates
C001–C021. Both check passes below ran every check with `--heavy`, a control-dir SIGKILL
watcher (C018) and `--repo` (C021).

## Defects found in my own artifacts and repaired (never in `stage-1/`)
1. C014 read `upgrades` from the subset returned by `fields()` — `KeyError` for any service.
2. `stage1_loss.play()` bound the raw text to `body` on the plan POST — "upgrades is not a list".
3. The generator installed day-0 and mid-period versions released only later (2,400–9,000
   day-0 cases; up to 741 mid-period), which any compliant service must refuse.
4. C018 omitted `ctx.reset()`; it inherited day 5 from C017 and its day-0 setup hit
   `409 stale_time`. Confirmed a check bug by `--only C002 C018` passing.
5. The generator emitted changes with neither `criticality` nor `windows` (§8 requires one).
6. `_audit()` compared one 500-row `/exposures` page with all oracle rows; a compliant
   `has_more: true` page of 572 rows caused three false "exposures differ" breaks. Fixed to
   follow `after`.

All six were reproduced with evidence under `C:\df\work` before repair.

## Verdict evidence
- Official checker, from `8dfb499547e1ddb1f61b2074bdd21da11e1d2acf` (same `stage-1/` code,
  later commits notes-only): out `C:\df\work\checks\s1-verifier-wi3-r2`, run_id
  `14cba8b962404a3f9ccc14af6f5a8e69`, `state=completed`, `revision=8dfb499...`, schema 2,
  stage 1 pass 8/8 on `test_sample.py`, stage 2 overshoot probe fail. An earlier worktree run
  had `revision` empty (WSL could not resolve the `.git` pointer) and was rejected as NOT RUN.
- Own checks twice at `69c864090a031bd26f78989932200916882176bc` (same `stage-1/` and same
  `stage1_checks.py` as the final SHA): 21/21 PASS on both, identical, including C018 and C020.
  Outputs `C:\df\work\own\final-run1.json`, `final-run2.json`.
- C020 full volume: 300 deployments, 20 teams, 100 packages, 3,000 releases, 600 advisories,
  180 days; normal-request maxima releases 0.044 s, scans 0.012 s, plans 0.083 s,
  advisories 0.005 s, reset 0.096 s; `/_test/export` 0.633 s and `/_test/import` 0.815 s
  (10 s limit) — no response over half its stated limit.
- Full 180-day validation play (`C:\df\work\loss\timing-validation0.json`, 8,568 requests):
  candidate loss 76,024,311 vs §14 policy 79,270,262; slowest normal request 0.147 s (scan).
- Paired validation set `C:\df\work\loss\validation-full-n6-final.json`: n=6, valid=6,
  broken=0, mean difference 2,845,876, SE 875,560, mean > 2×SE (1,751,119), mean without
  best case 2,293,759.6, best case exploited-mid, largest single loss 146,602,092, no
  regressions, best=better. Slowest across the set 0.075 s.
- Held-out set has NOT been run; it is reserved for the single post-freeze run.

## Open items
- Strategist record needed before a final PASS.
- Held-out run remains for the integrated/final revision.

## Next action
End this turn. The Lead starts a new conversation for the next item; resume from this file.
