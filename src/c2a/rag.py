"""Retrieval over the ManimCE v0.22.1 docs corpus (data/manim_docs/corpus.jsonl).

Dense retrieval: every chunk is embedded once with all-MiniLM-L6-v2 (via
fastembed/ONNX, CPU) and cached in data/manim_docs/index/; a query is embedded
the same way and the top-k chunks by cosine similarity are returned.

Retrieval is deterministic (same query -> same chunks), so prompts that
include retrieved docs stay cacheable and reproducible.

Build the corpus first with `python scripts/build_manim_corpus.py`.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np

from c2a.config import DATA_DIR, ROOT

CORPUS_PATH = DATA_DIR / "manim_docs" / "corpus.jsonl"
INDEX_DIR = DATA_DIR / "manim_docs" / "index"
EMBED_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
EMBED_CACHE = ROOT / ".cache" / "fastembed"

TOP_K = 6
MAX_CONTEXT_CHARS = 7000   # ~2k tokens of docs per prompt


@dataclass
class Chunk:
    id: int
    kind: str      # example | class | method | function | constants
    name: str
    text: str
    score: float = 0.0


class Retriever:
    def __init__(self, corpus_path: Path = CORPUS_PATH):
        if not corpus_path.exists():
            raise FileNotFoundError(f"{corpus_path} missing; run `python scripts/build_manim_corpus.py`")
        self.chunks = [Chunk(**json.loads(line)) for line in corpus_path.read_text().splitlines() if line.strip()]
        self._model = None
        self.embeddings = self._load_or_build_index(corpus_path)

    # -- public ---------------------------------------------------------------
    def search(self, query: str, k: int = TOP_K) -> list[Chunk]:
        q = self._embed([query])[0]
        scores = self.embeddings @ q
        out: list[Chunk] = []
        for i in np.argsort(-scores):
            c = self.chunks[int(i)]
            out.append(Chunk(c.id, c.kind, c.name, c.text, float(scores[i])))
            if len(out) == k:
                break
        return out

    # -- internals ------------------------------------------------------------
    def _embed(self, texts: list[str]) -> np.ndarray:
        if self._model is None:
            from fastembed import TextEmbedding
            self._model = TextEmbedding(EMBED_MODEL, cache_dir=str(EMBED_CACHE))
        v = np.array(list(self._model.embed(texts)), dtype=np.float32)
        return v / np.linalg.norm(v, axis=1, keepdims=True)

    def _load_or_build_index(self, corpus_path: Path) -> np.ndarray:
        # Key the index on corpus content + model, so a rebuilt corpus re-embeds.
        digest = hashlib.sha256(corpus_path.read_bytes() + EMBED_MODEL.encode()).hexdigest()[:16]
        path = INDEX_DIR / f"embeddings_{digest}.npy"
        if path.exists():
            return np.load(path)
        INDEX_DIR.mkdir(parents=True, exist_ok=True)
        emb = self._embed([c.text for c in self.chunks])
        np.save(path, emb)
        return emb


@lru_cache(maxsize=1)
def get_retriever() -> Retriever:
    """One retriever per process (loading the model and index takes a few seconds)."""
    return Retriever()


def scene_query(concept: dict, title: str, visual: str) -> str:
    """What we search with: the concept plus what this scene must show."""
    return f"{concept['name']}. {title}. {visual}"


def format_context(chunks: list[Chunk], max_chars: int = MAX_CONTEXT_CHARS) -> str:
    """Render retrieved chunks for the prompt, within a character budget."""
    parts, used = [], 0
    for c in chunks:
        block = f"### {c.name} ({c.kind})\n{c.text.strip()}\n"
        if used + len(block) > max_chars:
            break
        parts.append(block)
        used += len(block)
    return "\n".join(parts)
