"""Prompt assembly for few-shot and RAG conditions (no API calls)."""
import pytest

from c2a.codegen import build_prompt, fewshot_block
from c2a.config import CONDITIONS
from c2a.planner import get_storyboard, load_concepts
from c2a.rag import Chunk, format_context


@pytest.fixture(scope="module")
def scene():
    c = load_concepts()[0]
    return c, get_storyboard(c)


def test_zero_shot_prompt_has_no_added_context(scene):
    c, sb = scene
    p, _, retrieved = build_prompt(c, sb, 1, CONDITIONS["zero_shot"])
    assert "### Example:" not in p and "documentation" not in p and retrieved is None


def test_few_shot_prompt_ends_with_the_exact_zero_shot_task(scene):
    c, sb = scene
    zs, _, _ = build_prompt(c, sb, 1, CONDITIONS["zero_shot"])
    fs, _, _ = build_prompt(c, sb, 1, CONDITIONS["few_shot"])
    assert fs.endswith(zs) and fs.count("### Example:") == 4


def test_fewshot_examples_are_complete_modern_scenes():
    block = fewshot_block()
    assert "from manim import *" in block and "manimlib" not in block
    assert block.count("class ") >= 4


def test_format_context_respects_budget():
    chunks = [Chunk(i, "class", f"C{i}", "x" * 3000) for i in range(5)]
    out = format_context(chunks, max_chars=7000)
    assert out.count("### C") == 2 and len(out) <= 7000


def test_rag_conditions_are_cumulative():
    assert CONDITIONS["rag"].few_shot and CONDITIONS["rag"].rag
    assert CONDITIONS["rag_repair"].error_repair and not CONDITIONS["few_shot"].rag
