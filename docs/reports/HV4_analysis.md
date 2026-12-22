# HV-4: analysis and figure code for `rimor-height-v1`

Written on 2026-12-22, before any A1 or A0 outcome was read (PA13, PA28). Reading rules: PA14–PA30. **Analysis commit to lock: `91d6020076beb04f3381f1859eff8d9c1ba719f7`** (analysis hash `2aab60dd…`), or any later merge that leaves the hashed files unchanged.

**Status.** The code for groups A to F, the reconciliation, the verdict table and eight figures is written and tested. This version fixes the ten points that came out of the independent review HV-5. It has run on tier B rows and on synthetic studies only.

**Main finding.** The review was right about P2-matched: it is above 0 in 2 to 100% of simulated studies in which no plan ranking changes. The confirmed reversals stop this: the signal verdict is then reached in at most 2% of studies. No verdict is wrong in more than 8% of simulated studies, except "search explains most", which reaches 14% when search truly closes a quarter of the gap.

## 1. What the code does

| File in `src/vheight/hv/` | Content |
|---|---|
| `stats.py` | command line: `run`, `lock`, `cells`; report text |
| `stats_data.py` | row loading, blinding, freeze and lock checks, reruns, reconciliation, table output, leak check |
| `stats_core.py` | bounds for unknown cells, stratified scene bootstrap |
| `stats_motion.py` | A (default against ikB4) and F (modified checks), each height against nominal, planning cost |
| `stats_geometry.py` | B (grasp probes) |
| `stats_plans.py` | C (held-out plan choice, crossovers, null) and the confirmation rules |
| `stats_policy.py` | D (retry policies), its overlap with A and C, and E (continuity) |
| `stats_verdict.py` | the table of protocol §6 and PA3 for the planner slab |
| `stats_rules.py` | simulation of how often each verdict is reached |
| `stats_synth.py` | synthetic studies in the real row layout |
| `figures.py` | eight figures, each as PNG, SVG and CSV, with captions |
| `geometry.py` (`summarise` only) | skips and counts probe rows without a trace |

### Answers to the review

| Point | What was added |
|---|---|
| Two directions (PA23) | `A_against_nominal` and `F_against_nominal`: every height minus 0, for contact-free, verified, X and Y, weighted and by length. Relaxed heights use relaxed nominal. The search verdicts, the report text and a new figure state both sides next to the ±12.5 cm gap |
| P2-matched (PA27) | Now "height-specific information in the trials". It is no longer part of "a better common plan suffices". Without enough reversals the signal verdict prints the agreed sentence |
| Cost of planning (PA26) | `A_first_action`, `A_action_cost` (same action, by height and result, paired with nominal), `A_stage_cost` (attempts, CPU and wall time by stage), `A_search_limits` (RRT cap reached, candidates exhausted, over all scenes) |
| Experiment B | `B_grasps`, `B_first_failure`, `B_against_nominal` (kept, lost, gained), `B_lost_grasp_reasons`, `B_by_state`, `B_check_changes`, `B_replays`. Later relocations from reconstructed states are only in `B_reconstructed_*` |
| Reruns (PA30) | A second run directory may replace only an UNKNOWN row; `0_replaced_rows` lists the replaced one. Two decided rows must agree in outcome, both bits and witness IDs. Otherwise the cell is flagged and counts as unknown |
| Provenance (PA30) | Every row is compared with the committed freeze file: code, config, evaluator, teacher files, teacher commit and panel. Manifest, panel and bank files are compared as well |
| Overlap | `D_overlap`: each finished D attempt with the settings of an A or C trial must have its outcome, bits and witness IDs |
| Tiers and independence | Crossover null and confirmation per tier and together. The report says that P2, crossovers and P3 share outcomes. `AC_seed_diversity` gives the share of cells whose seeds gave one and the same motion |
| Uncharged work in D | `D_uncharged`: shared imports from the rows, and plan-bank construction and validation (2.8 ms mean per scene, measured by HV-5) |
| Lock | Names the hash of every A1 input. An unblinded run refuses missing or changed files, and A1 results from files that the lock does not list |
| Blind A1 | A directory marked `BLIND` opens for A1 only with `--unblind-a1` and `--freeze`. A0 stays shut by file name, folder name and row content |

### Choices the protocol leaves open

- **Unknown cells.** Each estimate is given with unknown cells filled in the least and in the most favourable way. A condition passes only if it passes under every filling. Shares of a gap treat unknown as no witness.
- **Search routes.** All conditions must hold on the same route. The note names the route, gives the share of the gap left with its interval, and warns if the remaining gap is reversed.
- **Confirmation.** The verdict uses both tiers together. An empty manifest fails the condition; a missing one leaves it pending.
- **First failing stage in B.** The furthest first failure over the IK branches that the budget keeps. "Slab only" means that some configuration at that stage touches the planner slab and nothing else.
- **Experiment B has raw counts and no intervals.** It covers 24 scenes, and grasps of one scene are not independent.
- **Approved reruns with changed code.** A provenance field in the freeze file may hold a list of accepted values. Otherwise such rows are flagged.

## 2. Commands

With `PYTHONPATH=src`, one thread per process, `C` the repository config and `F` = `configs/height_verification_v1.freeze.json`:

```bash
# tests
python -m unittest tests.test_hv_stats tests.test_hv_figures tests.test_hv_geometry

# A1 analysis, once allowed. A second A1 run directory with reruns goes behind the first one.
python -m vheight.hv.stats run --config C --panel P --bank B --manifests frozen/{A,B,C,D,F}_A1.jsonl \
  --rows A1_RUN/runs.jsonl --freeze F --unblind-a1 --out OUT

# lock, before A0 is opened (needs a git checkout)
python -m vheight.hv.stats lock --config C --panel P --bank B --manifests frozen/{A,B,C,D,F}_A1.jsonl \
  --rows A1_RUN/runs.jsonl --freeze F --unblind-a1 --commit SHA --out lock.json

# layout keys of the whole A1 tier (private file, no outcome is read)
python -m vheight.hv.stats cells --scenes $P1/scenes.jsonl --flags inputs/manifest_slim.jsonl --out a1_cell_keys.txt

# both tiers, after the confirmation and continuity runs
python -m vheight.hv.stats run --config C --panel P --bank B \
  --manifests frozen/{A,B,C,D,F}_A1.jsonl frozen/{A,C,D,F}_A0.jsonl CONFIRM.jsonl E.jsonl \
  --rows A1_RUN/runs.jsonl A0_RUN/runs.jsonl AFTER/runs.jsonl --freeze F \
  --unblind-a0 --lock lock.json --a1-cell-keys a1_cell_keys.txt --out OUT

# figures, and the simulation of section 4
python -m vheight.hv.figures --tables OUT --out DIR [--refmap refmap_identities.csv]
python -m vheight.hv.stats_rules --config C --out DIR --reps 1000 --jobs N
```

`OUT/private/` and the key file must not be published. The analysis hash covers `stats*.py`, `figures.py`, `jobs.py`, `config.py`, `geometry.py` and `refmap.py`.

## 3. Tests and checks

| Check | Result |
|---|---|
| HV tests on the compute host | 149 run (statistics, figures, geometry, bank, policies, panel), no failure, 2 skipped |
| Full suite on a machine without matplotlib or the simulator | 292 run, no failure, 33 skipped |
| Tier B rows, A to F | reconciliation OK, also for 126 grasp probes from HV-3's smoke run |
| Overlap on tier B rows | 102 finished D attempts compared; all 102 have the outcome and the witness IDs of the matching trial |
| Freeze file | the code hash computed from the launched source tree equals the frozen one |
| Full-size two-tier synthetic study, in `BLIND` folders | refused without `--unblind-a1`, without the freeze file, with A0 files, and with a changed locked file; the lock and the unblinded run then work, in 21 s |
| Figures | drawn from tier B and synthetic tables; the two that changed were looked at |

**Not tested:**

- any A1 or A0 row, and real confirmation or E evaluation rows;
- per-query times on real rows. The tier B rows are older than that field, so the cost tables have only run with times on synthetic rows;
- seed diversity on real rows, because tier B has no complete set of seeds;
- real rerun directories, real wall-capped probes and real `reconstructed_relocation` probes. All three were tested with synthetic rows;
- replays and planner checks matched over all five heights, on real rows;
- the simulation's assumptions against real data. It draws A, C, D and F independently, although the real C and D share outcomes.

## 4. How often each verdict is reached

**Synthetic numbers from stated assumptions, not robot results.** 1,000 studies per row with the real panel sizes, so the sampling error is at most 1.6 percentage points. Bootstrap: 1,000 resamples. **A star marks a verdict that is wrong under the planted truth, so the number is its false-positive rate.** "Common plan suffices" counts as right if the best fixed plan beats the original and an ideal height-specific choice gains less than 5 pp. "Matched" is the share of studies with P2-matched above 0; it is a condition, not a verdict.

### No change of plan ranking (cases 1 to 7 and 10 are HV-5's)

Success differs by height, and scenes and plans vary. The ranking of the plans is the same at every height. Values are the logit shift at −12.5 / 0 / +12.5 cm and the standard deviations of scene, scene × height and plan. The Experiment A gap follows from the same rates; search closes none of it.

| Case | Mean success, % | Matched | Signal | Benefit | Common plan | Switching | Most | Closes | Slab |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1: 0/0/0; 1.2, 0, 1.2 | 50 / 50 / 50 | 0.02 | 0.00* | 0.00* | 1.00 | 0.49 | 0.00* | 0.00* | 0.01* |
| 2: −1/0/−0.3; 1.2, 0, 1.2 | 34 / 50 / 45 | 0.04 | 0.00* | 0.00* | 1.00 | 0.42 | 0.02* | 0.00* | 0.01* |
| 3: −2.5/1/−0.2; 1.5, 0, 1.2 | 17 / 65 / 47 | 0.23 | 0.00* | 0.00* | 1.00 | 0.32 | 0.00* | 0.00* | 0.00* |
| 4: −2.5/1/−0.2; 1.5, 1.5, 1.2 | 20 / 63 / 47 | 0.29 | 0.00* | 0.00* | 1.00 | 0.25 | 0.00* | 0.00* | 0.00* |
| 5: −3/1.2/0; 2, 2, 2 | 22 / 62 / 50 | 0.87 | 0.00* | 0.00* | 1.00 | 0.74 | 0.00* | 0.00* | 0.00* |
| 6: −4/1.5/0; 2, 3, 3 | 21 / 62 / 50 | 1.00 | 0.00* | 0.00* | 1.00 | 0.96 | 0.00* | 0.00* | 0.00* |
| 7: −4/1.5/0; 2, 3, 4 | 24 / 60 / 50 | 1.00 | 0.00* | 0.00* | 1.00 | 1.00 | 0.00* | 0.00* | 0.00* |
| 8: −2.5/−0.2/1; 1.5, 0, 1.2 | 17 / 47 / 65 | 0.22 | 0.00* | 0.00* | 1.00 | 0.33 | 0.00* | 0.00* | 0.00* |
| 9: −2/0/0.8; 2, 1.5, 2 | 29 / 50 / 59 | 0.66 | 0.00* | 0.00* | 1.00 | 0.81 | 0.00* | 0.00* | 0.00* |
| 10: −1/1/0; 1.2, 0, 1.5; plans differ by 0.3/1/1 | 32 / 65 / 50 | 0.29 | 0.02* | 0.00* | 1.00 | 0.40 | 0.01* | 0.00* | 0.01* |

HV-5's two example rates (0.17/0.47/0.65 and 0.22/0.50/0.62, sorted) are cases 3 and 5, where nominal height is best. Cases 8 and 9 were added here: the higher shelf is best.

### Height interaction

Experiment A gap 20 pp, search closes none of it. Interaction is the standard deviation of the plan × height effect on the logit scale.

| Interaction | Ideal gain, pp | Matched | Signal | Benefit | Common plan | Switching | Unresolved |
|---|---:|---:|---:|---:|---:|---:|---:|
| 0 | 0 | 0.05 | 0.00* | 0.00* | 1.00 | 0.50 | 0.00 |
| 0.5 | 1.2 | 0.28 | 0.01 | 0.00* | 1.00 | 0.55 | 0.00 |
| 1 | 3.8 | 0.98 | 0.25 | 0.00* | 0.93 | 0.82 | 0.01 |
| 2 | 8.6 | 1.00 | 0.89 | 0.36 | 0.05* | 0.99 | 0.00 |
| 3 | 11.2 | 1.00 | 0.99 | 0.94 | 0.00* | 1.00 | 0.00 |
| 0, original plan already strong | 0 | 0.03 | 0.00* | 0.00* | 0.45 | 0.00* | 0.55 |
| 1, original plan already strong | 2.9 | 0.89 | 0.18 | 0.00* | 0.73 | 0.01* | 0.22 |
| 3, original plan already strong | 9.8 | 1.00 | 0.99 | 0.77 | 0.01* | 0.97 | 0.00 |
| 0, and all plans equal | 0 | 0.03 | 0.00* | 0.00* | 0.03* | 0.02* | 0.95 |

"Common plan" and "signal" can now both hold (23% of studies at interaction 1). They do not contradict each other: the ranking changes, but choosing by height gains less than 5 pp.

### Search and slab

No height interaction. In all these rows signal and benefit are at 0.00* and the common plan verdict at 1.00.

| Truth | Most | Closes | Slab |
|---|---:|---:|---:|
| no gap | 0.01* | 0.01* | 0.01* |
| gap 20 pp, search closes 0 / 25 / 50 / 75 / 100% | 0.01* / 0.14* / 0.58† / 0.92 / 0.99 | 0.00* / 0.00* / 0.00* / 0.06* / 0.35 | 0.01* each |
| gap 10 pp, search closes 0 / 25 / 50 / 75 / 100% | 0.02* / 0.06* / 0.19† / 0.36 / 0.53 | 0.00* / 0.00* / 0.01* / 0.08 / 0.20 | at most 0.02* |
| gap 20 pp, 75 / 100% closed by a worse higher shelf | 0.05* / 0.06* | 0.00* / 0.04* | 0.01* each |
| gap 20 pp, search helps both shelves by 0.7 / 1.5 logit | 0.04* / 0.10* | 0.00* each | 0.01* / 0.02* |
| gap 20 pp, slab closes 25 / 50 / 75 / 100% | 0.01* each | 0.00* each | 0.08* / 0.27† / 0.59 / 0.83 |
| gap 20 pp, search closes 75%, slab the rest | 0.91 | 0.06* | 0.09 |
| gap 20 pp, search closes 50%, slab the rest | 0.57† | 0.00* | 0.28 |

† The truth lies exactly on the boundary of the rule.

At 98.33% intervals: signal 0.89 and benefit 0.36 at interaction 2; most 0.82 and closes 0.02 at 75% of 20 pp closed; most 0.97 and closes 0.21 at 100% closed; switching 0.33 without interaction. "Most" and the slab verdict hold together in 13% of studies when each accounts for half of the gap.

## 5. What still needs attention

No reading rule was changed beyond PA27.

1. **The crossover selection treats reruns differently.** `jobs.success_table` counts a cell as unknown for good if any of its rows is UNKNOWN, also when a rerun decided it. The analysis uses the rerun. The confirmation manifest could then miss a crossover that the tables list. It also ignores witness IDs when it compares two rows. `jobs.py` was outside this task.
2. **Weak power for a moderate change of ranking.** At interaction 1 the signal verdict is reached in 25% of studies. The printed sentence covers this case. It must not be shortened to "no change of ranking".
3. **"Search closes the gap" is hard to reach**: 35% or less even when it is true. Its absence is not evidence that a gap remains.
4. **"Search explains most" is a point rule**, so it is near a coin flip when search closes half of a 20 pp gap. Quote the interval of the share left, which the note prints.
5. **Switching does not need height.** It holds in 50% of studies without any interaction. The note says so.
6. **Provenance needs the launched code.** If a crash is fixed and cells are rerun with changed code, their rows are flagged until the new values are added to the freeze file.
