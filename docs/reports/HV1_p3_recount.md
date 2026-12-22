# HV-1: independent recount of the P3 height axis and early-exit audit

**Task:** HV-1 of [`rimor-height-v1`](../protocols/height_verification_v1.md). **Date:** 2026-12-22. **Executor:** `claude-opus-5-6`, medium effort, no sub-agents. **No simulation was run.** u = 0, RRT seed 0 and IK seed 7 throughout, except §7.

**Terms.**
- CF = VERIFIED_CONTACT_FREE. VERIFIED = CF or verified with contact.
- A failed row means that this fixed plan failed under this protocol. It is never evidence of infeasibility.
- *Slab* = `arm_ceiling`, the planner-only virtual ceiling at (tallest object + 0.10 m) above the shelf floor. It moves with the shelf and has no physical counterpart.
- *Merged reason* = "grasp pose … is out of reach (or the arm would hit the structure there)".
- L = number of relocations in the plan.

## 1. Findings

**Measured from the logs**

1. **The logs are intact and P3's counts are correct.** All hashes match. Every reference count for A1 and A0 matches (§3). The query totals and no-grasp totals also equal P3-E2 §7.1 at all 11 heights.
2. **The low/high asymmetry is real at |h| ≥ 5 cm, and early exits between actions cannot explain it.** On A1 at ±12.5 cm it is +28.4 pp for CF [23.1, 33.6] and +19.7 pp for VERIFIED [14.7, 24.9].
   - It is already there for direct plans (L0: CF +29.8 pp [18.1, 41.5], n = 94).
   - It is there for Y alone at L ≥ 1 (CF +30.2 pp [24.0, 36.4], n = 308). Y starts from a fresh reset and runs even when X fails.
   - At ±2.5 cm it is small: +5.5 pp [1.5, 9.7] for CF on A1, and not distinguishable from zero on A0.
3. **At ±12.5 cm the gap comes from the target query, not from the relocations.** On A1 the X bit differs by only +2.7 pp [−1.2, 6.7]; the Y bit differs by +22.1 pp [16.9, 27.1]. For the first relocation alone (L ≥ 1) the difference is +0.3 pp [−3.6, 4.2]. X does contribute at ±7.5 cm (+13.7 pp). On A0, X differs slightly at ±12.5 cm too (+5.2 pp [1.5, 9.0]). Contacts are the exception: requiring a contact-free first relocation gives A1 a gap of +10.7 pp [5.5, 15.6].
4. **The −5 → −7.5 step is mostly the planner-only slab.** A1 loses 90 VERIFIED scenes and gains 17. Those 90 scenes have 96 failed queries, 77 of them from an identical start. In 61 of the 96, the grasp that worked at −5 cm is now rejected with a reason naming the slab. On A0 it is 58 of 82.
5. **Failed queries name the slab mostly below nominal.** On A1: 195 of 253 failed queries at −7.5 cm (77%), 13 of 81 at nominal (16%), 6 of 118 at +7.5 cm (5%).
6. **Both directions reject the nominal grasp about equally often; the low side less often finds another.** For the A1 target query, the grasp used at nominal is rejected in 254 of 354 cases at −12.5 cm and 238 of 354 at +12.5 cm. No other grasp works in 130 of those at −12.5 cm and 41 at +12.5 cm. The main reasons are the slab and the merged reason below nominal, and the floor board and the merged reason above it.
7. **`at_ready` is true for every first action and every Y query.** All 53,021 settled starts with a witness lie within 7.2 × 10⁻¹⁰ rad of q_ready; the threshold is 10⁻⁶. So for these queries, any "out of reach" error ends the grasp at once and the remaining IK branches are never tried. It is false for every later relocation. Settling does not make it false. After an *executed* connector it is false too (17,600 of 17,600 rows, deviation at least 7.5 × 10⁻⁵ rad).
8. **Contacts at low heights are with the real ceiling.** On A1 at −12.5 cm, 41 of 167 VERIFIED rows have a finger pad touching the real shelf ceiling (median depth 0.10 mm, maximum 2.5 mm). At +12.5 cm there are none. This is the main reason the CF gap is larger than the VERIFIED gap.

**Inferred, not measured**

- Finding 4 says which check rejected the old grasp's *first* IK branch. It does not show that removing the slab would rescue the scene. That needs `ceiling_relaxed` (Experiment B).
- At the extremes the merged reason is the largest class (49% of rejected grasps in failed queries at −12.5 cm, 62% at +12.5 cm). The logs cannot split it. A solution that converged but hit the slab is also filed there, so every slab count here is a lower bound on the slab's involvement.

## 2. Provenance

<!-- BEGIN:provenance -->
| Item | SHA-256 found | Matches the pinned value |
| --- | --- | ---: |
| main_runs | `c5f338c4d3599b0f396a0ff7090b8b90aca31ff918a8cb06648747d9ca81d3a2` | yes |
| ik_runs | `e66913f8d6169bbc2043e29e077a06b34c4f57b501b62d8fed83cd032d715354` | yes |
| scenes | `deb637427eeab2b04caefeec127bff28836fade1811f5031d4cf353fb467c337` | yes |
| decisions | `219520242b0fa183f4c26186b29ff9cc22b77027221f1da9a5ae2b489e9538f9` | yes |
| teacher shelf_scene.py | `a8453e249d1654dc5e25640c0613946809e68aecda70a2cb189b17c0deae3552` | yes |
| teacher rrt_connect.py | `d2a2e25cfc7321b66842090a42b14b0ee414147ff2ffdf7d91bd8e0d044a78db` | yes |
| teacher rrt_star.py | `b35ff354d6d8dfde32bc182762effa1e2f06b0a0814f1a916f3a248fbfbe193b` | yes |
<!-- END:provenance -->

<!-- BEGIN:snapshots -->
| Launch snapshot | Files equal to git | Different | Missing | Extra | Package hash | Equals the logged `code_sha256` |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `f1b203c` | 29 | 0 | 9 (all under `tests/`) | 0 | `50ecd6e70f29e347…` | yes |
| `4c191e6` | 46 | 0 | 0 | 5 (all `.pyc` caches) | `86147ed743880c81…` | yes |
<!-- END:snapshots -->

All 23 Python and XML files of the teacher export are byte-identical between the compute host and the local read-only export. The scene module imported at run time is a link to the same `shelf_scene.py`.

**Evaluator semantics: is a default-IK row from `f1b203c` the same as one from HEAD?** Yes, from the source diff and the parity rows below.

| Change | Effect on a default row |
|---|---|
| `f1b203c` → `4c191e6`: `scene_adapter` compiles `ik_candidates` with the constants 7 and 12 replaced by parameters, and passes `limit` and `n_branches` explicitly | None. The defaults are the source values (7, 12, 4, 4), and the adapter refuses to start if the source text or defaults changed |
| `rimor_xy.evaluate` adds an `ik` field | One extra field in `xy` |
| `sweep` adds `ik_params`, `ik`, `variant` and `ref_job_key`, and appends a non-default budget to the job key | Extra row fields. Default keys are unchanged |
| `4c191e6` → HEAD | No evaluator file changed. Only P3 analysis and figure modules were added |

<!-- BEGIN:parity -->
- Default-IK rows re-run with `4c191e6`: 24 of 24 have an identical `xy` record (timing, label and the added `ik` field excluded). By length: L0 5, L1 1, L2 9, L3 9. Heights covered: -12.5, -10, -7.5, 0 cm.
<!-- END:parity -->

- That parity set has no positive height and only one L1 row. The protocol's parity gate must add them.
- `code_sha256` hashes the whole package, so it differs between `f1b203c`, `4c191e6` and any commit that adds a file. The reuse rule must compare evaluator files, not this hash.

## 3. Recount

The counting code does not import `vheight.p3.analysis`. It checks that every scene has exactly one row at each height, that decisions match the decision table, and that outcomes sum to the scene count. There are no UNKNOWN, INVALID_START or missing rows.

<!-- BEGIN:counts -->
| Tier | h (cm) | Executed | CF | With contact | VERIFIED | X_FAIL | Y_FAIL | CF % exec. | VER % exec. | All scenes | CF % all | VER % all |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| A1 | -12.5 | 402 | 123 | 44 | 167 | 108 | 127 | 30.6 | 41.5 | 470 | 26.2 | 35.5 |
| A1 | -10 | 402 | 122 | 39 | 161 | 128 | 113 | 30.3 | 40.0 | 470 | 26.0 | 34.3 |
| A1 | -7.5 | 402 | 153 | 31 | 184 | 116 | 102 | 38.1 | 45.8 | 470 | 32.6 | 39.1 |
| A1 | -5 | 402 | 222 | 35 | 257 | 67 | 78 | 55.2 | 63.9 | 470 | 47.2 | 54.7 |
| A1 | -2.5 | 402 | 279 | 28 | 307 | 40 | 55 | 69.4 | 76.4 | 470 | 59.4 | 65.3 |
| A1 | 0 | 402 | 302 | 29 | 331 | 36 | 35 | 75.1 | 82.3 | 470 | 64.3 | 70.4 |
| A1 | +2.5 | 402 | 301 | 23 | 324 | 40 | 38 | 74.9 | 80.6 | 470 | 64.0 | 68.9 |
| A1 | +5 | 402 | 303 | 12 | 315 | 47 | 40 | 75.4 | 78.4 | 470 | 64.5 | 67.0 |
| A1 | +7.5 | 402 | 285 | 9 | 294 | 61 | 47 | 70.9 | 73.1 | 470 | 60.6 | 62.6 |
| A1 | +10 | 402 | 257 | 11 | 268 | 85 | 49 | 63.9 | 66.7 | 470 | 54.7 | 57.0 |
| A1 | +12.5 | 402 | 237 | 9 | 246 | 97 | 59 | 59.0 | 61.2 | 470 | 50.4 | 52.3 |
| A0 | -12.5 | 344 | 104 | 41 | 145 | 103 | 96 | 30.2 | 42.2 | 395 | 26.3 | 36.7 |
| A0 | -10 | 344 | 130 | 29 | 159 | 99 | 86 | 37.8 | 46.2 | 395 | 32.9 | 40.3 |
| A0 | -7.5 | 344 | 131 | 28 | 159 | 98 | 87 | 38.1 | 46.2 | 395 | 33.2 | 40.3 |
| A0 | -5 | 344 | 192 | 33 | 225 | 66 | 53 | 55.8 | 65.4 | 395 | 48.6 | 57.0 |
| A0 | -2.5 | 344 | 242 | 26 | 268 | 41 | 35 | 70.3 | 77.9 | 395 | 61.3 | 67.8 |
| A0 | 0 | 344 | 254 | 21 | 275 | 42 | 27 | 73.8 | 79.9 | 395 | 64.3 | 69.6 |
| A0 | +2.5 | 344 | 249 | 19 | 268 | 43 | 33 | 72.4 | 77.9 | 395 | 63.0 | 67.8 |
| A0 | +5 | 344 | 253 | 6 | 259 | 51 | 34 | 73.5 | 75.3 | 395 | 64.1 | 65.6 |
| A0 | +7.5 | 344 | 243 | 5 | 248 | 62 | 34 | 70.6 | 72.1 | 395 | 61.5 | 62.8 |
| A0 | +10 | 344 | 230 | 3 | 233 | 72 | 39 | 66.9 | 67.7 | 395 | 58.2 | 59.0 |
| A0 | +12.5 | 344 | 203 | 6 | 209 | 85 | 50 | 59.0 | 60.8 | 395 | 51.4 | 52.9 |
<!-- END:counts -->

**Other tiers.** B was seen in V3.4 training. C is outside RIMOR's K ≤ 3 design.

<!-- BEGIN:other_tiers -->
| Tier | h (cm) | Scenes | Executed | CF | VERIFIED | CF % exec. | VER % exec. |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| B | -12.5 | 2130 | 1849 | 620 | 796 | 33.5 | 43.1 |
| B | -10 | 2130 | 1849 | 678 | 829 | 36.7 | 44.8 |
| B | -7.5 | 2130 | 1849 | 784 | 910 | 42.4 | 49.2 |
| B | -5 | 2130 | 1849 | 1020 | 1183 | 55.2 | 64.0 |
| B | -2.5 | 2130 | 1849 | 1276 | 1411 | 69.0 | 76.3 |
| B | 0 | 2130 | 1849 | 1376 | 1497 | 74.4 | 81.0 |
| B | +2.5 | 2130 | 1849 | 1373 | 1447 | 74.3 | 78.3 |
| B | +5 | 2130 | 1849 | 1355 | 1412 | 73.3 | 76.4 |
| B | +7.5 | 2130 | 1849 | 1306 | 1358 | 70.6 | 73.4 |
| B | +10 | 2130 | 1849 | 1225 | 1266 | 66.3 | 68.5 |
| B | +12.5 | 2130 | 1849 | 1091 | 1146 | 59.0 | 62.0 |
| C | -12.5 | 343 | 327 | 11 | 21 | 3.4 | 6.4 |
| C | -10 | 343 | 327 | 17 | 22 | 5.2 | 6.7 |
| C | -7.5 | 343 | 327 | 23 | 34 | 7.0 | 10.4 |
| C | -5 | 343 | 327 | 40 | 45 | 12.2 | 13.8 |
| C | -2.5 | 343 | 327 | 47 | 51 | 14.4 | 15.6 |
| C | 0 | 343 | 327 | 36 | 41 | 11.0 | 12.5 |
| C | +2.5 | 343 | 327 | 41 | 44 | 12.5 | 13.5 |
| C | +5 | 343 | 327 | 40 | 43 | 12.2 | 13.1 |
| C | +7.5 | 343 | 327 | 39 | 42 | 11.9 | 12.8 |
| C | +10 | 343 | 327 | 33 | 33 | 10.1 | 10.1 |
| C | +12.5 | 343 | 327 | 20 | 24 | 6.1 | 7.3 |
| D | -12.5 | 97 | 97 | 38 | 47 | 39.2 | 48.5 |
| D | -10 | 97 | 97 | 41 | 46 | 42.3 | 47.4 |
| D | -7.5 | 97 | 97 | 46 | 55 | 47.4 | 56.7 |
| D | -5 | 97 | 97 | 60 | 65 | 61.9 | 67.0 |
| D | -2.5 | 97 | 97 | 69 | 75 | 71.1 | 77.3 |
| D | 0 | 97 | 97 | 77 | 79 | 79.4 | 81.4 |
| D | +2.5 | 97 | 97 | 74 | 80 | 76.3 | 82.5 |
| D | +5 | 97 | 97 | 76 | 79 | 78.4 | 81.4 |
| D | +7.5 | 97 | 97 | 72 | 74 | 74.2 | 76.3 |
| D | +10 | 97 | 97 | 68 | 69 | 70.1 | 71.1 |
| D | +12.5 | 97 | 97 | 62 | 65 | 63.9 | 67.0 |
| D' | -12.5 | 54 | 54 | 9 | 11 | 16.7 | 20.4 |
| D' | -10 | 54 | 54 | 6 | 8 | 11.1 | 14.8 |
| D' | -7.5 | 54 | 54 | 8 | 10 | 14.8 | 18.5 |
| D' | -5 | 54 | 54 | 14 | 16 | 25.9 | 29.6 |
| D' | -2.5 | 54 | 54 | 23 | 27 | 42.6 | 50.0 |
| D' | 0 | 54 | 54 | 21 | 22 | 38.9 | 40.7 |
| D' | +2.5 | 54 | 54 | 27 | 29 | 50.0 | 53.7 |
| D' | +5 | 54 | 54 | 25 | 27 | 46.3 | 50.0 |
| D' | +7.5 | 54 | 54 | 23 | 26 | 42.6 | 48.1 |
| D' | +10 | 54 | 54 | 23 | 23 | 42.6 | 42.6 |
| D' | +12.5 | 54 | 54 | 19 | 20 | 35.2 | 37.0 |
<!-- END:other_tiers -->

**Training overlap and repeated layouts.**
- *cell-clean* drops scenes whose occupied cells, target cell and goal match a V3.4 training or selection scene.
- *layout-clean* drops scenes that match in full (shapes and sizes too). No A0 or A1 scene carries that flag, so the subset equals the tier.

<!-- BEGIN:subsets -->
| Tier | Subset | h (cm) | Scenes | Executed | CF | VERIFIED | CF % exec. | VER % exec. |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| A1 | all | -12.5 | 470 | 402 | 123 | 167 | 30.6 | 41.5 |
| A1 | all | 0 | 470 | 402 | 302 | 331 | 75.1 | 82.3 |
| A1 | all | +12.5 | 470 | 402 | 237 | 246 | 59.0 | 61.2 |
| A1 | cell-clean | -12.5 | 333 | 267 | 91 | 119 | 34.1 | 44.6 |
| A1 | cell-clean | 0 | 333 | 267 | 202 | 215 | 75.7 | 80.5 |
| A1 | cell-clean | +12.5 | 333 | 267 | 166 | 171 | 62.2 | 64.0 |
| A1 | layout-clean | -12.5 | 470 | 402 | 123 | 167 | 30.6 | 41.5 |
| A1 | layout-clean | 0 | 470 | 402 | 302 | 331 | 75.1 | 82.3 |
| A1 | layout-clean | +12.5 | 470 | 402 | 237 | 246 | 59.0 | 61.2 |
| A0 | all | -12.5 | 395 | 344 | 104 | 145 | 30.2 | 42.2 |
| A0 | all | 0 | 395 | 344 | 254 | 275 | 73.8 | 79.9 |
| A0 | all | +12.5 | 395 | 344 | 203 | 209 | 59.0 | 60.8 |
| A0 | cell-clean | -12.5 | 288 | 237 | 80 | 105 | 33.8 | 44.3 |
| A0 | cell-clean | 0 | 288 | 237 | 174 | 186 | 73.4 | 78.5 |
| A0 | cell-clean | +12.5 | 288 | 237 | 153 | 157 | 64.6 | 66.2 |
| A0 | layout-clean | -12.5 | 395 | 344 | 104 | 145 | 30.2 | 42.2 |
| A0 | layout-clean | 0 | 395 | 344 | 254 | 275 | 73.8 | 79.9 |
| A0 | layout-clean | +12.5 | 395 | 344 | 203 | 209 | 59.0 | 60.8 |
<!-- END:subsets -->

A1 and A0 are not independent at cell level: 29 cell layouts occur in both tiers. "Repeated groups" in the combined line counts only layouts present in both.

<!-- BEGIN:repeats -->
| Key | Scenes counted | Scope | Scenes | Distinct layouts | Repeated groups | Scenes in them | Largest |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| cell_key | all | A1 | 470 | 419 | 31 | 82 | 5 |
| cell_key | all | A0 | 395 | 352 | 20 | 63 | 6 |
| cell_key | all | A1 and A0 | 865 | 742 | 29 | 117 | 10 |
| cell_key | executed | A1 | 402 | 351 | 31 | 82 | 5 |
| cell_key | executed | A0 | 344 | 301 | 20 | 63 | 6 |
| cell_key | executed | A1 and A0 | 746 | 623 | 29 | 117 | 10 |
| layout_hash | all | A1 | 470 | 470 | 0 | 0 | 0 |
| layout_hash | all | A0 | 395 | 395 | 0 | 0 | 0 |
| layout_hash | all | A1 and A0 | 865 | 865 | 0 | 0 | 0 |
| layout_hash | executed | A1 | 402 | 402 | 0 | 0 | 0 |
| layout_hash | executed | A0 | 344 | 344 | 0 | 0 | 0 |
| layout_hash | executed | A1 and A0 | 746 | 746 | 0 | 0 | 0 |
<!-- END:repeats -->

## 4. Paired ± heights

Each cell reads *both / only lower / only higher / neither; higher − lower in pp [95% interval]*. Intervals are scene bootstraps with 5,000 resamples. They are not corrected for the number of comparisons.

<!-- BEGIN:paired -->
| Tier | L | Endpoint | n | ±2.5 cm | ±5 cm | ±7.5 cm | ±10 cm | ±12.5 cm |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| A1 | all | CF | 402 | 254/25/47/76; +5.5 [1.5, 9.7] | 198/24/105/75; +20.1 [14.9, 25.4] | 138/15/147/102; +32.8 [27.6, 38.1] | 105/17/152/128; +33.6 [28.4, 38.8] | 104/19/133/146; +28.4 [23.1, 33.6] |
| A1 | all | VERIFIED | 402 | 295/12/29/66; +4.2 [1.2, 7.5] | 238/19/77/68; +14.4 [9.7, 19.2] | 170/14/124/94; +27.4 [22.4, 32.3] | 142/19/126/115; +26.6 [21.4, 31.8] | 141/26/105/130; +19.7 [14.7, 24.9] |
| A1 | 0 | CF | 94 | 63/2/12/17; +10.6 [3.2, 18.1] | 48/3/27/16; +25.5 [16.0, 36.2] | 36/0/36/22; +38.3 [28.7, 47.9] | 32/5/36/21; +33.0 [21.3, 44.7] | 32/5/33/24; +29.8 [18.1, 41.5] |
| A1 | 0 | VERIFIED | 94 | 66/2/11/15; +9.6 [2.1, 17.0] | 55/3/21/15; +19.1 [9.6, 28.7] | 40/0/32/22; +34.0 [24.5, 43.6] | 38/5/31/20; +27.7 [16.0, 38.3] | 37/5/28/24; +24.5 [13.8, 35.1] |
| A1 | 1 | CF | 36 | 28/0/6/2; +16.7 [5.6, 30.6] | 25/0/10/1; +27.8 [13.9, 41.7] | 17/2/15/2; +36.1 [16.7, 55.6] | 14/2/18/2; +44.4 [25.0, 63.9] | 15/2/14/5; +33.3 [13.9, 52.8] |
| A1 | 1 | VERIFIED | 36 | 31/0/3/2; +8.3 [0.0, 19.4] | 27/0/8/1; +22.2 [11.1, 36.1] | 22/0/12/2; +33.3 [19.4, 50.0] | 22/1/11/2; +27.8 [11.1, 44.4] | 21/3/9/3; +16.7 [0.0, 36.1] |
| A1 | 2 | CF | 94 | 74/7/6/7; -1.1 [-8.5, 6.4] | 53/5/27/9; +23.4 [12.8, 34.0] | 41/7/33/13; +27.7 [16.0, 39.4] | 33/6/35/20; +30.9 [19.1, 42.6] | 31/3/38/22; +37.2 [25.5, 47.9] |
| A1 | 2 | VERIFIED | 94 | 83/1/3/7; +2.1 [-2.1, 6.4] | 61/3/23/7; +21.3 [11.7, 30.9] | 54/4/25/11; +22.3 [11.7, 33.0] | 44/4/31/15; +28.7 [18.1, 39.4] | 40/3/33/18; +31.9 [21.3, 42.6] |
| A1 | 3 | CF | 178 | 89/16/23/50; +3.9 [-2.8, 10.7] | 72/16/41/49; +14.0 [6.2, 21.9] | 44/6/63/65; +32.0 [24.2, 39.9] | 26/4/63/85; +33.1 [25.3, 40.4] | 26/9/48/95; +21.9 [14.6, 29.8] |
| A1 | 3 | VERIFIED | 178 | 115/9/12/42; +1.7 [-3.4, 6.7] | 95/13/25/45; +6.7 [0.0, 13.5] | 54/10/55/59; +25.3 [17.4, 33.1] | 38/9/53/78; +24.7 [16.9, 32.6] | 43/15/35/85; +11.2 [3.9, 19.1] |
| A0 | all | CF | 344 | 213/29/36/66; +2.0 [-2.6, 6.4] | 172/20/81/71; +17.7 [12.5, 23.3] | 123/8/120/93; +32.6 [27.0, 37.8] | 121/9/109/105; +29.1 [23.8, 34.6] | 97/7/106/134; +28.8 [23.5, 34.0] |
| A0 | all | VERIFIED | 344 | 250/18/18/58; +0.0 [-3.5, 3.2] | 208/17/51/68; +9.9 [5.5, 14.5] | 150/9/98/87; +25.9 [20.6, 31.1] | 145/14/88/97; +21.5 [16.3, 26.7] | 130/15/79/120; +18.6 [13.4, 23.8] |
| A0 | 0 | CF | 91 | 73/2/7/9; +5.5 [-1.1, 12.1] | 62/3/18/8; +16.5 [7.7, 26.4] | 54/0/25/12; +27.5 [18.7, 37.4] | 52/3/25/11; +24.2 [14.3, 34.1] | 44/3/27/17; +26.4 [16.5, 37.4] |
| A0 | 0 | VERIFIED | 91 | 74/2/6/9; +4.4 [-1.1, 11.0] | 68/3/12/8; +9.9 [2.2, 18.7] | 62/1/17/11; +17.6 [9.9, 26.4] | 58/4/19/10; +16.5 [6.6, 26.4] | 52/3/21/15; +19.8 [9.9, 29.7] |
| A0 | 1 | CF | 28 | 19/2/4/3; +7.1 [-10.7, 25.0] | 16/2/7/3; +17.9 [-3.6, 35.7] | 14/1/9/4; +28.6 [10.7, 50.0] | 15/0/9/4; +32.1 [14.3, 50.0] | 7/0/18/3; +64.3 [46.4, 82.1] |
| A0 | 1 | VERIFIED | 28 | 22/1/3/2; +7.1 [-7.1, 21.4] | 19/2/4/3; +7.1 [-10.7, 25.0] | 16/0/9/3; +32.1 [14.3, 50.0] | 16/0/9/3; +32.1 [14.3, 50.0] | 12/0/13/3; +46.4 [28.6, 64.3] |
| A0 | 2 | CF | 88 | 55/9/7/17; -2.3 [-11.4, 6.8] | 46/8/19/15; +12.5 [1.1, 23.9] | 28/2/37/21; +39.8 [28.4, 51.1] | 33/1/29/25; +31.8 [21.6, 42.0] | 33/0/26/29; +29.5 [20.5, 39.8] |
| A0 | 2 | VERIFIED | 88 | 68/5/3/12; -2.3 [-8.0, 3.4] | 58/7/9/14; +2.3 [-6.8, 11.4] | 40/3/26/19; +26.1 [15.9, 36.4] | 42/3/21/22; +20.5 [10.2, 30.7] | 42/2/19/25; +19.3 [10.2, 28.4] |
| A0 | 3 | CF | 137 | 66/16/18/37; +1.5 [-7.3, 10.2] | 48/7/37/45; +21.9 [13.1, 30.7] | 27/5/49/56; +32.1 [22.6, 40.9] | 21/5/46/65; +29.9 [21.2, 38.7] | 13/4/35/85; +22.6 [14.6, 30.7] |
| A0 | 3 | VERIFIED | 137 | 86/10/6/35; -2.9 [-8.8, 2.9] | 63/5/26/43; +15.3 [8.0, 23.4] | 32/5/46/54; +29.9 [21.2, 38.7] | 29/7/39/62; +23.4 [14.6, 32.1] | 24/10/26/77; +11.7 [3.6, 19.7] |
<!-- END:paired -->

Restricting to cell-clean scenes, or to one scene per cell layout, does not change the picture:

<!-- BEGIN:paired_subsets -->
| Tier | L | Subset | Endpoint | n | ±2.5 cm | ±5 cm | ±7.5 cm | ±10 cm | ±12.5 cm |
| --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| A1 | all | cell-clean | CF | 267 | 170/13/31/53; +6.7 [2.2, 11.6] | 134/14/67/52; +19.9 [13.8, 26.2] | 93/10/99/65; +33.3 [27.0, 40.1] | 77/15/100/75; +31.8 [25.1, 38.6] | 79/12/87/89; +28.1 [21.3, 34.5] |
| A1 | all | cell-clean | VERIFIED | 267 | 191/6/21/49; +5.6 [1.9, 9.4] | 158/10/50/49; +15.0 [9.7, 20.6] | 115/9/83/60; +27.7 [21.7, 33.7] | 104/14/82/67; +25.5 [18.7, 31.8] | 102/17/69/79; +19.5 [12.7, 25.5] |
| A1 | all | one-per-layout | CF | 351 | 224/20/41/66; +6.0 [1.7, 10.3] | 176/20/88/67; +19.4 [13.7, 24.8] | 123/13/129/86; +33.0 [27.4, 38.7] | 100/17/129/105; +31.9 [26.2, 37.9] | 96/16/120/119; +29.6 [24.2, 35.3] |
| A1 | all | one-per-layout | VERIFIED | 351 | 258/10/24/59; +4.0 [0.9, 7.1] | 210/14/66/61; +14.8 [10.0, 19.4] | 153/11/107/80; +27.4 [21.9, 32.8] | 130/17/109/95; +26.2 [20.5, 31.9] | 126/22/96/107; +21.1 [15.7, 26.5] |
| A0 | all | cell-clean | CF | 237 | 154/15/20/48; +2.1 [-2.5, 7.2] | 126/14/51/46; +15.6 [9.3, 21.9] | 96/3/73/65; +29.5 [23.6, 35.5] | 94/6/67/70; +25.7 [19.4, 32.1] | 76/4/77/80; +30.8 [24.5, 37.1] |
| A0 | all | cell-clean | VERIFIED | 237 | 174/9/10/44; +0.4 [-3.4, 4.2] | 149/13/30/45; +7.2 [1.7, 12.7] | 116/5/57/59; +21.9 [16.5, 27.8] | 111/9/53/64; +18.6 [12.7, 24.9] | 100/5/57/75; +21.9 [16.0, 28.3] |
| A0 | all | one-per-layout | CF | 301 | 189/23/30/59; +2.3 [-2.3, 7.0] | 153/18/68/62; +16.6 [10.6, 22.6] | 114/6/100/81; +31.2 [25.6, 37.2] | 115/8/91/87; +27.6 [21.9, 33.2] | 94/5/97/105; +30.6 [25.2, 36.2] |
| A0 | all | one-per-layout | VERIFIED | 301 | 218/14/16/53; +0.7 [-3.0, 4.3] | 184/16/42/59; +8.6 [3.7, 13.6] | 140/7/79/75; +23.9 [18.6, 29.2] | 135/11/74/81; +20.9 [15.6, 26.2] | 121/9/74/97; +21.6 [16.3, 26.9] |
<!-- END:paired_subsets -->

Other tiers:

<!-- BEGIN:paired_other -->
| Tier | L | Endpoint | n | ±2.5 cm | ±5 cm | ±7.5 cm | ±10 cm | ±12.5 cm |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| B | all | CF | 1849 | 1161/115/212/361; +5.2 [3.4, 7.1] | 934/86/421/408; +18.1 [15.9, 20.4] | 729/55/577/488; +28.2 [26.0, 30.6] | 619/59/606/565; +29.6 [27.2, 32.0] | 538/82/553/676; +25.5 [23.0, 27.9] |
| B | all | VERIFIED | 1849 | 1343/68/104/334; +1.9 [0.6, 3.3] | 1114/69/298/368; +12.4 [10.4, 14.3] | 870/40/488/451; +24.2 [22.1, 26.4] | 770/59/496/524; +23.6 [21.4, 26.0] | 703/93/443/610; +18.9 [16.5, 21.3] |
| C | all | CF | 327 | 36/11/5/275; -1.8 [-4.3, 0.3] | 26/14/14/273; +0.0 [-3.1, 3.1] | 12/11/27/277; +4.9 [1.2, 8.6] | 10/7/23/287; +4.9 [1.8, 8.3] | 4/7/16/300; +2.8 [0.0, 5.8] |
| C | all | VERIFIED | 327 | 40/11/4/272; -2.1 [-4.3, 0.0] | 33/12/10/272; -0.6 [-3.4, 2.1] | 16/18/26/267; +2.4 [-1.5, 6.4] | 13/9/20/285; +3.4 [0.3, 6.7] | 11/10/13/293; +0.9 [-1.8, 4.0] |
| D | all | CF | 97 | 61/8/13/15; +5.2 [-4.1, 14.4] | 56/4/20/17; +16.5 [7.2, 25.8] | 43/3/29/22; +26.8 [16.5, 36.1] | 41/0/27/29; +27.8 [19.6, 37.1] | 37/1/25/34; +24.7 [15.5, 34.0] |
| D | all | VERIFIED | 97 | 71/4/9/13; +5.2 [-2.1, 12.4] | 62/3/17/15; +14.4 [6.2, 22.7] | 52/3/22/20; +19.6 [10.3, 28.9] | 46/0/23/28; +23.7 [15.5, 32.0] | 46/1/19/31; +18.6 [10.3, 26.8] |
| D' | all | CF | 54 | 20/3/7/24; +7.4 [-3.7, 18.5] | 13/1/12/28; +20.4 [9.3, 33.3] | 7/1/16/30; +27.8 [14.8, 40.7] | 6/0/17/31; +31.5 [20.4, 44.4] | 8/1/11/34; +18.5 [7.4, 29.6] |
| D' | all | VERIFIED | 54 | 26/1/3/24; +3.7 [-3.7, 11.1] | 16/0/11/27; +20.4 [11.1, 31.5] | 10/0/16/28; +29.6 [18.5, 40.7] | 7/1/16/30; +27.8 [14.8, 40.7] | 10/1/10/33; +16.7 [5.6, 27.8] |
<!-- END:paired_other -->

**Parts of the plan where no earlier action can have failed.**
- *Y* is the target query from a fresh reset.
- *First action* is relocation 1, or the target when L = 0. It starts from the same scene and arm pose at every height.
- *X* covers all relocations and the connector.

<!-- BEGIN:alone -->
| Tier | L | Endpoint | n | ±2.5 cm | ±5 cm | ±7.5 cm | ±10 cm | ±12.5 cm |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| A1 | all | X | 402 | 353/9/9/31; +0.0 [-2.0, 2.0] | 320/15/35/32; +5.0 [1.7, 8.2] | 273/13/68/48; +13.7 [9.5, 17.9] | 258/16/59/69; +10.7 [6.7, 14.9] | 267/27/38/70; +2.7 [-1.2, 6.7] |
| A1 | all | Y | 402 | 330/4/21/47; +4.2 [2.0, 6.7] | 298/6/50/48; +10.9 [7.5, 14.4] | 251/6/87/58; +20.1 [15.9, 24.4] | 223/16/102/61; +21.4 [16.7, 26.4] | 204/21/110/67; +22.1 [16.9, 27.1] |
| A1 | all | Y contact-free | 402 | 310/11/31/50; +5.0 [2.0, 8.2] | 278/8/67/49; +14.7 [10.7, 18.7] | 229/7/106/60; +24.6 [20.1, 29.4] | 193/15/128/66; +28.1 [23.1, 33.1] | 172/19/140/71; +30.1 [24.6, 35.3] |
| A1 | all | First action | 402 | 339/11/17/35; +1.5 [-1.0, 4.0] | 311/11/43/37; +8.0 [4.5, 11.4] | 260/9/76/57; +16.7 [12.4, 20.9] | 241/22/72/67; +12.4 [7.7, 17.2] | 258/23/47/74; +6.0 [2.0, 10.0] |
| A1 | all | First action contact-free | 402 | 328/12/25/37; +3.2 [0.5, 6.2] | 290/10/63/39; +13.2 [9.5, 17.2] | 242/7/94/59; +21.6 [17.2, 26.1] | 208/18/102/74; +20.9 [16.2, 25.9] | 222/21/82/77; +15.2 [10.4, 20.1] |
| A1 | ≥1 | X | 308 | 259/9/9/31; +0.0 [-2.6, 2.6] | 226/15/35/32; +6.5 [1.9, 11.0] | 179/13/68/48; +17.9 [12.3, 23.4] | 164/16/59/69; +14.0 [8.8, 19.5] | 173/27/38/70; +3.6 [-1.6, 8.8] |
| A1 | ≥1 | Y | 308 | 264/2/10/32; +2.6 [0.6, 4.9] | 243/3/29/33; +8.4 [5.2, 12.0] | 211/6/55/36; +15.9 [11.4, 20.5] | 185/11/71/41; +19.5 [14.3, 24.7] | 167/16/82/43; +21.4 [15.6, 27.3] |
| A1 | ≥1 | Y contact-free | 308 | 247/9/19/33; +3.2 [0.0, 6.5] | 230/5/40/33; +11.4 [7.5, 15.6] | 193/7/70/38; +20.5 [15.3, 25.6] | 161/10/92/45; +26.6 [21.1, 32.1] | 140/14/107/47; +30.2 [24.0, 36.4] |
| A1 | ≥1 | First action | 308 | 273/9/6/20; -1.0 [-3.6, 1.3] | 256/8/22/22; +4.5 [1.0, 8.1] | 220/9/44/35; +11.4 [7.1, 15.9] | 203/17/41/47; +7.8 [2.9, 12.7] | 221/18/19/50; +0.3 [-3.6, 4.2] |
| A1 | ≥1 | First action contact-free | 308 | 265/10/13/20; +1.0 [-1.9, 3.9] | 242/7/36/23; +9.4 [5.5, 13.6] | 206/7/58/37; +16.6 [11.7, 21.4] | 176/13/66/53; +17.2 [11.7, 22.4] | 190/16/49/53; +10.7 [5.5, 15.6] |
| A0 | all | X | 344 | 294/9/7/34; -0.6 [-2.9, 1.7] | 264/14/29/37; +4.4 [0.9, 8.1] | 234/12/48/50; +10.5 [6.1, 14.8] | 235/10/37/62; +7.8 [4.1, 11.6] | 227/14/32/71; +5.2 [1.5, 9.0] |
| A0 | all | Y | 344 | 285/9/13/37; +1.2 [-1.5, 3.8] | 262/6/34/42; +8.1 [4.7, 11.6] | 216/4/76/48; +20.9 [16.6, 25.6] | 200/14/80/50; +19.2 [14.0, 24.1] | 177/21/85/61; +18.6 [13.1, 24.1] |
| A0 | all | Y contact-free | 344 | 266/12/27/39; +4.4 [0.9, 7.8] | 239/9/54/42; +13.1 [8.7, 17.4] | 193/5/97/49; +26.7 [21.8, 31.7] | 184/11/94/55; +24.1 [18.9, 29.4] | 152/18/105/69; +25.3 [19.5, 31.1] |
| A0 | all | First action | 344 | 291/10/10/33; +0.0 [-2.6, 2.6] | 265/15/30/34; +4.4 [0.6, 8.1] | 232/10/50/52; +11.6 [7.3, 16.0] | 224/14/50/56; +10.5 [6.1, 15.1] | 215/14/50/65; +10.5 [6.1, 14.8] |
| A0 | all | First action contact-free | 344 | 282/11/17/34; +1.7 [-1.2, 4.7] | 248/14/47/35; +9.6 [5.2, 14.0] | 212/8/70/54; +18.0 [13.4, 22.7] | 201/10/72/61; +18.0 [13.4, 23.0] | 188/11/75/70; +18.6 [13.7, 23.5] |
| A0 | ≥1 | X | 253 | 203/9/7/34; -0.8 [-4.0, 2.0] | 173/14/29/37; +5.9 [1.2, 10.7] | 143/12/48/50; +14.2 [8.3, 19.8] | 144/10/37/62; +10.7 [5.5, 15.8] | 136/14/32/71; +7.1 [2.0, 12.3] |
| A0 | ≥1 | Y | 253 | 211/7/7/28; +0.0 [-2.8, 2.8] | 194/3/22/34; +7.5 [4.0, 11.5] | 154/3/59/37; +22.1 [17.0, 27.7] | 142/10/61/40; +20.2 [14.2, 26.1] | 125/18/64/46; +18.2 [11.5, 24.9] |
| A0 | ≥1 | Y contact-free | 253 | 193/10/20/30; +4.0 [-0.4, 8.3] | 177/6/36/34; +11.9 [7.1, 17.0] | 139/5/72/37; +26.5 [20.6, 32.4] | 132/8/69/44; +24.1 [18.2, 30.4] | 108/15/78/52; +24.9 [18.2, 31.6] |
| A0 | ≥1 | First action | 253 | 217/8/4/24; -1.6 [-4.3, 1.2] | 197/12/18/26; +2.4 [-2.0, 6.7] | 170/9/33/41; +9.5 [4.7, 14.2] | 166/10/31/46; +8.3 [3.6, 13.0] | 163/11/29/50; +7.1 [2.4, 11.9] |
| A0 | ≥1 | First action contact-free | 253 | 209/9/10/25; +0.4 [-2.8, 4.0] | 186/11/29/27; +7.1 [2.4, 11.9] | 158/8/45/42; +14.6 [9.5, 19.8] | 149/7/47/50; +15.8 [10.7, 20.9] | 144/8/48/53; +15.8 [10.3, 21.3] |
<!-- END:alone -->

<!-- BEGIN:y_by_length -->
| Tier | L | Endpoint | n | ±2.5 cm | ±5 cm | ±7.5 cm | ±10 cm | ±12.5 cm |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| A1 | 1 | Y | 36 | 31/0/4/1; +11.1 [2.8, 22.2] | 29/0/6/1; +16.7 [5.6, 30.6] | 24/0/10/2; +27.8 [13.9, 44.4] | 23/1/10/2; +25.0 [8.3, 41.7] | 23/1/9/3; +22.2 [8.3, 38.9] |
| A1 | 1 | Y contact-free | 36 | 29/0/6/1; +16.7 [5.6, 30.6] | 28/0/7/1; +19.4 [8.3, 33.3] | 20/2/12/2; +27.8 [11.1, 44.4] | 18/1/15/2; +38.9 [22.2, 58.3] | 18/1/13/4; +33.3 [16.7, 50.0] |
| A1 | 2 | Y | 94 | 87/1/1/5; +0.0 [-3.2, 3.2] | 75/1/13/5; +12.8 [6.4, 20.2] | 67/1/20/6; +20.2 [11.7, 28.7] | 57/1/29/7; +29.8 [20.2, 39.4] | 52/0/33/9; +35.1 [25.5, 44.7] |
| A1 | 2 | Y contact-free | 94 | 82/3/4/5; +1.1 [-4.3, 6.4] | 72/2/15/5; +13.8 [6.4, 22.3] | 63/1/23/7; +23.4 [14.9, 31.9] | 52/1/32/9; +33.0 [23.4, 42.6] | 44/0/41/9; +43.6 [34.0, 53.2] |
| A1 | 3 | Y | 178 | 146/1/5/26; +2.2 [-0.6, 5.1] | 139/2/10/27; +4.5 [1.1, 8.4] | 120/5/25/28; +11.2 [5.6, 17.4] | 105/9/32/32; +12.9 [6.2, 19.7] | 92/15/40/31; +14.0 [6.2, 21.9] |
| A1 | 3 | Y contact-free | 178 | 136/6/9/27; +1.7 [-2.8, 6.2] | 130/3/18/27; +8.4 [3.9, 13.5] | 110/4/35/29; +17.4 [11.2, 23.6] | 91/8/45/34; +20.8 [13.5, 28.1] | 78/13/53/34; +22.5 [14.0, 30.9] |
| A0 | 1 | Y | 28 | 22/1/3/2; +7.1 [-7.1, 21.4] | 21/0/4/3; +14.3 [3.6, 28.6] | 16/0/9/3; +32.1 [14.3, 50.0] | 16/0/9/3; +32.1 [14.3, 50.0] | 12/0/13/3; +46.4 [28.6, 64.3] |
| A0 | 1 | Y contact-free | 28 | 19/2/4/3; +7.1 [-10.7, 25.0] | 20/0/5/3; +17.9 [3.6, 32.1] | 14/2/9/3; +25.0 [3.6, 46.4] | 16/0/8/4; +28.6 [14.2, 46.4] | 10/0/15/3; +53.6 [35.7, 71.4] |
| A0 | 2 | Y | 88 | 76/3/3/6; +0.0 [-5.7, 5.7] | 74/1/5/8; +4.5 [0.0, 10.2] | 58/1/20/9; +21.6 [12.5, 30.7] | 55/3/22/8; +21.6 [11.4, 31.8] | 54/4/20/10; +18.2 [8.0, 28.4] |
| A0 | 2 | Y contact-free | 88 | 70/3/8/7; +5.7 [-1.1, 12.5] | 66/2/12/8; +11.4 [3.4, 19.3] | 51/1/27/9; +29.5 [19.3, 39.8] | 49/2/28/9; +29.5 [19.3, 39.8] | 47/2/26/13; +27.3 [17.0, 37.5] |
| A0 | 3 | Y | 137 | 113/3/1/20; -1.5 [-4.4, 1.5] | 99/2/13/23; +8.0 [2.9, 13.9] | 80/2/30/25; +20.4 [13.1, 27.7] | 71/7/30/29; +16.8 [8.8, 24.8] | 59/14/31/33; +12.4 [2.9, 21.9] |
| A0 | 3 | Y contact-free | 137 | 104/5/8/20; +2.2 [-2.9, 7.3] | 91/4/19/23; +10.9 [4.4, 17.5] | 74/2/36/25; +24.8 [16.8, 32.8] | 67/6/33/31; +19.7 [11.7, 27.7] | 51/13/37/36; +17.5 [8.0, 27.7] |
<!-- END:y_by_length -->

## 5. The −5 → −7.5 cm step

Changes between neighbouring heights, moving down. Each cell is *−lost/+gained (net)* in scenes.

<!-- BEGIN:steps -->
| Tier | Measure | +12.5→+10 | +10→+7.5 | +7.5→+5 | +5→+2.5 | +2.5→0 | 0→-2.5 | -2.5→-5 | -5→-7.5 | -7.5→-10 | -10→-12.5 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| A1 | CF | −15/+35 (+20) | −10/+38 (+28) | −16/+34 (+18) | −23/+21 (-2) | −27/+28 (+1) | −45/+22 (-23) | −80/+23 (-57) | −93/+24 (-69) | −68/+37 (-31) | −47/+48 (+1) |
| A1 | VERIFIED | −7/+29 (+22) | −5/+31 (+26) | −6/+27 (+21) | −4/+13 (+9) | −8/+15 (+7) | −30/+6 (-24) | −60/+10 (-50) | −90/+17 (-73) | −51/+28 (-23) | −40/+46 (+6) |
| A1 | First action | −5/+13 (+8) | −2/+25 (+23) | −1/+19 (+18) | −3/+5 (+2) | −3/+12 (+9) | −17/+2 (-15) | −33/+5 (-28) | −59/+6 (-53) | −31/+25 (-6) | −26/+44 (+18) |
| A1 | Y | −0/+11 (+11) | −0/+13 (+13) | −0/+10 (+10) | −0/+3 (+3) | −2/+5 (+3) | −22/+2 (-20) | −38/+8 (-30) | −60/+13 (-47) | −37/+19 (-18) | −38/+24 (-14) |
| A0 | CF | −7/+34 (+27) | −11/+24 (+13) | −14/+24 (+10) | −18/+14 (-4) | −17/+22 (+5) | −38/+26 (-12) | −72/+22 (-50) | −87/+26 (-61) | −39/+38 (-1) | −48/+22 (-26) |
| A0 | VERIFIED | −4/+28 (+24) | −6/+21 (+15) | −9/+20 (+11) | −3/+12 (+9) | −5/+12 (+7) | −20/+13 (-7) | −48/+5 (-43) | −79/+13 (-66) | −32/+32 (+0) | −35/+21 (-14) |
| A0 | First action | −2/+11 (+9) | −2/+10 (+8) | −6/+19 (+13) | −2/+8 (+6) | −2/+8 (+6) | −11/+5 (-6) | −25/+4 (-21) | −46/+8 (-38) | −25/+21 (-4) | −32/+23 (-9) |
| A0 | Y | −0/+18 (+18) | −0/+12 (+12) | −1/+5 (+4) | −0/+2 (+2) | −2/+8 (+6) | −15/+5 (-10) | −29/+3 (-26) | −55/+7 (-48) | −30/+24 (-6) | −35/+19 (-16) |
<!-- END:steps -->

This is the largest single step in both tiers. −2.5 → −5 is the second largest, so the loss is steep over 5 cm rather than a single jump.

<!-- BEGIN:step_outcomes -->
| Tier | Outcome at −5 | CF at −7.5 | with contact at −7.5 | X_FAIL at −7.5 | Y_FAIL at −7.5 | Total |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| A1 | CF | 129 | 20 | 35 | 38 | 222 |
| A1 | with contact | 9 | 9 | 12 | 5 | 35 |
| A1 | X_FAIL | 6 | 1 | 60 | 0 | 67 |
| A1 | Y_FAIL | 9 | 1 | 9 | 59 | 78 |
| A0 | CF | 105 | 20 | 28 | 39 | 192 |
| A0 | with contact | 16 | 5 | 5 | 7 | 33 |
| A0 | X_FAIL | 5 | 1 | 58 | 2 | 66 |
| A0 | Y_FAIL | 5 | 2 | 7 | 39 | 53 |
<!-- END:step_outcomes -->

<!-- BEGIN:adjacent -->
| Tier | L | Measure | n | Yes at both | Lost at −7.5 | Gained at −7.5 | No at both | Net |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| A1 | all | X | 402 | 279 | 56 | 7 | 60 | -49 |
| A1 | all | Y | 402 | 244 | 60 | 13 | 85 | -47 |
| A1 | all | VERIFIED | 402 | 167 | 90 | 17 | 128 | -73 |
| A1 | all | CF | 402 | 129 | 93 | 24 | 156 | -69 |
| A1 | all | Any executed contact | 402 | 15 | 30 | 31 | 326 | 1 |
| A1 | all | First action | 402 | 263 | 59 | 6 | 74 | -53 |
| A1 | 0 | X | 94 | 94 | 0 | 0 | 0 | 0 |
| A1 | 0 | Y | 94 | 38 | 20 | 2 | 34 | -18 |
| A1 | 0 | VERIFIED | 94 | 38 | 20 | 2 | 34 | -18 |
| A1 | 0 | CF | 94 | 31 | 20 | 5 | 38 | -15 |
| A1 | 0 | Any executed contact | 94 | 2 | 5 | 2 | 85 | -3 |
| A1 | 0 | First action | 94 | 38 | 20 | 2 | 34 | -18 |
| A1 | 1 | X | 36 | 34 | 0 | 0 | 2 | 0 |
| A1 | 1 | Y | 36 | 23 | 6 | 1 | 6 | -5 |
| A1 | 1 | VERIFIED | 36 | 21 | 6 | 1 | 8 | -5 |
| A1 | 1 | CF | 36 | 18 | 7 | 1 | 10 | -6 |
| A1 | 1 | Any executed contact | 36 | 1 | 2 | 4 | 29 | 2 |
| A1 | 1 | First action | 36 | 34 | 0 | 0 | 2 | 0 |
| A1 | 2 | X | 94 | 72 | 8 | 2 | 12 | -6 |
| A1 | 2 | Y | 94 | 64 | 12 | 4 | 14 | -8 |
| A1 | 2 | VERIFIED | 94 | 52 | 12 | 6 | 24 | -6 |
| A1 | 2 | CF | 94 | 41 | 17 | 7 | 29 | -10 |
| A1 | 2 | Any executed contact | 94 | 2 | 4 | 9 | 79 | 5 |
| A1 | 2 | First action | 94 | 77 | 7 | 1 | 9 | -6 |
| A1 | 3 | X | 178 | 79 | 48 | 5 | 46 | -43 |
| A1 | 3 | Y | 178 | 119 | 22 | 6 | 31 | -16 |
| A1 | 3 | VERIFIED | 178 | 56 | 52 | 8 | 62 | -44 |
| A1 | 3 | CF | 178 | 39 | 49 | 11 | 79 | -38 |
| A1 | 3 | Any executed contact | 178 | 10 | 19 | 16 | 133 | -3 |
| A1 | 3 | First action | 178 | 114 | 32 | 3 | 29 | -29 |
| A0 | all | X | 344 | 238 | 40 | 8 | 58 | -32 |
| A0 | all | Y | 344 | 213 | 55 | 7 | 69 | -48 |
| A0 | all | VERIFIED | 344 | 146 | 79 | 13 | 106 | -66 |
| A0 | all | CF | 344 | 105 | 87 | 26 | 126 | -61 |
| A0 | all | Any executed contact | 344 | 8 | 32 | 29 | 275 | -3 |
| A0 | all | First action | 344 | 234 | 46 | 8 | 56 | -38 |
| A0 | 0 | X | 91 | 91 | 0 | 0 | 0 | 0 |
| A0 | 0 | Y | 91 | 60 | 11 | 3 | 17 | -8 |
| A0 | 0 | VERIFIED | 91 | 60 | 11 | 3 | 17 | -8 |
| A0 | 0 | CF | 91 | 46 | 19 | 8 | 18 | -11 |
| A0 | 0 | Any executed contact | 91 | 1 | 5 | 8 | 77 | 3 |
| A0 | 0 | First action | 91 | 60 | 11 | 3 | 17 | -8 |
| A0 | 1 | X | 28 | 27 | 1 | 0 | 0 | -1 |
| A0 | 1 | Y | 28 | 15 | 6 | 1 | 6 | -5 |
| A0 | 1 | VERIFIED | 28 | 15 | 6 | 1 | 6 | -5 |
| A0 | 1 | CF | 28 | 13 | 5 | 2 | 8 | -3 |
| A0 | 1 | Any executed contact | 28 | 0 | 4 | 1 | 23 | -3 |
| A0 | 1 | First action | 28 | 27 | 1 | 0 | 0 | -1 |
| A0 | 2 | X | 88 | 65 | 11 | 3 | 9 | -8 |
| A0 | 2 | Y | 88 | 58 | 17 | 1 | 12 | -16 |
| A0 | 2 | VERIFIED | 88 | 39 | 26 | 4 | 19 | -22 |
| A0 | 2 | CF | 88 | 22 | 32 | 8 | 26 | -24 |
| A0 | 2 | Any executed contact | 88 | 5 | 8 | 9 | 66 | 1 |
| A0 | 2 | First action | 88 | 73 | 7 | 2 | 6 | -5 |
| A0 | 3 | X | 137 | 55 | 28 | 5 | 49 | -23 |
| A0 | 3 | Y | 137 | 80 | 21 | 2 | 34 | -19 |
| A0 | 3 | VERIFIED | 137 | 32 | 36 | 5 | 64 | -31 |
| A0 | 3 | CF | 137 | 24 | 31 | 8 | 74 | -23 |
| A0 | 3 | Any executed contact | 137 | 2 | 15 | 11 | 109 | -4 |
| A0 | 3 | First action | 137 | 74 | 27 | 3 | 33 | -24 |
<!-- END:adjacent -->

**Scenes VERIFIED at −5 and not at −7.5.** X and Y failures are independent, so one scene can appear with two stages.

<!-- BEGIN:lost_stages -->
| Tier | L | Stages that fail at −7.5 | Lost scenes |
| --- | --- | --- | ---: |
| A0 | 0 | Y target | 11 |
| A0 | 1 | Y target | 6 |
| A0 | 2 | X relocation 1 | 6 |
| A0 | 2 | X relocation 1 & Y target | 1 |
| A0 | 2 | X relocation 2 | 3 |
| A0 | 2 | Y target | 16 |
| A0 | 3 | X relocation 1 | 17 |
| A0 | 3 | X relocation 1 & Y target | 1 |
| A0 | 3 | X relocation 2 | 1 |
| A0 | 3 | X relocation 3 | 3 |
| A0 | 3 | X relocation 3 & Y target | 1 |
| A0 | 3 | Y target | 13 |
| A1 | 0 | Y target | 20 |
| A1 | 1 | Y target | 6 |
| A1 | 2 | X relocation 1 | 2 |
| A1 | 2 | X relocation 1 & Y target | 1 |
| A1 | 2 | X relocation 2 | 1 |
| A1 | 2 | Y target | 8 |
| A1 | 3 | X relocation 1 | 23 |
| A1 | 3 | X relocation 1 & Y target | 2 |
| A1 | 3 | X relocation 2 | 7 |
| A1 | 3 | X relocation 3 | 8 |
| A1 | 3 | X relocation 3 & Y target | 3 |
| A1 | 3 | Y target | 9 |
<!-- END:lost_stages -->

**What happened to the grasp used at −5 in each failed query.**

<!-- BEGIN:lost_summary -->
| Tier | Failed stage | Failed queries | Identical start | Same grasp history | Different history | Old grasp now: `arm_ceiling` | Old grasp now: no IK candidate | Old grasp now: other reason | Planned, failed in execution |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| A1 | X relocation 1 | 28 | 28 | 0 | 0 | 20 | 1 | 6 | 1 |
| A1 | X relocation 2 | 8 | 0 | 7 | 1 | 4 | 0 | 4 | 0 |
| A1 | X relocation 3 | 11 | 0 | 5 | 6 | 6 | 0 | 1 | 4 |
| A1 | Y target | 49 | 49 | 0 | 0 | 31 | 9 | 9 | 0 |
| A1 | all | 96 | 77 | 12 | 7 | 61 | 10 | 20 | 5 |
| A0 | X relocation 1 | 25 | 25 | 0 | 0 | 19 | 2 | 3 | 1 |
| A0 | X relocation 2 | 4 | 0 | 4 | 0 | 3 | 0 | 1 | 0 |
| A0 | X relocation 3 | 4 | 0 | 4 | 0 | 3 | 0 | 1 | 0 |
| A0 | Y target | 49 | 49 | 0 | 0 | 33 | 5 | 11 | 0 |
| A0 | all | 82 | 74 | 8 | 0 | 58 | 7 | 16 | 1 |
<!-- END:lost_summary -->

- *Same action?* L0 and L1 losses are all at the target. L3 losses are mostly at a relocation, most often the first.
- *Same grasps?* Yes where it can be tested: 77 of 96 (A1) and 74 of 82 (A0) failed queries start from the identical state. Grasp numbers mean the same azimuth and height there, because the object has not moved.
- *Same history?* For relocations 2–3, "same grasp history" means equal grasp numbers for all earlier relocations. IK branch, path and millimetre-level object shifts may still differ.

**The same comparison without selecting failures.** All queries planned at the first height:

<!-- BEGIN:fates -->
| Tier | Query | Heights | Planned at the first height | Same grasp accepted | Earlier grasp accepted | Rejected, another accepted (slab/other structure/no IK candidate/rest) | Rejected, query failed (same split) |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| A1 | First action | -5→-7.5 | 325 | 196 | 25 | 47 (26/9/1/11) | 57 (44/7/5/1) |
| A1 | Y target | -5→-7.5 | 304 | 167 | 10 | 67 (22/14/25/6) | 60 (37/4/11/8) |
| A1 | First action | 0→-12.5 | 365 | 116 | 29 | 137 (60/19/21/37) | 83 (39/10/26/8) |
| A1 | Y target | 0→-12.5 | 354 | 90 | 10 | 124 (37/14/47/26) | 130 (41/6/61/22) |
| A1 | First action | 0→+12.5 | 365 | 115 | 35 | 156 (0/106/39/11) | 59 (0/34/14/11) |
| A1 | Y target | 0→+12.5 | 354 | 99 | 17 | 197 (0/102/70/25) | 41 (0/11/24/6) |
| A0 | First action | -5→-7.5 | 282 | 182 | 23 | 32 (13/8/3/8) | 45 (34/4/3/4) |
| A0 | Y target | -5→-7.5 | 268 | 156 | 10 | 47 (19/5/14/9) | 55 (38/0/5/12) |
| A0 | First action | 0→-12.5 | 310 | 106 | 24 | 99 (33/17/12/37) | 81 (46/8/13/14) |
| A0 | Y target | 0→-12.5 | 304 | 72 | 11 | 115 (39/8/32/36) | 106 (42/5/43/16) |
| A0 | First action | 0→+12.5 | 310 | 102 | 30 | 133 (0/95/30/8) | 45 (0/21/16/8) |
| A0 | Y target | 0→+12.5 | 304 | 74 | 8 | 178 (0/105/58/15) | 44 (0/10/31/3) |
<!-- END:fates -->

**What the logs can and cannot separate**

| Can | Cannot |
|---|---|
| Which query failed, and that all 32 grasps were rejected | Whether any grasp was truly infeasible |
| The named obstacle, when the first IK branch was found and then hit something on the path | Which robot link hit it |
| Slab hits against floor-board, self and object hits on the first branch's path | Slab hits among solutions discarded inside the merged reason |
| That grasp × scene pairs newly hit the slab at −7.5 cm | Whether they would pass without the slab, or then fail another check |
| The first branch's error | How many IK branches existed, and why later branches failed |
| Approach IK, free move and carry-route failures, from the text | Whether a path error arose in approach, lift, carry, lower or retreat |

## 6. Early exits

### 6.1 Rules, traced from source

| Rule | Behaviour | Effect on the height comparison |
|---|---|---|
| First success | `query` returns the first feasible grasp in a fixed order; later grasps are not tried | Rejection counts in planned queries are censored. Only grasp 0 is always tried |
| All 32 rejected | The query fails with "no feasible side grasp" | None: every such query logged exactly 32 reasons |
| Failed relocation | X stops. Later relocations and the connector are not attempted | Censors later X stages, but cannot change the X bit |
| Connector failure | X becomes 0 | At most 3 rows per height in A1 and in A0 |
| X failure | Y still runs, from its own reset at the planned end state | Y is never censored |
| RRT cap | 5,000 iterations, for the arm's free move and for the 2-D carry route | See §6.4 |
| RRT wall limit | The 3 s and 5 s defaults in the scene file are replaced by 10⁹ s in the teacher wrapper | Never active, so outcomes do not depend on machine load |
| Phase and job wall caps | 3,600 s each | Never reached: 0 UNKNOWN rows |
| IK candidates | Sampling stops at 4 solutions clear of structure; up to 4 branches are tried, nearest to the arm first | Applies to every grasp |
| `ReachError` | Hand overlap or no carry route ends the grasp; other branches are skipped | Does not depend on the branch, so nothing is lost |
| "out of reach" when `at_ready` | Ends the grasp; other branches are skipped | **Active for first actions and Y** (below) |
| Reported reason | The text of the *first* failing branch is kept, even if later branches fail differently | All reason tables describe first branches only |

### 6.2 `at_ready`

Deviation of the arm from q_ready at the start of each planned query, read from the stored witnesses of all tiers:

<!-- BEGIN:starts -->
| Query start | Records | Min deviation from q_ready (rad) | Max deviation (rad) | Below 1e-6 (`at_ready`) |
| --- | ---: | ---: | ---: | ---: |
| connector, L0 (settled start) | 7293 | 3.90e-10 | 3.90e-10 | 7293 |
| connector, L>=1 | 17601 | 9.93e-01 | 5.31e+00 | 0 |
| first relocation | 20304 | 3.90e-10 | 3.90e-10 | 20304 |
| later relocation | 25558 | 9.92e-01 | 5.31e+00 | 0 |
| target query (Y) | 25424 | 3.33e-10 | 7.12e-10 | 25424 |
| logged dq_ready after an executed connector, L>=1 | 17600 | 7.47e-05 | 5.06e-04 | 0 |
<!-- END:starts -->

- Failed queries have no witness. For L0 the connector witness records the same settled start, and it is below the threshold for failed targets too. The other failed first and Y queries use the same reset, so `at_ready` is inferred, not measured, for them.
- The message "grasp pose … is out of reach" also triggers the rule, but only once the candidate list is used up, so nothing is lost there. The case that matters is a *path* point out of reach.
- The table counts grasps whose **first** branch ended that way. A second or third branch may also have triggered the rule. That is not logged, so these counts are lower bounds.
- **A continuous replay changes the rule.** After an executed connector the arm is 0.00007–0.0005 rad from q_ready, so a target query planned from there tries all its branches. The same query from a reset does not.
- **ikB4 does not remove this rule.** More branches are allowed, but the first out-of-reach path still ends the grasp.

<!-- BEGIN:branches -->
| Tier | h (cm) | Start | Queries | Failed | Grasps in failed | First branch out of reach on the path | Failed queries with one | Later branches' reasons not logged | Grasps at an RRT cap | Failed queries with one |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| A1 | -12.5 | ready | 710 | 242 | 7744 | 63 | 53 | 3263 | 70 | 44 |
| A1 | -12.5 | chained | 314 | 36 | 1152 | 33 | 21 | 580 | 29 | 9 |
| A1 | -7.5 | ready | 710 | 220 | 7040 | 87 | 64 | 3588 | 81 | 49 |
| A1 | -7.5 | chained | 298 | 33 | 1056 | 27 | 18 | 647 | 15 | 8 |
| A1 | -5 | ready | 710 | 139 | 4448 | 79 | 45 | 2264 | 51 | 28 |
| A1 | -5 | chained | 368 | 21 | 672 | 22 | 11 | 394 | 9 | 4 |
| A1 | 0 | ready | 710 | 69 | 2208 | 30 | 18 | 1144 | 22 | 11 |
| A1 | 0 | chained | 404 | 12 | 384 | 10 | 5 | 176 | 4 | 1 |
| A1 | +5 | ready | 710 | 84 | 2688 | 24 | 18 | 1109 | 19 | 10 |
| A1 | +5 | chained | 386 | 12 | 384 | 17 | 7 | 155 | 4 | 2 |
| A1 | +7.5 | ready | 710 | 105 | 3360 | 28 | 19 | 1241 | 19 | 11 |
| A1 | +7.5 | chained | 360 | 13 | 416 | 10 | 6 | 154 | 4 | 2 |
| A1 | +12.5 | ready | 710 | 155 | 4960 | 38 | 22 | 1413 | 20 | 11 |
| A1 | +12.5 | chained | 313 | 25 | 800 | 20 | 12 | 236 | 5 | 5 |
| A0 | -12.5 | ready | 597 | 222 | 7104 | 81 | 55 | 3159 | 58 | 32 |
| A0 | -12.5 | chained | 211 | 20 | 640 | 18 | 10 | 337 | 27 | 6 |
| A0 | -7.5 | ready | 597 | 197 | 6304 | 92 | 65 | 3295 | 74 | 37 |
| A0 | -7.5 | chained | 221 | 23 | 736 | 25 | 14 | 431 | 10 | 5 |
| A0 | -5 | ready | 597 | 118 | 3776 | 63 | 32 | 2035 | 49 | 24 |
| A0 | -5 | chained | 270 | 20 | 640 | 24 | 15 | 375 | 6 | 3 |
| A0 | 0 | ready | 597 | 65 | 2080 | 24 | 14 | 1065 | 18 | 7 |
| A0 | 0 | chained | 304 | 9 | 288 | 5 | 3 | 161 | 6 | 2 |
| A0 | +5 | ready | 597 | 82 | 2624 | 18 | 15 | 1088 | 16 | 6 |
| A0 | +5 | chained | 291 | 9 | 288 | 1 | 1 | 132 | 2 | 2 |
| A0 | +7.5 | ready | 597 | 102 | 3264 | 30 | 22 | 1184 | 25 | 11 |
| A0 | +7.5 | chained | 268 | 7 | 224 | 1 | 1 | 89 | 1 | 1 |
| A0 | +12.5 | ready | 597 | 143 | 4576 | 36 | 20 | 1258 | 26 | 14 |
| A0 | +12.5 | chained | 240 | 21 | 672 | 18 | 12 | 198 | 2 | 2 |
<!-- END:branches -->

### 6.3 Queries reaching each stage

*Required* = plans that contain the stage. *Censored* = required but not attempted, because an earlier X stage failed. Required = attempted + censored holds in every line, and the code enforces it. Failure rates are conditional on being attempted. All 11 heights are in `stages.csv`.

<!-- BEGIN:stages -->
| Tier | h (cm) | Stage | Required | Attempted | Censored | OK | All 32 grasps rejected | Grasp slipped | Executed, not verified | RRT cap | Start in collision | Fail % of attempted |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| A1 | -12.5 | X relocation 1 | 308 | 308 | 0 | 239 | 65 | 1 | 3 | 0 | 0 | 22.4 |
| A1 | -12.5 | X relocation 2 | 272 | 203 | 69 | 184 | 17 | 0 | 2 | 0 | 0 | 9.4 |
| A1 | -12.5 | X relocation 3 | 178 | 111 | 67 | 92 | 19 | 0 | 0 | 0 | 0 | 17.1 |
| A1 | -12.5 | X connector | 402 | 295 | 107 | 294 | 0 | 0 | 0 | 1 | 0 | 0.3 |
| A1 | -12.5 | Y target | 402 | 402 | 0 | 225 | 177 | 0 | 0 | 0 | 0 | 44.0 |
| A1 | -7.5 | X relocation 1 | 308 | 308 | 0 | 229 | 75 | 0 | 4 | 0 | 0 | 25.6 |
| A1 | -7.5 | X relocation 2 | 272 | 195 | 77 | 177 | 18 | 0 | 0 | 0 | 0 | 9.2 |
| A1 | -7.5 | X relocation 3 | 178 | 103 | 75 | 84 | 15 | 0 | 4 | 0 | 0 | 18.4 |
| A1 | -7.5 | X connector | 402 | 286 | 116 | 286 | 0 | 0 | 0 | 0 | 0 | 0.0 |
| A1 | -7.5 | Y target | 402 | 402 | 0 | 257 | 145 | 0 | 0 | 0 | 0 | 36.1 |
| A1 | -5 | X relocation 1 | 308 | 308 | 0 | 264 | 41 | 0 | 3 | 0 | 0 | 14.3 |
| A1 | -5 | X relocation 2 | 272 | 230 | 42 | 218 | 11 | 0 | 1 | 0 | 0 | 5.2 |
| A1 | -5 | X relocation 3 | 178 | 138 | 40 | 128 | 10 | 0 | 0 | 0 | 0 | 7.2 |
| A1 | -5 | X connector | 402 | 336 | 66 | 335 | 0 | 0 | 0 | 1 | 0 | 0.3 |
| A1 | -5 | Y target | 402 | 402 | 0 | 304 | 98 | 0 | 0 | 0 | 0 | 24.4 |
| A1 | 0 | X relocation 1 | 308 | 308 | 0 | 287 | 21 | 0 | 0 | 0 | 0 | 6.8 |
| A1 | 0 | X relocation 2 | 272 | 251 | 21 | 243 | 6 | 0 | 2 | 0 | 0 | 3.2 |
| A1 | 0 | X relocation 3 | 178 | 153 | 25 | 147 | 6 | 0 | 0 | 0 | 0 | 3.9 |
| A1 | 0 | X connector | 402 | 367 | 35 | 366 | 0 | 0 | 0 | 1 | 0 | 0.3 |
| A1 | 0 | Y target | 402 | 402 | 0 | 354 | 48 | 0 | 0 | 0 | 0 | 11.9 |
| A1 | +7.5 | X relocation 1 | 308 | 308 | 0 | 264 | 41 | 0 | 3 | 0 | 0 | 14.3 |
| A1 | +7.5 | X relocation 2 | 272 | 228 | 44 | 217 | 8 | 0 | 3 | 0 | 0 | 4.8 |
| A1 | +7.5 | X relocation 3 | 178 | 132 | 46 | 126 | 5 | 0 | 1 | 0 | 0 | 4.5 |
| A1 | +7.5 | X connector | 402 | 341 | 61 | 341 | 0 | 0 | 0 | 0 | 0 | 0.0 |
| A1 | +7.5 | Y target | 402 | 402 | 0 | 338 | 64 | 0 | 0 | 0 | 0 | 15.9 |
| A1 | +12.5 | X relocation 1 | 308 | 308 | 0 | 240 | 67 | 0 | 1 | 0 | 0 | 22.1 |
| A1 | +12.5 | X relocation 2 | 272 | 206 | 66 | 187 | 16 | 0 | 3 | 0 | 0 | 9.2 |
| A1 | +12.5 | X relocation 3 | 178 | 107 | 71 | 98 | 9 | 0 | 0 | 0 | 0 | 8.4 |
| A1 | +12.5 | X connector | 402 | 306 | 96 | 305 | 0 | 0 | 0 | 1 | 0 | 0.3 |
| A1 | +12.5 | Y target | 402 | 402 | 0 | 314 | 88 | 0 | 0 | 0 | 0 | 21.9 |
| A0 | -12.5 | X relocation 1 | 253 | 253 | 0 | 174 | 76 | 0 | 3 | 0 | 0 | 31.2 |
| A0 | -12.5 | X relocation 2 | 225 | 148 | 77 | 129 | 17 | 1 | 1 | 0 | 0 | 12.8 |
| A0 | -12.5 | X relocation 3 | 137 | 63 | 74 | 60 | 3 | 0 | 0 | 0 | 0 | 4.8 |
| A0 | -12.5 | X connector | 344 | 243 | 101 | 241 | 0 | 0 | 0 | 2 | 0 | 0.8 |
| A0 | -12.5 | Y target | 344 | 344 | 0 | 198 | 146 | 0 | 0 | 0 | 0 | 42.4 |
| A0 | -7.5 | X relocation 1 | 253 | 253 | 0 | 179 | 73 | 0 | 1 | 0 | 0 | 29.2 |
| A0 | -7.5 | X relocation 2 | 225 | 152 | 73 | 137 | 15 | 0 | 0 | 0 | 0 | 9.9 |
| A0 | -7.5 | X relocation 3 | 137 | 69 | 68 | 60 | 8 | 0 | 1 | 0 | 0 | 13.0 |
| A0 | -7.5 | X connector | 344 | 246 | 98 | 246 | 0 | 0 | 0 | 0 | 0 | 0.0 |
| A0 | -7.5 | Y target | 344 | 344 | 0 | 220 | 124 | 0 | 0 | 0 | 0 | 36.0 |
| A0 | -5 | X relocation 1 | 253 | 253 | 0 | 209 | 42 | 0 | 2 | 0 | 0 | 17.4 |
| A0 | -5 | X relocation 2 | 225 | 181 | 44 | 165 | 16 | 0 | 0 | 0 | 0 | 8.8 |
| A0 | -5 | X relocation 3 | 137 | 89 | 48 | 84 | 4 | 0 | 1 | 0 | 0 | 5.6 |
| A0 | -5 | X connector | 344 | 279 | 65 | 278 | 0 | 0 | 0 | 1 | 0 | 0.4 |
| A0 | -5 | Y target | 344 | 344 | 0 | 268 | 76 | 0 | 0 | 0 | 0 | 22.1 |
| A0 | 0 | X relocation 1 | 253 | 253 | 0 | 225 | 25 | 0 | 3 | 0 | 0 | 11.1 |
| A0 | 0 | X relocation 2 | 225 | 197 | 28 | 185 | 9 | 0 | 3 | 0 | 0 | 6.1 |
| A0 | 0 | X relocation 3 | 137 | 107 | 30 | 106 | 0 | 0 | 1 | 0 | 0 | 0.9 |
| A0 | 0 | X connector | 344 | 303 | 41 | 302 | 0 | 0 | 0 | 0 | 1 | 0.3 |
| A0 | 0 | Y target | 344 | 344 | 0 | 304 | 40 | 0 | 0 | 0 | 0 | 11.6 |
| A0 | +7.5 | X relocation 1 | 253 | 253 | 0 | 203 | 50 | 0 | 0 | 0 | 0 | 19.8 |
| A0 | +7.5 | X relocation 2 | 225 | 176 | 49 | 168 | 7 | 0 | 1 | 0 | 0 | 4.5 |
| A0 | +7.5 | X relocation 3 | 137 | 92 | 45 | 90 | 0 | 0 | 2 | 0 | 0 | 2.2 |
| A0 | +7.5 | X connector | 344 | 284 | 60 | 282 | 0 | 0 | 0 | 2 | 0 | 0.7 |
| A0 | +7.5 | Y target | 344 | 344 | 0 | 292 | 52 | 0 | 0 | 0 | 0 | 15.1 |
| A0 | +12.5 | X relocation 1 | 253 | 253 | 0 | 192 | 61 | 0 | 0 | 0 | 0 | 24.1 |
| A0 | +12.5 | X relocation 2 | 225 | 165 | 60 | 147 | 17 | 0 | 1 | 0 | 0 | 10.9 |
| A0 | +12.5 | X relocation 3 | 137 | 75 | 62 | 70 | 4 | 0 | 1 | 0 | 0 | 6.7 |
| A0 | +12.5 | X connector | 344 | 260 | 84 | 259 | 0 | 0 | 1 | 0 | 0 | 0.4 |
| A0 | +12.5 | Y target | 344 | 344 | 0 | 262 | 82 | 0 | 0 | 0 | 0 | 23.8 |
<!-- END:stages -->

**Later actions with a matched prefix.** Both heights reached the action, with the same object and destination (always true for a fixed plan) and equal grasp numbers for all earlier relocations. These pairs are selected on earlier success at both heights, so they are easier than average and few. They show no clear low/high difference at ±12.5 cm.

<!-- BEGIN:later -->
| Tier | Lower h | Higher h | Stage | Required | Reached at both | Prefix matched | Both OK | Only lower | Only higher | Neither |
| --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| A1 | -12.5 | +12.5 | X relocation 2 | 272 | 187 | 71 | 58 | 5 | 5 | 3 |
| A1 | -12.5 | +12.5 | X relocation 3 | 178 | 89 | 20 | 15 | 0 | 0 | 5 |
| A1 | -12.5 | +12.5 | X connector | 308 | 175 | 33 | 33 | 0 | 0 | 0 |
| A1 | -12.5 | 0 | X relocation 2 | 272 | 202 | 78 | 73 | 0 | 5 | 0 |
| A1 | -12.5 | 0 | X relocation 3 | 178 | 109 | 18 | 18 | 0 | 0 | 0 |
| A1 | -12.5 | 0 | X connector | 308 | 199 | 45 | 45 | 0 | 0 | 0 |
| A1 | 0 | +12.5 | X relocation 2 | 272 | 206 | 79 | 71 | 6 | 1 | 1 |
| A1 | 0 | +12.5 | X relocation 3 | 178 | 105 | 36 | 33 | 0 | 0 | 3 |
| A1 | 0 | +12.5 | X connector | 308 | 209 | 47 | 47 | 0 | 0 | 0 |
| A1 | -7.5 | -5 | X relocation 2 | 272 | 191 | 141 | 130 | 1 | 7 | 3 |
| A1 | -7.5 | -5 | X relocation 3 | 178 | 99 | 61 | 52 | 1 | 5 | 3 |
| A1 | -7.5 | -5 | X connector | 308 | 185 | 111 | 111 | 0 | 0 | 0 |
| A0 | -12.5 | +12.5 | X relocation 2 | 225 | 137 | 64 | 53 | 1 | 5 | 5 |
| A0 | -12.5 | +12.5 | X relocation 3 | 137 | 56 | 15 | 15 | 0 | 0 | 0 |
| A0 | -12.5 | +12.5 | X connector | 253 | 139 | 26 | 26 | 0 | 0 | 0 |
| A0 | -12.5 | 0 | X relocation 2 | 225 | 144 | 65 | 55 | 1 | 6 | 3 |
| A0 | -12.5 | 0 | X relocation 3 | 137 | 61 | 17 | 16 | 0 | 1 | 0 |
| A0 | -12.5 | 0 | X connector | 253 | 147 | 36 | 36 | 0 | 0 | 0 |
| A0 | 0 | +12.5 | X relocation 2 | 225 | 162 | 69 | 62 | 2 | 1 | 4 |
| A0 | 0 | +12.5 | X relocation 3 | 137 | 73 | 25 | 25 | 0 | 0 | 0 |
| A0 | 0 | +12.5 | X connector | 253 | 164 | 46 | 45 | 0 | 1 | 0 |
| A0 | -7.5 | -5 | X relocation 2 | 225 | 147 | 115 | 102 | 3 | 5 | 5 |
| A0 | -7.5 | -5 | X relocation 3 | 137 | 65 | 46 | 39 | 1 | 5 | 1 |
| A0 | -7.5 | -5 | X connector | 253 | 148 | 83 | 82 | 1 | 0 | 0 |
<!-- END:later -->

### 6.4 Search caps

On A1, 44 of 242 failed first/target queries at −12.5 cm, 49 of 220 at −7.5 cm, 11 of 69 at nominal and 11 of 155 at +12.5 cm contain at least one grasp whose first branch hit an RRT cap. Most are carry-route caps; the free-move share rises below nominal. The other grasps of those queries failed for other reasons.

### 6.5 Attempts and cost (A1)

- The log has CPU time per row and wall time per phase (X, Y). It has **no** per-query, per-grasp or per-check timing. `Y phase` is a single query plus its execution and scene build. `X phase` covers all relocations and the connector.
- Failed queries try 32 grasps, except the few that planned and then failed in execution.
- −12.5 cm has the highest median CPU in every outcome class, compared with nominal and +12.5 cm. Under an equal-CPU rule, the same budget buys fewer attempts there.

<!-- BEGIN:timing -->
| Stage | Outcome | Quantity (median / mean / max) | −12.5 | −7.5 | −5 | 0 | +12.5 |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| row | CF | cpu_s | 18.29 / 24.4 / 109.99 (n=123) | 14.21 / 19.23 / 76.82 (n=153) | 12.7 / 15.15 / 53.6 (n=222) | 11.16 / 12.55 / 74.25 (n=302) | 14.11 / 15.88 / 62.83 (n=237) |
| row | with contact | cpu_s | 23.96 / 25.05 / 66.36 (n=44) | 18.39 / 20.69 / 58.5 (n=31) | 15.83 / 16.64 / 52.7 (n=35) | 14.65 / 17.22 / 42.09 (n=29) | 19.25 / 20.84 / 33.35 (n=9) |
| row | X_FAIL | cpu_s | 36.02 / 42.77 / 119.69 (n=108) | 38.4 / 42.04 / 115.24 (n=116) | 35.91 / 39.94 / 94.77 (n=67) | 32.04 / 32.66 / 64.68 (n=36) | 30.28 / 34.52 / 88.6 (n=97) |
| row | Y_FAIL | cpu_s | 29.25 / 30.79 / 74.35 (n=127) | 26.97 / 28.36 / 77.95 (n=102) | 29.19 / 30.06 / 66.17 (n=78) | 25.38 / 27.17 / 67.02 (n=35) | 20.23 / 23.11 / 66.46 (n=59) |
| X phase | ok | wall_s | 15.68 / 19.66 / 107.49 (n=200) | 9.04 / 14.29 / 72.53 (n=192) | 10.18 / 12.58 / 47.59 (n=241) | 9.15 / 10.44 / 56.89 (n=272) | 10.96 / 12.38 / 49.86 (n=211) |
| X phase | failed | wall_s | 21.66 / 30.57 / 111.92 (n=108) | 27.61 / 30.66 / 86.05 (n=116) | 26.53 / 29.5 / 88.05 (n=67) | 22.67 / 23.79 / 56.21 (n=36) | 18.99 / 24.54 / 79.59 (n=97) |
| Y phase | ok | wall_s | 6.07 / 8.11 / 31.84 (n=225) | 4.69 / 7.18 / 35.17 (n=257) | 4.34 / 5.65 / 40.89 (n=304) | 3.6 / 4.81 / 33.57 (n=354) | 6.53 / 7.06 / 25.42 (n=314) |
| Y phase | failed | wall_s | 16.33 / 19.39 / 62.78 (n=177) | 19.7 / 21.12 / 59.14 (n=145) | 20.75 / 21.38 / 43.73 (n=98) | 15.99 / 18.19 / 37.28 (n=48) | 12.39 / 14.88 / 40.36 (n=88) |
| X relocation 1 | ok | tried_grasps | 3.0 / 8.08 / 26 (n=239) | 2.0 / 3.91 / 23 (n=229) | 2.0 / 3.38 / 22 (n=264) | 2.0 / 3.65 / 23 (n=287) | 3.0 / 7.86 / 24 (n=240) |
| X relocation 1 | failed | tried_grasps | 32.0 / 30.42 / 32 (n=69) | 32.0 / 30.47 / 32 (n=79) | 32.0 / 29.95 / 32 (n=44) | 32.0 / 32.0 / 32 (n=21) | 32.0 / 31.56 / 32 (n=68) |
| X relocation 2 | ok | tried_grasps | 1.5 / 3.67 / 22 (n=184) | 1.0 / 2.38 / 24 (n=177) | 1.0 / 1.98 / 20 (n=218) | 1.0 / 1.95 / 19 (n=243) | 1.0 / 2.83 / 20 (n=187) |
| X relocation 2 | failed | tried_grasps | 32.0 / 28.84 / 32 (n=19) | 32.0 / 32.0 / 32 (n=18) | 32.0 / 29.42 / 32 (n=12) | 32.0 / 24.25 / 32 (n=8) | 32.0 / 27.16 / 32 (n=19) |
| X relocation 3 | ok | tried_grasps | 2.5 / 6.7 / 23 (n=92) | 1.0 / 5.21 / 21 (n=84) | 1.0 / 2.93 / 18 (n=128) | 1.0 / 2.03 / 18 (n=147) | 2.0 / 5.45 / 22 (n=98) |
| X relocation 3 | failed | tried_grasps | 32.0 / 32.0 / 32 (n=19) | 32.0 / 25.89 / 32 (n=19) | 32.0 / 32.0 / 32 (n=10) | 32.0 / 32.0 / 32 (n=6) | 32.0 / 32.0 / 32 (n=9) |
| Y target | ok | tried_grasps | 6.0 / 9.03 / 24 (n=225) | 3.0 / 6.65 / 24 (n=257) | 2.0 / 3.97 / 24 (n=304) | 2.0 / 3.52 / 25 (n=354) | 6.0 / 9.97 / 24 (n=314) |
| Y target | failed | tried_grasps | 32.0 / 32.0 / 32 (n=177) | 32.0 / 32.0 / 32 (n=145) | 32.0 / 32.0 / 32 (n=98) | 32.0 / 32.0 / 32 (n=48) | 32.0 / 32.0 / 32 (n=88) |
<!-- END:timing -->

## 7. Reason inventory

**Where P3 kept only a summary**

| Field | Content |
|---|---|
| `x_fail.reason`, `y_fail.reason` | "no feasible side grasp" for almost every failure |
| `grasps[].blocked` | Counts per reason class; geometry names and coordinates are dropped |
| `steps[].grasp_reasons` (failed queries only) | Text cut at 90 characters |
| P3-V1 figures | Slab hits are grouped with the floor board as "shelf board", so a planner-only constraint looks physical |

**Where raw evidence exists**

| Field | Content |
|---|---|
| `steps[].raw_grasp_reasons` | Full first-branch text for every grasp tried, with geometry names and the hand position |
| `contact_audit` | Every robot–shelf, robot–object and handled–other contact pair with its maximum depth, per executed action |
| Witness files | Joint paths, phases and carry route of planned queries only |

No raw reason is cut. The 90-character cut only affects the summary copy:

<!-- BEGIN:truncation -->
| Reason kind (all tiers, 11 heights) | Logged reasons | Longer than 90 characters | Class lost by truncation |
| --- | ---: | ---: | ---: |
| FEASIBLE | 71286 | 0 | 0 |
| NO_IK_CANDIDATE | 362120 | 181183 | 0 |
| CHAIN_REACH | 12885 | 0 | 0 |
| CHAIN_JUMP | 7042 | 0 | 0 |
| HIT_STRUCTURE | 78339 | 0 | 0 |
| HIT_SELF | 3581 | 0 | 0 |
| HIT_OBJECT | 274353 | 4540 | 125 |
| OVERLAP_START | 5745 | 0 | 0 |
| OVERLAP_GOAL | 55582 | 0 | 0 |
| CARRY_RRT_CAP | 5106 | 0 | 0 |
| FREE_START_HIT | 104 | 0 | 0 |
| FREE_GOAL_HIT | 2 | 0 | 0 |
| FREE_RRT_CAP | 1890 | 0 | 0 |
<!-- END:truncation -->

**Merged reason and slab, all queries.**

<!-- BEGIN:merged -->
| Tier | h (cm) | Failed queries | Grasps in them | Merged reason | Queries with all 32 merged | Grasps naming the slab | Failed queries naming the slab | Planned queries | Rejected grasps in them | Merged reason | Planned queries naming the slab |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| A1 | -12.5 | 278 | 8896 | 4363 (49.0%) | 0 | 625 (7.0%) | 195 (70.1%) | 746 | 4531 | 1742 (38.4%) | 230 (30.8%) |
| A1 | -10 | 284 | 9088 | 4016 (44.2%) | 0 | 787 (8.7%) | 209 (73.6%) | 708 | 3343 | 1256 (37.6%) | 169 (23.9%) |
| A1 | -7.5 | 253 | 8096 | 3093 (38.2%) | 0 | 753 (9.3%) | 195 (77.1%) | 755 | 2727 | 993 (36.4%) | 144 (19.1%) |
| A1 | -5 | 160 | 5120 | 1836 (35.9%) | 0 | 406 (7.9%) | 109 (68.1%) | 918 | 1993 | 406 (20.4%) | 70 (7.6%) |
| A1 | -2.5 | 104 | 3328 | 1125 (33.8%) | 0 | 141 (4.2%) | 45 (43.3%) | 1002 | 1863 | 267 (14.3%) | 27 (2.7%) |
| A1 | 0 | 81 | 2592 | 872 (33.6%) | 0 | 18 (0.7%) | 13 (16.0%) | 1033 | 2035 | 361 (17.7%) | 6 (0.6%) |
| A1 | +2.5 | 88 | 2816 | 1138 (40.4%) | 0 | 15 (0.5%) | 11 (12.5%) | 1015 | 2676 | 778 (29.1%) | 4 (0.4%) |
| A1 | +5 | 96 | 3072 | 1415 (46.1%) | 0 | 7 (0.2%) | 5 (5.2%) | 1000 | 3600 | 1444 (40.1%) | 4 (0.4%) |
| A1 | +7.5 | 118 | 3776 | 1973 (52.3%) | 0 | 8 (0.2%) | 6 (5.1%) | 952 | 4142 | 2002 (48.3%) | 5 (0.5%) |
| A1 | +10 | 154 | 4928 | 2834 (57.5%) | 0 | 10 (0.2%) | 8 (5.2%) | 879 | 4780 | 2625 (54.9%) | 3 (0.3%) |
| A1 | +12.5 | 180 | 5760 | 3596 (62.4%) | 0 | 19 (0.3%) | 17 (9.4%) | 843 | 5244 | 3149 (60.0%) | 17 (2.0%) |
| A0 | -12.5 | 242 | 7744 | 3616 (46.7%) | 0 | 592 (7.6%) | 169 (69.8%) | 566 | 3083 | 1173 (38.0%) | 166 (29.3%) |
| A0 | -10 | 228 | 7296 | 3032 (41.6%) | 0 | 666 (9.1%) | 178 (78.1%) | 586 | 2811 | 1056 (37.6%) | 148 (25.3%) |
| A0 | -7.5 | 220 | 7040 | 2546 (36.2%) | 0 | 689 (9.8%) | 171 (77.7%) | 598 | 1882 | 611 (32.5%) | 102 (17.1%) |
| A0 | -5 | 138 | 4416 | 1490 (33.7%) | 0 | 323 (7.3%) | 91 (65.9%) | 729 | 1635 | 307 (18.8%) | 74 (10.2%) |
| A0 | -2.5 | 88 | 2816 | 940 (33.4%) | 0 | 107 (3.8%) | 31 (35.2%) | 809 | 1467 | 133 (9.1%) | 18 (2.2%) |
| A0 | 0 | 74 | 2368 | 818 (34.5%) | 0 | 6 (0.3%) | 5 (6.8%) | 827 | 1671 | 281 (16.8%) | 8 (1.0%) |
| A0 | +2.5 | 85 | 2720 | 1088 (40.0%) | 0 | 6 (0.2%) | 6 (7.1%) | 808 | 1993 | 509 (25.5%) | 4 (0.5%) |
| A0 | +5 | 91 | 2912 | 1356 (46.6%) | 0 | 4 (0.1%) | 4 (4.4%) | 797 | 2658 | 983 (37.0%) | 3 (0.4%) |
| A0 | +7.5 | 109 | 3488 | 1814 (52.0%) | 0 | 2 (0.1%) | 2 (1.8%) | 756 | 3255 | 1540 (47.3%) | 7 (0.9%) |
| A0 | +10 | 133 | 4256 | 2434 (57.2%) | 0 | 3 (0.1%) | 3 (2.3%) | 716 | 3711 | 2051 (55.3%) | 3 (0.4%) |
| A0 | +12.5 | 164 | 5248 | 3293 (62.7%) | 0 | 11 (0.2%) | 10 (6.1%) | 673 | 4212 | 2542 (60.4%) | 22 (3.3%) |
<!-- END:merged -->

**Grasp 0 of the target query.** It is tried in every query, so this table has no first-success censoring. The slab and the merged reason grow below nominal, and self-collision appears at −12.5 cm. Above nominal the floor board grows first, and the merged reason follows at +12.5 cm.

<!-- BEGIN:first_grasp -->
| Tier | h (cm) | Queries | Feasible | No IK candidate | `arm_ceiling` | Other structure | Self | Object | Chain out of reach | IK jump | Hand overlap | Other |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| A1 | -12.5 | 402 | 55 | 140 | 30 | 14 | 37 | 78 | 11 | 5 | 26 | 6 |
| A1 | -10 | 402 | 83 | 96 | 38 | 15 | 2 | 101 | 6 | 1 | 55 | 5 |
| A1 | -7.5 | 402 | 98 | 56 | 29 | 22 | 2 | 127 | 4 | 1 | 59 | 4 |
| A1 | -5 | 402 | 120 | 19 | 18 | 16 | 0 | 141 | 7 | 23 | 52 | 6 |
| A1 | -2.5 | 402 | 128 | 0 | 5 | 20 | 0 | 158 | 14 | 27 | 46 | 4 |
| A1 | 0 | 402 | 142 | 0 | 4 | 21 | 0 | 161 | 14 | 9 | 48 | 3 |
| A1 | +2.5 | 402 | 144 | 0 | 2 | 33 | 0 | 158 | 14 | 1 | 49 | 1 |
| A1 | +5 | 402 | 118 | 0 | 0 | 75 | 0 | 155 | 1 | 5 | 48 | 0 |
| A1 | +7.5 | 402 | 88 | 3 | 1 | 106 | 0 | 150 | 5 | 2 | 46 | 1 |
| A1 | +10 | 402 | 49 | 11 | 0 | 124 | 0 | 151 | 6 | 23 | 36 | 2 |
| A1 | +12.5 | 402 | 41 | 78 | 0 | 104 | 0 | 126 | 7 | 10 | 34 | 2 |
| A0 | -12.5 | 344 | 53 | 94 | 34 | 6 | 42 | 73 | 7 | 6 | 26 | 3 |
| A0 | -10 | 344 | 75 | 74 | 32 | 13 | 1 | 94 | 1 | 2 | 51 | 1 |
| A0 | -7.5 | 344 | 92 | 46 | 24 | 13 | 0 | 109 | 2 | 2 | 53 | 3 |
| A0 | -5 | 344 | 106 | 9 | 21 | 12 | 0 | 121 | 7 | 17 | 48 | 3 |
| A0 | -2.5 | 344 | 106 | 1 | 2 | 21 | 0 | 131 | 16 | 24 | 40 | 3 |
| A0 | 0 | 344 | 135 | 1 | 2 | 16 | 0 | 128 | 14 | 8 | 39 | 1 |
| A0 | +2.5 | 344 | 128 | 0 | 1 | 30 | 0 | 125 | 15 | 2 | 42 | 1 |
| A0 | +5 | 344 | 109 | 0 | 0 | 68 | 0 | 124 | 1 | 1 | 41 | 0 |
| A0 | +7.5 | 344 | 77 | 8 | 0 | 86 | 0 | 123 | 5 | 4 | 39 | 2 |
| A0 | +10 | 344 | 36 | 18 | 0 | 107 | 0 | 122 | 3 | 20 | 36 | 2 |
| A0 | +12.5 | 344 | 30 | 69 | 0 | 94 | 0 | 100 | 6 | 3 | 39 | 3 |
<!-- END:first_grasp -->

**What the IK pass adds.** Failed rows were re-run with ikB4 and VERIFIED rows with IK seed 11, so the two columns are one-sided and must not be added into a rate.
- With ikB4, about 78% of the merged grasps in A1's failed first/target queries at −12.5 cm stay merged. The rest get an IK solution, but only 22 grasps become feasible; most then fail another check.
- ikB4 turned 40 of A1's 235 failed rows at −12.5 cm into VERIFIED. If it lost none of the 167 passes (not tested here), VERIFIED would rise from 167 to 207, against 246 at +12.5 cm with the default budget. A gap would remain. This is an inference, and Experiment A tests it directly.
- Seed 11 loses 24 of A1's 167 VERIFIED rows at −12.5 cm, so single-seed outcomes are noisy there.

<!-- BEGIN:ik -->
| Tier | h (cm) | Failed rows re-run with ikB4 | Now VERIFIED | VERIFIED rows re-run with IK seed 11 | Now failed | First/target queries now planned | Merged grasps still merged | Merged grasps now feasible | Path out-of-reach grasps unchanged |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| A1 | -12.5 | 235 | 40 (32 CF) | 167 | 24 | 45/242 | 2723/3499 | 22 | 39/52 |
| A1 | -10 | 241 | 53 (43 CF) | 161 | 17 | 59/251 | 2445/3119 | 20 | 44/64 |
| A1 | -7.5 | 218 | 48 (34 CF) | 184 | 17 | 56/220 | 1917/2342 | 11 | 56/76 |
| A0 | -12.5 | 199 | 30 (24 CF) | 145 | 21 | 42/222 | 2300/2979 | 14 | 46/70 |
| A0 | -10 | 185 | 29 (20 CF) | 159 | 19 | 40/207 | 1863/2418 | 13 | 49/69 |
| A0 | -7.5 | 185 | 40 (30 CF) | 159 | 19 | 44/197 | 1563/1943 | 12 | 63/79 |
<!-- END:ik -->

**Contacts in VERIFIED rows, by pair type.** One row may appear in several lines.

<!-- BEGIN:contacts -->
| Tier | h (cm) | Group | Pair | VERIFIED rows with it | VERIFIED rows | Median depth (mm) | Max depth (mm) |
| --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| A1 | -12.5 | robot_shelf | back_wall / finger pad | 1 | 167 | 0.012 | 0.012 |
| A1 | -12.5 | robot_shelf | ceiling / finger pad | 41 | 167 | 0.104 | 2.483 |
| A1 | -12.5 | robot_shelf | ceiling / other hand/arm geom | 8 | 167 | 0.986 | 5.783 |
| A1 | -12.5 | robot_shelf | finger pad / floor_board | 4 | 167 | 0.072 | 0.371 |
| A1 | -10 | robot_shelf | back_wall / finger pad | 1 | 161 | 0.006 | 0.006 |
| A1 | -10 | robot_shelf | ceiling / finger pad | 38 | 161 | 0.058 | 1.365 |
| A1 | -10 | robot_shelf | ceiling / other hand/arm geom | 5 | 161 | 1.746 | 5.618 |
| A1 | -10 | robot_shelf | finger pad / floor_board | 1 | 161 | 0.41 | 0.41 |
| A1 | -7.5 | robot_shelf | base / finger pad | 1 | 184 | 0.155 | 0.168 |
| A1 | -7.5 | robot_shelf | ceiling / finger pad | 28 | 184 | 0.048 | 0.779 |
| A1 | -7.5 | robot_shelf | ceiling / other hand/arm geom | 4 | 184 | 0.278 | 5.191 |
| A1 | -7.5 | robot_shelf | finger pad / floor_board | 4 | 184 | 0.105 | 0.174 |
| A1 | -5 | robot_shelf | ceiling / finger pad | 32 | 257 | 0.051 | 0.568 |
| A1 | -5 | robot_shelf | finger pad / floor_board | 4 | 257 | 0.044 | 0.085 |
| A1 | -2.5 | robot_shelf | ceiling / finger pad | 18 | 307 | 0.058 | 0.532 |
| A1 | -2.5 | robot_shelf | ceiling / other hand/arm geom | 1 | 307 | 1.028 | 2.0 |
| A1 | -2.5 | robot_shelf | finger pad / floor_board | 14 | 307 | 0.083 | 0.451 |
| A1 | 0 | robot_shelf | base / finger pad | 1 | 331 | 0.201 | 0.201 |
| A1 | 0 | robot_shelf | ceiling / finger pad | 15 | 331 | 0.026 | 0.276 |
| A1 | 0 | robot_shelf | finger pad / floor_board | 14 | 331 | 0.123 | 0.364 |
| A1 | +2.5 | robot_shelf | ceiling / finger pad | 8 | 324 | 0.028 | 0.087 |
| A1 | +2.5 | robot_shelf | finger pad / floor_board | 16 | 324 | 0.072 | 0.246 |
| A1 | +5 | robot_shelf | ceiling / finger pad | 1 | 315 | 0.005 | 0.005 |
| A1 | +5 | robot_shelf | finger pad / floor_board | 11 | 315 | 0.093 | 0.766 |
| A1 | +7.5 | robot_shelf | back_wall / finger pad | 1 | 294 | 0.389 | 0.461 |
| A1 | +7.5 | robot_shelf | base / finger pad | 2 | 294 | 0.12 | 0.134 |
| A1 | +7.5 | robot_shelf | finger pad / floor_board | 8 | 294 | 0.117 | 0.358 |
| A1 | +7.5 | robot_shelf | floor_board / other hand/arm geom | 1 | 294 | 0.356 | 0.356 |
| A1 | +10 | handled_other | object / other hand/arm geom | 1 | 268 | 0.324 | 0.324 |
| A1 | +10 | robot_shelf | back_wall / finger pad | 1 | 268 | 0.121 | 0.258 |
| A1 | +10 | robot_shelf | base / finger pad | 2 | 268 | 0.073 | 0.095 |
| A1 | +10 | robot_shelf | finger pad / floor_board | 10 | 268 | 0.093 | 0.288 |
| A1 | +12.5 | robot_shelf | back_wall / finger pad | 1 | 246 | 0.383 | 0.383 |
| A1 | +12.5 | robot_shelf | base / finger pad | 1 | 246 | 0.008 | 0.01 |
| A1 | +12.5 | robot_shelf | finger pad / floor_board | 8 | 246 | 0.087 | 0.236 |
| A0 | -12.5 | robot_shelf | ceiling / finger pad | 37 | 145 | 0.093 | 1.682 |
| A0 | -12.5 | robot_shelf | ceiling / other hand/arm geom | 4 | 145 | 0.598 | 1.024 |
| A0 | -12.5 | robot_shelf | finger pad / floor_board | 6 | 145 | 0.065 | 0.183 |
| A0 | -12.5 | robot_shelf | floor_board / other hand/arm geom | 1 | 145 | 1.037 | 1.037 |
| A0 | -10 | robot_shelf | ceiling / finger pad | 29 | 159 | 0.048 | 0.653 |
| A0 | -10 | robot_shelf | ceiling / other hand/arm geom | 1 | 159 | 2.469 | 3.264 |
| A0 | -10 | robot_shelf | finger pad / floor_board | 2 | 159 | 0.092 | 0.116 |
| A0 | -7.5 | robot_shelf | ceiling / finger pad | 25 | 159 | 0.049 | 0.256 |
| A0 | -7.5 | robot_shelf | ceiling / other hand/arm geom | 1 | 159 | 2.837 | 2.837 |
| A0 | -7.5 | robot_shelf | finger pad / floor_board | 4 | 159 | 0.059 | 0.18 |
| A0 | -5 | robot_shelf | back_wall / finger pad | 1 | 225 | 0.074 | 0.074 |
| A0 | -5 | robot_shelf | ceiling / finger pad | 26 | 225 | 0.058 | 0.637 |
| A0 | -5 | robot_shelf | finger pad / floor_board | 6 | 225 | 0.18 | 0.3 |
| A0 | -2.5 | robot_shelf | ceiling / finger pad | 19 | 268 | 0.037 | 0.106 |
| A0 | -2.5 | robot_shelf | finger pad / floor_board | 7 | 268 | 0.123 | 0.163 |
| A0 | 0 | robot_shelf | base / finger pad | 2 | 275 | 0.073 | 0.097 |
| A0 | 0 | robot_shelf | ceiling / finger pad | 10 | 275 | 0.029 | 0.158 |
| A0 | 0 | robot_shelf | finger pad / floor_board | 11 | 275 | 0.128 | 0.386 |
| A0 | +2.5 | robot_shelf | ceiling / finger pad | 6 | 268 | 0.036 | 0.076 |
| A0 | +2.5 | robot_shelf | finger pad / floor_board | 13 | 268 | 0.123 | 0.335 |
| A0 | +2.5 | robot_shelf | floor_board / other hand/arm geom | 1 | 268 | 0.208 | 0.219 |
| A0 | +5 | robot_shelf | ceiling / finger pad | 2 | 259 | 0.045 | 0.055 |
| A0 | +5 | robot_shelf | finger pad / floor_board | 4 | 259 | 0.045 | 0.231 |
| A0 | +7.5 | robot_shelf | finger pad / floor_board | 5 | 248 | 0.062 | 0.114 |
| A0 | +10 | robot_other_object | object / other hand/arm geom | 1 | 233 | 0.058 | 0.058 |
| A0 | +10 | robot_shelf | back_wall / finger pad | 2 | 233 | 0.154 | 0.295 |
| A0 | +10 | robot_shelf | base / finger pad | 1 | 233 | 0.015 | 0.015 |
| A0 | +10 | robot_shelf | finger pad / floor_board | 1 | 233 | 0.098 | 0.14 |
| A0 | +12.5 | robot_shelf | finger pad / floor_board | 6 | 209 | 0.172 | 1.811 |
<!-- END:contacts -->

The planner checks a 3 mm margin to structure, yet execution touches the real ceiling. The logs do not say why. Finger opening differs between the static check and execution, which is one candidate; `finger_preshape_static` tests it.

## 8. Suggested protocol changes

1. **Treat the slab as a first-class factor.** It accounts for most of the −5 → −7.5 step on first-branch evidence. The end-to-end `ceiling_relaxed` run is needed in any case, not only "if implicated".
2. **Add an `all_branches` modified check** to Experiment B that ignores the `at_ready` stop. Without it, "ikB4 leaves a gap" does not rule out a search artefact, because ikB4 keeps the stop.
3. **In Experiment E, record `at_ready` for the target query**, and compare like with like. Otherwise a difference between reset Y and continuous Y mixes the reached state with a different branch rule.
4. **Log every branch's reason and the path phase** in the geometry probes, and split the merged reason by the geometry hit, slab included.
5. **Compare evaluator files, not `code_sha256`,** in the reuse rule. Include positive heights and L1 in the parity set.
6. **Resample by cell layout across A1 and A0** if the two are ever compared or combined: 29 layouts are shared.

## 9. Limitations

- One RRT seed and one IK seed. Intervals cover scene sampling only, not planner noise.
- A0 and A1 were inspected in P3. This recount is a check, not new evidence.
- Reason tables describe the first IK branch only (§6.1).
- Subgroups by length are small, especially L1 (36 and 28 scenes).

## 10. Reproduction

Code: `src/vheight/hv/recount.py`. Tests: `tests/test_hv_recount.py`. Tables are git-ignored CSV files.

```sh
python -m vheight.hv.recount extract    --runs <main runs.jsonl> --out slim.jsonl
python -m vheight.hv.recount extract    --ik --runs <IK runs.jsonl> --out ik.jsonl
python -m vheight.hv.recount provenance --base <RUNS> --listings listings.json --teacher <teacher scene> --out tables
python -m vheight.hv.recount starts     --slim slim.jsonl --store <witnesses> --out tables
python -m vheight.hv.recount tables     --slim slim.jsonl --ik-slim ik.jsonl --scenes <scenes> --decisions <decisions> --manifest <manifest> --out tables
python -m vheight.hv.recount render     --tables tables --report docs/reports/HV1_p3_recount.md
python -m vheight.hv.recount check      --tables tables --report docs/reports/HV1_p3_recount.md
```

Every block between `BEGIN` and `END` markers is generated. `check` fails on any difference or missing block. `listings.json` holds the SHA-256 of every file under `src` and `tests` at the two launch commits, taken from git.
