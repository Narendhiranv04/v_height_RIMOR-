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
| **A** | original RIMOR | none | TA (R0 before) |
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

(cells passed on the way are included in the minimum). Then

> P(Y | *h*) = *f*(RIMOR's Y, slack of the target's move at the end)
> P(X | *h*) = *g*(RIMOR's X, smallest slack of the steps, number of steps)

with *f* and *g* fitted by logistic regression.

**Why this one.** The height reaches exactly the two parts that depend on it. RIMOR's networks, proposals, search and composition of long sequences stay. Seven numbers are fitted, on 1,593 outcomes. Nothing is retrained.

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

[Report](../reports/p1a_table_v1_report.md): 224 opened pairs, all methods in one executor, 40 CPU s, rules frozen before the run.

| Question | Answer | Strength |
|---|---|---|
| Does the table improve RIMOR? (B against A) | first plan 37.9 instead of 31.7%, +6.2 points [−0.4, 13.1] | likely, just misses the planned test |
| Is that the **height**? | **no**: 0.0 points [−4.0, 4.0] against the same table at 0.55 m | clear |
| Do the learned scores add to the table? | +1.8 [−2.7, 6.3] | not shown |
| … on RIMOR's own layouts? | +12.5 [4, 23] with the table's destinations, 48 pairs | not planned, small |
| Is RIMOR's search cheaper than online geometry? | 2 against 4 s on average, equal on ordinary scenes | clear for this software |
| Is RIMOR cheaper as a whole? | **no**: failed proposals cost it 20 s of motion planning, M7X 4.5 s | clear |
| Do longer composed sequences help? | hardly: 1 (TB) and 7 (TM) of 104 crowded pairs are solved with more than three relocations, 40 by M7X | clear |
| Can a perfect choice speed up the geometric planner? | 15% of the time, +1.9 points. 20% or 10 points were asked | [planned test](../reports/p1a_oracle_v1_report.md) |

**Why the height vanishes.** The table takes the best of all postures for every cell and direction. A posture that works sweeps nearly the same area at every height, and every cell stays reachable from some direction. What the height decides is whether *one* posture can be followed from pick to place without a break. That is a property of a whole motion, not of a cell.

This is a statement about cheap tables, not about height as such. Project 1B's search loses 9 points if it computes its exact geometry for 0.55 m.

## 6. Rejected hypotheses

1. *The height as network input improves RIMOR.* Not for our recipe (+2.5 [−1.6, 6.5]).
2. *Learning the choices inside the geometric planner pays.* A perfect choice does not reach the limit.
3. *A cheap table at the right height is enough for RIMOR.* The height in it has no measurable effect.
4. *The limit of three relocations hid RIMOR's ability on crowded scenes.* It proposes longer sequences and they fail.
5. *RIMOR's destinations are the weak part.* Only partly: the table's destinations give +4.9 points [0.9, 9.2] with the same scores (not planned).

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

1. **Is a direct height-conditioned RIMOR warranted?** **No**, not on this robot, shelf and kind of scene.
2. **Which architecture?** None to train now. If RIMOR has to be used at other heights without online geometry: destinations and slack from the table, RIMOR's scores added (**TM**, 43% first plans against 32%). It is the best of its class and far below geometry (77%).
3. **What can learning give that geometry cannot give cheaply?** Here: knowledge about the layouts it was trained on, and nothing measurable elsewhere. Geometry of one scene costs 1 to 8 s, so there is little to save.
4. **Is more training justified?** No.
5. **What would be a paper?** Not a method. A study "when does learned feasibility pay, if the workspace changes?" could be one. It needs a released learned baseline besides RIMOR, a second robot or shelf type, and the scaling experiment below.

## 9. Next decisive experiment: where does geometry become expensive?

Learning can only pay where exact geometry costs more than a wrong proposal. So measure that first. **It needs no training.**

- *Vary* the number of objects (6, 12, 18, 24, on a larger shelf) and the resolution of the places (1×, 2×).
- *Measure* the search time of the geometric planners (M7X, and Project 1B's newer search) against the constant cost of RIMOR's networks, and how often the first proposal works.
- *Go back to learning* only if there is a range in which geometry needs more than 30 s of search per query, and the share of working first proposals of a learned method, needed to win, is below 50% there. Both limits are to be frozen before the run.
- *Stop 1A as a method* otherwise.
- *Cost:* 4 × 2 conditions × 40 pairs × 2 planners at about 60 s: **about 11 CPU-hours**, no GPU, no hardware, one day of work for the larger shelf. RIMOR itself is not run on the larger shelf, its networks were made for this one.

## Privacy

This page leaves out RIMOR's structure, sizes, thresholds and the quality of its networks. A full version is kept privately.
