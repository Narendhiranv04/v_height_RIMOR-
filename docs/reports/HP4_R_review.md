# HP4-R: independent review of the fourth planning study and the first RIMOR study

Date: 2026-12-27. Reviewer: Claude Opus 5.6, medium effort requested, not involved in the work. The reviewer read the code, protocols, reports and raw rows and recomputed the results with their own code. Reviewed was the state before publication. All corrections below are already in the published files.

## Verdict: ACCEPT AFTER FIXES

- **The numbers reproduce**, except one rounding (+11.8 is +11.7 points).
- **Several conclusions went further than the numbers.** One unfavourable planned result was missing, and one explanation of failures was wrong.
- No error was found in the code that changes a planner's result. One label in `intervals.py` was misleading.

## Findings and what was done

I checked each finding on the raw rows before I accepted it.

| # | Finding | Action |
|---|---|---|
| 1 | **High.** Planned result left out: on crowded scenes with up to *three* relocations the new search gains nothing, 0.98 [0.93, 1.04] (97.5%), 43 against 44 solved | added to verdict, sections 3 and 4, project page and [table](height_planning_v4/tables/hard3/tests.csv); claim limited to five relocations |
| 2 | **High.** The analysis of the 52 failures described *random* tries: 2,568 of 2,588 candidates | explanation withdrawn. Why the search fails is open |
| 3 | **High.** "Objects that must move" is false. The number counts blockers of straight carries | reworded, and counted: verified plans move fewer objects in 69 of 201 solved low pairs and at 56 of 167 window ends |
| 4 | **High.** The mechanism test is "refuted" by the frozen rule, the texts said "not confirmed" | corrected everywhere |
| 5 | **High.** Wording about the private RIMOR system | details of its inside and measurements of its networks removed. The full version stays private until the owner decides |
| 6 | "Each saves time only together with the other" is wrong: contact alone saves 2.3 s [0.2, 4.5] | corrected, contrasts that were not planned are marked |
| 7 | "No IK solution" mostly means a *jump* of the solution along the path | categories separated in code, tables and text. Missing reasons are not a default: they mark postures that could not be followed further |
| 8 | RIMOR opens 77% of the ordinary queries, but in 68 of 157 it proposes to move nothing | both numbers given |
| 9 | "19 of 21 gained pairs come from the geometric search" is no clean attribution | replaced: geometry alone solves all 21 |
| 10 | Matched windows: 40 of 54 changes enter, 17 of 46 windows come from old scenes, scenes repeat | stated. Sign test replaced by an interval over scenes, 61 points [36, 82] |
| 11 | "Not used before" | "new to this question, opened in v3" |
| 12 | Splits by number of relocations or objects group after the fact | marked, with intervals and all groups |
| 13 | "Not because of better software" is too strong | "batched carries do not explain it", other differences listed |
| 14 | "The right height matters" is shown for one method on low shelves | narrowed |
| 15 | Kill tests without control, minimum gain or power | new-seed control, separate decisions, minimum gain and size added |
| 16 | Unfavourable development rows missing in the public protocol of 1A | added |
| 17 | 98% agreement of geometry and executor is partly built in | stated |
| 18 | Runs of 1B on the crowded scenes had ended before the protocol of 1A was frozen | stated |
| 19 | No rerun shows that the code after the runs plans the same | done, see below |
| 20 | +11.8 should be +11.7 points | corrected |

## Repeated runs with the final code

- 46 of 46 repeated runs of the RIMOR study give the same plan (R0h, R4, M7X on 10 ordinary pairs, R4, M7X on 8 crowded ones).
- 9 of 10 repeated runs of the planned test give the same plan (M6G, M7S on 5 crowded pairs). In the tenth, M6G tries the same 21 candidates in the same order and then runs out of time. In the study it found a plan after 80 of 94 s.
- **The server was slower during the check**, by a factor of about 1.2 to 1.5. The frozen code and the final code, run one after the other on 3 pairs, take the same time as each other and give the same plans.
- **Correction, 2026-12-27.** The check ran on a core of the slower type (the processor of the server has two types). All tracks of the planning study ran on fast cores. Runs repeated on fast cores one day later take the old times (4.3 against 4.2 s, 7.1 against 7.0 s, 16.0 against 15.9 s). The type of core explains the factor, not the load. The low-shelf track of the RIMOR study ran entirely on the slower type; its methods can be compared with each other, its seconds not with those of the other tracks.
- *Consequence for all studies here:* seconds, and the number of pairs solved close to the time limit, depend on the core. Ratios are safer, because all methods of a pair ran back to back on one core.
- Tests on the final code. With simulator, all planner tests: 200, no failure, none skipped. Whole repository without simulator: 524, no failure, 68 skipped because they need the simulator and its private inputs. 53 of these 68 are the planner tests that ran with the simulator. **The other 15 belong to the earlier studies (P1 to P3, height verification) and were not run this time.** Their code was not changed.

## Not covered by the review

Simulator and replays, the mounting runs, CPU accounting, development tables, literature, whether the runs were really blind, the copy of the frozen networks inside the planner, and most secondary cells of the tables.
