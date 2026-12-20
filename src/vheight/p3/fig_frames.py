"""F10: representative trajectory frames from STORED sweep witnesses (MuJoCo EGL; compute host only).

Kinematic replay as in P2-V1b (`vheight.p2.witness_frames`): stored joint waypoints, payload rigid between grasp and
release, scene re-settled at the recorded cells between steps.  The X phase starts from the scene's initial cells;
the Y phase starts from the planned endpoint cells, exactly as the X/Y evaluator resets them.  Nothing is re-planned
and no physics is integrated: frames illustrate stored witnesses, they do not re-verify them.  Examples are chosen
by `fig_data.select_examples` (rule `fig_data.SELECTION_RULE`), recorded in F10_selection.json before rendering.
"""

from hashlib import sha256
import json
from pathlib import Path

import numpy as np

from ..p2.figures_core import decorate, save, setup_matplotlib
from ..p2.witness_frames import (COLUMNS, FRAME_H, FRAME_W, CAMERA, SceneRenderer, marker_positions, replay_step,
                                 segments, witness_path)
from . import fig_data as fd

KIND_TITLE = {"height_failure": "succeeds at nominal, fails at h = −12.5 cm",
              "lateral_failure": "succeeds at nominal, fails at the lateral extreme",
              "robust_success": "robust success (all 21 placements × 3 seeds)"}


def fetch_rows(runs, keys):
    want, out = set(keys), {}
    with Path(runs).open() as f:
        for line in f:
            if any(k in line for k in want - set(out)):
                row = json.loads(line)
                if row["job_key"] in want:
                    out[row["job_key"]] = row
            if len(out) == len(want):
                break
    return out


def replay_phase(env, rend, cells, plan, steps, wids, store):
    """Replay one evaluator phase.  Returns entries with images and annotations (cells is updated in place)."""
    import mujoco
    from ..scene_adapter import S
    from ..source import teacher
    A = teacher().A
    A.settle(env, cells)
    last = mujoco.MjData(env.model)
    last.qpos[:] = env.data.qpos
    wids = list(wids)
    out = []
    for index, (obj, dest) in enumerate(plan):
        step = steps[index] if index < len(steps) else None
        entry = {"index": index, "object": obj, "dest": list(dest), "images": {}, "status": None,
                 "reason": None if step is None else step.get("status"), "witness": None}
        if step is None:
            entry["status"] = "not_attempted"
        elif step.get("grasp_id") is None:   # planner returned no plan: no witness exists for this step
            entry["status"] = "failed_no_plan"
            entry["shown"] = "last executed state" if any(e["status"] == "ok" for e in out) else \
                "phase start state (no step executed in this phase)"
            entry["images"]["last"] = rend.render(last, marker_positions(env, last, obj))
        else:
            wid = wids.pop(0)
            path = witness_path(store, wid)
            with np.load(path, allow_pickle=False) as archive:
                paths = segments(archive)
            A.settle(env, cells)
            info = dict(env.objects[env.obj_id(obj)], pos=env.obj_pos(obj))
            grasp = next(g for g in S.grasp_poses(info, env.table_z) if g["id"] == step["grasp_id"])
            snaps, data, payload_end = replay_step(env, paths, grasp, obj)
            for col in COLUMNS:
                if snaps.get(col) is not None:
                    data.qpos[:] = snaps[col]
                    entry["images"][col] = rend.render(data, marker_positions(env, data, obj))
            cell = env.cell_at(payload_end[:2])
            entry.update(witness=wid, witness_sha256=sha256(path.read_bytes()).hexdigest(),
                         grasp_id=step["grasp_id"], status="ok" if step.get("ok") else "failed_after_plan",
                         end_cell_check={"recorded": step.get("end_cell"),
                                         "replay": None if cell is None else list(cell[:2])})
            last = mujoco.MjData(env.model)
            last.qpos[:] = data.qpos
            if step.get("ok"):
                cells[obj] = tuple(step.get("end_cell") or dest)
        out.append(entry)
        if step is not None and not step.get("ok"):
            break
    return out


def replay_row(row, root, store):
    """X and Y each in a freshly built environment, as `rimor_xy.run_phase` does."""
    from ..p2.teacher import build_env
    pose = tuple(row["pose_m"])
    seq = [(o, tuple(c)) for o, c in row["sequence"]]
    initial = {k: tuple(v) for k, v in root["initial_cells"].items()}
    out = []
    for phase, cells, plan in (("X", dict(initial), seq),
                               ("Y", {**initial, **dict(seq)}, [("t0", tuple(root["goal"]))])):
        env = build_env(root, pose)
        rend = SceneRenderer(env)
        rec = row["xy"][phase.lower()]
        entries = replay_phase(env, rend, cells, plan, rec["steps"], rec["witnesses"], store)
        rend.close()
        for e in entries:
            e["phase"] = phase
        out += entries
    return out


def figure(ctx, pick, rows, replays):
    from matplotlib.patches import Rectangle
    plt = setup_matplotlib()
    nrow = max(len(replays[k]) for k in replays)
    pw, ph = 1.7, 1.7 * FRAME_H / FRAME_W
    left, mid, right, gap, head, foot = 0.95, 0.35, 0.1, 0.5, 1.95, 0.4
    W = left + 2 * len(COLUMNS) * pw + mid + right
    H = head + nrow * (ph + gap) + foot
    fig = plt.figure(figsize=(W, H))

    def box(side, r, c, span=1):
        x = left + side * (len(COLUMNS) * pw + mid) + c * pw
        y = H - head - r * (ph + gap) - ph
        return fig.add_axes([x / W, y / H, span * pw / W - 0.02 / W, ph / H])

    for side, key in enumerate(pick["keys"].values()):
        row = rows[key]
        u, h = row["placement_cm"]
        verdict = row["outcome"]
        xc = (left + side * (len(COLUMNS) * pw + mid) + len(COLUMNS) * pw / 2) / W
        fig.text(xc, 1 - (head - 0.42) / H, f"placement u={u:+g}, h={h:+g} cm · seed {row['seed']} · {verdict}",
                 ha="center", va="bottom", fontsize=10, weight="bold",
                 color="#1d5e3a" if verdict in fd.VERIFIED else "#333333")
        for c, col in enumerate(COLUMNS):
            fig.text((left + side * (len(COLUMNS) * pw + mid) + (c + .5) * pw) / W, 1 - (head - 0.1) / H, col,
                     ha="center", va="bottom", fontsize=8, weight="bold")
        for r, e in enumerate(replays[key]):
            tag = (f"X reloc {e['index'] + 1}" if e["phase"] == "X" else "Y target") + \
                  f": {e['object']}→{e['dest'][0]},{e['dest'][1]}"
            if e["status"] == "not_attempted":
                ax = box(side, r, 0, len(COLUMNS))
                ax.axis("off")
                ax.text(0.01, 0.5, f"{tag}: not attempted (an earlier step failed)", fontsize=7.5, color="#555555")
                continue
            if e["status"] == "failed_no_plan":
                ax = box(side, r, 0)
                ax.imshow(e["images"]["last"])
                ax.set_xticks([]), ax.set_yticks([])
                for s in ax.spines.values():
                    s.set(edgecolor="#555555", linewidth=2.2, linestyle="--")
                note = box(side, r, 1, len(COLUMNS) - 1)
                note.set_xlim(0, 1), note.set_ylim(0, 1), note.axis("off")
                note.add_patch(Rectangle((0.01, 0.04), 0.98, 0.92, fc="#e6e6e6", ec="#777777", hatch="////", lw=1))
                note.text(0.04, 0.5, f"FAILED STEP — planner returned no plan ({e['reason']}); no witness exists.\n"
                          f"Left: {e['shown']}. UNKNOWN evidence: a non-exhaustive grasp sampler\n"
                          "found no plan; this is not an infeasibility proof.", fontsize=7, va="center",
                          bbox=dict(fc="white", ec="none", alpha=.9, pad=3))
            else:
                for c, col in enumerate(COLUMNS):
                    ax = box(side, r, c)
                    ax.set_xticks([]), ax.set_yticks([])
                    if col in e["images"]:
                        ax.imshow(e["images"][col])
                    ok = e["status"] == "ok"
                    for s in ax.spines.values():
                        s.set(edgecolor="#bbbbbb" if ok else "#444444", linewidth=0.8 if ok else 2.2)
                    if not ok:
                        ax.text(0.5, 0.97, "COMMANDED ONLY", transform=ax.transAxes, ha="center", va="top",
                                fontsize=6, weight="bold", bbox=dict(fc="#e6e6e6", ec="#777777", pad=1.2))
                    if c == 0:
                        ax.set_ylabel(tag + (f"\ng{e['grasp_id']} · w {e['witness'][:6]}" if ok else
                                             f"\nNOT VERIFIED: {e['reason'][:28]}"), fontsize=6.6)
                continue
            ax.set_ylabel(tag, fontsize=6.6)
    title = f"F10 · {pick['kind'].replace('_', ' ')} — {KIND_TITLE[pick['kind']]}"
    sub = (f"Scene {pick['scene'][:12]} (tier {fd.TIER_SHORT[pick['tier']]}, K={pick['K']}, RIMOR decision L="
           f"{pick['L']}, {pick['nobj']} objects). Kinematic replay of STORED witness waypoints (no re-planning, no "
           "physics); X phase from the initial cells, Y phase from the planned endpoint cells (independent reset, as "
           "evaluated). Fixed world camera; the shelf moves with the placement, the robot base does not. Green sphere "
           "= target t0, orange = object handled in that step. Selection rule fixed in advance (F10_selection.json).")
    decorate(fig, None, title, ctx.banner, sub)
    fig.text(0.005, 0.003, ctx.footer(), fontsize=6.5, color="#444444")
    name = f"F10_frames_{pick['kind']}"
    return name, save(fig, ctx.out, name, formats=("png",))


def render_f10(ctx, runs, roots, store):
    picks = fd.select_examples(ctx.rows)
    selection = {"rule": fd.SELECTION_RULE, "camera": CAMERA, "frame_px": [FRAME_W, FRAME_H],
                 "picks": [{k: v for k, v in p.items()} for p in picks]}
    ctx.out.mkdir(parents=True, exist_ok=True)
    (ctx.out / "F10_selection.json").write_text(json.dumps(selection, indent=1, default=str) + "\n")
    keys = [k for p in picks if p["scene"] for k in p["keys"].values()]
    rows = fetch_rows(runs, keys)
    items, manifest = [], []
    for p in picks:
        if not p["scene"]:
            continue
        replays = {}
        for key in p["keys"].values():
            row = rows[key]
            root = json.loads((Path(roots) / f"{row['root_id']}.json").read_text())
            replays[key] = replay_row(row, root, store)
        name, files = figure(ctx, p, rows, replays)
        manifest.append({"kind": p["kind"], "scene12": p["scene"][:12], "files": files,
                         "rows": {k: {"outcome": rows[k]["outcome"],
                                      "steps": [{x: v for x, v in e.items() if x != "images"} for e in replays[k]]}
                                  for k in p["keys"].values()}})
        items.append({"name": name, "title": f"F10 · {p['kind'].replace('_', ' ')}", "files": files,
                      "caption": f"Stored-witness kinematic replay, scene {p['scene'][:12]}, "
                                 + " vs ".join(f"{pl}: {o}" for pl, o in p["outcomes"].items())})
    # job keys contain the scene hash only (no root ids); kept local alongside the PNGs
    (ctx.out / "F10_frames_manifest.json").write_text(json.dumps(manifest, indent=1, default=str) + "\n")
    items.append({"name": "F10_selection", "title": "F10 selection record", "caption": "Pre-declared rule and picks.",
                  "files": {"json": "F10_selection.json", "manifest": "F10_frames_manifest.json"}})
    return items
