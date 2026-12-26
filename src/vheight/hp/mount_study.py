"""Which part of the mounting decides what the arm can do at a shelf height? Development scenes, no planner.

    python -m vheight.hp.mount_study run --roots DIR --prefixes P... --out OUT.jsonl (simulation host)
    python -m vheight.hp.mount_study model --out MODEL.json                   (simulation host)
    python -m vheight.hp.mount_study report --rows OUT.jsonl --out DIR         (no MuJoCo)
    python -m vheight.hp.mount_study schematic --model MODEL.json --out PREFIX (no MuJoCo)

``run`` asks two questions per scene and height.

*Motions.* A realisation is one grasp of the target with one IK branch; a grasp without any IK solution counts
once. Its straight motion is approach, lift, carry in a straight line to the goal, lower and retreat, arm only.
The path of one realisation does not depend on the mounting, so it is computed once, in the shelf with every part,
and every contact along it is kept by name. A mounting is then the subset of parts that count.

*Clearing sets.* The smallest sets of removed objects for which the guidance (``Hypothetical``) finds the target's
transfer, in an environment really built with that mounting, for sizes up to all objects. A set is only asked if it
contains everything that stops the pick or the hand's place at both ends for some branch; any other set must fail.
A mounting without a part is only searched again if that part alone stopped at least one arm pose of the search with
it. If it never did, every check has the same outcome, and the deterministic search would repeat itself.

``limits`` are a diagnostic of the planner, not a mounting: ``source`` clips the model's joint ranges to +-3.1 rad,
``model`` uses the ranges of the robot file, ``open`` gives every joint +-2 pi, which no real arm has.

A miss is a miss of this finite search: UNKNOWN, never infeasible.
"""

import argparse
from collections import Counter
from itertools import combinations
import json
import math
from pathlib import Path
import time

import numpy as np

from . import mounts
from .streams import TARGET

HEIGHTS = (0.20, 0.305, 0.40, 0.47, 0.55, 0.62, 0.68)
STUDY = (mounts.FLOOR, *mounts.VARIANTS)
LIMITS = ("source", "model", "open")
STAGES = ("grasp", "approach", "lift", "carry", "lower", "retreat")
# contact names of the static checker -> reason, in the order that decides when one waypoint has several
REASONS = {"itself": "self", "link_base": "self", "pedestal": "pedestal or floor", "floor": "pedestal or floor",
           "floor_board": "board", "base": "cabinet", "front_step": "step", "back_wall": "back wall",
           "ceiling": "roof", "arm_ceiling": "arm ceiling"}
KINEMATIC = ("reach", "joint limit", "branch jump")
ORDER = (*KINEMATIC, *dict.fromkeys(REASONS.values()))
OPTIONAL = {"cabinet", "step", "arm ceiling"}                 # parts that some mounting does not have


# ------------------------------------------------------------------------------- pure part: verdicts


def absent(mount, ceiling):
    """Reasons that cannot occur in this mounting."""
    names = {"base": "cabinet", "front_step": "step"}
    return {names[p] for p in mounts.VARIANTS.get(mount, ())} | (set() if ceiling else {"arm ceiling"})


def verdict(record, gone):
    """(stage, reason) that stops a realisation when the parts ``gone`` are not there, or None.

    ``record["events"]``: [[stage, [reasons]], ...] in motion order up to the retreat. ``record["retreats"]``: the
    same for each retreat distance that was tried, any of which is enough; the last one names the reason.
    """
    def first(events):
        for stage, reasons in events:
            left = [r for r in reasons if r not in gone]
            if left:
                return stage, min(left, key=ORDER.index)
        return None
    stopped = first(record["events"])
    if stopped:
        return stopped
    tried = [first(events) for events in record["retreats"]]
    return None if None in tried else tried[-1]


def decided(events):
    """Does some event stop the motion in every mounting?"""
    return any(set(reasons) - OPTIONAL for _, reasons in events)


def smallest(others, needed, ask, largest=None):
    """(size, [sets], questions) of the smallest sets that ``ask`` accepts, or (None, [], n).
    ``needed``: per realisation, objects that must be gone; a set holding none of these is not asked."""
    asked, needed = 0, {frozenset(n) for n in needed}
    for size in range((len(others) if largest is None else largest) + 1):
        found = []
        for chosen in combinations(others, size):
            if any(n <= set(chosen) for n in needed):
                asked += 1
                if ask(chosen):
                    found.append(list(chosen))
        if found:
            return size, found, asked
    return None, [], asked


# --------------------------------------------------------------------------- simulation host: motions


def limits_of(env, limits):
    """Joint ranges [7, 2] for one of ``LIMITS``."""
    if limits == "source":
        return env.jrange.copy()
    if limits == "open":
        return np.tile([-2 * math.pi, 2 * math.pi], (7, 1))
    from ..scene_adapter import S
    return np.array([env.model.jnt_range[env.model.joint(j).id] for j in S.ARM_JOINTS])


def fast_ik(env, ranges):
    """The IK step of ``quick_ik`` for other joint ranges, without changing ``env``."""
    from .hypo import quick_ik
    before = env.jrange, env.ik
    env.jrange = ranges
    quick_ik(env)
    made, (env.jrange, env.ik) = env.ik, before
    return made


def branches(layer, grasps, ranges):
    """{grasp id: [q, ...]} as ``Motion._solve`` finds them, before the check against the shelf."""
    from .motion import distinct_add, ik_starts, solve_ik
    env, P, R, starts, owner = layer.env, [], [], [], []
    for gid, grasp in grasps.items():
        rows = ik_starts(env.q_home, env.q_ready, grasp["position"], layer.n_random, layer.ik_seed)
        starts.append(rows)
        owner += [gid] * len(rows)
        P += [grasp["position"]] * len(rows)
        R += [grasp["R"]] * len(rows)
    q, e_p, e_r = solve_ik(layer.kinematics, ranges, env.q_home, np.array(P), np.array(R), np.concatenate(starts))
    kept = {gid: [] for gid in grasps}
    for k in np.flatnonzero((e_p < 1e-3) & (e_r < 1e-2)):
        distinct_add(kept[owner[k]], q[k].copy())
    return {gid: [q for q in qs if (e := env.pose_error(q, grasps[gid]["position"], grasps[gid]["R"]))[0] < 1e-3
                  and e[1] < 1e-2] for gid, qs in kept.items()}


def contacts(env, q):
    return sorted({REASONS[name] for name in env._static_hits(q)}, key=ORDER.index)


def follow(env, free_ik, stage, q, origin, points, R):
    """The source chain (same densification, tolerances and jump rule), without stopping at a contact that some
    mounting does not have. -> (events, path, complete)"""
    from ..scene_adapter import S
    waypoints = S.densify([np.asarray(origin, float), *(np.asarray(p, float) for p in points)], 0.005)
    events, path = [], [q]

    def bad(new, p):
        ep, er = env.pose_error(new, p, R)
        return ep > 2e-3 or er > 2e-2

    for p in waypoints[1:]:
        new = env.ik(p, R, q, iters=60, tol=2e-4)
        far = bad(new, p)
        hits = [] if far else contacts(env, new)
        if hits and (not events or events[-1][1] != hits):
            events.append([stage, hits])
        if decided(events):
            return events, path, False
        if far or np.abs(new - q).max() > 0.12:
            other = free_ik(p, R, q, iters=60, tol=2e-4)
            limited = not bad(other, p) and np.abs(other - q).max() <= 0.12
            events.append([stage, ["joint limit" if limited else "reach" if far else "branch jump"]])
            return events, path, False
        q = new
        path.append(q)
    return events, path, True


def realisation(env, free_ik, grasp, q, goal):
    """Events of one straight motion, and its path if it is complete."""
    from ..scene_adapter import S
    from .motion import RETREATS
    axis, at, R = grasp["approach"], grasp["position"], grasp["R"]
    up, over, put = at + [0, 0, S.CARRY_LIFT], np.array([*goal, at[2] + S.CARRY_LIFT]), np.array([*goal, at[2]])
    hits = contacts(env, q)
    events, whole = [["grasp", hits]] if hits else [], [q]
    end = q
    for stage, start, origin, points in (("approach", q, at, [at - axis * S.PRE_DIST]), ("lift", q, at, [up]),
                                         ("carry", None, up, [over]), ("lower", None, over, [put])):
        if decided(events):
            break
        more, path, complete = follow(env, free_ik, stage, end if start is None else start, origin, points, R)
        events += more
        whole += path[1:]
        end = path[-1]
        if not complete:
            break
    if decided(events):
        return {"events": events, "retreats": []}, None
    retreats = []
    for distance in RETREATS:
        more, path, _ = follow(env, free_ik, "retreat", end, put, [put - axis * (distance or S.PRE_DIST)], R)
        retreats.append(more)
        if not more:
            break
    return {"events": events, "retreats": retreats}, whole


ARM = ("link2", "link3", "link4", "link5")


def envelope(env, paths):
    """{link: [[x, y, z] low, [x, y, z] high]} of the boxes around the links over all waypoints, metres."""
    import mujoco
    model, data = env.model, mujoco.MjData(env.model)
    geoms = {n: [g for g in range(model.ngeom) if model.geom_bodyid[g] == model.body(n).id] for n in ARM}
    found = {n: [np.full(3, np.inf), np.full(3, -np.inf)] for n in ARM}
    for path in paths:
        for q in path[::4]:
            data.qpos[env.qadr] = q
            mujoco.mj_kinematics(model, data)
            for name, ids in geoms.items():
                for g in ids:
                    turn = data.geom_xmat[g].reshape(3, 3)
                    middle = data.geom_xpos[g] + turn @ model.geom_aabb[g][:3]
                    half = np.abs(turn) @ model.geom_aabb[g][3:]
                    found[name] = [np.minimum(found[name][0], middle - half), np.maximum(found[name][1], middle + half)]
    return {n: [v.round(4).tolist() for v in ends] for n, ends in found.items()} if paths else None


def motions(view, h):
    """Every realisation of the target's straight motion, in the shelf with all parts and the arm ceiling."""
    from .motion import Motion
    with mounts.use(mounts.FLOOR):
        layer = Motion(view, h, allow_untested=True)
    env = layer.env
    ranges, opened = env.jrange, limits_of(env, "open")
    free_ik, env.ik = fast_ik(env, opened), fast_ik(env, ranges)
    env._focus(TARGET)
    grasps, goal = layer.grasps(TARGET), env.cell_xy(tuple(view["goal"]))
    found, records, clear = branches(layer, grasps, ranges), [], []
    missing = {gid: grasps[gid] for gid, qs in found.items() if not qs}
    could = branches(layer, missing, opened) if missing else {}
    for gid, qs in found.items():
        if not qs:
            records.append({"grasp": gid, "retreats": [],
                            "events": [["grasp", ["joint limit" if could[gid] else "reach"]]]})
        for k, q in enumerate(qs):
            record, path = realisation(env, free_ik, grasps[gid], q, goal)
            records.append({"grasp": gid, "branch": k, **record})
            if path is not None and verdict(record, absent(mounts.FLOOR, False)) is None:
                clear.append(path)
    return {"start": layer.start["outcome"], "records": records, "envelope": envelope(env, clear)}


# --------------------------------------------------------------------- simulation host: clearing sets


def guide_with(limits):
    """The guidance class for joint limits: the class itself for ``source``."""
    from .hypo import Guide, Hypothetical, quick_ik
    if limits == "source":
        return Hypothetical

    class Wide(Guide):
        def __init__(self, *args, **options):
            super().__init__(*args, **options)
            self.env.jrange = limits_of(self.env, limits)
            quick_ik(self.env)

    return type("WideHypothetical", (Hypothetical,), {"Layer": Wide})


def needed(guide, goal):
    """Per branch of the target that can be picked by the arm alone: the objects that stop its approach or lift, or
    take the hand's place at the start or the goal. The guidance refuses the branch while one of them stands."""
    from ..scene_adapter import S
    from .hypo import placement
    from .motion import Failure, carry_overlaps
    layer, env, found = guide.layer, guide.env, []
    guide.put(placement(guide.names))
    env._focus(TARGET)
    table = layer.grasps(TARGET)
    try:
        for gid, kept in layer.solutions(TARGET).items():
            grasp = table[gid]
            env._check_width = grasp["open_width"]
            at, axis = grasp["position"], grasp["approach"]
            ends = {*carry_overlaps(env, TARGET, grasp, at[:2]), *carry_overlaps(env, TARGET, grasp, env.cell_xy(goal))}
            for q in kept:
                try:
                    _, back = layer.arm_chain("approach", q, at, [at - axis * S.PRE_DIST], grasp)
                    _, lift = layer.arm_chain("lift", q, at, [at + np.array([0, 0, S.CARRY_LIFT])], grasp)
                except Failure:
                    continue
                found.append(ends.union(*(env._object_hits(p) for p in (*back[1:], *lift[1:]))))
    finally:
        env._check_width = None
    return found


def clearing(view, h, mount, ceiling, limits="source", prune=True, seed=7):
    """The smallest clearing sets of one configuration. ``alone``: how many checked arm poses were stopped by parts
    that a study variant leaves out and by nothing else."""
    from .hypo import placement
    with mounts.use(mount):
        guide = guide_with(limits)(view, h, ik_seed=seed, ceiling_relaxed=not ceiling, allow_untested=True)
    guide.layer.footprint_first = prune                     # M6's memory: same answers, fewer chains
    env, alone = guide.env, Counter()
    checked = env._static_hits

    def static_hits(q):
        hits = checked(q)
        if hits and set(hits) <= {"base", "front_step"}:
            alone.update(name for name, parts in mounts.VARIANTS.items() if set(hits) <= set(parts))
        return hits

    env._static_hits = static_hits
    goal, others = tuple(view["goal"]), [n for n in guide.names if n != TARGET]
    size, sets, asked = smallest(others, needed(guide, goal) if prune else [()],
                                 lambda gone: guide.ask(placement(guide.names, removed=gone), TARGET, goal).ok)
    return {"mount": mount, "ceiling": ceiling, "limits": limits, "start": guide.layer.start["outcome"],
            "objects": len(others), "least": size, "sets": sets, "questions": asked, "alone": dict(alone)}


def mountings(view, h, ceiling):
    """``clearing`` for every mounting; one that cannot differ from ``floor_cabinet`` is copied (``same_run``)."""
    full = clearing(view, h, mounts.FLOOR, ceiling)
    return [full] + [clearing(view, h, m, ceiling) if full["alone"].get(m) else {**full, "mount": m, "same_run": True}
                     for m in mounts.VARIANTS]


def scenes(args):
    """The first ``--each`` scenes by name of every prefix, taken in turn."""
    names = sorted(p.name for p in Path(args.roots).glob("*.json"))
    groups = [[n for n in names if n.startswith(prefix)][:args.each] for prefix in args.prefixes]
    return list(enumerate(n for some in zip(*groups) for n in some))


def run(args):
    from ..hv.bank import query_view
    from .motion import warm
    warm()
    began = time.process_time()
    with Path(args.out).open("x") as handle:              # scene by scene, so that a stop leaves complete scenes
        for scene, name in scenes(args):
            view = query_view(json.loads((Path(args.roots) / name).read_text()))
            for h in args.heights:
                if time.process_time() - began > args.cpu:
                    print("CPU cap reached", flush=True)
                    return
                t0 = time.process_time()
                if args.repeat:                           # noise of the finite IK sample: another seed, one configuration
                    row = {"scene": scene, "h": h, "repeat": clearing(view, h, mounts.FLOOR, False, seed=8)}
                    handle.write(json.dumps(row) + "\n")
                    continue
                row = {"scene": scene, "h": h, "motions": motions(view, h)}
                t1 = time.process_time()
                row["clearing"] = [r for ceiling in (False, True) for r in mountings(view, h, ceiling)] + [
                    clearing(view, h, mounts.FLOOR, False, limit) for limit in LIMITS[1:]]
                row["cpu_s"] = [round(t1 - t0, 2), round(time.process_time() - t1, 2)]
                handle.write(json.dumps(row) + "\n")
                handle.flush()
                print(scene, h, row["cpu_s"], flush=True)


# --------------------------------------------------------------- simulation host: the nominal model as drawn


def outline(points):
    from scipy.spatial import ConvexHull
    return np.round(points[ConvexHull(points).vertices], 4).tolist()


def model(args):
    """Extents of the shelf parts and outlines of the arm in the compiled nominal model, for the schematic.
    The scene is one isolated object; the arm is drawn at the start pose and at a grasp of that object."""
    import mujoco
    from .calibrate import lone_view
    from .heights import NOMINAL
    from .motion import Motion, warm
    warm()
    with mounts.use(mounts.FLOOR):
        layer = Motion(lone_view("typical", (3, 3), (5, 5)), NOMINAL)
    env, data, boxes, arms = layer.env, None, {}, {}
    box, cylinder, mesh_type = (int(getattr(mujoco.mjtGeom, f"mjGEOM_{n}")) for n in ("BOX", "CYLINDER", "MESH"))
    for m in (env.model, env.static_ck.m):
        for g in range(m.ngeom):
            name, kind = m.geom(g).name, int(m.geom_type[g])
            if name in REASONS and kind in (box, cylinder):
                size = m.geom_size[g] if kind == box else m.geom_size[g][[0, 0, 1]]
                boxes[name] = [(m.geom_pos[g] - size).round(4).tolist(), (m.geom_pos[g] + size).round(4).tolist()]
    m, data = env.model, mujoco.MjData(env.model)
    found = [q for kept in layer.solutions(TARGET).values() for q in kept]
    poses = {"start": env.q_ref, "grasp": min(found, key=lambda q: np.linalg.norm(q - env.q_ref))}
    for pose, q in poses.items():
        data.qpos[:] = env.data.qpos
        data.qpos[env.qadr] = q
        mujoco.mj_forward(m, data)
        links = {}
        for g in env._robot_geoms:
            if int(m.geom_type[g]) == mesh_type:
                mesh = m.geom_dataid[g]
                a, n = m.mesh_vertadr[mesh], m.mesh_vertnum[mesh]
                points = m.mesh_vert[a:a + n] @ data.geom_xmat[g].reshape(3, 3).T + data.geom_xpos[g]
                links.setdefault(m.body(m.geom_bodyid[g]).name, []).append(
                    {"side": outline(points[:, [0, 2]]), "top": outline(points[:, [0, 1]])})
        arms[pose] = {"links": links, "joints": {f"link{k}": data.body(f"link{k}").xpos.round(4).tolist()
                                                 for k in range(1, 8)}}
    grid = {"x0": env.x0, "pitch": env.pitch, "rows": env.rows, "cols": env.cols}
    item = layer.initial[TARGET].round(4).tolist()
    Path(args.out).write_text(json.dumps({
        "h": NOMINAL, "boxes": boxes, "arms": arms, "grid": grid, "base": env.model.body("link_base").pos.tolist(),
        "object": {"at": item, "size": layer.view["objects"][0]["size"], "height": layer.view["objects"][0]["height"]},
        "clearance": env.levels[0]["clearance"], "joint2": arms["start"]["joints"]["link2"]}, indent=1) + "\n")


# --------------------------------------------------------------------------------------- figures, no MuJoCo

INK, SOFT_INK, MARK = "#191919", "#666666", "#1757ac"


def save(fig, out):
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    for kind, options in (("png", {"dpi": 170}), ("svg", {"metadata": {"Date": None}})):
        fig.savefig(f"{out}.{kind}", facecolor="white", **options)


def dimension(ax, letter, a, b, at=.5, text="", side="left", shift=0.0):
    """A dimension line from ``a`` to ``b`` with its letter in a circle and the model value beside it."""
    if a != b:
        ax.annotate("", b, a, arrowprops={"arrowstyle": "<->", "color": MARK, "lw": 1.3, "shrinkA": 0, "shrinkB": 0},
                    zorder=8)
    x, y = a[0] + (b[0] - a[0]) * at, a[1] + (b[1] - a[1]) * at
    ax.text(x, y, letter, color="white", fontsize=9.5, weight="bold", ha="center", va="center", zorder=10,
            bbox={"boxstyle": "circle,pad=0.22", "fc": MARK, "ec": "white", "lw": 1})
    if text:
        dx, dy, ha, va = {"left": (-.03, 0, "right", "center"), "right": (.03, 0, "left", "center"),
                          "up": (0, .032, "center", "bottom"), "down": (0, -.032, "center", "top")}[side]
        ax.text(x + dx + shift, y + dy, text, color=INK, fontsize=8.6, ha=ha, va=va, zorder=9, linespacing=1.15,
                bbox={"fc": "white", "ec": "none", "alpha": .85, "pad": .8})


GROUPS = (("Valid motion", ("valid",), "#257de0"), ("Arm ceiling (planner only)", ("arm ceiling",), "#ec4647"),
          ("Shelf board", ("board",), "#f2a600"),
          ("Cabinet, step, back wall, roof", ("cabinet", "step", "back wall", "roof", "pedestal or floor"), "#00b894"),
          ("Arm with itself", ("self",), "#6a4ce2"), ("Joint limit", ("joint limit",), "#ee7fac"),
          ("Reach", ("reach",), "#7d828a"), ("Jump between IK branches", ("branch jump",), "#c3c7cd"))


def change(a, b):
    """How the smallest clearing sets go from configuration ``a`` to ``b``."""
    if a["least"] is None or b["least"] is None:
        return "same" if a["least"] == b["least"] else "unknown"
    if a["least"] != b["least"]:
        return "larger" if b["least"] > a["least"] else "smaller"
    return "same" if sorted(a["sets"]) == sorted(b["sets"]) else "other sets"


def comparisons(rows, repeats):
    """[(label, {h: [change per scene]})]. The first configuration of a pair is the reference."""
    table = {(r["scene"], r["h"], c["mount"], c["ceiling"], c["limits"]): c for r in rows for c in r["clearing"]}
    again = {(r["scene"], r["h"]): r["repeat"] for r in repeats}
    here = sorted({(r["scene"], r["h"]) for r in rows})
    full, plain = (mounts.FLOOR, False, "source"), lambda mount, ceiling=False: (mount, ceiling, "source")
    wanted = [("Shelf height, against 0.55 m", lambda s, h: ((s, .55, *full), (s, h, *full))),
              ("Arm ceiling added", lambda s, h: ((s, h, *full), (s, h, *plain(mounts.FLOOR, True)))),
              ("Front step removed", lambda s, h: ((s, h, *full), (s, h, *plain("floor_cabinet_no_step")))),
              ("Cabinet removed, step kept", lambda s, h: ((s, h, *full), (s, h, *plain("wall_board_step")))),
              ("Cabinet and step removed", lambda s, h: ((s, h, *full), (s, h, *plain("wall_board")))),
              ("Front step removed, arm ceiling on", lambda s, h: ((s, h, *plain(mounts.FLOOR, True)),
                                                                   (s, h, *plain("floor_cabinet_no_step", True)))),
              ("Cabinet and step removed, arm ceiling on", lambda s, h: ((s, h, *plain(mounts.FLOOR, True)),
                                                                         (s, h, *plain("wall_board", True)))),
              ("Joint limits: ranges of the robot file", lambda s, h: ((s, h, *full), (s, h, mounts.FLOOR, False, "model"))),
              ("Joint limits: opened to +-2 pi", lambda s, h: ((s, h, *full), (s, h, mounts.FLOOR, False, "open")))]
    result = []
    for label, pair in wanted:
        found = {}
        for s, h in here:
            a, b = pair(s, h)
            if a in table and b in table:
                found.setdefault(h, []).append(change(table[a], table[b]))
        result.append((label, found))
    found = {}
    for s, h in here:
        if (s, h) in again:
            found.setdefault(h, []).append(change(table[(s, h, *full)], again[s, h]))
    return result + [("Control: same geometry, other IK seed", found)]


def write_csv(path, rows):
    import csv
    with Path(path).open("w", newline="") as handle:
        writer = csv.DictWriter(handle, list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def report(args):
    from .figures import pyplot
    rows, repeats = ([json.loads(line) for line in Path(p).read_text().splitlines()] if p else []
                     for p in (args.rows, args.repeats))
    out, hs = Path(args.out), sorted({r["h"] for r in rows})
    out.mkdir(parents=True, exist_ok=True)
    counts = []
    for mount in STUDY:
        for ceiling in (False, True):
            gone = absent(mount, ceiling)
            for h in hs:
                found, any_valid = Counter(), 0
                for r in (r for r in rows if r["h"] == h):
                    reasons = [(verdict(q, gone) or ("", "valid"))[1] for q in r["motions"]["records"]]
                    found.update(reasons)
                    any_valid += "valid" in reasons
                sets = [c for r in rows if r["h"] == h for c in r["clearing"]
                        if (c["mount"], c["ceiling"], c["limits"]) == (mount, ceiling, "source")]
                known = [c["least"] for c in sets if c["least"] is not None]
                counts.append({"mount": mount, "with_arm_ceiling": ceiling, "h_m": h, "scenes": len(sets),
                               "scenes_with_a_valid_motion": any_valid, "realisations": sum(found.values()),
                               **{k.replace(" ", "_"): found[k] for k in ("valid", *ORDER)},
                               "clearing_sets_known": len(known), "mean_smallest_set": round(float(np.mean(known)), 3)})
    write_csv(out / "mount_reasons.csv", counts)
    compared = comparisons(rows, repeats)
    write_csv(out / "mount_changes.csv", [
        {"comparison": label, "h_m": h, "scenes": len(v), **{k.replace(" ", "_"): v.count(k) for k in (
            "larger", "smaller", "other sets", "same", "unknown")}} for label, found in compared for h, v in found.items()])

    plt = pyplot()
    fig = plt.figure(figsize=(12.6, 9.2))
    axes = [fig.add_axes(box) for box in ((.055, .555, .43, .28), (.54, .555, .43, .28))]
    for ax, ceiling, title in zip(axes, (False, True), ("Arm ceiling off", "Arm ceiling on")):
        part = [c for c in counts if c["mount"] == mounts.FLOOR and c["with_arm_ceiling"] == ceiling]
        low = np.zeros(len(part))
        for label, reasons, colour in GROUPS:
            share = np.array([sum(c[r.replace(" ", "_")] for r in reasons) / c["realisations"] for c in part])
            ax.bar(range(len(part)), share, .62, low, color=colour, ec="white", lw=1.2, label=label)
            if label == "Valid motion":
                for k, v in enumerate(share):
                    ax.text(k, 1.015, f"{v:.0%} valid", ha="center", va="bottom", color=INK, fontsize=8.5)
            low += share
        ax.set_ylim(0, 1)
        ax.set_title(title, pad=18)
        ax.set_yticks([0, .5, 1], ["0%", "50%", "100%"])
        ax.set_xticks(range(len(hs)), [f"{h:g}" for h in hs])
        ax.set_xlabel("Shelf height (m)")
    fig.text(.012, .975, "What stops the arm, and what changes the objects that must move", fontsize=13.5, weight="bold", va="top")
    fig.text(.012, .938, "Straight motions of the target, arm only, mounting floor_cabinet: valid, or the first thing in the way",
             fontsize=10, va="top")
    fig.legend(*axes[0].get_legend_handles_labels(), loc="upper left", bbox_to_anchor=(.005, .922), ncol=8, frameon=False,
               fontsize=8.3, handlelength=1, columnspacing=1.1, handletextpad=.4)
    n = len({r["scene"] for r in rows})
    fig.text(.012, .485, f"Scenes of {n} whose smallest clearing sets change (+ needs more objects, - needs fewer, ? no set found, rest: other sets of the same size)",
             fontsize=10, va="top")
    ax = fig.add_axes((.29, .06, .68, .375))
    ramp = ("#ffffff", "#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac")
    for y, (label, found) in enumerate(compared):
        for x, h in enumerate(hs):
            v = found.get(h, [])
            if not v or (y == 0 and h == .55):
                ax.text(x, y, "reference" if v else "not run", ha="center", va="center", color=SOFT_INK, fontsize=8.5)
                continue
            moved = len(v) - v.count("same")
            level = 0 if not moved else 1 + min(5, int(6 * (moved - 1) / len(v)))
            ax.add_patch(plt.Rectangle((x - .48, y - .45), .96, .9, fc=ramp[level], ec="#e3e3e3" if not level else "none"))
            lost = f", ?{v.count('unknown')}" if "unknown" in v else ""
            size = f"  (+{v.count('larger')}, -{v.count('smaller')}{lost})" if moved else ""
            ax.text(x, y, f"{moved}{size}", ha="center", va="center", fontsize=9, color="white" if level > 3 else INK)
    ax.set(xlim=(-.5, len(hs) - .5), ylim=(len(compared) - .5, -.5))
    ax.set_xticks(range(len(hs)), [f"{h:g} m" for h in hs])
    ax.set_yticks(range(len(compared)), [c[0] for c in compared], color=INK)
    for spine in ax.spines.values():
        spine.set_visible(False)
    fig.text(.012, .012, "Old development scenes. Sets come from a finite search: a set that is not found is unknown, not infeasible.",
             fontsize=8.3, color=SOFT_INK)
    save(fig, out / "mount_mechanisms")


def schematic(args):
    from .figures import pyplot
    plt = pyplot()
    from matplotlib.patches import Polygon, Rectangle
    m = json.loads(Path(args.model).read_text())
    boxes, grid, h, (item, size, tall) = m["boxes"], m["grid"], m["h"], (m["object"][k] for k in ("at", "size", "height"))
    colour = {"base": "#c3c7cd", "front_step": "#9aa1ab", "floor_board": "#e9dcc3", "ceiling": "#e9dcc3",
              "back_wall": "#e9dcc3", "pedestal": "#7d828a"}
    fig, (side, top) = plt.subplots(1, 2, figsize=(14.4, 7.5), gridspec_kw={"width_ratios": [1.24, 1]})
    fig.subplots_adjust(left=.01, right=.99, top=.87, bottom=.05, wspace=.02)
    for ax, view, u, v in ((side, "side", 0, 2), (top, "top", 0, 1)):
        for name, (low, high) in boxes.items():
            if name in colour and not (view == "top" and name in ("ceiling", "base", "pedestal")):
                ax.add_patch(Rectangle((low[u], low[v]), high[u] - low[u], high[v] - low[v], fc=colour[name],
                                       ec="#5b6068", lw=.9, zorder=2))
        for pose, alpha, z in (("start", .16, 4), ("grasp", .55, 5)):
            for shapes in m["arms"][pose]["links"].values():
                for shape in shapes:
                    ax.add_patch(Polygon(shape[view], fc="#8d949e", ec="#3f444b", lw=.6, alpha=alpha, zorder=z))
        ax.set_aspect("equal")
        ax.axis("off")
    x0, x1 = boxes["floor_board"][0][0], boxes["floor_board"][1][0]
    half, wall, roof = boxes["floor_board"][1][1], boxes["back_wall"][0][0], boxes["ceiling"][0][2]
    step, board, base = boxes["front_step"], boxes["floor_board"][0][2], m["base"][2]
    first = grid["x0"] - grid["rows"] * grid["pitch"] / 2

    side.set(xlim=(-.86, 1.1), ylim=(-.14, 1.22))
    side.plot([-.84, 1.1], [0, 0], color=INK, lw=1.6, zorder=3)
    side.text(1.09, -.016, "room floor", ha="right", va="top", fontsize=8.6, color=SOFT_INK)
    side.add_patch(Rectangle((item[0] - size, h), 2 * size, tall, fc="#7cc48a", ec="#2f6b3c", lw=.8, zorder=3))
    for y, start, end in ((base, -.60, -.06), (h, -.44, x0), (step[1][2], -.17, step[0][0])):
        side.plot([start, end], [y, y], color=MARK, lw=.7, ls=":", zorder=1)
    side.plot([0, 0], [-.10, 1.05], color=MARK, lw=.8, ls="-.", zorder=6)
    side.text(0, 1.055, "joint 1 axis", ha="center", va="bottom", fontsize=8.6, color=MARK)
    side.plot(0, base, marker="o", ms=5, color=MARK, zorder=9)
    side.annotate("base frame origin,\nmounting plate", (0, base), (-.13, .235), fontsize=8.6, ha="right", color=INK,
                  arrowprops={"arrowstyle": "-", "color": SOFT_INK, "lw": .8})
    dimension(side, "B", (-.57, 0), (-.57, base), .5, f"base height\n{base:.2f} m")
    dimension(side, "A", (-.42, 0), (-.42, h), .75, f"shelf height h\n{h:.2f} m in this drawing\n(studied 0.15 to 0.68)")
    side.plot([x0, x0], [.55, .76], color=MARK, lw=.7, ls=":", zorder=1)
    dimension(side, "C", (0, .735), (x0, .735), .5)
    side.annotate(f"stand-off {x0:.3f} m", (.055, .75), (-.17, .80), fontsize=8.6, ha="right", color=INK,
                  arrowprops={"arrowstyle": "-", "color": SOFT_INK, "lw": .8})
    dimension(side, "E", (.60, h), (.60, roof), .62, f"clear height\n{roof - h:.2f} m")
    dimension(side, "F", (.77, board), (.77, h), .5, f"board {h - board:.2f} m thick", "right")
    dimension(side, "G", (.43, 0), (.43, board), .5, "closed cabinet, front face\nflush with the board edge,\ndown to the floor", "right")
    dimension(side, "H", (-.14, 0), (-.14, step[1][2]), .5, f"step {step[1][2]:.2f} m high")
    dimension(side, "H", (step[0][0], -.045), (x0, -.045), .5,
              f"step {x0 - step[0][0]:.3f} m deep, starts {step[0][0]:.2f} m from the axis", "down", .16)
    dimension(side, "I", (x0, 1.085), (wall, 1.085), .5, f"front edge to back wall {wall - x0:.2f} m", "up")
    elbow = m["arms"]["grasp"]["joints"]["link4"]
    dimension(side, "K", (elbow[0] - .07, elbow[2] + .21), (elbow[0] - .07, elbow[2] + .21), 0, "")
    side.annotate("anything the elbow\ncould meet here", (elbow[0] - .10, elbow[2] + .215), (-.17, .93), fontsize=8.6, ha="right",
                  color=INK, arrowprops={"arrowstyle": "-", "color": SOFT_INK, "lw": .8})
    side.set_title("Side view", loc="left", fontsize=11, color=INK, x=.02)

    top.set(xlim=(-.44, 1.10), ylim=(-.62, .54))
    for r in range(grid["rows"]):
        for c in range(grid["cols"]):
            top.add_patch(Rectangle((first + r * grid["pitch"], (c - grid["cols"] / 2) * grid["pitch"]), grid["pitch"],
                                    grid["pitch"], fc="none", ec="#a89878", lw=.6, zorder=2.5))
    top.add_patch(plt.Circle(item[:2], size, fc="#7cc48a", ec="#2f6b3c", lw=.8, zorder=3))
    top.plot([-.30, .93], [0, 0], color=MARK, lw=.8, ls="-.", zorder=6)
    top.text(.94, 0, "shelf centre\nline", va="center", fontsize=8.6, color=MARK)
    top.plot(0, 0, marker="o", ms=5, color=MARK, zorder=9)
    dimension(top, "C", (0, -.47), (x0, -.47), .5, f"stand-off\n{x0:.3f} m", "down")
    top.plot([0, 0], [-.50, 0], color=MARK, lw=.7, ls=":", zorder=6)
    top.plot([x0, x0], [-.50, -half], color=MARK, lw=.7, ls=":", zorder=6)
    dimension(top, "D", (-.25, 0), (-.25, 0), 0, "lateral offset of the\naxis from the centre\nline: 0", "up")
    dimension(top, "L", (-.25, -.15), (-.25, -.15), 0, "turn of the base\nagainst the shelf: 0 deg", "down")
    dimension(top, "I", (x0, .475), (wall, .475), .5, f"{wall - x0:.2f} m", "up")
    dimension(top, "J", (.77, -half), (.77, half), .78, f"board {2 * half:.2f} m\nwide", "right")
    for sign, word in ((1, "left"), (-1, "right")):
        top.text(.45, sign * (half + .012), f"{word} side open", ha="center", va="bottom" if sign > 0 else "top", fontsize=8.6, color=SOFT_INK)
    dimension(top, "J", (.62, -half - .05), (.62, -half - .05), 0, "nearest wall, post or cable\non each side", "down")
    dimension(top, "M", (x0, -.335), (first + grid["pitch"] / 2, -.335), .5, "", "down")
    top.text(first + .06, -.335, f"front edge to first row {first + grid['pitch'] / 2 - x0:.4f} m,\ncell pitch {grid['pitch']:.3f} m",
             fontsize=8.6, va="center", color=INK, zorder=9, bbox={"fc": "white", "ec": "none", "alpha": .85, "pad": .8})
    elbow = m["arms"]["grasp"]["joints"]["link4"]
    dimension(top, "K", (elbow[0] - .12, elbow[1] - .09), (elbow[0] - .12, elbow[1] - .09), 0)
    top.text(.128, -.30, "step", rotation=90, ha="center", va="center", fontsize=8, color="white", zorder=3)
    top.set_title("Top view (roof not drawn)", loc="left", fontsize=11, color=INK, x=.02)
    fig.text(.012, .965, "What to measure on the real rig", fontsize=15, weight="bold", color=INK)
    fig.text(.012, .928, "Every number here is a value of the simulation model. None is a measurement.", fontsize=11, color="#b3261e")
    fig.text(.012, .022, "Drawn from the compiled nominal model with one object. Arm: dark = grasping it, light = start pose. "
             "Letters are those of the checklist.", fontsize=9, color=SOFT_INK)
    save(fig, args.out)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="command", required=True)
    p = sub.add_parser("run")
    p.add_argument("--roots", required=True)
    p.add_argument("--prefixes", nargs="+", required=True, help="scene name prefixes, one group each")
    p.add_argument("--each", type=int, default=6)
    p.add_argument("--heights", type=float, nargs="+", default=list(HEIGHTS))
    p.add_argument("--repeat", action="store_true", help="only the sets of the first configuration, second IK seed")
    p.add_argument("--cpu", type=float, default=7000, help="stop before a new pair after this many CPU seconds")
    p.add_argument("--out", required=True)
    p = sub.add_parser("model")
    p.add_argument("--out", required=True)
    p = sub.add_parser("report")
    p.add_argument("--rows", required=True)
    p.add_argument("--repeats")
    p.add_argument("--out", required=True)
    p = sub.add_parser("schematic")
    p.add_argument("--model", required=True)
    p.add_argument("--out", required=True)
    args = ap.parse_args(argv)
    {"run": run, "model": model, "report": report, "schematic": schematic}[args.command](args)


if __name__ == "__main__":
    main()
