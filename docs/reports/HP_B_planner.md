# HP-B: planner, baselines and one-query CLI

Date: 2026-12-24. Protocol `rimor-hp-v1` DRAFT 2, sections 3 to 7. Development scenes only. Nothing here is frozen, and nothing here is an evaluation result: 12 scenes, one seed, some of them used for tuning.

## Result

Contact-free, replayed solutions within 46.86 CPU s, 12 scenes at 0.425, 0.55 and 0.675 m (36 pairs):

| Method | Solved | 0.425 | 0.55 | 0.675 | Relocations 1 / 2 / 3 | Median CPU s to first solution | Solved by 23.43 s |
|---|---|---|---|---|---|---|---|
| M1 original sequence | 27 | 7 | 11 | 9 | 10 / 9 / 8 | 8.2 | 24 |
| M2 six-plan bank | 30 | 9 | 11 | 10 | 14 / 7 / 9 | 6.8 | 29 |
| M3 sweep at 0.55 m | 33 | 9 | 12 | 12 | 13 / 9 / 11 | 10.5 | 25 |
| **M4 sweep at h** | **34** | 10 | 12 | 12 | 13 / 9 / 12 | 11.7 | 28 |
| M4 with rankings | 33 | 10 | 11 | 12 | 13 / 10 / 10 | 16.5 | 20 |
| M5 random | 18 | 4 | 7 | 7 | 14 / 3 / 1 | 12.4 | 15 |
| *After the correction, second run:* M3 | 29 | 8 | 11 | 10 | 13 / 9 / 7 | 13.7 | 23 |
| *After the correction, second run:* M4 | 32 | 9 | 11 | 12 | 13 / 9 / 10 | 10.5 | 26 |

The two runs of M3 and M4 differ through CPU speed, not through the correction (see "CPU time is not stable"). Median times are over each method's own solved pairs, so they are not directly comparable.

Read plainly:

- **M1 already solves most pairs (27 of 36).** Shared, faster motion planning with new seeds does much of the work.
- **M4 solves 7 pairs that M1 does not and loses none** in the first run; in the second run 6 and 1. Against M2: 4 and 0, then 3 and 1.
- **M3 ties M4.** First run 33 against 34, and equal relocation counts on every pair both solve. The second run (29 against 32) does not show a height effect: M3 ran on slower cores. There is no evidence here that asking the discrete question at the right height matters.
- **The rankings do not help.** One pair gained, two lost, later first solutions. They stay off.
- **M5 does not tie.** It solves 18, mostly one-move scenes.
- **M4 is slower than M1 and M2 where all succeed:** the first solution comes about 4 CPU s later than M1's (median of paired differences). Without the guidance cost the difference is about −0.5 s.
- M4 does not always find the shorter plan. On pairs both solve it uses fewer relocations than M1 in 5 and more in 2. The stopping rule ends after the current pass, so a short plan that failed once is not tried again.

No replay was rejected in 288 solves. M5 made contact in 19 of 599 executed steps, the others in 3 to 9 of 110 to 170. Such steps were undone and another branch was tried. No accepted plan came from the unguided share of M3 or M4.

## What rescued the pairs M1 missed

Cheapest class over all methods' solutions, for the 7 pairs that M4 solved and M1 did not:

| Scene, h | M1 stopped at | Cheapest rescue found |
|---|---|---|
| 3, 0.425 | target, free move | other destination |
| 10, 0.675 | relocation, carry | other destinations and order |
| 11, 0.425 | relocation, carry | fewer objects (rankings on); otherwise another object |
| 11, 0.675 | relocation, carry | fewer objects (M5); otherwise another object |
| 5, 0.55 | target, carry | additional object |
| 5, 0.675 | relocation, carry | additional object |
| 10, 0.425 | target, retreat | another object |

Other grasps, IK or paths for the same sequence rescued none of them: M1 itself spends its whole budget on that. "Fewer objects" means a strict subset of the original objects with new destinations.

## Unsolved pairs and last cause

| Method (first run) | Unsolved pairs: scene, h: furthest stage |
|---|---|
| M4 | 2, 0.425: no sequence reached the executor. 5, 0.425: target lift, all branches stopped by deterministic checks |
| M3 | 2, 0.425: target carry. 5, 0.425: target carry. 9, 0.425: target step executed with contact |
| M4, rankings | 2, 0.425: no sequence. 2, 0.55 and 8, 0.425: target free move |
| M1 | target carry 3, relocation carry 4, target free move 1, target retreat 1 |
| M2 | target carry 3, target approach 2, target retreat 1 |
| M5 | target carry route 10, approach 6, carry 1, free move 1 |

All are `UNKNOWN`. Scene 2 at 0.425 m was not solved by any method. Scene 5 at 0.425 m was solved once, by M4 with rankings.

## Per pair

`relocations / CPU s to first solution`; `-` = not solved. M3b and M4b are the second runs.

| Scene | L | Objects | h | M1 | M2 | M3 | M4 | M4 ranked | M5 | M3b | M4b |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 0 | 1 | 5 | 0.425 | 1/4 | 1/4 | 1/6 | 1/10 | 1/10 | 1/8 | 1/8 | 1/8 |
| 0 | 1 | 5 | 0.550 | 1/13 | 1/11 | 1/17 | 1/12 | 1/7 | 1/17 | 1/12 | 1/12 |
| 0 | 1 | 5 | 0.675 | 1/3 | 1/4 | 1/6 | 1/7 | 1/5 | 1/5 | 1/6 | 1/5 |
| 1 | 1 | 4 | 0.425 | 1/5 | 1/7 | 1/31 | 1/9 | 1/7 | 1/10 | 1/25 | 1/8 |
| 1 | 1 | 4 | 0.550 | 1/8 | 1/8 | 1/10 | 1/13 | 1/14 | 1/13 | 1/15 | 1/10 |
| 1 | 1 | 4 | 0.675 | 1/3 | 1/3 | 1/13 | 1/4 | 1/4 | 1/8 | 1/14 | 1/4 |
| 2 | 1 | 6 | 0.425 | - | - | - | - | - | - | - | - |
| 2 | 1 | 6 | 0.550 | 1/9 | 1/18 | 1/9 | 1/13 | - | 1/21 | 1/9 | 1/8 |
| 2 | 1 | 6 | 0.675 | 1/5 | 1/3 | 1/11 | 1/15 | 1/8 | 1/14 | 1/16 | 1/10 |
| 3 | 1 | 4 | 0.425 | - | 1/6 | 1/7 | 1/8 | 2/14 | 1/11 | 1/10 | 1/6 |
| 3 | 1 | 4 | 0.550 | 1/6 | 1/4 | 1/8 | 1/12 | 1/7 | 1/9 | 1/8 | 1/8 |
| 3 | 1 | 4 | 0.675 | 1/2 | 1/2 | 3/20 | 3/17 | 1/4 | 1/12 | 3/21 | 3/16 |
| 4 | 2 | 5 | 0.425 | 2/24 | 1/14 | 1/8 | 1/14 | 1/14 | 1/28 | 1/11 | 1/14 |
| 4 | 2 | 5 | 0.550 | 2/8 | 1/8 | 1/6 | 1/6 | 1/8 | 1/12 | 1/9 | 1/6 |
| 4 | 2 | 5 | 0.675 | 2/11 | 1/7 | 1/8 | 1/9 | 1/10 | 1/10 | 1/7 | 1/9 |
| 5 | 2 | 5 | 0.425 | - | - | - | - | 3/37 | - | - | - |
| 5 | 2 | 5 | 0.550 | - | - | 3/31 | 3/44 | 3/34 | - | 3/33 | - |
| 5 | 2 | 5 | 0.675 | - | - | 3/14 | 3/11 | 3/26 | - | 3/20 | 3/12 |
| 6 | 2 | 5 | 0.425 | 2/14 | 2/14 | 3/39 | 3/38 | 3/28 | - | 3/40 | 3/43 |
| 6 | 2 | 5 | 0.550 | 2/25 | 2/15 | 2/9 | 2/9 | 2/15 | 3/22 | 2/14 | 2/10 |
| 6 | 2 | 5 | 0.675 | 2/2 | 2/2 | 2/7 | 2/6 | 2/11 | 2/23 | 2/10 | 2/7 |
| 7 | 2 | 7 | 0.425 | 2/6 | 2/6 | 2/10 | 2/10 | 2/32 | - | 2/14 | 2/13 |
| 7 | 2 | 7 | 0.550 | 2/5 | 2/5 | 2/8 | 2/8 | 2/27 | - | 2/13 | 2/9 |
| 7 | 2 | 7 | 0.675 | 2/5 | 2/4 | 2/8 | 2/7 | 2/26 | - | 2/12 | 2/7 |
| 8 | 3 | 8 | 0.425 | 3/33 | 2/34 | 3/47 | 3/37 | - | - | - | 3/39 |
| 8 | 3 | 8 | 0.550 | 3/15 | 3/10 | 3/35 | 3/36 | 3/36 | - | - | 3/37 |
| 8 | 3 | 8 | 0.675 | 3/7 | 3/6 | 3/42 | 3/17 | 3/31 | - | - | 3/17 |
| 9 | 3 | 6 | 0.425 | 3/21 | 3/18 | - | 3/40 | 1/17 | - | - | - |
| 9 | 3 | 6 | 0.550 | 3/10 | 3/8 | 2/15 | 2/15 | 2/30 | - | 2/23 | 2/16 |
| 9 | 3 | 6 | 0.675 | 3/9 | 3/6 | 3/35 | 3/22 | 3/28 | - | - | 3/33 |
| 10 | 3 | 6 | 0.425 | - | - | 3/23 | 3/31 | 3/39 | - | 3/25 | 3/38 |
| 10 | 3 | 6 | 0.550 | 3/13 | 3/9 | 3/8 | 3/8 | 3/17 | - | 3/12 | 3/11 |
| 10 | 3 | 6 | 0.675 | - | - | 3/7 | 3/6 | 3/37 | - | 3/10 | 3/6 |
| 11 | 3 | 8 | 0.425 | - | 3/16 | 2/20 | 2/16 | 2/21 | - | 2/31 | 2/25 |
| 11 | 3 | 8 | 0.550 | 3/10 | 3/10 | 2/21 | 2/22 | 2/21 | 2/35 | 2/32 | 2/22 |
| 11 | 3 | 8 | 0.675 | - | 3/7 | 2/13 | 2/7 | 2/16 | 2/25 | 2/20 | 2/11 |

Scenes: A1 panel, four per original plan length L, those with at least two spare objects first, then by SHA-256 of a fixed salt and the scene ID. All 12 have two or more spare objects. "Objects" counts the target.

## CPU time is not stable

M3 and M4 were run twice. Up to the budget, every pair produced the same sequences in the same order in both runs, except where the correction applies (scene 2 at 0.425 m, M4 only). But on pairs with identical candidates the CPU time of the second run was 0.65 to 1.57 times that of the first; the median ratio was 1.00 for M4 and 1.43 for M3. Other jobs ran on the host at the same time. Its processor mixes fast and slow cores, which is the likely reason; this was not tested.

Consequence: 2 of 34 M4 solutions and 4 of 33 M3 solutions disappeared for this reason alone. **At this budget a difference of a few pairs between methods is within the noise of the clock.** The evaluation needs pinned cores of one kind, or methods interleaved on the same core.

## What was built

- `hypo.py`: the hypothetical scene. Objects stand at their start, at a cell centre, or 50 m away. Tested: a removed object appears in no check and changes no other; the carry routes equal those of an environment built without it; with everything back, answers equal those of a fresh layer bit for bit; questions leave the execution environment unchanged. Answers are memoised by placement, arm pose, object, cell and seed; plans found in one placement are tried first in the next.
- `streams.py`: M1 to M5, pure. M3 and M4 are one class; the sequences at 0.55 m were identical on all 12 scenes.
- `plan.py`: shared executor loop and `solve`.
- `cli.py`: one query, `--replay`, `--polish`, and the isolated target check for unsolved queries. Tried on a solved query (replay reproduces it with deviation 0, and is refused at another height), an unsolved one and a height given in centimetres.
- `motion.py`, allowed parts: cheap stages first, straight routes before searches, caches.

**Retry rule, same for all methods.** All branches stopped by deterministic checks: new IK starts for that object. A search used up its cap: new path seed and larger cap. Execution failed or touched something: other branches, then a new path seed. Every third failure of a step also gives up the step before it.

**Search caps, chosen on data.** On scenes 5 and 9, most free moves missed with 40 iterations were found with 400. So the executor starts at 300 (then 1000, 5000) for free moves and 400 (then 1000, 5000) for carry routes. Hypothetical questions use 40 and 200; a free move not found there does not say no, it only puts the subset later. Together with reusing plans whose free move is open, this changed M4 from 1 to 5 solved of 6 on those two scenes. **Both scenes are among the 12**, so the table above is partly a tuning result.

**Where the time went.** Before the changes most time was spent in the source IK step inside the chains. It was replaced by the same arithmetic without the overhead; results are bit-identical (tested).

## Changed after seeing the development results

One correction round, one change: a guided search that has asked 100 cell questions without a proposal gives the unguided stream a turn. Reason: in scene 2 at 0.425 m M4 spent the whole budget on questions, so the "every fifth sequence" rule never applied. It produced three attempts there and still no solution. It changed no other pair.

## Contract changes

1. `Motion.plan` has `avoid` (grasp and branch pairs to skip). Failures carry `capped`. With `first=True` the plan returned is the first one with straight paths, which need not be the first in source grasp order.
2. An object that has moved less than 0.1 mm from its settled start is planned for at that start. This lets chains be reused between states; the object checks still use the actual poses.
3. The arm part of a chain (path, reach, structure, jumps) is computed with the source's object switch off and kept. The source object check is then made for every waypoint in the present world. Tested equal to one source `chain` call for the approach chains of the target.
4. `solve` replaces `env.ik` in the planning environment with the bit-identical version. Replay uses the source environment unchanged.
5. `solve` takes `record` (M1, M2 only; refused otherwise), `max_moves`, the two ranking switches, `ceiling_relaxed` and `polish`. Extra failure stages: `execute`, `contact`, `start`, `none`.
6. `first_solution_cpu_s` is the time when execution finished. The confirming replay is charged and logged separately (`confirmed_cpu_s`, about 1.5 s). A plan found before the deadline is confirmed even past it; the largest overrun was 2.2 s. **To decide by the lead:** which of the two times counts at a checkpoint.

## Open problems

- CPU noise, as above.
- M3 against M4 is a tie here. A larger sample may show a difference, but the expected effect is small.
- The first unguided sequence is always the direct plan, which the sweep has usually just ruled out. Cheap, but it wastes one of the few unguided turns.
- The predicted arm pose comes from the hypothetical grasp; the executor may choose another one.
- M4 keeps its first short failures behind it: scene 3 at 0.675 m is solved with three moves although one is enough.
- Memory grows with the caches; the processes were not measured beyond the free host memory (above 100 GB throughout).

## Compute

9,080 CPU s (2.5 of 3 CPU-hours), at most two processes, all launches in the ledger. Development test: 288 solves, 216 planned plus 72 for the second runs of M3 and M4. Host tests: 49 pass. Laptop: 373 pass or skip.
