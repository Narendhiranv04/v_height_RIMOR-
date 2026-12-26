# HP3-L: literature check of the candidate method

Date: 2026-12-26. Model: Claude Opus 5.6. About 20 web searches. "Not found" is weak evidence.

## Verdict

**No single part (a) to (e) is new as an idea.** I did not find them used for a real-valued shelf height, or a measurement of how blocking sets change with it. The closest paper is two months old: REAP [1].

## Part by part

**(a) Obstruction families: known in parts.**
- Hauser [2] defines an *irreducible constraint removal*: a set that opens a path while no strict subset does. That is F_h for one motion query.
- CIRS [3] collects one colliding object set per grasp configuration. It combines them into sets that together block every grasp: the same information from the other side. LRS [4] extends this to start and goal positions.
- *Remaining difference:* the family covers a whole action, selects the objects to move, and is studied as a function of h. I found no critical-height analysis.

**(b) Shadow tables: known, except for the projection.**
- REAP [1] computes each shelf motion once, offline, and stores it with the set of cells it collides with. An action is feasible if some stored motion hits no other occupied cell: "a check is a table lookup".
- Earlier forms store the blocking object positions per roadmap edge: Krontiris and Bekris [5], the labelled roadmap [3], and FFRob [6], which fills its table lazily. Leven and Hutchinson [7] and Murray et al. [8] do it for workspace cells.
- *Remaining difference:* the column assumption reduces the table to one planar shadow per motion, valid for any object radius and position. I found no rearrangement paper that does this. It is specific to this benchmark.

**(c) Option preservation: known in parts.**
- Cheong et al. [9] choose the slot that invalidates the fewest other valid slots. SDPP [10] penalises placements that reduce the accessible shelf area. Dogar and Srinivasa [11] forbid placements inside the volume needed by later actions.
- *Remaining difference:* we count surviving *target realisations*, not free slots or area, and do not commit to one target path first, as [11] and [12] do. This resembles the textbook "least constraining value" rule.

**(d) Height-free lower bound: idea known, this use not found.**
- Bayraktar et al. [13] ignore the robot, plan for the objects alone, and use the result as an admissible heuristic on the number of actions.
- Lee et al. [14] and Nam et al. [15] decide relocations from a planar end-effector model, but as a plan, not as a bound.
- *Remaining difference:* one bound that holds for every shelf height. The proof holds only for the source's collision model, 16 grasp directions and placement tolerance.

**(e) IK atlas over absolute finger height: known in parts.**
- RM4D [16] keeps TCP height as one of its four map coordinates, so another height is another slice. OpenRAVE [17] clusters base poses modulo planar position and rotation, which keeps height. Vahrenkamp et al. [18] cut inverse reachability with the floor plane.
- *Remaining difference:* these maps store reachability or base poses, not joint solutions followed by branch. Reuse across heights follows from the fixed base: engineering.

**Shelf height as a variable: no systematic study found.** REAP has levels at several fixed heights, but I saw no analysis by height. Rath et al. [19] compare two table heights, for run time only.

**Task and motion planning.** Reporting blocking objects to the task level is established [20, 21]. G-TAMP [22] ranks blockers by collision frequency; IDTMP [23] adds failed motions as constraints. I found no Benders-type method with minimal blocking sets.

## The single strongest existing alternative

**REAP [1].** A fixed Panda moves a target to another cell of a multi-level grid shelf with 1 to 10 blockers, and solves 99 to 100% of the problems. Differences: front grasps only, fixed shelf geometry, a learned search order, and no claim of fewest moves.

A fair comparison without learning is its table with breadth-first search by number of moves. Its libraries took 1.6 to 49 minutes to build per shelf. My inference: a new height needs a new library. That is the opening for (b) and (e); measure it, with our own build time.

CIRS/LRS [3, 4] is the classical alternative to discuss; it assumes a given final arrangement.

## Claims we must not make

- First to use minimal blocking sets, collision tables per object cell, or lazy motion checks.
- First to choose parking places that keep options open.
- First robot-free lower bound, or first reusable IK or reachability map.
- "Exact" or "minimum relocations" without "for the sampled motions and cells".
- That nobody has varied shelf height.

## Claims that seem defensible

1. "We study how the minimal sets of blocking objects change with a continuously given shelf height. We are not aware of an earlier systematic study."
2. "For objects treated as full-height columns, the planar shadow of a motion decides its collisions with movable objects at every cell. This extends stored collision sets [1, 3, 5, 6] to supplied heights without a new library per height." *(Only if the measurements support it.)*
3. "A hand-and-object relaxation gives a lower bound on relocations that holds at every shelf height, under the stated collision model and grasp set."
4. "The combination reduces planning time by X against a per-height table with breadth-first search." *(Needs that baseline.)*

## References and what I read

| # | Work | Read |
|---|---|---|
| 1 | Swoboda, Geffner. REAP. 2026. [arXiv:2610.23973](https://arxiv.org/abs/2610.23973) | Method, results, shelf appendix |
| 2 | Hauser. Minimum constraint removal. IJRR 2014. [preprint](https://motion.cs.illinois.edu/papers/ijrr2014-MCR-preprint.pdf) | Definition and exact search |
| 3 | Wang, Miao, Bekris. Prehensile rearrangement (CIRS, labelled roadmap). 2022. [arXiv:2110.02814](https://arxiv.org/abs/2110.02814) | Method section |
| 4 | Wang, Gao, Yu, Bekris. Lazy rearrangement (LRS). 2022. [arXiv:2203.10379](https://arxiv.org/abs/2203.10379) | Method, monotone part |
| 5 | Krontiris, Bekris. Difficult rearrangement instances. RSS 2015. [PDF](http://www.roboticsproceedings.org/rss11/p45.pdf) | Method parts, preprocessing |
| 6 | Garrett et al. FFRob. [arXiv:1608.01335](https://arxiv.org/abs/1608.01335) | Reachability graph section |
| 7 | Leven, Hutchinson. Changing environments. IJRR 2002. [PDF](https://faculty.cc.gatech.edu/~seth/ResPages/pdfs/LevHut02a.pdf) | Mapping section, in part |
| 8 | Murray et al. Motion planning on a chip. RSS 2016. [PDF](http://www.roboticsproceedings.org/rss12/p04.pdf) | Method section |
| 9 | Cheong et al. Where to relocate? 2020. [arXiv:2003.10863](https://arxiv.org/abs/2003.10863) | Method section |
| 10 | Wingender et al. Accessibility-preserving placement (SDPP). 2026. [arXiv:2608.16741](https://arxiv.org/abs/2608.16741) | Accessibility map section, in part |
| 11 | Dogar, Srinivasa. Non-prehensile planning. 2012. [PDF](https://personalrobotics-files.cs.washington.edu/dogar2012planning.pdf) | Passages on negative goal regions |
| 12 | Active sensing and rearrangement for retrieval. 2024. [arXiv:2411.11733](https://arxiv.org/abs/2411.11733) | Method passages |
| 13 | Bayraktar et al. Rearrangement puzzles. 2023. [arXiv:2212.02955](https://arxiv.org/abs/2212.02955) | Introduction, state-space section |
| 14 | Lee et al. Obstacle rearrangement. 2019. [arXiv:1902.06907](https://arxiv.org/abs/1902.06907) | Method passages |
| 15 | Nam et al. Target retrieval. 2020. [arXiv:2003.11420](https://arxiv.org/abs/2003.11420) | Problem section, passages |
| 16 | RM4D. 2024. [arXiv:2410.06968](https://arxiv.org/abs/2410.06968) | Method section, in part |
| 17 | OpenRAVE inverse reachability. [docs](http://openrave.org/docs/latest_stable/openravepy/databases.inversereachability/) | Documentation page |
| 18 | Vahrenkamp et al. Reachability inversion. 2013. [PDF](https://h2t.iar.kit.edu/pdf/Vahrenkamp2013.pdf) | Method section |
| 19 | Rath, Jindal, Thomas. Infeasibility detection. RA-L 2026. [arXiv:2609.32806](https://arxiv.org/abs/2609.32806) | Abstract, discussion |
| 20 | Srivastava et al. Interface layer. ICRA 2014. [PDF](https://aima.eecs.berkeley.edu/~russell/papers/icra14-planrob.pdf) | Passages; more in HP-1 |
| 21 | Kim et al. Geometric TAMP. IJRR. [arXiv:2203.04605](https://arxiv.org/abs/2203.04605) | Predicate and heuristic section |
| 22 | G-TAMP on scene graphs. 2026. [arXiv:2612.38731](https://arxiv.org/abs/2612.38731) | Failure-handling passages |
| 23 | Dantam et al. IDTMP. RSS 2016. [PDF](http://www.roboticsproceedings.org/rss12/p02.pdf) | Passages |
| – | Checked, not decisive: Wang et al. [2101.12241](https://arxiv.org/abs/2101.12241); Thomas et al. [2610.12609](https://arxiv.org/abs/2610.12609); Nakhimovich et al. [2303.14562](https://arxiv.org/abs/2303.14562); PDDLStream [1802.08705](https://arxiv.org/abs/1802.08705); Ren et al. [2103.05456](https://arxiv.org/abs/2103.05456); shelf arrangement [2206.08607](https://arxiv.org/abs/2206.08607) | Method (first three), passages (PDDLStream, Ren), abstract (last) |
| – | **Not read:** Lagriffoul and Andres 2016 (download failed; introduction read for HP-1); Zacharias et al. (only through [16]); Ahn et al. 2021; Khodeir et al.; Ait Bouhsain et al. 2025 (only through [1]); GPU voxel planners; two patents on 2-D projections of swept volumes, [US 11787052](https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/11787052) and 11911908, seen in a search result. Read these before claiming (b) | – |
