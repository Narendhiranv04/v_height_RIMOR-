# Protocol `p1a-table-v2`: the same test after two repairs

Project 1A. Written on 2026-12-28 after the independent review of [`p1a-table-v1`](p1a_table_v1.md) and before any result of the repaired version. **Exploratory**: the scenes and their first results are known.

**Why.** The review found two choices in our own implementation that work against the hypothesis:

1. *The table mixed postures.* It took the best posture for every blocking object on its own. Two objects could be passed by two different postures although no single one passes both. This can hide the height.
2. *Longer sequences were favoured* over shorter ones with equal evidence, because of how our length term was applied to composed sequences. This hurts RIMOR most.

A third point is ours as well: "nothing has to move" was tried first whenever its probability passed a fixed limit, also for scores to which that limit does not belong.

**Repairs.** Postures are kept apart and the best is taken last. One length term for the whole sequence, and the weakest step decides. In arms with the table, "nothing" competes with its probability like every other candidate.

**Step 1, no planner.** On the 1,593 recorded outcomes: is the slack at the true height a better predictor than at 0.55 m, before and after repair 1? Held-out by scene, the table alone.

**Step 2.** The 120 pairs of `wide`, arms TA2, TB2, TN2, TD2, everything else as before: 40 CPU s, up to five relocations, seed 0. The same tests T1 (TB2 − TA2), T2 (TB2 − TN2 outside 0.47 to 0.63 m), T3 (TB2 − TD2), 98.75% intervals. TN2 uses the numbers fitted at the true height, as TN did.

**Reading.** If all three pass, the verdict of v1 is withdrawn and a confirmation on new scenes is the next step. If not, the verdict stands, and it no longer rests on these two choices.

Cap: 2 CPU h.
