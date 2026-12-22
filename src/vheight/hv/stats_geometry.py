"""Experiment B (grasp-geometry probes) tables (protocol §4B, PA21, PA22, PA29). Raw counts, no intervals.

One probe is one action in one state at one height under one check. Its 32 grasps are judged under two IK
budgets and two branch rules. "source" is the teacher's rule; "all_branches" is a second verdict on the
same trace (PA21). Probes of later relocations start from a reconstructed, never executed state and stay
in their own tables. Rows without a trace (wall cap, crash) are counted as unknown and never as a loss.
"""

from collections import Counter, defaultdict

from .geometry import RECONSTRUCTED, SLAB, STAGES
from .jobs import SHORT

RULES = ("source", "all_branches")
UNTRIED = "complete plan only on a branch the source rule did not try"
VERIFY = {"verified": ("verified", "verify"), "verified_all_branches": ("verified_all_branches", "verify_all_branches")}


def blame(record, budget):
    """(stage, kind, structure parts, slab only) of a grasp without a plan.

    The stage is the furthest first failure over the IK branches kept by this budget. "slab only": some
    configuration that reaches that stage touches the planner-only slab and nothing else."""
    kept = [record["branches"][str(k)] for k in record["verdicts"][budget]["kept"]]
    if not kept:
        why = record["verdicts"][budget]["mechanism"]
        if why["class"] == "ik_not_converged":
            return "ik", "not_converged", "", False
        parts = sorted({p for combination in why["parts"] for p in combination.split("+")})
        return "ik", "structure", "+".join(parts), bool(why["slab_only_solution"])
    if any(b["first_fail"] is None for b in kept):
        return "none", UNTRIED, "", False
    stage, kind = max((b["first_fail"] for b in kept), key=lambda f: STAGES.index(f[0]))
    hits = [{c[0] for c in b["stages"][stage].get("contacts") or ()} for b in kept if b["first_fail"] == [stage, kind]]
    return stage, kind, "+".join(sorted(set().union(*hits))), {SLAB} in hits


def slim_probe(row):
    """Verdicts and reasons per grasp; traces, configurations and distances are dropped."""
    out = {k: row.get(k) for k in ("probe", "prefix", "modified")}
    if row["outcome"] != "PROBED":
        return out
    out["grasps"] = {r["grasp_id"]: {b: (r["verdicts"][b]["feasible"], r["verdicts_all_branches"][b]["feasible"],
                                         blame(r, b)) for b in r["verdicts"]} for r in row["grasps"]}
    out["checks"] = {name: next(([(e["query_equal"], e.get("compared", 0), len(e.get("mismatches", ())))
                                  for e in row[old].values()] for old in spellings if isinstance(row.get(old), dict)), [])
                     for name, spellings in VERIFY.items()}
    out["executed"] = [{k: e.get(k) for k in ("ok", "status", "assurance", "plan_equal")} | {
        "connector": (e.get("connector") or {}).get("ok")} for e in row.get("executed") or ()]
    return out


class Probes:
    """Cells of Experiment B for one tier; ``reconstructed`` selects the counterfactual later relocations."""

    def __init__(self, data, tier, reconstructed=False):
        self.name, self.data = SHORT[tier], data
        self.cells = defaultdict(dict)           # (probe, check) -> {(scene, prefix): {h: row or None}}
        self.budgets = list(data.cfg["experiment_B"]["budgets"])
        for (scene, h, probe, prefix, check), key in data.index.get(("B", tier), {}).items():
            if (probe == RECONSTRUCTED) == reconstructed:
                row = None if key in data.conflicts else data.rows.get(key)
                where = self.cells[probe, check or "none"].setdefault((scene, prefix or 0), {})
                where[h] = row if row and "grasps" in row else None
        self.order = sorted(self.cells, key=lambda c: (c[0], c[1] != "none", c[1]))

    def heights(self, cell):
        return sorted({h for states in self.cells[cell].values() for h in states})

    def each(self):
        for cell in self.order:
            for h in self.heights(cell):
                yield cell, h, {"tier": self.name, "probe": cell[0], "check": cell[1], "h_cm": h}

    @staticmethod
    def feasible(row, budget, rule):
        return {g for g, v in row["grasps"].items() if v[budget][RULES.index(rule)]}

    def grasps(self):
        """Feasible grasps by height, probe, check, budget and branch rule."""
        rows = []
        for cell, h, head in self.each():
            states = [s[h] for s in self.cells[cell].values() if h in s]
            known = [r for r in states if r]
            for budget in self.budgets:
                for rule in RULES:
                    found = [len(self.feasible(r, budget, rule)) for r in known]
                    size = sum(len(r["grasps"]) for r in known)
                    rows.append({**head, "budget": budget, "rule": rule, "states": len(states),
                                 "states_unknown": len(states) - len(known),
                                 "states_with_a_grasp_k": sum(f > 0 for f in found),
                                 "feasible_grasps_k": sum(found), "grasps_n": size,
                                 "feasible_pct": round(100 * sum(found) / size, 2) if size else None})
        return rows

    def reasons(self):
        """First failing stage and structure part of every grasp without a plan (source rule)."""
        rows = []
        for cell, h, head in self.each():
            known = [s[h] for s in self.cells[cell].values() if s.get(h)]
            for budget in self.budgets:
                count = Counter(v[budget][2] for r in known for v in r["grasps"].values() if not v[budget][0])
                rows += [{**head, "budget": budget, "stage": stage, "kind": kind, "structure_parts": parts or "-",
                          "slab_only": slab, "k": k, "failed_grasps_n": sum(count.values()),
                          "states": len(known)} for (stage, kind, parts, slab), k in sorted(count.items())]
        return rows

    def compare(self, budget, rule, old, new, old_rule=None):
        """Totals over states of the grasps kept, lost and gained from ``old`` to ``new`` rows."""
        total, lost_to = Counter(), Counter()
        for a, b in zip(old, new):
            if not a or not b:
                total["states_unknown"] += 1
                continue
            one, two = self.feasible(a, budget, old_rule or rule), self.feasible(b, budget, rule)
            total.update(states_compared=1, kept=len(one & two), lost=len(one - two), gained=len(two - one),
                         neither=len(a["grasps"].keys() - one - two), states_losing_every_grasp=bool(one and not two),
                         states_gaining_a_first_grasp=bool(two and not one))
            lost_to.update(b["grasps"][g][budget][2] for g in one - two)
        fields = ("states_compared", "states_unknown", "kept", "lost", "gained", "neither", "states_losing_every_grasp",
                  "states_gaining_a_first_grasp")
        return {k: int(total[k]) for k in fields}, lost_to

    def against_nominal(self):
        """Grasps kept, lost and gained against the same state, check, budget and rule at height 0."""
        rows, why = [], []
        for cell, h, head in self.each():
            pairs = [(s[0.], s[h]) for s in self.cells[cell].values() if h in s and 0. in s]
            for budget in self.budgets if h and pairs else ():
                for rule in RULES:
                    total, lost = self.compare(budget, rule, *zip(*pairs))
                    rows.append({**head, "budget": budget, "rule": rule, **total,
                                 "lost_with_a_slab_only_block": sum(k for r, k in lost.items() if r[3])})
                    why += [{**head, "budget": budget, "rule": rule, "stage": stage, "kind": kind,
                             "structure_parts": parts or "-", "slab_only": slab, "lost_k": k, "lost_n": total["lost"]}
                            for (stage, kind, parts, slab), k in sorted(lost.items())]
        return rows, why

    def by_scene(self):
        """The same counts for every single state."""
        rows = []
        for cell, h, head in self.each():
            named = sorted(self.cells[cell].items(), key=lambda i: (self.data.label[i[0][0]], i[0][1]))
            for (scene, prefix), states in named:
                if not h or h not in states or 0. not in states:
                    continue
                for budget in self.budgets:
                    for rule in RULES:
                        total, _ = self.compare(budget, rule, [states[0.]], [states[h]])
                        rows.append({**head, "case": self.data.label[scene], "L": self.data.meta[scene]["L"],
                                     "earlier_moves_placed": prefix, "budget": budget, "rule": rule,
                                     "status": "UNKNOWN" if total["states_unknown"] else "OK",
                                     **{k: total[k] for k in ("kept", "lost", "gained", "neither")}})
        return rows

    def checks(self):
        """What a labelled change of the checks does at the same height."""
        rows = []
        for cell, h, head in self.each():
            here = [(k, s[h]) for k, s in self.cells[cell].items() if h in s]
            plain = self.cells.get((cell[0], "none"), {})
            changes = [("all_branches rule", "source", [r for _, r in here], "all_branches")]
            if cell[1] != "none":
                base = [plain.get(k, {}).get(h) for k, _ in here]
                changes += [(cell[1], rule, base, rule) for rule in RULES]
            for budget in self.budgets:
                for change, old_rule, old, rule in changes:
                    total, _ = self.compare(budget, rule, old, [r for _, r in here], old_rule)
                    rows.append({**head, "budget": budget, "change": change, "rule_before": old_rule, "rule_after": rule,
                                 **total})
        return rows

    def replays(self):
        """Physics replays of complete plans, and agreement with the unmodified teacher planner, by height."""
        rows = []
        for cell, h, head in self.each():
            known = [s[h] for s in self.cells[cell].values() if s.get(h)]
            done = [e for r in known for e in r["executed"]]
            joined = [e["connector"] for e in done if e["connector"] is not None]
            tests = {name: [c for r in known for c in r["checks"][name]] for name in VERIFY}
            if done or any(tests.values()):
                rows.append({**head, "replays": len(done), "replays_as_planned": sum(bool(e["ok"]) for e in done),
                             "replays_contact_free": sum(e["assurance"] == "VERIFIED_CONTACT_FREE" for e in done),
                             "plan_equal": sum(bool(e["plan_equal"]) for e in done),
                             "connectors": len(joined), "connectors_ok": sum(joined),
                             "failures": "; ".join(f"{k}={n}" for k, n in sorted(Counter(
                                 e["status"] for e in done if not e["ok"]).items())) or "none",
                             **{f"{name}_{field}": number for name, t in tests.items() for field, number in (
                                 ("queries", len(t)), ("queries_equal", sum(bool(e[0]) for e in t)),
                                 ("grasps", sum(e[1] for e in t)), ("grasp_mismatches", sum(e[2] for e in t)))}})
        return rows

    def tables(self):
        nominal, why = self.against_nominal()
        return {"grasps": self.grasps(), "first_failure": self.reasons(), "against_nominal": nominal,
                "lost_grasp_reasons": why, "by_state": self.by_scene(), "check_changes": self.checks(),
                "replays": self.replays()}


def probe_tables(data, tier):
    """{table name: rows}; ``B_reconstructed_`` tables are about states that no run reached."""
    out = {}
    for prefix, reconstructed in (("B_", False), ("B_reconstructed_", True)):
        out.update({prefix + name: rows for name, rows in Probes(data, tier, reconstructed).tables().items() if rows})
    return out
