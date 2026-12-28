# P1B-R: independent review of the second assignment on Project 1B

Date: 2026-12-28. Reviewer: Claude Opus 5.6, medium effort requested, not involved in the work, read-only. The reviewer recomputed the tables from the raw rows with their own code and ran the real search code on random scenes with a stub arm.

## Verdict

**The numbers reproduce, and the main result stands: JV8 beats M7X5 by 13.3 points, 20 won, none lost. No critical finding.** Several explanations were stronger than the evidence, one proposition was false for the program, and one figure had a wrong label.

## Findings and what was done

| # | Finding | Action |
|---|---|---|
| I1 | **Proposition 12 is false for this code.** The bound knows the ways of the target found so far. The search can drop a step after which a new way around the moved object would exist. 8 of 1,061 random scenes with a stub arm; one real pair | proposition rewritten with the counterexample. "Exhausted" no longer means "no sequence exists" anywhere. The error can only cost JV8 plans. The method was **not** changed after the evaluation |
| I2 | **J4 changes more than the height.** JVS8 shares computed geometry with the executor, JVN8 does not | **new control JVT8** with a layer of its own, reading fixed before the run: +8.7 points [4.0, 14.0], time 0.62. The effect stays |
| I3 | "The search needs the actual height" is too strong: clear only below 0.30 m, and with the wrong height it still solves 128 pairs against 123 of M7X5 | reworded, both numbers given |
| I4 | **J2 compares with an enumeration that rarely finishes.** In 24 of its 27 failures XV8 never ended its first pass. 17 runs overran the budget by more than 1 s, the worst took 233 s | disclosed. **New control XL8**, the same search with its orders drawn lazily: 134 pairs. JV8 beats it by 6.0 points [2.0, 10.7], not by 13. The main statement was changed |
| I5 | The cause of the gain was stated in contradictory ways | one statement now, with the numbers of XL8 |
| I6 | The time figure said "replay included". It is not | label corrected, ratios with replay added (0.62 instead of 0.55 for J1). All tests pass either way |
| I7 | The clearance verdict rested on 54 of 60 pairs and on distances chosen afterwards | the 60 pairs are complete, "exploratory, easy scenes" is in the verdict |
| Minor | weaknesses of the adapted baseline not listed; robot time on easy scenes; date of the ablation; what "first proposal" counts; the grid of the plane test; what the diagnosis tables may conclude | corrected |

## Tried to break, and held

- Tests J1 to J4, main table, height bands, ablation and clearance table.
- Same budget, scenes, seed, core, executor and replay for all methods. No rejected replay, no solution after the budget for JV8 or M7X5.
- The protocol is older than the runs, by one second for the first one. Tests and budget did not change afterwards.
- Propositions 8 to 11, and the bound in the code for the motions it knows.
- Privacy of files and commit messages.

## Not checked

The simulator, the margins of the ready posture, the scene files, the papers. After the corrections no second review took place.
