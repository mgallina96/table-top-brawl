"""editor.py (complete-editor): New / Copy / Delete for every record kind, driven headless on copies in tmp_path.

The dispatch and the matchup keys, characters (fighters and creatures), common objects, and deleting maps and
scenarios. Nothing here writes the real data folders: every path the app saves to is under tmp_path (test_editor's
`data` fixture).
"""

from __future__ import annotations

import json

from textual.widgets import Input, Select, Static, Tree

from engine import balance as B
from engine import resolve as R
import editor as E
from test_editor import data, drive, fewer_sims, make_app, mirror, notes, owner  # noqa: F401  (fixtures)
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


def test_an_owner_without_actions_has_a_place_for_new(data):
    """A character with no own actions still shows a node New can add an action from."""

    async def test(app, pilot):
        wolf = owner(app, "creature", "Wolf")
        wolf.actions.clear()
        app.fill_owner(wolf)
        await settled(pilot)
        (leaf,) = wolf.nodes["owner"].children
        assert "no own actions" in str(leaf.label)
        await tree_to(app, pilot, leaf)
        await until(pilot, lambda: app.new_owner is wolf and app.target_kind() == "action")
        await press(pilot, "ctrl+n")
        assert app.action in wolf.actions and app.action["id"] == "new_action"

    drive(make_app(data), test)


# --------------------------------------------------------------------------- matchup keys


def test_matchup_keys_are_stable(data):
    async def test(app, pilot):
        wolf = owner(app, "creature", "Wolf")
        pete = owner(app, "sheet", "Pete Rammer")
        keys = [v for _, v in app.matchup_options(False)]
        assert f"sheet:{pete.source.path}" in keys and f"creature:{wolf.source.path}#wolf" in keys
        defender = app.main.query_one("#defender", Select)
        defender.value = wolf.key
        app.select_char(wolf)
        await settled(pilot)
        app.char_rows["creature"]["id"].query_one(Input).value = "grey_wolf"
        await until(pilot, lambda: wolf.creature["id"] == "grey_wolf")
        await settled(pilot)
        assert defender.value == f"creature:{wolf.source.path}#grey_wolf"  # still the same creature
        assert app.fighter_for(defender.value)["name"] == "Wolf"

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


def test_new_fighter_saved(data):
    target = data / "fighters" / "dock_worker.json"

    async def test(app, pilot):
        await tree_to(app, pilot, app.groups["sheet"])
        await until(pilot, lambda: app.target_kind() == "fighter")
        await press(pilot, "ctrl+n")
        assert isinstance(app.screen, E.NewFighterScreen)  # "New with the Fighters group highlighted"
        await ask(app, pilot, name="pete rammer")
        assert "Pete Rammer already has that name." in ask_error(app)  # "Taken name"
        await ask(app, pilot, name="Dock Worker", tier="fit", style="brawler")
        o = app.owner
        assert app.mode == "sheet" and o.label == "Dock Worker" and o.new and o.source.dirty
        assert not target.exists() and str(o.nodes["owner"].label) == "* Dock Worker"
        assert "fighter: Dock Worker" in [str(label) for label, _ in app.matchup_options(False)]
        assert not app.char_problems(o)[0]
        await press(pilot, "ctrl+s")
        assert not o.source.dirty and not o.new

    drive(make_app(data), test)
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


def test_a_new_fighter_not_saved_is_not_written(data):
    async def test(app, pilot):
        app.new_fighter()
        await settled(pilot)
        await ask(app, pilot, name="Dock Worker")
        await press(pilot, "ctrl+q")
        assert isinstance(app.screen, E.ConfirmScreen) and "dock_worker.json" in app.screen.question
        await click(pilot, "#yes")

    drive(make_app(data), test)
    assert not (data / "fighters" / "dock_worker.json").exists()


def test_copy_a_fighter(data):
    async def test(app, pilot):
        pete = owner(app, "sheet", "Pete Rammer")
        app.select_char(pete)
        await settled(pilot)
        await click(pilot, "#copy")
        cp = app.owner
        assert cp is not pete and cp.label == "Pete Rammer copy" and cp.source.path.name == "pete_rammer_copy.json"
        assert cp.source.data["stats"] == pete.source.data["stats"] and cp.actions == pete.actions
        assert cp.actions is not pete.actions and "current_status" not in cp.source.data
        app.select_char(pete)
        app.action_copy()
        await settled(pilot)
        assert app.owner.label == "Pete Rammer copy 2" and app.owner.source.path.name == "pete_rammer_copy_2.json"
        await press(pilot, "ctrl+s")

    drive(make_app(data), test)
    assert R.load(str(data / "fighters" / "pete_rammer_copy.json"))["name"] == "Pete Rammer copy"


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
    monkeypatch.setattr(R, "_COMMON_CREATURES", None)
    (made,) = R.spawn_creature("rat_king", tmp_path / "spawned")
    assert made["name"] == "Rat king"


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
        assert "fighter: Pete Rammer" not in [str(label) for label, _ in app.matchup_options(False)]
        assert pete_file.exists()  # until the save
        doc = next(s for s in app.scenarios if s.name == "Pete's Night")
        assert "fighters: sheet 'fighters/pete_rammer.json' not found" in app.scenario_problems(doc)[0]
        assert "pete_rammer.json" in app.unsaved()
        await press(pilot, "ctrl+s")
        assert not pete_file.exists() and not app.unsaved()

    drive(make_app(data), test)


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
