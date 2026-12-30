# Second independent review P1B-FR2 of `p1b-final-v1`

2026-12-30. Reviewer: another Claude Opus 5.6 Medium agent in a thread of its own, no part in the study, repository read-only. State reviewed: `9746687`. Scope: what was added after the [first review](P1B_FR_review.md), and the replays that the first one could not do. Own code for all numbers. This page is a shortened version without scene names and paths.

**Verdict: accept after fixes.** All new numbers agree. All 12 difficult plans replay without contact, the negative controls are refused. No main result falls. The rivals were weaker than the text said.

## Findings and what was done

| | Finding | Handling |
|---|---|---|
| 1 | **Rivals built on XL8 hand random sequences to the executor**, a rule of the older planner. 27 per pair for XL8, 69 for JXA8 after its first plan (22% of that time). None ever gave a plan. The report called them refused plans of the search | Stronger rivals XC8 and JXC8 without this rule, reading fixed first, run on the same pairs. JV8 − XC8 +7.9 points instead of +10.0. These numbers are the ones quoted now |
| 2 | JXA8 gives up early in 12 of its 18 open pairs, so it does not always use its time | JXC8 never gives up. JD8 − JXC8 +4.6 [1.7, 7.9] instead of +5.4 |
| 3 | **Placed objects stand 5.1 mm off the cell centre (median of 74), the search allows 3 mm.** The bound and propositions 8 and 14 speak about the modelled places | Confirmed on the stored traces of the study (979 placements, 5.0 mm, 77% above 3 mm; [later audit](p1b_audit_v1_report.md): 9 of the 979 belong to plans verified too late, and the shift is *along* the approach, not backwards). Named in theory, method page and limits. Not changed in the method after the evaluation |
| 4 | "Clearly smaller height effect" holds for time and solved pairs, not for better − worse. The project page left out the scenes that did not repeat it | Both corrected |
| 5 | Two outdated objections on the project page | Corrected |
| 6 | The new runs carry another code hash than the one named | All three hashes named with their commits |
| 7 | Three small wordings | Corrected |

## Replays

12 plans of JD8, chosen as difficult: the two lowest and two highest shelves (0.153 to 0.679 m), plans with 8 relocations, scenes with 12 others, and pairs that only JD8 solves. Each was run by the command line and by an observer of the reviewer that scans the contacts of every physics step.

- **All 12 are contact-free**, with the sequence of the row. Each object moves once, the target last, into its goal cell.
- The base does not move, its plate is at 0.120 m. Untouched objects move by less than 0.1 mm. The shelf is at the height of the query.
- No jumps in the joint positions: at most 0.0009 rad between segments.
- **Refused as they should be:** the same motion with the shelf 2 cm off, also with a forged label (the hand is not at the object); a scene with one more object in the way, also with a forged label (contact).

**Not checked:** replays of the other methods, of the Panda arm and of the low roof; the figures; a second physics engine. XC8 and JXC8 were run after this review, by the rules it asked for, and were not reviewed themselves.
