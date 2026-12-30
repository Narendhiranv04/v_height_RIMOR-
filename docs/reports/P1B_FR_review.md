# Independent review P1B-FR of `p1b-final-v1`

2026-12-30. Reviewer: a Claude Opus 5.6 Medium agent in a thread of its own, no part in the study, read-only. State reviewed: `f07ffbb`. It wrote its own scripts for the raw rows, did not import the evaluation code, and used its own bootstrap with 20,000 draws. This page is a shortened version without scene names and paths.

**Verdict: accept after fixes.** The data are sound. Every main number agrees, the runs are complete and paired, the code that ran is the frozen code, and all 3,887 recorded plans obey the rules. The faults were in the *interpretation* of H3a, in one proposition, and in several sentences.

## Findings and what was done

| | Finding | Handling |
|---|---|---|
| 1 | **H3a was no comparison at equal time.** JX8 stopped after 40.4 CPU s on average, JA8 after 88.2. If JA8 is stopped when JX8 has stopped, better − worse is −4.6 [−11.2, 2.1] | Text corrected. JXA8 and XA8, which use all of the time, were written, their reading fixed, and run on the same 240 pairs: JA8 − JXA8 −2.9 [−6.7, 0.4], so the claim about the restart was withdrawn. JD8 − JXA8 +5.4 [2.1, 9.2], so the default stays. The [second review](P1B_FR2_review.md) found these rivals still handicapped; stronger ones followed, with the same outcome |
| 2 | **Proposition 13 is false for JD8.** It asks cut steps again also before the first plan. 6 of 240 first plans differ from those of JV8, one pair is lost. A small constructed case gives 3 relocations instead of 0 without any time limit | [Theory](../p1b/THEORY.md) corrected: the proposition holds for JA8. The case is a permanent test. Protocol, method page and report corrected |
| 3 | The method page said that steps are given up only if the plane rules them out. They are also dropped by the bound over known ways, by failed samples and by the executor. Proposition 14 itself could not be broken in 13,832 answers | Method page and pseudocode corrected, 6 mm gap and 5 mm grid named in the theory |
| 4 | The text on PDDLStream was unfair: it does get ways around blocking sets, it lacks the bound. 41 of 45 open pairs ended before a first proposal | Rewritten. No statement about general planners is left |
| 5 | The report named this review before it existed, and had an open place for the cost | Fixed |
| 6 | "Mostly repairs our own error" rests on 7 of 16 pairs. The gain in solved pairs comes before the first plan | "At least partly", and the five pairs are explained |
| 7 | JDr8 differs from JD8 also in the size of its sets, their order and in pruning. "Random sets do as well" is not supported either | Described. "Unresolved" everywhere |
| 8 | "20 of 120 pairs need more than five relocations" is false, in two of them a plan with five exists | "Solved with the limit 8 and not with 5, in the same time" |
| 9 | Smallest sets above six objects are only upper values | One class in the code and the table, counts by scene, "for the sampled motions" |
| 10 | Subgroups had no intervals. The order of the plan lengths is not repeated in the transfer | Both added |
| 11 | Differences between JV8 and XL8 that were not named | Named in the report |
| 12 | Contradiction on JW8 in the literature page, 30 and not 31 refused plans, a wrong time in the protocol, rows without a commit, capped mean not called so | Fixed |
| 13 | "Panda" should always come with "gripper of the xArm7" | Fixed |

## Checked and found in order

- **Freeze.** The hash of the package at the frozen commit is the hash in all 4,044 rows. The first run began after the commit. The scene lists have the hashes of the protocol. Nothing above "Changes" was edited.
- **Rows.** None missing, none twice, every method on every pair of its block, one budget, no crash. Seven plans of block A were verified after 93.72 s and are not counted.
- **Plans.** Right number of moves, cells empty, each object once, goal cell free, limits kept, lengths within a run fall strictly.
- **Not checked:** replays and traces (no simulator at hand), the Panda model, the figures, CPU totals.

## Reported and recalculated

| Quantity | Reported | Recalculated |
|---|---|---|
| H1 | 222 / 198, +10.0 [4.8, 15.8], 0.71 [0.61, 0.81] | 222 / 198, +10.0 [4.6, 15.8], 0.705 [0.615, 0.810] |
| H2 | 222 / 200, +9.2 [4.2, 15.0], 0.68 [0.59, 0.77] | 222 / 200, +9.2 [3.8, 15.0], 0.681 [0.591, 0.772] |
| H3a as planned | +8.3 [1.7, 15.0] | +8.3 [2.1, 15.0] |
| H3b | +8.3 [3.3, 13.8] | +8.3 [3.8, 14.2] |
| second seed, H1 and H2 | +11.7 [4.9, 19.5], +7.5 [1.6, 14.5] | +11.7 [4.9, 19.7], +7.5 [1.6, 14.4] |
| JD8 − JDr8 | +1.7 [0.0, 3.8] | the same |
| JV8 − JV5, JV8 − JW8 | +16.7 [9.6, 24.6], +5.0 [1.7, 9.1] | +16.7 [9.4, 24.6], +5.0 [1.6, 9.2] |
| transfer, easy pairs, PDDLStream | tables | the same |
| lower bound reached, plans below it | 40 of 226, none | the same |

Small differences at the ends of intervals are bootstrap noise.

The changes after this review, with additions 1 and 2, were checked by a [second one](P1B_FR2_review.md).
