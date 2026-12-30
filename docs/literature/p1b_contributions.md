# Project 1B: nearest prior work, mechanism by mechanism

2026-12-29. Titles and abstracts were checked at the source on this day. *Read* says how far a paper was read for this table. The last column is a test that could take the claim away.

| What our planner does | Nearest prior mechanism | Difference | Strongest argument against novelty | Test that could erase the claim |
|---|---|---|---|---|
| Searches over arrangements, best first, places free | Arrangement-space search: [Krontiris and Bekris 2015](https://people.cs.rutgers.edu/~kb572/pubs/Krontiris_Bekris_rearrangement_RSS2015.pdf), [Wang, Miao, Bekris 2021](https://arxiv.org/abs/2110.02814) (*method sections*). Places inside the shelf: [Cheong et al. 2020](https://arxiv.org/abs/2003.10863), number of actions as objective: [Nam et al. 2020](https://arxiv.org/abs/2003.11420) (*abstract, method overview*) | They rearrange to given goals, or choose places by a rule after the order. Here object, order and place are one search with a limit on relocations | A state that is an arrangement, with lazy motions, is standard | XC8: the older order "sets, orders, places", drawn lazily, same moves and motions, all of its time for its own proposals |
| Orders and prunes by the smallest set of objects that has to leave | Relaxed plans with reachability in [FFRob](https://arxiv.org/abs/1608.01335) (*read*), [minimum constraint removal](https://motion.cs.illinois.edu/papers/ijrr2014-MCR-preprint.pdf) (*read*) | Computed exactly (few objects), from clearance of the whole arm at the given height, looked up for any arrangement | It is h⁺ on another predicate. An earlier ablation saw hardly any effect of the picks; the larger one below does | JW8 (bound without the picks) |
| Judges motions at the measured shelf height | Reachability and swept volumes at the true geometry are used by every planner that has a model | none in method. The *measured size* of the effect of a wrong height is the contribution | Every sensible user gives the planner the true geometry | JVT8 against JVN8 on new scenes, another IK seed |
| Goes on after the first plan, with one relocation less and new samples | Restarting anytime search: [Richter, Thayer, Ruml 2010](https://ojs.aaai.org/index.php/ICAPS/article/view/13412) (*read in part*). Repeated planning under the cost of the best plan is usual in optimal motion planning and in [TAMP](https://arxiv.org/abs/1903.01006) (*abstract*), [TMIT\\*](https://arxiv.org/abs/2210.09367) (*abstract*) | none. An application | It is the textbook method | Repeated first plans with other seeds, and a second planner, same time |
| *(tested)* Asks again for steps that were dropped only because known ways of the target were shut | Optimistic planning with later sampling: [PDDLStream](https://arxiv.org/abs/1802.08705) (*read, run*). Lazy evaluation of edges: [LazySP](https://arxiv.org/abs/1603.03490) (*abstract, main algorithm*) | A deferred step names the sets of objects that would still have to go in the plane. Only a hand-only proof removes it for good | Both keep an optimistic estimate until a sample says otherwise. This repairs an error that our own bound introduced | The same without this repair, and with random sets of the same number |
| Lazy motions, clearance fields, cached prefixes | LazySP, lazy PRM, colliding poses per roadmap edge (Krontiris and Bekris) | Distance per cell instead of a yes or no | Engineering | none claimed |

**Others looked at.** [Stilman et al. 2007](https://www.ri.cmu.edu/pub_files/pub4/stilman_michael_2007_1/stilman_michael_2007_1.pdf): backward search with swept volumes, adapted as RSC8 earlier. [REAP](https://arxiv.org/abs/2610.23973) (2026): learned preconditions, no code link found on this day. [MO-SeGMan](https://arxiv.org/abs/2511.01476) (2025): the paper names a project page for code, no repository was linked there on this day. [Grasp-conditioned dependency graphs](https://github.com/wanhaoniu/GCDG) (2026): code is released, but it takes blocking objects *out of the scene* and learns from images, so it solves another task. **PDDLStream** is released, general and runs here: it is the external comparison.

**What the tests did to these claims** ([report](../reports/p1b_final_v1_report.md)): against the strongest version of the older order (XC8) the search stands on full shelves and not on easy ones. JW8 loses 5 points, so the picks matter. The restart beats other seeds, but is worse than a second planner that gets the same time (JXC8: −3.8 [−7.5, −0.4]). Asking cut steps again helps (H3b). With it the whole planner was ahead of that rival, +4.6 [1.7, 7.9], but on 168 new pairs it was not ([later study](../reports/p1b_guidance_v1_report.md): +1.2 [−1.2, 3.6]). Whether it matters *which* sets are asked is unresolved, so **no credit for the dependency**. The effect of the height stands with a second seed and with another arm model, but was not clear on 48 other scenes of the same shelf. The later study with its own planned test settles it: +19.6 [12.5, 27.4].

**Consequence.** No single mechanism is new. What can be claimed is the combination, how much each part gives on fresh scenes, and the size of the effect of the shelf height.

## The closest published special planner: Wang, Miao and Bekris

*Added 2026-12-30. [Efficient and High-quality Prehensile Rearrangement in Cluttered and Confined Spaces](https://arxiv.org/abs/2110.02814) (ICRA 2022), read in full; its [follow-up with lazy evaluation](https://arxiv.org/abs/2203.10379), read in full. Not ported and not run, so nothing here says which one is faster.*

| | Wang, Miao, Bekris | Project 1B |
|---|---|---|
| Goal | **every** object has a given goal: arrangement α_I to α_F | **only the target** has one. The others may stand anywhere afterwards |
| What has to be found | an order, and buffers if no order is enough | which objects move at all, where to, in which order |
| Measure | success, time, number of extra (buffer) moves | few relocations of others, at the given height |
| Moves per object | any number (perturbations through buffers inside the shelf) | one |
| State | which objects are at their goals (monotone), arrangements in the outer tree | the arrangement |
| Motion | one roadmap of the arm, made offline for one workspace, each edge labelled with the object positions that it hits | sampled motions at the height of the query, distance of the arm to every cell |
| Another shelf height | not studied. The labels belong to one placement of shelf and arm, so they would have to be made again | the input |
| Guarantee | the monotone solver is complete if the motion planner is | none |
| Reported | 7 to 10 equal cylinders, 3 minutes; follow-up up to 16 | 9 to 12 others, 93.72 s |

- **Not the same problem in either direction.** Theirs with one goal and free ends for the others is not defined: their search needs α_F. One could call it for many guessed α_F, but then the guess is the hard part. Ours cannot sort a shelf.
- **What we share.** One state per arrangement, whatever led there. That loses nothing if objects stand exactly at their goals and motion planning is complete, the setting of their completeness result. With real put-downs and sampled motions this is an assumption. [`p1b-history-v1`](../reports/p1b_history_v1_report.md) measures how far it holds here.
- **Labelled edges** are the closest relative of our clearance fields. A roadmap per height would be a fair way to give their planner the height, at the price of the offline work per height ([an earlier study](../protocols/p1b_table_v1.md) found that such a table did not pay here).
- **For a paper at IROS** a reviewer will ask for this comparison. The honest version is their search with our motions, and α_F chosen by our bound. That is a study of its own.
