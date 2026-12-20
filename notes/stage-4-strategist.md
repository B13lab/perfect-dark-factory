# Stage 4 strategist record (Work Item 4)

Recorded by Strategist on branch `strategist/stage-4` from
`23e1d483a92415f77b471b80c1c587d8d5214877`. **No candidate is proposed. The
verified Stage 4 baseline (product `30be349fbd929c801023d13fd747536177153828`,
baseline PASS at Verifier head `f122017e7383715940207b3932643eadf19fcaa2`) stays.**
The two-candidate budget is deliberately left unspent: the only planner-relevant
Stage 4 lever was built and measured locally and fails the keep rule by a wide
margin; every other Stage 4 family has no loss-bearing planner asymmetry.

## Starting position

Baseline quality (Verifier, full stated volume, 24 validation kinds, paired vs
the Stage 4 starting policy): 24/24 valid, 0 regressions, mean difference
918,562,037, SE 81,384,003, slowest normal endpoint 0.292 s (POST /plans) at
full volume. Held-out split UNRUN and untouched by Strategist.

## First written down from the Stage 4 specification

- New inputs the baseline could exploit: amendments (ranges/severity from a
  day on), withdrawals (covers nothing after), exploits found late (`since`),
  acceptances (weight 0 and not overdue while covered, `accepted_until` on the
  record), failed upgrades, and the by-moment/`known` read views.
- Shared resources unchanged: the day's `slots` (one per plain upgrade, one per
  distinct non-plain target fleet-wide) and the deployment's window day.
- Costs that grow with delay: the per-day exposure weight integral
  (crit × severity × exploited ×10 × overdue ×5) — for Stage 4, evaluated by
  moment, with accepted days carrying weight 0 and a post-acceptance tail that
  resumes on the original `fix_by`.

## Which families can carry a planner improvement

- **Amendments / withdrawals / exploits (`since`)**: the service is told each
  event at its day and the planner prices with the amended/withdrawn/exploited
  current state. Nothing is knowable earlier; no asymmetry.
- **Late scans / `known` / stage-3 imports**: they change read views of earlier
  days, not the loss (the scorer's note 2; loss is accumulated from carried
  truth at plan time). No lever.
- **Failed upgrades**: exogenous and unpredictable; both the service plan and
  the starting policy lose the same upgrades. No lever.
- **Accepted risk**: the one real asymmetry. Rule 4 leaves an exposure accepted
  on the plan's day off the list, and the planner (and the starting policy)
  drops it for every day the acceptance covers — treating it as weightless
  forever. But the exposure survives past `until`: after expiry it accrues
  overdue weight again, and the baseline only closes it (when closable) at the
  first windowed plan day after expiry. Closing it *during* the acceptance
  window, or steering a target away from its range, is free (slots do not
  bind) and avoids that tail. **This is the candidate rule tested below.**

## Candidate probe C4-1 — acceptance-aware pricing (not proposed)

Smallest improvement: in `compute_plan`, keep accepted exposures in the group
and ranked walks, and price every acceptance-covered advisory with its horizon
integral over post-acceptance days only (zero weight on covered days), instead
of dropping it everywhere. Four surgical edits plus one local helper; every
other walk, bound and tie-break untouched. Experimental copy:
`C:\df\work\strat_s4\cand1_app.py` (product diff if it had been kept would live
only in `stage-4/app.py`; it is not kept).

Measured on full-size tune quarters, same seeds both arms
(`stage2-tune` family, one seed per kind, driven in-process through
`app.dispatch` with the scorer's own `stage4_loss.Oracle` as judge and every
plan validated by it — no local play broke):

| kind | baseline loss | variant loss | diff |
|---|---|---|---|
| mixed | 414,343,533 | 414,343,533 | 0 |
| acceptances | 249,411,994 | 249,411,994 | 0 |
| windows-change | 406,735,034 | 406,735,034 | 0 |
| yanks-freezes | 215,588,661 | 215,588,661 | 0 |
| amend-withdraw | 242,098,956 | 242,098,956 | 0 |
| late-scans | 160,959,852 | 160,959,852 | 0 |
| known | 356,550,219 | 356,549,249 | **+970** |

Six of seven byte-identical; the one change is +970 of 356,550,219 (0.00027%)
in `known`-tune, whose quarter carries acceptance (d190, d190/ADV-0105,
until 54). Paired diffs [0,0,0,0,0,0,970]: mean 138.6, SE 138.6 — **mean = 1.0
SE, not better by more than two standard errors. The keep rule fails.**

## Why nothing else can clear the bar (structural evidence)

- **Acceptance census on the 24 validation quarters** the Verifier played
  (`C:\df\work\s4-baseline2\loss\q-*.json`, `timing\q-*.json`): 19 acceptance
  events, at most one per quarter; per quarter the other families inject at
  most 1 amendment, 1 withdrawal, 1–2 late exploits, 1–3 late scans, 1–2
  failures and 1–3 import markers. Of the 16 acceptance rows assessable from
  initial packages, **10 target exposures with zero closers** (the generator
  prefers exposures no plan can close), 6 are closable, and 3 are only
  reachable via later deploys (not closable-assessable from initial packages;
  the generator's preference rule still aims at unclosable exposures).
- **Ceiling per closable case.** If never closed, the accepted exposure accrues
  4,800–1,528,650 after expiry (upper bound over the validation rows). The
  realistic saving is smaller: the baseline closes a closable accepted exposure
  at the first windowed plan day after expiry, so the variant saves only the
  days between expiry and that window — at most ~7 days of overdue weight
  (~10^3–10^5 per case). The measured +970 sits exactly in that band.
- **Keep-rule arithmetic.** A candidate confined to acceptance-bearing cases
  produces paired diffs only there (≤ ~9 of 24 validation kinds bear an
  acceptance), of magnitude ≤ ~1.5×10^6 against cross-case SD of the same
  order — the mean difference cannot exceed two standard errors, and the
  "stays better with the best case left out" clause fails with it.
- **Stage 3 structural findings carry over.** The Stage 4 planner is the same
  walk with the same bounds; the new families inject no additional volume, so
  slot pressure, walk-order sensitivity, coordinated-search breadth and
  horizon-pricing trades are unchanged from the Stage 3 measurements
  (`notes/stage-3-strategist.md`: slots unbound at full volume; ordering and
  seed-order variants byte-identical; full-period pricing neutral (C3/C4) to
  negative (C5); widened search empty). My Stage 4 tune plays confirm the same
  shape: plans of 16–90 upgrade rows per day, coordinated sets firing, no kind
  affected by ordering.

## Latency

All 14 probe runs were in-process (no HTTP, no container). Slowest
`compute_plan` call across both arms: 0.0961–0.2747 s on full-size tune
quarters — consistent with the baseline build's container-measured 0.292 s
worst at full volume, far under the 0.5 s half-limit. No candidate is kept, so
no latency change reaches the product.

## Tool defect carried from Stage 3 (for the Verifier; `notes/checks/` untouched)

`stage4_loss.py` reuses `s3.make_quarter`, so the Stage 3 generator defect
still applies: `requires-shared`/`requires-staggered` **tune** seeds (e.g.
`stage2-tune` indices 15/16) emit quarters failing at day 179 with a scan 409
`unknown_release` (deploy rows referencing a dropped release row). The 24
validation cases and the held-out set are unaffected. My probe kinds avoided
those seeds, so no conclusion above depends on them.

## Scope guards

- `stage-1/`, `stage-2/`, `stage-3/` untouched (byte-identical to the locks).
- `notes/checks/`, `notes/requirements*.md`, `notes/stage-*-contract.md`
  untouched; this record, the state file, the usage log and `notes/decisions.md`
  are the only edits.
- **No product change was committed**: with no candidate clearing the keep
  rule, there is nothing to keep; the verified baseline stays.
- Held-out split not run, not generated, not analysed.
- Raw evidence: `C:\df\work\strat_s4\` (A/B harness `strat_s4_ab.py`, variant
  copy `cand1_app.py`, per-kind result JSONs `base-tune-*.json` /
  `cand1-tune-*.json`, census scripts and outputs). All runs were foreground
  and time-limited; no container or background process was started, nothing to
  clean up.

## Rejected alternatives

- Full-period horizon pricing (Stage 3 C4/C5 evidence) — measured neutral to
  negative; the acceptance probe already prices the accepted tail over the same
  gap horizon the baseline uses everywhere else.
- Predicting or hedging failed upgrades — the failures are exogenous and
  unknowable at plan time.
- Pre-emptive closures before an amendment/withdrawal/exploit is known — the
  service cannot know future events; exposures are priced with current state.
- Steering targets away from accepted advisories' ranges with post-expiry
  penalties — included in the probe (its "would newly open" edit); measured
  byte-identical on 6 of 7 kinds.
