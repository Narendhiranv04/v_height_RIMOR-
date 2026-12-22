"""The verdict table of protocol §6 (PA14–PA18, PA20, PA27) and PA3 for the planner slab, applied literally.

An interval condition passes only if it passes under every completion of the unknown cells ("outer"
limits). A condition that fails is either contradicted (the whole interval is on the wrong side) or
undecided (the interval straddles the threshold, i.e. it is too wide). Verdicts use 95% intervals;
`state_98` repeats the same rules with 98.33% intervals (PA18).
"""

PASS, CONTRADICTED, TOO_WIDE, NOT_AVAILABLE = "PASS", "CONTRADICTED", "INTERVAL_TOO_WIDE", "NOT_AVAILABLE"
SUPPORTED, NOT_SUPPORTED, UNDECIDED, PENDING = "SUPPORTED", "NOT_SUPPORTED", "UNRESOLVED", "PENDING"

MOST = "Search explains most of the gap"
CLOSES = "Search closes the gap"
COMMON = "A better common plan suffices"
SIGNAL = "Plan ranking depends on height (signal)"
BENEFIT = "Height-aware selection is supported (benefit)"
SWITCHING = "Switching has algorithmic value"
SLAB = "Low-height loss is mainly a planner-rule effect (PA3, ceiling_relaxed)"
TABLE = (MOST, CLOSES, COMMON, SIGNAL, BENEFIT, SWITCHING)
# route: (label, contrast of the gap before, removed, margin over half, gain at -12.5, gap left)
ROUTES = (("route 1", "ikB4, IK seeds 7 and 11", "P1_default", "P1_change", "P1_margin", "P1_gain_low", "P1"),
          ("route 2", "ikB4 + all_branches, seeds (7, 0)", "R2_default", "R2_change", "R2_margin", "R2_gain_low",
           "R2_left"))


NOT_CONFIRMED = "trials at the same height carry extra information; a change of plan ranking is not confirmed"
NOT_HEIGHT = "does not show that height matters"
REMAINS = "of the gap that remains under ikB4"


def quote(row):
    """Estimate and 95% interval as text."""
    if row is None or row.get("estimate") is None:
        return "not available"
    text = f"{row['estimate']:+.1f}"
    return text + (f" [{row['lo95']:+.1f}, {row['hi95']:+.1f}]" if row.get("lo95") is not None else " [ratio unstable]")


def two_directions(facts):
    """The two sides of the height gap (PA23), so that a small gap is never read as no height effect."""
    if "N_LOW_ikB4" not in facts:
        return ""
    return ("a small +h minus -h gap is not 'no height effect': against nominal, contact-free success under ikB4 changes "
            f"by {quote(facts['N_LOW_ikB4'])} pp at -12.5 cm and {quote(facts.get('N_HIGH_ikB4'))} pp at +12.5 cm")


def usable(row):
    return row is not None and row.get("outer_lo95") is not None


def above(row, limit=0., level="95"):
    """The interval lies above the limit."""
    if not usable(row):
        return NOT_AVAILABLE
    return PASS if row["outer_lo" + level] > limit else CONTRADICTED if row["outer_hi" + level] <= limit else TOO_WIDE


def below(row, limit, level="95"):
    """The interval lies below the limit."""
    if not usable(row):
        return NOT_AVAILABLE
    return PASS if row["outer_hi" + level] < limit else CONTRADICTED if row["outer_lo" + level] >= limit else TOO_WIDE


def point(row, limit, strict=False):
    """The point estimate reaches the limit under every completion of the unknown cells."""
    if not usable(row):
        return NOT_AVAILABLE
    ok = (lambda x: x > limit) if strict else (lambda x: x >= limit)
    return PASS if ok(row["bound_lo"]) else TOO_WIDE if ok(row["bound_hi"]) else CONTRADICTED


def reversals(summary):
    if not summary:
        return NOT_AVAILABLE
    if summary["reverses_at_worst"] >= summary["needed"]:
        return PASS
    return TOO_WIDE if summary["reverses_at_best"] >= summary["needed"] else CONTRADICTED


def combine(states):
    """All conditions must hold."""
    if CONTRADICTED in states:
        return NOT_SUPPORTED
    if TOO_WIDE in states:
        return UNDECIDED
    return PENDING if NOT_AVAILABLE in states else SUPPORTED


def either(states):
    """One route is enough; a route that is still missing may yet pass."""
    return next(s for s in (SUPPORTED, PENDING, UNDECIDED, NOT_SUPPORTED) if s in states)


def evaluate(facts, sesoi, level):
    a1, a0, conditions, verdicts = facts.get("A1", {}), facts.get("A0", {}), [], []
    main = facts.get("label", "A1")

    def check(verdict, text, rule, row, *args, part="", tier=main, **options):
        state = rule(row, *args, **options)
        row = row or {}
        conditions.append({"verdict": verdict, "route": part, "condition": text, "tier": tier, "state": state,
                           **{k: row.get(k) for k in ("estimate", "outer_lo95", "outer_hi95", "outer_lo98",
                                                      "outer_hi98", "unknown_cells")},
                           "interval_width_pp": row["outer_hi95"] - row["outer_lo95"] if usable(row) else None})
        return state

    def close(name, state, note=""):
        verdicts.append({"verdict": name, "state": state, "note": note.strip("; ")})

    most, closes = {}, {}
    for part, setting, before, removed, margin, gain, left in ROUTES:
        most[part] = [
            check(MOST, f"default gap above 0 ({setting})", above, a1.get(before), 0., level, part=part),
            check(MOST, "gap removed above 0", above, a1.get(removed), 0., level, part=part),
            check(MOST, "less than half of the default gap left (point estimate)", point, a1.get(margin), 0., part=part,
                  strict=True),
            check(MOST, "paired gain at -12.5 cm above 0", above, a1.get(gain), 0., level, part=part)]
        closes[part] = most[part] + [check(CLOSES, f"remaining gap, interval below {sesoi:g} pp", below, a1.get(left),
                                           sesoi, level, part=part)]
    for name, routes in ((MOST, most), (CLOSES, closes)):
        states = {part: combine(s) for part, s in routes.items()}
        held = [r for r in ROUTES if states[r[0]] == SUPPORTED]
        note = "rests on " + " and ".join(f"{r[0]} ({r[1]})" for r in held) if held else ""
        for r in held:
            if name == MOST:
                note += f"; {r[0]} leaves {quote(a1.get(r[-1] + '_SHARE'))} % of the default gap"
            if a1[r[-1]]["outer_hi95"] < 0:
                note += f"; CAUTION: under {r[0]} the remaining gap is reversed, not small"
        close(name, either(states.values()), note + "; " + two_directions(a1))

    matched = a1.get("P2_MATCHED")
    states = [check(COMMON, "held-out gain of the best fixed plan over the original above 0", above,
                    a1.get("FIXED_MINUS_ORIGINAL"), 0., level),
              check(COMMON, f"P2-pooled, interval below {sesoi:g} pp", below, a1.get("P2_POOLED_TIES"), sesoi, level)]
    close(COMMON, combine(states))

    summary = facts.get("confirm")
    signal = [check(SIGNAL, "P2-matched above 0 (height-specific information in the trials)", above, matched, 0., level),
              check(SIGNAL, "confirmed crossovers that reverse again: at least one third, minimum three" + (
                  f" ({summary['reverses']} of {summary['confirmed']}, needed {summary['needed']})" if summary else ""),
                    lambda _: reversals(summary), None, tier=summary["tiers"] if summary else "")]
    close(SIGNAL, combine(signal), NOT_CONFIRMED if signal[0] == PASS and signal[1] != PASS else "")
    pooled = a1.get("P2_POOLED_TIES")
    close(BENEFIT, combine(signal + [
        check(BENEFIT, "P2-pooled above 0", above, pooled, 0., level),
        check(BENEFIT, f"P2-pooled point estimate at least {sesoi:g} pp", point, pooled, sesoi)]),
          "also needs both conditions of the signal verdict")

    close(SWITCHING, combine([
        check(SWITCHING, "P3 = S1 - R3 above 0", above, a1.get("P3"), 0., level),
        check(SWITCHING, "S1 minus strongest R above 0 (PA7)", above, a1.get("S1_STRONGEST_R"), 0., level),
        check(SWITCHING, "same direction on A0 against the locked R schedule (point estimate)", point,
              a0.get("S1_STRONGEST_R"), 0., tier="A0", strict=True)]), NOT_HEIGHT)

    slab = "ceiling_relaxed"
    close(SLAB, combine([
        check(SLAB, "ikB4 gap at (7, 0) is positive (point estimate)", point, a1.get("F_GAP_none"), 0., strict=True),
        check(SLAB, "more than half of the ikB4 gap removed (point estimate)", point, a1.get("F_MARGIN_" + slab), 0.,
              strict=True),
        check(SLAB, "gap removed above 0", above, a1.get("F_REMOVED_" + slab), 0., level),
        check(SLAB, "paired gain at -12.5 cm above 0", above, a1.get("F_GAIN_" + slab), 0., level)]),
          f"the slab accounts for {quote(a1.get('F_SHARE_' + slab))} % {REMAINS}; the slab is a rule of this planner, "
          "not a shelf surface")
    return conditions, verdicts


def judge(facts, sesoi=5.):
    """(conditions, verdicts) from {"A1": {contrast: row}, "A0": {...}, "confirm": summary or None}.

    ``label`` renames the primary tier when a development tier stands in for A1."""
    conditions, verdicts = evaluate(facts, sesoi, "95")
    strict_conditions, strict = evaluate(facts, sesoi, "98")
    for row, other in zip(conditions, strict_conditions):
        row["state_98"] = other["state"]
    for row, other in zip(verdicts, strict):
        # the slab verdict does not rest on P1, P2 or P3
        row["state_98"] = other["state"] if row["verdict"] in TABLE else "not required"
    states = [v["state"] for v in verdicts if v["verdict"] in TABLE]
    held, wide = SUPPORTED in states, [
        f"{c['condition']} [{' '.join(x for x in (c['route'], c['tier']) if x)}, width {c['interval_width_pp']:.1f} pp]"
        for c in conditions if c["verdict"] in TABLE and c["state"] == TOO_WIDE and c["interval_width_pp"] is not None]
    verdicts.insert(len(TABLE), {
        "verdict": "Unresolved", "state": "DOES_NOT_APPLY" if held else PENDING if PENDING in states else "APPLIES",
        "note": "" if held else "too wide: " + ("; ".join(wide) or "none; every failed condition is contradicted"),
        "state_98": "not required"})
    return conditions, [{k: v[k] for k in ("verdict", "state", "state_98", "note")} for v in verdicts]
