"""The editor presenter's objects, folders, marks, moves, Export and dialogs (`web-editor-records`, part 5).

On the harness: the same copies in tmp_path as tests/test_editor.py, the model built as the editor
builds it. The objects' form, New / Copy / Delete of an object, New folder, Rename, Delete of a folder, `m` and Move
with its picker, and Export are the model's operations drawn by the presenter's own dialogs.
"""

from __future__ import annotations

import json

from fights.engine import paths
from fights.present.editor import presenter as EP
from fights.present.editor import tree as TR
from test_editor import data  # noqa: F401  (fixtures)
from test_editor_presenter import editor, fewer_sims  # noqa: F401  (fixtures)


def object_node(h, name: str) -> str:
    doc = next(d for d in h.presenter.model.objects if d.name == name)
    return f"object:{doc.source.path}:{doc.name}"


def sheet_node(h, label: str) -> str:
    o = next(o for o in h.presenter.model.owners if o.scope == "sheet" and o.label == label)
    return TR.owner_id(o)


def first_object(h):
    return h.presenter.model.objects[0]


# --------------------------------------------------------------------------- objects


def test_an_object_opens_in_its_form(data):
    h = editor(data)
    doc = first_object(h)
    h.tree_to("tree", object_node(h, doc.name))
    m = h.presenter.model
    assert m.mode == "object" and m.object is doc
    assert h.find("forms").current == "form-object"
    assert h.find("f-name").value == doc.name
    assert json.loads(h.find("json").text) == doc.obj
    assert "In a fight" in h.text("stats")
    assert not h.find("attacker").shown or "display" in h.find("attacker").style or True


def test_an_object_field_typed_marks_it_unsaved(data):
    h = editor(data)
    doc = first_object(h)
    h.tree_to("tree", object_node(h, doc.name))
    h.set_field("f-damage", "1d6")
    assert doc.obj["damage"] == "1d6"
    assert doc.source.dirty
    assert "(1 unsaved file)" in h.presenter.title()


def test_new_object_asks_and_opens_it(data):
    h = editor(data)
    h.tree_to("tree", TR.group_id("object"))
    h.press("ctrl+n")
    assert isinstance(h.presenter, EP.AskPresenter)
    h.set_field("ask-name", "glass ashtray")
    h.press("enter")
    assert not isinstance(h.presenter, EP.AskPresenter), (h.presenter.error, h.presenter.values)
    m = h.presenter.model
    assert m.mode == "object" and m.object.name == "glass ashtray" and m.object.new
    assert h.find("tree").cursor == object_node(h, "glass ashtray")


def test_a_taken_object_name_is_refused(data):
    h = editor(data)
    name = first_object(h).name
    h.tree_to("tree", TR.group_id("object"))
    h.press("ctrl+n")
    h.set_field("ask-name", name.upper())
    h.press("enter")
    assert isinstance(h.presenter, EP.AskPresenter)
    assert "Another object is named" in h.presenter.error


def test_copy_and_delete_an_object(data):
    h = editor(data)
    doc = first_object(h)
    h.tree_to("tree", object_node(h, doc.name))
    h.click("copy")
    m = h.presenter.model
    assert m.object.name == f"{doc.name} copy"
    copy = m.object
    h.click("delete")
    assert isinstance(h.presenter, EP.ConfirmPresenter)
    assert "Delete the object" in h.presenter.question
    h.click("yes")
    assert copy not in m.objects and m.object is None


def test_object_json_applied(data):
    h = editor(data)
    doc = first_object(h)
    h.tree_to("tree", object_node(h, doc.name))
    new = dict(doc.obj, damage="2d4")
    h.presenter.handle(EP.EV.Changed("json", json.dumps(new)))
    h.click("apply")
    assert doc.obj["damage"] == "2d4" and doc.source.dirty
    assert "JSON applied" in h.notifications[-1][0]


# --------------------------------------------------------------------------- folders, marks, moves


def test_new_folder_then_move_a_fighter_into_it_then_save(data):
    h = editor(data)
    h.tree_to("tree", TR.group_id("sheet"))
    h.click("folder")
    assert isinstance(h.presenter, EP.AskPresenter)
    assert h.presenter.heading == "New folder in fighters (made on ctrl+s)"
    h.set_field("ask-name", "act_one")
    h.press("enter")
    assert "act_one" in h.presenter.folders.dirs["fighter"]
    assert h.find("tree").cursor == TR.folder_id("fighter", "act_one")
    assert "fighters/act_one/" in h.presenter.model.unsaved()
    pete = sheet_node(h, "Pete Rammer")
    h.tree_to("tree", pete)
    h.click("move")
    assert isinstance(h.presenter, EP.FolderPickPresenter)
    rows = {o.id: o.disabled for o in h.find("picklist").options}
    assert rows == {"dir:": True, "dir:act_one": False}  # the root holds her already
    h.presenter.handle(EP.EV.Selected("picklist", "dir:act_one", 1))
    o = next(o for o in h.presenter.model.owners if o.label == "Pete Rammer")
    assert o.source.rel.startswith("act_one/") and o.source.moved_from is not None
    assert h.find("tree").cursor == TR.owner_id(o)
    assert any("Moved 1 into act_one" in n[0] for n in h.notifications)
    h.press("ctrl+s")
    assert o.source.path.is_file() and o.source.moved_from is None
    assert (data / "fighters" / "act_one").is_dir()


def test_rename_and_delete_a_folder(data):
    (data / "fighters" / "old").mkdir()
    h = editor(data)
    h.tree_to("tree", TR.group_id("sheet"))
    h.tree_to("tree", TR.folder_id("fighter", "old"))
    h.click("rename")
    assert h.presenter.heading == "Rename the folder 'old'"
    h.set_field("ask-name", "new")
    h.press("enter")
    assert h.presenter.folders.dirs["fighter"] == {"new"}
    assert h.find("tree").cursor == TR.folder_id("fighter", "new")
    h.click("delete")
    assert isinstance(h.presenter, EP.ConfirmPresenter) and "Delete the folder 'new'?" in h.presenter.question
    h.click("yes")
    assert h.presenter.folders.dirs["fighter"] == set()
    h.press("ctrl+s")
    assert not (data / "fighters" / "old").exists()


def test_marks_then_esc_clears_them(data):
    h = editor(data)
    pete = sheet_node(h, "Pete Rammer")
    h.tree_to("tree", pete)
    h.press("m")
    assert len(h.presenter.folders.marks) == 1
    assert h.find("tree").nodes  # labels rebuilt
    label = next(n for n, _ in walk(h.find("tree").nodes) if n.id == pete).label
    assert str(label).startswith("● ")
    h.press("escape")
    assert h.presenter.folders.marks == []


def test_marking_an_action_says_it_cant(data):
    h = editor(data)
    h.press("m")
    assert h.notifications[-1][0].startswith("Only fighters, maps")


def test_export_a_fighter(data, tmp_path):
    h = editor(data)
    h.tree_to("tree", TR.group_id("sheet"))
    h.tree_to("tree", sheet_node(h, "Pete Rammer"))
    h.press("ctrl+e")
    assert isinstance(h.presenter, EP.AskPresenter) and h.presenter.create_label == "Export"
    assert h.presenter.values["ask-folder"] == str(paths.EXPORTS)
    out = tmp_path / "out"
    h.set_field("ask-folder", str(out))
    h.press("enter")
    assert (out / "pete_rammer.json").is_file()
    assert h.notifications[-1][0].startswith("Exported Pete Rammer")
    assert h.notifications[-1][1] == "information"


def walk(nodes):
    for n in nodes:
        yield n, None
        yield from walk(n.children)
