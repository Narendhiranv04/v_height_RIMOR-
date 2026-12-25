"""Film of a stored plan, or of a failed solve up to its failure. Simulation host only, offscreen EGL.

    python -m vheight.hp.film show --root ROOT.json --trace TRACE.json[.gz] --out PREFIX [--failure "TEXT"]
    python -m vheight.hp.film furthest --root ROOT.json --height H --method M1 [--bank bank.jsonl] --out TRACE.json

``show`` executes the stored joint paths again in a new environment at the trace's height, without planning,
and records frames of that run: PREFIX.mp4, or PREFIX.gif without an encoder, and PREFIX.png with key frames.
Before it writes, it checks that the run reaches the recorded states and class.

``furthest`` repeats a failed solve with the same seed and keeps the longest verified prefix it executed.
A solve stores no trace when it fails, so this is a reconstruction: the prefix is real, and the failing move
was never executed. The repeat may get further or less far than the original, because the CPU clock varies.
"""

import argparse
import gzip
import json
from pathlib import Path
import shutil
import subprocess
from types import SimpleNamespace

import numpy as np

from . import mounts

SIZE, FPS, SPEED = (640, 480), 15, 4.0
CAPTION = 58
FREE = "VERIFIED_CONTACT_FREE"


def read_trace(path):
    data = Path(path).read_bytes()
    return json.loads(gzip.decompress(data) if str(path).endswith(".gz") else data)


def describe(steps):
    """The sequence in words, target last."""
    return ", ".join(("target" if s["object"] == "t0" else s["object"]) + f" to {tuple(s['dest'])}"
                     for s in steps if s["op"] == "move") or "no move"


# -------------------------------------------------------------------------------------- running


class Camera:
    """Frames of ``env`` from a copy of its state, so that drawing cannot touch the run."""

    def __init__(self, env, h):
        import mujoco
        from ..p2.witness_frames import camera
        self.mj, self.env, self.model = mujoco, env, env.model
        self.data = mujoco.MjData(self.model)
        self.renderer = mujoco.Renderer(self.model, width=SIZE[0], height=SIZE[1], max_geom=2000)
        self.view, self.options = camera(), mujoco.MjvOption()
        self.view.lookat[2] = h
        room = [i for i in range(self.model.ngeom) if self.model.geom(i).name.startswith(("room_wall_", "skirt_"))]
        self.model.geom_group[room] = 5                    # drawing groups only
        self.options.geomgroup[3] = self.options.geomgroup[5] = 0

    def __call__(self):
        self.data.qpos[:] = self.env.data.qpos
        self.mj.mj_forward(self.model, self.data)
        self.renderer.update_scene(self.data, self.view, self.options)
        return self.renderer.render().copy()


def run(view, trace, allow_untested=False):
    """Execute the trace again. -> (frames, key frames, summary, largest deviation)."""
    from ..hv.trial import patched
    from .execute import Execution, REPLAY_TOL, deviation
    from .motion import Motion
    layer = Motion(view, trace["h"], ceiling_relaxed=trace["ceiling_relaxed"], allow_untested=allow_untested)
    execution, env = Execution(layer), layer.env
    if execution.failed:
        raise SystemExit("The start is not valid at this height")
    camera, frames, state = Camera(env, trace["h"]), [], {"label": "start", "next": float(env.data.time)}
    frames.append((camera(), "start"))
    source = type(env).step

    def step(self, n=1):
        source(self, n)
        if self is env and env.data.time >= state["next"]:
            frames.append((camera(), state["label"]))
            state["next"] = float(env.data.time) + SPEED / FPS

    keys, worst = [frames[0]], 0.0
    with patched(type(env), "step", step):
        for number, item in enumerate(trace["steps"], 1):
            began = len(frames)
            state["label"] = "free move to the ready pose" if item["op"] == "ready" else f"{number}. {describe([item])}"
            record = execution.ready(item["q"]) if item["op"] == "ready" else execution.do(
                {"name": item["object"], "goal": tuple(item["dest"]), "grasp_id": item["grasp"],
                 "azimuth": item["azimuth"], "level": item["level"], "branch": item["branch"],
                 "segments": [{**s} for s in item["segments"]]})
            worst = max(worst, deviation(execution.steps[-1]["after"], item["after"]))
            if not record["ok"]:
                raise SystemExit(f"Step {number} did not repeat: {record['status']}")
            if item["op"] == "move":
                keys += [frames[began + (len(frames) - began) // 2], (camera(), state["label"] + ", done")]
    if worst > REPLAY_TOL:
        raise SystemExit(f"The run left the recorded states by {worst:g}")
    if trace["class"] and execution.summary()["class"] != trace["class"]:
        raise SystemExit("The run has another class than the trace")
    return frames, keys, execution.summary(), worst


# -------------------------------------------------------------------------------------- writing


def font(size):
    from matplotlib import font_manager
    from PIL import ImageFont
    return ImageFont.truetype(font_manager.findfont("DejaVu Sans"), size)


def framed(image, title, label):
    from PIL import Image, ImageDraw
    page = Image.new("RGB", (SIZE[0], SIZE[1] + CAPTION), "white")
    page.paste(Image.fromarray(image), (0, CAPTION))
    pen, size = ImageDraw.Draw(page), 15
    while size > 8 and pen.textlength(title, font=font(size)) > SIZE[0] - 16:
        size -= 1
    pen.text((8, 8), title, fill="#191919", font=font(size))
    pen.text((8, 33), label, fill="#666666", font=font(13))
    return page


def write_film(pages, prefix):
    """MP4 with ffmpeg, else GIF. -> path."""
    encoder = shutil.which("ffmpeg")
    if not encoder:
        path = Path(f"{prefix}.gif")
        small = [p.resize((p.width * 3 // 4, p.height * 3 // 4)).quantize(64) for p in pages]
        small[0].save(path, save_all=True, append_images=small[1:], duration=round(1000 / FPS), loop=0)
        return path
    path = Path(f"{prefix}.mp4")
    subprocess.run([encoder, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s",
                    f"{pages[0].width}x{pages[0].height}", "-r", str(FPS), "-i", "-", "-pix_fmt", "yuv420p", str(path)],
                   input=b"".join(p.tobytes() for p in pages), check=True)
    return path


def sheet(pages, path, columns=3):
    from PIL import Image
    rows = -(-len(pages) // columns)
    page = Image.new("RGB", (columns * pages[0].width, rows * pages[0].height), "white")
    for k, item in enumerate(pages):
        page.paste(item, (k % columns * item.width, k // columns * item.height))
    page.save(path)


def show(view, trace, prefix, failure=None, allow_untested=False):
    frames, keys, summary, worst = run(view, trace, allow_untested)
    if not summary["class"] and not failure:
        raise SystemExit("This trace does not reach the goal; say with --failure where the solve stopped")
    end = f"{summary['relocations']} relocation(s), contact-free" if summary["class"] == FREE else \
        summary["class"] or "Then no plan found"
    title = f"Shelf height {trace['h']:g} m: {describe(trace['steps'])}. {end}"
    last = failure or "target at its goal"
    pages = [framed(*item) for item in ((image, title, f"{label}   ({SPEED:g}x speed)") for image, label in frames)]
    pages += [framed(frames[-1][0], title, last)] * (2 * FPS)
    film = write_film(pages, prefix)
    sheet([framed(image, title, label) for image, label in keys] +
          ([framed(keys[-1][0], title, last)] if failure else []), Path(f"{prefix}.png"))
    return {"film": str(film), "frames": len(pages), "class": summary["class"], "max_deviation": worst}


# -------------------------------------------------------------------------------- failed solves


def furthest(view, h, method, budget_s, seed, record=None, allow_untested=False, ceiling_relaxed=False):
    """-> (result of the repeated solve, trace of the longest contact-free prefix)."""
    from .execute import Execution
    from .plan import parts, solve
    kept = {"moves": -1, "trace": None}

    class Watched(Execution):
        def _append(self, *args, **kwargs):
            before = super().trace()
            result = super()._append(*args, **kwargs)
            good = result["ok"] and result["contact_free"]
            trace = self.trace() if good else before
            moves = sum(s["op"] == "move" for s in trace["steps"])
            if moves > kept["moves"]:
                kept.update(moves=moves, trace=trace)
            return result

    use = SimpleNamespace(**{**vars(parts()), "Execution": Watched})
    result = solve(view, h, budget_s, seed, method, record=record, use=use, allow_untested=allow_untested,
                   ceiling_relaxed=ceiling_relaxed)
    result.pop("trace")
    return result, kept["trace"]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    a = sp.add_parser("show")
    a.add_argument("--trace", required=True)
    a.add_argument("--failure", help="where a failed solve stopped, shown at the end")
    b = sp.add_parser("furthest")
    b.add_argument("--height", type=float, required=True)
    b.add_argument("--method", required=True)
    b.add_argument("--bank", help="frozen plan bank, for M1 and M2")
    b.add_argument("--budget", type=float, default=93.72)
    b.add_argument("--seed", type=int, default=0)
    for part in (a, b):
        part.add_argument("--root", required=True)
        part.add_argument("--out", required=True)
        part.add_argument("--allow-untested", action="store_true")
        part.add_argument("--mount", choices=mounts.MOUNTS, default=None, help="default: that of the trace, else translated")
    b.add_argument("--ceiling-relaxed", action="store_true")
    args = ap.parse_args(argv)
    from ..hv.bank import query_view
    root = json.loads(Path(args.root).read_text())
    view = query_view(root)
    if args.cmd == "show":
        trace = read_trace(args.trace)
        mounts.select(args.mount or trace.get("mount", mounts.LEGACY))
        print(json.dumps(show(view, trace, args.out, args.failure, args.allow_untested)))
        return
    mounts.select(args.mount or mounts.LEGACY)
    record = None
    if args.method in ("M1", "M2"):
        plans = next(b["plans"] for b in map(json.loads, Path(args.bank).read_text().splitlines())
                     if b["root_id"] == root["ids"]["root_id"])
        record = {"sequence": plans[0]["sequence"]} if args.method == "M1" else {
            "plans": [{"sequence": p["sequence"]} for p in plans]}
    result, trace = furthest(view, args.height, args.method, args.budget, args.seed, record, args.allow_untested,
                             args.ceiling_relaxed)
    if result["solved"]:
        raise SystemExit("This time the solve succeeded; nothing written")
    if trace is None:
        raise SystemExit("No move was executed before the failure; nothing to show")
    Path(args.out).write_text(json.dumps(trace))
    print(json.dumps({"failure": result["failure"], "moves": describe(trace["steps"]), "cpu_s": result["cpu_s"]}))


if __name__ == "__main__":
    main()
