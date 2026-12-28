# Protocol `p1a-table-v1`: does RIMOR need more than a table of its arm at each shelf height?

Project 1A. Frozen on 2026-12-28 after a smoke test on 5 pairs of an older study, before any pair below was run with these methods. RIMOR's code and networks are private. This page says what is compared, not how RIMOR works inside.

## Question

Earlier extensions attached RIMOR to a geometric planner that computes motions *during* the search. That gives up RIMOR's advantage: judging many rearrangements without motion planning. Here the height enters in the cheapest way we could think of, and the search stays RIMOR's.

**The change.** One table per robot and shelf, computed once: for 14 shelf heights, 3 object heights, 36 cells and 16 hand directions, how thick another object on each cell may be while the arm reaches in, lifts and backs out. The hand and the carried object along a straight line are added in the plane. From this follows one number per move, its *slack* in metres. The slack of the target's move is added to RIMOR's Y, the smallest slack of the relocations to its X. **No network is retrained, no motion is computed during the search.** 4 to 7 coefficients are fitted by logistic regression on 1,593 executor outcomes of 450 scenes of RIMOR's training generator at random heights. All arms are fitted on the same outcomes.

Sequences up to five relocations are proposed. The hybrids of the earlier studies stopped RIMOR at three. RIMOR's own composition of longer sequences is used for four and five.

## Arms

| | Destinations | Scores | What it stands for |
|---|---|---|---|
| **TA** | RIMOR | RIMOR, calibrated on the same outcomes | original RIMOR |
| **TB** | RIMOR | RIMOR + table at the true height | **height-conditioned RIMOR** |
| TN | RIMOR | RIMOR + table at 0.55 m | control: geometry without the right height |
| **TD** | RIMOR | table alone | control: is the learned score needed? |
| TG | table | table alone | no network at all, same search |
| TM | table | RIMOR + table | are the destinations or the scores the limit? |
| M7X | – | online geometry | geometric planner of Project 1B |

All in one executor with one budget. T arms give the executor sequences and nothing else.

## Pairs

The first 120 pairs in launch order of `hard` (crowded, 9 to 12 other objects, and RIMOR's own generator) and the first 120 of `wide` (up to 8 others, random layouts and RIMOR's generator), one or two heights per scene in 0.15 to 0.68 m. These scenes were opened by earlier studies with other methods. Nothing here is fitted or chosen on them. Seed 0, up to 5 relocations, **40 CPU s** per query, first verified plan with replay ends it.

## Measures

1. **First plan works** (with one longer path search as second chance): the closest counterpart of RIMOR's success rate.
2. Solved within 40 s. 3. Capped time (40 s if unsolved). 4. CPU seconds apart: networks, table, rest of the search, motion planning and execution, replay. The table's own construction is reported once.

## Planned tests (first plan works, difference in points over all pairs, 98.75% intervals from resampling scenes)

| | Contrast | Meaning |
|---|---|---|
| T1 | TB − TA | does the table repair RIMOR? |
| T2 | TB − TN, pairs outside 0.47 to 0.63 m | is it the *height*? |
| T3 | **TB − TD** | **does learning add to the same cheap geometry?** |
| T4 | TB − M7X | what does giving up online geometry cost? |

**Rules.** A test passes if its interval excludes 0. *Height-conditioned RIMOR is warranted as a direct extension* only if T1, T2 and T3 pass. If T1 and T2 pass and T3 does not, the height belongs in the search as a table and **no benefit of the learned scores is shown**. TM − TG is the same question with better destinations and is reported beside T3. Differences by layout (own generator, random, crowded) and by height are reported, not tested. The nominal range is a control: T2's effect should vanish there.

**Expectation, written before the run.** T1 passes, +10 to +25 points. T2 +3 to +10. T3 is open. *(One remark on RIMOR's networks was taken out here before publication.)* TB stays behind M7X in first plans on crowded scenes.

**Cost.** 240 × 7 queries, at most 6 CPU h. Stop at 6.5.

**Amendment 1, 2026-12-28, 13:43, while the run was going on.** Only the count of finished queries and their CPU had been read, no outcome. A query costs 32 s on average instead of the assumed 26. The cap is raised from 6.5 to 9 CPU h. If it is reached, the pairs are cut in launch order: only pairs that all seven arms finished are analysed. The extra 2.5 h go to the remaining pairs of `wide` first, then to `hard`. This order was fixed before any outcome was read. *(Corrected later: the text gave 15:10 for this, the commit is of 15:08. Also: 5 or 7 coefficients are fitted, not 4 to 7.)*
