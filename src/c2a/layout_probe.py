"""Run a normal Manim render while recording layout defects to a JSON sidecar.

    python -m c2a.layout_probe <sidecar.json> -- <manim CLI args...>

Used by render.py as a drop-in for `python -m manim`. It patches Scene.play
(Scene.wait calls play, so that covers both) to snapshot every visible unit's
bounding box after each animation, then runs Manim's own CLI unchanged. Only
reads positions; it never moves or changes anything, so the video is identical
to a plain render. Runs in the render subprocess, like all LLM code.
"""
from __future__ import annotations

import json
import sys


def main() -> None:
    sidecar = sys.argv[1]
    manim_args = sys.argv[sys.argv.index("--") + 1:]

    import manim
    from manim.scene.scene import Scene

    from c2a.layout import Unit, check_step, merge_steps

    text_types = (manim.Text, manim.MarkupText, manim.Paragraph, manim.SingleStringMathTex,
                  manim.DecimalNumber, manim.Code)
    background_types = (manim.CoordinateSystem, manim.NumberPlane, manim.NumberLine)
    path_samples = 48
    ids: dict[int, str] = {}
    counts: dict[str, int] = {}
    steps: list[list[dict]] = []

    def uid(mob) -> str:
        k = id(mob)
        if k not in ids:
            name = type(mob).__name__
            counts[name] = counts.get(name, 0) + 1
            ids[k] = f"{name}#{counts[name]}"
        return ids[k]

    def label(mob) -> str:
        name = type(mob).__name__
        text = getattr(mob, "tex_string", None) or getattr(mob, "original_text", None) or getattr(mob, "text", None)
        if isinstance(text, str) and text.strip():
            t = " ".join(text.split())
            return f"{name} '{t[:40]}{'...' if len(t) > 40 else ''}'"
        return name

    def visible(mob) -> bool:
        """True if any part has points and is drawn (filled, or stroked with width)."""
        for m in mob.get_family():
            if not m.has_points():
                continue
            if not isinstance(m, manim.VMobject):
                return True  # e.g. images: no opacity getters, count as visible
            if m.get_fill_opacity() > 0.05 or (m.get_stroke_opacity() > 0.05 and m.get_stroke_width() > 0):
                return True
        return False

    def units_of(top) -> list[Unit]:
        owner = uid(top)
        bg = isinstance(top, background_types)
        out = []

        def walk(m):
            is_text = isinstance(m, text_types)
            if is_text or m.has_points():
                if visible(m):
                    try:
                        box = (float(m.get_left()[0]), float(m.get_right()[0]),
                               float(m.get_bottom()[1]), float(m.get_top()[1]))
                    except Exception:  # noqa: BLE001
                        return
                    vm = isinstance(m, manim.VMobject) and not is_text
                    closed = bool(vm and m.is_closed())
                    path = None
                    if vm and not closed:
                        try:
                            path = [tuple(map(float, m.point_from_proportion(i / (path_samples - 1))[:2]))
                                    for i in range(path_samples)]
                        except Exception:  # noqa: BLE001 - degenerate paths: fall back to the box
                            path = None
                    out.append(Unit(uid(m), label(m), owner, is_text, bg, box, closed, path))
                return
            for s in m.submobjects:
                walk(s)

        walk(top)
        return out

    def snapshot(scene) -> None:
        units = []
        for top in scene.mobjects:
            units.extend(units_of(top))
        steps.append(check_step(units))

    original_play = Scene.play

    def play(self, *args, **kwargs):
        result = original_play(self, *args, **kwargs)
        try:
            snapshot(self)
        except Exception as e:  # noqa: BLE001 - never let measurement break the render
            print(f"[layout_probe] snapshot failed: {e}", file=sys.stderr)
        return result

    Scene.play = play

    def write_sidecar() -> None:
        with open(sidecar, "w") as f:
            json.dump({"steps": len(steps), "defects": merge_steps(steps)}, f, indent=1)

    from manim.__main__ import main as manim_main
    sys.argv = ["manim", *manim_args]
    try:
        manim_main()
    except SystemExit:
        write_sidecar()
        raise
    write_sidecar()


if __name__ == "__main__":
    main()
