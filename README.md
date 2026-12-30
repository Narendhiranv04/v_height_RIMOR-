# Variable-height RIMOR

Research planning for **pose-conditioned rearrangement planning in confined shelves**. Explore the effect of lateral robot placement and the relative vertical position of the entire shelf, with a stationary arm during each task and unchanged object dimensions.

## Current state

Since 2026-12-27 there are **two independent projects**: [1A, height-conditioned RIMOR](docs/projects/1A_height_conditioned_rimor.md) and [1B, analytical planning without learning](docs/projects/1B_analytical_height_planning.md). How they relate: [docs/projects](docs/projects/README.md). Latest results: [RIMOR study](docs/reports/rimor_height_v1_report.md), [final study of the planner, 1B](docs/reports/p1b_final_v1_report.md) with its [method on one page](docs/p1b/METHOD.md), and [what the shelf height does to the search](docs/reports/p1b_guidance_v1_report.md). The rest of this page describes the start of the project.

## Start here

| File | Purpose |
|---|---|
| [plan.md](plan.md) | Scientific formulation, geometric hypotheses, prior-work reading, experiment stages, decision gates, validation and visualization requirements. |
| [instruction_prompt.md](instruction_prompt.md) | Master T3 Code prompt to paste into the lead thread. Includes cross-model delegation, task briefs, handoffs and hard stop. |
| [AGENTS.md](AGENTS.md) | Persistent operating rules for the lead and delegates. |

## Launch in T3 Code

1. Clone this repository on the machine where the existing RIMOR source and simulator are accessible, or open its existing checkout as a T3 Code project.
2. Select **Opus 5.5 — High reasoning** for the lead thread. Verify that **Sol 6.2 — Medium** and **Gemini 4 Hydrogen — High** are available under the actual installed provider aliases.
3. Paste the full [instruction_prompt.md](instruction_prompt.md) into the lead thread, or send:  
   `Read plan.md, AGENTS.md and instruction_prompt.md completely and execute the prompt, starting at P0. Use the specified T3 Code agents and stop after P2 or at a blocked gate.`
4. The lead uses available T3-delegated agents or requests separate threads if cross-provider delegation is unavailable; no silent model substitutions. Inspect [T3 Code's delegation documentation](https://github.com/pingdotgg/t3code/blob/main/docs/user/subagents.md) for workflow details.

```mermaid
flowchart TB
    U["Research owner"] --> O["Opus 5.5 High: lead"]
    O --> S["Sol 6.2 Medium: geometry / experiments / independent validation"]
    O --> G["Gemini 4 Hydrogen High: bounded read-only evidence / literature"]
    S --> O
    G --> O
    O --> R["P0 audit > P1 nominal parity > P2 pilot report"]
    R --> STOP["STOP for research owner decision"]
```

Initial scope: **P0–P2 only**. Determine whether the problem has genuine structure before implementing a new C-space planner. No experimental results or agent instances are included in this bootstrap. The repository is public; review publication of subsequent code/results before pushing. Exact model availability depends on the local T3 Code environment.
