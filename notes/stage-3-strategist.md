# Stage 3 strategist record (Work Item 4)

Recorded by Strategist on branch `strategist/stage-3` from `11cebe93212c581ef2acdf23b638ec42bca47d1d`.
**No candidate is proposed. The verified Stage 3 baseline (`30f6f13133d96530afd39e5d6f3fc884bd51a9e4`
product code, baseline PASS at Verifier head `220d19c62081f31618164f2d31119fef70110e5e`) stays.**
The two-candidate later-stage budget is deliberately left unspent: four planner
variants and one search-breadth variant were built and measured locally, and
none beat the baseline; the keep rule ("no measurement supports the candidate —
the simpler verified version stays") applies.

## Starting position

Baseline quality (Verifier, full stated volume, validation split, 17 named
kinds, paired vs the Stage 3 starting policy): 17/17 valid, 0 regressions, mean
difference 905,577,505.765, SE 111,808,996.927, slowest normal response 0.423 s
at full volume (under the 0.5 s half-limit). Held-out split UNRUN (untouched by
Strategist, as required).

## First written down from the specification

- Inputs the baseline could ignore: unbounded advisory ranges (`fixed: null` —
  only in `null-ranges`-style inputs), requirements between packages (rule 3),
  coordinated sets (rule 4), `as_of` history (no loss effect), yanks/freezes.
- Shared resources: the day's `slots` (one per plain upgrade, one per distinct
  non-plain target across the whole fleet), the deployment's window day.
- Costs that grow with delay: the per-day exposure weight integral
  (crit × severity × exploited ×10 × overdue ×5) over the gap to the next
  upgrade opportunity and, for exposures nothing can ever close, to the end of
  the stated period.

## Local measurement setup (all foreground, time-limited; raw under `C:\df\work\strat_s3\`)

In-process plays of full-size tune-split quarters (seeds disjoint from the
validation split; `stage2-tune` family), driving `stage-3/app.py` through
`app.dispatch` with the scorer's own `stage3_loss.Oracle` as judge
(`C:\df\work\strat_s3_ab.py`). Every plan was validated with the oracle's
`validate` (rules 3 and 4) — no local play ever broke. Per kind and variant the
oracle quarter loss and the slowest `compute_plan` call were recorded.
Instrumented copies measured: plans where the walk ends with slots exhausted,
coordinated-set attempts (`find_set` singles hit / DFS run / DFS hit), and
upgrades that enter an unbounded advisory range.

## What was measured (tune split, full size, one seed per kind)

Baseline (product `30f6f13`) tune losses: mixed 413,524,187; zero-slots
728,268,323; max-volume 1,631,990,150; requires 520,844,136; windows-change
406,666,944; null-ranges 4,031,879,519. Do-nothing floors (same seeds, no
plans): mixed 2,262,871,976; zero-slots 2,642,960,213; max-volume 4,493,921,195;
requires 2,427,072,641; windows-change 2,055,653,361; null-ranges 5,045,545,591.
The baseline already captures 64–82% of the closable headroom per kind
(null-ranges ~100% of what any planner can reach — see below).

Key structural findings:

- **Slots never bind.** Plans end with `slots_used` ≈ 3,900–4,400 against
  totals of 65,000–73,300 per play (`slots_bound` = 0 on every plan day except
  the literal zero-slot days of `zero-slots`). Coordinated sets fire heavily
  (hundreds of sets per play; `find_set` DFS runs thousands of times), so the
  coordinated machinery is exercised, but slot competition never decides
  anything.
- **The remaining loss is structural, not decisional.** Per cause: (1)
  unclosable exposures (unbounded ranges, yanked-only closers) — measured by
  the do-nothing floors; (2) unavoidable waits — window recurrence, freezes,
  release timing, mid-period deploys; (3) refused closures. Class (3) was
  tested directly and the refusals are correct on these inputs (below).

## Variants built and measured (each on the same tune seeds as its baseline)

1. **C1 — integral-ordered coordinated walk** (`ranked` by the best closer's
   gap-integral net instead of the instantaneous `weight_on` snapshot):
   byte-identical losses on all five kinds tested. With slots unbound the walk
   adds every set that fits regardless of order; only the marginal last slots
   could depend on order, and they never did.
2. **C2 — net-ordered coordinated-set seeds** (`initial_targets` led by the
   best-net closers instead of the oldest three): byte-identical losses on all
   five kinds. All closers have already failed as singles when the DFS runs;
   the same valid set is found from whichever seed produces one.
3. **C3 — horizon-priced unclosable openings** (entering an unbounded range
   priced to the end of the stated 180-day period instead of one gap):
   null-ranges tune 4,031,834,184 — better than baseline by only 45,335
   (0.001%). Crossing into an unbounded range trades one permanent exposure
   against another (the closed advisory also stays open to period end when its
   only closers cross), so the trades nearly cancel.
4. **C4 — C3 plus full-period-priced closing gains** ("close now or never"
   instead of "close now or next window"): null-ranges tune 4,031,859,812 —
   ≈ baseline.
5. **C5 — full-period-priced closing gains alone**: worse than baseline on all
   five clean kinds (mixed +394,083; requires +10,278; windows-change +104,134;
   max-volume +29,692; zero-slots +40,440). The gap-priced refusals are right:
   paying one gap-window of a newly opened bounded exposure to close another
   exposure is, on these inputs, correctly rejected by the gap comparison.
6. **C6 — widened coordinated search** (`find_set` node budget 36→200,
   `dfs_budget` 900→5000): byte-identical loss on requires tune. The bounded
   search already finds the sets that exist.

Two candidate pairs in a row showed no gain, so per the working rules the
remaining losses were sorted by cause (above) before any further change; the
causes are all structural or already optimal, so no further candidate is
proposed.

## Latency note

All variants ran in-process; slowest `compute_plan` calls stayed in the
0.08–0.44 s range, matching the baseline build's own timings on the same cases.
No HTTP service, container or background job was started for this item; nothing
to clean up (`docker ps` untouched).

## Tool defect found (for the Verifier, recorded here; `notes/checks/` untouched)

The scorer's bundle-wave generator (`stage3_loss._add_bundles`) can drop a
release row that deploy rows still reference: tune seeds of
`requires-shared`/`requires-staggered` (e.g. `stage2-tune` indices 15 and 16)
fail at day 179 with a scan 409 `unknown_release` (d213 / d143) — a quarter the
generator itself deems invalid. The validation split's 17 cases are unaffected
(the Verifier's runs are clean). Flagged as a generator edge case only; no
local conclusions above depend on the broken seeds.

## Scope guards

- `stage-1/`, `stage-2/` untouched (byte-identical to the locks).
- `notes/checks/`, `notes/requirements*.md`, `notes/stage-*-contract.md`
  untouched.
- No product change was committed: with no candidate, there is nothing to keep.
- Held-out split not run, not generated, not analysed.

## Rejected alternatives

- Slot-ordering / ride rules (the Stage 2 ride family): slots do not bind at
  Stage 3 full volume, so no slot reallocation can change any plan.
- Pre-emptive upgrades before a future advisory is published: the service
  cannot know future advisories; exposures open at publication.
- Net-aware coordinated-DFS helper choice: the DFS's helper choices never
  changed a found set on the measured inputs (C2/C6 evidence), so the added
  computation buys nothing measurable.
- Fixed 180-day horizon pricing: measured neutral (C3/C4) to negative (C5).
