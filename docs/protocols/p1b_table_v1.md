# Protocol `p1b-table-v1`: is a library of precomputed motions worth building?

**Project 1B.** Frozen on 2026-12-27, before any run with seed 1 on these pairs. Lead: Claude Opus 5.6. Method M7S and all shared code are those of commit `52febf9`.

**What was known before.** The pairs come from the crowded track of `rimor-hp-v4` and are opened: seed 0 of M7S failed on 52 of 332. An earlier look at these failures used recorded attempts, and almost all of them were *random* attempts. They say little about the guided search. Six solved pairs were used to develop the meter; their old plans came out again in all six. No run of the variants below on a failed pair has been looked at.

## 1. Question

M7T, the old test of a precomputed table, mixes four things: motions known in advance, batched kernels, slow arm postures near joint limits, and time that is not charged. Which of them solves pairs that M7S does not?

## 2. Pairs

- *Failed:* the 52 pairs that M7S did not solve in the study (seed 0).
- *Matched:* 52 pairs that M7S solved, each from another scene, used once and in no failed pair. Same kind of scene; nearest number of objects, then nearest shelf height. Solve time and plan are not used. Mean number of objects 10.87 on both sides, mean height 0.479 and 0.463 m.
- Hash of the set: `f02552e2b6ae45c5…` (`python -m vheight.p1b.pairs`).

The failed pairs were chosen *because* a run failed. A new seed alone will solve some of them. The comparison is therefore always with a new seed of M7S, never with the old runs.

## 3. Variants, all with seed 1

Common: one CPU core of the fast type, 93.72 s budget, up to five relocations, stop at the first executed plan, same executor, replay and margins. All variants of a pair run back to back on one core.

| | Method | Clock that ends the run |
|---|---|---|
| S | M7S | charged |
| X | M7X: batched carries, same decisions as S | table |
| P | M7X, and slow postures are asked at once for every straight motion, as in M7T | table |
| F, T | a real table built before the search: with the postures of X, with those of P (T is M7T) | charged, table building apart |

**One run, three clocks.** X and P compute a motion when it is needed and book its CPU separately. No decision reads the clock. So the state of a run at time *t* of a clock is the state of a planner that really has this clock.

- *charged:* all CPU.
- *table:* without IK, approach, lift and straight carries of the first pass and without arm motions in the executor. This is the clock of M7T.
- *kernels:* without any IK, arm motion or arm clearance map. No library of motions for a known height can save more. A run ends on the table clock, so on this clock the count is a lower bound; pairs still open are counted.

A run of X or P also ends at twice the budget of charged CPU. Such runs count as not solved, and the result is given a second time with all of them counted as solved.

S, X, P run on all 104 pairs. F and T run on the first 12 pairs of the launch order (balanced). They test whether "P on the table clock" stands for the real M7T, and measure CPU, memory and size of a real table. Launch order is a hash order that keeps failed and matched pairs balanced, so an early stop leaves a balanced sample.

## 4. Decision

**Continue with a library of motions if P on the table clock (a) solves at least 13 more of the 52 failed pairs than S with the same new seed, and (b) leaves at most 2 of the 52 matched pairs unsolved.** The thresholds are the project owner's.

The table is free here. A pass is not a speedup and not a reusable library.

**Where the gain comes from**, always counts of the 52 failed and 52 matched pairs:

| Effect | Comparison |
|---|---|
| batching | X charged − S |
| precomputation alone | X table − X charged |
| slow postures, paid when needed | P charged − X charged |
| slow postures, free | P table − X table |
| the most any library could give | X and P on the kernels clock |

- If at least half of the gain of P remains in "slow postures, paid when needed", a planner that asks more postures is the simpler explanation and comes first.
- If the stop of CPU (section 6) hits before all pairs are done, the result is a pilot: *inconclusive*, with the cost to finish. The threshold is not scaled down.
- **If it fails:** no library. The project turns to the question over which heights a plan stays executable.

*Expectation, written down before the runs:* it fails. The failed searches had finished their first pass early and went on for a median of dozens of sets. They look short of choices, not of time.

## 5. Diary of the guided search (descriptive)

For S, X and P, guided search only: number of sets of objects kept, orders left after pruning, steps done before the search of a set ended, and the first reason that held (no room for the hand, no free pick, no cell that keeps later steps open, open cells taken, no route in the plane, arm cannot follow, objects stop the arm, target has no motion, limit of tries, refused by the executor). CPU by part of the planner. Candidates and first plans of the guided and the random part are counted apart. The time of the diary itself is on no clock.

## 6. Analysis and limits

- Counts per cell of the table, paired differences with exact McNemar p values (descriptive, no test besides the rule in section 4), CPU to first plan on pairs that both solve.
- Preprocessing CPU, memory and number of stored motions are reported apart from online CPU, and total CPU next to it.
- Cap: 8.0 CPU h for all runs of this protocol, three workers.
- A pair without a plan stays UNKNOWN.
- One new seed. Opened scenes. Results are exploratory for any claim beyond the decision above.
