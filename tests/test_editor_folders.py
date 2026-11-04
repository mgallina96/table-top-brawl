"""editor.py (editor-folders): folders for fighters, maps, scenarios, tournaments and tilesets, marking and moving.

Driven headless on copies in tmp_path (test_editor's `data` fixture, every fixture sheet copied in): folder nodes in
the tree, New folder / Rename / Delete folder, New in a folder and Copy next to the original, marks and Move, and the
links the editor rewrites on save. Nothing here writes the real data folders.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
from textual.widgets import Tree

from fights import editor as E
from fights.engine import filenames as FN
from fights.engine import paths
from fights.ui.editor import folders as EF
from test_editor import data, drive, fewer_sims, make_app, notes, owner  # noqa: F401  (fixtures)
from test_editor_records import ask, ask_error, tree_to
from fight_harness import click, press, settled, until
import editor_harness as EH
from editor_harness import editor_app


@pytest.fixture
def fdata(data):
    """test_editor's copies, with every fixture sheet in fighters/."""
    for f in (paths.DATA / "fighters").glob("*.json"):
        shutil.copy(f, data / "fighters" / f.name)
    return data


def labels(node) -> list[str]:
    return [str(n.label) for n in node.children]


def folder_node(app, kind, rel):
    return app.folders.node(kind, rel)


def tree_bytes(root: Path) -> dict:
    return {f.relative_to(root).as_posix(): f.read_bytes() for f in sorted(root.rglob("*")) if f.is_file()}


def move_file(path: Path, folder: Path) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    new = folder / path.name
    path.replace(new)
    return new


async def pick_folder(app, pilot, rel: str) -> None:
    """The open FolderPickScreen picks `rel` ("" the kind's root; on the harness its presenter)."""
    pick = EH.FolderPickScreen if EH.is_harness(app) else EF.FolderPickScreen
    assert isinstance(app.screen, pick)
    app.screen.dismiss(pick.option_id(rel))
    await settled(pilot)


# --------------------------------------------------------------------------- the tree


def test_a_sheet_in_a_subfolder(data):
    """editor, "A sheet in a subfolder": a folder node holding her; her form edits and saves that file."""
    sheet = move_file(data / "fighters" / "pete_rammer.json", data / "fighters" / "act_one")

    async def test(app, pilot):
        pete = owner(app, "sheet", "Pete Rammer")
        node = folder_node(app, "fighter", "act_one")
        assert node.parent is app.groups["sheet"] and str(node.label) == "act_one (1)"
        assert pete.nodes["owner"].parent is node and str(pete.nodes["owner"].label) == "Pete Rammer"
        assert pete.source.rel == "act_one/pete_rammer.json"
        app.select_char(pete)
        await settled(pilot)
        pete.source.data["initiative"] = 9
        app.mark_dirty(pete)
        await press(pilot, "ctrl+s")

    drive(editor_app(data), test)
    assert json.loads(sheet.read_text(encoding="utf-8"))["initiative"] == 9
    assert not (data / "fighters" / "pete_rammer.json").exists()


def test_nested_folders(data):
    """editor, "Nested folders": "city (3)" holding "harbour (2)", then the third map; folders first."""
    move_file(data / "maps" / "bar.json", data / "maps" / "city" / "harbour")
    move_file(data / "maps" / "park.json", data / "maps" / "city" / "harbour")
    move_file(data / "maps" / "warehouse.json", data / "maps" / "city")
    (data / "maps" / "empty").mkdir()

    async def test(app, pilot):
        city = folder_node(app, "map", "city")
        assert labels(app.maps_node)[:2] == ["city (3)", "empty (0)"]  # folders first, by name; an empty one shown
        assert labels(city)[0] == "harbour (2)" and len(labels(city)) == 2
        assert sorted(labels(folder_node(app, "map", "city/harbour"))) == ["City Park", "The Bar"]
        assert app.ed.refs[city.children[1].data][1].name == "Warehouse"

    drive(editor_app(data), test)


def test_tilesets_in_a_subfolder(data):
    move_file(data / "tiles" / "light.json", data / "tiles" / "shipped")

    async def test(app, pilot):
        doc = next(d for d in app.tilesets if d.name == "light")
        assert doc.node.parent is folder_node(app, "tileset", "shipped") and doc.source.rel == "shipped/light.json"
        assert app.drawing_doc() is not None

    drive(editor_app(data), test)


# --------------------------------------------------------------------------- New and Copy in a folder


@pytest.mark.tui_editor
def test_new_in_a_folder(data):
    """editor, "New in a folder": the new map's file is in data/maps/harbour/."""
    (data / "maps" / "harbour").mkdir()
    made = []

    async def test(app, pilot):
        await tree_to(app, pilot, folder_node(app, "map", "harbour"))
        await until(pilot, lambda: app.target_kind() == "map")
        await press(pilot, "ctrl+n")
        assert isinstance(app.presenter, E.NewMapPresenter)  # New map, drawn from the presenter
        app.screen.query_one("#newmap-name").value = "Quay"
        await settled(pilot)
        await click(pilot, "#newmap-create")
        made.append(app.map.source.path)
        assert app.map.node.parent is folder_node(app, "map", "harbour")
        assert str(folder_node(app, "map", "harbour").label) == "harbour (1)"
        await press(pilot, "ctrl+s")

    drive(make_app(data), test)
    assert made[0].parent == data / "maps" / "harbour" and made[0].is_file() and FN.is_uuid_name(made[0])


def test_new_fighter_in_a_folder(data):
    (data / "fighters" / "act_one").mkdir()
    made = []

    async def test(app, pilot):
        await tree_to(app, pilot, folder_node(app, "fighter", "act_one"))
        await until(pilot, lambda: app.target_kind() == "fighter")
        await press(pilot, "ctrl+n")
        await ask(app, pilot, name="Dock Worker")
        made.append(app.owner.source.path)
        assert app.owner.nodes["owner"].parent is folder_node(app, "fighter", "act_one")
        await press(pilot, "ctrl+s")

    drive(editor_app(data), test)
    assert made[0].parent == data / "fighters" / "act_one" and made[0].is_file()


@pytest.mark.tui_editor
def test_copy_next_to_the_original(data):
    """editor, "Copy next to the original": the copy's file is in data/scenarios/act_one/."""
    move_file(data / "scenarios" / "death_match.json", data / "scenarios" / "act_one")
    made = []

    async def test(app, pilot):
        app.scenario_form.select_scenario(next(s for s in app.scenarios if s.name == "Death Match"))
        await settled(pilot)
        await click(pilot, "#copy")
        made.append(app.scenario.source.path)
        assert app.scenario.name == "Death Match copy"
        await press(pilot, "ctrl+s")

    drive(make_app(data), test)
    assert made[0].parent == data / "scenarios" / "act_one" and made[0].is_file()


# --------------------------------------------------------------------------- folder operations


def test_a_new_folder(data):
    """editor, "A new folder": created on save, shown "act_one (0)"."""

    async def test(app, pilot):
        await tree_to(app, pilot, app.scenarios_node)
        await until(pilot, lambda: app.target_kind() == "scenario")
        await click(pilot, "#folder")
        await ask(app, pilot, name="act_one")
        node = folder_node(app, "scenario", "act_one")
        assert node is not None and str(node.label) == "act_one (0)" and node.parent is app.scenarios_node
        assert not (data / "scenarios" / "act_one").exists()  # on save only
        assert app.unsaved()
        await press(pilot, "ctrl+s")
        assert (data / "scenarios" / "act_one").is_dir()
        assert not app.unsaved()
        await tree_to(app, pilot, node)
        await click(pilot, "#folder")
        await ask(app, pilot, name="extras")
        assert folder_node(app, "scenario", "act_one/extras").parent is folder_node(app, "scenario", "act_one")

    drive(editor_app(data), test)


def test_bad_folder_names(data):
    """editor, "A bad name": refused, saying why; no folder made."""
    (data / "maps" / "city").mkdir()
    (data / "maps" / "notes.txt").write_text("x", encoding="utf-8")

    async def test(app, pilot):
        await tree_to(app, pilot, app.maps_node)
        await until(pilot, lambda: app.target_kind() == "map")
        await click(pilot, "#folder")
        for name, why in (
            ("../up", "separator"),
            ("", "needs a name"),
            (".hidden", "dot"),
            ("a\\b", "separator"),
            ("City", "already"),
            ("notes.txt", "already"),
        ):
            await ask(app, pilot, name=name)
            assert isinstance(app.screen, EH.AskScreen) and why in ask_error(app), name
        await click(pilot, "#ask-cancel")
        assert set(app.folders.dirs["map"]) == {"city"}

    drive(editor_app(data), test)
    assert sorted(p.name for p in (data / "maps").iterdir() if p.is_dir()) == ["city"]


@pytest.mark.tui_editor
def test_renaming_a_folder_follows_the_links(data):
    """editor, "Renaming a folder": the map in data/maps/harbour/, the scenario's map names it, it still loads."""
    move_file(data / "maps" / "alley.json", data / "maps" / "harbor")
    dogs_file = data / "scenarios" / "dogs_in_the_alley.json"
    raw = json.loads(dogs_file.read_text(encoding="utf-8"))
    raw["map"] = "harbor/alley.json"
    dogs_file.write_text(json.dumps(raw, indent=2), encoding="utf-8")

    async def test(app, pilot):
        dogs = next(s for s in app.scenarios if s.name == "Dogs in the Alley")
        assert app.scenario_form.scenario_problems(dogs)[0] == []
        await tree_to(app, pilot, folder_node(app, "map", "harbor"))
        await click(pilot, "#rename")
        await ask(app, pilot, name="harbour")
        assert folder_node(app, "map", "harbor") is None
        alley = next(m for m in app.maps if m.name == "Night Alley")
        assert alley.node.parent is folder_node(app, "map", "harbour")
        assert app.scenario_form.scenario_map(dogs) is alley  # before the save, the link still finds it
        assert app.scenario_form.scenario_problems(dogs)[0] == []
        await press(pilot, "ctrl+s")
        assert dogs.data["map"] == "harbour/alley.json" and not dogs.source.dirty
        assert app.scenario_form.scenario_problems(dogs)[0] == []

    drive(make_app(data), test)
    assert (data / "maps" / "harbour" / "alley.json").is_file() and not (data / "maps" / "harbor").exists()
    assert json.loads(dogs_file.read_text(encoding="utf-8"))["map"] == "harbour/alley.json"


def test_deleting_a_folder_keeps_its_records(fdata):
    """editor, "Deleting a folder keeps its records": sheets and subfolder up into the parent, the folder gone."""
    data = fdata
    act = data / "fighters" / "act_one"
    move_file(data / "fighters" / "aida_grassi.json", act)
    move_file(data / "fighters" / "zoie_ross.json", act)
    move_file(data / "fighters" / "luz_avalos.json", act / "extras")

    async def test(app, pilot):
        await tree_to(app, pilot, folder_node(app, "fighter", "act_one"))
        await until(pilot, lambda: app.target_kind() == "fighter")
        await click(pilot, "#delete")
        assert isinstance(app.screen, EH.ConfirmScreen) and "3 records" in app.screen.question
        await click(pilot, "#yes")
        assert folder_node(app, "fighter", "act_one") is None
        assert folder_node(app, "fighter", "extras").parent is app.groups["sheet"]
        assert owner(app, "sheet", "Aida Grassi").nodes["owner"].parent is app.groups["sheet"]
        assert act.is_dir()  # on save only
        await press(pilot, "ctrl+s")

    drive(editor_app(data), test)
    assert (data / "fighters" / "aida_grassi.json").is_file() and (data / "fighters" / "zoie_ross.json").is_file()
    assert (data / "fighters" / "extras" / "luz_avalos.json").is_file() and not act.exists()
    cup = json.loads((data / "tournaments" / "back_alley_cup.json").read_text(encoding="utf-8"))
    assert cup["participants"][0]["sheet"] == "fighters/aida_grassi.json"


@pytest.mark.tui_editor
def test_deleting_a_folder_merges_and_refuses_a_clash(data):
    (data / "maps" / "city" / "old").mkdir(parents=True)
    (data / "maps" / "old").mkdir()
    move_file(data / "maps" / "bar.json", data / "maps" / "city")
    shutil.copy(data / "maps" / "park.json", data / "maps" / "city" / "park.json")

    async def test(app, pilot):
        seen = notes(app)
        await tree_to(app, pilot, folder_node(app, "map", "city"))
        await click(pilot, "#delete")
        assert not isinstance(app.screen, EH.ConfirmScreen)
        assert any("park.json" in n for n in seen)  # refused, naming it
        doc = next(m for m in app.maps if m.source.rel == "city/park.json")
        await tree_to(app, pilot, doc.node)
        await until(pilot, lambda: app.map is doc)
        await click(pilot, "#delete")
        await click(pilot, "#yes")
        await tree_to(app, pilot, folder_node(app, "map", "city"))
        await click(pilot, "#delete")
        await click(pilot, "#yes")
        assert set(app.folders.dirs["map"]) == {"old"}  # city/old merged into old
        await press(pilot, "ctrl+s")

    drive(make_app(data), test)
    assert (data / "maps" / "bar.json").is_file() and not (data / "maps" / "city").exists()
    assert (data / "maps" / "old").is_dir()


def test_a_folder_holding_unknown_files_stays(data):
    move_file(data / "maps" / "bar.json", data / "maps" / "city")
    (data / "maps" / "city" / "notes.txt").write_text("x", encoding="utf-8")

    async def test(app, pilot):
        seen = notes(app)
        await tree_to(app, pilot, folder_node(app, "map", "city"))
        await click(pilot, "#delete")
        await click(pilot, "#yes")
        await press(pilot, "ctrl+s")
        assert any("city" in n and "kept" in n for n in seen)
        assert folder_node(app, "map", "city") is not None

    drive(editor_app(data), test)
    assert (data / "maps" / "bar.json").is_file() and (data / "maps" / "city" / "notes.txt").is_file()


# --------------------------------------------------------------------------- marks and moves


def test_marks_stay_one_kind(fdata):
    """editor, "Marks stay one kind"; Escape clears every mark."""

    async def test(app, pilot):
        aida = owner(app, "sheet", "Aida Grassi")
        await tree_to(app, pilot, aida.nodes["owner"])
        await press(pilot, "m")
        assert app.folders.marks == [aida] and str(aida.nodes["owner"].label) == "● Aida Grassi"
        alley = next(m for m in app.maps if m.name == "Night Alley")
        await tree_to(app, pilot, alley.node)
        await press(pilot, "m")
        assert app.folders.marks == [alley] and str(aida.nodes["owner"].label) == "Aida Grassi"
        assert str(alley.node.label).startswith("● ")
        await press(pilot, "m")
        assert app.folders.marks == []
        await press(pilot, "m")
        await press(pilot, "escape")
        assert app.folders.marks == [] and not str(alley.node.label).startswith("● ")

    drive(editor_app(fdata), test)


@pytest.mark.tui_editor
def test_moving_several_sheets(fdata):
    """editor, "Moving several sheets at once": files in act_one, every scenario and tournament names them there."""
    data = fdata
    (data / "fighters" / "act_one").mkdir()
    dogs_file = data / "scenarios" / "dogs_in_the_alley.json"
    raw = json.loads(dogs_file.read_text(encoding="utf-8"))
    raw["fighters"].append({"sheet": "fighters/aida_grassi.json", "at": [8, 6], "side": "dogs"})
    dogs_file.write_text(json.dumps(raw, indent=2), encoding="utf-8")
    death = (data / "scenarios" / "death_match.json").read_bytes()

    async def test(app, pilot):
        for name in ("Aida Grassi", "Zoie Ross", "Pete Rammer"):
            await tree_to(app, pilot, owner(app, "sheet", name).nodes["owner"])
            await press(pilot, "m")
        assert len(app.folders.marks) == 3
        await click(pilot, "#move")
        await pick_folder(app, pilot, "act_one")
        assert app.folders.marks == []
        assert str(folder_node(app, "fighter", "act_one").label) == "act_one (3)"
        aida = owner(app, "sheet", "Aida Grassi")
        assert aida.nodes["owner"].parent is folder_node(app, "fighter", "act_one")
        dogs = next(s for s in app.scenarios if s.name == "Dogs in the Alley")
        assert app.scenario_form.scenario_problems(dogs)[0] == []
        cup = next(t for t in app.tournaments if t.name == "Back Alley Cup")
        assert app.tournament_form.tournament_problems(cup)[0] == []
        await press(pilot, "ctrl+s")
        assert not app.unsaved()

    drive(make_app(data), test)
    act = data / "fighters" / "act_one"
    for stem in ("aida_grassi", "zoie_ross", "pete_rammer"):
        assert (act / f"{stem}.json").is_file() and not (data / "fighters" / f"{stem}.json").exists()
    dogs = json.loads(dogs_file.read_text(encoding="utf-8"))
    assert dogs["fighters"][-1]["sheet"] == "fighters/act_one/aida_grassi.json"
    cup = json.loads((data / "tournaments" / "back_alley_cup.json").read_text(encoding="utf-8"))
    assert [p.get("sheet") for p in cup["participants"]] == [
        "fighters/act_one/aida_grassi.json",
        "fighters/act_one/zoie_ross.json",
        None,
        "fighters/act_one/pete_rammer.json",
    ]
    crew = json.loads((data / "tournaments" / "crew_cup.json").read_text(encoding="utf-8"))
    assert crew["teams"][0]["members"][0]["sheet"] == "fighters/act_one/aida_grassi.json"
    assert crew["teams"][2]["members"][1]["sheet"] == "fighters/luz_avalos.json"  # not moved: untouched
    assert (data / "scenarios" / "death_match.json").read_bytes() == death  # names none of them: not written


@pytest.mark.tui_editor
def test_moving_a_map_a_scenario_uses(data):
    """editor, "Moving a map a scenario uses": the scenario names it in "city", its lint is clean."""
    FN.migrate(data)  # uuid names, as the editor makes them
    (data / "maps" / "city").mkdir()

    async def test(app, pilot):
        alley = next(m for m in app.maps if m.name == "Night Alley")
        name = alley.source.path.name
        await tree_to(app, pilot, alley.node)
        await click(pilot, "#move")
        await pick_folder(app, pilot, "city")
        await press(pilot, "ctrl+s")
        dogs = next(s for s in app.scenarios if s.name == "Dogs in the Alley")
        assert dogs.data["map"] == f"city/{name}"
        assert app.scenario_form.scenario_problems(dogs)[0] == []
        assert (data / "maps" / "city" / name).is_file() and not (data / "maps" / name).exists()

    drive(make_app(data), test)


@pytest.mark.tui_editor
def test_moving_with_nothing_marked(data):
    """editor, "Nothing marked": the highlighted tournament moves into "finals"."""
    (data / "tournaments" / "finals").mkdir()

    async def test(app, pilot):
        cup = next(t for t in app.tournaments if t.name == "Back Alley Cup")
        await tree_to(app, pilot, cup.node)
        await until(pilot, lambda: app.tournament is cup)
        await click(pilot, "#move")
        rows = app.screen.rows
        assert [str(label) for label, _, _ in rows] == ["(root)", "finals"] and not rows[0][2]  # here: dimmed
        await pick_folder(app, pilot, "finals")
        assert cup.node.parent is folder_node(app, "tournament", "finals")
        await press(pilot, "ctrl+s")

    drive(make_app(data), test)
    assert (data / "tournaments" / "finals" / "back_alley_cup.json").is_file()
    assert not (data / "tournaments" / "back_alley_cup.json").exists()


def test_a_name_clash_refuses_the_move(data):
    (data / "maps" / "city").mkdir()
    shutil.copy(data / "maps" / "bar.json", data / "maps" / "city" / "bar.json")

    async def test(app, pilot):
        seen = notes(app)
        bar = next(m for m in app.maps if m.source.rel == "bar.json")
        await tree_to(app, pilot, bar.node)
        await click(pilot, "#move")
        await pick_folder(app, pilot, "city")
        assert any("bar.json" in n for n in seen) and bar.source.rel == "bar.json" and not app.unsaved()

    drive(editor_app(data), test)


def test_unsaved_moves_change_nothing(fdata):
    """editor, "Unsaved": a map moved and folders made, then quit without saving: every file as it was."""
    data = fdata
    before = tree_bytes(data)

    async def test(app, pilot):
        await tree_to(app, pilot, app.maps_node)
        await click(pilot, "#folder")
        await ask(app, pilot, name="city")
        alley = next(m for m in app.maps if m.name == "Night Alley")
        await tree_to(app, pilot, alley.node)
        await click(pilot, "#move")
        await pick_folder(app, pilot, "city")
        assert alley.source.rel == "city/alley.json"
        await press(pilot, "ctrl+q")
        assert isinstance(app.screen, EH.ConfirmScreen) and "city/alley.json" in app.screen.question
        await click(pilot, "#yes")

    drive(editor_app(data), test)
    assert tree_bytes(data) == before and not (data / "maps" / "city").exists()


def test_a_move_keeps_the_file_as_it_is(data):
    """A moved file that isn't edited keeps its bytes (its layout, its newline)."""
    park = data / "maps" / "park.json"
    park.write_bytes(park.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
    raw = park.read_bytes()
    (data / "maps" / "city").mkdir()

    async def test(app, pilot):
        doc = next(m for m in app.maps if m.name == "City Park")
        await tree_to(app, pilot, doc.node)
        await click(pilot, "#move")
        await pick_folder(app, pilot, "city")
        await press(pilot, "ctrl+s")

    drive(editor_app(data), test)
    assert (data / "maps" / "city" / "park.json").read_bytes() == raw and not park.exists()
