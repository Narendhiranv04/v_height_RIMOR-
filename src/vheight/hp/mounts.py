"""How the shelf stands on the floor when its height changes. No MuJoCo import.

``translated``    ``rimor-hp-v1``: every shelf part moves with the shelf. Below 0.55 m the cabinet and the
                  front step sink into the floor (the step is gone below 0.47 m); above it they float.
``floor_cabinet`` the cabinet body stands on the floor and is as tall as the shelf needs; the front step is
                  part of its foot and stays on the floor, 0 to 0.08 m, at every height. Shelf board, back
                  wall, roof, objects and the planner's arm ceiling move with the shelf as before.

Three study variants (``VARIANTS``) leave parts of ``floor_cabinet`` out, to separate what each part does.
They add no dimension of their own and no planner comparison uses them:

``floor_cabinet_no_step``  without the front step
``wall_board``             shelf board, back wall and roof only, as if held by the wall: no cabinet, no step
``wall_board_step``        ``wall_board`` with the front step still on the floor

At 0.55 m ``translated`` and ``floor_cabinet`` give the source scene exactly. ``floor_cabinet`` is an engineering assumption (a cabinet
built, or jacked, to the wanted height). It is not a measurement of a real rig.

Two dimensions of the rig that nobody has measured can be varied for a sensitivity study, by environment variables
that are read once per process: ``VHEIGHT_SETBACK`` moves the whole shelf with its cells away from the robot (m,
added to the source value; C of the mounting sheet), ``VHEIGHT_ROOF`` sets the free height between shelf board and
roof (m, 0.60 in the source; E of the sheet). They are part of the name of the mount. The start configuration of the
arm stays. The roof is a part of the shelf. The planner's arm ceiling (``ceiling_relaxed``) is a rule, not a part.

The choice is one setting per process, because every environment (planning, execution, replay, film)
must be built with it. ``Motion`` records it, a trace stores it and a replay refuses another one.
"""

from contextlib import contextmanager
import os
import re

LEGACY = "translated"
FLOOR = "floor_cabinet"
MOUNTS = (LEGACY, FLOOR)
VARIANTS = {"floor_cabinet_no_step": ("front_step",),          # study variant: parts of ``floor_cabinet`` left out
            "wall_board": ("base", "front_step"), "wall_board_step": ("base",)}
BOARD, STEP_TOP = 0.03, 0.08           # m, source scene: thickness of the shelf board, top of the front step
LOWEST = BOARD + STEP_TOP              # below this the step would be higher than the cabinet it belongs to

SETBACK = float(os.environ.get("VHEIGHT_SETBACK", 0.0))
ROOF = float(os.environ.get("VHEIGHT_ROOF", 0.60))
UNMEASURED = f"@C{SETBACK:+.3f}E{ROOF:.3f}" if SETBACK or ROOF != 0.60 else ""

_current = LEGACY


def current():
    return _current + UNMEASURED


def check(name):
    if name not in MOUNTS and name not in VARIANTS:
        raise ValueError(f"Unknown mount {name!r}, one of {(*MOUNTS, *VARIANTS)}")
    return name


def select(name):
    """Set the mount of this process."""
    global _current
    _current = check(name)


@contextmanager
def use(name):
    before = _current
    select(name.removesuffix(UNMEASURED))
    try:
        yield
    finally:
        select(before)


def _named(elements, name):
    found = [k for k, e in enumerate(elements) if f'name="{name}"' in e]
    if len(found) != 1:
        raise RuntimeError(f"Expected one shelf part {name}, got {len(found)}")
    return found[0]


def _with_z(element, low, high):
    """The box ``element`` with its vertical extent replaced."""
    def new(value):
        return lambda m: f'{m[1]}="' + " ".join([*m[2].split()[:2], repr(value)]) + '"'
    for key, value in (("pos", (low + high) / 2), ("size", (high - low) / 2)):
        element, count = re.subn(rf'\b({key})="([^"]+)"', new(value), element)
        if count != 1:
            raise RuntimeError(f"Expected one {key} in {element}")
    return element


def on_floor(scene, source, h):
    """``scene`` (translated shelf at elevation ``h``) with cabinet and step as in ``source``, on the floor."""
    if h < LOWEST:
        raise ValueError(f"The cabinet needs a shelf height of at least {LOWEST} m, got {h}")
    parts, nominal = list(scene["statics"]), source["statics"]
    parts[_named(parts, "front_step")] = nominal[_named(nominal, "front_step")]
    if h != source["levels"][0]["z"]:
        parts[_named(parts, "base")] = _with_z(nominal[_named(nominal, "base")], 0.0, h - BOARD)
    return {**scene, "statics": parts}


def without(scene, names):
    """``scene`` with the named shelf parts left out."""
    gone = {_named(scene["statics"], name) for name in names}
    return {**scene, "statics": [e for k, e in enumerate(scene["statics"]) if k not in gone]}


@contextmanager
def building(h):
    """Environments built inside get the current mount. Only the build reads it."""
    if _current == LEGACY:
        if UNMEASURED:
            raise ValueError("Other dimensions are defined for the shelf on the floor only")
        yield
        return
    from .. import scene_adapter as adapter
    before, source, x0 = adapter.scene_at, adapter.S.scene_confined, adapter.S.SHELF66["x0"]

    def scene_at(pose):
        if pose[0]:
            raise ValueError("This mount is defined for u = 0 only")
        return without(on_floor(before(pose), adapter.S.scene_confined(), h), VARIANTS.get(_current, ()))

    adapter.scene_at = scene_at
    if UNMEASURED:
        adapter.nominal_reference()                        # the start configuration belongs to the source scene
        adapter.S.scene_confined, adapter.S.SHELF66["x0"] = (lambda: source(ROOF)), x0 + SETBACK
    try:
        yield
    finally:
        adapter.scene_at, adapter.S.scene_confined, adapter.S.SHELF66["x0"] = before, source, x0
