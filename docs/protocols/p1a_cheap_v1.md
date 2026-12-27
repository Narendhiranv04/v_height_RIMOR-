# Protocol `p1a-cheap-v1`: two repairs of the extended RIMOR, and where learning has a chance

**Project 1A.** Frozen on 2026-12-27 before any run on the pairs below, except four opened pairs of `rimor-hp-v3` for a smoke test. Lead: Claude Opus 5.6. Shared code: commit `52febf9`. It takes over the methods, executor, margins, clock and budget (93.72 CPU s) of [`rimor-hr-v1`](rimor_height_v1.md). Networks and the code of the learned part are private.

**All scenes are opened.** Outcomes of R0 to R4 and M7X on them are known and led to both questions. The results are exploratory. They can end an idea. They cannot confirm one. The two experiments are separate: other methods, other pairs, other decisions.

## Experiment A: fewest relocations first

**Question.** R4 moved 0.35 objects more than M7X on ordinary scenes. Does the excess go away if RIMOR's own proposals are ordered by number of relocations first and by its score second?

| | |
|---|---|
| R4f | R4 with that order. The change under test |
| R4 | as in the study |
| M7X | geometry alone |
| R4k | *exploratory:* M7X finds its first plan, but does not try it. RIMOR's proposals with no more relocations than this plan go first |

- **Pairs.** R4f can differ from R4 only where R4 tried a proposal of RIMOR that moves something: 92 of 204 ordinary pairs (`wide`), 16 of 120 crowded ones (`hard`). These are run again with all four methods back to back, seed 0. 10 and 4 other pairs are run to check that nothing changes there. For the remaining pairs R4f = R4, with the recorded rows.
- **Decision** (written in the project document before this protocol): *drop* the order if R4f still moves more than 0.1 objects more than M7X, mean over the pairs of `wide` that both solve.
- **Also reported:** solved, first plan works, capped CPU time, robot motion, with 95% intervals over scenes; the same for `hard`; R4k.

## Experiment B: the decision "nothing has to move"

**Question.** Networks retrained at many heights were not better in planning with a height input than without (−2.0 points). But both learned to say "nothing has to move" twice as often when the target was blocked. Did the threshold of this decision hide a use of the height?

- **Method.** RIMOR first decides whether anything has to move, with one threshold. For each pair both sides of the decision are run once: the plan without relocation (`noop`), and the best plan with relocations of R0, R0b and R0h (`R0x`, `R0bx`, `R0hx`). The first plan at *any* threshold follows from these runs. R0b and R0h are run with all three training seeds, not only with the one used in the first study.
- **Threshold.** One per network and training seed: the one with the most working first plans on the development pairs. On a tie, the middle of the best range that is nearest to the old value.
- **Development pairs:** the first 150 of `rimor-hp-v3`, track `main` (opened earlier). **Evaluation pairs:** all 204 of `wide`. The scenes differ. The thresholds see no evaluation pair.
- **Decision.** Share of first plans that work, R0h − R0b, both with their new thresholds, mean of three training seeds, 95% interval over scenes. *A use of the height is supported* if the interval lies above 0. If it includes 0, the height input is *dropped* for this recipe. That does not show that no network could use the height.
- **Also reported:** R0 with a new threshold; each network with a perfect decision (the better of its two sides), which limits what any threshold can give; the same split by layout source and by height.

## Diagnosis: is there an opportunity for learning? (descriptive)

1. *Crowded scenes.* RIMOR's own proposals were usable in 15% of 120 pairs. For every pair, geometry alone answers which condition fails first: (a) every motion of the target needs more relocations than RIMOR proposes; (b) RIMOR's destinations keep no motion of the target open, though other free cells do; (c) no assignment of cells does; (d) such an assignment exists, but the objects cannot be carried.
2. *Height or layout?* The same questions for ordinary and crowded scenes, each at its own height and at RIMOR's training height.
3. *Ranking.* Where do the destinations of working plans stand in RIMOR's order of the free cells? How often does this order put a useful cell before a useless one? 50% is chance.
4. *Value of a perfect order.* Time of M7X without its failed candidates and without the choice of objects and cells, on ordinary and crowded scenes.
5. *Alternatives.* How often did a later proposal of the same method work after the first one failed?

## Limits

Cap: 4.0 CPU h for everything here, three workers together with Project 1B. No new training. A pair without a plan stays UNKNOWN.
