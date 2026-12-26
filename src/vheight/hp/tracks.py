"""Why the obstruction sets change with the shelf height: every arm posture followed through all heights.

    python -m vheight.hp.tracks --roots DIR --out FILE [--scenes N] [--step 0.01] [--part K/N]

A *track* is one grasp of the target and one IK branch, continued in small steps of the height: the solution at one
height is the IK start at the next. At every height the straight transfer (approach, lift, straight carry, lower,
retreat) is evaluated for the arm and the shelf alone; if it works, its clearance field says which objects at their
starts stop it. So a change of the smallest set between two heights has one of two causes:

  crossing    a posture that works at both heights comes nearer to an object, or moves away from it
  posture     the posture that gave the smallest set begins or stops to work; the reason is recorded

A track that was never found is missing here. The sets are those of the tracked postures, not of all postures.
One row per scene; private, because it names scene and objects.
"""

import argparse
import json
from pathlib import Path
import random

import numpy as np

from . import heights, mounts
from .critical import layer_at
from .motion import DISTINCT, RETREATS, solve_ik, warm
from .planar import TARGET, cell_xy

SEEDS = 5                   # heights at which postures are sampled
JUMP = 0.35                 # rad per step; more is another branch


def reason(value):
    """Short name of a failed arm chain."""
    text = value[1] if isinstance(value, tuple) else ""
    if "hit the" not in text:
        return "reach" if "out of reach" in text else "branch jump" if "jumps" in text else "other"
    hit = text.split("hit the ")[1].split(" near")[0]
    return "arm with itself" if "itself" in hit or "arm" in hit or "link" in hit else hit


class Scene:
    def __init__(self, view, levels):
        self.levels = levels
        self.fields = [layer_at(view, float(h)).fields for h in levels]
        for f in self.fields:
            f.chains.patient = True
        self.start = {o: c for o, c in self.fields[0].start.items() if o != TARGET}
        self.radius, self.tracks = self.fields[0].radius, []

    def follow(self, grasp_id, level, q):
        """Joint positions by level, continued up and down until the posture ends."""
        found = {level: q}
        for step in (1, -1):
            k, now = level + step, q
            while 0 <= k < len(self.levels):
                f = self.fields[k]
                g = f.grasps(TARGET)[grasp_id]
                new, ep, er = solve_ik(f.layer.kinematics, f.env.jrange, f.env.q_home, g["position"][None], g["R"][None], now[None])
                if ep[0] > 1e-3 or er[0] > 1e-2 or np.abs(new[0] - now).max() > JUMP:
                    break
                found[k] = now = new[0]
                k += step
        return found

    def sample(self):
        for level in np.linspace(0, len(self.levels) - 1, SEEDS).round().astype(int):
            f = self.fields[level]
            for grasp_id, branches in f.solve(TARGET).items():
                for q in branches:
                    if q is None or any(t["grasp"] == grasp_id and level in t["q"] and np.linalg.norm(t["q"][level] - q) < DISTINCT
                                        for t in self.tracks):
                        continue
                    self.tracks.append({"grasp": grasp_id, "q": self.follow(grasp_id, int(level), q)})

    def evaluate(self):
        """Per track and level: the margin to every object where the transfer works, else why it does not."""
        from ..scene_adapter import S
        for t in self.tracks:
            t["margin"], t["reason"] = {}, {}
        for k, f in enumerate(self.fields):
            todo = {}
            for i, t in enumerate(self.tracks):
                if k not in t["q"]:
                    continue
                hits = f.env._static_hits(t["q"][k])
                if hits:
                    t["reason"][k] = "grasp", reason((0, f"hit the {', '.join(hits)} near"))
                else:
                    todo[i] = f.grasps(TARGET)[t["grasp"]], i, t["q"][k]
            picks = {p.branch: p for p in f._pick(list(todo.values()), TARGET)} if todo else {}
            line = [f._grasp_xy(TARGET), cell_xy(f.goal)]
            moves = dict(zip(picks, f.moves([(p, line) for p in picks.values()], f.goal))) if picks else {}
            cache, key = f.layer._arm_chains, f.chains.key
            for i, (g, _, q) in todo.items():
                t, at, R = self.tracks[i], g["position"], g["R"]
                if moves.get(i):
                    t["margin"][k] = {o: float(moves[i].margin[c]) for o, c in self.start.items()}
                    continue
                up, there = at + np.array([0, 0, S.CARRY_LIFT]), np.array([*line[1], at[2]])
                over = np.array([*line[1], up[2]])
                for name, *row in (("approach", q, at, [at - g["approach"] * S.PRE_DIST]), ("lift", q, at, [up]),
                                   ("carry", None, up, [over]), ("lower", None, over, [there]),
                                   ("retreat", None, there, [there - g["approach"] * RETREATS[-1]])):
                    chain = key(end if row[0] is None else row[0], *row[1:], R)      # each starts where the last one ended
                    if not isinstance(cache.get(chain), list):
                        break
                    end = cache[chain][-1]
                t["reason"][k] = name, reason(cache.get(chain))

    def sets(self, k):
        """{track: objects that stop it} of the tracks that work at level ``k``."""
        return {i: frozenset(o for o, m in t["margin"][k].items() if m < self.radius[o])
                for i, t in enumerate(self.tracks) if k in t["margin"]}

    def changes(self):
        """Steps at which the size of the smallest set changes, with the cause."""
        found, before = [], self.sets(0)
        for k in range(1, len(self.levels)):
            now = self.sets(k)
            a, b = (min(map(len, s.values()), default=None) for s in (before, now))
            if a != b:
                worse = b is None or a is not None and b > a
                old, new, at = (before, now, k) if worse else (now, before, k - 1)
                best = min(a, b) if None not in (a, b) else a if b is None else b
                winners = [i for i, s in old.items() if len(s) == best]
                stay = [i for i in winners if i in new]
                why = {} if stay else [self.tracks[i]["reason"].get(at, ("grasp", "no IK solution")) for i in winners]
                found.append({"h": float(self.levels[k]), "from": a, "to": b, "cause": "crossing" if stay else "posture",
                              "objects": sorted({o for i in stay for o in old[i] ^ new[i]}), "reasons": why or []})
            before = now
        return found


def scene(view, step):
    low, high = heights.region(mounts.FLOOR, True)
    s = Scene(view, np.round(np.arange(low, high + step / 2, step), 4))
    s.sample()
    s.evaluate()
    smallest = [min(map(len, s.sets(k).values()), default=None) for k in range(len(s.levels))]
    families = [sorted({tuple(sorted(x)) for x in s.sets(k).values() if not any(y < x for y in s.sets(k).values())})
                for k in range(len(s.levels))]
    grasps = s.fields[0].grasps(TARGET)
    return {"levels": s.levels.tolist(), "smallest": smallest, "minimal": families, "changes": s.changes(),
            "radius": {o: s.radius[o] for o in s.start}, "tracks": [
                {"grasp": t["grasp"], "azimuth": grasps[t["grasp"]]["azimuth_deg"], "level": grasps[t["grasp"]]["grasp_level"],
                 "ik": sorted(t["q"]), "margin": t["margin"], "reason": t["reason"]} for t in s.tracks]}


def main(argv=None):
    from ..hv.bank import query_view
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--roots", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--scenes", type=int, default=24)
    ap.add_argument("--step", type=float, default=0.01)
    ap.add_argument("--part", default="0/1")
    args = ap.parse_args(argv)
    mounts.select(mounts.FLOOR)
    warm()
    files = sorted(Path(args.roots).glob("*.json"))
    random.Random(1).shuffle(files)
    k, n = map(int, args.part.split("/"))
    with open(args.out, "a") as out:
        for path in files[:args.scenes][k::n]:
            view = query_view(json.loads(path.read_text()))
            out.write(json.dumps({"scene": path.stem, "objects": len(view["objects"]) - 1, **scene(view, args.step)}) + "\n")
            out.flush()


if __name__ == "__main__":
    main()
