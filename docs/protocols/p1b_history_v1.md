# Protocol `p1b-history-v1`: does it matter how an arrangement was reached?

Project 1B. Written on 2026-12-30 before any outcome below was computed. Lead: Claude Opus 5.6. An independent critic (P1B-HC) read a draft; twelve objections, all used below. A **pilot on opened scenes**, no confirmation. It decides whether a planner that keeps physical histories apart is worth building.

**Question.** At a given shelf height, two executions end in the same arrangement (each object in the same cell), but with other orders or hand directions, so objects stand millimetres elsewhere and the arm is elsewhere. How often does that decide what the robot can do next? Does JD8 lose plans because it treats both alike? Does that depend on the height?

**Known before.** Relocated objects stand 4.6 mm off the centre in the median, along the approach of the hand; sign and size vary with the grasp ([audit](../reports/p1b_audit_v1_report.md)). In one pair (0.42 m, 9 others) JD8 has 30 proposals refused in 30 different arrangements, always with a contact in the last step of the target. Nothing else on refusals was looked at.

## Where JD8 merges histories (from the code)

| | Place | What it does | Ends |
|---|---|---|---|
| M1 | `within`, `best[where]` | a second path to an arrangement is dropped if the first one is as short and not broken. Each object moves once, so all paths to an arrangement are orders of the same moves | with the call, so with each limit of relocations |
| M2 | `close`, `_shut (target, where)` | after the executor refuses the target in an arrangement (asked twice if a path search was cut short), the target is not proposed again there, **for any order or hand direction** | next round, but then the same path comes first again |
| M3 | the same, `_shut (o, from, to, where)` | the same for a refused relocation, for every history of the arrangement before it. Other paths to the arrangement after it are let in only if they come *later* | next round |
| M4 | `Executor.edges` | the first contact-free execution of a step is kept for every later plan with this prefix. Every third failure of the next step redoes it with another branch, perhaps the same hand direction | with 60 newer states |
| M5 | `blockers`, `reach`, `_routed` | moved objects count as standing within 3 mm of the centre; nothing that was executed is told to the search | – |

*No merging of histories:* steps that the search itself finds no motion for. *Not a reason to split states:* the same obstacle that has **not moved** refuses the target in many arrangements. That is retry waste of one local cause. It is counted separately.

## Pairs

From the 240 crowded pairs of `p1b-final-v1`, all opened, JD8 seed 0. Enriched for difficulty on purpose, so shares describe these pairs only.

- **missed:** all 14 pairs without a plan in time.
- **refused:** the 12 other pairs with most refused proposals (at least 2; ties by hash).
- **matched:** the other height of the same scene for every pair above. Same layout, other height.
- **ordinary:** 10 pairs with a plan of at least 2 relocations and no refusal, first in hash order, other scenes.

## Part 1: what was refused

JD8 is run again on all pairs with a log: every step offered by the search, every proposal, the exact motions before each refused step, contacts. Per refused proposal: step, stage, objects touched, have they moved or not. A pair *repeats one obstacle* if at least half of its refusals (three or more) name the same unmoved object at the same stage of the same step in different arrangements.

## Part 2: same arrangement, other history

**Focus** = (arrangement *W*, next step *c*). From refused proposals: the prefix before the refused step, and that step; first three different ones per pair, those with two or more relocations before *c* first. A pair without refusals gives one: its best plan before the target step; a missed one the shortest plan of another method of the study. Otherwise: *no focus*.

**Histories.** History 1 is **the recorded one**, its motions executed again (deviation below 10⁻⁶, else the focus is excluded). Then in turn: another order of the same moves (hash order), the same order with the recorded hand direction of one object forbidden (last put-down first). Until 6 histories are reached, 12 tried, or 150 CPU s used. A history counts if it runs without contact and is another physical state. Recorded: places, arm posture, smallest gaps, why others failed.

**Continuation.** From each state, *c* is planned and executed with equal effort: all hand directions, up to four executions, search caps of 1,000, by the ready posture if the direct free move fails. *Repeat r* has its own IK starts and path seed, the same for all histories. *c* always moves an object that has not moved, so its IK does not depend on the history. It *completes* if executed without contact.

- **Screening:** 5 repeats. A pair of histories goes on if one completes at least 4 and another at most 1.
- **A reproducible difference:** after 5 more repeats one completes at least 9 of 10 and the other at most 1 of 10.
- **Noise:** the recorded state is asked again with 5 other samples ("twin"). Repeats of all histories of a focus are also shuffled 1,000 times: how many foci would differ by chance?
- For histories that differ: the same from the ready posture of the arm. A difference that stays is one of places, one that vanishes is one of arm posture.
- Direction: *worse than the recorded history* and *better than the recorded history* are reported apart. Only the second can help JD8.

Kinds of evidence kept apart: (i) the planner's model gives another answer for the real distances than for the centres; (ii) one attempt has another verdict; (iii) a reproducible difference; (iv) a better plan for the pair.

**Recovery** of a scene. All of: JD8 refused *c* in *W*; the recorded history completes at most 1 of 10, another at least 9 of 10; from there the rest of the refused proposal is executed and the whole passes the replay; the plan has fewer relocations than every plan in time of the logged run, of the study's run and of JD8 with seed 1 (or these have none); and the log shows that the search had offered every step of this order (else *not suppressed*: it was missing for another reason). Then M1, M2 (other order) or M2, M4 (other hand direction) kept it away.

## Part 3: does something simple do the same?

| | |
|---|---|
| S0 | JD8 (logged run; seed 1 for noise) |
| S1 | 9 mm of room for moved objects in the search instead of 3 (95th percentile of the audit) |
| S2 | the executor aims 3.7 mm less deep for relocated objects (median of the audit), so that they land near the centre |
| S2m | each put-down is made twice in simulation, the second time corrected by the measured error |
| S3 | the search is told how far an object stands from the centre once the executor has put it there. It can only become more careful |
| S4 | after a refusal the last put-down is repeated with another hand direction, at most twice. No split states |
| H | S4, and only the refused *path* is closed: up to three other orders to the arrangement get their turn |

- **At the focus:** S2 and S2m carry out the recorded order; *c* is asked with the same repeats. S4 is there as the histories "last put-down, other direction".
- **Whole runs,** 93.72 CPU s, all online work charged: S1, S2, S2m, S3, S4, H on *missed* and *refused* pairs in the fixed order, seed 0, methods rotated, until the cap. Losses are listed like gains.
- The new end of a corrected carry gets the footprint check; the motion margin stays 10 mm. The place of the target is not corrected, that would change *c*.

## Rule for spending more

A method that splits histories is developed only if **all three** hold:

1. reproducible differences in at least **3** different scenes, more than shuffling gives;
2. recoveries in at least **2** different scenes;
3. in at least one of these scenes S1, S2, S2m, S3 and S4 all miss it: none completes *c* in at least 9 of 10 at the focus (S2, S2m, S4) **and** none has a plan as short in its whole run, while H has one.

Fewer than 15 foci with at least three reached histories: *inconclusive*, not negative. Thresholds are practical, not statistical, and are not lowered. If S4 or a correction does the same, that small change is the result, not a method. If the rule fails, the rest of the budget goes to the question of the height.

**Height.** For scenes with a focus at both heights: differences per height, descriptive only.

**Cost.** Logged runs 1.2 CPU h. Part 2 is timed on three pairs, then the number of foci per pair is fixed (three, two or one) so that it stays below 3.5 h. Part 3 the rest. Cap for all stages up to the decision: 10 CPU h. What is missing at the cap is *not run*.

## Dated additions

- 2026-12-30, 16:50. Part 2 was timed on the first three pairs (all *ordinary*): 81–100 CPU s per focus. 63 foci exist in 45 of the 56 pairs (11 *missed* pairs have none), projected 1.7–2.5 CPU h. So up to **three** foci per pair, the most allowed.
