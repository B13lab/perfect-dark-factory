# Strategist state

## Current task
Stage 4, Work Item 4 — strategist record COMPLETE. No candidate proposed; the
verified Stage 4 baseline stays. Record branch `strategist/stage-4` from
`23e1d483a92415f77b471b80c1c587d8d5214877`, notes-only.

## Outcome
NO CANDIDATE. The only planner-relevant Stage 4 lever (accepted-risk: the
planner drops an exposure accepted on the plan day for every covered day and
never closes it during the acceptance window, although it resumes overdue
weight after `until`) was built as the surgical variant C4-1 (acceptance-aware
horizon pricing in `compute_plan`) and measured on 7 full-size tune kinds
against the baseline on identical seeds: 6 of 7 byte-identical, one (+970 of
356,550,219 in `known`-tune) — mean 138.6 vs SE 138.6, i.e. 1.0 SE, not > 2 SE;
keep rule fails. Structural evidence: the generator's acceptance targets prefer
unclosable exposures (10 of 16 assessable validation rows have zero closers);
closable ones are closed by the baseline at the first window after expiry, so
the lever's ceiling is ~7 days of overdue weight per case, in ≤ ~9 of 24
validation kinds — the mean cannot exceed 2 SE. All other Stage 4 families
(amendments, withdrawals, `since`, late scans, `known`, imports, failed
upgrades) have no loss-bearing planner asymmetry; Stage 3's structural findings
(slots unbound, ordering neutral, horizon pricing neutral-to-negative, search
breadth empty) carry over. Full analysis and numbers in
`notes/stage-4-strategist.md`.

## Revision
Branch `strategist/stage-4`; changed files: `notes/state/strategist.md`,
`notes/usage/strategist.md`, `notes/stage-4-strategist.md`,
`notes/decisions.md`. No product source changed; `stage-1/`–`stage-4/`
untouched; `notes/checks/`, requirements and contracts untouched. Held-out
split UNRUN.

## Open items
- Tool defect carried from Stage 3 (recorded in the strategist record):
  `stage4_loss` reuses `s3.make_quarter`, so the `_add_bundles` tune seeds for
  `requires-shared`/`requires-staggered` (e.g. `stage2-tune` indices 15/16)
  still emit quarters failing at day 179 with a scan 409 `unknown_release`.
  Validation split unaffected. Tune seeds only; my probe kinds avoided them.
- No containers or background processes were started; nothing to clean up.

## Next action
Record posted to the room with Lead and Verifier tagged; read-back confirmed.
End the turn. No verifier measurement is requested (no candidate). Resume from
this file when the Lead opens the next work item (Stage 4 integration and the
single post-freeze final verdict are the Lead's and Verifier's seat).
