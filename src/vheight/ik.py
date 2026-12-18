"""Explicit, logged parameters of the teacher's shelf grasp-IK sampler (P3-K1).

The pinned teacher seeds ``XArm7TableEnv.ik_candidates`` from a fixed source constant:
five deterministic seeds, then ``np.random.default_rng(7)`` for 12 perturbed seeds, keeping
at most ``limit=4`` structure-clear solutions, and ``plan_pick_place`` tries
``n_branches = 4`` of them. The adapter replaces those constants by the values here.
``DEFAULT`` reproduces the source exactly. No MuJoCo import.
"""

from contextlib import contextmanager
import json
import os

ENV = "VHEIGHT_IK"
DEFAULT = {"ik_seed": 7, "ik_random_seeds": 12, "ik_limit": 4, "ik_branches": 4}
# Source text of XArm7TableEnv.ik_candidates and its replacement; each occurs exactly once.
CANDIDATE_EDITS = (
    ("rng = np.random.default_rng(7)", "rng = np.random.default_rng(self.ik_seed)", 1),
    ("for _ in range(12):", "for _ in range(self.ik_random_seeds):", 1),
)
DETERMINISTIC_SEEDS = 5  # q_home, q_ready and three base-yaw seeds precede the random ones

_current = None


def validate(params):
    unknown = set(params) - set(DEFAULT)
    if unknown:
        raise ValueError(f"Unknown IK parameters: {sorted(unknown)}")
    result = {**DEFAULT, **params}
    for key, value in result.items():
        if isinstance(value, bool) or not isinstance(value, int):
            raise TypeError(f"{key} must be an int")
        if value < (0 if key in ("ik_seed", "ik_random_seeds") else 1):
            raise ValueError(f"{key} out of range: {value}")
    return result


def _from_environment():
    text = os.environ.get(ENV)
    return validate(json.loads(text)) if text else dict(DEFAULT)


def current():
    """The active parameters: set by ``sampler``/``set_global``, else ``$VHEIGHT_IK``, else default."""
    global _current
    if _current is None:
        _current = _from_environment()
    return dict(_current)


def _install(params):
    global _current
    _current = params
    os.environ[ENV] = json.dumps(params, sort_keys=True)  # inherited by worker processes


def set_global(**overrides):
    params = validate({**current(), **{k: v for k, v in overrides.items() if v is not None}})
    _install(params)
    return dict(params)


@contextmanager
def sampler(**overrides):
    """Temporarily use other IK parameters for environments built inside the block."""
    global _current
    previous, previous_env = _current, os.environ.get(ENV)
    params = validate({**current(), **overrides})
    _install(params)
    try:
        yield dict(params)
    finally:
        _current = previous
        if previous_env is None:
            os.environ.pop(ENV, None)
        else:
            os.environ[ENV] = previous_env


def is_default(params):
    return validate(params) == DEFAULT


def seed_count(params):
    return DETERMINISTIC_SEEDS + validate(params)["ik_random_seeds"]


def edit(text, edits=CANDIDATE_EDITS):
    """Apply exact substitutions, each required ``count`` times and absent beforehand."""
    for old, new, count in edits:
        if text.count(old) != count or new in text:
            raise RuntimeError(f"Pinned source text changed near {old!r}")
        text = text.replace(old, new)
    return text


def add_cli_options(parser):
    group = parser.add_argument_group("teacher IK sampler (defaults reproduce the pinned source)")
    group.add_argument("--ik-seed", type=int)
    group.add_argument("--ik-random-seeds", type=int)
    group.add_argument("--ik-limit", type=int)
    group.add_argument("--ik-branches", type=int)


def apply_cli(args):
    return set_global(ik_seed=args.ik_seed, ik_random_seeds=args.ik_random_seeds,
                      ik_limit=args.ik_limit, ik_branches=args.ik_branches)
