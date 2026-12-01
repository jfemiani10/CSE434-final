"""Layout checker geometry (no Manim needed)."""
from c2a.layout import Unit, check_step, describe, merge_steps


def U(uid, box, owner=None, text=False, bg=False, closed=False, path=None):
    return Unit(uid, uid, owner or uid, text, bg, box, closed, path)


def kinds(defects):
    return sorted((d["type"], d["a"], d.get("b")) for d in defects)


def test_text_overlapping_shape_is_flagged():
    d = check_step([U("Text#1", (0, 2, 0, 1), text=True), U("Square#1", (1, 3, -1, 2))])
    assert kinds(d) == [("overlap", "Text#1", "Square#1")]


def test_label_fully_inside_closed_shape_is_intentional():
    d = check_step([U("MathTex#1", (0.5, 1, 0.5, 1), text=True), U("Square#1", (0, 2, 0, 2), closed=True)])
    assert d == []


def test_same_owner_and_background_are_ignored():
    units = [U("MathTex#1", (0, 1, 0, 1), owner="VGroup#1", text=True),
             U("Triangle#1", (0, 2, 0, 2), owner="VGroup#1"),
             U("Text#1", (5, 6, 0, 1), text=True),
             U("Line#1", (4, 7, 0, 1), owner="Axes#1", bg=True)]
    assert check_step(units) == []


def test_curve_near_label_is_ok_but_curve_through_label_is_not():
    near = [(x / 10, 3.0) for x in range(0, 40)]          # passes above the text
    through = [(x / 10, 0.5) for x in range(0, 40)]       # passes through it
    text = U("Text#1", (1, 2, 0, 1), text=True)
    assert check_step([text, U("Curve#1", (0, 4, 0, 3), path=near)]) == []
    d = check_step([text, U("Curve#2", (0, 4, 0, 1), path=through)])
    assert kinds(d) == [("overlap", "Text#1", "Curve#2")] and d[0]["crosses"]


def test_off_frame():
    d = check_step([U("Text#1", (6.5, 8.0, 0, 1), text=True)])
    assert d[0]["type"] == "off_frame" and d[0]["side"] == "right" and d[0]["by"] > 0.8


def test_text_pairs_counted_once():
    d = check_step([U("Text#1", (0, 2, 0, 1), text=True), U("Text#2", (1, 3, 0, 1), text=True)])
    assert len(d) == 1


def test_merge_and_describe():
    step = [{"type": "off_frame", "a": "Text#1", "a_label": "Text 'x'", "side": "top", "by": 0.5}]
    merged = merge_steps([step, step, []])
    assert len(merged) == 1 and merged[0]["step"] == 1 and merged[0]["steps"] == 2
    assert "past the top edge" in describe(merged)
