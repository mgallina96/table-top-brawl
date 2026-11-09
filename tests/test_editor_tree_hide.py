"""The editor's left column hidden and shown (ctrl+b), and the scenario form's room for its map."""

from __future__ import annotations

import pytest

from fights.present.editor import forms as FM
from fights.present.editor import scenarios as SC
from fights.present.editor import scnform as SF
from test_editor import data, mirror  # noqa: F401  the fixture
from test_editor_presenter import fewer_sims  # noqa: F401  (autouse)
from test_editor_scenarios_web import editor, open_scenario


def hidden(h, cid: str = "left") -> bool:
    return all(h.find(cid).style.get(k) == v for k, v in FM.HIDDEN.items())


def test_hiding_and_showing_the_tree(data):
    """editor, "Hiding the tree": ctrl+b hides it and takes the focus off it; again shows it."""
    h = editor(data)
    h.presenter.focused = "tree"
    assert not hidden(h)
    h.press("ctrl+b")
    assert hidden(h) and h.presenter.focused != "tree"
    h.press("ctrl+b")
    assert not hidden(h)


def test_the_trees_panel_key_shows_it(data):
    """editor, "Back by its panel key": the tree's own key brings it back, focused."""
    h = editor(data)
    h.press("ctrl+b")
    h.presenter.action_focus_panel("tree")
    assert not hidden(h) and h.presenter.focused == "tree"


def test_the_focus_stays_on_a_form(data):
    h = editor(data)
    open_scenario(h)
    h.presenter.focused = SF.PLACER
    h.press("ctrl+b")
    assert hidden(h) and h.presenter.focused == SF.PLACER


def test_a_wide_form_has_its_head_on_one_row(data):
    """editor, "The fields beside the briefing": a wide body; a narrow one keeps them stacked."""
    h = editor(data)
    open_scenario(h)
    rows, _ = h.size[1], None
    h.report("scn-body", SF.WIDE_HEAD, rows - 14)
    assert h.find("scn-head") is not None
    h.report("scn-body", SF.WIDE_HEAD - 1, rows - 14)
    with pytest.raises((KeyError, AttributeError, AssertionError, TypeError)):
        assert h.find("scn-head") is not None


def test_the_figures_narrow_for_a_scenario(data):
    h = editor(data)
    open_scenario(h)
    assert h.find("right").style["width"] == "44"
    assert SF.ENTRIES_BOX["width"] == str(SC.ENTRIES_W)
