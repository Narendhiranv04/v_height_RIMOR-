"""Few discordant pairs: limits for the net loss (wins of the reference minus wins of the candidate, over all cases). Pure.

``b`` cases won by the reference, ``c`` won by the candidate, ``n`` independent cases, ties included. The loss is (b - c) / n.

``score``         limits of Tango (1998) for the difference of paired proportions. Not degenerate without discordant cases: 0 and 0 of n
                  give the upper limit z^2 / (n + z^2).
``conservative``  Clopper-Pearson limits for the two shares, each at half the error. Never below the stated confidence.
``size``          exact chance that a rule based on an upper limit accepts although the true loss is the margin.
"""

from functools import lru_cache
from math import comb, exp, lgamma, log, sqrt
from statistics import NormalDist


def _z(b, c, n, d):
    """Score statistic for the true difference ``d`` (share of b minus share of c)."""
    A, B, C = 2 * n, -b - c + (2 * n - b + c) * d, -c * d * (1 - d)
    q = (sqrt(max(B * B - 4 * A * C, 0.)) - B) / (2 * A)
    v = n * (2 * q + d * (1 - d))
    top = b - c - n * d
    return 0. if abs(top) < 1e-12 else top / sqrt(v) if v > 1e-15 else float("inf") * top


def score(b, c, n, level):
    """(lower, upper) one-sided limits, each at confidence ``level``, as shares."""
    z, out = NormalDist().inv_cdf(level), []
    for sign in (1, -1):
        lo, hi = ((-1., (b - c) / n) if sign > 0 else ((b - c) / n, 1.))
        for _ in range(80):
            mid = (lo + hi) / 2
            inside = sign * _z(b, c, n, mid) < z
            if sign > 0:
                lo, hi = (lo, mid) if inside else (mid, hi)
            else:
                lo, hi = (mid, hi) if inside else (lo, mid)
        out.append((lo + hi) / 2)
    return tuple(out)


def tail(k, n, p):
    """P(X >= k)."""
    return sum(comb(n, i) * p ** i * (1 - p) ** (n - i) for i in range(k, n + 1))


def _solve(f):
    lo, hi = 0., 1.
    for _ in range(60):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if f(mid) else (lo, mid)
    return (lo + hi) / 2


def share(k, n, level):
    """Clopper-Pearson: one-sided (lower, upper) limits of a share."""
    a = 1 - level
    return (0. if k == 0 else _solve(lambda p: tail(k, n, p) < a), 1. if k == n else _solve(lambda p: 1 - tail(k + 1, n, p) > a))


def conservative(b, c, n, level):
    half = 1 - (1 - level) / 2
    one, two = share(b, n, half), share(c, n, half)
    return one[0] - two[1], one[1] - two[0]


@lru_cache(None)
def accepted(n, rule, c, level, limit):
    """Largest number of lost cases with which the rule still accepts, -1 if none. The upper limit grows with ``b``."""
    lo, hi = -1, n - c + 1
    while hi - lo > 1:
        mid = (lo + hi) // 2
        lo, hi = (mid, hi) if limit(mid, c, n, level)[1] < rule else (lo, mid)
    return lo


def size(n, margin, discordant, level=.95, limit=score):
    """P(upper limit of the loss < margin) if the true loss is ``margin`` (the error) or, with ``margin`` as a pair (rule, truth), the
    power of the rule at another true loss. ``discordant``: true share of cases that differ."""
    rule, truth = margin if isinstance(margin, tuple) else (margin, margin)
    p, q = (discordant + truth) / 2, (discordant - truth) / 2
    assert q >= -1e-12 and p + q <= 1
    q, total = max(q, 0.), 0.
    lp, lq, lr = (log(x) if x > 0 else float("-inf") for x in (p, q, 1 - p - q))
    for c in range(n + 1 if q else 1):
        if c > n * q + 8 * sqrt(n * q) + 12:
            break
        for b in range(accepted(n, rule, c, level, limit) + 1):
            if b == 0 or p > 0:
                total += exp(lgamma(n + 1) - lgamma(b + 1) - lgamma(c + 1) - lgamma(n - b - c + 1) + (b * lp if b else 0) + (c * lq if c else 0) + (n - b - c) * lr)
    return total
