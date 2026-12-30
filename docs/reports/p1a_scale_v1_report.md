# Report `p1a-scale-v1`: more objects do not open a place for the learned recipe

Project 1A, 2026-12-30. Lead: Claude Opus 5.6. [Protocol](../protocols/p1a_scale_v1.md), committed before the scenes were planned on. 15 new scenes, one height each, 30 runs and 10 more after an audit. **Five scenes per condition show orders of magnitude, no rates.**

> **Correction, 2026-12-30.** The first version of this page called the learned arm "RIMOR with the table". An audit of the raw rows found that the runs had used RIMOR's networks **alone** (TA2, no table was read). The arm that the protocol meant (TB2, networks and table) was then run on the same five scenes with the same limits, with the table alone (TD2) as control. Both solve **0 of 5** as well. The decision does not change, the numbers for judging do. An independent review (P1B-HR, Opus 5.6 Medium, read-only) recomputed the ten runs and accepted this correction.

## Answer

**The recipe "RIMOR with height, trained on this shelf" is closed.** The third condition of the rule is not met anywhere: where the networks can be used, none of the plans that were tried is executable, with or without the table, and the time saved in the search is lost many times over in failed motion planning.

| Other objects | Arm | Search or judging, mean CPU s | Solved | Plans tried in motion planning, per scene |
|---|---|---|---|---|
| 12 | M7X, exact geometry | 36.9 | 3 of 5 | 1 to 83 |
| 12 | networks and table (TB2), *the intended arm* | 8.7 | **0 of 5** | 25 to 332 |
| 12 | table alone (TD2), control | 4.7 | **0 of 5** | 47 to 361 |
| 12 | networks alone (TA2), *run by mistake first* | 4.0 | **0 of 5** | 51 to 483 |
| 18 | M7X | 65.3 | 1 of 5 | |
| 24 | M7X | 56.7 | 0 of 5 | |
| 18, 24 | networks | *input not supported, no result* | – | – |

*Budget 93.72 CPU s, at most five relocations.* One of the scenes with 24 objects is **certified infeasible for at most five relocations in this grammar**: the hand alone, without the arm, shows at any height that more than five objects would have to leave. The other open scenes are UNKNOWN.

**Rule by rule.**

1. *Search above 30 s:* met by M7X in all three conditions.
2. *Judging below a third of it:* met with 12 objects (8.7 of 36.9 s with the table). With 18 and 24 it **cannot be measured**: the frozen networks cannot be applied to scenes this full. The ten runs ended with an error at the start and are counted as not representable, not as failures of learning.
3. *A plausible gain of the whole run:* **not met.** With 12 objects judging saves about 28 s of search, but 0 of 5 scenes are solved in 94 s, against 3 of 5.

**Is the cost of geometry a cost of M7X?** Mostly. Project 1B's newer search JV8 (first plan, up to eight relocations), run on the same 15 scenes from its own branch, needs 6 s of search with 12 objects and solves 5 of 5. With 18 it needs 40 s and solves 3 of 5, with 24 it needs 29 s, solves none, and ends because its samples are exhausted. So the opening that M7X leaves at 12 objects is closed by better geometry. At 18 objects on 36 places exact search is expensive. That would be the only place left to look. It needs networks for such scenes, and there is no sign yet that they would propose executable plans.

## What was not done

The larger shelf and the finer grid of the original plan are not representable either, and training was not allowed. So this study does **not** show that learning cannot pay on a larger shelf. It shows that the present recipe gives no reason to pay for finding out.

## Decision

- **1A ends as a method.** No training is recommended.
- What remains is a negative result with controls: where a changed shelf height has to enter a learned rearrangement planner (in the geometry), and what a cheap learned judgement adds on top (nothing that was measurable in first plans). It could be a section or an appendix of a paper on 1B. Alone it needs a released learned baseline and a second workspace.
- *It would be opened again by* a condition with more than 30 s of exact search in which a learned proposer reaches a success rate of first plans near that of geometry.

**Cost.** 0.41 CPU h for this study, 0.26 h for the ten runs after the audit, 0.43 h for JV8 and XL8 on the same scenes (counted for Project 1B). No GPU.
