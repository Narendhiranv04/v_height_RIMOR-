# P1A-R: independent review of the second assignment on Project 1A

Date: 2026-12-28. Reviewer: Claude Opus 5.6, medium effort requested, not involved in the work, read-only. The reviewer recomputed every number of the table study from the raw rows with their own code and read the private modules.

## Verdict

**All numbers reproduce and the planned tests of `p1a-table-v1` really fail. "Not warranted" stands for this table and this way of composing sequences.** The explanations went further than the evidence, and two choices in our own implementation pushed towards the negative result. No critical finding.

## Findings and what was done

| # | Finding | Action |
|---|---|---|
| I1 | **Important.** The table takes the best posture for every blocking object on its own. This may hide the height | repaired and tested again: [`p1a-table-v2`](../protocols/p1a_table_v2.md) |
| I2 | **Important.** The way longer sequences were scored favours them over shorter ones, most of all for RIMOR alone | repaired in the same test. The report no longer calls the table's gain likely |
| I3 | **Important.** Long sequences are a thin sample of all long ones, drawn by us. "Rejected" and "clear" are too strong | now: "not with this composition". That RIMOR composes in exactly this way is not claimed any more |
| I4 | **Important.** "Learning knows its own layouts" rests mostly on a fixed limit for "nothing has to move" that does not suit the table's scores | statement removed |
| I5 | **Important.** TM − TG, announced beside T3 in the protocol, was only in the table: +4.0 points [0.0, 8.0] | in the text now. It is the best evidence for the learned scores |
| I6 | **Important.** The next experiment was not decisive: it had no learned arm, no cap, and took the networks' cost as constant | replaced by a small pilot with a cap that measures both sides |
| Privacy | A formula and two remarks touched the inside of RIMOR | taken out. The unpublished commits were made again without them, with the same dates. The protocol has a note at the place |
| Minor | A number without a source, wording of "clear", sizes of groups, the radius behind "9.3 of 36 cells", "original RIMOR" for a recalibrated arm, a wrong time in amendment 1 | corrected in the report and the research document |

## Tried to break, and held

- Tables and intervals, recomputed: differences of at most 0.3 points at the ends of intervals.
- The first plan of a run is judged as the protocol says. No first plan was rejected by the replay.
- The protocol is older than every run, by the dates of the commits and the server's log.
- Cell numbers, heights and sizes agree between RIMOR, the table and the planner. The control TN uses the table of 0.55 m.
- The same sequence gets the same verdict in all arms in 148 of 151 cases.

## Not checked

Whether the order of the scene list was respected (the list was not given), the oracle study, statements about the literature. After the corrections no second review took place.
