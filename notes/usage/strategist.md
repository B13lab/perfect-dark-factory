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
