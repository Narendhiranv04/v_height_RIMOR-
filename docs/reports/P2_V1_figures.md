# P2-V1 figure pipeline (V03–V09)

Implemented by `claude-sonnet-5-5`, substituting for `gpt-6.2-sol` after a provider quota limit (user-authorised). Code: `src/vheight/p2/figures.py` (figures V03–V09 and CLI), `figures_core.py` (record loading, status styles, reason classes, thermal guard, drawing helpers) and `figures_html.py` (offline index). Tests: `tests/test_p2_figures.py`. matplotlib only; no MuJoCo import, no network, single process.

```sh
PYTHONPATH=src python -m vheight.p2.figures --records experiments/p2/pilot [--rimor experiments/p2/rimor] --out experiments/<run>/figures
```

`--records` is a directory of `*_pose*_seed*.jsonl` plus `candidates.json` (seeds 0–2 are read where present). `--rimor` is the `runs.jsonl` / `view3d_sha256.json` directory written by `rimor_xy`. A `--records` directory named `smoke` automatically gets the banner "CALIBRATION SMOKE (2 VAL roots, seed 0) — development fixture, not pilot results" plus the combined record hash on every figure and in the index; `--banner` overrides it. Between figures the k10temp reading is checked and the run pauses above 80 °C. The environment's system Python had no matplotlib; the figures were rendered with a separate pre-existing virtual environment (matplotlib 3.11.2, numpy 2.2.6). Nothing was installed.

## Encoding rules

Verified green (contact-free, ○ marker) or blue (with contact, ▲ marker) from the A3 assurance field. T4 has no per-row assurance, so it is derived conservatively from all audited actions, as in `pilot_report.verify_audit`. T0 is a static check and carries no marker. DOMAIN_EXHAUSTED purple with backslash hatch. CERTIFIED_INFEASIBLE red with cross hatch (never issued in P2). UNKNOWN gray with slash hatch; an unrecognised outcome string is mapped to UNKNOWN, never to a negative. INVALID_START amber with dots. NOT_RUN white with "–". Every cell also carries a text code. A cell is the union over the seeds present: VERIFIED if any seed verified (blue if any verified seed had contact), DOMAIN_EXHAUSTED only if every row is, otherwise UNKNOWN. Missing rows are NOT_RUN, so denominators are preserved.

## Catalogue

| ID | Files | Source records | Notes |
| --- | --- | --- | --- |
| V03 | `V03_status_maps_<root>` | T0, T1, T3, T4+T5 | Per-root 4 × (3×3) (u, h) maps; nominal pose framed; full retrieval cell also shows T5 verified/candidates. |
| V04 | `V04_kbest_heatmaps`, `V04_paired_transitions`, `V04_kbest.csv`, `V04_pair_transitions.csv` | T3, T4, T5 | "≤k" is the minimum over verified witnesses: T3 → 0, T4 `verified_K` through `gate.best_k`, T4 `executed_K_upper_bound`, and lengths of verified T5 candidates. UNKNOWN where nothing verified. Paired transitions are within-root over the 36 (and 12 adjacent) pose pairs, with denominators and excluded not-run pairs. Never called a minimum. |
| V05 | `V05_grasp_reasons_<root>`, `V05_grasp_reasons.csv` | T1/T3 `all_grasps` | Pose × (32 grasps) reason maps, planner-feasible count per pose, reason class per grasp (letters R, J, S, O, C, E, T, D, G from the P2_E1 table; deterministic ones purple, the rest UNKNOWN gray). The only "cell" in the records is the grasp cell (height × azimuth). Shelf-cell reachability (T2) is a P1 reference and has no rows here. The CSV lists hit objects parsed from the reason text. No scene render. |
| V06 | `V06_sequence_cards_<root>`, `V06_sequence_cards.csv`, `V06_frames_todo.json` | T3, T5 rows | Schematic-free candidate × pose cards (class, steps completed/planned, failed step). The CSV and index hold per-step object, destination, grasp id, failed step and failure category. The JSON lists every verified witness id awaiting frames. `render_witness_frames()` is the TODO hook. |
| V07 | `V07_candidate_pose_<root>`, `V07_jaccard_vs_offset`, `V07_jaccard_pairs.csv` | T1, T5 | Candidate × pose matrix with seeds as sub-cells and a per-pose UNKNOWN coverage row. Jaccard of V(p) vs Euclidean offset from `gate.root_statistics`/`gate.jaccard`, with the A4 noise floor and the gate's adjacent/extreme means (from `gate.gate_statistics`), the Jaccard ≤ 0.5 line, the contact-free sensitivity series, and an UNKNOWN-coverage heat map. Open markers are pairs that are not gate-eligible. |
| V08 | `V08_rimor_outcome_grid`, `V08_view3d_hashes`, `V08_rimor_vs_teacher`, CSVs | `runs.jsonl`, `view3d_sha256.json`, teacher rows | Root × pose × seed X/Y grid; one-row pose-invariant view3d hash table; RIMOR vs teacher comparison using `rimor_xy.compare` unchanged. Only rendered with `--rimor`; otherwise the index marks V08 N/A. Roots with no rows are shown as "no exec rows" since the records cannot distinguish ABSTAIN from not-run. |
| V09 | `V09_failure_modes`, `V09_failure_modes.csv` | T1, T3, T5 rows | Failure categories from the failing step's per-grasp reasons: unreachable IK, collision, transfer, transit planner, unknown/timeout (all UNKNOWN causes, gray, distinguished by hatch), scoped negative, invalid start. Panel A is per root and test, B splits relocation from target-extraction steps, C counts roots (independent denominator) with Wilson intervals. |

`index.html` (in the output directory) has root and pose selectors, a status grid, the figure gallery with PNG/SVG/CSV links, collapsible sequence cards, and relative links to every source JSONL with its SHA-256. `provenance.json` records the file hashes, the combined hash and the thermal readings. It has no external resources.

## Deferred to the compute host

- Scene renders for V05 and V01/V02-style views; V06 witness replay frames or video (needs MuJoCo 3.16 and the witness store). The hook and todo manifest exist.
- Pilot (`experiments/p2/pilot`) and RIMOR X/Y (`experiments/p2/rimor`) records were not present when this was built (both directories empty apart from a copy script). V08 is therefore tested only on synthetic records inside `tests/`.
- V03–V09 on seeds 1–2: the fixture has seed 0 only, so the A4 noise floor, adjacent/extreme means and gate-eligible Jaccard pairs print "n/a" on the fixture and are exercised only by the synthetic three-seed test.
- V09 panel C and V04 pair summaries use two roots here; they are descriptive.
- Runtime/collision/IK count distributions for V08 are not in the RIMOR rows beyond wall time.

## Inspection notes (fixture render)

Every PNG was opened and checked for clipping, legends, colours against the rules and record correspondence. Defects found and fixed: header/subtitle overlap and clipped legend on narrow figures, the "nominal" label sitting on the wrong cell edge, an open-marker rendering bug in V07, a legend covering data in V07, and overlapping labels in V09. Spot checks against the raw JSONL (independent code path), all matching: K1 T1 at (0, −10) is VERIFIED with contact (blue ▲); K1 T5 at (−10, +10) 7/17 verified; K1 T3 at nominal UNKNOWN; K2 best-found K ≤2 at nominal and UNK at (+10, −10) (T4 UNKNOWN, 0 verified T5); K1 best-found ≤1 at (0, −10) although T4 reports 2, because a length-1 T5 candidate verified there (the bound is a minimum over witnesses); T1 planner-feasible counts 3/32 at (−10, −10) and 10/32 at nominal with executed grasp 1; K2 (0, −10) candidate row failed steps 0, target, 0, target, 1; K1 nominal 8/17 verified, 9 unresolved. On the fixture all 18 T3 rows and 125 of 198 T5 rows are UNKNOWN, and V07 shows no gate-eligible pair.
