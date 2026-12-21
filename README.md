# Perfect: Dark Factory entry

Team **Perfect** · track **exposure** · Starfield Labs × Band Dark Factory Hackathon, December 2026

A five-seat Band factory (Lead, Builder, Verifier, Strategist, Reserve) built all four stages of
the Exposure service from one human dispatch. Every stage closed only after an independent
Verifier PASS and a `stage-N-locked` tag.

**The app.** The Exposure service tracks which of up to 300 deployments run a package version
named in a security advisory, and plans upgrades inside each deployment's maintenance windows and
a daily slot limit, so the quarter's risk-weighted exposure (criticality × severity, ×10 once
exploited, ×5 past fix-by) stays as low as possible. It also serves an ops dashboard at `/dashboard`.

<p>
<img src="docs/dashboard-desktop.png" alt="Stage 4 dashboard, desktop" width="68%">
<img src="docs/dashboard-phone.png" alt="Stage 4 dashboard, phone width 390 px" width="22%">
</p>

Screenshots taken by the team after the run from the unchanged `stage-4-locked` build, with a
generated quarter loaded; the ops token field was cleared before capture.

## How to read this repository

| Path | What it is |
|---|---|
| `FACTORY.md` | the factory: seats, design choices, what it caught, failures, costs, how to reproduce it. Start here |
| `mandates/` | one standing-instruction file per seat, each naming its harness and model |
| `room.json` | the full Band room of the submitted run, downloaded unchanged |
| `usage.json` | token usage from `harness usage` (Codex seat only; OpenCode seats are reported in `FACTORY.md`) |
| `stage-1/` … `stage-4/` | one complete, buildable service per stage, each with its `Dockerfile` and `RUN.md` |
| `notes/` | the seats' working record: requirement registries, checks, measurements, decisions, state and usage logs |

Tags `stage-1-locked` … `stage-4-locked` mark the revision that received each stage's FINAL PASS.
The submitted revision for stage 4 is `21922bc603f5aabf3cbb7c0082c06fc6ba3695b5`. Branches
`builder/*`, `verifier/*`, `strategist/*` and `reserve/*` are kept as the seats left them,
including the rejected Strategist candidate.

All product code and notes were written by the seats in the room. `README.md` and `FACTORY.md`
were written by the team after the run.
