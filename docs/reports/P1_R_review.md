# P1-R: independent review, part on Project 1B

Date: 2026-12-27. Reviewer: Claude Opus 5.6, medium effort requested, not involved in the work, read-only. The reviewer recomputed the numbers from the raw rows with their own code. Reviewed: commit `42882c4`. The part on Project 1A is on its branch.

## Verdict

**The frozen decisions were applied as written and all numbers reproduce**, one after its definition was cleared up. **Several conclusions went further than the runs.** They are corrected in the present files.

## Findings and what was done

I checked each finding on the raw rows or in the code before I accepted it.

| # | Finding | Action |
|---|---|---|
| B1 | **Major.** "Free motions do not help" was tested for motions of the *first pass* only. On failed pairs that clock gave back 4 s, and with all motions free the runs were cut at 13 of 94 s | claim narrowed. **New runs** with every motion free in all passes: 0 of 5 hard pairs solved |
| B2 | **Major.** The "2 of 14" of the long runs were already solved in the table study, and are its "+2" as well | stated as 0 of 12 new, triple use marked |
| B3 | **Major.** "Where to put objects" was called refuted, although the protocol's own criterion speaks for it in 35 of 52 pairs | reversed: it holds for 37 of 52 after B7 |
| B4 | Shares of reasons over all sets are dominated by three pairs with 43% of the sets | mean over pairs given first: 52% and 36% instead of 80% and 16% |
| B5 | 26 → 7 is nearly built in, because the tests lie inside the check | said so. Outside the check, up to ±12 mm: 33 → 14 |
| B6 | Recorded depths are tiny. Are the contacts real? | **new check** without dynamics: overlap up to 4.5 mm, median 1.6 mm. The contacts are real |
| B7 | 3 of the "17 out of reach" were undecided | **asked to the end**: two of them need four and five objects. Now 15 |
| B8 | "Properties of the pairs" is too strong; older variants solve 3 and 4 of the 52 | reworded, 36 scenes named |
| B9 | "No route in the plane" also contains missing room for the hand | renamed in tables and text |
| B10 to B12 | Theory: containment must hold at every height; the clearance condition needs the frame of the shelf; *I(m)* was not defined | corrected. No result used these statements |
| B13 | The test that 1B loads no learned code did not load `vheight.p1b` | it does now |
| B14 | End of the first pass had no code | in `table.py`: 5.0 s, median of the 44 pairs with a set |
| B15 to B17 | Wording; 5 pairs without candidates left out of the centimetre study | corrected. Over all 40 pairs +1.3 and +6.9 points, same decision |

## Tried to break, and held

- The stop of the library: no run was open on the deciding clock. Seed, selection and matching cannot explain 12 missing pairs.
- Order of protocols and runs, exclusive clocks, the diary against the original search.
- Comparison of ordinary and checked plans, moving the shelf with its contents.
- Propositions 1, 2, 3, 5, 6 and 7 with their counterexamples. No learned or private import.

## Not checked

The simulator and IK below the planner, statements about the literature, memory and size of the real tables. After the corrections no second review took place.
