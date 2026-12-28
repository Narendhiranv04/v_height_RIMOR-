# Project 1A in one document: should RIMOR be extended to any shelf height, and how?

State: 2026-12-28. Lead: Claude Opus 5.6. RIMOR's code, networks and inner workings are private. This page describes them only as far as an argument needs it.

## 1. Original objective

RIMOR plans rearrangements on one shelf without asking a motion planner while it searches. Learned estimates say whether the relocations can be executed (X) and whether the target can move afterwards (Y). Its promise is **speed**: many candidate rearrangements are judged for the price of network calls.

*This project asks:* how should the shelf height enter this architecture so that it works at every usable height **and keeps that advantage**? A geometric planner with RIMOR attached is not an answer.

## 2. Current architecture, and what changes with the height

| Part | Depends on the height? | Known from earlier studies |
|---|---|---|
| destinations proposed per object | weakly | they are the first obstacle in 1 of 120 crowded pairs |
| Y, target can move | yes | a geometric test instead: +23 points in first plans |
| X, relocations can be executed | yes, and wrong for unknown layouts | the weak part: 72 of 100 failed first plans |
| search over objects, orders, places | no | |
| longer sequences composed of short ones | indirectly | not used in the earlier hybrids, which stopped at three |

## 3. Four systems that must not be confused

| | System | Online motion queries in the search | Arms |
|---|---|---|---|
| **A** | original RIMOR | none | TA: recalibrated, and with longer sequences in our composition (R0 before) |
| **B** | RIMOR with cheap geometric conditioning | **none**, a table look-up | **TB**, TM; retrained with the height: R0h |
| **C** | hybrid with online geometry | yes, for every candidate | R1t, R2t, R4 |
| **D** | geometry alone | yes (M7X), or a table only (TG) | M7X; TG |

Earlier work of this project mostly built C. A good C is no evidence for B: it can win because geometry does the work.

## 4. Proposed change: the smallest one with a reason

**Offline, once per robot and shelf.** For shelf height *h*, object height *z*, cell *c*, hand direction *d* and cell *k*:

> *A*(*h*, *z*, *c*, *d*, *k*) = largest radius that an object on *k* may have while the arm reaches *c* from *d*, lifts, and backs out. Best over sampled postures, −1 if none works.

This is a reachability map that also says *what is in the way*. It is no function of the scene.

**Online.** For a move *m* of object *o* from *c* to *c′* in arrangement *W*, with *H* the room beside hand and object on the straight line in the plane:

> slack(*m*, *W*, *h*) = max over *d* of min over standing *j* of [ min(*A*(*h*, *z*, *c*, *d*, *k*ⱼ), *A*(*h*, *z*, *c′*, *d*, *k*ⱼ), *H*(*c*, *c′*, *d*, *k*ⱼ)) − *r*ⱼ ]

(cells passed on the way are included in the minimum). In the second version *A* keeps postures apart: the maximum over postures is taken last, after the minimum over standing objects. Then

> P(Y | *h*) = *f*(RIMOR's Y, slack of the target's move at the end)
> P(X | *h*) = *g*(RIMOR's X, smallest slack of the steps, number of steps)

with *f* and *g* fitted by logistic regression.

**Why this one.** The height reaches exactly the two parts that depend on it. RIMOR's networks, proposals and search stay. Long sequences are composed following its idea, in our implementation. Seven numbers are fitted, on 1,593 outcomes. Nothing is retrained.

**Other changes that were considered**

| Idea | Decision | Reason |
|---|---|---|
| height as a network input, with retraining | tested, dropped | +2.5 points [−1.6, 6.5], and −0.7 once "nothing has to move" is decided well |
| height-dependent geometric maps as network input | tested, dropped | no better first plans than retraining without them |
| condition the proposals on height | not tested alone | destinations are rarely the obstacle. TM tests the opposite: replace them by the table |
| grasp and posture availability | contained in *A* | it is the maximum over postures |
| predict the difficulty of the motion planning | not now | the [oracle](../reports/p1a_oracle_v1_report.md) bounds the gain of any choice inside M7X at 15% of the time |
| keep search and composition | kept | tested up to five relocations |

## 5. Evidence

[Report](../reports/p1a_table_v1_report.md): 224 opened pairs, all methods in one executor, 40 CPU s, rules frozen before the run. After the [review](../reports/P1A_R_review.md) two choices of ours that worked against the hypothesis were repaired and 120 pairs run again (v2, exploratory).

| Question | v1, 224 pairs | v2, 120 pairs |
|---|---|---|
| Does the table improve RIMOR's first plans? (B against A) | +6.2 points [−0.4, 13.1] | +7.5 [−2.5, 17.5] |
| Is that the **height**? (against the table of 0.55 m) | **0.0 [−4.0, 4.0]** | **0.0 [−9.0, 9.0]** |
| Do the learned scores add to the table? | +1.8 [−2.7, 6.3] | **−1.7 [−7.5, 4.2]** |
| … with the table's destinations (TM − TG, 95%) | +4.0 [0.0, 8.0] | not run |
| … in solved pairs within the budget | +2.2 [−1.4, 6.2] | +4.2 [0.8, 9.2] |

| Other questions | Answer |
|---|---|
| Is RIMOR's search cheaper than online geometry? | 2 against 4 s on average, equal on ordinary scenes. Its networks cost much more with more objects |
| Is RIMOR cheaper as a whole? | **no**: failed proposals cost it 20 s of motion planning within the budget of 40 s, M7X 4.5 s |
| Do longer composed sequences help? | not in our composition: 1 (TB) and 7 (TM) of 104 crowded pairs are solved with more than three relocations, 40 by M7X. With a limit of three TB solves as many |
| Can a perfect choice speed up the geometric planner? | 15% of the time, +1.9 points. 20% or 10 points were asked ([planned test](../reports/p1a_oracle_v1_report.md)) |

**Why the height vanishes in a table.** A posture that works sweeps nearly the same area at every height, and every cell stays reachable from some direction. On recorded outcomes the right height improves the table's prediction only a little (log loss 0.345 against 0.354). Mixing postures was not the cause: keeping them apart changes nothing. *Not tested:* whether the height decides mainly if *one* posture can be followed from pick to place.

This is a statement about cheap tables, not about height as such. Project 1B, on its own branch, finds a clear effect of the height on low shelves for a search with exact motions.

## 6. Rejected hypotheses

1. *The height as network input improves RIMOR.* Not for our recipe (+2.5 [−1.6, 6.5]).
2. *Learning the choices inside the geometric planner pays.* A perfect choice does not reach the limit.
3. *A cheap table at the right height is what RIMOR needs.* The table may help a little. Its height has no measurable effect, in two versions.
4. *The learned scores improve first plans over the same table.* Not with RIMOR's destinations, in two versions.

**Open, not rejected:** RIMOR's ability on long sequences. Our composition samples few of them. And a small gain of the learned scores: about 4 points more solved pairs on moderately filled shelves, and about 4 points of first plans with the table's destinations. Neither was a planned test.

## 7. Novelty relative to RIMOR and others

| Work | Relation |
|---|---|
| RIMOR | learned estimates and search are its contribution, not ours |
| [Geometric Reasoning Networks](https://proceedings.iclr.cc/paper_files/paper/2025/file/561dd71d04695c85e1c0f6a0fbe0bd85-Paper-Conference.pdf) (ICLR 2025) | **closest to B**: a network predicts reachability and *which object blocks which grasp*, positions relative to the robot base. An appendix figure shows the effect of a higher shelf. Our table holds the same two quantities, computed instead of learned. Read in part |
| [REAP](https://arxiv.org/abs/2610.23973) (2026) | offline library of shelf motions with the cells each one hits, beside a learned search order. Precedent for the table. No change of height reported. Read in part |
| [Grasp-dependent feasibility](https://arxiv.org/abs/2512.18922) (2025) | learned from offline reachability and collision labels, one object |
| [NeuralSVCD](https://arxiv.org/abs/2509.00499) (2025) | learned collision checks of swept volumes, abstract only |

- **Not new:** reachability and blocking objects as separate features, offline tables, learned order with exact checks.
- **New as far as we searched, and negative:** a controlled answer to *where the height has to enter*, with controls for wrong height, no learning, and no online geometry. "Not found" is weak evidence.

## 8. Decision

1. **Is a direct height-conditioned RIMOR warranted?** **No**, not on this robot, shelf and kind of scene. The height enters through geometry, and what a cheap summary of it can hold does not depend enough on the height.
2. **Which architecture?** None to train now. If RIMOR has to be used at other heights without online geometry, add the table to its scores and let the table offer destinations as well (TM: 43% first plans against 32%). That is far below exact geometry (77%), and most of it comes without the networks.
3. **What can learning give that geometry cannot give cheaply?** Nothing shown here for the first plan. There are signs of about 4 points in solved pairs, against 17 points that exact geometry adds to the same table. The geometry of one scene costs 1 to 8 s, so there is little to save.
4. **Is more training justified?** No.
5. **What would be a paper?** Not a method. A study "when does learned feasibility pay, if the workspace changes?" could be one. It needs a released learned baseline besides RIMOR, a second robot or shelf type, and a condition in which geometry is expensive.

## 9. Next decisive experiment: a pilot, does such a condition exist?

Learning can only pay where exact geometry costs more than a wrong proposal, *and* where judging by networks stays cheap. Both sides grow with the number of objects. **Measure both, on few scenes, without training.**

- *Conditions:* 12, 18 and 24 objects on a larger shelf, places at 1× and 2× the resolution. First check how much of that shelf the arm reaches at all.
- *Geometry:* search time and first plans of Project 1B's newest planner, 5 pairs per condition, 94 CPU s each at most.
- *Learning:* only the time to judge candidates at each size. The quality of RIMOR's networks on another shelf is not a fair question, they were made for this one.
- *Go on* only if in some condition geometry needs more than 30 s of search **and** judging by networks takes less than a third of that. Then a learned model for that shelf is worth designing, with its data and cost. **Otherwise 1A ends as a method**, and what remains is the negative result.
- *Cost:* 6 conditions × 5 pairs × at most 94 s, **below 1 CPU-hour**, plus the larger shelf in the scene generator. No GPU, no hardware.

## Privacy

This page leaves out RIMOR's structure, sizes, thresholds and the quality of its networks. A full version is kept privately.
