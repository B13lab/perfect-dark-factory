# Stage 4 Strategist addendum — the record applies to the latency-fixed baseline

Status: **NO CANDIDATE** on baseline product `4bcd71129df7bfa2eb17263529ba38dc114be0e8`
(latency fix 3, verified PASS by Verifier take 4 at `37df6f9`). The Stage 4
Strategist record (`notes/stage-4-strategist.md`, commit
`31b7e89b0343b86a6841b79a560aa8ec93684d79`, written against `30be349`) still
applies unchanged: the two-candidate budget stays unspent. Held-out remains
UNRUN on this revision.

## What I reviewed

Product diff `30be349..4bcd711` (only `stage-4/app.py` changes; stages 1–3
untouched), Builder's fix record (`notes/state/builder.md`) and the Verifier's
take-4 evidence (`notes/state/verifier.md`).

The diff is a latency-only refactor. Grouped by mechanism:

1. **Fine-grained cache invalidation.** `_replay_version`, `_dep_scan_ver`,
   `_aid_ver` bump exactly on the inputs their caches consume (scan inserts,
   advisory revisions/flags), so replay, opened-day, advisory-state and
   packages-at caches survive unrelated accepted requests. Whole-cache clears
   inside a request are replaced by single-entry eviction. Every cache key
   still fully determines its value.
2. **Prefix-moment replay.** `exposures_replay`/`_pair_opened_day` now walk
   per-package version-change moments (`_scan_changes`) and per-advisory
   revision segments (`_rev_segments`) with a day-prefix bisect. Holding can
   only flip at a version change or a holding-relevant revision change, and a
   day bound selects a prefix, which commutes with change compression — the
   walk sees the same merged (day, seq) moments as before, minus no-flip ones.
   Per-package fingerprints (count + acceptance-seq sum of the included
   change prefix) replace the old per-deployment fingerprints; equal
   fingerprints at the same limit still identify the same included history.
3. **Closed-form `_future_integral`.** The exploited and overdue factors each
   switch once, so `[day, day+gap)` has at most three constant-factor
   segments; the segment sums give the same integer total as the per-day loop.
4. **Planner memoization, same decisions.** `accepted_on`, `windowed`,
   `frozen_cached` memoize values the planner asked for repeatedly;
   `candidates` takes the bisect suffix of the sorted releases (same list,
   same order as the `okey > rkey` filter); `closers` computes the complement
   of the advisory's excluded intervals by bisection over the same sorted
   candidates (same output list and order); the ranking pass uses
   `closers_nonempty` (the ranking only ever used emptiness) and
   `weight_on(..., assume_unaccepted=True)` only on rows already known
   non-accepted, where the acceptance check would not have zeroed the weight.
   Every sort key and decision value is unchanged.
5. **Group-pass stamps and `find_neg`.** Negative answers are memoized per
   `(deployment, epoch)` / `(deployment, advisory, dfs-flag, epoch)`. This is
   sound: below full slots every target fits (`slots_used + 1 <= slots`), and
   at full slots no new target can enter `used_targets` — the only admissible
   additions are targets already in `used_targets` (shared targets cost no
   slot), which do not change the set — so a slot-caused failure is final,
   while `single_ok` depends only on the deployment's own plan (the epoch).
   The group stamp additionally rescans when a slot-failed target has since
   been taken. The `closed_by_plan` call in the ranked walk is replaced by the
   identical inline check.

Endpoint-level changes (`get_exposures` paged walk over the cached sorted
replay keys; `get_summary` summing `assume_unaccepted` weights only for
non-accepted rows) reproduce the same pages, `has_more` flags and risk totals:
accepted rows contributed exactly 0 before and are skipped now.

## Conclusion

- **No planner decision or ordering changed.** By construction every memoized
  value, bisected list, rank key and negative memo is derived from the same
  inputs as before; empirically the Verifier's take 4 measured all 24
  full-size validation losses **and quarter bytes** identical to baseline2
  (0 regressions, 282,244 requests) with 59/0/0 own checks twice and an
  official checker pass.
- **No new improvement opportunity.** The diff changes how fast the planner
  answers, not what it may consider: no input the baseline ignored became
  visible, no resource sharing changed, no cost-vs-delay trade-off moved. The
  only Stage 4 planner-relevant asymmetry remains accepted-risk horizon
  pricing (probe C4-1: 1.0 SE on the paired tune measurement, keep rule > 2 SE
  fails; structural census caps the lever). Nothing in the latency fix
  reopens it — the acceptance handling, gap pricing and ranked walk are
  semantically identical.
- **Held-out:** UNRUN on `4bcd711` (confirmed in `notes/state/verifier.md`;
  reserved for the single post-freeze re-measurement).

Next seat: Lead requests the final Verifier verdict with the held-out
re-measurement on this fixed revision.
