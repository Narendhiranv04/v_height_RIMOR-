# Research log, Project 1A

Newest first. Earlier history: [research log](../RESEARCH_LOG.md) and the log section of the [project document](../projects/1A_height_conditioned_rimor.md).

## 2026-12-30

- **Correction to `p1a-scale-v1`.** The learned arm had been run without its table and was labelled as if it had one. The intended arm and the table alone were run on the same five scenes with 12 objects: 0 of 5 each. The ten runs with 18 and 24 objects are unsupported inputs, no failures. 1A stays closed. CPU: 0.26 h.
- **`p1a-scale-v1` done.** 15 new scenes with 12, 18, 24 objects. The networks can be applied to the first group only and solve 0 of 5. A larger shelf and a finer grid are not representable. **1A is closed as a method**, no training. CPU: 0.41 h. GPU: none.

## 2026-12-28

- **Oracle** ([`p1a-oracle-v1`](../protocols/p1a_oracle_v1.md)): 160 crowded pairs, a perfect choice of objects, order and places saves M7X 15% of the time and wins 3 pairs. Below the limit: learning inside the geometric planner is closed.
- **Smallest architectural change:** a table of the arm per shelf height, added to RIMOR's X and Y with seven fitted numbers. No motion during the search, no retraining. Sequences up to five by RIMOR's own composition.
- **Frozen:** [`p1a-table-v1`](../protocols/p1a_table_v1.md). Amendment 1 on the CPU limit, before any outcome was read.
- **Result:** T1 +6.2 [−0.4, 13.1], T2 (height) 0.0 [−4.0, 4.0], T3 (learning) +1.8 [−2.7, 6.3]. None passes. **Height-conditioned RIMOR is not warranted.**
- **Why the height vanishes in the table** was looked at afterwards: best posture per cell and direction blocks nearly the same cells at every height.
- **Control added after the result was read:** the same crowded pairs with at most three relocations.
- **Its answer:** the limit of three did not hide much. TB solves 14 of 60 with either limit.
- [Research document](RESEARCH.md) written.
- **Independent review P1A-R.** Numbers confirmed, explanations too strong, two choices of ours worked against the hypothesis. **Frozen:** [`p1a-table-v2`](../protocols/p1a_table_v2.md) with both repaired.
- **`p1a-table-v2` done.** Height 0.0 [−9.0, 9.0], learning −1.7 [−7.5, 4.2] in first plans. The verdict stands.
- **History before publication:** a formula and two remarks that touched the inside of RIMOR were taken out of commits that had never been pushed. Dates of the commits are unchanged. The protocol carries a note at the place.
- Next step proposed: a pilot below one CPU-hour with a stop rule.
- **Final revision:** simulator suites 200 + 26 tests with the private modules, host suite 550 (86 need the simulator or private modules and are skipped there), all passed. CPU of this assignment on Project 1A: 15.5 of 16 h, failed and development runs included. GPU: none.

## 2026-12-27

- **Start of the separate branch** from the common history `54756c3`, with the shared hooks `52febf9`. The private modules live in the worktree and are ignored by Git.
- **Frozen:** [`p1a-cheap-v1`](../protocols/p1a_cheap_v1.md), after a smoke test on four opened pairs of an older study.
- **`p1a-cheap-v1` done.** Experiment A: excess 0.26 relocations over M7X, the limit was 0.1: dropped. Experiment B: height against no height +2.5 points [−1.6, 6.5]: the input is dropped for this recipe. New thresholds help the retrained networks by 5 to 9 points.
- **Where learning has a chance:** a perfect order saves 4 to 11% of M7X's time. Destinations are the first obstacle in 1 of 120 crowded pairs.
- **The large training is not recommended.** [Another design](LEARNING_EXPERIMENT.md) with a condition that can be tested without training. Not started.
- **Independent review P1-R.** All numbers reproduced. Corrected: "a pass of the oracle test is unlikely" contradicted its own estimate (0.79 against a limit of 0.80), and "the target needs more than three relocations" was a statement about straight carries only. Error rates of RIMOR's networks and the code that reads their decision were taken out of the public files, and the unpublished commits after the protocol were made again for that reason. The analysis of Experiment B was written at 16:02, before its rows were read; only the place of the code changed.
- **Oracle on the two pairs that are solved late:** told the set of objects, 31 s instead of 105 s.
- **Final revision:** simulator suite 200 + 13 tests with the private modules, host suite 537 (69 need the simulator and are skipped there), all passed. CPU of this assignment: 4.1 h for this project, 14.9 of 16 h with Project 1B, failed and development runs included. GPU: none.
