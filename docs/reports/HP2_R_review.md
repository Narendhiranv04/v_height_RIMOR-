# HP2-R: independent review of the second height-planning study

One fresh, read-only reviewer (Claude Opus 5.6, medium effort requested; the effort is not verifiable) checked the report at `ce829c6`. **Verdict: accept after fixes.** About 0.31 CPU-hours. The lead checked every point against the raw rows; all held.

**Confirmed by the reviewer:** all counts, means, medians and strata of sections 2, 4 and 5 with an own script; the primary ratio 0.784 [0.711, 0.840] with another random seed; no sign-flip draw in 20,000 as extreme; six replays, contact-free with zero deviation; no leakage of height, witness, class or other results; M4 unchanged from the first study; same clock and charged replay for all methods; no pair excluded. About 70% of the bootstrap draws lie at or below 0.80, so the practical threshold is met but not securely.

| Finding | Action |
|---|---|
| Must fix: "fewer moves come mostly from extra reach" ignores that M4H also drops the contacts predicted at 0.55 m. A contact-blind guide at 0.55 m finds most of the smaller sets | **Claim withdrawn.** The missing control (M3H) was run on all 191 low pairs at full budget and section 5 rewritten |
| Must fix: longer motion is not caused by less smoothing; it comes from 27 pairs with another sequence | corrected |
| Speed is mostly, not partly, software economy: same first sequence on 268 of 304 pairs, ratio 0.64 there | corrected, also in the verdict |
| M6 against M6N also differs in shared geometry, not only in height | stated; M4 against M3 named as the clean contrast |
| M4 against M4H does not separate contact at `h` from contact at any height; both skip the free-move check | first part answered by M3 against M3H, second stated |
| The headline ratio counts failures at the cap | both numbers given (0.78 and 0.58) |
| Second-seed count is 44 of 45; pick-motion counts are at 0.305 m from four scenes; wording on the nine pairs | corrected |

**Not checked by the reviewer:** cited papers, figures and films, geometry calibration, development tables other than the second seed, the test that M6's cached answers equal M4's (it is part of the host test suite, which passes).
