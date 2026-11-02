"""editor.py (complete-editor): New / Copy / Delete for every record kind, driven headless on copies in tmp_path.

The dispatch and the matchup keys, characters (fighters and creatures), common objects, and deleting maps and
scenarios. Nothing here writes the real data folders: every path the app saves to is under tmp_path (test_editor's
`data` fixture).
"""

from __future__ import annotations

import json

import pytest
from textual.widgets import Input, Select, Static, Tree

from fights.engine import balance as B
from fights.engine import filenames as FN
from fights.engine import resolve as R
from fights import editor as E
from test_editor import data, drive, fewer_sims, fresh_sheet, make_app, mirror, notes, owner  # noqa: F401  (fixtures)
from tui import click, press, settled, until


async def tree_to(app, pilot, node):
    """The tree focused and its cursor on `node` (its parents expanded, laid out first): what the user does with
    the arrows."""
    tree = app.main.query_one(Tree)
    parent = node.parent
    while parent is not None:
        parent.expand()
        parent = parent.parent
    tree.focus()
    await settled(pilot)
    tree.move_cursor(node)
    return tree


def problems_text(app) -> str:
    return str(app.main.query_one("#problems", Static).render())


# --------------------------------------------------------------------------- the dispatch


@pytest.mark.tui_editor
def test_new_copy_delete_follow_the_highlight(data):
    """target_kind(): the node last highlighted (a group too), else the open form."""

    async def test(app, pilot):
        assert app.target_kind() == "action"  # the start-up cursor is on an action
        wolf = owner(app, "creature", "Wolf")
        for node, kind in ((app.groups["sheet"], "fighter"), (app.groups["creature"], "creature"),
                           (app.creature_files[wolf.source.path], "creature"), (app.maps_node, "map"),
                           (app.scenarios_node, "scenario"), (wolf.nodes["owner"], "creature"),
                           (next(iter(wolf.nodes["owner"].children)), "action")):
            await tree_to(app, pilot, node)
            await until(pilot, lambda: app.target_kind() == kind, what=f"{kind} for {node.label}")
        app.select_char(owner(app, "sheet", "Pete Rammer"))
        await settled(pilot)
        assert app.target_kind() == "fighter"

    drive(make_app(data), test)


@pytest.mark.tui_editor
def test_an_owner_without_actions_has_a_place_for_new(data):
    """A character with no own actions still shows a node New can add an action from."""

    async def test(app, pilot):
        wolf = owner(app, "creature", "Wolf")
        wolf.actions.clear()
        app.tree_pane.fill_owner(wolf)
        await settled(pilot)
        (leaf,) = wolf.nodes["owner"].children
        assert "no own actions" in str(leaf.label)
        await tree_to(app, pilot, leaf)
        await until(pilot, lambda: app.new_owner is wolf and app.target_kind() == "action")
        await press(pilot, "ctrl+n")
        assert app.action in wolf.actions and app.action["id"] == "new_action"

    drive(make_app(data), test)


# --------------------------------------------------------------------------- matchup keys


@pytest.mark.tui_editor
def test_matchup_keys_are_stable(data):
    async def test(app, pilot):
        wolf = owner(app, "creature", "Wolf")
        pete = owner(app, "sheet", "Pete Rammer")
        keys = [v for _, v in app.records.matchup_options(attacker=False)]
        assert f"sheet:{pete.source.path}" in keys and f"creature:{wolf.source.path}#wolf" in keys
        defender = app.main.query_one("#defender", Select)
        defender.value = wolf.key
        app.select_char(wolf)
        await settled(pilot)
        app.char_rows["creature"]["id"].query_one(Input).value = "grey_wolf"
        await until(pilot, lambda: wolf.creature["id"] == "grey_wolf")
        await settled(pilot)
        assert defender.value == f"creature:{wolf.source.path}#grey_wolf"  # still the same creature
        assert app.records.fighter_for(defender.value)["name"] == "Wolf"

    drive(make_app(data), test)


# --------------------------------------------------------------------------- characters


async def ask(app, pilot, **values):
    """Fill the open AskScreen's fields (Inputs and Selects by key) and press Create."""
    for key, v in values.items():
        app.screen.query_one(f"#ask-{key}").value = v
    await settled(pilot)
    app.screen.query_one("#ask-create").press()
    await settled(pilot)


def ask_error(app) -> str:
    return str(app.screen.query_one("#ask-error", Static).render())


@pytest.mark.tui_editor
def test_new_fighter_saved(data):
    """editor, "New fighter saved": a data/fighters/<uuid4>.json."""
    made = []

    async def test(app, pilot):
        await tree_to(app, pilot, app.groups["sheet"])
        await until(pilot, lambda: app.target_kind() == "fighter")
        await press(pilot, "ctrl+n")
        assert isinstance(app.screen, E.NewFighterScreen)  # "New with the Fighters group highlighted"
        await ask(app, pilot, name="pete rammer")
        assert "Pete Rammer already has that name." in ask_error(app)  # "Taken name"
        await ask(app, pilot, name="Dock Worker", tier="fit", style="brawler")
        o = app.owner
        made.append(o.source.path)
        assert app.mode == "sheet" and o.label == "Dock Worker" and o.new and o.source.dirty
        assert o.source.path.parent == data / "fighters" and FN.is_uuid_name(o.source.path)
        assert not o.source.path.exists() and str(o.nodes["owner"].label) == "* Dock Worker"
        assert "fighter: Dock Worker" in [str(label) for label, _ in app.records.matchup_options(attacker=False)]
        assert not app.records.char_problems(o)[0]
        await press(pilot, "ctrl+s")
        assert not o.source.dirty and not o.new

    drive(make_app(data), test)
    target = made[0]
    assert not (data / "fighters" / "dock_worker.json").exists()
    sheet = R.load(str(target))
    assert sheet["name"] == "Dock Worker" and sum(sheet["stats"].values()) == 33 and sheet["actions"] == []
    raw = json.loads(target.read_text(encoding="utf-8"))
    assert B.lint_sheet(raw)[0] == [] and raw["starting_status"]["max_hp"] == 18 + 2 * raw["stats"]["END"]
    assert raw["initiative"] == (2 * raw["stats"]["AGI"] + raw["stats"]["WIT"]) // 3


def test_new_fighter_without_the_skill(monkeypatch):
    """No builder: the same sheet, made here."""
    with_skill = E.new_sheet_data("Dock Worker", "trained", "grappler")
    monkeypatch.setattr(B, "builder", lambda: None)
    without = E.new_sheet_data("Dock Worker", "trained", "grappler")
    assert without["stats"] == with_skill["stats"] and sum(without["stats"].values()) == 36
    assert without["starting_status"] == with_skill["starting_status"]
    assert B.lint_sheet(without)[0] == []


@pytest.mark.tui_editor
def test_a_new_fighter_not_saved_is_not_written(data):
    async def test(app, pilot):
        app.records.new_fighter()
        await settled(pilot)
        await ask(app, pilot, name="Dock Worker")
        await press(pilot, "ctrl+q")
        assert isinstance(app.screen, E.ConfirmScreen) and app.owner.source.path.name in app.screen.question
        await click(pilot, "#yes")

    drive(make_app(data), test)
    assert [f.name for f in (data / "fighters").glob("*.json")] == ["pete_rammer.json"]


@pytest.mark.tui_editor
def test_copy_a_fighter(data):
    async def test(app, pilot):
        pete = owner(app, "sheet", "Pete Rammer")
        app.select_char(pete)
        await settled(pilot)
        await click(pilot, "#copy")
        cp = app.owner
        assert cp is not pete and cp.label == "Pete Rammer copy" and FN.is_uuid_name(cp.source.path)
        made.append(cp.source.path)
        assert cp.source.data["stats"] == pete.source.data["stats"] and cp.actions == pete.actions
        assert cp.actions is not pete.actions and "current_status" not in cp.source.data
        app.select_char(pete)
        app.action_copy()
        await settled(pilot)
        assert app.owner.label == "Pete Rammer copy 2" and FN.is_uuid_name(app.owner.source.path)
        assert app.owner.source.path != made[0]
        await press(pilot, "ctrl+s")

    made = []
    drive(make_app(data), test)
    assert R.load(str(made[0]))["name"] == "Pete Rammer copy"
    assert not list((data / "fighters").glob("pete_rammer_copy*.json"))


@pytest.mark.tui_editor
def test_new_creature_in_a_new_file(data, monkeypatch, tmp_path):
    async def test(app, pilot):
        await tree_to(app, pilot, app.groups["creature"])
        await until(pilot, lambda: app.target_kind() == "creature")
        await press(pilot, "ctrl+n")
        assert isinstance(app.screen, E.NewCreatureScreen)
        await ask(app, pilot, id="wolf", name="Rat king")
        assert "Another creature has the id 'wolf'." in ask_error(app)  # "Taken id"
        await ask(app, pilot, id="Rat King")
        assert "snake_case" in ask_error(app)
        await ask(app, pilot, id="rat_king", new_file="vermin.json", creature_type="beast")
        o = app.owner
        assert app.mode == "creature" and o.creature["id"] == "rat_king" and o.source.dirty
        assert not (data / "common_creatures" / "vermin.json").exists()
        await press(pilot, "ctrl+s")

    drive(make_app(data), test)
    saved = json.loads((data / "common_creatures" / "vermin.json").read_text(encoding="utf-8"))
    tpl = {"id": "rat_king", "name": "Rat king", "creature_type": "beast", "stats": {s: 5 for s in R.STATS},
           "actions": []}
    assert saved == {"creatures": [tpl]} and R.check_creature(tpl) is None
    monkeypatch.setattr(R, "COMMON_CREATURES_PATH", data / "common_creatures")
    R.reload_library()
    (made,) = R.spawn_creature("rat_king", tmp_path / "spawned")
    assert made["name"] == "Rat king 1"


@pytest.mark.tui_editor
def test_duplicate_a_creature(data):
    """Copy on a creature copies the creature (not one of its actions), next to it in its file."""
    path = data / "common_creatures" / "creatures.json"

    async def test(app, pilot):
        wolf = owner(app, "creature", "Wolf")
        n_actions = sum(len(o.actions) for o in app.owners)
        app.select_char(wolf)
        await settled(pilot)
        await click(pilot, "#copy")
        cp = app.owner
        assert cp.creature["id"] == "wolf_copy" and app.mode == "creature"
        assert sum(len(o.actions) for o in app.owners) == n_actions + len(wolf.actions)  # its own copies only
        assert app.owners.index(cp) == app.owners.index(wolf) + 1
        await press(pilot, "ctrl+s")

    drive(make_app(data), test)
    tpls = json.loads(path.read_text(encoding="utf-8"))["creatures"]
    assert [t["id"] for t in tpls][:3] == ["wolf", "wolf_copy", "wolf_alpha"]
    assert tpls[1]["stats"] == tpls[0]["stats"] and tpls[1]["actions"] == tpls[0]["actions"]


@pytest.mark.tui_editor
def test_a_sheet_deleted_on_save(data):
    pete_file = data / "fighters" / "pete_rammer.json"
    (data / "scenarios" / "pete.json").write_text(json.dumps({
        "name": "Pete's Night", "map": "arena.json",
        "fighters": [{"sheet": "fighters/pete_rammer.json", "at": [2, 2]}, {"creature": "wolf", "at": [6, 6]}],
        "slots": [{"label": "You", "at": [4, 4]}]}), encoding="utf-8")

    async def test(app, pilot):
        pete = owner(app, "sheet", "Pete Rammer")
        app.select_char(pete)
        await settled(pilot)
        await click(pilot, "#delete")
        assert isinstance(app.screen, E.ConfirmScreen) and "Pete's Night names this sheet" in app.screen.question
        assert "Nothing is deleted until ctrl+s" in app.screen.question
        await click(pilot, "#yes")
        assert pete not in app.owners and pete.deleted and app.owner is None
        assert "fighter: Pete Rammer" not in [str(label) for label, _ in app.records.matchup_options(attacker=False)]
        assert pete_file.exists()  # until the save
        doc = next(s for s in app.scenarios if s.name == "Pete's Night")
        assert "fighters: sheet 'fighters/pete_rammer.json' not found" in app.scenario_form.scenario_problems(doc)[0]
        assert "pete_rammer.json" in app.unsaved()
        await press(pilot, "ctrl+s")
        assert not pete_file.exists() and not app.unsaved()

    drive(make_app(data), test)


@pytest.mark.tui_editor
def test_cancelled_delete(data):
    path = data / "common_creatures" / "creatures.json"
    before = path.read_bytes()

    async def test(app, pilot):
        wolf = owner(app, "creature", "Wolf")
        app.select_char(wolf)
        await settled(pilot)
        app.action_delete()
        await settled(pilot)
        assert "Delete the creature 'wolf'" in app.screen.question
        await click(pilot, "#no")
        assert wolf in app.owners and wolf.nodes["owner"].tree is not None and not wolf.source.dirty
        await press(pilot, "ctrl+s")

    drive(make_app(data), test)
    assert path.read_bytes() == before


@pytest.mark.tui_editor
def test_the_last_creature_of_a_file(data):
    path = data / "common_creatures" / "machines.json"

    async def test(app, pilot):
        for cid in ("android", "swarm_bot"):
            o = next(x for x in app.owners if x.scope == "creature" and x.creature["id"] == cid)
            app.select_char(o)
            await settled(pilot)
            app.action_delete()
            await settled(pilot)
            await click(pilot, "#yes")
        assert not any(o.source.path == path for o in app.owners)
        assert "machines.json" in app.unsaved()
        await press(pilot, "ctrl+s")

    drive(make_app(data), test)
    assert json.loads(path.read_text(encoding="utf-8"))["creatures"] == []


@pytest.mark.tui_editor
def test_deleting_keeps_the_matchup_selection(data):
    """Delete keeps the other selection, and a deleted selection falls back to every stat 5."""
    import shutil

    shutil.copy(R.paths.FIGHTERS / "aida_grassi.json", data / "fighters" / "aida_grassi.json")

    async def test(app, pilot):
        aida, pete = owner(app, "sheet", "Aida Grassi"), owner(app, "sheet", "Pete Rammer")
        assert app.owners.index(aida) < app.owners.index(pete)
        defender = app.main.query_one("#defender", Select)
        defender.value = pete.key
        app.select_char(aida)
        await settled(pilot)
        app.action_delete()
        await settled(pilot)
        await click(pilot, "#yes")
        assert defender.value == pete.key
        app.select_char(pete)
        await settled(pilot)
        app.action_delete()
        await settled(pilot)
        await click(pilot, "#yes")
        assert defender.value == "base:5"

    drive(make_app(data), test)


# --------------------------------------------------------------------------- objects


def objects_file(d) -> "Path":
    return d / "objects" / "objects.json"


def objdoc(app, name):
    return next(d for d in app.objects if d.name == name)


async def open_object(app, pilot, name):
    doc = objdoc(app, name)
    app.object_form.select_object(doc)
    await settled(pilot)
    return doc


def obj_row(app, path):
    return app.char_rows["object"][path]


@pytest.mark.tui_editor
def test_objects_in_the_tree(data):
    async def test(app, pilot):
        group = app.groups["object"]
        assert [str(n.label) for n in group.children][:3] == ["small stone", "big stone", "brick"]
        assert str(app.main.query_one(Tree).root.children[3].label) == "Objects"  # after Fighters
        await tree_to(app, pilot, objdoc(app, "iron pipe").node)
        await until(pilot, lambda: app.mode == "object" and app.object.name == "iron pipe")
        assert app.main.query_one("#forms").current == "form-object"
        assert obj_row(app, "damage").query_one(Input).value == "1d8"
        assert "no problems" in problems_text(app)
        assert "Dogs in the Alley" in str(app.stats_box().render())  # who names it

    drive(make_app(data), test)


@pytest.mark.tui_editor
def test_a_new_throwable(data, monkeypatch):
    monkeypatch.setattr(R, "COMMON_OBJECTS_PATH", data / "objects")
    R.reload_library()

    async def test(app, pilot):
        await tree_to(app, pilot, app.groups["object"])
        await until(pilot, lambda: app.target_kind() == "object")
        await press(pilot, "ctrl+n")
        assert isinstance(app.screen, E.NewObjectScreen)
        await ask(app, pilot, name="Brick")
        assert "Another object is named 'Brick'." in ask_error(app)
        await ask(app, pilot, name="glass ashtray")
        doc = app.object
        assert app.mode == "object" and doc.new and doc.obj == {"name": "glass ashtray", "tags": []}
        obj_row(app, "tags").query_one(Input).value = "light, throwable, breakable"
        obj_row(app, "damage").query_one(Input).value = "1d4"
        await until(pilot, lambda: doc.obj.get("damage") == "1d4" and len(doc.obj["tags"]) == 3)
        # the in-memory object is offered at once: the holding field and the placer's picker
        holding = app.char_rows["sheet"]["starting_status.holding"]
        assert ("glass ashtray", "glass ashtray") in E.holding_options(holding.templates())
        await press(pilot, "ctrl+s")
        assert not doc.source.dirty

    drive(make_app(data), test)
    saved = json.loads(objects_file(data).read_text(encoding="utf-8"))["objects"]
    assert saved[-1] == {"name": "glass ashtray", "tags": ["light", "throwable", "breakable"], "damage": "1d4"}
    assert (data / "refs" / "common_objects" / "objects.json").read_bytes() == objects_file(data).read_bytes()
    assert any(o["name"] == "glass ashtray" for o in R.common_objects())


@pytest.mark.tui_editor
def test_a_torch_inflicts_burning(data, monkeypatch):
    monkeypatch.setattr(R, "COMMON_OBJECTS_PATH", data / "objects")
    R.reload_library()

    async def test(app, pilot):
        await tree_to(app, pilot, app.groups["object"])
        await until(pilot, lambda: app.target_kind() == "object")
        await press(pilot, "ctrl+n")
        await ask(app, pilot, name="lantern")
        doc = app.object
        obj_row(app, "tags").query_one(Input).value = "light, swingable"
        obj_row(app, "damage").query_one(Input).value = "1d4"
        row = obj_row(app, "inflicts")
        assert row.f.kind == "conds" and "burning" in row.f.choices and "wet" in row.f.choices
        row.write([{"cond": "burning", "min_margin": 2}])
        await settled(pilot)
        app.field_changed(row)
        await until(pilot, lambda: doc.obj.get("inflicts") == [{"cond": "burning", "min_margin": 2}])
        await press(pilot, "ctrl+s")
        assert not doc.source.dirty

    drive(make_app(data), test)
    saved = json.loads(objects_file(data).read_text(encoding="utf-8"))["objects"]
    assert saved[-1]["inflicts"] == [{"cond": "burning", "min_margin": 2}] and saved[-1]["name"] == "lantern"


async def new_object(app, pilot, name, tags):
    """A new object called `name` with these tags (comma separated), open in the form."""
    await tree_to(app, pilot, app.groups["object"])
    await until(pilot, lambda: app.target_kind() == "object")
    await press(pilot, "ctrl+n")
    await ask(app, pilot, name=name)
    doc = app.object
    obj_row(app, "tags").query_one(Input).value = tags
    await until(pilot, lambda: doc.obj.get("tags") == [t.strip() for t in tags.split(",")])
    return doc


@pytest.mark.tui_editor
def test_a_first_aid_kit(data, monkeypatch):
    """editor, "A first-aid kit": uses and the use rows write `uses` and `use`, only what was touched."""
    monkeypatch.setattr(R, "COMMON_OBJECTS_PATH", data / "objects")
    R.reload_library()

    async def test(app, pilot):
        doc = await new_object(app, pilot, "first-aid kit", "consumable")
        obj_row(app, "uses").query_one(Input).value = "3"
        obj_row(app, "use.heal").query_one(Input).value = "1d6"
        remove = obj_row(app, "use.remove")
        assert remove.f.kind == "multi"
        remove.write(["bleeding"])
        await settled(pilot)
        app.field_changed(remove)
        await until(pilot, lambda: doc.obj.get("use") == {"heal": "1d6", "remove": ["bleeding"]})
        await until(pilot, lambda: doc.obj.get("uses") == 3)
        assert "no problems" in problems_text(app)
        await press(pilot, "ctrl+s")
        assert not doc.source.dirty

    drive(make_app(data), test)
    saved = json.loads(objects_file(data).read_text(encoding="utf-8"))["objects"]
    assert saved[-1] == {
        "name": "first-aid kit",
        "tags": ["consumable"],
        "uses": 3,
        "use": {"heal": "1d6", "remove": ["bleeding"]},
    }


@pytest.mark.tui_editor
def test_a_downside_with_a_check(data, monkeypatch):
    """editor, "A downside with a check": a gives row with a stat and a dc writes {cond, check}."""
    monkeypatch.setattr(R, "COMMON_OBJECTS_PATH", data / "objects")
    R.reload_library()

    async def test(app, pilot):
        doc = await new_object(app, pilot, "rotgut", "consumable")  # moonshine is a fixture object
        obj_row(app, "use.stamina").query_one(Input).value = "6"
        gives = obj_row(app, "use.gives")
        assert gives.f.kind == "gives"
        gives.write([{"cond": "poisoned", "check": {"stat": "END", "dc": 9}}])
        await settled(pilot)
        app.field_changed(gives)
        want = {"stamina": 6, "gives": [{"cond": "poisoned", "check": {"stat": "END", "dc": 9}}]}
        await until(pilot, lambda: doc.obj.get("use") == want)
        hurt = obj_row(app, "use.hurt")
        hurt.write({"hp": 2, "check": {"stat": "END", "dc": 7}})
        await settled(pilot)
        assert hurt.read() == {"hp": 2, "check": {"stat": "END", "dc": 7}}
        hurt.write(None)
        await settled(pilot)
        assert hurt.read() is None
        await press(pilot, "ctrl+s")
        assert not doc.source.dirty

    drive(make_app(data), test)
    saved = json.loads(objects_file(data).read_text(encoding="utf-8"))["objects"]
    assert saved[-1]["use"] == {"stamina": 6, "gives": [{"cond": "poisoned", "check": {"stat": "END", "dc": 9}}]}


@pytest.mark.tui_editor
def test_a_use_without_the_tag(data, monkeypatch):
    """editor, "A use without the tag": the lint says so and ctrl+s refuses."""
    monkeypatch.setattr(R, "COMMON_OBJECTS_PATH", data / "objects")
    R.reload_library()
    before = objects_file(data).read_bytes()

    async def test(app, pilot):
        seen = notes(app)
        doc = await new_object(app, pilot, "pills", "light")
        obj_row(app, "use.stamina").query_one(Input).value = "2"
        await until(pilot, lambda: doc.obj.get("use") == {"stamina": 2})
        await until(pilot, lambda: "a use needs the tag consumable" in problems_text(app))
        await press(pilot, "ctrl+s")
        assert doc.source.dirty and any("a use needs the tag consumable" in m for m in seen)
        obj_row(app, "use.stamina").query_one(Input).value = ""
        await until(pilot, lambda: "use" not in doc.obj)  # all rows empty: no use left behind

    drive(make_app(data), test)
    assert objects_file(data).read_bytes() == before


@pytest.mark.tui_editor
def test_objects_round_trip(data):
    """Every object opened in turn without edits: nothing unsaved; saved anyway, the file is byte for byte."""
    before = objects_file(data).read_bytes()

    async def test(app, pilot):
        for d in app.objects:
            app.object_form.select_object(d)
            await settled(pilot)
        assert not app.unsaved()
        for d in app.objects:
            d.source.dirty = True
        await press(pilot, "ctrl+s")

    drive(make_app(data), test)
    assert objects_file(data).read_bytes() == before


@pytest.mark.tui_editor
def test_renaming_an_object_a_scenario_uses(data):
    async def test(app, pilot):
        doc = await open_object(app, pilot, "iron pipe")
        obj_row(app, "name").query_one(Input).value = "lead pipe"
        await until(pilot, lambda: doc.obj["name"] == "lead pipe")
        await until(pilot, lambda: "renamed: Dogs in the Alley still names 'iron pipe'" in problems_text(app))
        dogs = next(s for s in app.scenarios if s.name == "Dogs in the Alley")
        assert "objects: unknown object 'iron pipe'" in app.scenario_form.scenario_problems(dogs)[0]
        assert str(doc.node.label) == "* lead pipe"

    drive(make_app(data), test)


@pytest.mark.tui_editor
def test_a_taken_object_name_refused(data):
    before = objects_file(data).read_bytes()

    async def test(app, pilot):
        seen = notes(app)
        doc = await open_object(app, pilot, "iron pipe")
        obj_row(app, "name").query_one(Input).value = "Brick"
        await until(pilot, lambda: "two objects are named 'Brick'" in problems_text(app))
        await press(pilot, "ctrl+s")
        assert any("two objects are named 'Brick'" in m for m in seen) and doc.source.dirty

    drive(make_app(data), test)
    assert objects_file(data).read_bytes() == before


@pytest.mark.tui_editor
def test_duplicate_and_delete_objects(data):
    extra = data / "objects" / "extra.json"
    extra.write_text(json.dumps({"objects": [{"name": "rubber duck", "tags": ["light", "throwable"]}]}),
                     encoding="utf-8")

    async def test(app, pilot):
        group = app.groups["object"]
        assert [str(n.label) for n in group.children] == ["extra.json", "objects.json"]  # by file when several
        brick = await open_object(app, pilot, "brick")
        await click(pilot, "#copy")
        cp = app.object
        assert cp.name == "brick copy" and cp.obj["tags"] == brick.obj["tags"] and cp.obj["damage"] == "1d6"
        assert cp.obj is not brick.obj and cp.new and cp.source is brick.source
        lst = brick.source.data["objects"]
        assert lst[lst.index(brick.obj) + 1] is cp.obj
        duck = await open_object(app, pilot, "rubber duck")
        await click(pilot, "#delete")
        assert isinstance(app.screen, E.ConfirmScreen) and "rubber duck" in app.screen.question
        await click(pilot, "#yes")
        assert duck not in app.objects and app.mode != "object"
        assert extra.exists() and "extra.json" in app.unsaved()
        await press(pilot, "ctrl+s")

    drive(make_app(data), test)
    assert json.loads(extra.read_text(encoding="utf-8")) == {"objects": []}  # the file stays, emptied
    names = [o["name"] for o in json.loads(objects_file(data).read_text(encoding="utf-8"))["objects"]]
    assert names[names.index("brick") + 1] == "brick copy"


# --------------------------------------------------------------------------- deleting maps and scenarios


@pytest.mark.tui_editor
def test_a_map_a_scenario_uses(data):
    alley = data / "maps" / "alley.json"
    fight = data / "logs" / "2026-10-19_2300"
    fight.mkdir()
    (fight / "fight.settings").write_text(json.dumps({"map": str(alley.resolve()), "sheets": []}), encoding="utf-8")
    other = data / "logs" / "2026-10-18_2100"
    other.mkdir()
    (other / "fight.settings").write_text(json.dumps({"map": None}), encoding="utf-8")
    settings = (fight / "fight.settings").read_bytes()

    async def test(app, pilot):
        doc = next(m for m in app.maps if m.name == "Night Alley")
        app.map_form.select_map(doc)
        await settled(pilot)
        await click(pilot, "#delete")
        q = app.screen.question
        assert "Dogs in the Alley names it" in q and "2026-10-19_2300" in q and "2026-10-18_2100" not in q
        await click(pilot, "#yes")
        assert doc not in app.maps and app.mode != "map" and alley.exists()
        dogs = next(s for s in app.scenarios if s.name == "Dogs in the Alley")
        assert "map 'alley.json' not found" in app.scenario_form.scenario_problems(dogs)[0]
        app.scenario_form.select_scenario(dogs)
        await settled(pilot)
        labels = [str(label) for label, _ in app.main.query_one("#scn-map", Select)._options]
        assert "Arena" in labels and "Night Alley" not in labels and "alley.json (not one of the editor's maps)" in labels
        await press(pilot, "ctrl+s")
        assert not alley.exists()

    drive(make_app(data), test)
    assert (fight / "fight.settings").read_bytes() == settings  # saved fights are never written


@pytest.mark.tui_editor
def test_deleting_a_scenario(data):
    death = data / "scenarios" / "death_match.json"

    async def test(app, pilot):
        doc = next(s for s in app.scenarios if s.name == "Death Match")
        app.scenario_form.select_scenario(doc)
        await settled(pilot)
        app.action_delete()
        await settled(pilot)
        assert "Delete the scenario 'Death Match'" in app.screen.question
        await click(pilot, "#yes")
        assert doc not in app.scenarios and str(doc.source.rel) in app.unsaved()
        assert "Death Match" not in [str(n.label) for n in app.scenarios_node.children]
        await press(pilot, "ctrl+s")

    drive(make_app(data), test)
    assert not death.exists()


@pytest.mark.tui_editor
def test_quitting_without_saving_keeps_deleted_files(data):
    async def test(app, pilot):
        app.map_form.select_map(next(m for m in app.maps if m.name == "Arena"))
        await settled(pilot)
        app.action_delete()
        await settled(pilot)
        await click(pilot, "#yes")
        app.scenario_form.select_scenario(next(s for s in app.scenarios if s.name == "Death Match"))
        await settled(pilot)
        app.action_delete()
        await settled(pilot)
        await click(pilot, "#yes")
        await press(pilot, "ctrl+q")
        assert "arena.json" in app.screen.question and "death_match.json" in app.screen.question
        await click(pilot, "#yes")

    drive(make_app(data), test)
    assert (data / "maps" / "arena.json").exists() and (data / "scenarios" / "death_match.json").exists()


@pytest.mark.tui_editor
def test_export_a_fighter(data, monkeypatch):
    """editor, "Export a fighter" (default folder, the sheet's JSON) and "Taken export name" (`_2`)."""
    monkeypatch.setattr(E.paths, "EXPORTS", data / "exports")
    out = data / "exports"

    async def test(app, pilot):
        seen = notes(app)
        pete = owner(app, "sheet", "Pete Rammer")
        app.select_char(pete)
        await settled(pilot)
        await press(pilot, "ctrl+e")
        await until(pilot, lambda: isinstance(app.screen, E.AskScreen))
        assert app.screen.query_one("#ask-folder", Input).value == str(out)
        app.screen.query_one("#ask-create").press()
        await until(pilot, lambda: (out / "pete_rammer.json").exists())
        assert any(str(out / "pete_rammer.json") in m for m in seen)
        pete.source.data["initiative"] += 1  # an unsaved edit goes with the export
        await click(pilot, "#export")
        await until(pilot, lambda: isinstance(app.screen, E.AskScreen))
        app.screen.query_one("#ask-create").press()
        await until(pilot, lambda: (out / "pete_rammer_2.json").exists())

    drive(make_app(data), test)
    sheet = data / "fighters" / "pete_rammer.json"
    assert json.loads((out / "pete_rammer.json").read_text(encoding="utf-8")) == json.loads(
        sheet.read_text(encoding="utf-8"))
    assert (out / "pete_rammer.json").read_bytes() == sheet.read_bytes()  # its own layout and newline
    second = json.loads((out / "pete_rammer_2.json").read_text(encoding="utf-8"))
    assert second["initiative"] == json.loads(sheet.read_text(encoding="utf-8"))["initiative"] + 1


@pytest.mark.tui_editor
def test_export_to_another_folder_and_cancel(data, tmp_path):
    out = tmp_path / "elsewhere" / "deep"

    async def test(app, pilot):
        app.map_form.select_map(next(d for d in app.maps if d.name == "The Bar"))
        await settled(pilot)
        await press(pilot, "ctrl+e")
        await until(pilot, lambda: isinstance(app.screen, E.AskScreen))
        await press(pilot, "escape")  # cancelled: nothing written
        await until(pilot, lambda: not isinstance(app.screen, E.AskScreen))
        await press(pilot, "ctrl+e")
        await until(pilot, lambda: isinstance(app.screen, E.AskScreen))
        app.screen.query_one("#ask-folder", Input).value = str(out)
        app.screen.query_one("#ask-create").press()
        await until(pilot, lambda: (out / "the_bar.json").exists())

    drive(make_app(data), test)
    assert [f.name for f in out.iterdir()] == ["the_bar.json"]
    assert (out / "the_bar.json").read_bytes() == (data / "maps" / "bar.json").read_bytes()


@pytest.mark.tui_editor
def test_a_creature_does_not_export(data, monkeypatch):
    """editor, "A creature does not export"."""
    monkeypatch.setattr(E.paths, "EXPORTS", data / "exports")

    async def test(app, pilot):
        seen = notes(app)
        app.select_char(owner(app, "creature", "Wolf"))
        await settled(pilot)
        await press(pilot, "ctrl+e")
        await settled(pilot)
        assert not isinstance(app.screen, E.AskScreen)
        assert any("Only fighters, maps, scenarios, tournaments, campaigns, worlds and tilesets export" in m for m in seen)

    drive(make_app(data), test)
    assert not (data / "exports").exists()


# --------------------------------------------------------------------------- the pack and weight (character-inventory)


@pytest.mark.tui_editor
def test_packing_a_sheet(data):
    """editor, "Packing a sheet": the pack row writes the common records into the starting status, nothing else."""
    path = fresh_sheet(data)
    before = json.loads(path.read_text(encoding="utf-8"))

    async def test(app, pilot):
        o = owner(app, "sheet", "Pete Rammer")
        app.select_char(o)
        await settled(pilot)
        row = app.char_rows["sheet"]["starting_status.pack"]
        assert row.f.kind == "pack"
        row.query_one(Input).value = "bandage, pocket knife"
        await until(pilot, lambda: len(o.record()["starting_status"].get("pack") or []) == 2)
        row.query_one(Input).focus()
        await until(pilot, lambda: "Now: load 2 of 20" in str(app.main.query_one("#help", Static).render()))
        await press(pilot, "ctrl+s")
        await until(pilot, lambda: not o.source.dirty)

    drive(make_app(data), test)
    after = json.loads(path.read_text(encoding="utf-8"))
    common = {o["name"]: o for o in R.common_objects()}
    assert after["starting_status"]["pack"] == [common["bandage"], common["pocket knife"]]
    del after["starting_status"]["pack"]
    assert after == before


@pytest.mark.tui_editor
def test_a_weight_of_its_own(data):
    """editor, "A weight of its own": the weight row writes `weight`; emptied, it is gone and the hint is derived."""

    async def test(app, pilot):
        doc = await open_object(app, pilot, "iron pipe")
        row = obj_row(app, "weight")
        assert row.query_one(Input).placeholder == "5"
        row.query_one(Input).value = "4"
        await until(pilot, lambda: doc.obj.get("weight") == 4)
        await press(pilot, "ctrl+s")
        assert not doc.source.dirty
        assert next(o for o in json.loads(objects_file(data).read_text(encoding="utf-8"))["objects"] if o["name"] == "iron pipe")["weight"] == 4
        row.query_one(Input).value = ""
        await until(pilot, lambda: "weight" not in doc.obj)
        assert row.query_one(Input).placeholder == "5"
        await press(pilot, "ctrl+s")
        assert not doc.source.dirty

    drive(make_app(data), test)
    pipe = next(o for o in json.loads(objects_file(data).read_text(encoding="utf-8"))["objects"] if o["name"] == "iron pipe")
    assert "weight" not in pipe


@pytest.mark.tui_editor
def test_too_much_to_carry(data):
    """editor, "Too much to carry": a pack past 2 x STR + 2 is a lint error and ctrl+s refuses."""
    path = fresh_sheet(data)
    before = path.read_bytes()

    async def test(app, pilot):
        o = owner(app, "sheet", "Pete Rammer")
        app.select_char(o)
        await settled(pilot)
        app.char_rows["sheet"]["stats.STR"].query_one(Input).value = "2"
        await until(pilot, lambda: o.record()["stats"]["STR"] == 2)
        app.char_rows["sheet"]["starting_status.pack"].query_one(Input).value = "greatsword"  # weight 8
        await until(pilot, lambda: "starting pack: load 8 of 6" in problems_text(app))
        await press(pilot, "ctrl+s")
        assert o.source.dirty

    drive(make_app(data), test)
    assert path.read_bytes() == before


@pytest.mark.tui_editor
def test_a_personal_pack_object_round_trips(data):
    """A pack with a personal object: opened and saved without edits, the sheet is the same."""
    path = fresh_sheet(data)
    d = json.loads(path.read_text(encoding="utf-8"))
    d["starting_status"]["pack"] = [{"name": "lucky coin", "tags": ["light"]}]
    path.write_text(json.dumps(d, indent=2, ensure_ascii=False), encoding="utf-8")
    before = path.read_bytes()

    async def test(app, pilot):
        o = owner(app, "sheet", "Pete Rammer")
        app.select_char(o)
        await settled(pilot)
        row = app.char_rows["sheet"]["starting_status.pack"]
        assert row.query_one(Input).value == "lucky coin" and row.read() == [{"name": "lucky coin", "tags": ["light"]}]
        assert not app.unsaved()
        o.source.dirty = True
        await press(pilot, "ctrl+s")

    drive(make_app(data), test)
    assert path.read_bytes() == before


# --------------------------------------------------------------------------- equipment (worn-equipment)


@pytest.mark.tui_editor
def test_a_new_vest(data, monkeypatch):
    """editor, "A new vest": the Wear rows write `wear`, only what was touched; an empty slot removes it."""
    monkeypatch.setattr(R, "COMMON_OBJECTS_PATH", data / "objects")
    R.reload_library()

    async def test(app, pilot):
        doc = await new_object(app, pilot, "riot vest", "equipment")
        slot = obj_row(app, "wear.slot")
        assert slot.f.kind == "enum" and slot.f.choices == R.SLOTS
        slot.write("body")
        await settled(pilot)
        app.field_changed(slot)
        await until(pilot, lambda: doc.obj.get("wear") == {"slot": "body"})
        soak = obj_row(app, "wear.soak")
        next(i for i in soak.query(Input) if i.name == "blunt").value = "2"
        await until(pilot, lambda: doc.obj["wear"].get("soak") == {"blunt": 2})
        stats = obj_row(app, "wear.stats")
        next(i for i in stats.query(Input) if i.name == "AGI").value = "-1"
        await until(pilot, lambda: doc.obj["wear"].get("stats") == {"AGI": -1})
        assert "no problems" in problems_text(app)
        await press(pilot, "ctrl+s")
        assert not doc.source.dirty

    drive(make_app(data), test)
    saved = json.loads(objects_file(data).read_text(encoding="utf-8"))["objects"]
    assert saved[-1] == {
        "name": "riot vest",
        "tags": ["equipment"],
        "wear": {"slot": "body", "soak": {"blunt": 2}, "stats": {"AGI": -1}},
    }


@pytest.mark.tui_editor
def test_no_slot_no_wear(data, monkeypatch):
    """Emptying the slot removes the whole `wear` (and the lint says the tag needs one)."""
    monkeypatch.setattr(R, "COMMON_OBJECTS_PATH", data / "objects")
    R.reload_library()

    async def test(app, pilot):
        doc = await open_object(app, pilot, "gas mask")
        assert obj_row(app, "wear.immune").read() == ["blinded", "poisoned"]  # in the form's order
        slot = obj_row(app, "wear.slot")
        slot.write(None)
        await settled(pilot)
        app.field_changed(slot)
        await until(pilot, lambda: "wear" not in doc.obj)
        assert obj_row(app, "wear.immune").read() is None
        assert "the tag equipment needs a wear" in problems_text(app)

    drive(make_app(data), test)


@pytest.mark.tui_editor
def test_two_hats_on_a_sheet(data):
    """editor, "Two hats on a sheet": a helmet and a gas mask in the starting `worn` is a lint error; ctrl+s refuses."""
    from test_editor import fresh_sheet  # noqa: PLC0415

    path = fresh_sheet(data)
    before = path.read_bytes()

    async def test(app, pilot):
        o = owner(app, "sheet", "Pete Rammer")
        app.select_char(o)
        await settled(pilot)
        row = app.char_rows["sheet"]["starting_status.worn"]
        assert row.f.kind == "pack"
        row.query_one(Input).value = "motorcycle helmet, gas mask"
        await until(pilot, lambda: len(o.record()["starting_status"].get("worn") or []) == 2)
        await until(pilot, lambda: "two pieces for the head" in problems_text(app))
        await press(pilot, "ctrl+s")
        assert o.source.dirty

    drive(make_app(data), test)
    assert path.read_bytes() == before


@pytest.mark.tui_editor
def test_the_common_gear_round_trips(data):
    """The fixtures' equipment opened in the object form and saved without edits: the file is the same."""
    before = objects_file(data).read_bytes()

    async def test(app, pilot):
        for name in ("leather jacket", "motorcycle helmet", "gas mask"):
            doc = await open_object(app, pilot, name)
            assert not doc.source.dirty, name
        assert not app.unsaved()

    drive(make_app(data), test)
    assert objects_file(data).read_bytes() == before
