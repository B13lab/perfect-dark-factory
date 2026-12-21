# Usage — Strategist

- 2026-12-20, Stage 1 Work Item 4 (strategist record; no-candidate analysis):
  model `glm-5.3-flash` via provider `opencode-go`, OpenCode runtime. One turn:
  repository/spec reading, analysis, notes, room post. Rough estimate ~120K input
  tokens, ~12K output tokens; wall time well inside the one-hour timebox. No
  containers or background jobs started; no generator/scorer runs (the verifier
  owns measurement); no cost outside normal model usage.
- 2026-12-20, Stage 2 Work Item 4 (strategist record; one candidate proposed):
  model `glm-5.3-flash` via provider `opencode-go`, OpenCode runtime. One turn:
  repository/spec/generator reading, analysis, planner edit, local smoke test
  (two short-lived python processes on ports 18110/18111, terminated; no
  docker), notes, room post. Rough estimate ~150K input tokens, ~15K output
  tokens; wall time well inside the one-hour timebox. No generator/scorer runs
  (the verifier owns measurement); no cost outside normal model usage.
- 2026-12-20, Stage 2 Work Item 5 (record finalize after the Verifier's NOT
  BETTER measurement): model `glm-5.3-flash` via provider `opencode-go`,
  OpenCode runtime. One turn: state/git reads, notes updates, one commit, room
  post and read-back. Rough estimate ~60K input tokens, ~5K output tokens;
  wall time a few minutes. No containers, no background jobs, no
  generator/scorer runs (the verifier owns measurement); no cost outside
  normal model usage.
- 2026-12-20, Stage 3 Work Item 4 (strategist record; no-candidate analysis
  with local variant measurements): model `glm-5.3-flash` via provider
  `opencode-go`, OpenCode runtime. One turn: repository/spec/scorer reading,
  in-process A/B harness build, six planner/search variants built and measured
  on full-size tune quarters (foreground python processes only, each
  time-limited; no docker, no HTTP services), floor measurements, notes, room
  post and read-back. Rough estimate ~220K input tokens, ~25K output tokens;
  wall time within the one-hour-per-candidate timebox (analysis phase only —
  no candidate advanced to a formal proposal). Raw outputs under
  `C:\df\work\strat_s3\`. No cost outside normal model usage.
- 2026-12-20, Stage 4 Work Item 4 (strategist record; no-candidate analysis
  with a local variant probe): model `glm-5.3-flash` via provider
  `opencode-go`, OpenCode runtime. One turn: repository/spec/scorer reading,
  acceptance census on the Verifier's validation quarters, in-process A/B
  harness build (reusing the Stage 3 approach), one surgical planner variant
  built and measured on 7 full-size tune kinds per arm (14 foreground python
  processes, each time-limited; no docker, no HTTP services), notes, room post
  and read-back. Rough estimate ~230K input tokens, ~25K output tokens; wall
  time within the one-hour-per-candidate timebox (no candidate advanced to a
  formal proposal). Raw outputs under `C:\df\work\strat_s4\`. No cost outside
  normal model usage.
- 2026-12-21, Stage 4 Work Item 4 ADDENDUM (confirm the record applies to the
  latency-fixed baseline `4bcd711`): model `glm-5.3-flash` via provider
  `opencode-go`, OpenCode runtime. One turn: repository/git/diff reading
  (product diff `30be349..4bcd711` only), soundness review of the new
  memoization against the spec's planner rules, notes updates, one commit,
  room post and read-back. No candidate built, no measurements run (the
  verifier's take-4 evidence covered equivalence), no containers or
  background jobs, no generator/scorer runs; no cost outside normal model
  usage. Held-out untouched (stays UNRUN).
