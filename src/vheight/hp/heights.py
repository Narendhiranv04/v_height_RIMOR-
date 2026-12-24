"""The height input: shelf-floor elevation above the world floor, in metres. No MuJoCo import.

``pose(h)`` is the only conversion to the ``(u, dz)`` offset that ``scene_adapter.build_at`` takes.
"""

from math import isfinite
from numbers import Real

NOMINAL = 0.55
# Operating region in metres, from the isolated-target calibration (docs/reports/HP_A_calibration.md).
REGION = (0.305, 0.68)
# Outside these no reading of the number as an elevation in metres makes sense (a value in cm, or an
# offset from nominal instead of an elevation).
PLAUSIBLE = (0.05, 2.0)
EDGE = 1e-9


def check(h, allow_untested=False):
    """The elevation as a float, or ValueError/TypeError."""
    if isinstance(h, bool) or not isinstance(h, Real):
        raise TypeError(f"Shelf height must be a number in metres, got {h!r}")
    h = float(h)
    if not isfinite(h):
        raise ValueError(f"Shelf height is not finite: {h}")
    if not PLAUSIBLE[0] <= h <= PLAUSIBLE[1]:
        raise ValueError(f"{h} is not a shelf-floor elevation in metres (nominal {NOMINAL}); "
                         "centimetres and offsets are not accepted")
    if not allow_untested and not REGION[0] - EDGE <= h <= REGION[1] + EDGE:
        raise ValueError(f"{h} m is outside the operating region {REGION[0]} to {REGION[1]} m")
    return h


def pose(h, allow_untested=False):
    """(u, dz) in metres for ``scene_adapter.build_at``."""
    return 0.0, check(h, allow_untested) - NOMINAL
