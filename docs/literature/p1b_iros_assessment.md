# Is this enough for IROS?

2027-01-02, by the lead. An opinion with reasons, not a result.

**Short answer: not yet.** The result is clean and the question is good. But it is one arm, one shelf and one simulator, the direction of the effect is known in principle, and the practical advice ("use the exact height, it is free") is what everybody does. With the robot and a second geometry it is a solid *empirical* paper. As a methods paper it would fail.

## What can be claimed

| Claim | Support | Prior work |
|---|---|---|
| In this task, a search that knows the shelf height to 3.3 cm on average chooses clearly worse rearrangements, although every plan is checked in the exact geometry | planned test, 256 new layouts, 32 : 5; 24 of 32 repeat with another seed | [Ren et al.](https://arxiv.org/abs/2208.02312) ask this for object shapes when pushing |
| Checking and refusing plans at the end does not repair it within the time | loss flat from 20 to 94 s | lazy planners rely on late checks when the coarse model is *optimistic* |
| A wrong height fails in two ways: longer plans that nobody notices, or many refusals and no plan | 38 matched scenes with the sign swapped, 64 shelves rounded both ways | the principle is old (optimistic and pessimistic descriptions). Sizes are new |
| Error in centimetres and blocking sets are both poor predictors of harm | 2.5 cm can lose a plan, 8 cm often does nothing; 20 of 32 losses with a common smallest set | not found |

## What is open

- How exact is exact enough. Nine levels are neither shown to be enough nor to lose.
- Whether it holds for another arm, another shelf, other dimensions than the height (stand-off, roof, width).
- Whether too careful costs more than too bold *beyond* what the search has built in. Here nothing of that kind is seen.
- Anything about a real robot.

## What may not be claimed

An 8 cm or 2 cm tolerance. A new principle of asymmetry. That nine levels are equivalent. That the planner is new or the best. That a failed search shows an infeasible scene.

## Closest comparison

**[Wang, Miao and Bekris](https://arxiv.org/abs/2110.02814)** plan in the same kind of confined shelf. There *every* object has an assigned goal, and the question is the order. Here only the target has one, the others may go anywhere, and the question is *which* objects move and where to. Their roadmap labels belong to one placement of shelf and arm, so a wrong height would also enter there. Nobody has measured it. We did not run their planner, and nothing here says which one is faster. [Longer comparison](p1b_contributions.md).

## What the paper should be about

**Title idea:** *How exact must the workspace model be? Geometry errors and rearrangement decisions in confined shelves.* The centre is the measurement, not the planner: same planner, same exact executor, only the picture in the search changes. Figure 1 is the same shelf rounded up and rounded down: one gives detours, the other gives refusals. The planner gets half a page.

**Strongest objection of a reviewer:** "You damaged the input of your own planner and it got worse. The exact height is free, so who would round it?" The answer has to be that real models *are* inexact (calibration, perception, shelf catalogues), that the checker then finds only one of the two kinds of error, and that centimetres do not predict which scene suffers. **For that answer the executor's geometry must be real, not simulated.** This is why the robot comes before another simulation.
