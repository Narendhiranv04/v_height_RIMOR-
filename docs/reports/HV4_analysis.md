# HV-4: analysis and figure code for `rimor-height-v1`

Written on 2026-12-22, before any evaluation run (PA13). Analysis code commit: `095572789f8069daf7db4c4330f0e5f8708115b0`.

**Status.** The code for groups A, C, D, E and F, the reconciliation, the verdict table and seven figures is written and tested. It has run on tier B pilot and smoke rows and on synthetic studies only. No A1 or A0 rate was computed, and no row of the reused A0 files was opened.

**Main finding.** Three reading rules should be changed before the protocol freezes. As written, "a better common plan suffices" passes almost automatically, "height-aware selection is supported" is nearly unreachable, and "search explains the gap" is nearly unreachable through P1. Section 4 gives the numbers and a fix for each.

## 1. What the code does

| File in `src/vheight/hv/` | Content |
|---|---|
| `stats.py` | command line: `run` and `lock` |
| `stats_data.py` | row loading, A0 sealing, reconciliation, table output, leak check |
| `stats_core.py` | bounds for unknown cells, stratified scene bootstrap |
| `stats_motion.py` | A (default against ikB4 search) and F (modified checks) |
| `stats_plans.py` | C (held-out plan choice, P2, crossovers, permutation null) and the confirmation trials |
| `stats_policy.py` | D (retry policies) and E (continuity) |
| `stats_verdict.py` | the protocol's reading rules, one function per condition |
| `stats_synth.py` | synthetic studies in the real row layout |
| `figures.py` | seven figures, each as PNG, SVG and CSV, with captions |

Choices the protocol left open:

- **Unknown cells.** Each estimate is given with unknown cells filled in the least and in the most favourable way. The verdicts use the outer interval limits, so a condition passes only if it passes under every filling. An attempt that crashed without a timely witness is unknown; an attempt not in the manifest is not counted at all.
- **Intervals.** Scenes are resampled within decision-length strata (5,000 resamples, fixed seed). 95% and 98.33% intervals are both written.
- **Plan choice.** Three folds, each holding out one seed pair. The choice sees training trials only. Ties go to the shorter plan, then to the smaller plan hash.
- **Shared cells.** A and C share some jobs. They are looked up by job key, so each is counted once, whichever experiment logged it.
- **Invalid start.** Counted as a decided non-success and listed.
- **Verdict states.** SUPPORTED, NOT_SUPPORTED, UNRESOLVED or PENDING. Each condition says whether it is contradicted or its interval is only too wide.

**Sealing.** `run` refuses tier A0 data without `--unblind-a0` and `--lock`. It recognises A0 by file name, by the runner's blind marker and by the tier in the rows. The lock names the commit, the analysis file hash, the config hash and the strongest R schedule from A1. A changed analysis file or a different R schedule is refused.

## 2. Commands

With `PYTHONPATH=src` and one thread per process:

```bash
# tests
python -m unittest tests.test_hv_stats tests.test_hv_figures

# A1 analysis
python -m vheight.hv.stats run --config C --panel P --bank B \
  --manifests frozen/{A,C,D,F}_A1.jsonl [CONFIRM.jsonl E.jsonl] --rows a1/runs.jsonl [more runs.jsonl] \
  --reused frozen/{A,C}_A1.reused.jsonl --out OUT

# lock, before A0 is opened (needs a git checkout)
python -m vheight.hv.stats lock --config C --panel P --bank B --manifests frozen/{A,C,D,F}_A1.jsonl \
  --rows a1/runs.jsonl --reused frozen/{A,C}_A1.reused.jsonl --commit SHA --out lock.json

# both tiers: the run command with A0 manifests, rows and reused files added, plus
#   --unblind-a0 --lock lock.json

# figures
python -m vheight.hv.figures --tables OUT --out DIR [--refmap refmap_identities.csv]

# synthetic study for development
python -m vheight.hv.stats_synth --config C --out DIR --interaction 1.8 --unknown 0.002
```

`OUT/private/` holds the key from neutral case labels to scenes. It must not be published.

## 3. Tests and checks

| Check | Result |
|---|---|
| New tests, with matplotlib | 51 of 51 pass |
| Full suite, on a machine without matplotlib | 236 run, no failure, 22 skipped (4 of them new figure tests) |
| Interval coverage, 400 small synthetic studies | between 90% and 99%, as asserted |
| Tier B rows, reconciliation | OK: A 312, C 360, D 90, E 18, F 288 jobs |
| Tier B rows, E | same numbers as HV-2: 16 of 18 agree, 17 of 18 with `all_branches` |
| Two-tier synthetic study, no unblinding flag | refused |
| Same study with lock | runs in 11 s, reconciliation OK |
| Same study after one line was added to an analysis file | refused |
| Figures | seven drawn from synthetic data and five from tier B, stamped, each looked at |
| Palette validator | no check fails; four of five colours have contrast below 3:1 on white, so line style, legend and the CSV carry the identity too |

The tests cover known answers, weights, a planted height interaction and its absence, leakage from held-out trials, bounds with missing cells, reused rows, completed attempts only, A0 refusal and every verdict branch.

**One bug was found on the way.** A cache confused the transfer-stage and target-stage results in two A tables. It is fixed, and a test covers it.

**Not tested:**

- real A1 or A0 rows, real confirmation or E evaluation rows, and real reused rows that contain unknowns;
- P2 and crossover tables on real rows, because tier B has only one seed pair;
- HV-3's diagnostic tables. Only the reference map's identity CSV is read;
- dark or greyscale printing of the figures.

## 4. Protocol concerns, most important first

All rates in this section come from **synthetic** studies with assumed success probabilities. They describe the rules, not the robot.

### 4.1 P2 is biased towards "a common plan suffices"

The height-specific choice sees 2 training trials and the common choice sees 6. The height-specific choice therefore picks worse plans even when height matters, and ties are broken without using the other heights.

96 synthetic scenes; interaction strength is the standard deviation on the logit scale:

| Interaction strength | 0 | 0.5 | 1 | 2 | 3 |
|---|---:|---:|---:|---:|---:|
| True gain of an all-knowing choice (pp) | 0 | 1.2 | 3.8 | 8.6 | 11.3 |
| Mean P2 as written (pp) | −5.6 | −4.6 | −2.1 | 3.1 | 6.6 |
| Mean P2, ties broken by all training trials (pp) | −0.6 | −0.1 | 1.3 | 4.7 | 7.3 |
| Mean P2 with equal information (pp) | 0.4 | 2.5 | 7.4 | 19.0 | 27.2 |
| Chance that P2's interval is below 5 pp | 1.00 | 1.00 | 0.98 | 0.20 | 0 |
| Chance that P2 meets the "height-aware" rule | 0 | 0 | 0 | 0.15 | 0.81 |
| Chance that the equal-information interval is above 0 | 0.05 | 0.33 | 0.99 | 1 | 1 |

"Equal information" compares a plan chosen at the same height with one chosen from the same number of trials at another height. It tests whether an interaction exists; its size is not the gain a user would get.

**Fix.** Break per-height ties by the training total over all heights, and make that P2 the primary. Require the equal-information interval above 0 for "height-aware". Do not state "a common plan suffices" if that interval is above 0. Both numbers are already written (`P2_POOLED_TIES`, `P2_MATCHED`).

### 4.2 The survival rule asks for 8 successes in 8 trials

A true crossover whose trials each go as expected with probability 0.80, 0.85, 0.90 or 0.95 survives with probability 0.17, 0.27, 0.43 or 0.66. In the simulation the "one third, minimum three" rule was met in 0, 0, 0, 3% and 34% of studies at the five strengths above. Confirmation also changes the search setting, so a failure has two possible causes.

Raw crossover counts are not evidence either: with no interaction, the simulation gave 24.6 crossover scenes on average, and label shuffling gave 29.0.

**Fix.** Use a majority or directional rule, or a test against the permutation null; the directional count and the null are already written. Also state whether the one-third rule counts A1 and A0 together.

### 4.3 "P1's interval lies below 5 pp" needs a larger panel

With 120 scenes the half-width is about 7.3 to 7.6 pp. The rule passes in 27% of studies if the true gap is 0, in 6% at 3.4 pp and in 1% at 7.6 pp. It would also pass if there were no default gap to explain.

**Fix.** Use a relative rule: the default gap is above 0, P1's change is above 0, and less than half of the default gap remains. Otherwise use a 10 pp margin.

### 4.4 PA3 allows two readings of "search explains the gap"

F can support this verdict, but PA3 does not say whether the remaining gap must be below 5 pp or whether more than half must be removed. The code uses the first: the 95% interval of the gap left under `all_branches` lies below 5 pp. F also has one seed pair only.

**Fix.** State one reading. If it is not the first, one condition in `stats_verdict.py` changes.

### 4.5 "Removes more than half" can pass for the wrong reason

The gap also shrinks if the modified check makes the higher shelf worse. The share is a point estimate, and it is unstable when the gap is small.

**Fix.** Also require a paired gain at −12.5 cm, and quote the interval of the share. Both are written (`F_changes`, `F_gap`).

### 4.6 `jobs confirm` can lose shared rows

This is in `jobs.py`, which this task does not own. `runner.merge` keeps one row per job key, filed under A, while `jobs.success_table` accepts only rows filed under C. If parity fails and the main sweep is rerun (PA10), the first seed pair of every scene would be missing from crossover selection. `success_table` also counts an unknown row as a failure, while the analysis disqualifies that plan (PA11), so the two lists could differ.

**Fix, before launch.** Select by job key instead of experiment name, and disqualify plans with an unknown cell. The analysis tables are not affected.

### 4.7 Smaller points

1. **Layout sensitivity is empty.** The full-layout flag is never true in A1 or A0. Use the cell-layout flag. Both versions are written.
2. **The 3-of-3 sensitivity has no meaning for P2**, which holds out one trial. It is applied to coverage and crossovers only. Say so in the protocol.
3. **Reused main-sweep rows do not record planner caps.** "List exhausted" and "cap reached" cannot be separated there. They are shown as their own class, and class comparisons should use new rows only.
4. **No family-wise control.** Verdicts use 95% intervals; the 98.33% ones are only reported. Several verdicts can hold together. State this, or use the 98.33% intervals for P1 to P3.
5. **The A0 condition is only the sign of a point estimate.** Call it "same direction", not "replicated".
6. **PA6 should say** whether "occurs in A1" means the A1 panel or the whole A1 tier. The default is the panel; `--a1-cell-keys` accepts the whole tier.
7. **P3 cannot show a height-aware benefit**, because S1 does not use the height. The decomposition and height tables of D are the place to look.

## 5. Decisions needed before the freeze

1. P2 definition and the extra equal-information condition (4.1).
2. Survival rule and which tiers it counts (4.2).
3. P1 rule, and the reading of PA3 (4.3 to 4.5).
4. The `jobs.py` fix (4.6).

A changed rule means a small edit in `stats_verdict.py`, a rerun of the 51 tests and a new analysis commit. All tables these fixes need already exist.
