# P1-R: independent review, part on Project 1A

Date: 2026-12-27. Reviewer: Claude Opus 5.6, medium effort requested, not involved in the work, read-only. The reviewer recomputed the numbers from the raw rows with their own code. The part on Project 1B is on its branch.

## Verdict

**Both frozen decisions follow from the rows and all numbers reproduce.** The explanation of the crowded scenes and the case against the oracle test were overstated. They are corrected in the present files.

## Findings and what was done

| # | Finding | Action |
|---|---|---|
| A1 | **Major.** "A pass of the oracle test is unlikely" contradicts its own estimate, 0.79 against a limit of 0.80 | corrected: out of reach on solved pairs, open on time. The test stays the first step. **New runs** on the two late pairs: the right set of objects is enough for 31 instead of 105 s |
| A2 | **Major.** "In 69 the target needs more relocations than RIMOR can propose" is about straight carries. At least 14 of the 69 have a verified plan with three or fewer | corrected everywhere, column added to the table |
| A3 | **Major.** "2 of 14 with four times the budget" counted two known solves again | 12 of 14 stay unsolved |
| A4 | "Destinations are the obstacle in 1 of 120" depends on the order of the questions | 10 of 120 if five objects may move, stated |
| A5 | The time of Experiment A was diluted by pairs that did not run again | both given: 1.04 and 1.16 [1.01, 1.36] for R4f |
| A6 | R4k on crowded pairs was missing in the text | added |
| A7 | The interval of Experiment B leaves out the training seeds | over seeds alone [−4.0, 8.9], stated |
| A8, A9, A13 | Explanations and "no value" wider than the test | narrowed |
| A10 | The table of obstacles was coded after its rows existed | stated |
| A11, A12 | History of an unpublished commit; "usable" includes pairs in which nothing has to move | log; numbers given |
| Privacy | Findings on details of the private system | details and error rates of RIMOR's networks and the code that reads its decision removed from the public files before anything was published |

## Tried to break, and held

- Protocol before runs, thresholds from old pairs only, no shared scene between development and evaluation.
- Both sides of the decision reproduce the first plans of the first study.
- Old and new rows may be merged: controls and repeated runs give identical plans.
- "Ordering cannot repair a list without the short plan": 37 of 37.

## Not checked

The simulator and IK below the planner, statements about the literature. After the corrections no second review took place.
