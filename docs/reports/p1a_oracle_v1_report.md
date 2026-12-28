# What could a perfect learned choice save inside the geometric planner?

**Protocol:** [`p1a-oracle-v1`](../protocols/p1a_oracle_v1.md), frozen before the run. **Date:** 2026-12-28. **Lead:** Claude Opus 5.6, high effort requested. **Table:** [oracle.csv](p1a_oracle_v1/tables/oracle.csv).

**Answer: too little. Learning choices inside M7X is closed for this problem.** An oracle that hands M7X a complete verified plan solves 1.9 points more pairs and needs 0.85 of the time. The rule set before asked for 10 points or 0.80.

## Result over all pairs

160 crowded pairs of 120 scenes, seed 2, up to 5 relocations, 93.72 CPU s. A plan was known for 139 of them, from runs with other seeds. The other 21 count with the row of M7X, so nothing is selected by success. Brackets: 95% intervals from resampling scenes.

| Told | Solved | Difference in points | Time against M7X | First plan works |
|---|---|---|---|---|
| nothing (M7X) | 135 | – | 1 (25.0 s) | 96 |
| which objects (OS) | 135 | 0 | 0.99 [0.98, 0.99] | 97 |
| in which order (OO) | 135 | 0 | 1.01 [0.99, 1.03] | 96 |
| where to (OD) | 136 | +0.6 [0, 1.9] | 0.96 [0.92, 0.99] | 100 |
| **all of it (OA)** | **138** | **+1.9 [0, 4.2]** | **0.85 [0.78, 0.91]** | 107 |

- **One by one the three choices are worth almost nothing, together 15%.** On the pairs with a known plan, OS, OO and OD give 0.97, 1.01 and 0.92, OA gives 0.70. So the parts do not add up. A likely reason is that a cell is good only for *this* set in *this* order.
- **Where M7X solves the pair already**, the oracle saves 2.7 of 12.3 s. Its own choosing takes 3.1 s of the 9.6 s to the first plan of the pairs that both solve. The rest is motion planning, execution and replay, which no choice removes.

## New candidates or only another order?

**All of the gain is reordering**, by the definition of the protocol. The three pairs that OA wins are won with the known plan, and searches of the M7 family had found all three plans before: M7S with seed 0 after 89 s, M7X with seed 1 after 104 s, M7X with seed 1 and its geometry for free. In the present run M7X did not get to them among its 57 to 108 candidates. So the domain of M7X contains these plans, and it is late. No pair was won with a plan that this search is not known to find.

This is also how the test was built: the known plans come from such searches. It cannot show the value of candidates that they never produce.

For the 21 pairs without a known plan the oracle says nothing. A learned system could still have plans there that no run has found. That would need *new kinds* of candidates, which is a question about the planner's domain and not about its order. [Project 1B](../projects/1B_analytical_height_planning.md) works on it.

## What this does not say

- It bounds the help of advice **inside M7X**. It says nothing about the value of RIMOR's own way of searching, which asks for no motion while it searches. That is the subject of [`p1a-table-v1`](../protocols/p1a_table_v1.md).
- The known plan is one good plan, not the best one. Another plan could be faster to execute.
- One scene type, one arm, simulation.

**Expectation against result.** Expected were a time ratio of 0.75 to 0.85 and +2 to +4 points. The time came out at the weak end, the pairs just below. OS was expected to give most of it. That was wrong: of the single choices only the places help measurably.

## Reproduce

Scenes, rows and plans are private.

```bash
python -m vheight.p1a.oracle plans --rows EARLIER_ROWS ... --out PLANS.json
ORACLE_PLANS=PLANS.json python -m vheight.p1a.oracle run run --methods M7X OS OO OD OA --limit 160 --seed 2 --max-moves 5 --first-only --mount floor_cabinet --blind --ceiling-relaxed ...
python -m vheight.p1a.oracle table --rows ROWS --plans PLANS.json --out TABLES
```

800 runs, no crash, 3.15 CPU h.
