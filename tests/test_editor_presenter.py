"""The editor presenter (`web-editor-records`, section 3): the record half on the harness, without Textual.

The same data as tests/test_editor.py (copies in tmp_path), the editor's model built as `EditorApp` builds it, the
presenter driven through `tests/present.py`'s harness at the manual's 200x50.
"""

from __future__ import annotations

import json

import pytest

from fights.engine import balance as B
from fights.engine import rating as RT
from fights.present import kit as K
from fights.present.editor import presenter as EP
from fights.present.editor import records as PR
from fights.present.editor.docs import sorted_actions
from fights.present.editor.model import EditorModel
from present import Harness
from test_editor import data, mirror  # noqa: F401  the fixture

SIZE = (200, 50)


@pytest.fixture(autouse=True)
def fewer_sims(monkeypatch):
    monkeypatch.setattr(B, "SIMS", 300)
    monkeypatch.setattr(B, "PEER_SIMS", 60)
    monkeypatch.setattr(RT, "DUELS", 6)
    monkeypatch.setattr(PR, "RATING_JOBS", 1)


def make_model(d) -> EditorModel:
    return EditorModel(d / "common_actions", d / "common_creatures", d / "fighters", mirror(d), d / "maps",
                       scenarios=d / "scenarios", objects=d / "objects", tilesets=d / "tiles", logs=d / "logs",
                       tournaments=d / "tournaments", campaigns=d / "campaigns", worlds=d / "worlds")  # fmt: skip


def editor(d) -> Harness:
    return Harness(EP.EditorProgram(make_model(d)), SIZE)


def action_node(h: Harness, aid: str, scope: str = "common") -> str:
    m = h.presenter.model
    o = next(o for o in m.owners if o.scope == scope and any(a.get("id") == aid for a in o.actions))
    return f"action:{o.key}:{aid}"


def test_the_first_action_opens_with_the_tree_focused(data):
    h = editor(data)
    p = h.presenter
    m = p.model
    first = next(o for o in m.owners if o.actions)
    a = sorted_actions(first.actions)[0]
    assert m.mode == "action" and m.action is a
    assert p.focused == "tree" and h.find("tree").cursor == f"action:{first.key}:{a['id']}"
    assert h.find("f-id").value == a["id"]
    assert json.loads(h.find("json").text) == a


def test_down_onto_another_action_opens_it(data):
    h = editor(data)
    before = h.presenter.model.action
    h.press("down")
    after = h.presenter.model.action
    assert after is not None and after is not before
    assert h.find("f-id").value == after["id"]


def test_a_cost_typed(data):
    h = editor(data)
    h.tree_to("tree", action_node(h, "haymaker"))
    a = h.presenter.model.action
    assert a["id"] == "haymaker"
    h.set_field("f-cost", "")
    h.set_field("f-cost", "4")
    assert a["cost"] == 4
    assert h.presenter.model.owner.source.dirty
    assert h.presenter.title().endswith("(1 unsaved file)")


def test_browsing_changes_nothing(data):
    h = editor(data)
    for _ in range(12):
        h.press("down")
    assert h.presenter.model.unsaved() == set()


def test_a_renamed_action_stays_under_the_cursor(data):
    h = editor(data)
    h.tree_to("tree", action_node(h, "haymaker"))
    h.set_field("f-id", "haymaker_two")
    assert h.find("tree").cursor == action_node(h, "haymaker_two")
    assert h.presenter.model.action["id"] == "haymaker_two"
    h.set_field("f-category", "grapple") if isinstance(h.find("f-category"), K.Input) else h.pick(
        "f-category", "grapple"
    )
    assert h.find("tree").cursor == action_node(h, "haymaker_two")
    assert f"category:{h.presenter.model.owner.key}:grapple" in h.presenter.expanded["tree"]


def test_a_push_for_the_jab(data):
    h = editor(data)
    h.tree_to("tree", action_node(h, "jab"))
    a = h.presenter.model.action
    h.pick("stepadd-on_hit", "push")
    assert any(s.get("step") == "push" for s in a["on_hit"])
    assert h.presenter.model.owner.source.dirty


def test_the_haymakers_figures(data):
    h = editor(data)
    h.tree_to("tree", action_node(h, "haymaker"))
    h.advance(1)
    assert h.run_workers() >= 1
    assert h.presenter.model.last_stats is not None
    assert "Hit" in h.presenter.stats.plain or "Automatic" in h.presenter.stats.plain


def test_a_stale_result_is_dropped(data):
    h = editor(data)
    h.tree_to("tree", action_node(h, "haymaker"))
    h.advance(1)  # the figures' worker queued for this edit
    h.set_field("f-cost", "5")  # a newer edit: the queued result is for an older one
    h.run_workers()
    assert h.presenter.model.last_stats is None


def test_the_ladders_progress(data, monkeypatch):
    h = editor(data)
    o = next(o for o in h.presenter.model.owners if o.scope == "sheet")
    h.tree_to("tree", f"owner:{o.key}")
    assert h.presenter.model.mode == "sheet"
    seen = []
    show = h.presenter.on_worker_progress

    def spy(event):
        seen.append(event.value[1])
        show(event)

    monkeypatch.setattr(h.presenter, "on_worker_progress", spy)
    h.advance(1)
    h.run_workers()
    assert "rungs" in seen
    assert "Strength" in h.presenter.stats.plain


def test_a_new_fighter_and_a_taken_name(data):
    h = editor(data)
    o = next(o for o in h.presenter.model.owners if o.scope == "sheet")
    h.tree_to("tree", f"owner:{o.key}")
    h.press("ctrl+n")
    assert isinstance(h.presenter, EP.AskPresenter)
    h.set_field("ask-name", o.label)
    h.click("ask-create")
    assert "already has that name" in h.presenter.error
    h.set_field("ask-name", "Dock Worker")
    h.click("ask-create")
    assert isinstance(h.presenter, EP.EditorPresenter)
    assert h.presenter.model.owner.label == "Dock Worker" and h.presenter.model.mode == "sheet"


def test_a_delete_asks_and_unsaved_then_quit_asks(data):
    h = editor(data)
    h.tree_to("tree", action_node(h, "jab"))
    h.press("ctrl+q")
    assert h.exited  # nothing unsaved: it quits
    h = editor(data)
    h.tree_to("tree", action_node(h, "jab"))
    h.click("delete")
    assert isinstance(h.presenter, EP.ConfirmPresenter)
    h.click("yes")
    assert h.presenter.model.unsaved()
    h.press("ctrl+q")
    assert isinstance(h.presenter, EP.ConfirmPresenter) and "Unsaved changes" in h.presenter.question
    h.press("escape")
    assert not h.exited


def test_a_cost_through_the_json(data):
    h = editor(data)
    h.tree_to("tree", action_node(h, "jab"))
    a = h.presenter.model.action
    new = dict(a, cost=7)
    h.set_field("json", json.dumps(new))
    h.click("apply")
    assert h.presenter.model.action["cost"] == 7


def test_esc_leaves_a_field(data):
    h = editor(data)
    h.click("f-name")
    assert h.presenter.focused == "f-name"
    h.press("escape")
    assert h.presenter.focused == "form"


def test_a_fields_help(data):
    h = editor(data)
    h.click("f-cost")
    h.view()
    assert h.presenter.help.plain.startswith("cost  ")
    assert isinstance(h.find("help"), K.Static)


def test_a_world_opened_from_the_command_line(data):
    """web-editor, "A world opened from the command line" (web-editor-scenarios): `--open world:Ashford/anchor` (the
    model's `open_at`, as `editor --web --open` sets it): the Form tab shows Ashford's world form with the entry into
    The Anchor selected, and the tree's cursor is on Ashford."""
    from fights.present.editor import tree as TRE  # noqa: PLC0415

    model = make_model(data)
    model.open_at = "world:Ashford/anchor"
    h = Harness(EP.EditorProgram(model), SIZE)
    p = h.presenter
    doc = next(d for d in model.worlds if d.name == "Ashford")
    assert model.mode == "world" and model.world is doc and p.form_id() == "form-world"
    assert p.world_area.selection == ("entry", "bar_door") and p.world_area.opened == ("place", "anchor")
    assert p.cursors["tree"] == TRE.doc_id("world", doc)
    assert not [n for n in h.notifications if "--open" in n[0]]
