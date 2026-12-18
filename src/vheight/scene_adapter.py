"""Pose-specific scene construction with the original teacher and planner."""

from contextlib import contextmanager
from functools import lru_cache
from hashlib import sha256
import inspect
import json
from pathlib import Path
import re
from textwrap import dedent

import numpy as np

from . import ik
from .frames import delta_world, shift_world
from .source import ROOTS, read_root, teacher

BINDING = teacher()
A = BINDING.A
S = A.env()["TS"]
BaseEnv = S.XArm7TableEnv
POS = re.compile(r'\bpos="([^"]+)"')
GRID = re.compile(r'<geom name="grid\d+_(?:col|row)\d+"[^>]*>')
REFERENCE_ROUNDED = [-1.345029, -0.632166, 0.221281, 2.024222, 0.267756, 2.629261, 2.210774]


def translate_xml(element, delta):
    def position(match):
        xyz = np.fromstring(match[1], sep=" ")
        if xyz.shape != (3,):
            raise RuntimeError(f"Expected an XYZ position in {element}")
        return 'pos="' + " ".join(str(float(x)) for x in xyz + delta) + '"'

    result, count = POS.subn(position, element)
    if count != 1:
        raise RuntimeError(f"Expected one position in {element}")
    return result


def scene_at(pose):
    scene = S.scene_confined()
    delta = delta_world(pose)
    scene["y0"] = float(delta[1])
    if np.any(delta):
        for key in ("statics", "decals", "lights"):
            scene[key] = [translate_xml(element, delta) for element in scene[key]]
        scene["ready_p"] = shift_world(scene["ready_p"], pose).tolist()
        scene["levels"][0]["z"] += float(delta[2])
    return scene


def build_scene_xml(objects, scene, **kwargs):
    xml = S.build_scene_xml(objects, scene, **kwargs)
    if not scene["y0"]:
        return xml
    delta = np.array([0., scene["y0"], 0.])
    xml, count = GRID.subn(lambda match: translate_xml(match[0], delta), xml)
    expected = len(scene["levels"]) * (scene["rows"] + scene["cols"] + 2)
    if count != expected:
        raise RuntimeError(f"Expected {expected} generated grid marks, got {count}")
    return xml


RESET_IK = (
    "    q = self.ik_pose(self.ready_p, self.ready_R, self.q_home)\n"
    "    self.q_ready = q if q is not None else self.ik(self.ready_p, self.ready_R, self.q_home, iters=300)"
)
EDITS = {
    "__init__": (),
    "_build_static_ck": (("pos=[(xf + xb) / 2, 0.0,", "pos=[(xf + xb) / 2, self.y0,", 1),),
    "plan_carry_xy": (("np.array([self.x0, 0.0])", "np.array([self.x0, self.y0])", 2),),
    "reset": ((RESET_IK, "    self.q_ready = self.q_ref.copy()", 1),),
    "ik_candidates": ik.CANDIDATE_EDITS,
}


def method_text(name):
    source = dedent(inspect.getsource(getattr(BaseEnv, name)))
    try:
        edited = ik.edit(source, EDITS[name])
    except RuntimeError as error:
        raise RuntimeError(f"Pinned scene method changed: {name}") from error
    return source, edited


if inspect.signature(BaseEnv.ik_candidates).parameters["limit"].default != ik.DEFAULT["ik_limit"]:
    raise RuntimeError("Pinned IK solution limit changed")


def adapted_method(name):
    _, code = method_text(name)
    namespace = vars(S).copy()
    namespace["build_scene_xml"] = build_scene_xml
    exec(compile(code, f"<pose adapter: {name}>", "exec"), namespace)
    return namespace[name]


def vector_hash(q):
    return sha256(np.asarray(q, dtype="<f8").tobytes()).hexdigest()


@lru_cache(maxsize=1)
def nominal_reference():
    root = read_root(ROOTS[0])
    env = BINDING.build(root["objects"], root["initial_cells"])
    q = env.q_ready.copy()
    if q.round(6).tolist() != REFERENCE_ROUNDED:
        raise RuntimeError("Nominal q_ready is on an unexpected IK branch")
    if env._static_hits(q) or env._object_hits(q, every=True):
        raise RuntimeError("INVALID_START at nominal pose")
    q.setflags(write=False)
    return q


def cache_reference(path):
    path = Path(path)
    q = nominal_reference()
    record = {"q_ref": q.tolist(), "sha256_float64_le": vector_hash(q), "root": ROOTS[0]}
    if path.exists() and json.loads(path.read_text()) != record:
        raise RuntimeError("Cached q_ref disagrees with the nominal source")
    path.write_text(json.dumps(record, indent=2) + "\n")
    return record


class PoseEnv(BaseEnv):
    _initialize = adapted_method("__init__")
    _build_static_ck = adapted_method("_build_static_ck")
    plan_carry_xy = adapted_method("plan_carry_xy")
    reset = adapted_method("reset")
    _ik_candidates = adapted_method("ik_candidates")

    def __init__(self, objects, pose=(0., 0.)):
        self.q_ref = nominal_reference()
        # IK sampler parameters are fixed per environment; the default is the pinned source.
        self.ik_params = ik.current()
        self.ik_seed = self.ik_params["ik_seed"]
        self.ik_random_seeds = self.ik_params["ik_random_seeds"]
        scene = scene_at(pose)
        self.y0 = scene["y0"]
        self._initialize(objects, scene=scene, verbose=False)
        if self.static_ck is not None:
            if self.n_branches != ik.DEFAULT["ik_branches"]:
                raise RuntimeError("Pinned IK branch count changed")
            self.n_branches = self.ik_params["ik_branches"]

    def ik_candidates(self, p, R, q_prefer, limit=None):
        limit = self.ik_params["ik_limit"] if limit is None else limit
        return self._ik_candidates(p, R, q_prefer, limit)

    def cell_xy(self, cell):
        xy = super().cell_xy(cell)
        xy[1] += self.y0
        return xy

    def cell_at(self, xy):
        return super().cell_at((xy[0], xy[1] - self.y0))

    def cell_of(self, name):
        cell = super().cell_of(name)
        return None if cell is None else cell[:2]


def build_at(objects, cells, pose):
    return PoseEnv([
        {**{k: obj[k] for k in ("shape", "size", "height", "color")},
         "name": obj["id"], "cell": tuple(cells[obj["id"]])}
        for obj in objects
    ], pose)


@contextmanager
def teacher_at(pose):
    """Bind one pose in the teacher's process-global environment factory."""
    previous = A.build
    A.build = lambda objects, cells: build_at(objects, cells, pose)
    try:
        yield A
    finally:
        A.build = previous
