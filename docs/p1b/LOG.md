# Research log, Project 1B

Newest first. Earlier history: [research log](../RESEARCH_LOG.md) and the log section of the [project document](../projects/1B_analytical_height_planning.md).

## 2026-12-27

- **Start of the separate branch** from the common history `54756c3`, with the shared hooks `52febf9`.
- **Meter and diary** for the guided search (`src/vheight/p1b/probe.py`). Development on six opened pairs that M7S had solved: S and X give the recorded plans and candidates in 6 of 6.
- First observation from development, three pairs with a real table: a table of all straight motions costs 28 to 35 CPU s, with slow postures 87 to 127 s, and the solves themselves take 4 to 16 s.
- **Frozen:** [`p1b-table-v1`](../protocols/p1b_table_v1.md), before any run on a failed pair.
- **Dropped:** a lower bound on relocations that also asks whether the moved objects can be picked. It is stronger than the old one in 1 of 370 scenes ([theory](THEORY.md), proposition 3).
- **`p1b-table-v1` done: the library of motions is stopped.** A free table of the first-pass motions solves 1 more of 52 failed pairs than a new seed, 13 were needed. No matched pair is lost.
- **Frozen:** [`p1b-margin-v1`](../protocols/p1b_margin_v1.md), plans that survive an error in the height, and the reasons why crowded pairs fail.
- **`p1b-margin-v1` done.** Trajectories: 26 of 60 ordinary plans fail within ±8 mm of height error, 7 of 60 after a check at ±10 mm, with the same relocations: go on. Sequences chosen by height range: +1.4 and +7.9 points, below the 10 that were asked: dropped.
- **Why crowded pairs fail.** With places for free, 15 of 52 need more than five objects to leave or cannot be freed, 21 exactly five, 16 fewer. The guided search has gone through its sets after 5 s.
- **Added to the frozen protocol before it was run:** 14 failed pairs that need at most five objects to leave, with four times the budget.
- **Long runs done:** 12 of 14 stay unsolved. The other two were known from `p1b-table-v1`.
- Next, proposed only: clearance in planning against the check, new scenes, errors in all directions.
- **Independent review P1-R.** All numbers reproduced, frozen decisions confirmed. Corrected: "free motions do not help" was only tested for the first pass; the long runs had counted two known solves again; H6 holds by the criterion of the protocol; shares over all sets hid that three pairs hold 43% of them; two assumptions were missing in the theory.
- **Checks after the review.** Contacts at a wrong height are real overlaps, up to 4.5 mm. Told the right set of objects, the search solves the two late pairs in 31 s. With every motion free in all passes 0 of 5 hard pairs are solved.
- **Final revision:** simulator suite 191 + 19 tests, host suite 534 (69 need the simulator and are skipped there), all passed. CPU of this assignment: 10.8 h for this project, 14.9 of 16 h with Project 1A, failed and development runs included.
