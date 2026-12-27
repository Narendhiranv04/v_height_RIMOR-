# Protocol `p1b-margin-v1`: plans that still work if the shelf is not quite where it was assumed

**Project 1B.** Frozen on 2026-12-27, after `p1b-table-v1` had failed its rule. Lead: Claude Opus 5.6. All scenes are opened, so the results are exploratory. They can end an idea.

Developed on pairs after the first 60 of the hash order below (seven of them were looked at). No pair used here has been run for this question.

## Two questions that must not be mixed

| | Trajectory level | Sequence level |
|---|---|---|
| Error in the height | millimetres | centimetres |
| What stays the same | every joint angle | objects, cells, order. Motions are chosen again |
| Practical case | the height was measured wrongly, nobody notices | one decision for a range of heights, or for a height that is only known roughly |
| Without this idea | the trajectory runs and may touch the shelf | plan again at the new height |

Neither is a certificate for an interval. Heights between the tested ones are untested.

## A. Trajectory level

- **Pairs.** The first 60 of the crowded scenes of `rimor-hp-v4` that M7S solved with at least one relocation, one height per scene between 0.20 and 0.63 m, in hash order. The plan is the recorded one.
- **Ordinary.** Its joint trajectory is run in simulation with the shelf, and everything on it, higher or lower by 2, 4, 6, 8 and 12 mm. It *works* if every grasp holds, every object reaches its cell and the arm touches nothing it should not touch.
- **Checked.** The same trajectory is run at −10 and +10 mm. If something fails, the grasp and arm branch of the first failing step are excluded, and the rest is planned again, with the same sequence. At most 12 rounds and 90 CPU s. A pair without a tolerant plan keeps the ordinary one.
- **Rule.** *Go on* if (a) at least 20% of the ordinary plans fail at some error of at most 8 mm, and (b) with the check at most half as many pairs fail there. Otherwise *drop*.

## B. Sequence level

- **Pairs.** The first 40 of the same order.
- **Candidates.** Up to five sets of the smallest size with a sequence, two choices of cells for each, and the same for one more relocation. The first is what the planner takes.
- **Margin.** Largest of 0, 2, 4 cm up to which the sampled motions allow the sequence both above and below.
- **Choices.** *first*; *wide*, the largest margin among sequences with as many relocations; *wider*, with up to one relocation more.
- **Test.** The executor tries each chosen sequence at −3, −1, +1 and +3 cm, heights that the margin has not seen, 25 CPU s each. Where the choice is the first plan anyway, the difference is 0 and nothing is run.
- **Rule**, for *wide* and *wider* apart. *Go on* if the share of heights that work is at least 10 points higher than for *first*, with a 95% interval above 0. Otherwise *drop*.

## C. Why do crowded pairs fail? (after the fact, descriptive)

`p1b-table-v1` showed that 79% of the kept sets end with "no order can begin". For its 104 pairs: which objects can leave one after another, if they may be taken *out of the shelf*, and how many have to leave before some sampled carry of the target is free? Slow postures and two more rounds of IK starts are included. If more than five are needed, the limit of the task is the reason. If no set is enough, the sampled motions are. If at most five are enough, the failure lies in where to put things. Statements about samples, not proofs.

**Added on 2026-12-27, after 88 of the 104 pairs of C were read and before any run of this part.** Of the failed pairs, about two thirds need at most five objects gone. For the first 14 of these in hash order, M7X runs with four times the budget (374.9 CPU s, seed 1, a continuation of the run X of `p1b-table-v1`). If most of them are solved, more search helps and an order of the choices has something to win. If hardly any is, neither does. Descriptive, cap 1.6 CPU h.

## Limits

Cap: 3.5 CPU h for A, B and C.
