"""The reading rules of protocol §6 with PA3 and PA7, applied literally to finished contrast rows.

An interval condition passes only if it passes under every completion of the unknown cells ("outer"
limits). A condition that fails is either contradicted (the whole interval is on the wrong side) or
undecided (the interval straddles the threshold, i.e. it is too wide).
"""

PASS, CONTRADICTED, TOO_WIDE, NOT_AVAILABLE = "PASS", "CONTRADICTED", "INTERVAL_TOO_WIDE", "NOT_AVAILABLE"
SUPPORTED, NOT_SUPPORTED, UNDECIDED, PENDING = "SUPPORTED", "NOT_SUPPORTED", "UNRESOLVED", "PENDING"


def usable(row):
    return row is not None and row.get("outer_lo95") is not None


def above(row, limit=0.):
    """The 95% interval lies above the limit."""
    if not usable(row):
        return NOT_AVAILABLE
    return PASS if row["outer_lo95"] > limit else CONTRADICTED if row["outer_hi95"] <= limit else TOO_WIDE


def below(row, limit):
    """The 95% interval lies below the limit."""
    if not usable(row):
        return NOT_AVAILABLE
    return PASS if row["outer_hi95"] < limit else CONTRADICTED if row["outer_lo95"] >= limit else TOO_WIDE


def point(row, limit, strict=False):
    """The point estimate reaches the limit under every completion of the unknown cells."""
    if not usable(row):
        return NOT_AVAILABLE
    ok = (lambda x: x > limit) if strict else (lambda x: x >= limit)
    return PASS if ok(row["bound_lo"]) else TOO_WIDE if ok(row["bound_hi"]) else CONTRADICTED


def survivors(summary):
    if not summary:
        return NOT_AVAILABLE
    if summary["survive_at_worst"] >= summary["needed"]:
        return PASS
    return TOO_WIDE if summary["survive_at_best"] >= summary["needed"] else CONTRADICTED


def combine(states):
    """All conditions must hold."""
    if CONTRADICTED in states:
        return NOT_SUPPORTED
    if TOO_WIDE in states:
        return UNDECIDED
    return PENDING if NOT_AVAILABLE in states else SUPPORTED


def judge(facts, sesoi=5.):
    """(conditions, verdicts) from {"A1": {contrast: row}, "A0": {...}, "confirm": summary or None}.

    ``label`` renames the primary tier when a development tier stands in for A1."""
    a1, a0, conditions, verdicts = facts.get("A1", {}), facts.get("A0", {}), [], []

    def check(verdict, text, state, row, route="", tier=facts.get("label", "A1")):
        row = row or {}
        conditions.append({"verdict": verdict, "route": route, "condition": text, "tier": tier, "state": state,
                           **{k: row.get(k) for k in ("estimate", "outer_lo95", "outer_hi95", "outer_lo98",
                                                      "outer_hi98", "unknown_cells")},
                           "interval_width_pp": row["outer_hi95"] - row["outer_lo95"] if usable(row) else None})
        return state

    def close(name, state, note=""):
        verdicts.append({"verdict": name, "state": state, "note": note})

    name = "Search explains the gap"
    routes = {"P1 (ikB4)": check(name, f"P1 interval below {sesoi:g} pp", below(a1.get("P1"), sesoi), a1.get("P1"),
                                 "P1"),
              "F (all_branches)": check(name, f"gap left under all_branches, interval below {sesoi:g} pp",
                                        below(a1.get("F_GAP_all_branches"), sesoi), a1.get("F_GAP_all_branches"), "F")}
    states = [combine([s]) for s in routes.values()]
    state = next(s for s in (SUPPORTED, UNDECIDED, PENDING, NOT_SUPPORTED) if s in states)
    note = "rests on " + " and ".join(k for k, s in routes.items() if s == PASS) if state == SUPPORTED else ""
    if state == SUPPORTED and above(a1.get("P1_default")) != PASS:
        note += "; CAUTION: this panel shows no default-budget gap above 0, so there was no gap to explain"
    if state == SUPPORTED and usable(a1.get("P1")) and a1["P1"]["outer_hi95"] < -sesoi:
        note += "; CAUTION: P1 is reversed, not small"
    close(name, state, note)

    name = "A better common plan suffices"
    close(name, combine([
        check(name, "held-out gain of the best fixed plan over the original above 0", above(
            a1.get("FIXED_MINUS_ORIGINAL")), a1.get("FIXED_MINUS_ORIGINAL")),
        check(name, f"P2 interval below {sesoi:g} pp", below(a1.get("P2"), sesoi), a1.get("P2"))]))

    name = "Height-aware selection is supported"
    summary = facts.get("confirm")
    close(name, combine([
        check(name, "P2 above 0", above(a1.get("P2")), a1.get("P2")),
        check(name, f"P2 point estimate at least {sesoi:g} pp", point(a1.get("P2"), sesoi), a1.get("P2")),
        check(name, "at least one third (minimum three) of the confirmed crossovers survive" + (
            f": {summary['survive']} of {summary['confirmed']}, needed {summary['needed']}" if summary else ""),
              survivors(summary), None, tier=summary["tiers"] if summary else "")]))

    name = "Switching has algorithmic value"
    close(name, combine([
        check(name, "P3 = S1 - R3 above 0", above(a1.get("P3")), a1.get("P3")),
        check(name, "S1 minus strongest R above 0 (PA7)", above(a1.get("S1_STRONGEST_R")), a1.get("S1_STRONGEST_R")),
        check(name, "same sign on A0 against the locked R schedule (point estimate)", point(
            a0.get("S1_STRONGEST_R"), 0., strict=True), a0.get("S1_STRONGEST_R"), tier="A0")]))

    held = [v["verdict"] for v in verdicts if v["state"] == SUPPORTED]
    pending = [v["verdict"] for v in verdicts if v["state"] == PENDING]
    wide = [f"{c['condition']} ({c['tier']}, width {c['interval_width_pp']:.1f} pp)" for c in conditions
            if c["state"] == TOO_WIDE and c["interval_width_pp"] is not None]
    close("Unresolved", "DOES_NOT_APPLY" if held else PENDING if pending else "APPLIES",
          "" if held else "too wide: " + ("; ".join(wide) or "none; every failed condition is contradicted"))

    for mod, label in (("ceiling_relaxed", "Low-height loss is mainly a planner-rule effect (PA3)"),
                       ("all_branches", "Low-height loss is mainly a search-truncation effect (PA3)")):
        close(label, combine([
            check(label, "ikB4 gap at (7, 0) is positive", point(a1.get("F_GAP_none"), 0., strict=True),
                  a1.get("F_GAP_none")),
            check(label, f"{mod} removes more than half of the ikB4 gap (point estimate)", point(
                a1.get(f"F_MARGIN_{mod}"), 0., strict=True), a1.get(f"F_MARGIN_{mod}")),
            check(label, f"gap removed by {mod} above 0", above(a1.get(f"F_REMOVED_{mod}")),
                  a1.get(f"F_REMOVED_{mod}"))]))
    return conditions, verdicts
