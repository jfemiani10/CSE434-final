"""Build the RAG corpus and the few-shot example files from ManimCE v0.22.1.

    python scripts/build_manim_corpus.py

Sources (both MIT-licensed, both pinned to the version we render with):
  1. The installed `manim` package's docstrings. The official API reference
     pages are generated from these, so this is the reference docs, exactly
     matching the version we run.
  2. The example gallery, docs/source/examples.rst at tag v0.22.1, saved in
     data/manim_docs/raw/examples.rst.

Writes:
  data/manim_docs/corpus.jsonl   one chunk per line: {id, kind, name, text}
  data/fewshot/*.py              the curated few-shot examples (see FEWSHOT)
"""
from __future__ import annotations

import inspect
import json
import re
import textwrap
from pathlib import Path

import manim

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "manim_docs" / "raw" / "examples.rst"
CORPUS = ROOT / "data" / "manim_docs" / "corpus.jsonl"
FEWSHOT_DIR = ROOT / "data" / "fewshot"

MAX_CLASS_CHARS = 2000
# Only the parts of the API a scene author uses. Utilities (manim.utils.*,
# e.g. an internal `binary_search` helper), the camera and renderer internals
# otherwise match on words and crowd out useful hits.
USER_FACING = ("manim.mobject", "manim.animation", "manim.scene")
MAX_METHOD_CHARS = 1200

# Few-shot examples: short, modern, animated (not :save_last_frame: stills), and covering the four kinds of
# thing our scenes need (graphs on axes, MathTex + transforms, shapes with
# arrows/labels, and animation driven by updaters). Fixed for every scene.
FEWSHOT = ["ArgMinExample", "MovingFrameBox", "PointMovingOnShapes", "MovingAngle"]


def parse_gallery(text: str) -> list[dict]:
    """Return [{name, intro, code}] for every `.. manim:: Name` block."""
    lines = text.splitlines()
    out = []
    for i, line in enumerate(lines):
        m = re.match(r"^\.\. manim:: (\w+)", line)
        if not m:
            continue
        # Code starts after the directive's options (":ref_classes:" etc.) and a blank line.
        j = i + 1
        while j < len(lines) and (lines[j].strip().startswith(":") or not lines[j].strip()):
            j += 1
        code = []
        while j < len(lines) and (lines[j][:1] in (" ", "\t") or not lines[j].strip()):
            code.append(lines[j])
            j += 1
        refs = re.findall(r":ref_\w+: (.*)", "\n".join(lines[i:i + 6]))
        out.append({
            "name": m.group(1),
            "code": textwrap.dedent("\n".join(code)).strip() + "\n",
            "uses": " ".join(refs),
        })
    return out


def _sig(obj) -> str:
    try:
        return str(inspect.signature(obj))
    except (TypeError, ValueError):
        return "(...)"


def _clip(text: str, n: int) -> str:
    return text if len(text) <= n else text[:n].rsplit("\n", 1)[0] + "\n[...]"


def api_chunks() -> list[dict]:
    chunks = []
    for name in sorted(n for n in dir(manim) if not n.startswith("_")):
        obj = getattr(manim, name)
        if not getattr(obj, "__module__", "").startswith(USER_FACING):
            continue
        if inspect.isclass(obj):
            doc = inspect.getdoc(obj) or ""
            bases = ", ".join(b.__name__ for b in obj.__bases__)
            init = _sig(obj.__init__).replace("(self, ", "(").replace("(self)", "()")
            chunks.append({"kind": "class", "name": name,
                           "text": _clip(f"class {name}({bases})\n{name}{init}\n\n{doc}", MAX_CLASS_CHARS)})
            # Methods defined on this class itself (not inherited), with docs.
            for mname, m in vars(obj).items():
                if mname.startswith("_") or not callable(m):
                    continue
                mdoc = inspect.getdoc(m)
                if not mdoc:
                    continue
                sig = _sig(m).replace("(self, ", "(").replace("(self)", "()")
                chunks.append({"kind": "method", "name": f"{name}.{mname}",
                               "text": _clip(f"{name}.{mname}{sig}\n\n{mdoc}", MAX_METHOD_CHARS)})
        elif inspect.isfunction(obj):
            doc = inspect.getdoc(obj) or ""
            chunks.append({"kind": "function", "name": name,
                           "text": _clip(f"{name}{_sig(obj)}\n\n{doc}", MAX_METHOD_CHARS)})
    return chunks


def constant_chunks() -> list[dict]:
    """Names the model often guesses wrong: colors, directions, rate functions."""
    colors = sorted(n for n in dir(manim) if n.isupper() and isinstance(getattr(manim, n), manim.ManimColor))
    dirs = [n for n in ["UP", "DOWN", "LEFT", "RIGHT", "UL", "UR", "DL", "DR", "ORIGIN", "IN", "OUT"] if hasattr(manim, n)]
    rates = sorted(n for n in dir(manim.rate_functions) if not n.startswith("_")
                   and inspect.isfunction(getattr(manim.rate_functions, n)))
    return [
        {"kind": "constants", "name": "colors",
         "text": "Built-in color constants (anything else must be a hex string like \"#00FFFF\"):\n" + ", ".join(colors)},
        {"kind": "constants", "name": "directions",
         "text": "Direction constants (3D numpy vectors): " + ", ".join(dirs)
                 + ". Frame: x in [-7.11, 7.11], y in [-4, 4]."},
        {"kind": "constants", "name": "rate_functions",
         "text": "Rate functions (pass as rate_func=...): " + ", ".join(rates)},
    ]


def main() -> None:
    gallery = parse_gallery(RAW.read_text())
    chunks = [{"kind": "example", "name": g["name"],
               "text": f"Example scene {g['name']} (uses: {g['uses']})\n\n{g['code']}"} for g in gallery]
    chunks += api_chunks() + constant_chunks()
    for i, c in enumerate(chunks):
        c["id"] = i
    CORPUS.parent.mkdir(parents=True, exist_ok=True)
    with CORPUS.open("w") as f:
        for c in chunks:
            f.write(json.dumps({"id": c["id"], "kind": c["kind"], "name": c["name"], "text": c["text"]}) + "\n")
    kinds = {}
    for c in chunks:
        kinds[c["kind"]] = kinds.get(c["kind"], 0) + 1
    print(f"Corpus: {len(chunks)} chunks {kinds} -> {CORPUS.relative_to(ROOT)}")

    FEWSHOT_DIR.mkdir(parents=True, exist_ok=True)
    by_name = {g["name"]: g for g in gallery}
    for name in FEWSHOT:
        (FEWSHOT_DIR / f"{name}.py").write_text("from manim import *\n\n" + by_name[name]["code"])
    print(f"Few-shot: {FEWSHOT} -> {FEWSHOT_DIR.relative_to(ROOT)}/")


if __name__ == "__main__":
    main()
