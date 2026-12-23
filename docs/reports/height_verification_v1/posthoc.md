# Post-hoc description of the retests and scene examples

Written after the outcomes were known. Descriptive, no test. A failed trial means that the bounded search found no witness.

## Why the losing plan failed in the retest

Plan A at +12.5 cm and plan B at -12.5 cm. Reasons are counts of rejected grasps at the failing action. *Merged* is the planner's combined message "out of reach, or the arm would hit the structure there"; it can hide the ceiling rule. Only the first failing action of a trial is shown.

| case | reversed again | a common plan exists (2 of 3) | plan | seeds | result | merged | ceiling named | floor named |
|---|---|---|---|---|---|---|---|---|
| A0-006 | no | no | A | (23, 3) | CANDIDATES_EXHAUSTED | 23 | 0 | 0 |
| A0-006 | no | no | A | (29, 4) | CANDIDATES_EXHAUSTED | 23 | 0 | 0 |
| A0-006 | no | no | B | (23, 3) | contact-free | - | - | - |
| A0-006 | no | no | B | (29, 4) | contact-free | - | - | - |
| A0-046 | no | yes | A | (23, 3) | CANDIDATES_EXHAUSTED | 17 | 0 | 2 |
| A0-046 | no | yes | A | (29, 4) | CANDIDATES_EXHAUSTED | 17 | 0 | 2 |
| A0-046 | no | yes | B | (23, 3) | contact-free | - | - | - |
| A0-046 | no | yes | B | (29, 4) | contact | - | - | - |
| A0-054 | no | yes | A | (23, 3) | contact-free | - | - | - |
| A0-054 | no | yes | A | (29, 4) | contact-free | - | - | - |
| A0-054 | no | yes | B | (23, 3) | contact-free | - | - | - |
| A0-054 | no | yes | B | (29, 4) | contact-free | - | - | - |
| A1-012 | no | no | A | (23, 3) | CANDIDATES_EXHAUSTED | 11 | 0 | 3 |
| A1-012 | no | no | A | (29, 4) | CANDIDATES_EXHAUSTED | 11 | 0 | 3 |
| A1-012 | no | no | B | (23, 3) | contact-free | - | - | - |
| A1-012 | no | no | B | (29, 4) | contact-free | - | - | - |
| A1-028 | yes | yes | A | (23, 3) | CANDIDATES_EXHAUSTED | 31 | 0 | 0 |
| A1-028 | yes | yes | A | (29, 4) | CANDIDATES_EXHAUSTED | 31 | 0 | 0 |
| A1-028 | yes | yes | B | (23, 3) | RRT_CAP_REACHED | 8 | 4 | 4 |
| A1-028 | yes | yes | B | (29, 4) | RRT_CAP_REACHED | 7 | 3 | 4 |
| A1-037 | yes | no | A | (23, 3) | CANDIDATES_EXHAUSTED | 22 | 1 | 2 |
| A1-037 | yes | no | A | (29, 4) | CANDIDATES_EXHAUSTED | 22 | 0 | 3 |
| A1-037 | yes | no | B | (23, 3) | CANDIDATES_EXHAUSTED | 21 | 0 | 0 |
| A1-037 | yes | no | B | (29, 4) | CANDIDATES_EXHAUSTED | 21 | 0 | 0 |
| A1-051 | yes | yes | A | (23, 3) | CANDIDATES_EXHAUSTED | 22 | 0 | 2 |
| A1-051 | yes | yes | A | (29, 4) | CANDIDATES_EXHAUSTED | 22 | 0 | 1 |
| A1-051 | yes | yes | B | (23, 3) | contact | - | - | - |
| A1-051 | yes | yes | B | (29, 4) | contact-free | - | - | - |
| A1-066 | no | yes | A | (23, 3) | CANDIDATES_EXHAUSTED | 17 | 1 | 2 |
| A1-066 | no | yes | A | (29, 4) | CANDIDATES_EXHAUSTED | 17 | 0 | 3 |
| A1-066 | no | yes | B | (23, 3) | contact-free | - | - | - |
| A1-066 | no | yes | B | (29, 4) | contact-free | - | - | - |
| A1-087 | yes | no | A | (23, 3) | CANDIDATES_EXHAUSTED | 17 | 0 | 7 |
| A1-087 | yes | no | A | (29, 4) | CANDIDATES_EXHAUSTED | 17 | 0 | 7 |
| A1-087 | yes | no | B | (23, 3) | RRT_CAP_REACHED | 10 | 7 | 4 |
| A1-087 | yes | no | B | (29, 4) | RRT_CAP_REACHED | 10 | 7 | 4 |
| A1-093 | yes | no | A | (23, 3) | CANDIDATES_EXHAUSTED | 24 | 0 | 0 |
| A1-093 | yes | no | A | (29, 4) | CANDIDATES_EXHAUSTED | 24 | 0 | 0 |
| A1-093 | yes | no | B | (23, 3) | RRT_CAP_REACHED | 23 | 3 | 1 |
| A1-093 | yes | no | B | (29, 4) | RRT_CAP_REACHED | 24 | 3 | 0 |
| A1-099 | yes | no | A | (23, 3) | CANDIDATES_EXHAUSTED | 22 | 0 | 4 |
| A1-099 | yes | no | A | (29, 4) | CANDIDATES_EXHAUSTED | 22 | 0 | 4 |
| A1-099 | yes | no | B | (23, 3) | RRT_CAP_REACHED | 7 | 2 | 3 |
| A1-099 | yes | no | B | (29, 4) | RRT_CAP_REACHED | 7 | 2 | 3 |

In the scenes that reversed again: plan A: 12 CANDIDATES_EXHAUSTED; plan B: 8 RRT_CAP_REACHED, 2 CANDIDATES_EXHAUSTED, 1 contact, 1 contact-free.

## Rule-chosen examples: the ceiling rule at -12.5 cm

First two A1 cases by number in each class. Original plan, ikB4, seeds (7, 0).

| class | scenes | case | with the rule | without the rule |
|---|---|---|---|---|
| recovered without the ceiling rule | 46 | A1-003 | Y_FAIL | VERIFIED_CONTACT_FREE |
| recovered without the ceiling rule | 46 | A1-005 | VERIFIED_WITH_CONTACT | VERIFIED_CONTACT_FREE |
| COUNTEREXAMPLE: lost without the ceiling rule | 5 | A1-063 | VERIFIED_CONTACT_FREE | VERIFIED_WITH_CONTACT |
| COUNTEREXAMPLE: lost without the ceiling rule | 5 | A1-090 | VERIFIED_CONTACT_FREE | VERIFIED_WITH_CONTACT |
| COUNTEREXAMPLE: fails either way | 26 | A1-001 | X_FAIL | X_FAIL |
| COUNTEREXAMPLE: fails either way | 26 | A1-015 | X_FAIL | X_FAIL |
| passes either way | 43 | A1-002 | VERIFIED_CONTACT_FREE | VERIFIED_CONTACT_FREE |
| passes either way | 43 | A1-004 | VERIFIED_CONTACT_FREE | VERIFIED_CONTACT_FREE |
