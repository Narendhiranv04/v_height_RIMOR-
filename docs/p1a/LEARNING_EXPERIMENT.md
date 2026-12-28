# The next learning experiment of Project 1A: design, and the condition for starting it

**Status: closed on 2026-12-28.** The oracle of section 2 was run: +1.9 points and 0.85 of the time, where 10 points or 0.80 were asked ([report](../reports/p1a_oracle_v1_report.md)). The training is not started. The text below is the design as it was. 2026-12-27. Evidence: [first study](../reports/rimor_height_v1_report.md) and [`p1a-cheap-v1`](../reports/p1a_cheap_v1_report.md). RIMOR's internals are left out here.

**Recommendation: do not start the training of 30 to 40 CPU-hours that was proposed before.** It would train an order of RIMOR's choices, and that is not where most of the time is lost. The reasons follow, then the experiment that could still be decisive, and the cheap test that has to come first.

## 1. What the evidence says about four directions

| | Direction | For it | Against it | Verdict |
|---|---|---|---|---|
| **A** | Retrain RIMOR's object and destination proposals on crowded scenes | its proposals are usable in 18 of 120 crowded pairs | destinations are the first obstacle in 1 of 120 (10 if five objects could move). In 69 more than the three objects that RIMOR relocates stand in every straight carry, although for 14 of these a plan with three is known. In 32 the objects cannot be carried | **not now.** For most crowded pairs it would first have to relocate up to five objects, which is a larger change |
| **B** | Condition the proposals on blocking sets | it repairs the choice of objects, which is RIMOR's weak side on crowded scenes | geometry computes the sets anyway. What remains is where to put things, and that is rarely the first obstacle | **no** as a goal, useful as an *input* of C |
| **C** | Learn to order geometrically valid alternatives by whether they can be executed and at what cost | it asks the question that geometry does not answer | the ceiling is 4% of M7X's time on crowded and 11% on ordinary scenes, unless it solves *new* pairs | **the only candidate, under the condition of section 2** |
| **D** | Geometry alone | same or better in every comparison so far | 18 of 120 crowded pairs stay without a plan | **the standard to beat** |

RIMOR's own scores, put into role C at equal plan length, changed most plans and saved nothing (time ratio 1.00 [0.89, 1.12]).

## 2. Condition for starting

A learned order can win only where (i) a plan exists that M7X's candidate domain contains, (ii) M7X does not reach it in its budget, and (iii) the time goes into choices that an order can change.

**Test before any training: the oracle.** Collect crowded pairs that M7X fails in 94 s and solves in a much longer run. Take the choices of the plan found: its set of objects, then also its order, then also its cells. Give M7X each of these for free and measure the time. This is what a perfect network could do.

- *Start the training* only if the oracle over sets, orders and cells solves at least **10 points** more crowded pairs than M7X within 94 s, or needs at most 0.80 of its time. A trained order reaches a fraction of it, and the success criterion below asks for half.
- *Otherwise stop* the learning of choices for this problem.

**What is known already: open on time, out of reach on solved pairs.**

- *Solved pairs.* M7X fails on 15% of the crowded pairs. Project 1B (commit `0aa2912`) gave it four times the budget on 14 failed pairs that need at most five objects to leave. Twelve stayed unsolved. Two are solved at about 105 s. If 2 of 14 failures can be won, that is about 2 points, and with the upper end of the interval (40%) about 6. The 10 points are out of reach, unless plans exist that even long runs do not find. For those there would be no labels either.
- *Time.* If choosing cost nothing, the mean would fall to 0.84 of today's (20.7 of 24.6 s). With 2 to 3 more pairs won, to **0.77 to 0.80. That is right at the limit of 0.80**, so the test can go either way. The estimate flatters the oracle: it counts everything between two tries as choosing, setup included.
- *What to choose.* The oracle was tried on the two late pairs. Told only **which set of objects** to move, M7X needs 31 s in both instead of 104 and 105 s. The order on top of it saves 5 and 0 s, the cells 3 and 22 s. Two pairs, picked because they are solvable, are an indication and no more. They say that a learned choice should begin with the set.

**Recommendation.** The oracle test stays the first step, about 6 to 10 CPU-hours. The training is not warranted before it. Even a perfect choice gives at most about 20% of the time here, the success criterion in section 3 asks a trained one for half of that, and training and test cost 80 to 105 CPU-hours. The case for learning becomes stronger if the search gets a *larger* set of choices, for example moving an object twice, where no cheap order is known.

## 3. The experiment, if the condition holds

**Question.** Does a learned order of geometrically valid choices solve crowded pairs that the same search does not solve with the best cheap geometric order?

### Model

- *One output, no new system.* Given the shelf, the objects already moved and the next choice: will the rest succeed, and at what cost? RIMOR's estimate of executability is the starting point. Its estimate "is the target free then" is not needed, geometry answers it.
- *Inputs added:* for each object and cell, what the geometry of the given height already computes: how many picks are left, what blocks each of them, how many ways of the target stay open. Height itself enters only through these.
- *Up to five relocations* instead of three.
- *First version: sets only.* The oracle runs of section 2 point there. Orders and cells follow only if sets help.
- *Use:* only to order the choices of M7X: sets of equal size, orders, cells. It never removes one, so the domain stays the same.

### Labels: not the first plan of M7X

Imitating the first plan teaches M7X's own order, which is the baseline. Instead:

| Label | From | Why |
|---|---|---|
| success or failure of each partial sequence | all candidates and branches of long runs, not only the winner | failed branches are what the search has to avoid |
| **several** plans per pair, equally valid | runs with 4 to 6 random orders | one plan is one of many. Others must not count as wrong |
| CPU seconds spent below a branch | the meter of Project 1B | the aim is time, not agreement |
| *censored*: the budget ended | kept as "not solved within t", a survival loss | a timeout is no failure, and dropping it would remove the hard cases |

The loss compares pairs of choices *within one state of one scene*: the one with the smaller expected remaining time should come first. Between scenes nothing is compared.

### Data and splits

- New crowded scenes, own salt `p1a-learn-v1`: 1,200 for training, 200 for early stopping, 60 for development. One height each, uniform between 0.15 and 0.68 m. For the test 220 more scenes with two heights each. The split is by scene, and no scene of earlier studies is used.
- Test scenes stay closed until model, thresholds and protocol are frozen.

### Methods compared

Same candidate domain, geometry, executor, budget and core type for all, back to back:

1. M7X
2. **M7X with the learned order**
3. the same with the learned scores **shuffled** within each state: does the information matter, or any change of order?
4. trained the same way **without height and geometric inputs**
5. the **strongest cheap geometric order**: chosen on development scenes among a few rules, for example most picks left, fewest blockers of the next pick, shortest carry
6. RIMOR extended (R4) and RIMOR as frozen, for reference on scenes they can handle

*Ablations on development scenes:* learned order for sets only, orders only, cells only; first plan as label instead of all branches; censored runs dropped.

### Statistics and criterion

- Three training seeds. All three run on the test. The mean over seeds is tested, and each seed is reported.
- **Primary:** share of crowded pairs solved within 93.7 s, learned order − method 5, bootstrap over scenes, 97.5% interval. *Second primary:* ratio of capped time, 97.5%.
- **Practical success, fixed now:** at least 5 points more pairs solved with an interval above 0, *or* a time ratio of at most 0.90 with an interval below 1, **and** better than the shuffled order in the same measure. Anything less is reported as "not worth a trained system".
- *Size:* the first comparison of two searches in this project had a 97.5% interval of ±13% for a time ratio with 166 scenes. Two orders of one search differ less. The width is to be measured with methods 1 and 5 on development scenes before the freeze. If it is above ±8%, the test needs more scenes.

### Cost (estimates from measured times)

| | CPU h | GPU h |
|---|---|---|
| Oracle test of section 2 | 6 to 10 | – |
| Labels: 1,400 scenes, 4 orders, on average 25 to 40 s each | 40 to 60 | – |
| Development | 5 | – |
| Training, 3 seeds, 2 variants | 1 | 2 to 4 |
| Test: 440 pairs, 5 methods with 3 seeds where learned, about 25 s each | 25 to 30 | – |
| **Total** | **about 80 to 105** | **2 to 4** |

This is more than the 30 to 40 hours named before. That number did not contain several plans per pair, long runs for censored cases, or three seeds in the test.

### The strongest reason why it could fail

**Most pairs that M7X fails are not failures of order.** Its guided search mostly ends there because it finds no complete order of moves among the motions it knows, for nearly all of its sets. Then every order of these choices is equally useless, and only other motions, more relocations, or moves of an object that has moved before could help. The second reason: where M7X does succeed, its time goes into computing, executing and replaying the plan, not into choosing.

## 4. If the condition fails

Then the honest contribution of 1A is the answer to *where a changed workspace has to enter a learned rearrangement system*: through geometry at the points where it asks "is the target free" and "can this move be made", and not through the inputs of its networks. Learning keeps a possible role where the geometry is **not** exact: noisy poses, unknown shapes, hidden objects. That is a different study with other baselines, and it is not opened here.

## 5. Related work that changes the design

- [Sung, Wang and Stone](https://www.cs.utexas.edu/~pstone/Papers/bib2html-links/CoRL2022-Sung.pdf) (CoRL 2022) learn which earlier action is to blame for a failed plan and jump back to it. M7X does this with geometry. A comparison of the learned with the geometric blame belongs into the ablations if section 3 is ever run.
- [Khodeir and others](https://arxiv.org/abs/2210.14055) (ICRA 2023) change the order of a search with learned policies and with feedback from motion sampling. It is the closest idea to C.
- Only the abstracts and the introduction of the first were read. Neither was run here.
