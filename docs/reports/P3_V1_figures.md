# P3-V1: sweep figures F1–F10

**Task:** P3-V1 (SOL_EXPERIMENTS, visualization). **Executor:** `claude-opus-5-5`, medium reasoning, no sub-agents. **Date:** 2026-12-20.

**Scope.** Figures for the P3 placement sweep of RIMOR V3.4's original decisions: 91,623 rows, runs.jsonl sha256 `c5f338c4d3599b0f…`, sweep code `f1b203c9`. Placements are h ∈ {−12.5 … +12.5} cm (step 2.5) at u = 0 and u over the same set at h = 0.

- Every figure is regenerated from the run records.
- Every number in a figure is also written to a CSV beside it.
- No root IDs, hosts or absolute paths appear here. Scene hashes of the F10 examples are only in the local `F10_selection.json`.

## Code and command

| File | Role |
|---|---|
| `src/vheight/p3/fig_data.py` | Streams runs.jsonl into compact rows. Holds the statistics (rates, Wilson, paired flips, seed agreement), the F10 selection rule and the cross-check against P3-E2's tables. No matplotlib, no MuJoCo. |
| `src/vheight/p3/figures.py` | F1–F9 and F9b, the offline `index.html`, `provenance.json` and the CLI. matplotlib only. Reuses the P2 header/save helpers. |
| `src/vheight/p3/fig_frames.py` | F10 stored-witness frames. MuJoCo EGL, imported lazily. Reuses the P2-V1b `witness_frames` replay and renderer. |
| `tests/test_p3_figures.py` | 8 tests on clearly synthetic, test-only rows in temp dirs: fail classes, denominators, Wilson, flips, seed agreement, selection determinism, extract round-trip, and a full render with relative-only index links and exactly 21 F3 cells. |

All of it ran on the compute host under `nice 10`, one process, with the host's existing venv (matplotlib 3.10.9, MuJoCo 3.16). Nothing was installed. The laptop ran no rendering after its k10temp reached 88 °C during one early 8-second sample render.

```sh
python -m vheight.p3.figures extract --runs <sweep>/runs.jsonl --data <data>
python -m vheight.p3.figures plot --data <data> --scenes scenes.jsonl --out <out> --code-commit <sha> \
    --e2-tables <p3e2>/tables [--ik-table <p3e2>/tables/ik_pass.csv] \
    --frames --runs <sweep>/runs.jsonl --roots <roots> --store <sweep>/witnesses
```

**Final render:**
- code commit `83e7240`;
- 16 index entries (F1, F2, F3, F3b, F3c, F4a, F4b, F5–F9, three F10 frame grids, F10 selection record);
- 9.0 MB, about 20 s;
- unit tests pass on the host.

Outputs are on the host under the task's `p3v1/final/` and copied to the git-ignored `experiments/p3/figures/` (PNG, SVG, CSV, `index.html`, `provenance.json`, `crosscheck_e2.json`, `spot_checks.txt`, F10 JSON).

## Definitions and encodings

**Rates and statistics** (identical to P3-E2, which uses the `non_abstain` denominator):
- VERIFIED = VERIFIED_CONTACT_FREE ∪ VERIFIED_WITH_CONTACT.
- Rate = VERIFIED / decided, where decided = REPAIR + NOOP. ABSTAIN rows are not executed and are excluded.
- Intervals are Wilson 95%.

**Tiers** are never pooled: A0 sealed, A1 held-out, B train/val (seen in V3.4 training), C K4/K5 (outside design, K_max = 3), D other, D′ unlabelled. The only exception is in F6(e), which pools A0 with A1 (both held-out) for azimuth histograms; B is drawn separately there.

**Data scope:** F1–F8 use Part A (seed 0, all 3,489 scenes). F9 uses the robust subset (437 scenes, seeds 0/1/2).

**Failures:**
- X_FAIL and Y_FAIL rows carry evidence class UNKNOWN (non-exhaustive grasp sampler). They are drawn gray with a hatch (X `////`, Y `\\\\`) and are never drawn red or purple.
- The sweep has no UNKNOWN-runner, INVALID_START or CERTIFIED_INFEASIBLE rows.
- ABSTAIN is white and labelled "decision; not executed".
- Verified bars are green (contact-free) and blue (with contact).

**Off-axis cells.** F3 fills only the 21 measured placements. The 100 off-axis cells are white with a dot hatch, labelled "not measured", and never interpolated. The test asserts exactly 21 cells per tier.

**Failure reason classes (F5).**
- A "no grasp" failure is assigned the dominant blocking group among the rejected grasps of its failing query: shelf board (arm_ceiling/floor_board/other static), out of reach (or structure), objects/neighbour, or other.
- Ties are broken in that order.
- The teacher's "out of reach (or the arm would hit the structure there)" message does not separate reach from structure, and the label says so.
- Execution failures form a single class per phase: X covers executed-but-not-verified, grasp lost and connector; Y covers executed-but-not-verified and grasp lost.

**Grasp counts (F6).** The teacher stops at the first feasible grasp. "Feasible found" is therefore 0/1 per query, and "tried" is search effort, not an exhaustive feasible count. The Y target query runs for every decided row from the planned endpoint cells, so its denominator is unbiased by X failures.

**Provenance footer** on every figure: runs sha256 and row count, sweep code commit, figure code commit, generator.

## Catalogue

| ID | File(s) | Content |
|---|---|---|
| F1 | `F1_rate_vs_h` | Rate vs h per tier with Wilson bars. Nominal line; P2 pilot range ±10 marked. Side panel: A0 REPAIR nominal reference, V3.4 sealed label 193/253 vs this sweep 193/253 (identical). |
| F2 | `F2_rate_vs_u` | Same, lateral axis. |
| F3 | `F3_cross_map` | Cross-shaped (u, h) map per tier: 21 measured cells with %, off-axis cells "not measured". |
| F3b / F3c | `F3b_height_x_K`, `F3c_lateral_x_K` | Tier × K rows × placement heatmaps with n per row. K4/K5 flagged outside design. |
| F4a / F4b | `F4a_by_K`, `F4b_by_L` | Rate vs placement stratified by scene K and by decision length L, per tier, for both axes. K4/K5 dashed with ⚠. |
| F5 | `F5_failure_categories` | Stacked counts per placement, tier and axis: VER-CF, VER-C, X/Y reason classes, ABSTAIN. |
| F6 | `F6_grasp_feasibility` | (a, c) target-query grasp-found rate; (b, d) mean grasps tried until first feasible; (e) polar azimuths of the executed target grasp at the four axis extremes and nominal (held-out A0∪A1 vs B). |
| F7 | `F7_scene_sensitivity` | Per-scene count of the 20 off-nominal placements whose VERIFIED status differs from that scene's nominal, split by nominal status. Paired success→fail and fail→success counts per placement for both axes. |
| F8 | `F8_runtime` | CPU-s per job vs placement (median and IQR by L), vs K (boxes) and vs object count. |
| F9 | `F9_seed_robustness` | Robust subset: per-seed rates and the fraction of scenes whose three seeds disagree, per placement. |
| F9b | `F9b_ik_robustness` | IK pass (P3-E2 `ik_pass` table): stable VERIFIED, seed-unstable VERIFIED (lost under IK seed 11), VERIFIED only with the 4× IK budget, and neither, at h ∈ {−12.5, −10, −7.5} plus the nominal robust-subset reference. **Not rendered: READY_IK had not appeared (see below).** The code is tested on a synthetic table. |
| F10 | `F10_frames_{height_failure,lateral_failure,robust_success}`, `F10_selection.json`, `F10_frames_manifest.json` | Stored-witness kinematic replays at nominal vs the comparison placement. |

## F10 selection rule (fixed in `fig_data.SELECTION_RULE` before any frame was rendered)

**Pool:**
- Part A rows of REPAIR scenes with L ≥ 1.
- Tiers in order: A0, then A1.
- Within a tier: smallest L first, then smallest scene hash.

**Kinds:**
- **Height failure:** VERIFIED_CONTACT_FREE at (0, 0), and X_FAIL or Y_FAIL at (0, −12.5).
- **Lateral failure:** the same at (+12.5, 0), with (−12.5, 0) as a fallback if nothing qualifies.
- **Robust success:**
  - a robust-subset scene VERIFIED at all 21 placements for seeds 0, 1 and 2;
  - contact-free at (0, 0) and at (0, −12.5) for seed 0;
  - largest L first;
  - shown at (0, 0) and (0, −12.5).

**Replay:**
- X runs from the initial cells and Y from the planned endpoint cells. Each phase uses a fresh environment, as `rimor_xy.run_phase` resets them.
- Frames are a kinematic replay of stored waypoints with the payload rigid from grasp to release. Nothing is re-planned and no physics runs; the frames do not re-verify anything.
- A step whose planner returned no plan has no witness. It shows the state before the step and the logged reason, with "UNKNOWN ≠ infeasible".

**Picks** (all A0):

| Kind | K | L | Objects | Outcome at nominal | Outcome at comparison placement |
|---|---:|---:|---:|---|---|
| Height failure | 1 | 1 | 2 | VER-CF | Y_FAIL at h = −12.5 (target: no feasible side grasp) |
| Lateral failure | 2 | 2 | 4 | VER-CF | Y_FAIL at u = +12.5 (target: no feasible side grasp) |
| Robust success | 2 | 2 | 3 | VER-CF | VER-CF at h = −12.5 |

No L = 3 scene met the robust-success criterion, so the rule fell through to L = 2.

## Agreement with P3-E2 (READY_MAIN tables) and spot checks

**Automated cross-check** (`crosscheck_e2.json`). Our aggregates were compared with E2's tables, which come from an independent code path. There are **0 mismatches in 1,576 comparisons**:

| E2 table | Cells compared |
|---|---:|
| `success_curves` (non_abstain) | 132 |
| `success_by_K` | 462 |
| `success_by_L` | 484 |
| `paired_vs_nominal` | 120 |
| `sensitivity_hist` | 126 |
| `seed_agreement_by_tier` | 126 |
| `outcome_counts` | 126 |

**Spot checks** (`spot_checks.txt`). An independent script (`python3 -I`, no `vheight` import) read the raw runs.jsonl and compared against the figure CSVs. **16/16 match:**

| # | Figure value | Raw = figure |
|---|---|---|
| 1 | F1 A0, h = −12.5 | 145/344 |
| 2 | F1 B, nominal | 1497/1849 |
| 3 | F2 A1, u = +12.5 | 292/402 |
| 4 | F3 C, (−12.5, 0) | 50/327 |
| 5 | F3b A0 K0, h = −12.5 | 61/93 |
| 6 | F3c B K3, u = +12.5 | 305/508 |
| 7 | F4b A1 L3, h = −10 | 47/178 |
| 8 | F5 C, h = +12.5, X_FAIL total | 257 |
| 9 | F6 B, h = −12.5, target grasp found | 1092/1849 |
| 10 | F7 A0, h = −12.5, success→fail | 132 (= E2 `paired_vs_nominal`) |
| 11 | F8 L3, h = −12.5, median CPU | 36.17 s |
| 12 | F9 A0, h = −12.5, seeds disagree | 2/43 (= E2: 41 of 43 agree) |
| 13 | F1 V3.4 sealed reference | 193/253 |
| 14–16 | F10, all three picks' outcomes | equal to the raw rows |

## Observations (descriptive, read off the figures; interpretation belongs to P3-E2)

**Height (F1, F3).** The rate falls with the shelf offset in both directions and more steeply downward.

| Tier | h = −12.5 | Nominal | h = +12.5 |
|---|---|---|---|
| A0 | 42.2% (37–47) | 79.9% (75–84) | 60.8% (56–66) |
| A1 | 41.5% | 82.3% | 61.2% |
| B | 43.1% | 81.0% | 62.0% |

The held-out tiers and the train/val tier have overlapping curves.

**Lateral (F2).** The changes are smaller and mostly within a few points. The largest drop is at u = +12.5: A0 72.1%, A1 72.6%, B 71.9%.

**K strata (F4).**
- K = NONE scenes that RIMOR did not abstain on are never VERIFIED at any placement.
- The C tier (K4/K5) stays at 6–20%.

**Failure mode (F5, F6).**
- At low h, failures shift toward "no grasp", and grasp search effort roughly triples.
- The distribution of executed target-grasp azimuths shifts with h (F6e).
- These are UNKNOWN-evidence failures of a first-feasible sampler, not infeasibility.

**Seeds (F9).** Seed disagreement is ≤ about 7% per placement in A0, A1 and B. The per-seed curves overlap.

## Inspection and fixes

Every PNG was opened and checked for clipping, overlaps, legend honesty and correspondence to the CSV. Fixes made during the review:

- F1: the subtitle overlapped the axes.
- F3b: tier/K row labels were clipped.
- F4 and F9: legends covered data; they are now below each panel.
- F5: the tier label collided with the column title.
- F6: polar n per panel, a shared radial scale and a figure-level legend.
- F8: K/n tick labels overlapped.
- F10: the Y-phase failure panel showed a robot pose carried over from the X replay. Each phase now replays in a fresh environment, and a failed first step is labelled "phase start state" rather than "last executed state".

## Limitations and deviations

- **F9b (IK pass) is not rendered.**
  - P3-E2's IK pass (9,634 jobs) logged an ETA of about 10.5 h at 16 workers shortly after launch. READY_IK had not appeared when this report was committed.
  - The figure code reads E2's `ik_pass` schema (taken from E2's `analysis.ik_pass`). It is tested only on synthetic tables, and a layout check used an invented table under a "SYNTHETIC — not results" banner, which was not kept.
  - To render: re-run `plot` with `--ik-table <p3e2>/tables/ik_pass.csv`. The lead's 8 h wait instruction is tracked in the handoff.
- F1–F8 are single-seed (seed 0, IK seed 7). Single-seed flips include sampler noise (F9, and P3-K1's h ≤ −10 IK sensitivity).
- The F3 cross shows two axial sweeps only. No u × h interaction can be read from it.
- F10 frames illustrate stored witnesses (kinematic). They are not physics re-verification. No MP4/GIF was made (the P2-V1b pipeline found no ffmpeg on the host), so the frame grids are the deliverable.
- The F1 nominal reference uses A0 REPAIR rows only. V3.4 sealed NOOP and ABSTAIN rows have no X/Y label, and the X-first and V3.4 FAIL_Y-first conventions agree on SUCCESS.
- `index.html` links only to files in the same directory. It does not link the host records.

**Resources:** at most one rendering process on the host, 118 GB available RAM, 9 MB output. The extract (`compact.jsonl`, 70 MB) stays on the host and is not copied locally.
