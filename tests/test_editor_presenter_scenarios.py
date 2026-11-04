"""The web editor's scenarios not covered elsewhere (`web-editor-records`, task 6.4), on the harness without Textual.

The same copies in tmp_path as tests/test_editor.py, the editor presenter as `editor --web` serves it. Beside these:
tests/test_editor_presenter.py, test_editor_presenter_more.py, test_web_editor.py and test_web_editor_code.py.
"""

from __future__ import annotations

import json
import subprocess
import sys

from fights.engine import paths
from fights.present import kit as K
from fights.present.editor import presenter as EP
from fights.present.editor import tree as TR
from test_editor import data, mirror  # noqa: F401  the fixture
from test_editor_presenter import action_node, editor, fewer_sims  # noqa: F401  (autouse)


def test_new_tournament_not_here_yet(data):
    """web-editor, "New scenario not here yet" (a tournament now: scenarios are in): ctrl+n on the Tournaments group
    notifies; the tournaments are the same."""
    h = editor(data)
    before = list(h.presenter.model.tournaments)
    h.tree_to("tree", TR.group_id("tournament"))
    h.press("ctrl+n")
    assert ("New tournament isn't in the web version yet: run `uv run editor` for it", "warning") in h.notifications
    assert h.presenter.model.tournaments == before


def test_a_map_moved_in_the_browser(data):
    """web-editor, "A map moved in the browser": Folder `city` on Maps, Night Alley moved there, saved; the
    scenario that named `alley.json` names `city/alley.json`."""
    h = editor(data)
    h.tree_to("tree", TR.group_id("map"))
    h.click("folder")
    h.set_field("ask-name", "city")
    h.press("enter")
    alley = next(d for d in h.presenter.model.maps if d.source.rel == "alley.json")
    h.tree_to("tree", TR.doc_id("map", alley))
    h.click("move")
    assert isinstance(h.presenter, EP.FolderPickPresenter)
    h.presenter.handle(EP.EV.Selected("picklist", "dir:city", 1))
    h.press("ctrl+s")
    assert (data / "maps" / "city" / "alley.json").is_file() and not (data / "maps" / "alley.json").exists()
    dogs = json.loads((data / "scenarios" / "dogs_in_the_alley.json").read_text(encoding="utf-8"))
    assert dogs["map"] == "city/alley.json"


def test_down_onto_a_fighter(data):
    """web-editor, "Down onto a fighter": the sheet form with its info line first, the sub-title, the ladder."""
    h = editor(data)
    h.tree_to("tree", TR.group_id("sheet"))
    h.presenter.handle(EP.EV.NodeToggled("tree", TR.group_id("sheet"), expanded=True))
    h.press("down")
    p = h.presenter
    assert p.model.mode == "sheet" and p.model.owner.label == "Pete Rammer"
    form = h.find("forms").shown_children[0]
    assert form.id == "form-sheet" and form.body[0].id == "info-sheet"
    assert p.sub_title == "sheet: Pete Rammer"
    h.advance(1)  # the rating's debounce: its worker queued, not run yet
    assert "Strength: fighting the ladder" in p.stats.plain


def test_no_margin_on_a_miss(data):
    """web-editor, "No margin on a miss": the haymaker's On a miss condition has no margin row, On success's holds 3."""
    h = editor(data)
    h.tree_to("tree", action_node(h, "haymaker"))
    a = h.presenter.model.action
    hit = next(i for i, s in enumerate(a["on_hit"]) if s["step"] == "condition")
    assert not h.find("row-on_miss-0-min_margin").shown
    assert h.find(f"row-on_hit-{hit}-min_margin").shown
    assert h.find(f"f-on_hit-{hit}-min_margin").value == "3"


def test_esc_leaves_the_text(data):
    """web-editor, "Esc leaves the text": Esc in the JSON to the tree, the text unchanged; `F` the form focused."""
    h = editor(data)
    h.press("n")
    assert h.presenter.focused == "json"
    text = h.find("json").text
    h.press("escape")
    assert h.presenter.focused == "tree" and h.find("json").text == text
    h.press("F")
    assert h.find("tabs").active_id == "formtab" and h.presenter.focused == "form"


def test_a_duplicate_id_refused(data):
    """web-editor, "A duplicate id refused": the save refused naming the duplicate, the file not written."""
    path = data / "common_actions" / "actions.json"
    raw = path.read_bytes()
    h = editor(data)
    h.tree_to("tree", action_node(h, "jab"))
    h.set_field("f-id", "haymaker")
    h.press("ctrl+s")
    text, severity = h.notifications[-1]
    assert severity == "error" and text.startswith("Not saved, fix first:") and "duplicate id 'haymaker'" in text
    assert path.read_bytes() == raw


def test_from_a_field_to_the_tree(data):
    """web-editor, "From a field to the tree": Esc to the form, `t` to the tree, the text unchanged."""
    h = editor(data)
    h.click("f-name")
    before = h.find("f-name").value
    h.press("escape")
    assert h.presenter.focused == "form"
    h.press("t")
    assert h.presenter.focused == "tree" and h.find("f-name").value == before
    assert isinstance(h.find("tree"), K.Tree)


FRESH = """
import json, shutil, sys
from pathlib import Path
import fights.web.host as H
import fights.present.editor as PE
from fights.present.editor import presenter as EP
from fights.present.editor.model import EditorModel
d = Path(sys.argv[1])
m = EditorModel(d / "common_actions", d / "common_creatures", d / "fighters", None, d / "maps",
                scenarios=d / "scenarios", objects=d / "objects", tilesets=d / "tiles", logs=d / "logs",
                tournaments=d / "tournaments", campaigns=d / "campaigns", worlds=d / "worlds")
s = H.Session(EP.EditorProgram(m), (200, 50))
s.view_message()
p = s.presenter
o = next(o for o in m.owners for a in o.actions if a.get("id") == "haymaker")
p.handle(EP.EV.NodeHighlighted("tree", f"action:{o.key}:haymaker"))
s.frame()
p.focused = "f-cost"
p.handle(EP.EV.Changed("f-cost", "4"))
s.handle({"type": "key", "key": "ctrl+s"})
saved = json.loads((d / "common_actions" / "actions.json").read_text(encoding="utf-8"))
print(next(a for a in saved["actions"] if a["id"] == "haymaker")["cost"])
print(sorted(n for n in sys.modules if n == "textual" or n.startswith("textual.")))
"""


def test_a_fresh_interpreter_edits_a_record(data):
    """web-editor, "A fresh interpreter edits a record": the haymaker's cost saved as 4, no textual module loaded."""
    out = subprocess.run(
        [sys.executable, "-c", FRESH, str(data)], capture_output=True, text=True, cwd=paths.ROOT, check=True, timeout=120
    )
    cost, mods = out.stdout.strip().splitlines()[-2:]
    assert cost == "4" and mods == "[]", out.stdout


def test_a_binding_scoped_to_the_trees_pane(data):
    """ui-presenters, "A binding scoped to the tree's pane": `m` on Pete Rammer marks him; in the JSON it is typed."""
    h = editor(data)
    h.tree_to("tree", TR.group_id("sheet"))
    pete = next(o for o in h.presenter.model.owners if o.scope == "sheet" and o.label == "Pete Rammer")
    h.tree_to("tree", TR.owner_id(pete))
    h.press("m")
    assert h.presenter.folders.marks == [pete]
    h.press("n")
    assert h.presenter.focused == "json"
    h.edit_code("json", 0, 0, "m")  # the client's edit for the typed character (the browser types into the text)
    h.press("m")  # the key, should a host send it on too: the text's, not the tree's
    assert h.presenter.folders.marks == [pete] and h.find("json").text.startswith("m")


def test_the_editor_in_the_harness(data):
    """ui-presenters, "The editor in the harness": the haymaker's cost set to 4, the common file unsaved, no app."""
    import sys

    h = editor(data)
    h.tree_to("tree", action_node(h, "haymaker"))
    h.set_field("f-cost", "4")
    m = h.presenter.model
    assert m.action["id"] == "haymaker" and m.action["cost"] == 4
    assert any(rel.endswith("actions.json") for rel in m.unsaved())
    app = sys.modules.get("textual.app")
    assert app is None or not getattr(app, "active_app", None) or app.active_app.get(None) is None
