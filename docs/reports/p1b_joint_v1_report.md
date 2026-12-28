# Searching over arrangements at the actual shelf height

**Project 1B.** Protocol [`p1b-joint-v1`](../protocols/p1b_joint_v1.md), frozen before the new scenes were opened. 2026-12-28. Lead: Claude Opus 5.6. [Tables](p1b_joint_v1/tables), [theory](../p1b/THEORY.md). A pair is one scene at one height. A pair without a plan is unknown, not infeasible.

## 1. Result

**On 150 new crowded pairs JV8 solves 143, the previous planner M7X 123.** It loses none and needs 0.55 of the capped time. All four planned tests pass.

| Planned test, 98.75% intervals | Solved, points | Won / lost | Capped time |
|---|---|---|---|
| J1 whole method: JV8 against M7X5 | **+13.3 [5.3, 22.7]** | 20 / 0 | **0.55 [0.42, 0.72]** |
| J2 the search alone: JV8 against XV8, same domain | **+13.3 [5.7, 22.0]** | 20 / 0 | **0.57 [0.44, 0.75]** |
| J3 a published order of search: JV8 against RSC8 | **+16.7 [7.3, 27.7]** | 25 / 0 | **0.43 [0.34, 0.55]** |
| J4 the height: JVS8 against JVN8 | **+9.3 [3.3, 16.7]** | 15 / 1 | **0.58 [0.45, 0.73]** |

![Solved pairs against planning time](p1b_joint_v1/figures/solved_in_time.png)

- **Allowing more relocations gives nothing without the new search.** XV8 may use eight relocations and vacated cells and solves as many pairs as M7X5: 6 won, 6 lost.
- **The new search needs them.** 18 of the 20 pairs that JV8 wins get a plan with more than five relocations.
- **The first proposal is nearly always right.** JV8 hands 1.1 sequences per pair to the executor, M7X5 11.3.

| Mean over all 150 pairs | Solved | with ≤ 5 relocations | Capped CPU s | search | motions, execution | replay | Sequences tried |
|---|---|---|---|---|---|---|---|
| M6G5 | 98 | 98 | 40.9 | 32.8 | 8.1 | 1.6 | 26.6 |
| M7X5 | 123 | 123 | 25.6 | 18.4 | 7.2 | 2.1 | 11.3 |
| XV8 | 123 | 110 | 24.7 | 20.1 | 6.6 | 2.2 | 9.0 |
| RSC8 (adapted) | 118 | 110 | 32.9 | 27.2 | 5.7 | 2.3 | 0.9 |
| JVN8, geometry of 0.55 m | 128 | 108 | 25.0 | 8.2 | 15.6 | 2.6 | 10.2 |
| JVS8, true height, no postures told | 142 | 115 | 14.4 | 5.5 | 7.4 | 3.0 | 1.2 |
| **JV8** | **143** | 115 | **14.1** | 5.5 | 7.1 | 3.0 | 1.1 |

"Search" contains all geometry that the search asks for (IK, arm chains, clearance). Nothing is precomputed, so there is no other preparation to add. 1,050 runs, no crash.

**What it costs.** Where both solve (123 pairs), JV8 moves 0.16 objects more than M7X5 (more in 20 pairs, fewer in 5) and the robot needs 65 instead of 61 s. When the samples of the first round hold no plan with five relocations, JV8 goes on to six before it draws new samples. The number of relocations is an upper bound, not a minimum.

**On easy scenes it is no gain.** 70 new pairs with 3 to 8 other objects: JV8 solves all, M7X5 all but one. Mean time 3.9 against 4.1 s. Where both solve, JV8 needs 3.8 instead of 2.8 s and the robot 35 instead of 30 s. The new search is for crowded shelves.

## 2. What limited the old planner

Restrictions were lifted one at a time on the 52 opened pairs that M7S had failed ([table](p1b_joint_v1/tables/relax.csv)). This asks only whether the *sampled motions* allow a sequence. The executor is not involved.

PENDING_RELAX

## 3. The method

A **state** is an arrangement. A **step** carries one object to an empty cell, which may be one that another object has left. For each motion the planner knows how much room it leaves at every cell (*clearance field*, from the full arm at the given height). So it can look up what stops the motion in *any* arrangement.

**Bound.** A set *U* of objects is *closed* if removing it frees some way of the target, and its objects can be picked one after another with only earlier ones gone. κ(*W*) is the size of the smallest closed set in arrangement *W*. Every plan from *W* with the known motions has at least κ(*W*) relocations ([proposition 8](../p1b/THEORY.md)).

**Search.** Raise the allowed number of relocations one by one. Within a number, take the step with the smallest *done + κ after it*, then the cell that leaves most ways and picks open. Compute the motion of a step only when it is chosen. Drop a step if the bound exceeds the number. If the executor refuses a step, close it in this arrangement and go on. If nothing is left, draw new IK starts.

| Part | Failure it answers | Is it needed? |
|---|---|---|
| state = arrangement | M7X fixes the set first. With eight relocations there are too many sets, and a set says nothing about what is in the way after a placement | **yes**, J2: +13 points at the same choice of moves |
| κ with the picks | the objects in the way of the target may be buried themselves | **hardly**: 1 pair, 0.87 of the time [0.76, 0.97]. Counting only what stands in the way of the target does nearly as well |
| more than five relocations | the sampled domain with five holds no sequence for most failed pairs | **yes**: +11.3 points [5.3, 18.0] over the same search with five. With five, its choices run out in 24 pairs |
| vacated cells | few free cells | a little: +2.7 points [0.7, 5.3], 0.88 of the time |
| true height | motions planned for another height fail or are missed | J4: +9 points |
| grasps and postures told to the executor | the executor would search them again | no: 0.97 of the time [0.89, 1.06], one pair |

The three rows without a J were run after the result, on the same scenes ([table](p1b_joint_v1/tables/ablation.csv)). **The gain needs both: the new search and more relocations.** The new search with five gives +2.0 points over M7X5 [−1.3, 6.0], the old search with eight gives 0, together +13.3. The bound itself could be simpler than the one I built

**Guarantees and their limits.** For fixed samples the search is finite, and if it ends, no sequence exists in its grammar with the motions it can ask for (proposition 12). That is relative to samples, grid and straight or shortest carries. It is no proof that a scene is infeasible.

![A plan with a vacated cell](p1b_joint_v1/figures/plan_view.png)

*First pair in run order that M7X5 fails and JV8 solves with six or seven relocations and a vacated cell.*

## 4. Does the height matter?

PENDING_ATLAS

**For the planner it matters, and mostly on low shelves.** JVS8 and JVN8 differ only in the height for which the search computes its geometry.

| Shelf height | Pairs | Search at the true height | Search at 0.55 m |
|---|---|---|---|
| 0.15 to 0.30 m | 52 | 51 | 41 |
| 0.30 to 0.47 m | 42 | 41 | 40 |
| 0.47 to 0.63 m (contains 0.55) | 43 | 40 | 38 |
| 0.63 to 0.68 m | 13 | 10 | 9 |

![Height control](p1b_joint_v1/figures/height_control.png)

JVN8 tries 10.2 sequences per pair instead of 1.2: the plans it finds for 0.55 m do not work at the real height. **Not everything here is about height.** The gain of JV8 over M7X5 comes from the search and appears at every height. The height is why this search has to work with geometry of the actual shelf, not why it is better than M7X.

## 5. What is new and what is not

| Work | What it has | Difference |
|---|---|---|
| [FFRob](https://arxiv.org/abs/1608.01335) (Garrett et al.) | relaxed plans in which a picked object vanishes, with reachability in the preconditions, as a heuristic | the closest idea. κ is the *optimal* relaxed plan (h⁺), used to prune, from clearance fields of the full arm |
| [Stilman et al. 2007](https://www.ri.cmu.edu/pub_files/pub4/stilman_michael_2007_1/stilman_michael_2007_1.pdf) | backward search with swept volumes | compared here in an adapted form (RSC8) |
| [Wang et al. 2021](https://arxiv.org/abs/2101.12241), [2022](https://arxiv.org/abs/2203.10379) | search over arrangements with monotone sub-plans | full rearrangement to given goals. Here the places are free and the number of relocations is bounded |
| [Krontiris and Bekris 2015](https://people.cs.rutgers.edu/~kb572/pubs/Krontiris_Bekris_rearrangement_RSS2015.pdf) | stored sets of colliding poses per roadmap edge | sets per motion are known |
| [Hauser](https://motion.cs.illinois.edu/papers/ijrr2014-MCR-preprint.pdf) | fewest obstacles to remove for one path | no picks, no places for what is removed |
| [REAP](https://arxiv.org/abs/2610.23973) (2026) | learned order of search, stored shelf motions with colliding cells | learned, one shelf geometry per training |
| [MO-SeGMan](https://arxiv.org/abs/2511.01476) (2025) | smallest critical sets, clearance maps for places, best first | full rearrangement, no bound on relocations. Read in part only |

- **Not new:** each ingredient on its own.
- **The nearest thing to a theorem, κ as an exact relaxed plan, is not what makes it work.** Without the picks in the bound the search loses one pair.
- **Possibly new:** the combination. A best-first search over arrangements with free places, in which every arrangement is judged by what the *full arm at the actual height* can still not pass, needs about one sequence per query from the executor. And two controlled results: more relocations help only with this search, and the same search with another shelf height loses 9 points. "Not found" is weak evidence.

## 6. Weaknesses

1. **The published baseline is my adaptation** on our motions. No published system was run as released.
2. One arm, one shelf, full-height columns, side grasps, a 6 × 6 grid, simulation. The mounting of the real robot is still unmeasured.
3. All scenes come from my own generator. The scene list is new, the kind of scene is not: the method was developed on the same kind.
4. PENDING_TAIL
5. Relocations are not minimal, and long plans cost robot time (up to eight relocations, 74 s in the mean over all solved pairs).
6. One seed per method. Scenes are the unit of the intervals, not seeds.

**Deviations.** The run was stopped once and resumed with three cores instead of one. Pairs were kept, and every pair ran on one core. The number of development pairs in the protocol was reached with a version that differs from the frozen one only in the names of methods and the controls JVN8 and JVS8.

## Reproduce

```bash
python -m vheight.hp.generate random --name NAME --count 75 --others 9 12 --manifest KNOWN.jsonl --out BUILD
python -m vheight.p1b.freeze --build BUILD --frozen FROZEN
python -m vheight.p1b.grammar run --methods M6G5 M7X5 XV8 RSC8 JVN8 JVS8 JV8 --max-moves 8 --seed 0 --budget 93.72 --first-only --mount floor_cabinet --ceiling-relaxed --blind --scenes FROZEN/crowded --roots FROZEN/roots ...
python -m vheight.p1b.joint_result --rows ROWS.jsonl --out TABLES
python -m vheight.p1b.relax look|table ...      python -m vheight.p1b.atlas look|table ...
python -m vheight.p1b.figures --tables TABLES --out FIGURES
```
