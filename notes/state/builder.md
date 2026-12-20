# Builder state

- Task: Stage 2 Work Item 2 — implement the complete Stage 2 Exposure service
  in `stage-2/`, copied from locked `stage-1/` and extended (lead handoff at
  starting revision `2de61bd818a1adb6c61f2f6c94c8d34e27914935`).
- Branch: `builder/stage-2`, based on that revision.
- Last verified revision: this commit (see git log). Official checker on the
  same working tree before commit: stage 1 PASS, stage 2 PASS, stage 3 probe
  FAIL as required (no Stage 3 features; claimed stage 2 on shipped checks,
  report at `C:\df\work\checks\s2-bld20261220a\report.json`).
- Implemented: `stage-2/app.py` (stdlib-only HTTP service; four ecosystem
  version grammars/orders with same-version equality; package = ecosystem +
  name everywhere; slot sharing for non-plain upgrades to the same version;
  yanked releases excluded from plans; freezes excluding deployments on
  frozen days; `/yanks` and `/freezes` with §12 idempotency; Stage 1 export
  documents accepted by `/_test/import` with completed responses preserved
  exactly; self-contained `/dashboard` with the required `data-testid`
  elements, error state, ecosystem filter, first-50 rows, keyboard flow),
  `stage-2/Dockerfile`, `stage-2/RUN.md`.
- Planner: per (deployment, package-in-ecosystem) chooses the allowed target
  (released, newer, not yanked) maximising closed-exposure weight minus
  newly-opened-exposure weight until that deployment's next non-frozen window
  day (oldest version on ties); groups ranked by that net and taken against
  the slot budget counting shared non-plain targets once, with a positive-net
  sharing target still taken for free once the budget is spent.
- Checks run: verifier Stage 2 checks (HTTP pass except the check defects
  listed below; UI S2C030/S2C031/S2C032/S2C034/S2C035/S2C036 PASS, screenshots
  inspected at desktop and phone widths), Stage 1 verifier checks against the
  Stage 2 service (all PASS except C018/C020 skipped without control/heavy),
  corrected full-volume probe (slowest 0.123 s), manual SIGKILL-restart
  persistence PASS for yank/freeze idempotency, Stage 1→Stage 2 import with
  exact pre-export replay PASS, and loss measurement on a locally patched
  scorer copy (see below): medium BETTER, full validation n=8 BETTER
  (mean difference 3,072,405, SE 883,550, no regressions, slowest 0.11 s).
- Open items (defects in the verifier's own checks/scorer, not edited by
  builder; each reproduced against a spec-correct response):
  - `Resp.fields()` returns only the subset named in the expectation, so
    S2C002, S2C008, S2C011, S2C012, S2C015 and S2C017 raise KeyError
    (`packages`/`upgrades`) for any server. The same assertions pass when read
    from the response body directly (S2C012's expected version is also wrong:
    with `fixed: 1.2.0`, `1.1.0` is still inside the range, so `1.2.0` is the
    oldest closer).
  - S2C010 and S2C033 scan the same deployment twice expecting both scans to
    coexist; a scan replaces everything the deployment runs (§8), so the
    first scan's package is gone. With the packages in one scan the filter
    assertions pass. S2C035 passes as written.
  - S2C013 expects `409 unknown_release` for a yank of `3.0` with no
    ecosystem (plain), but `3.0` is not a plain version, so body validation
    gives `422 validation_failed` before the state check (§4 order). A yank
    of a valid-grammar unreleased version gives `409 unknown_release`.
    Builder built to the specification here.
  - S2C017 expects upgrades for d1 on days 4 and 8, but the check's own
    `fleet()` gives d1 windows `[0]`, so those days are outside its windows.
  - S2C019 freezes raise the highest accepted day to 6 and then the check asks
    for plans on days 2..29, which is `409 stale_time`. The same volume with
    plan days starting at 7 passes with slowest request 0.123 s.
  - `stage2_loss.py` generator yanks versions before their release day (in
    the tune/mixed medium quarter, 20 of 21 yanks target releases dated
    after the yank), and `_audit` compares a `limit=500` filter page against
    the first 50 oracle rows. Builder measured loss on a copy under
    `C:\df\work\lossfix` with only those two defects patched; the repository
    copy is untouched.
- Next action: wait for verifier verdict on this revision. Do not merge to
  main; lead merges after the verdict.
