# Height-effect verification: protocol `rimor-height-v1`

**Date:** 2026-12-22. **Lead:** Claude Opus 5.6, high effort. **Config:** [`configs/height_verification_v1.yaml`](../../configs/height_verification_v1.yaml).

**What was already known.** All P3 results, including A0 and A1 at 11 heights, were inspected before this protocol was written. Seed-0 baseline outcomes on the panel are therefore not new evidence. New evidence comes from new seeds, IK budgets, plans, policies, the geometry probes and the continuous replays. A0 is a replication on a previously studied benchmark, not an untouched test set.

**Scope.** u = 0 only. No lateral study, base optimisation, new planner, training or hardware. No push.

## 1. Fixed conditions

- The whole shelf frame (structure, objects, cells, goal, virtual ceiling and columns) moves by h along world z. The robot, q_ref, clear height, margins, objects and the 32 level grasps stay fixed. The nominal support is at 0.55 m.
- A *plan* is the ordered list of (object, destination cell). Grasp, IK branch and path may differ between trials of the same plan.
- Every plan is scored by the unchanged `vheight.p2.rimor_xy.evaluate`: X = relocations + connector to q_ref; Y = target from q_ref at the planned settled endpoint, run even when X fails. NOOP and direct plans have an empty X that passes trivially.
- Primary endpoint: VERIFIED_CONTACT_FREE (CF). VERIFIED is always reported beside it.
- Classes kept apart: INVALID_START, ABSTAIN, X_FAIL, Y_FAIL, finite candidate list exhausted, RRT cap reached, CPU-budget truncation, ADMIN_WALL, EXCEPTION, missing. No failure is called infeasible.

## 2. Evidence reuse

A stored row is reused only if root hash, plan, height, IK parameters, RRT seed, teacher and evaluator semantics all match, and a matched parity set (≥ 24 rows over both logs, all four lengths, extremes and nominal, both outcomes) reproduces **every non-timing field, witness IDs included**, under the new code. Reused rows carry their original cost and are flagged. Experiment D uses fresh runs only.

## 3. Panel

Within each tier × decision length, sort by SHA-256 of `rimor-height-v1|<root_id>` and take the first n in the config. No outcome filter. Tier estimates weight strata by the source tier's executed length frequencies. Any illustrative extra cases stay outside every rate.

## 4. Experiments

**A. Motion search.** Baseline plan, 7 heights, {default, ikB4} × IK seed {7, 11} at RRT seed 0, all cells filled for every panel root, regardless of outcome. At −12.5, 0 and +12.5 also RRT seeds 1, 2 at IK seed 7, both budgets.

**B. Geometry.** (i) The reference-cylinder map by cell × azimuth × level at the 11 heights: identities, overlap and depth distribution, reconciled with the P3 totals (404 / 607 / 404). (ii) 24 A1 roots × 5 heights × 4 probes, all 32 grasps with no early stop, both budgets. Every (grasp, IK branch) records its first failing stage. *IK did not converge* and *IK converged but the configuration hit structure* are recorded separately, with the geometry pair, because P3's "out of reach" reason merges them.
- Isolation keeps the original scene's virtual ceiling and drops the removed objects' columns.
- `ceiling_relaxed` removes only the planner-only slab. The real shelf ceiling and all physical checks stay. *(End-to-end part superseded by PA2.)*
- `finger_preshape_static` applies the commanded pre-shape in the static check. Both are labelled modified checks and never enter a primary rate.
- A planned endpoint is never counted as an executed transfer.

**C. Plan bank.** All REPAIR panel roots (96 A1, 48 A0). Up to six plans per root, frozen before any height-specific outcome of the bank is known.
- Legality is the pinned V3 grammar (`contracts.v3_grammar`: 1–3 distinct non-target objects, distinct destinations, none initially occupied, none the goal), plus an explicit occupancy and identity check after every step. The direct plan (no moves) is also legal.
- Destinations come first from the V3.4 sampler's recorded proposals for that object, in hash order, then from other legal cells in hash order. The proposals have no height input. `parking`, `labels`, `roles` and `verified_K` are **not** used, because they carry nominal-height teacher evidence.
- Slot 0 is the original. Slots 1–5, one each when available: destination-only (one move changed), another order, a different object at the same length, shorter or direct (a proper order-preserving subset), longer (one inserted move, ≤ 3). Unused slots are filled from the same one-edit neighbourhood in hash order. Choice within a category: smallest SHA-256 of `rimor-height-v1|bank|<root_id>|<canonical plan>`.
- The same bank runs at −12.5, 0, +12.5 with seed pairs (7,0), (11,1), (17,2), default budget. Ties: shorter plan, then plan hash.
- Crossover: plan A passes ≥ 2/3 at −12.5 and ≤ 1/3 at +12.5 while plan B does the reverse; strict version 3/3 vs 0/3. Per scene the pair with the largest total contrast is used (ties by hash). Up to 12 scenes by hash over both tiers are confirmed with ikB4 and fresh pairs (23,3), (29,4), at all three heights, both plans. *(Verdict rule superseded by PA16.)* *Survives* = A passes both trials low and neither high, B the reverse. *Directionally survives* = (A−B) low minus (A−B) high remains > 0.

**D. Equal compute.** REPAIR panel, three heights, five policies in one process each. Every policy starts with the original plan at (7, 0), default budget, source grasp order.
- R1: original plan, next seed pairs, default budget. R2: same with ikB4. R3: ikB4 plus a hash-seeded grasp order per attempt. R3 is the prespecified A1 comparator.
- S1: the remaining bank plans in slot order at (7, 0), then the whole bank (original included) at the next pair, default budget. S2: same with ikB4 after the first attempt.
- Stop at the first CF witness or at 4 × B process CPU seconds, where B is the median default REPAIR cost from non-evaluation roots, frozen before launch. The timer interrupts a running attempt; an attempt counts at 1×, 2× or 4× only if it finished inside that budget. Everything from environment construction on is charged, including failed and truncated attempts. Shared import cost is reported separately.
- On A0 the comparator is the strongest R schedule on A1 (CF at 4×, weighted, mean over heights; ties R3, R2, R1), fixed before A0 results are read.

**E. Continuity.** *(Control count: see PA11.)* Confirmed-sample crossover scenes and an equal number of matched stable controls (same tier and length, one plan passing 3/3 at all heights, by hash). X and connector are re-executed, then Y is planned and executed from the state actually reached: no rebuild, reset or teleport.

## 5. Order of work and blinding

1. Recount P3 (no simulation). 2. Code, tests, parity, timing pilot on tier B roots. 3. Independent review. 4. Freeze: B, manifests and hashes. 5. A1: A, C, D and B. 6. Commit the analysis code and the choice of R schedule *(the code is committed before A1 is read, PA13 and PA28)*. 7. A0: A, C, D. 8. Crossover confirmation, E. 9. Independent recount, report.

A0 jobs write to a separate directory and the runner logs no A0 outcome counts. Nobody reads new A0 outcomes before step 6 is committed.

## 6. Primary contrasts (A1, CF, stratum-weighted, paired scene bootstrap within strata, 5,000 resamples)

- **P1 residual gap:** rate(+12.5) − rate(−12.5) under ikB4, mean over IK seeds 7 and 11 at RRT seed 0. Reported with the same quantity under the default budget and their paired difference.
- **P2 value of height-specific choice:** over three folds, held-out-seed success of the plan chosen per height minus that of the single plan chosen over all heights, both chosen on the same two seeds.
- **P3 equal-CPU gain:** S1 − R3, success within 4 × B, mean over the three heights.

Report 95% intervals and, for these three, Bonferroni 98.33% intervals. All plans, heights and seeds of a scene are resampled together. Sensitivity: resample by layout cluster (`cell_key`), training-layout-clean subset, VERIFIED endpoint, 3-of-3 rule *(coverage and crossovers only, PA19)*. A missing cell is reported and bounded both ways, never dropped silently.

**Reading rules.** 5 percentage points is the smallest difference treated as practically relevant.

*(The first version of this table is in commit `a8f813f`. PA14–PA18 replaced it before any evaluation run.)*

| Verdict | Requires (A1 unless stated; intervals are 95%) |
|---|---|
| Search explains most of the gap | On one of two routes: default gap above 0, reduction above 0, less than half of the default gap left (point estimate), and a paired gain at −12.5 cm above 0. Route 1: ikB4, IK seeds 7 and 11. Route 2: ikB4 with `all_branches`, seeds (7, 0) |
| Search closes the gap | As above, and the remaining gap's interval lies below 5 pp |
| A better common plan suffices | Held-out gain of the best fixed plan over the original above 0, and P2-pooled interval below 5 pp *(third condition dropped by PA27)* |
| Plan ranking depends on height (signal) | P2-matched above 0, and at least one third (minimum three) of the confirmed crossovers reverse again, both tiers together |
| Height-aware selection is supported (benefit) | The signal verdict, P2-pooled above 0, and its point estimate at least 5 pp |
| Switching has algorithmic value | P3 above 0, S1 above the strongest R schedule, and the same direction on A0 against that schedule |
| Unresolved | Anything else; say which interval is too wide |

P3 can be positive without height mattering, since trying diverse plans may help at every height. P2 assumes earlier trials on the same scene and does not show generalisation to new scenes. Per-height choice sees 2 trials per plan and the fixed choice sees 6, which handicaps height-specific choice; the optimistic in-sample gap is shown beside it. If the low-height loss is mostly due to the planner-only ceiling or solver behaviour, the report says the effect depends on the simulator.

## 7. Pre-freeze amendments (2026-12-22, after HV-1's recount of the already inspected P3 logs, before any new outcome)

HV-1 found that the planner's `at_ready` flag was true in every witnessed first action and Y query. In that state an "out of reach" error on one IK branch ends the grasp and skips its other branches. `ikB4` keeps this rule, so a gap that survives `ikB4` could still be a search artefact. It also found that the planner-only slab names the rejection of most grasps lost between −5 and −7.5 cm.

- **PA1. Modified check `all_branches`.** Every kept IK branch of a grasp is tried after an "out of reach" error. Footprint errors (`ReachError`), which no branch can fix, still stop. Nothing else changes: same samples, checks, margins and grasp order. Added to Experiment B.
- **PA2. Experiment F, end-to-end modified checks (unconditional).** The baseline plan on every panel root (A1 and A0) at −12.5, 0, +12.5 with ikB4, seeds (7, 0), under `all_branches`, `ceiling_relaxed`, and both. Paired with the unmodified ikB4 (7, 0) row of Experiment A. The 24 B roots also get `ceiling_relaxed` and both at −7.5 and −5. This replaces the conditional end-to-end run in §4B. F rows are never pooled with A, C or D and never enter P1–P3.
- **PA3. Reading F.** `ceiling_relaxed` witnesses use a planner that breaks one of its own rules, though all physical checks remain. If relaxing the slab removes more than half of the ikB4 gap at ±12.5 cm (point estimate, 95% interval for the change above 0), the low-height loss is described as mainly a planner-rule effect. The same threshold for `all_branches` gives "mainly a search-truncation effect". "Search explains the gap" in §6 may rest on P1 or on F with `all_branches`; the report says which.
- **PA4. Reuse.** `code_sha256` covers the whole package, so it changes with any added file. Reuse compares the evaluator files (`ik`, `scene_adapter`, `frames`, `source`, `p2/{rimor_xy,teacher,contact,protocol}`) and the exact parity set, which must include positive heights and all four lengths.
- **PA5. Continuity.** `at_ready` was false after every executed connector, so a continuous target query follows a different branch rule from the reset-based Y. E records the flag, and adds a reset-based Y with `all_branches` as the like-for-like comparison.
- **PA6. Tiers.** 29 cell layouts occur in both A1 and A0. The A0 replication is also reported without scenes whose `cell_key` occurs in A1.

### Amendments PA7–PA13 (2026-12-22, after HV-2's harness report; still before any evaluation run)

Based on tier B timing and code facts only.

- **PA7. Reading P3.** B is 23.43 s, so 4 × B is 93.7 s. The median ikB4 trial takes 54 s, so R2, R3 and S2 fit only about two retries. S1 − R3 stays the primary contrast, but a positive value could just mean that cheap retries beat strong ones. "Switching has algorithmic value" therefore also requires S1 minus the strongest R schedule on A1 to be above 0 (95%). S1 − R1 (both default budget) and S2 − R2 (both ikB4) are always shown beside P3. Picking the strongest R on the same A1 data favours R, so this errs against switching.
- **PA8. Schedules.** R1, R2, S1 and S2 stop after the eighth seed pair, because a repeated pair gives an identical trial. R3 cycles the pairs with a new grasp order each time. R2 and R3 go from (7, 0) default to (11, 1) ikB4.
- **PA9. Bank rule.** Within a category, the smallest plan hash among proposal-based candidates is taken. Other legal cells are used only if there are none.
- **PA10. Reuse of the main sweep.** Three evaluator files changed after the main P3 sweep, when the IK hook was added, so PA4's file comparison cannot hold for it. Its rows are reused on the source diff (HV-1 §2) plus 60 of 60 exact parity rows, witness IDs included. Parity is rerun after the final merge. If any row then fails, the main-sweep rows are rerun instead of reused.
- **PA11. Experiment E.** Default budget, seeds (7, 0), three heights, both plans of each selected crossover scene and the stable plan of its control. A crossover without a matching control is listed, not replaced. A plan with a missing cell cannot qualify.
- **PA12. Order.** F runs with A, C and D in step 5 (A1) and step 7 (A0, blind). All arms are interleaved in hash order in one 12-worker run, so the five policies of a query see similar machine load. Nothing else heavy runs on the host meanwhile.
- **PA13. Analysis lock.** The analysis code is written and tested on tier B pilot rows and synthetic tables, and committed before A1 is analysed. Later changes are listed with reasons.

### Amendments PA14–PA19 (2026-12-22, after HV-4's simulations of the reading rules; still before any evaluation run)

HV-4 ran the rules on synthetic studies with assumed success probabilities (`docs/reports/HV4_analysis.md` §4). Several rules gave nearly the same verdict whatever the truth was. No evaluation outcome was involved.

- **PA14. P2.** The per-height choice sees two trials per plan and the fixed choice sees six, so P2 averages −5.6 pp when height does not matter. "A common plan suffices" would pass almost always. P2 as first defined stays the reported primary contrast. The verdicts use two companions, both computed from the same training seeds. *P2-pooled* breaks per-height ties by the plan's training total over all heights, then shorter plan, then hash. *P2-matched* compares the plan chosen at the test height with plans chosen from two trials at another height. P2-matched tests whether an interaction exists; its size is not a gain a user would get.
- **PA15. Signal and benefit are separate verdicts**, as in the table above.
- **PA16. Confirmation.** Survival as first defined needs 8 of 8 trials, which a crossover with 90% reliable trials meets only 43% of the time. A crossover *reverses again* if plan A succeeds more often at −12.5 than at +12.5 cm and plan B more often at +12.5 than at −12.5, over the two confirmation seeds. With all success probabilities at one half this happens by chance in about 10% of scenes. The strict and directional counts and the permutation null are still reported. With fewer than three confirmed scenes the condition fails. Raw crossover counts are never quoted without the null, because noise alone gives about 25 to 29 in the simulation.
- **PA17. Search verdict.** With 120 scenes P1's interval is about ±7.5 pp, so "below 5 pp" is nearly unreachable. The relative rule in the table replaces it. This also fixes the one reading of PA3 for `all_branches`: ikB4 with `all_branches` against the default budget at the same seeds. The effect of `all_branches` beyond ikB4 is reported separately. For `ceiling_relaxed`, PA3 stands (against ikB4) and also needs a paired gain at −12.5 cm above 0, because a gap can shrink by the higher shelf getting worse.
- **PA18. Error control.** Verdicts use 95% intervals and several can hold together. Each verdict that rests on P1, P2 or P3 also states whether it holds at 98.33%. The A0 condition is called "same direction", never "replicated".
- **PA19. Smaller points.** Crossover selection takes rows by job identity, whichever arm logged them, and a plan with an UNKNOWN cell cannot qualify. The clean subset uses the cell-layout flag, because no panel scene shares a full layout with training. The 3-of-3 rule applies to coverage and crossovers only. PA6 excludes A0 scenes whose layout occurs anywhere in the A1 tier. Failure classes that need planner caps use new rows only, because reused rows did not record caps.

### Amendment PA20 (2026-12-22, wording rules after HV-4's operating table; no rule changed)

- P2-matched above 0 with too few reversals is reported as "interaction detected, not confirmed by the retest", not as evidence that height is irrelevant.
- "Search closes the gap" passes in at most 40% of simulated studies even when it is true. Its absence is never reported as evidence that a gap remains.
- The slab sentence reads "of the gap that remains under ikB4". It can hold together with "search explains most", because the baselines differ.
- "Explains most" is quoted with the interval of the share left.
- The switching verdict always says that it does not show that height matters.
- An empty confirmation manifest fails the signal condition; a missing one leaves it pending. "P2-matched not above 0" always uses the 95% interval.

### Amendments PA21–PA24 (2026-12-22, after HV-3's reference map and training-scene smoke; still before any evaluation run)

The map uses one cylinder on an empty shelf and no evaluation root. It loses 224 of 607 nominal grasps at −12.5 cm, and 214 of them return without the planner-only slab. At +12.5 cm none of the 209 lost grasps return: the arm meets the shelf floor and the cabinet base.

- **PA21. `all_branches` in B** is a second verdict on each traced probe, not a separate job, because every kept branch is already traced.
- **PA22. The slab's status.** The slab is a deliberate rule of the benchmark planner: over the shelf, no part of the arm may be higher than the tallest object plus 0.10 m. It is not a shelf surface and not a bug. Results with it are correct for the benchmark. Results without it describe a different planner under the same physical checks, and say nothing about whether the rule is a good one.
- **PA23. Two directions.** Low and high shelves lose grasps for different reasons, so every height result is also given as −12.5 against 0 and +12.5 against 0. Relaxed heights are compared with relaxed nominal.
- **PA24. ikB4 is not a superset of the default in outcome.** A larger budget can change the nearest branch and end a grasp earlier. Losses under ikB4 are therefore read together with `all_branches`.

### Amendments PA25–PA30 (2026-12-22, after the independent review HV-5; still before any evaluation run)

- **PA25. No stored row enters the analysis.** P3 ran ikB4 only on failed rows and IK seed 11 only on verified rows. Their outcomes are valid, but they carry no per-query cost or cap record, and the remaining new rows would be an outcome-selected set. All A and C cells are therefore run fresh. The 2,227 matching P3 rows become an exact comparison instead. This replaces PA10 and the reuse part of §2.
- **PA26. Per-query time.** Every planner query records its CPU and wall time, so cost can be compared at the same action.
- **PA27. P2-matched is not a test of plan ranking.** HV-5 showed that it is above 0 in 21–100% of simulated studies with a strong height effect or varied scenes and no change of ranking. It is now read as "trials at the same height carry extra information". It is dropped from "a better common plan suffices" and stays a necessary condition of the signal verdict. The confirmed reversals are the test of a ranking change.
- **PA28. A1 also runs blind.** The runner shows no A1 outcome, and nobody reads A1 rows until the final analysis code is committed.
- **PA29. Experiment B.** Replays and planner checks cover 10% of (scene, probe) pairs at all five heights. Every later relocation of the 24 plans is also probed from the state after the planned earlier moves, with and without the slab. These `reconstructed_relocation` probes are counterfactual and are reported apart.
- **PA30. Reruns, provenance, independence.** A rerun may replace only an UNKNOWN row, and the replaced row is kept and listed. Rows whose code, config, evaluator or teacher hash differs from the frozen one are flagged. Trials are deterministic and D repeats some C cells, so P2, crossovers and P3 share outcomes. IK seeds often give identical solutions, so two of three seeds is weak replication. Crossovers are also reported per tier. `jobs confirm` needs the analysis lock.

## 8. Freeze (2026-12-22)

Experiments, manifests, panel, bank and base CPU are frozen by [`configs/height_verification_v1.freeze.json`](../../configs/height_verification_v1.freeze.json), launch code `55e6b34`. All 88 parity rows were exact on that code. The analysis code is still open for the HV-5 fixes; it is locked before anybody reads an A1 outcome (PA28). Later changes are listed below as deviations.

## 9. Clarifications after the freeze (2026-12-22, from the blind recount HV-6; A1 running, no outcome read)

- **PA31. Readings fixed.**
  - A policy row with a crashed attempt and no timely witness stays unknown and is bounded both ways. It is not rerun. If more than 1% of policy rows are affected, that is reported as a deviation.
  - A verdict condition must hold under every filling of the unknown cells.
  - "Holds at 98.33%" applies that level to every interval condition of the verdict. The slab rule uses 95% only and needs a positive ikB4 gap.
  - "Same direction" on A0 means a point estimate above 0. No interval is required.
  - The cluster bootstrap draws layout clusters within the length stratum that most of their scenes belong to.
  - The crossover null shuffles height labels within scene, plan and seed pair. It assumes that height has no effect at all, so it is descriptive only.
  - A condition whose limit lies within 0.5 pp of its threshold is called borderline in the report.
- **PA32. Analysis code.** Bugs found by HV-6 were fixed before the lock: held-out rates with unknown cells, the upper limit of a gap share, and a check that the analysis is committed before A1 is opened. The A1 analysis runs only from that commit.
- **PA33. A0 may start before the lock.** §5 lists the A0 run after the analysis commit and the choice of R schedule. The A0 job lists are frozen and the run is blind, so nothing in it depends on that choice. A0 therefore starts as soon as A1 has finished. Reading A0 outcomes still needs the lock, which names the R schedule chosen on A1.
