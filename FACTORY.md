# FACTORY.md

Team Perfect · track `exposure` · submitted run: room `dark-factory-r5`

## Run at a glance

| | |
|---|---|
| Stages completed | 4 of 4, each locked with a `stage-N-locked` tag |
| Submitted revision | `stage-4-locked` = `21922bc603f5aabf3cbb7c0082c06fc6ba3695b5` |
| Official harness on that revision | `harness run --stage 4 --mode isolated` on a clean clone: stages 1-4 pass, "claimed stage: 4 on the shipped checks" (shipped checks are a portion of the judging tests) |
| Human input | one human dispatch in Band (19.12 23:14 Kyiv); no follow-up instructions in the room. A team member changed Reserve's local permissions during stage 3; Reserve was not invoked again after the change (see Failures and disclosures) |
| Seats | 5 (Lead, Builder, Verifier, Strategist, Reserve) |
| Wall-clock time, dispatch to final report | 32 h 17 min |
| Stage 3 validation kinds with identical losses after the latency fix | 17/17 |
| Stage 4 held-out cases valid, regressions | 24/24, 0 |
| Builder resumed by the Lead after idle reaping (stage 4) | 2 |
| Slowest normal endpoint, final stage-4 validation (our own measurement) | 0.3718 s over 1,154,756 timed calls |

`main` is one Lead notes commit past `stage-4-locked`, touching three files (`notes/decisions.md`,
`notes/state/lead.md`, `notes/usage/lead.md`). The code of all four stage folders is identical
on both.

**The review that mattered most.** On stage 4 the shipped checker passed the Builder's first
revision (stages 1-4 pass). The Verifier still blocked it: at full stated volume, late-period
`POST /plans` took 0.81-0.99 s, within 0.2 s of the 1 s per-request timeout. It took three
Builder revisions and three more Verifier verdicts to get the final revision to a slowest normal
call of 0.3718 s with plan results identical case by case. The same pattern on stage 3 caught
calls that actually broke the 1 s limit (up to 2.586 s).

## Seats

| Seat | Harness | Model | Provider | Effort | Owns |
|---|---|---|---|---|---|
| Lead | OpenCode | deepseek-v4.1-flash | OpenCode Go | high | stages, work items, routing, merges into `main`, lock tags. Writes no product code, no tests |
| Builder | OpenCode | muse-ember-1.1 | OpenCode Go | high | product code; runs its own measurements to confirm a fix before reporting it |
| Verifier | OpenCode | hy4-flash | OpenCode Go | high | requirement registry, checks, measurement tools, every verdict. Never reads product source to decide |
| Strategist | OpenCode | glm-5.3-flash | OpenCode Go | high | a better approach than the baseline, on a revision that already passed. Its record is required before a stage can close |
| Reserve | Codex | gpt-6.1-terra | OpenAI | high | the unfinished item of a seat that is silent or out of quota |

Full standing instructions: `mandates/`. Each seat ran from its own config home. OpenCode seats:
project config and Claude Code compatibility disabled, skill permission set to deny. Reserve: a
separate Codex home with no `AGENTS.md` and an empty skills folder. All seats started with empty
memory.

## How a stage runs

```mermaid
flowchart TD
    D[Single human dispatch] --> L[Lead reads the whole stage spec]
    L --> V[Verifier: numbered requirement registry, checks, measurement tools]
    V -->|prep done| B[Builder implements]
    B --> C[Verifier: clean checkout, network off, checker once, own checks twice]
    C -->|BLOCKED, quoting the spec line| B
    C -->|baseline PASS| S[Strategist: measured candidate or measured 'no better candidate']
    S --> M[Verifier measures any candidate, paired, same cases]
    M --> F[Final verdict on the integrated revision, held-out run once after freeze]
    F -->|BLOCKED| B
    F -->|PASS| G[Lead fast-forwards main, tags stage-N-locked]
    G --> N[Next spec is opened only now]
    L -.->|confirmed stalled seat| R[Reserve takes the item over]
```

Why these five roles:

- The Lead holds the whole picture and nothing else, so it never has to judge its own code.
- The Builder only implements, so its context stays on the product.
- The Verifier is the independent control with the power to stop integration. It never reads
  product source to decide, only the spec and the running service.
- The Strategist explores alternatives without risking a revision that already passed.
- The Reserve runs on a different provider (Codex/OpenAI vs OpenCode Go), so one provider or one
  stuck seat cannot stop the run.

Design choices and why:

- **The author never accepts its own work.** A seat that wrote any part of a change cannot give
  its verdict, and the Strategist's candidates are measured by the Verifier.
- **Verdicts quote the spec.** A BLOCKED names the requirement line it breaks. In earlier practice
  runs, a reviewer without this rule invented a requirement and pushed the Builder to remove a
  safeguard.
- **Simplest supported reading.** The Lead resolves ambiguity with the simplest reading the text
  supports and records it in `notes/decisions.md`. Nobody waits for a person.
- **Latency headroom as a gate.** Normal endpoints must stay under half of the 1 s limit at full
  volume. A service at 0.9 s passes the shipped checks but has little headroom and may time out on a
  slower grading machine.
- **Files and git over memory.** Every wake-up starts with the seat's `notes/state/<seat>.md`
  and `git log`. Context compaction, restarts and lost sessions cost time, not work.

## Who did the work

| Seat | Commits | Room messages | Tool calls |
|---|---:|---:|---:|
| Lead | 23 | 53 | 1,139 |
| Builder | 9 | 22 | 1,141 |
| Verifier | 31 | 48 | 2,366 |
| Strategist | 7 | 13 | 328 |
| Reserve | 0 | 2 | 0 |

Commits are counted by the seat prefix in the commit subject (all seats commit under one Git
identity); messages and tool calls come from the room log.

## Timeline (Kyiv time, UTC+2)

Lock times are the moment `main` was fast-forwarded to the final PASS revision (git reflog).

| Event | Time | Stage took |
|---|---|---|
| Dispatch | 19.12 23:14 | |
| Stage 1 locked | 20.12 01:50 | 2 h 36 min |
| Stage 2 locked | 20.12 04:44 | 2 h 54 min |
| Stage 3 locked | 20.12 16:30 | 11 h 46 min |
| Stage 4 locked | 21.12 07:26 | 14 h 56 min |
| Lead final report | 21.12 07:31 | |

`room.json` holds 13,265 messages; 13,263 are from seats. The two human entries are the join
event and the dispatch. There were no routine pings or other automated human-side messages.

## Reviews that changed the code

| Stage | Verdict | What it found | Fixed by | Confirmed |
|---|---|---|---|---|
| 3 | BLOCKED `bd0f484` | normal endpoints over the 1 s timeout at full volume: `POST /plans` 1.622 s, `POST /releases` 2.586 s, `GET /deployments/{id}?as_of` 1.408 s | Builder `30f6f13` | baseline PASS `220d19c`: all normal endpoints ≤ 0.423 s, losses identical on 17/17 case kinds |
| 4 | BLOCKED `8c971b6` | shipped checker passed, but late-period `POST /plans` 0.81-0.99 s at full volume | Builder `30be349` | baseline PASS `f122017`: slowest normal 0.292 s, 24 kinds identical losses |
| 4 | final BLOCKED `23bc814` | held-out quality better, but `POST /plans` 0.7386 s and `GET /exposures` 0.5752 s on one held-out case | Builder `e721f09` | BLOCKED again |
| 4 | take 3 BLOCKED `edf2795` | `POST /plans` 0.8011 s on a max-volume tuning seed, reproducible | Builder `4bcd711` | baseline PASS `37df6f9`, then FINAL PASS `21922bc`: slowest normal 0.3718 s, `POST /plans` max 0.3453 s |

Where to see one full loop in `room.json` (message ids, UTC):

- Verifier, Stage 4 baseline BLOCKED on `8c971b6`: `659fa79a-828c-4585-b6dc-cd5b7892787f` (20.12 17:29)
- Lead hands the fix to the Builder: `2fec6547-2d0f-4ef0-a64c-8ff41adce896` (17:29)
- Builder reports fix `30be349`: `ed0eafac-442a-4624-a18a-42efe67ef62b` (17:56)
- Lead asks for a fresh verdict: `8f953436-65af-4d6e-bda6-4dd26dee6642` (17:57)
- Verifier baseline PASS `f122017`: `ebbab8ed-a62a-4733-98c5-066fa65a1dd3` (18:48)

Every latency fix had to leave plan outcomes unchanged; the Verifier compared losses case by case
before accepting it.

## Final stage-4 measurement (our own checks, not the judges' hidden tests)

| | |
|---|---|
| Full-size held-out cases | 24 valid of 24, 0 broken |
| Regressions against the starting policy | 0 |
| Loss vs the spec's starting policy (loss = sum over days of the weights of exposures still open, §11) | mean reduction 721,194,622 per quarter (SE 74,259,625); summed over the 24 cases, 12.76 bn against 30.07 bn, 57.6% lower |
| Mean quarter score (spec formula `quarter_score` in `notes/checks/stage1_loss.py`: 100 × share of the starting policy's loss removed, capped 0-100) | 61.5 / 100 over the 24 held-out cases, median 69.7, no case below 0; our own cases, not the organizers' quarters |
| Timed calls | 1,154,756, zero timeouts |
| Normal calls over 0.5 s | 0 |

The official Exposure score is computed by the organizers on their own quarters.

## Decisions to keep or reject a change

The Strategist may propose a candidate only after a baseline PASS. A candidate is kept only if,
on the same validation cases, it beats the baseline by more than two standard errors and is still
better with its best case left out. A candidate that breaks a requirement is excluded.

| Stage | Strategist record | Outcome |
|---|---|---|
| 1 | no candidate: the planner was already exact on the measured inputs | baseline kept |
| 2 | "bought-version rides" candidate `6cb24d7`, measured by the Verifier on 14 full-size cases | mean paired difference 0.0, rejected |
| 3 | four planner variants and one search variant built and measured locally | none beat the baseline, budget left unspent |
| 4 | acceptance-aware pricing | +1.0 SE on 7 tuning kinds, below the 2 SE bar, not proposed |

The factory turned down every extra piece of complexity that did not pay for itself.

## Failures and disclosures

- **Reserve came up read-only (stage 3).** At 08:37 the Lead documented about 40 minutes with no
  Verifier activity and handed the item to Reserve. Reserve's sandbox blocked every command; it
  answered NOT RUN twice (08:38 and 09:45) instead of guessing. At 09:56 the Lead reinstated the
  Verifier. About 1 h 20 min was lost.
- **Human change to Reserve's configuration.** At 10:07 on 20.12 a team member edited Reserve's
  local Codex permissions file after these two failures. Reserve was never invoked again in the
  run, wrote no code and posted nothing after 09:45. We disclose it because it was a human change
  to a seat during the run.
- **Reaped seats.** Band stops an idle runtime after about 10 minutes. The Lead resumed the
  Builder after this (twice on stage 4); seats continued from their state files. One held-out
  measurement was resumed in chunks after a reap, with no earlier partial result kept.
- **Held-out measured twice on stage 4.** The first final verdict was BLOCKED on latency only.
  After the latency fix, held-out was measured once more on the fixed revision. Per-case losses
  matched the first run exactly (24/24). This second run is not a blind first measurement, and no
  tuning was done against held-out losses.

## Context and memory

- Each seat keeps its own session; nothing is shared between seats except the room, git and
  `notes/`.
- OpenCode seats compact automatically with a 60% buffer. Reserve (Codex) is configured with a 400k window
  and automatic compaction at 320k; Codex telemetry reported an effective window of 380k.
- After compaction, a restart or a lost session, a seat rebuilds its state from
  `notes/state/<seat>.md`, `git log` and the open handoffs in the room. The Lead re-sends the full
  requirement text in every handoff, never "see above".

## Cost and usage

Subscriptions: one OpenCode Go plan at $10/month shared by Lead, Builder, Verifier and Strategist,
and Codex at $20/month (Reserve). No other paid services. OpenCode Go does not bill per call, so the harness shows a
per-token cost of 0; the run used about 32 hours of these subscriptions.
R5 itself made 4,636 model requests on the Go plan, 0.67 bn tokens (input, output, reasoning and cache
read in the table below; counted from the seats' OpenCode databases). The OpenCode Go dashboard for the
billing period 14.12.2026 to 14.01.2027, read on 21.12, shows 29,064 requests and 3.4 bn tokens in total,
36% of the monthly limit; that total also covers our rehearsal runs and other projects on the same plan.
R5 is about 16% of those requests and 20% of those tokens, roughly 7% of the $10 plan by token share.

OpenCode seats are not visible to `harness usage`; the numbers below come from each seat's
OpenCode session database for this run.

| Seat | Sessions | Input tokens | Output tokens | Reasoning tokens | Cache read |
|---|---:|---:|---:|---:|---:|
| Lead | 1 | 1,914,274 | 328,739 | 152,125 | 234,535,296 |
| Builder | 20 | 2,240,203 | 295,829 | 269,296 | 135,013,644 |
| Verifier | 26 | 6,534,565 | 532,660 | 739,546 | 263,429,632 |
| Strategist | 18 | 3,614,141 | 76,738 | 218,683 | 22,008,000 |

Reserve (Codex) appears in `usage.json`. The Verifier spent the most, by design: verification,
measurement and held-out runs are where this factory puts its budget.

## How the factory evolved

| Run | Result | What we changed after it |
|---|---|---|
| R3 | stages 1-2 in 3 h 23 min | earlier mandate set; rehearsal only |
| R4 | 4 of 4 stages, final report after 6 h 59 min | already had the stage-lock tag gate and the half-limit latency gate. The Strategist was active only on stages 3-4 |
| R5 (submitted) | 4 of 4 stages, 32 h 17 min | Strategist on every stage with a candidate budget and a one-hour timebox; Verifier must cover every event type and timing the spec allows, including mid-period events, and record requirements outside the automated checks; Builder checks desktop and phone layouts of the dashboard |

We traded speed for depth of verification on purpose. Part of the extra time in R5 was
coordination: a stalled Verifier, the Reserve failure and reaped seats.

## Reproduce, and reuse for another problem

1. Versions used: Band 0.6.3, OpenCode 2.6.6, Codex CLI 0.179.0, Docker 29.7.2, WSL 2 with
   Ubuntu 24.04, Python 3.12.3 for the event harness, Git 2.43. Each service container gets
   2 vCPU / 3 GiB.
2. Create five Band seats with the harness and model from the table. Give each its own config
   home: for OpenCode set `XDG_CONFIG_HOME`/`XDG_DATA_HOME` to a per-seat folder,
   `OPENCODE_DISABLE_PROJECT_CONFIG=1`, `OPENCODE_DISABLE_CLAUDE_CODE=1`, `"permission": {"skill": {"*": "deny"}}`
   and `"compaction": {"auto": true, "buffer": "60%"}`; for Codex a separate `CODEX_HOME`. Empty memory.
   Load the seat's file from `mandates/` as its only standing instructions. Before dispatch, ask
   each seat to write and commit a scratch file and delete it, so a read-only seat is caught early.
3. Seats need Git, Docker and browser access to the result repository and a raw-output folder
   outside it; heavy logs go there, the room gets one line and a path.
4. Create a fresh room and an empty result repository. Post one message to the Lead naming the
   repository, the spec files and the order of stages. Send nothing after it.
5. Done means: the Lead's final report in the room, a `stage-N-locked` tag for every stage pointing
   at the SHA that received that stage's FINAL PASS, and a Verifier FINAL PASS naming each locked SHA.
6. Check it yourself: `python -m harness run --track <track> --repo <clean clone> --stage 4 --mode isolated --out <dir>`
   should print `claimed stage: 4 on the shipped checks`.

The mandates name no track vocabulary. To point the factory at a different problem, change only
the dispatch message: the repository, the spec files and the order of the work.

## What we would change next

- A heartbeat for the whole room, so a turn that ends while every seat is idle is picked up
  automatically. Today the Lead's 30-second polling covers this only while the Lead itself is
  awake.
- A mandatory Git and file-write test for every seat, Reserve included, before the dispatch.
