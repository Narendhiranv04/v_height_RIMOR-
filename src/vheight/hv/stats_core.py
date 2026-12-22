"""Stratum weights, paired scene bootstrap and two-sided bounds for unknown cells (protocol §6).

A `Values` object holds one number per scene under three fillings of the scene's unknown cells: the
least favourable, "unknown = no witness", and the most favourable. The least and most favourable
fillings are chosen per contrast, so the two bounds really enclose every possible completion.
"""

from dataclasses import dataclass
from itertools import product

import numpy as np

LEVELS = {"95": (2.5, 97.5), "98": (100 / 120, 100 - 100 / 120)}  # "98" = Bonferroni 98.33% for three
MAX_ENUMERATED = 12


@dataclass
class Values:
    low: np.ndarray
    mid: np.ndarray
    high: np.ndarray
    plus: tuple = (None, None)   # raw successes and trials on the positive side
    minus: tuple = (None, None)
    unknown: int = 0

    def take(self, mask):
        return Values(self.low[mask], self.mid[mask], self.high[mask], self.plus, self.minus, self.unknown)


def linear(*terms):
    """Σ coefficient × mean over the cells of an array (scenes × cells). None if a cell was not planned."""
    parts = []
    counts = {1: [0, 0], -1: [0, 0]}
    unknown = 0
    for coef, cells in terms:
        cells = np.asarray(cells, float)
        cells = cells.reshape(len(cells), -1)
        if np.isinf(cells).any() or not cells.size:
            return None
        gap = np.isnan(cells)
        unknown += int(gap.sum())
        side = counts[1 if coef > 0 else -1]
        side[0] += int(np.nansum(cells))
        side[1] += cells.size
        worst, best = (0., 1.) if coef > 0 else (1., 0.)
        parts.append([coef * np.where(gap, fill, cells).mean(1) for fill in (worst, 0., best)])
    low, mid, high = (sum(p[i] for p in parts) for i in range(3))
    return Values(low, mid, high, tuple(counts[1]), tuple(counts[-1]), unknown)


def bounded(function, cells):
    """Apply ``function(cells, scene index) -> (scenes, K)`` with per-scene bounds for a nonlinear rule.

    ``cells`` holds NaN where unknown. Scenes with up to 12 unknown cells are enumerated; beyond that
    the bounds are −1 and +1. Returns K Values.
    """
    mid = function(np.nan_to_num(cells, nan=0.), np.arange(len(cells)))
    low, high = mid.copy(), mid.copy()
    for i in np.flatnonzero(np.isnan(cells).reshape(len(cells), -1).any(1)):
        flat = cells[i].ravel()
        gaps = np.flatnonzero(np.isnan(flat))
        if len(gaps) > MAX_ENUMERATED:
            low[i], high[i] = -1., 1.
            continue
        fills = np.array(list(product((0., 1.), repeat=len(gaps))))
        stack = np.repeat(flat[None], len(fills), 0)
        stack[:, gaps] = fills
        got = function(stack.reshape(len(fills), *cells.shape[1:]), np.full(len(fills), i))
        low[i], high[i] = got.min(0), got.max(0)
    unknown = int(np.isnan(cells).sum())
    return [Values(low[:, k], mid[:, k], high[:, k], unknown=unknown) for k in range(mid.shape[1])]


class Boot:
    """Resampling weights: scenes within strata, or layout clusters.

    Every contrast of one Boot uses the same resamples, and a stratum's draws depend only on seed,
    tier tag and stratum, so all cells of a scene move together across experiments.
    """

    def __init__(self, strata, weights, seed, tag=0, resamples=5000, clusters=None):
        strata = np.asarray(strata, int)
        present = sorted(set(strata.tolist()))
        total = sum(weights[s] for s in present)
        self.share = {s: weights[s] / total for s in present}
        self.n, self.sizes = len(strata), {s: int((strata == s).sum()) for s in present}
        self.point = np.array([self.share[s] / self.sizes[s] for s in strata])
        counts = np.zeros((resamples, self.n))
        if clusters is None:
            for s in present:
                where = np.flatnonzero(strata == s)
                draw = np.random.default_rng([seed, tag, s]).multinomial(len(where), [1 / len(where)] * len(where),
                                                                         size=resamples)
                counts[:, where] = draw
        else:
            groups = {}
            for i, name in enumerate(clusters):
                groups.setdefault(name, []).append(i)
            home = {}  # a cluster is drawn with the stratum most of its scenes belong to
            for name, members in groups.items():
                values, number = np.unique(strata[members], return_counts=True)
                home.setdefault(int(values[number.argmax()]), []).append(members)
            for s, members in sorted(home.items()):
                draw = np.random.default_rng([seed, tag, 1000 + s]).multinomial(
                    len(members), [1 / len(members)] * len(members), size=resamples)
                for column, scenes in zip(draw.T, members):
                    counts[:, scenes] = column[:, None]
        self.weights = np.zeros_like(counts)
        keep = np.ones(resamples, bool)
        for s in present:
            where = strata == s
            size = counts[:, where].sum(1, keepdims=True)
            keep &= size[:, 0] > 0
            self.weights[:, where] = self.share[s] * counts[:, where] / np.maximum(size, 1)
        self.weights, self.dropped = self.weights[keep], int((~keep).sum())

    def draws(self, values):
        return self.weights @ values

    def table(self, items):
        """Rows for [(extra columns, Values or None)], in percent or percentage points."""
        ready = [v for _, v in items if v is not None]
        if ready:
            stack = 100 * np.column_stack([x for v in ready for x in (v.low, v.mid, v.high)])
            point = clean(self.point @ stack).reshape(-1, 3)
            draws = self.draws(stack)
            limits = {name: clean(np.percentile(draws, q, axis=0)).reshape(2, -1, 3) for name, q in LEVELS.items()}
        rows, k = [], 0
        for extra, value in items:
            if value is None:
                rows.append({**extra, "status": "NOT_IN_MANIFEST"})
                continue
            row = {**extra, "n_scenes": self.n, "estimate": point[k, 1]}
            row.update({f"{side}{name}": limits[name][j, k, 1] for name in LEVELS
                        for j, side in enumerate(("lo", "hi"))})
            row.update(unknown_cells=value.unknown, bound_lo=point[k, 0], bound_hi=point[k, 2],
                       outer_lo95=limits["95"][0, k, 0], outer_hi95=limits["95"][1, k, 2],
                       outer_lo98=limits["98"][0, k, 0], outer_hi98=limits["98"][1, k, 2])
            if value.plus[1]:
                row.update(plus_k=value.plus[0], plus_n=value.plus[1])
            if value.minus[1]:
                row.update(minus_k=value.minus[0], minus_n=value.minus[1])
            rows.append({**row, "status": "OK" if not value.unknown else "BOUNDED"})
            k += 1
        return rows


def ratio(boot, whole, part, head):
    """100 × part / whole of two `Values`, with unknown cells as "no witness". No interval if the whole is
    not positive in at least 97.5% of the resamples."""
    total, some = boot.draws(whole.mid), boot.draws(part.mid)
    point, good = float(boot.point @ whole.mid), clean(total) > 0
    point = point if clean(point) > 0 else 0.
    row = {**head, "n_scenes": boot.n, "status": "OK",
           "estimate": clean(100 * (boot.point @ part.mid) / point) if point > 0 else None,
           "unknown_cells": whole.unknown + part.unknown, "draws_with_gap_not_positive": int((~good).sum())}
    if point > 0 and good.mean() >= .975:
        # A resample without a positive gap has no finite share; it counts as beyond the upper limit.
        share = np.where(good, 100 * some / np.where(good, total, 1), np.inf)
        for name, (low, high) in LEVELS.items():
            row[f"lo{name}"] = clean(np.percentile(share, low, method="lower"))
            row[f"hi{name}"] = clean(np.percentile(share, high, method="higher"))
    else:
        row["status"] = "RATIO_UNSTABLE"
    return row


def clean(values):
    """Remove rounding noise, so that an exact zero is not read as positive."""
    return np.round(np.asarray(values, float), 6) + 0.


def paired_counts(new, old):
    """Gained, lost, both, neither, and pairs with an unknown side, for two aligned arrays."""
    new, old = np.ravel(new), np.ravel(old)
    known = ~(np.isnan(new) | np.isnan(old))
    a, b = new[known] > 0, old[known] > 0
    return {"gained": int((a & ~b).sum()), "lost": int((~a & b).sum()), "both": int((a & b).sum()),
            "neither": int((~a & ~b).sum()), "pairs_unknown": int((~known).sum())}


def by_length(cells, lengths):
    """Raw k/n per decision length, unknown cells shown as '+u'."""
    cells = np.asarray(cells, float).reshape(len(cells), -1)
    out = {}
    for length in range(4):
        part = cells[np.asarray(lengths) == length]
        if part.size and not np.isinf(part).any():
            gap = int(np.isnan(part).sum())
            out[f"L{length}_k/n"] = f"{int(np.nansum(part))}/{part.size}" + (f"+{gap}u" if gap else "")
    return out
