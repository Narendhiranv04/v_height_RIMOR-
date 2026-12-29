"""Another arm with the same gripper: the transfer test of Project 1B.

    python -m vheight.p1b.arms build --panda panda_nohand.xml --out panda_xarm_gripper.xml

The arm is the Franka Emika Panda of MuJoCo Menagerie, with its own joints, limits, collision meshes and actuators, bolted to the same
pedestal. The gripper of the xArm7 is mounted on its flange, so grasps, hand clearance and objects stay as they are and only the arm
behind the hand changes. This hybrid has not been built. ``VHEIGHT_ARM`` chooses the arm once per process and becomes part of the name
of the mount, so a trace of one arm is refused by the replay of the other.
"""

import argparse
from functools import lru_cache
import os
from pathlib import Path
import sys

import numpy as np

ARM = os.environ.get("VHEIGHT_ARM", "")                         # path of the model that ``build`` writes; empty: the xArm7
HOME = np.array([0.0, -0.5, 0.0, -2.2, 0.0, 1.7, 0.785])        # rest posture of the null space and first IK start
PEDESTAL = 0.12


def build(panda, hand, out):
    import mujoco
    arm, grip = mujoco.MjSpec.from_file(str(panda)), mujoco.MjSpec.from_file(str(hand))
    for geom in list(arm.geoms):                                # looks only: their meshes are not copied
        if geom.classname.name == "panda/visual":
            arm.delete(geom)
    for mesh in list(arm.meshes):
        if not mesh.name.endswith(("_c", "_c0", "_c1", "_c2")):
            arm.delete(mesh)
    for spec, folder in ((arm, panda), (grip, hand)):
        for mesh in spec.meshes:
            mesh.file = str(Path(folder).resolve().parent / spec.meshdir / mesh.file)
        spec.meshdir = ""
    for material in list(arm.materials):
        arm.delete(material)
    for light in list(arm.lights):
        arm.delete(light)
    arm.option.impratio = 5                                     # the value of the source scene
    for key in list(arm.keys):
        arm.delete(key)
    names = {"link0": "link_base", **{f"actuator{k}": f"act{k}" for k in range(1, 8)}}
    arm.body("link0").pos = [0, 0, PEDESTAL]
    for e in arm.excludes:
        e.bodyname1, e.bodyname2 = names.get(e.bodyname1, e.bodyname1), names.get(e.bodyname2, e.bodyname2)
    arm.body("link0").name = "link_base"
    for a in arm.actuators:
        a.name = names[a.name]
    for a in grip.actuators:
        a.name = "gripper"
    arm.attach(grip, prefix="", site=arm.site("attachment_site"))
    arm.compile()
    text = arm.to_xml().replace("    <default>\n", '    <default class="hand_root">\n')          # the writer leaves this name empty
    mujoco.MjModel.from_xml_string(text)
    Path(out).write_text(text)


def select():
    """Patch the source environment of this process. Call before the first environment is built. Does nothing without ``VHEIGHT_ARM``."""
    from ..hp import mounts
    if not ARM or mounts.UNMEASURED.endswith("@panda"):
        return
    from .. import scene_adapter as adapter
    S, old = adapter.S, "self.q_home = np.array([0.0, -0.25, 0.0, 0.9, 0.0, 1.15, 0.0])"

    def initializer(text, **names):
        if text.count(old) != 1 or text.count("xml_path=XARM7_XML") != 1:
            raise RuntimeError("Pinned scene method changed: __init__")
        space = {**vars(S), **names, "XARM7_XML": ARM}
        exec(compile(text.replace(old, f"self.q_home = np.array({HOME.tolist()})"), "<arm adapter: __init__>", "exec"), space)
        return space["__init__"]

    source, edited = adapter.method_text("__init__")
    reference = type("Reference", (adapter.BaseEnv,), {"__init__": initializer(source)})

    @lru_cache(maxsize=1)
    def nominal_reference():
        """Ready posture of this arm: the same hand pose in front of the shelf as for the xArm7, at the nominal height."""
        root = adapter.read_root(adapter.ROOTS[0])
        env = reference([{**{k: o[k] for k in ("shape", "size", "height", "color")}, "name": o["id"], "cell": tuple(root["initial_cells"][o["id"]])} for o in root["objects"]],
                        scene=S.scene_confined(), verbose=False)
        q = env.q_ready.copy()
        if env._static_hits(q) or env._object_hits(q, every=True):
            raise RuntimeError("INVALID_START at nominal pose")
        q.setflags(write=False)
        return q

    adapter.nominal_reference = nominal_reference
    adapter.PoseEnv._initialize = initializer(edited, build_scene_xml=adapter.build_scene_xml)
    mounts.UNMEASURED += "@panda"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("what", choices=("build",))
    ap.add_argument("--panda", type=Path, required=True)
    ap.add_argument("--hand", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    build(a.panda, a.hand, a.out)


if __name__ == "__main__":
    sys.exit(main())
