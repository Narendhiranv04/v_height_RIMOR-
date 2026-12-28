# Protocol `p1a-oracle-v1`: what could a perfect learned choice inside M7X save?

Project 1A. **Frozen 2026-12-28 before the run.** Seen before the freeze: 4 development pairs, to test the code. No learned part is involved.

**Scope.** This measures the opportunity for learning *inside M7X*. It says nothing about RIMOR's own architecture, which avoids the work that M7X does online. That is a separate question of this assignment.

## 1. Runs

- *Population:* the first **160 pairs** in launch order of the opened track `hard` (crowded scenes, up to five relocations). Pairs without any known plan stay in.
- *Known plan of a pair:* fewest relocations, then shortest motion, among all verified plans of earlier runs (methods M6G, M6V, M7S, M7X with seeds 0 and 1, among them runs with four times the budget). A plan is known for 286 of the 332 pairs of the track.
- *Seed 2 for all arms*, so no arm repeats the run that found the plan. 93.72 CPU s, first plan ends the run, all arms of a pair back to back on one core.

| Arm | The oracle tells |
|---|---|
| M7X | nothing |
| OS | which objects: this set is tried first |
| OO | in which order: orders that agree with the plan come first, in every set |
| OD | where to: the cell of the plan comes first for its objects |
| OA | all three: the plan is the first candidate |

The oracle only **reorders**. No candidate is removed or added. A pair without a known plan counts in every arm with its M7X row.

## 2. Decision (kept from the [design of the learning experiment](../p1a/LEARNING_EXPERIMENT.md))

Learning the choices inside M7X stays a candidate only if **OA solves at least 10 points more pairs than M7X, or needs at most 0.80 of its capped mean time**. Point estimates decide, intervals are reported. The same numbers for OS, OO and OD say which choice carries the gain.

## 3. New candidates against reordering

- *Reordering:* gain of OA on pairs that M7X solves, plus pairs that it wins although an M7X run (any seed, up to 375 s) had found the plan.
- *New candidate:* a pair won with a plan that no M7X or M7S run is known to find.
- *Outside both:* pairs without a known plan. They are counted, and no statement is made about what an oracle could do for them.

Bias to keep in mind: the known plans come from searches like M7X. An oracle built from them flatters pairs that such searches can solve, and is silent on the others. This is why the whole population is the denominator.

## 4. Analysis

Ratios of capped means and differences in points, 95% bootstrap over scenes. Groups by result (M7X solves or fails) are descriptive.

*Expectation, written before the run:* OA 0.75 to 0.85 of the time and +2 to +4 points. OS gives most of it. OO gives nothing.

Cap 5 CPU h.
