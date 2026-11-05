"""A step's title folds its block (the `editor` spec, "A step's title folds its fields").

The presenter on the harness (no app) and one Chromium test (`web`) for a click on the jab's damage step in the
browser; Enter on the title in Textual is `test_editor_adapter.test_enter_folds_a_step_in_textual`.
"""

from __future__ import annotations

import pytest

from fights.present import events as EV
from fights.present.editor import steps as PS
from test_editor import data, fewer_sims  # noqa: F401  (fixtures)
from test_editor_presenter import action_node, editor
from test_web_editor import chromium  # noqa: F401  the fixture

TITLE, DAMAGE = "steptitle-on_hit-0", "row-on_hit-0-dice"


def haymaker(d):
    h = editor(d)
    h.tree_to("tree", action_node(h, "haymaker"))
    return h


def test_the_title_reads_as_a_fold_switch(data):
    """The title starts open: `▼`, the step's type in bold, what it does muted, and the block's fields shown."""
    h = haymaker(data)
    title = h.find(TITLE)
    assert title.text.plain.startswith(f"{PS.OPEN} damage: ")
    bold = [title.text.plain[s.start : s.end] for s in title.text.spans if "bold" in str(s.style)]
    assert bold == ["damage"]
    assert any("dim" in str(s.style) for s in title.text.spans)
    assert title.can_focus and title.clickable
    assert h.find(DAMAGE).shown


def test_a_click_folds_and_a_second_opens(data):
    """A click on the title hides the step's fields (`▶`), a second shows them again; the action stays saved."""
    h = haymaker(data)
    p = h.presenter
    before = p.model.action["on_hit"][0].copy()
    h.click(TITLE)
    assert not h.find(DAMAGE).shown and not h.find("row-on_hit-0-stat").shown
    assert h.find(TITLE).text.plain.startswith(PS.FOLDED)
    assert h.find("row-on_hit-1-cond").shown  # the next step left open
    assert not p.model.owner.source.dirty and p.model.unsaved() == set()
    assert p.model.action["on_hit"][0] == before and "fold" not in str(p.model.action)
    h.click(TITLE)
    assert h.find(DAMAGE).shown and h.find(TITLE).text.plain.startswith(PS.OPEN)


def test_the_x_still_removes_the_step(data):
    """The title's `x` removes the step and doesn't fold it."""
    h = haymaker(data)
    a = h.presenter.model.action
    h.click("stepdel-on_hit-0")
    assert [s["step"] for s in a["on_hit"]] == ["condition"]
    assert h.find("row-on_hit-0-cond").shown


def test_the_fold_is_kept_through_an_edit_elsewhere(data):
    """A folded step stays folded while another step's field is edited, and its summary follows its own edits."""
    h = haymaker(data)
    p = h.presenter
    h.set_field("f-on_hit-0-dice", "2d6")
    h.click(TITLE)
    assert "2d6" in h.find(TITLE).text.plain  # the summary of a field edited while it was open
    h.set_field("f-on_hit-1-min_margin", "4")
    assert p.model.action["on_hit"][1]["min_margin"] == 4
    assert not h.find(DAMAGE).shown and h.find(TITLE).text.plain.startswith(PS.FOLDED)


def test_the_fold_follows_its_step(data):
    """A step added before a folded one, or removed before it, leaves the fold on the same step."""
    h = haymaker(data)
    p = h.presenter
    a = p.model.action
    h.click("steptitle-on_hit-1")  # the dazed condition
    h.click("stepdel-on_hit-0")
    assert a["on_hit"][0]["step"] == "condition" and not h.find("row-on_hit-0-cond").shown
    h.pick("stepadd-on_hit", "damage")  # back before it, where the engine plays it
    at = next(i for i, s in enumerate(a["on_hit"]) if s["step"] == "condition")
    assert at == 1 and not h.find("row-on_hit-1-cond").shown and h.find(DAMAGE).shown


def test_enter_and_space_on_the_focused_title(data):
    """Enter and Space on the focused title fold and open it, as a section title's Enter does."""
    h = haymaker(data)
    p = h.presenter
    p.handle(EV.Focused(TITLE))
    h.press("enter")
    assert not h.find(DAMAGE).shown
    h.press("space")
    assert h.find(DAMAGE).shown


@pytest.mark.web
def test_a_step_folded_in_chromium(chromium, data):
    """The jab in Chromium: a click on its On success damage step's title hides its fields, a second shows them."""
    from test_editor_presenter import make_model
    from test_web_fight import poll
    from web_browser import serving

    from fights.present.editor import presenter as EP
    from fights.web import server as SV

    server = SV.Server(lambda: EP.EditorProgram(make_model(data)))
    with serving(server.app()) as url:
        page = chromium.new_page(viewport={"width": 2000, "height": 1100})
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(url + "?cols=200&rows=50")
        page.wait_for_function("window.__fights && window.__fights.firstPaint !== null", timeout=15000)
        p = next(iter(server.sessions.by_id.values())).presenter
        o = next(o for o in p.model.owners for a in o.actions if a.get("id") == "jab")
        p.handle(EP.EV.NodeHighlighted("tree", f"action:{o.key}:jab"))
        page.keyboard.press("F")  # a key: the frame with the jab's form reaches the page
        page.wait_for_selector(f"[data-id={DAMAGE}]", state="visible", timeout=15000)
        assert PS.OPEN in page.inner_text(f"[data-id={TITLE}]")
        page.click(f"[data-id={TITLE}]")
        page.wait_for_selector(f"[data-id={DAMAGE}]", state="hidden", timeout=15000)
        assert PS.FOLDED in page.inner_text(f"[data-id={TITLE}]")
        page.click(f"[data-id={TITLE}]")
        page.wait_for_selector(f"[data-id={DAMAGE}]", state="visible", timeout=15000)
        poll(page, lambda: 0 not in p.folded_steps.get("on_hit", set()))
        assert not p.model.owner.source.dirty
        assert not errors
