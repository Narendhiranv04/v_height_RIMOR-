# Report `p1a-scale-v1`: more objects do not open a place for the learned recipe

Project 1A, 2026-12-30. Lead: Claude Opus 5.6. [Protocol](../protocols/p1a_scale_v1.md), committed before the scenes were planned on. 15 new scenes, one height each, 30 runs. **Five scenes per condition show orders of magnitude, no rates.**

## Answer

**The recipe "RIMOR with height, trained on this shelf" is closed.** The third condition of the rule is not met anywhere: where the networks can be used, none of their plans is executable, and the time saved in the search is lost many times over in failed motion planning.

| Other objects | Search of M7X, mean CPU s | M7X solved | Judging by RIMOR with the table, mean CPU s | solved | Failed motion plannings behind it, per scene |
|---|---|---|---|---|---|
| 12 | 36.9 | 3 of 5 | 3.9 | **0 of 5** | 51 to 483 |
| 18 | 65.3 | 1 of 5 | not representable | – | – |
| 24 | 56.7 | 0 of 5 | not representable | – | – |

*Budget 93.72 CPU s, at most five relocations.* One of the scenes with 24 objects is **certified infeasible for at most five relocations in this grammar**: the hand alone, without the arm, shows at any height that more than five objects would have to leave. The other open scenes are UNKNOWN.

**Rule by rule.**

1. *Search above 30 s:* met by M7X in all three conditions.
2. *Judging below a third of it:* met with 12 objects. With 18 and 24 it **cannot be measured**: the frozen networks cannot be applied to scenes this full. The ten runs ended with an error at the start and are counted as not representable, not as failures of learning.
3. *A plausible gain of the whole run:* **not met.** With 12 objects judging saves about 33 s of search, but 0 of 5 scenes are solved in 94 s, against 3 of 5.

**Is the cost of geometry a cost of M7X?** Mostly. Project 1B's newer search JV8 (first plan, up to eight relocations), run on the same 15 scenes from its own branch, needs 6 s of search with 12 objects and solves 5 of 5. With 18 it needs 40 s and solves 3 of 5, with 24 it needs 29 s, solves none, and ends because its samples are exhausted. So the opening that M7X leaves at 12 objects is closed by better geometry. At 18 objects on 36 places exact search is expensive. That would be the only place left to look. It needs networks for such scenes, and there is no sign yet that they would propose executable plans.

## What was not done

The larger shelf and the finer grid of the original plan are not representable either, and training was not allowed. So this study does **not** show that learning cannot pay on a larger shelf. It shows that the present recipe gives no reason to pay for finding out.

## Decision

- **1A ends as a method.** No training is recommended.
- What remains is a negative result with controls: where a changed shelf height has to enter a learned rearrangement planner (in the geometry), and what a cheap learned judgement adds on top (nothing that was measurable in first plans). It could be a section or an appendix of a paper on 1B. Alone it needs a released learned baseline and a second workspace.
- *It would be opened again by* a condition with more than 30 s of exact search in which a learned proposer reaches a success rate of first plans near that of geometry.

This page was not part of the independent review of 2026-12-30.

**Cost.** 0.41 CPU h for this study, 0.43 h for JV8 and XL8 on the same scenes (counted for Project 1B). No GPU.
