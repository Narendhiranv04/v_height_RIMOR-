# P3-K1: teacher IK-seed parameterization and falsification

Task P3-K1 (SOL_EXPERIMENTS), run by `claude-opus-5-5` at medium reasoning. Roots are named by stratum label (K0-a … NONE-b), poses as (lateral u, shelf height h) in cm. No root IDs, hosts or absolute paths appear here.

## 0. Pre-declared analysis (committed before any non-default IK seed was run)

**Question.** P2's (c) pose effects were shown to be stable under RRT seeds 0–7 and a 4× RRT budget, but every run used the teacher's fixed grasp-IK sampler. Do the failing sides of the P2 (c) instances become VERIFIED when only the IK sampler's seed (or its budget) changes?

**Units.**
- The 439 all-seed-stable (c) instances of P2-A1 (candidate VERIFIED at the good pose under RRT seeds 0–2, UNKNOWN at the bad pose under all three) reduce to **179 unique failing cells** (root, bad pose, candidate) and **171 unique control cells** (root, good pose, candidate). The selection script reproduces P2-A1's 439 instances, 113 (c) pairs and 9 (c) roots exactly, and every selected cell's recorded outcome is checked to be the stable one.
- The 77 non-VERIFIED rows of the 270 P2 RIMOR X/Y rows (51 FAIL_X, 26 FAIL_Y).

**Runs.** Each cell is executed as the full T5 candidate sequence (all relocations, then the target), fresh environment, RRT seed 0, all other settings pinned (margins, RRT budget 5000, grasp set, pool caps unchanged). Configurations:

| Name | IK seed | Random IK seeds | Solutions kept | Branches tried | Role |
|---|---:|---:|---:|---:|---|
| ik7 | 7 | 12 | 4 | 4 | pinned source; reproduction check |
| ik11, ik23, ik101, ik1009 | 11, 23, 101, 1009 | 12 | 4 | 4 | alternative seeds (primary) |
| ikB4 | 7 | 63 | 16 | 16 | 4× IK budget: 4× the 17 seeds (a superset of the default seed list), 4× solutions, 4× branches; supplementary, run last |

RIMOR failing rows are re-evaluated with the unchanged X/Y protocol under ik11 and ik23 at their recorded RRT seed.

**Statistics** (complete cases only; UNKNOWN, ADMIN_WALL and ERROR are never infeasible; Wilson 95% intervals):
1. Reproduction: ik7 rows vs recorded P2 seed-0 rows (outcome, failed step, witness IDs).
2. **Primary F_any**: fraction of the 179 failing cells VERIFIED under at least one of the 4 alternative seeds.
3. Per seed: fail→VERIFIED rate on failing cells; VERIFIED→not-VERIFIED rate on control cells; the same for "any of 4", "all of 4" and ikB4.
4. Step level: the step that failed in P2 now passes under some alternative seed.
5. Breakdowns of F_any: by failing-pose h and u, by candidate K (relocations), by root stratum; instance level by (c) pair type (lateral / height / diagonal). Descriptive only, no significance test.
6. Gate (c) recomputed with `gate_statistics`, replacing only the tested cells' T5 outcomes (all three RRT-seed rows set to the single RRT-seed-0 result, justified by P2-A1's 0/60 RRT flips): one variant per alternative seed ("seed s replaces 7"), ikB4, and the union variant (V' = V ∪ failing cells verified under any seed). Untested cells (UNKNOWN at both poses, or VERIFIED at both) keep their P2 values; this is stated as a limitation, not corrected.
7. Union curve: failing cells VERIFIED as IK seeds are added (fixed order 7, 11, 23, 101, 1009, and averaged over the 24 orders of the alternatives).
8. RIMOR: failing rows flipped to SUCCESS under ik11, ik23, either; split by recorded status and whether the teacher verified anything at that pose.
9. Cost: wall time per configuration and side.

**Decision rule (fixed now).**
- F_any ≤ 10% and every single-seed and union gate variant keeps (c) in ≥ 3 roots: the IK-seed artifact is negligible; H1 survives within the teacher's grasp set.
- 10% < F_any < 50%: material IK-sampler sensitivity. H1 survives only in the gate variants that keep ≥ 3 (c) roots; the sweep must use a union-over-IK-seeds success criterion.
- F_any ≥ 50%: most P2 failing-side evidence is an IK-sampler artifact; recommend REFORMULATE or STOP to the lead.
- The P2 gate (c) conclusion changes iff any variant in statistic 6 has fewer than 3 (c) roots.
- If the control flip rate's interval overlaps the failing flip rate's, single-seed teacher outcomes are seed-noisy on both sides; this is reported as such.
- Sweep protocol: the smallest number of IK seeds N (in the fixed order) after which the averaged union curve gains < 2% of failing cells per added seed; if no such N ≤ 5, recommend union-of-5 and flag that saturation is unresolved. The ikB4 result and cost decide whether a larger budget is preferable to more seeds.

_Results sections follow after the run._
