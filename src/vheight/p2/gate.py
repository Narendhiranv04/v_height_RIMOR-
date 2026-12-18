"""A4 operational statistics computed from the frozen A3/A4 evidence rows."""

from itertools import combinations
from statistics import mean, median

from .protocol import POSES

SEEDS = (0, 1, 2)
T1 = "T1_empty_target"
T4 = "T4_teacher"
T5 = "T5_candidate_matrix"


def verified(row, contact_free=False):
    return (row.get("outcome") == "VERIFIED"
            and (not contact_free or row.get("assurance") == "VERIFIED_CONTACT_FREE"))


def jaccard(left, right):
    union = left | right
    return len(left & right) / len(union) if union else 1.


def best_k(rows, contact_free=False):
    values = []
    for row in rows:
        value = row.get("verified_K")
        if value is None:
            continue
        if contact_free:
            labels = row["labels"]["B"]
            if not any(label["role"] == "minimal" and label["y"]
                       and label.get("assurance") == "VERIFIED_CONTACT_FREE" for label in labels):
                continue
        values.append(value)
    return min(values, default=None)


def root_statistics(rows, candidate_lengths, contact_free=False):
    index = {(tuple(row["pose"]), row["seed"], row["test"], row["candidate"]): row for row in rows}
    if len(index) != len(rows):
        raise ValueError("Duplicate gate evidence key")

    def row(pose, seed, test, candidate=None):
        return index.get((pose, seed, test, candidate), {})

    def attempted(pose, seed):
        return all((pose, seed, T5, c) in index for c in candidate_lengths)

    single_seed = {
        pose: {seed: {c for c in candidate_lengths if verified(row(pose, seed, T5, c), contact_free)}
               for seed in SEEDS if attempted(pose, seed)}
        for pose in POSES
    }
    complete = {p for p, by_seed in single_seed.items() if set(by_seed) == set(SEEDS)}
    v = {pose: {c for seed in SEEDS for c in candidate_lengths
                if verified(row(pose, seed, T5, c), contact_free)} for pose in POSES}
    empty_ok = {pose for pose in POSES if any(verified(row(pose, seed, T1)) for seed in SEEDS)}
    upper = {pose: best_k([row(pose, seed, T4) for seed in SEEDS], contact_free) for pose in POSES}

    def exhausted(pose, c):
        return all(row(pose, seed, T5, c).get("outcome") == "DOMAIN_EXHAUSTED" for seed in SEEDS)

    def exhausted_at_length(pose, length):
        domain = [c for c, k in candidate_lengths.items() if k == length]
        return bool(domain) and all(exhausted(pose, c) for c in domain)

    criteria = {"a": [], "b": [], "c": []}
    distances = {"adjacent": [], "extreme": []}
    for p, q in combinations(POSES, 2):
        if p not in complete or q not in complete:
            continue
        overlap = jaccard(v[p], v[q])
        delta = [round(abs(x - y) / .10) for x, y in zip(p, q)]
        if sum(delta) == 1:
            distances["adjacent"].append(overlap)
        if max(delta) == 2:
            distances["extreme"].append(overlap)
        if p not in empty_ok or q not in empty_ok:
            continue
        for short, long in ((p, q), (q, p)):
            k, m = upper[short], upper[long]
            if k is not None and m is not None and k < m and exhausted_at_length(long, k):
                criteria["a"].append({"poses": [short, long], "upper_bounds": [k, m]})
        for success, failure in ((p, q), (q, p)):
            stable = sorted(c for c in v[success] if exhausted(failure, c)
                            and all(c in single_seed[success][seed] for seed in SEEDS))
            if stable:
                criteria["b"].append({"poses": [success, failure], "candidates": stable})
        if len(v[p] | v[q]) >= 2 and overlap <= .5:
            criteria["c"].append({"poses": [p, q], "jaccard": overlap, "union_size": len(v[p] | v[q])})
    noise = [jaccard(left, right) for by_seed in single_seed.values()
             for left, right in combinations(by_seed.values(), 2)]
    return {"v": v, "single_seed": single_seed, "complete_poses": complete, "empty_ok": empty_ok,
            "upper_bounds": upper, "criteria": criteria, "distances": distances, "noise": noise}


def average(values):
    return {"mean": mean(values) if values else None, "n": len(values)}


def gate_statistics(rows_by_root, candidate_lengths, contact_free=False):
    roots = {root: root_statistics(rows_by_root.get(root, []), lengths, contact_free)
             for root, lengths in candidate_lengths.items()}
    counts = {key: sum(bool(root["criteria"][key]) for root in roots.values()) for key in "abc"}
    pairs = {key: sum(len({frozenset(item["poses"]) for item in root["criteria"][key]})
                      for root in roots.values()) for key in "abc"}
    stats = {
        "root_counts": counts, "pair_counts": pairs,
        "any_criterion_roots": sum(any(root["criteria"].values()) for root in roots.values()),
        "noise": average([value for root in roots.values() for value in root["noise"]]),
    }
    for kind in ("adjacent", "extreme"):
        stats[kind] = average([value for root in roots.values() for value in root["distances"][kind]])
    teacher_wall = [row["wall_s"] for rows in rows_by_root.values() for row in rows
                    if row["test"] == T4 and row["seed"] == 0 and row["outcome"] != "NOT_RUN"]
    return {"roots": roots, **stats,
            "median_t4_seed0_wall_s": median(teacher_wall) if teacher_wall else None,
            "t4_seed0_wall_n": len(teacher_wall)}
