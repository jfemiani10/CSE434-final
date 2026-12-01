"""Layout checker: find overlapping text and off-frame objects in a rendered scene.

How it works: `c2a.layout_probe` runs the normal Manim render, but after every
animation it records the bounding box of every visible "unit" on screen and
writes the defects found here to a JSON sidecar. This module holds the pure
geometry, so it can be tested without Manim.

A *unit* is what a viewer reads as one object:
  - a text-like mobject (Text, MathTex, Tex, numbers) as a whole, never its glyphs
  - otherwise the first mobject going down from a top-level object that has its
    own points (a Square, a Line, an Arrow), so plain groups are looked through.
Each unit remembers its top-level *owner*: the object added to the scene.

Defects (thresholds from CLAUDE.md "Layout checker approach"):
  - off_frame: a unit's box extends past the frame by more than FRAME_MARGIN.
  - overlap:   a text unit and another unit with a different owner intersect by
               more than OVERLAP_THRESHOLD of the text's area (text-vs-text uses
               the smaller box). For open curves, lines and arrows the box is
               mostly empty space, so instead their sampled path must actually
               pass through the text. Units of the same owner are one designed group
               (e.g. a labeled triangle), so overlaps inside it are intentional.
               Background owners (axes, number planes) are ignored, and so is
               text sitting entirely inside a closed shape (a label in a box).
Shape-vs-shape overlaps are not flagged: geometric diagrams overlap on purpose,
and our raters' complaints were about text being covered.
"""
from __future__ import annotations

from dataclasses import dataclass

from c2a.config import FRAME_X, FRAME_Y

FRAME_MARGIN = 0.1
OVERLAP_THRESHOLD = 0.15
MIN_TEXT_AREA = 1e-3     # skip empty text
CONTAINED = 0.95         # text this fully inside a closed shape counts as a label in it
TEXT_INSET = 0.15        # a path must cross the inner 70% of a text box, not just graze its edge
MAX_DEFECTS_IN_PROMPT = 8


@dataclass
class Unit:
    uid: str             # stable id across steps, e.g. "MathTex#3"
    label: str           # human-readable, e.g. "MathTex 'a^2 + b^2'"
    owner: str           # uid of the top-level mobject it belongs to
    is_text: bool
    is_background: bool  # owner is an Axes / NumberPlane / coordinate system
    box: tuple[float, float, float, float]   # (left, right, bottom, top)
    is_closed_shape: bool = False             # Square, Circle, Polygon...: can hold a label
    path: list | None = None                  # sampled (x, y) points for open curves/lines/arrows


def area(b) -> float:
    return max(0.0, b[1] - b[0]) * max(0.0, b[3] - b[2])


def intersection(a, b) -> float:
    w = min(a[1], b[1]) - max(a[0], b[0])
    h = min(a[3], b[3]) - max(a[2], b[2])
    return max(0.0, w) * max(0.0, h)


def off_frame(u: Unit) -> dict | None:
    l, r, b, t = u.box
    out = {"left": -FRAME_X - l, "right": r - FRAME_X, "bottom": -FRAME_Y - b, "top": t - FRAME_Y}
    side, by = max(out.items(), key=lambda kv: kv[1])
    if by > FRAME_MARGIN:
        return {"type": "off_frame", "a": u.uid, "a_label": u.label, "side": side, "by": round(by, 2)}
    return None


def path_crosses(t: Unit, path: list) -> float:
    """Fraction of path samples inside the text box (inset), i.e. ink actually over the text."""
    l, r, b, top = t.box
    dx, dy = (r - l) * TEXT_INSET, (top - b) * TEXT_INSET
    inside = sum(1 for x, y in path if l + dx <= x <= r - dx and b + dy <= y <= top - dy)
    return inside / len(path) if path else 0.0


def overlap(t: Unit, u: Unit) -> dict | None:
    """Overlap between text unit t and another unit u (different owners)."""
    if u.path is not None and not u.is_text:
        # Open curve/line/arrow: its bounding box is mostly empty space, so test
        # the sampled path itself against the text.
        if path_crosses(t, u.path) <= 0:
            return None
        return {"type": "overlap", "a": t.uid, "a_label": t.label, "b": u.uid, "b_label": u.label,
                "frac": 1.0, "crosses": True}
    inter = intersection(t.box, u.box)
    if inter <= 0:
        return None
    denom = min(area(t.box), area(u.box)) if u.is_text else area(t.box)
    if denom < MIN_TEXT_AREA:
        return None
    if u.is_closed_shape and not u.is_text and inter >= CONTAINED * area(t.box):
        return None  # a label placed inside a shape (array cell, a^2 in its square): intentional
    frac = inter / denom
    if frac <= OVERLAP_THRESHOLD:
        return None
    return {"type": "overlap", "a": t.uid, "a_label": t.label, "b": u.uid, "b_label": u.label,
            "frac": round(frac, 2)}


def check_step(units: list[Unit]) -> list[dict]:
    """All defects visible at one moment."""
    defects = []
    for u in units:
        d = off_frame(u)
        if d:
            defects.append(d)
    texts = [u for u in units if u.is_text and not u.is_background]
    for i, t in enumerate(texts):
        for u in units:
            if u.owner == t.owner or u.is_background or u is t:
                continue
            if u.is_text and texts.index(u) < i:
                continue  # each text pair once
            d = overlap(t, u)
            if d:
                defects.append(d)
    return defects


def merge_steps(steps: list[list[dict]]) -> list[dict]:
    """Collapse per-step defects to unique ones, keeping the first step and worst size."""
    seen: dict[tuple, dict] = {}
    for step, defects in enumerate(steps, start=1):
        for d in defects:
            key = (d["type"], d["a"], d.get("b"), d.get("side"))
            size = d.get("frac", d.get("by", 0))
            if key not in seen:
                seen[key] = {**d, "step": step, "steps": 1}
            else:
                seen[key]["steps"] += 1
                k = "frac" if "frac" in d else "by"
                seen[key][k] = max(seen[key][k], size)
    return sorted(seen.values(), key=lambda d: d["step"])


def describe(defects: list[dict], limit: int = MAX_DEFECTS_IN_PROMPT) -> str:
    """Plain-language list for the layout-repair prompt."""
    lines = []
    for d in defects[:limit]:
        when = f"after animation {d['step']}"
        if d["type"] == "overlap" and d.get("crosses"):
            lines.append(f"- {when}: the {d['b_label']} runs through the {d['a_label']}. "
                         f"Move the text or the line so they don't cross.")
        elif d["type"] == "overlap":
            lines.append(f"- {when}: the {d['a_label']} overlaps the {d['b_label']} "
                         f"({round(100 * d['frac'])}% of the text is covered). Move one so the text is fully readable.")
        else:
            limit_str = {"left": f"x = -{FRAME_X}", "right": f"x = {FRAME_X}",
                         "bottom": f"y = -{FRAME_Y:g}", "top": f"y = {FRAME_Y:g}"}[d["side"]]
            lines.append(f"- {when}: the {d['a_label']} goes {d['by']} units past the {d['side']} edge of the frame "
                         f"({limit_str}). Move or shrink it so it stays fully on screen.")
    if len(defects) > limit:
        lines.append(f"- ...and {len(defects) - limit} more of the same kind.")
    return "\n".join(lines)
