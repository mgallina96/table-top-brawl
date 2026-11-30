"""editor.py: the editor on copies of the data in tmp_path, the record half on the presenter harness.

The actions', sheets', creatures' and the JSON's tests drive the editor presenter on `tests/present.py`'s harness
(`editor_app()`, tests/editor_harness.py: no app, no marker); the map side's (maps, scenarios, the painter, the
placer) drive the Textual EditorApp headless with App.run_test() (`make_app()`, `tui_editor`). `drive()` takes either.
Nothing here writes to the real common folders or sheets: every path the app saves to is under tmp_path.
"""

from __future__ import annotations

import asyncio
import json
import os
import shutil
from pathlib import Path

import pytest
from textual.widgets import Checkbox, Input, Select, Static

from fights.engine import balance as B
from fights.engine import filenames as FN
from fights import editor as E
from fights.present.editor import presenter as EPR
from fights.present.editor import records as PRR
from fights.ui.editor import maps as EM
from fights.ui.editor import records as ER
from fights.ui.editor import steps as ES
from fights.ui import mapview as MV
from fights.engine import rating as RT
from fights.engine import paths
from fights.engine import resolve as R
from fights.engine.steps import query as Q
from conftest import sample
from tui import node_id, tree_label, tree_labels, tree_to
from tui import start as tui_start
from fight_harness import click, press, settled, until
import editor_harness as EH
from editor_harness import editor_app

ROOT = paths.ROOT
COMPUTE_RATING = EPR.EditorPresenter.compute_rating


@pytest.fixture(autouse=True)
def fewer_sims(monkeypatch):
    monkeypatch.setattr(B, "SIMS", 300)
    monkeypatch.setattr(B, "PEER_SIMS", 60)
    monkeypatch.setattr(RT, "DUELS", 6)
    monkeypatch.setattr(PRR, "RATING_JOBS", 1)  # no process pools in every editor test (test_strength_panel has one)
    # No strength rating unless a test asks for it (the `rating` fixture): its duels run in a thread and stream progress
    # messages, so under load a settled() wait in a test that only opens a character could time out.
    monkeypatch.setattr(EPR.EditorPresenter, "compute_rating", lambda self: None)


@pytest.fixture
def rating(monkeypatch, fewer_sims):
    """The editor rates the open character, as in the app (the tests that check the strength panel)."""
    monkeypatch.setattr(EPR.EditorPresenter, "compute_rating", COMPUTE_RATING)


@pytest.fixture
def data(tmp_path):
    """Copies of the real common actions, creatures, objects, maps, scenarios, tournaments, campaigns and tilesets, one real sheet, empty
    mirror folders (refs/common_actions and its sibling refs/common_objects, as the skill's references/) and an
    empty logs folder."""
    shutil.copytree(paths.DATA / "common" / "actions", tmp_path / "common_actions")
    shutil.copytree(paths.DATA / "common" / "creatures", tmp_path / "common_creatures")
    shutil.copytree(paths.DATA / "common" / "objects", tmp_path / "objects")
    (tmp_path / "fighters").mkdir()
    shutil.copy(paths.DATA / "fighters" / "pete_rammer.json", tmp_path / "fighters" / "pete_rammer.json")
    (tmp_path / "refs" / "common_actions").mkdir(parents=True)
    (tmp_path / "refs" / "common_objects").mkdir()
    shutil.copytree(paths.DATA / "maps", tmp_path / "maps")
    shutil.copytree(paths.DATA / "scenarios", tmp_path / "scenarios")
    shutil.copytree(paths.DATA / "tiles", tmp_path / "tiles")
    shutil.copytree(paths.DATA / "tournaments", tmp_path / "tournaments")
    shutil.copytree(paths.DATA / "campaigns", tmp_path / "campaigns")
    shutil.copytree(paths.DATA / "worlds", tmp_path / "worlds")
    (tmp_path / "logs").mkdir()
    return tmp_path


def mirror(d: Path) -> Path:
    return d / "refs" / "common_actions"


def make_app(d: Path, tiles: str | None = None) -> E.EditorApp:
    """The editor on the copies in `d`; `tiles`: the painter's tileset (None: by the theme, dark in tests)."""
    app = E.EditorApp(
        d / "common_actions",
        d / "common_creatures",
        d / "fighters",
        mirror(d),
        d / "maps",
        tiles=tiles,
        scenarios=d / "scenarios",
        objects=d / "objects",
        tilesets=d / "tiles",
        logs=d / "logs",
        tournaments=d / "tournaments",
        campaigns=d / "campaigns",
        worlds=d / "worlds",
    )
    done = app.ed.on_worker_done

    def shown(event):  # which edit (`gen`) the figures on screen are for: stats() waits for the latest
        done(event)
        if isinstance(event.result, tuple) and event.result[0] == app.gen:
            app.stats_gen = app.gen

    app.stats_gen, app.ed.on_worker_done = None, shown
    return app


def drive(app: E.EditorApp, test, size=(200, 60)):
    """Run `await test(app, pilot)`: on the harness for editor_app()'s editor, else in Textual (make_app()'s)."""
    if EH.is_harness(app):
        return EH.drive(app, test, size)

    async def go():
        async with app.run_test(size=size) as pilot:
            await tui_start(app, pilot)  # the start-up cursor move (deferred until the tree is laid out) has landed
            await test(app, pilot)

    asyncio.run(go())
    return app


def find(app, aid, scope="common"):
    return next((o, a) for o in app.owners if o.scope == scope for a in o.actions if a.get("id") == aid)


async def pick(app, pilot, aid, scope="common"):
    o, a = find(app, aid, scope)
    app.select(o, a)
    await settled(pilot)
    return a


async def stats(app, pilot):
    """The figures for the action as it is now: the debounced worker's result for the latest edit (`app.gen`)."""
    await settled(pilot)  # the edit's handlers have run and armed the debounce
    await until(pilot, lambda: app.stats_gen == app.gen, timeout=60, what="the stats for the latest edit")
    await settled(pilot)
    return app.last_stats


def common_file(d: Path) -> Path:
    return d / "common_actions" / "actions.json"


# --------------------------------------------------------------------------- field specs


def test_form_covers_every_field():
    paths = {f.path for f in E.FIELDS}
    # `light` (lighting-config) has no row: the form keeps it as written (the design leaves the form out)
    assert B.ACTION_FIELDS - {"requires", "area", "light", *ES.S.STEP_LISTS} <= paths
    assert {f"area.{k}" for k in ES.S.Area.model_fields} <= paths
    assert {f"roll.{k}" for k in B.ROLL_FIELDS} <= paths
    assert {f"requires.{k}" for k in B.REQUIRES_FIELDS} <= paths
    assert all(f.help for f in E.FIELDS)


def test_every_step_field_has_a_row_and_help():
    """The step lists' blocks: one row per params field of every step type (nested objects by dotted path)."""
    for kind, model in ES.S.STEP_MODELS.items():
        fields = ES.step_fields(kind)
        tiers = set(ES.ST.STEPS[kind].lists) & {"on_hit", "on_crit"}
        assert [f.path for f in fields] == [p for p in ES.model_paths(model) if tiers or p != "min_margin"], kind
        assert all(f.help for f in fields), kind
        assert {k for k in B.STEP_FIELDS[kind]} == {p.split(".")[0] for p in ES.model_paths(model)}, kind


def test_set_path_prunes():
    a = {"id": "x"}
    E.set_path(a, "requires.min_stat", {"TEC": 5})
    assert a["requires"] == {"min_stat": {"TEC": 5}}
    E.set_path(a, "requires.min_stat", None)
    assert "requires" not in a
    E.set_path(a, "roll.to_hit", 2)
    assert a["roll"] == {"to_hit": 2}
    E.set_path(a, "roll.to_hit", None)
    assert a["roll"] == {}  # only `requires` is pruned when emptied: the roll toggle owns the rest
    assert E.get_path({"roll": {"attack": "STR"}}, "roll.defense") is None


# --------------------------------------------------------------------------- loading


# every action with --full: about 80 s on 16 local workers, 5x that
@pytest.mark.timeout(420)
def test_browsing_every_action_changes_nothing(data, full):
    """Loading an action into the form writes nothing back: every shape in the shipped data reads back as is.
    Without --full, a sample: per owner, the first action of each category, and the first and the last."""

    async def test(app, pilot):
        for o in app.owners:
            for a in sample(o.actions, lambda a: a.get("category"), full):
                before = json.dumps(a)
                app.select(o, a)
                await settled(pilot)
                assert json.dumps(a) == before, f"{o.label}.{a['id']}"
        assert not any(o.source.dirty for o in app.owners)

    drive(editor_app(data), test)


def test_source_round_trip(tmp_path):
    """Indent, newline style and the final newline survive a save."""
    raw = json.dumps({"_doc": "notes", "actions": [{"id": "a", "name": "a"}]}, indent=4).replace("\n", "\r\n")
    f = tmp_path / "x.json"
    f.write_bytes(raw.encode())
    src = E.Source.read("common", f)
    assert (src.indent, src.newline, src.trailing) == (4, "\r\n", False)
    assert src.text() == raw


# --------------------------------------------------------------------------- editing


def test_edit_fields_and_save(data):
    # the working tree's newlines depend on git autocrlf (LF on CI): force CRLF so the save has something to keep
    raw = common_file(data).read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
    common_file(data).write_bytes(raw)
    before = json.loads(common_file(data).read_text(encoding="utf-8"))

    async def test(app, pilot):
        a = await pick(app, pilot, "cross")
        app.rows["cost"].query_one(Input).value = "3"
        await settled(pilot)
        assert a["cost"] == 3 and app.owner.source.dirty
        damage = app.step_lists["on_hit"].blocks[0]
        damage.rows["dice"].query_one(Input).value = "1d8"
        next(i for i in app.rows["requires.min_stat"].query(Input) if i.name == "TEC").value = "5"
        next(x for x in app.rows["range"].query(E.Tick) if x.name == "clinch").value = True
        app.step_lists["on_hit"].add("unclinch")
        await settled(pilot)
        assert Q.damage_dice(a) == "1d8" and Q.set_range(a) == "striking"
        assert [s["step"] for s in a["on_hit"]] == ["damage", "unclinch"]  # added where the engine plays it
        assert a["requires"]["min_stat"] == {"TEC": 5} and a["range"] == ["striking", "clinch"]
        app.rows["roll"].query_one(Checkbox).value = False  # unticked: no roll at all, not an empty one
        await settled(pilot)
        assert "roll" not in a
        app.rows["roll"].query_one(Checkbox).value = True  # and back: what it had
        await settled(pilot)
        assert Q.rolls(a) and a["roll"]["attack"] == Q.attack(a)
        await press(pilot, "ctrl+s")
        assert not app.owner.source.dirty

    drive(editor_app(data), test)
    after = json.loads(common_file(data).read_text(encoding="utf-8"))
    cross = next(a for a in after["actions"] if a["id"] == "cross")
    old = next(a for a in before["actions"] if a["id"] == "cross")
    assert cross["cost"] == 3 and cross["on_hit"][0]["dice"] == "1d8" and cross["on_hit"][1] == {"step": "unclinch"}
    assert cross["requires"]["min_stat"] == {"TEC": 5} and cross["requires"]["self_type"] == ["humanoid"]
    touched = {"cost", "on_hit", "requires", "range"}
    assert {k: v for k, v in cross.items() if k not in touched} == {k: v for k, v in old.items() if k not in touched}
    assert list(cross)[:5] == list(old)[:5]  # key order kept
    assert after["_doc"] == before["_doc"]
    assert [a["id"] for a in after["actions"]] == [a["id"] for a in before["actions"]]
    others = lambda d: [a for a in d["actions"] if a["id"] != "cross"]
    assert others(after) == others(before)
    # mirrored for the character builder, same bytes; CRLF kept
    assert (mirror(data) / "actions.json").read_bytes() == common_file(data).read_bytes()
    assert b"\r\n" in common_file(data).read_bytes()


def test_adding_a_push_to_the_jab_and_saving(data):
    async def test(app, pilot):
        a = await pick(app, pilot, "jab")
        app.step_lists["on_hit"].add("push")
        await settled(pilot)
        assert a["on_hit"][-1] == {"step": "push", "cells": 1}
        await press(pilot, "ctrl+s")
        assert not app.owner.source.dirty

    drive(editor_app(data), test)
    saved = json.loads(common_file(data).read_text(encoding="utf-8"))
    jab = next(a for a in saved["actions"] if a["id"] == "jab")
    assert {"step": "push", "cells": 1} in jab["on_hit"]


def test_an_old_format_sheet_opens_converted_and_unsaved(data):
    path = data / "fighters" / "pete_rammer.json"
    old = json.loads(path.read_text(encoding="utf-8"))
    old["schema_version"] = 1
    old["actions"] = [
        {"id": "wild_swing", "name": "wild swing", "category": "strike", "target": "opponent", "description": "x",
         "range": ["striking"], "cost": 2, "attack": "STR", "defense": "AGI", "damage": "1d6", "on_hit": ["prone"],
         "on_miss_self": ["off_balance"]}
    ]  # fmt: skip
    path.write_text(json.dumps(old, indent=2), encoding="utf-8")

    async def test(app, pilot):
        o, a = find(app, "wild_swing", "sheet")
        assert o.migrated and o.source.dirty  # converted in memory, the file still old
        app.select(o, a)
        await settled(pilot)
        assert a["roll"] == {"attack": "STR", "defense": "AGI"} and "attack" not in a
        assert [s["step"] for s in a["on_hit"]] == ["damage", "condition"]
        await press(pilot, "ctrl+s")

    drive(editor_app(data), test)
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved["schema_version"] == 2 and saved["actions"][0]["on_miss"][0]["cond"] == "off_balance"


def test_condition_rows(data):
    async def test(app, pilot):
        a = await pick(app, pilot, "cross")
        lst = app.step_lists["on_hit"]
        lst.add("condition")
        await settled(pilot)
        block = lst.blocks[-1]
        assert a["on_hit"][-1] == {"step": "condition", "cond": "dazed"}
        block.rows["turns"].query_one(Input).value = "4"
        await settled(pilot)
        assert a["on_hit"][-1] == {"step": "condition", "cond": "dazed", "turns": 4}
        block.rows["min_margin"].query_one(Input).value = "3"
        await settled(pilot)
        assert a["on_hit"][-1]["min_margin"] == 3
        block.query_one(".stepremove").press()
        await settled(pilot)
        assert [s["step"] for s in a["on_hit"]] == ["damage"]
        lst.blocks[0].query_one(".stepremove").press()
        await settled(pilot)
        assert "on_hit" not in a  # an emptied list is removed
        lst.add("condition")  # the step removed last comes back with its values
        await settled(pilot)
        assert a["on_hit"] == [{"step": "condition", "cond": "dazed", "turns": 4, "min_margin": 3}]

    drive(editor_app(data), test)


def test_sections_toggle(data):
    async def test(app, pilot):
        a = await pick(app, pilot, "cross")
        roll = app.rows["roll"].query_one(Checkbox)
        assert app.rows["roll.attack"].display
        app.rows["roll.to_hit"].query_one(Input).value = "2"
        await settled(pilot)
        assert a["roll"]["to_hit"] == 2
        roll.value = False
        await settled(pilot)
        assert "roll" not in a and not app.rows["roll.attack"].display
        roll.value = True  # switched back on: what it had
        await settled(pilot)
        assert a["roll"]["to_hit"] == 2 and app.rows["roll.to_hit"].query_one(Input).value == "2"
        lst = app.step_lists["on_hit"]
        lst.add("compel")
        await settled(pilot)
        compel = lst.blocks[-1]
        assert Q.compel(a)["resist"] == {"stat": "NRV", "dc": 8}
        assert compel.rows["turns"].query_one(Input).value == "1"
        compel.rows["turns"].query_one(Input).value = "3"
        await settled(pilot)
        compel.query_one(".stepremove").press()
        await settled(pilot)
        lst.add("compel")  # switched back on: what it had
        await settled(pilot)
        assert Q.compel(a)["turns"] == 3

    drive(editor_app(data), test)


def test_json_tab(data):
    async def test(app, pilot):
        a = await pick(app, pilot, "jab")
        app.query_one("#json").load_text(json.dumps(dict(a, cost=4, extra_thing=1)))
        app.apply_json()
        await settled(pilot)
        assert a["cost"] == 4 and app.rows["cost"].query_one(Input).value == "4"
        assert any("unknown fields" in e for e in app.records.problems(app.owner, a)[0])

    drive(editor_app(data), test)


# --------------------------------------------------------------------------- new, copy, delete, save guard


def test_new_copy_delete(data):
    async def test(app, pilot):
        o, jab = find(app, "jab")
        app.select(o, jab)
        app.action_copy()
        await settled(pilot)
        assert app.action["id"] == "jab_copy" and app.action is not jab
        await press(pilot, "ctrl+n")
        assert app.action["id"] == "new_action" and app.action in o.actions
        n = len(o.actions)
        app.action_delete()
        await settled(pilot)
        await click(pilot, "#yes")
        assert len(o.actions) == n - 1 and all(a.get("id") != "new_action" for a in o.actions)
        await press(pilot, "ctrl+s")

    drive(editor_app(data), test)
    ids = [a["id"] for a in json.loads(common_file(data).read_text(encoding="utf-8"))["actions"]]
    assert ids.count("jab_copy") == 1 and "new_action" not in ids


def test_new_creature_action(data):
    """A new move on a creature needs a description before it can be saved; then the template is valid."""
    from test_data import check_action

    async def test(app, pilot):
        o = next(o for o in app.owners if o.scope == "creature" and o.creature["id"] == "wolf")
        app.new_owner = o  # as if its node had been highlighted
        await press(pilot, "ctrl+n")
        assert "needs a description" in str(app.query_one("#problems", Static).render())
        await press(pilot, "ctrl+s")
        assert o.source.dirty
        app.rows["description"].query_one(Input).value = "snaps at the nearest limb"
        await settled(pilot)
        await press(pilot, "ctrl+s")
        assert not o.source.dirty

    drive(editor_app(data), test)
    files = R.load_entries(data / "common_creatures", "creatures", lambda t: t.get("id"))
    wolf = next(t for _, t in files if t["id"] == "wolf")
    assert R.check_creature(wolf) is None
    new = next(a for a in wolf["actions"] if a["id"] == "new_action")
    check_action(dict(new, source="character"))


def test_tree_groups_by_category(data):
    """Under each owner: one node per category, alphabetical, its actions sorted by id; editing the category or
    the id moves the action. The file keeps its own order."""
    from textual.widgets import Tree

    def layout(o):
        return [(c.data.rpartition(":")[2], [str(x.label) for x in c.children]) for c in o.nodes["owner"].children]

    async def test(app, pilot):
        o, _ = find(app, "jab")
        cats = layout(o)
        assert [c for c, _ in cats] == sorted(c for c, _ in cats) == sorted({a["category"] for a in o.actions})
        assert all(ids == sorted(ids) for _, ids in cats)
        strikes = dict(cats)["strike"]
        assert {"jab", "cross", "haymaker"} <= set(strikes)
        a = await pick(app, pilot, "jab")
        app.rows["category"].query_one(Select).value = "dirty"
        await settled(pilot)
        assert "jab" in dict(layout(o))["dirty"] and "jab" not in dict(layout(o))["strike"]
        await until(pilot, lambda: app.ed.refs.get(app.query_one(Tree).cursor_node.data, ())[2:] == (a,))
        assert app.action is a
        app.rows["id"].query_one(Input).value = "aaa_jab"
        await settled(pilot)
        assert dict(layout(o))["dirty"][0] == "aaa_jab" and app.action is a
        tree = app.query_one(Tree)  # browsing with the keyboard still selects actions
        tree.focus()
        await press(pilot, "down")
        assert app.action is app.ed.refs[tree.cursor_node.data][2] is not a

    drive(editor_app(data), test)
    ids = [a["id"] for a in json.loads(common_file(data).read_text(encoding="utf-8"))["actions"]]
    assert ids[:3] == ["close_in", "back_off", "flee"]  # not saved, and saving wouldn't reorder anyway


def test_save_refused_on_errors(data):
    raw = common_file(data).read_bytes()

    async def test(app, pilot):
        await pick(app, pilot, "cross")
        app.rows["id"].query_one(Input).value = "jab"  # duplicate
        await settled(pilot)
        assert "duplicate id 'jab'" in str(app.query_one("#problems", Static).render())
        await press(pilot, "ctrl+s")
        assert app.owner.source.dirty

    drive(editor_app(data), test)
    assert common_file(data).read_bytes() == raw


def test_sheet_save_writes_what_it_holds(data):
    """A sheet is a definition: saving writes what the editor holds, and no current_status."""
    sheet = fresh_sheet(data)

    async def test(app, pilot):
        o, a = next((o, a) for o in app.owners if o.scope == "sheet" for a in o.actions)
        app.select(o, a)
        await settled(pilot)
        app.rows["cost"].query_one(Input).value = "5"
        await settled(pilot)
        await press(pilot, "ctrl+s")

    drive(editor_app(data), test)
    d = json.loads(sheet.read_text(encoding="utf-8"))
    assert "current_status" not in d and d["actions"][0]["cost"] == 5
    assert not list(mirror(data).iterdir())  # sheets aren't mirrored
    assert not (data / "fight").exists()  # the editor never opens a fight


def test_quit_with_unsaved_asks(data):
    async def test(app, pilot):
        await pick(app, pilot, "jab")
        app.rows["cost"].query_one(Input).value = "2"
        await settled(pilot)
        await press(pilot, "ctrl+q")
        assert isinstance(app.screen, EH.ConfirmScreen)
        await click(pilot, "#no")
        assert app.is_running

    drive(editor_app(data), test)


def test_stats_while_a_dialog_is_open(data):
    """The debounced stats can land while a confirm dialog is up: they still go to the editor's screen."""

    async def test(app, pilot):
        await pick(app, pilot, "jab")
        app.action_delete()
        await settled(pilot)
        app.gen += 1
        app.records.compute_stats()
        s = await stats(app, pilot)
        assert s["report"]["hit"] == 0.55 and isinstance(app.screen, EH.ConfirmScreen)

    drive(editor_app(data), test)


# --------------------------------------------------------------------------- stats panel


def test_stats_panel(data):
    async def test(app, pilot):
        await pick(app, pilot, "cross")
        s = await stats(app, pilot)
        assert s["report"]["hit"] == 0.45 and s["grid"][1][1] == 0.45
        assert {p["id"] for p, _ in s["peers"]} >= {"jab", "haymaker"} and "cross" not in {
            p["id"] for p, _ in s["peers"]
        }
        text = str(app.query_one("#stats", Static).render())
        assert "Hit 45%" in text and "> this one" in text
        app.step_lists["on_hit"].blocks[0].rows["dice"].query_one(Input).value = "4d12"  # edits feed the figures
        s = await stats(app, pilot)
        assert s["report"]["avg_damage"] > 5
        assert "Look closer" in str(app.query_one("#stats", Static).render())
        app.query_one("#defender", Select).value = "base:9"
        s = await stats(app, pilot)
        assert s["report"]["hit"] < 0.45

    drive(editor_app(data), test)


def test_main_parses_paths(monkeypatch, data):
    seen = {}
    monkeypatch.setattr(
        E.EditorApp,
        "run",
        lambda self: seen.update(
            common=self.common_root,
            mirror=self.mirror,
            maps=self.maps_root,
            objects=self.objects_root,
            tilesets=self.tilesets_root,
            objects_mirror=self.objects_mirror,
        ),
    )
    monkeypatch.setattr(R, "COMMON_PATH", R.COMMON_PATH)
    monkeypatch.setattr(R, "COMMON_CREATURES_PATH", R.COMMON_CREATURES_PATH)
    monkeypatch.setattr(R, "COMMON_OBJECTS_PATH", R.COMMON_OBJECTS_PATH)
    assert (
        E.main(
            [
                "--common",
                str(data / "common_actions"),
                "--creatures",
                str(data / "common_creatures"),
                "--fighters",
                str(data / "fighters"),
                "--no-mirror",
                "--maps",
                str(data / "maps"),
                "--objects",
                str(data / "objects"),
                "--tilesets",
                str(data / "tiles"),
            ]
        )
        == 0
    )
    assert seen == {
        "common": data / "common_actions",
        "mirror": None,
        "maps": data / "maps",
        "objects": data / "objects",
        "tilesets": data / "tiles",
        "objects_mirror": None,
    }
    assert R.library().paths[1] == data / "objects"  # the engine reads the editor's objects
    seen.clear()
    E.main(["--mirror", str(mirror(data))])
    assert seen["mirror"] == mirror(data) and seen["objects_mirror"] == data / "refs" / "common_objects"


# --------------------------------------------------------------------------- fighters and creatures


def owner(app, scope, label):
    return next(o for o in app.owners if o.scope == scope and o.label == label)


def fresh_sheet(data: Path, stem="pete_rammer") -> Path:
    """The fixture's sheet as a definition only: no current_status (a sheet kept outside the repo may still have
    one left over)."""
    path = data / "fighters" / f"{stem}.json"
    d = json.loads(path.read_text(encoding="utf-8"))
    d.pop("current_status", None)
    path.write_text(json.dumps(d, indent=2, ensure_ascii=False), encoding="utf-8")
    return path


def with_leftover(data: Path, **status) -> Path:
    """The fixture's sheet with a current_status left over from before fight states."""
    path = fresh_sheet(data)
    d = json.loads(path.read_text(encoding="utf-8"))
    d["current_status"] = dict(d["starting_status"], knockdowns=1, submission_hold=None, **status)
    path.write_text(json.dumps(d, indent=2, ensure_ascii=False), encoding="utf-8")
    return path


def test_form_covers_the_character_fields():
    sheet_paths = {f.path for _, fs in E.SHEET_SECTIONS for f in fs}
    assert {f"stats.{k}" for k in R.STATS} | {"name", "tier", "style", "ai_style", "initiative"} <= sheet_paths
    creature_paths = {f.path for _, fs in E.CREATURE_SECTIONS for f in fs}
    assert R.CREATURE_KEYS - {"stats", "actions"} <= creature_paths
    assert all(f.help for _, fs in E.SHEET_SECTIONS + E.CREATURE_SECTIONS for f in fs)


def test_form_covers_every_object_field():
    """Every schema.GameObject field but `at` and `tried` (a template has no cell, nobody has tried its lock yet) has a
    row with help; `use` has one per key."""
    fields = set(R.schema.GameObject.model_fields) - {"at", "tried"}
    assert {f.path.split(".")[0] for f in E.OBJECT_FIELDS} == fields
    assert {f.path for f in E.OBJECT_FIELDS if f.path.startswith("use.")} == {f"use.{k}" for k in R.schema.USE_KEYS}
    assert set(R.schema.USE_KEYS) == set(R.schema.UseEffect.model_fields)
    assert all(f.help for f in E.OBJECT_FIELDS)


def test_browsing_every_character_changes_nothing(data, full):
    """Without --full, a sample: the first character of each kind in each file, and the first and the last."""

    async def test(app, pilot):
        chars = [o for o in app.owners if o.scope != "common"]
        for o in sample(chars, lambda o: (o.scope, o.source.rel), full):
            before = json.dumps(o.record())
            app.select_char(o)
            await settled(pilot)
            assert json.dumps(o.record()) == before, o.label
            assert app.main.query_one("#forms").current == f"form-{o.scope}"
        assert not any(o.source.dirty for o in app.owners)

    drive(editor_app(data), test)


def test_sheet_edit_and_save_when_fresh(data):
    path = fresh_sheet(data)

    async def test(app, pilot):
        o = owner(app, "sheet", "Pete Rammer")
        app.select_char(o)
        await settled(pilot)
        rows = app.char_rows["sheet"]
        rows["stats.END"].query_one(Input).value = "7"  # HP and stamina follow, as the builder made them
        await until(pilot, lambda: o.record()["stats"]["END"] == 7)
        await settled(pilot)
        assert o.record()["starting_status"]["max_hp"] == 32 and o.record()["starting_status"]["max_stamina"] == 17
        rows["willing_to_yield"].query_one(Checkbox).value = False
        rows["starting_status.holding"].query_one(Select).value = "baseball bat"
        rows["name"].query_one(Input).value = "Peter Rammer"
        await until(pilot, lambda: o.label == "Peter Rammer")
        await settled(pilot)
        assert o.label == "Peter Rammer" and "Peter Rammer" in str(o.nodes["owner"].label)
        assert any("stats sum 35" in w for w in app.records.char_problems(o)[1])  # over the fit budget now
        await press(pilot, "ctrl+s")
        await until(pilot, lambda: not o.source.dirty)

    drive(editor_app(data), test)
    d = json.loads(path.read_text(encoding="utf-8"))
    assert d["name"] == "Peter Rammer" and d["stats"]["END"] == 7 and d["willing_to_yield"] is False
    assert d["starting_status"]["holding"]["name"] == "baseball bat"
    assert "current_status" not in d  # a definition only
    R.load(str(path))


def test_a_leftover_current_status_survives_a_save(data):
    path = with_leftover(data, hp=3)
    leftover = json.loads(path.read_text(encoding="utf-8"))["current_status"]

    async def test(app, pilot):
        o = owner(app, "sheet", "Pete Rammer")
        app.select_char(o)
        await settled(pilot)
        assert not app.main.query("#reset-current")  # no reset button any more
        app.char_rows["sheet"]["stats.STR"].query_one(Input).value = "8"
        await settled(pilot)
        problems = str(app.main.query_one("#problems", Static).render())
        assert "current_status is left over from before fight states" in problems
        assert not app.records.char_problems(o)[0]  # a warning, not an error: it saves
        await press(pilot, "ctrl+s")
        assert not o.source.dirty

    drive(editor_app(data), test)
    d = json.loads(path.read_text(encoding="utf-8"))
    assert d["stats"]["STR"] == 8 and d["current_status"] == leftover


def test_creature_edit_and_save(data):
    async def test(app, pilot):
        o = owner(app, "creature", "Wolf")
        app.select_char(o)
        await settled(pilot)
        rows = app.char_rows["creature"]
        rows["stats.AGI"].query_one(Input).value = "9"
        rows["hp"].query_one(Input).value = "30"
        await settled(pilot)
        assert "HP 30" in str(app.main.query_one("#info-creature", Static).render())
        rows["id"].query_one(Input).value = "bear"  # taken
        await settled(pilot)
        assert any("already has the id" in e for e in app.records.char_problems(o)[0])
        await press(pilot, "ctrl+s")
        assert o.source.dirty  # refused
        rows["id"].query_one(Input).value = "dire_wolf"
        await settled(pilot)
        await press(pilot, "ctrl+s")
        assert not o.source.dirty

    drive(editor_app(data), test)
    tpl = next(
        t
        for _, t in R.load_entries(data / "common_creatures", "creatures", lambda t: t.get("id"))
        if t["id"] == "dire_wolf"
    )
    assert tpl["stats"]["AGI"] == 9 and tpl["hp"] == 30 and R.check_creature(tpl) is None


def test_character_json_tab(data):
    async def test(app, pilot):
        o = owner(app, "creature", "Wolf")
        app.select_char(o)
        await settled(pilot)
        shown = json.loads(app.main.query_one("#json").text)
        assert "actions" not in shown and shown["id"] == "wolf"
        app.main.query_one("#json").load_text(json.dumps(dict(shown, name="Grey Wolf")))
        app.apply_json()
        await settled(pilot)
        assert o.creature["name"] == "Grey Wolf" and o.creature["actions"] is o.actions and o.label == "Grey Wolf"

    drive(editor_app(data), test)


def test_strength_panel(data, monkeypatch, rating):
    monkeypatch.setattr(ER, "RATING_JOBS", 2)  # the duels in worker processes, as in the editor

    async def test(app, pilot):
        o = owner(app, "creature", "Wolf")
        app.select_char(o)
        await until(pilot, lambda: app.last_rating is not None, timeout=60, what="the rating")
        r = app.last_rating
        assert "error" not in r, r
        assert r["rungs"] and "breakdown" in r
        text = str(app.main.query_one("#stats", Static).render())
        assert "Strength" in text and "What it uses most" in text
        assert not app.main.query_one(".matchup").display  # the action matchup is hidden for characters
        await pick(app, pilot, "jab")
        assert app.main.query_one(".matchup").display

    drive(editor_app(data), test)


@pytest.mark.parametrize("platform, calls", [("posix", 1), ("nt", 0)])
def test_resource_tracker_only_on_posix(data, monkeypatch, platform, calls):
    """With worker processes the editor builds on every platform; the tracker is started on POSIX only (Windows has
    none: ensure_running() fails there on _posixsubprocess)."""
    from multiprocessing import resource_tracker

    started = []
    monkeypatch.setattr(resource_tracker, "ensure_running", lambda: started.append(1))
    monkeypatch.setattr(ER, "RATING_JOBS", 2)
    os_proxy = type("OS", (), {"name": platform, "__getattr__": lambda self, attr: getattr(os, attr)})()
    monkeypatch.setattr(ER, "os", os_proxy)  # os.name for the editor only (pathlib reads the real one)
    app = make_app(data)
    assert isinstance(app, E.EditorApp) and len(started) == calls


def test_strength_panel_for_a_fixed_creature(data, rating):
    """A trap isn't rated: the panel says why, at once (no duels)."""

    async def test(app, pilot):
        o = owner(app, "creature", "Blade trap")
        app.select_char(o)
        await until(pilot, lambda: app.last_rating is not None, timeout=10, what="the rating")
        assert app.last_rating == {"error": RT.FIXED_UNRATED}
        text = str(app.main.query_one("#stats", Static).render())
        assert "fixed creatures aren't rated: they don't duel" in text and "failed" not in text

    drive(editor_app(data), test)


def test_highlighting_a_category_keeps_the_form(data, rating):
    """Highlighting a category or a common file only says where New goes: the open creature (its pending
    rating) and the open action (its lint and tree place) stay on their own owner."""
    from textual.widgets import Tree

    async def test(app, pilot):
        tree = app.query_one(Tree)
        common = next(o for o in app.owners if o.scope == "common")
        wolf = owner(app, "creature", "Wolf")
        app.select_char(wolf)
        tree.focus()
        cat = next(iter(common.nodes["owner"].children))
        tree.move_cursor(cat)
        await until(pilot, lambda: app.new_owner is common)
        await until(pilot, lambda: app.last_rating is not None, timeout=60, what="the creature's rating")
        assert app.mode == "creature" and app.owner is wolf and app.char is wolf.creature
        bite = next(a for a in wolf.actions if a["id"] == "bite")
        app.select(wolf, bite)
        tree.move_cursor(list(common.nodes["owner"].children)[1])  # another node: the cursor has to move
        await until(pilot, lambda: app.new_owner is common)
        app.rows["id"].query_one(Input).value = "chomp"
        await settled(pilot)
        assert app.owner is wolf and id(bite) in wolf.nodes  # re-sorted under the wolf, not the common file
        assert not any("duplicate" in e for e in app.records.problems(app.owner, bite)[0])
        await press(pilot, "ctrl+n")
        assert app.action in common.actions  # New goes where the highlight was

    drive(editor_app(data), test)


def test_tags_in_the_editor(data):
    """A fighter's tags are edited as a comma list; an action asking for a tag nobody carries gets a warning
    until someone does (unsaved edits count)."""
    path = fresh_sheet(data)

    async def test(app, pilot):
        o = owner(app, "sheet", "Pete Rammer")
        a = await pick(app, pilot, "jab")
        app.rows["requires.target_tags_any"].query_one(Input).value = "zz_welder+zz_large, zz_boss"
        await settled(pilot)
        assert a["requires"]["target_tags_any"] == [["zz_welder", "zz_large"], "zz_boss"]
        assert any(
            "no fighter or creature is tagged zz_boss, zz_large, zz_welder" in w
            for w in app.records.problems(app.owner, a)[1]
        )
        app.select_char(o)
        await settled(pilot)
        app.char_rows["sheet"]["tags"].query_one(Input).value = "zz_welder, zz_large"
        await settled(pilot)
        assert o.record()["tags"] == ["zz_welder", "zz_large"]
        jab_owner = next(x for x in app.owners if x.scope == "common")
        assert any("tagged zz_boss" in w and "zz_welder" not in w for w in app.records.problems(jab_owner, a)[1])
        app.char_rows["sheet"]["tags"].query_one(Input).value = "Welder"
        await settled(pilot)
        assert any("tags must be" in e for e in app.records.char_problems(o)[0])
        app.char_rows["sheet"]["tags"].query_one(Input).value = "zz_welder, zz_large"
        await settled(pilot)
        await press(pilot, "ctrl+s")

    drive(editor_app(data), test)
    assert json.loads(path.read_text(encoding="utf-8"))["tags"] == ["zz_welder", "zz_large"]
    assert R.tags(R.load(str(path))) == {"zz_welder", "zz_large"}


def test_a_long_narrator_text_warns_and_still_saves(data):
    """A description over 100 characters (no narration) is a warning: it shows, and the action saves."""
    long = (
        "throws a quick, light punch with the lead hand, snapping it back before the other fighter can "
        "catch the arm, then resets the stance to go again"
    )
    assert len(long) > 100

    async def test(app, pilot):
        a = await pick(app, pilot, "jab")
        app.rows["description"].query_one(Input).value = long
        await settled(pilot)
        errors, warnings = app.records.problems(app.owner, a)
        assert (
            f"jab: the narrator's text (description) is {len(long)} characters; keep it to 100 or add a "
            "shorter narration" in warnings
        )
        assert not errors
        await press(pilot, "ctrl+s")
        assert not app.owner.source.dirty

    drive(editor_app(data), test)
    saved = json.loads((data / "common_actions" / "actions.json").read_text(encoding="utf-8"))
    actions = saved if isinstance(saved, list) else saved["actions"]
    assert next(a for a in actions if a["id"] == "jab")["description"] == long


def test_positional_fields_in_the_editor(data):
    """self_near / target_near are comma lists of map feature tags (warned when no map has one), charge a bool of the
    roll and drag a step with cells; emptying them removes the key."""

    async def test(app, pilot):
        a = await pick(app, pilot, "jab")
        app.rows["requires.target_near"].query_one(Input).value = "wall, exit"
        await settled(pilot)
        assert a["requires"]["target_near"] == ["wall", "exit"]
        assert not any("feature" in w for w in app.records.problems(app.owner, a)[1])
        app.rows["requires.self_near"].query_one(Input).value = "wal"
        await settled(pilot)
        assert a["requires"]["self_near"] == ["wal"]
        assert any("no map has a feature tagged wal" in w for w in app.records.problems(app.owner, a)[1])
        app.rows["requires.self_near"].query_one(Input).value = ""
        await settled(pilot)
        assert "self_near" not in a["requires"]
        app.rows["roll.charge"].query_one(Checkbox).value = True
        await settled(pilot)
        assert Q.charge(a) is True
        app.rows["roll.charge"].query_one(Checkbox).value = False
        await settled(pilot)
        assert "charge" not in a["roll"]
        app.step_lists["on_hit"].add("drag")
        await settled(pilot)
        assert Q.drag(a) == 2 and any(
            "drag" in e for e in app.records.problems(app.owner, a)[0]
        )  # jab isn't a clinch action
        app.step_lists["on_hit"].blocks[-1].query_one(".stepremove").press()
        await settled(pilot)
        assert Q.drag(a) is None

    drive(editor_app(data), test)


# --------------------------------------------------------------------------- polish


def test_margin_only_where_a_roll_decides(data):
    """min_margin means nothing without a roll or against clinchers: no box there; a step in on_hit or on_crit of an
    action that rolls has one (a box already filled in stays, so it can be cleared); on_miss, before and always have
    none."""

    async def test(app, pilot):
        await pick(app, pilot, "haymaker")
        hit, miss = app.step_lists["on_hit"], app.step_lists["on_miss"]
        assert hit.blocks[0].rows["min_margin"].display and not miss.blocks[0].rows["min_margin"].display
        await pick(app, pilot, "guard")
        mine = app.step_lists["on_hit"].blocks[0]
        assert not mine.rows["min_margin"].display  # a self action that rolls nothing
        await pick(app, pilot, "scramble_up")
        assert not app.step_lists["on_hit"].blocks[0].rows["min_margin"].display  # against clinchers: no margin
        await pick(app, pilot, "cross")
        app.step_lists["on_crit"].add("condition")
        await settled(pilot)
        assert app.step_lists["on_crit"].blocks[0].rows["min_margin"].display

    drive(editor_app(data), test)


def test_new_takes_the_highlighted_category(data):
    from textual.widgets import Tree

    async def test(app, pilot):
        tree = app.query_one(Tree)
        common = next(o for o in app.owners if o.scope == "common")
        tree.focus()
        node = next(n for n in common.nodes["owner"].children if n.data.endswith(":grapple"))
        tree.move_cursor(node)
        await until(pilot, lambda: app.new_category == "grapple")
        await press(pilot, "ctrl+n")
        assert app.action["id"] == "new_action" and app.action["category"] == "grapple"
        await pick(app, pilot, "guard")  # next to an action: its category
        app.action_new()
        await settled(pilot)
        assert app.action["category"] == "defense"

    drive(editor_app(data), test)


def test_rename_updates_the_matchup_lists(data):
    fresh_sheet(data)

    async def test(app, pilot):
        o = owner(app, "sheet", "Pete Rammer")
        await pick(app, pilot, "cross")
        defender = app.main.query_one("#defender", Select)
        key = next(v for label, v in app.records.matchup_options(attacker=False) if label == "fighter: Pete Rammer")
        defender.value = key
        app.select_char(o)
        await settled(pilot)
        app.char_rows["sheet"]["name"].query_one(Input).value = "Pete the Ram"
        await settled(pilot)
        labels = [str(label) for label, _ in defender._options]
        assert "fighter: Pete the Ram" in labels and "fighter: Pete Rammer" not in labels
        assert defender.value == key  # still the same fighter

    drive(editor_app(data), test)


def test_sheet_json_has_no_status(data):
    from textual.widgets import TextArea

    path = with_leftover(data, hp=3)

    async def test(app, pilot):
        assert not app.main.query("#json-status")
        o = owner(app, "sheet", "Pete Rammer")
        app.select_char(o)  # the start-up cursor has landed (drive() waits for app.ready): the selection holds
        await until(pilot, lambda: app.owner is o and app.mode == "sheet")
        shown = json.loads(app.main.query_one("#json", TextArea).text)
        assert "current_status" not in shown and "actions" not in shown
        assert shown["stats"] and shown["starting_status"]["hp"] == 28
        app.main.query_one("#json", TextArea).load_text(json.dumps(dict(shown, notes="edited")))
        app.apply_json()
        await until(pilot, lambda: o.record().get("notes") == "edited")
        assert o.record()["current_status"]["hp"] == 3  # kept
        assert o.record()["actions"] is o.actions

    drive(editor_app(data), test)


# --------------------------------------------------------------------------- grid fields


def test_move_and_push_fields(data):
    async def test(app, pilot):
        a = await pick(app, pilot, "cross")
        app.step_lists["before"].add("dash")
        app.step_lists["on_hit"].add("clinch")
        await settled(pilot)
        problems = lambda: str(app.query_one("#problems", Static).render())  # noqa: E731
        await until(pilot, lambda: Q.move(a) == "dash" and "dash and clinch can't be combined" in problems())
        app.step_lists["on_hit"].blocks[-1].query_one(".stepremove").press()
        await settled(pilot)
        app.step_lists["before"].blocks[0].query_one(".stepremove").press()
        await settled(pilot)  # back to none: removed
        assert "before" not in a
        app.step_lists["on_hit"].add("push")
        await until(pilot, lambda: "before" not in a and Q.push(a) == 1)
        await settled(pilot)
        app.step_lists["on_hit"].blocks[-1].rows["cells"].query_one(Input).value = "2"
        await until(pilot, lambda: Q.push(a) == 2)
        app.step_lists["on_hit"].blocks[-1].query_one(".stepremove").press()
        await settled(pilot)
        await until(pilot, lambda: Q.push(a) is None)

    drive(editor_app(data), test)


def test_speed_left_to_the_formula(data):
    path = fresh_sheet(data)

    async def test(app, pilot):
        o = owner(app, "sheet", "Pete Rammer")
        app.select_char(o)
        await settled(pilot)
        rows = app.char_rows["sheet"]
        rows["stats.AGI"].query_one(Input).value = "7"
        rows["speed"].query_one(Input).value = "6"
        info = lambda: str(app.main.query_one("#info-sheet", Static).render())  # noqa: E731
        await until(pilot, lambda: o.record().get("speed") == 6 and "speed 6 (formula 4)" in info())
        rows["speed"].query_one(Input).value = ""
        await until(pilot, lambda: "speed" not in o.record() and "speed 4 (formula)" in info())
        await press(pilot, "ctrl+s")

    drive(editor_app(data), test)
    d = json.loads(path.read_text(encoding="utf-8"))
    assert d["stats"]["AGI"] == 7 and "speed" not in d


# --------------------------------------------------------------------------- maps


def arena_file(d: Path) -> Path:
    return d / "maps" / "arena.json"


def mapdoc(app, name):
    return next(m for m in app.maps if m.name == name)


async def open_map(app, pilot, name="Arena"):
    doc = mapdoc(app, name)
    app.map_form.select_map(doc)
    await settled(pilot)
    return doc


def notes(app) -> list:
    """What the app notifies from now on."""
    seen = []
    app.notify = lambda message, **kw: seen.append(str(message))
    return seen


async def legend_panel(app, pilot, glyph) -> E.LegendPanel:
    """The legend panel on `glyph`, highlighted in the palette first (as a click there would)."""
    pal = app.main.query_one("#palette", E.OptionList)
    pal.highlighted = next(i for i in range(pal.option_count) if pal.get_option_at_index(i).id == glyph)
    panel = app.map_form.panel()
    await until(pilot, lambda: panel.glyph == glyph and panel.g.value == glyph)
    await settled(pilot)
    return panel


async def paint(pilot, painter, glyph, *cells):
    painter.glyph = glyph
    for c in cells:
        painter.cursor = c
        painter.action_paint()
    await settled(pilot)


def write_map(path: Path, rows, legend=None, name=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {"name": name or path.stem.title(), "rows": rows, "legend": legend if legend is not None else {}}, indent=2
        ),
        encoding="utf-8",
    )


def test_maps_in_the_tree(data):
    maps = data / "maps"
    write_map(maps / "bars" / "dive.json", ["....", "...."], name="The Dive")
    write_map(maps / ".drafts" / "old.json", ["."], name="Old")
    write_map(maps / "broken.json", ["...", ".."], name="Broken")  # a JSON object the engine rejects
    (maps / "list.json").write_text("[1, 2]", encoding="utf-8")  # not a map at all

    async def test(app, pilot):
        assert tree_labels(app, "group:map") == [  # editor-folders: a subfolder is a folder node
            "bars (1)",
            "Night Alley",
            "Arena",
            "Ashford Region",
            "Ashford Town",
            "The Bar",
            "Broken",
            "Course",
            "Dark Room",
            "Elemental Yard",
            "Gauntlet Bits",
            "City Park",
            "The Pit",
            "Shove Hazards",
            "Slide Floor",
            "Soft Mat",
            "Turret Deck",
            "Two Level Loft",
            "Warehouse",
        ]
        assert tree_labels(app, f"folder:map:bars") == ["The Dive"]
        assert app.skipped_maps == ["list.json"]
        broken = mapdoc(app, "Broken")
        assert app.map_form.map_problems(broken)[0] == ["rows must all have the same length"]
        await open_map(app, pilot, "Broken")
        assert app.map_form.painter().grid is None and "broken" in str(app.map_form.painter().render())

    drive(editor_app(data), test)


def test_opening_a_map_from_the_tree(data):
    async def test(app, pilot):
        await tree_to(app, pilot, node_id(app, mapdoc(app, "Arena")))
        await until(pilot, lambda: app.mode == "map")
        assert app.main.query_one("#forms", E.ContentSwitcher).current == "form-map"
        assert not any(m.display for m in app.main.query(".matchup"))
        assert app.main.query_one("#map-name", Input).value == "Arena"
        assert (app.main.query_one("#map-w", Input).value, app.main.query_one("#map-h", Input).value) == ("10", "10")
        assert app.map_form.panel().glyph == "." and app.map_form.panel().name_in.value == "the floor"
        assert [app.main.query_one("#palette", E.OptionList).get_option_at_index(i).id for i in range(3)] == [
            ".",
            "#",
            "D",
        ]
        p = app.map_form.painter()
        await until(pilot, lambda: p.window.is_whole)  # fitted once the form has its size
        assert (p.grid["w"], p.grid["h"]) == (10, 10)
        assert "##" in str(p.render())
        assert "no problems" in str(app.main.query_one("#problems", Static).render())
        assert "Size 10x10" in str(app.main.query_one("#stats", Static).render())

    drive(editor_app(data, tiles="ascii"), test)  # "##": the drawing before tiles


def test_browsing_every_map_changes_nothing(data, full):
    """Without --full, a sample: the first map of each file layout, and the first and the last."""

    async def test(app, pilot):
        for doc in sample(app.maps, lambda d: d.source.layout, full):
            before = json.dumps(doc.data)
            app.map_form.select_map(doc)
            await settled(pilot)
            assert json.dumps(doc.data) == before, doc.name
        await pick(app, pilot, "jab")
        assert not any(d.source.dirty for d in app.maps)

    drive(editor_app(data), test)


@pytest.mark.parametrize("newline", ["\n", "\r\n"], ids=["lf", "crlf"])
def test_map_round_trip(data, newline):
    """The shipped maps saved untouched are byte for byte what they were (warehouse: indented JSON, the others
    compact), whatever the newline style; painting one cell changes only that row's line."""
    for name in ("arena.json", "bar.json", "warehouse.json", "alley.json", "park.json", "pit_arena.json"):
        f = data / "maps" / name
        f.write_bytes(f.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", newline.encode()))
    before = {f.name: f.read_bytes() for f in (data / "maps").glob("*.json")}

    async def test(app, pilot):
        assert {d.name: d.source.layout for d in app.maps} == {
            "Arena": "compact",
            "The Bar": "compact",
            "Warehouse": "json",
            "Night Alley": "compact",
            "City Park": "compact",
            "The Pit": "compact",
            "Shove Hazards": "compact",
            "Dark Room": "compact",
            "Slide Floor": "compact",
            "Soft Mat": "compact",
            "Turret Deck": "compact",
            "Two Level Loft": "json",
            "Elemental Yard": "compact",
            "Ashford Region": "compact",
            "Ashford Town": "compact",
            "Course": "compact",
            "Gauntlet Bits": "compact",
        }
        for d in app.maps:
            d.source.dirty = True
        await press(pilot, "ctrl+s")
        assert {f.name: f.read_bytes() for f in (data / "maps").glob("*.json")} == before
        await open_map(app, pilot)
        await paint(pilot, app.map_form.painter(), "#", (4, 4))
        await press(pilot, "ctrl+s")

    drive(editor_app(data), test)
    old = before["arena.json"].decode().split(newline)
    new = arena_file(data).read_bytes().decode().split(newline)
    assert [i for i, (a, b) in enumerate(zip(old, new)) if a != b] == [7] and len(old) == len(new)
    assert new[7] == '    "#...#....#",'


def test_painting_tools(data):
    async def test(app, pilot):
        doc = await open_map(app, pilot)
        p = app.map_form.painter()
        p.focus()
        await settled(pilot)
        rows = lambda: doc.data["rows"]  # noqa: E731
        p.glyph = "#"
        p.cursor = (2, 2)
        await press(pilot, "o")
        assert p.anchor == (2, 2) and "outline from 2,2" in str(app.main.query_one("#map-status").render())
        p.cursor = (4, 4)
        p.draw()
        assert p.preview() and len(p.preview()) == 8
        await press(pilot, "o")
        assert p.anchor is None and doc.source.dirty
        assert rows()[2][2:5] == "###" and rows()[3][2:5] == "#.#" and rows()[4][2:5] == "###"
        before_fill = list(rows())
        p.cursor = (5, 5)
        await press(pilot, "r")
        p.cursor = (7, 6)
        await press(pilot, "r")
        assert rows()[5][5:8] == "###" and rows()[6][5:8] == "###" and rows()[7][5:8] == "..."
        await press(pilot, "ctrl+z")
        assert rows() == before_fill
        await press(pilot, "ctrl+y")
        assert rows()[6][5:8] == "###"
        await press(pilot, "ctrl+z")
        p.cursor = (1, 1)  # a line: Esc drops the anchor, then straight down the diagonal
        await press(pilot, "minus")
        await press(pilot, "escape")
        assert p.anchor is None
        await press(pilot, "minus")
        p.cursor = (4, 4)
        await press(pilot, "minus")
        assert [rows()[i][i] for i in range(1, 5)] == ["#"] * 4
        p.cursor = (4, 9)  # eyedropper: the door, and the palette follows
        await press(pilot, "e")
        pal = app.main.query_one("#palette", E.OptionList)
        assert p.glyph == "D" and pal.get_option_at_index(pal.highlighted).id == "D"
        await press(pilot, "space")  # the door painted on itself: nothing changes, no undo step
        assert len(doc.undo) == 2  # outline, line (the fill was undone)
        p.glyph = "#"
        await click(pilot, "#painter", offset=(1 + 2 * 6, 1 + 1))  # a click on 6,1 paints it
        assert rows()[1][6] == "#" and p.cursor == (6, 1)
        assert all(len(r) == 10 for r in rows())

    drive(editor_app(data), test)


def test_line_cells_follow_bresenham():
    assert E.line_cells((1, 1), (5, 2)) == [(1, 1), (2, 1), (3, 2), (4, 2), (5, 2)]
    assert E.line_cells((3, 0), (3, 3)) == [(3, 0), (3, 1), (3, 2), (3, 3)]
    assert E.line_cells((4, 4), (1, 1)) == [(4, 4), (3, 3), (2, 2), (1, 1)]
    assert E.outline_cells((0, 0), (2, 2)) == [(0, 0), (1, 0), (2, 0), (0, 1), (2, 1), (0, 2), (1, 2), (2, 2)]


def test_the_warehouse_window_follows_the_cursor(data):
    async def test(app, pilot):
        await open_map(app, pilot, "Warehouse")
        app.harness.report("painter", 60, 20)  # the painter's size as the browser reports it: 30 of 50 cells
        p = app.map_form.painter()
        assert p.window.cols < 50 and p.window.x0 == 0
        p.focus()
        await settled(pilot)
        p.cursor = (0, 0)
        for _ in range(p.window.cols + 2):
            await press(pilot, "right")
        assert p.cursor == (p.window.cols + 2, 0)
        assert p.window.x0 > 0 and p.window.contains(p.cursor)

    drive(editor_app(data), test)


def test_legend_editing(data):
    async def test(app, pilot):
        seen = notes(app)
        doc = await open_map(app, pilot)
        (await legend_panel(app, pilot, "D")).g.value = "E"  # renaming a glyph rewrites its cells
        await settled(pilot)
        assert doc.data["rows"][9][4] == "E" and list(doc.data["legend"]) == ["#", ".", "E"]
        assert doc.data["legend"]["E"] == {"name": "the door", "tags": ["exit"]}
        panel, pal = app.map_form.panel(), app.main.query_one("#palette", E.OptionList)
        assert panel.glyph == "E" and panel.name_in.value == "the door"  # the panel stays on the door
        assert pal.get_option_at_index(pal.highlighted).id == "E"
        (await legend_panel(app, pilot, "E")).name_in.focus()
        await press(pilot, "ctrl+z")  # from a legend field: the form's binding
        assert doc.data["rows"][9][4] == "D" and "D" in doc.data["legend"]
        app.map_form.add_legend()
        await settled(pilot)
        assert doc.data["legend"]["C"] == {"name": "new feature", "tags": []}
        assert app.map_form.panel().glyph == "C" and app.map_form.painter().glyph == "C"  # selected
        row = await legend_panel(app, pilot, "C")
        row.g.value = "#"  # taken: refused
        await settled(pilot)
        assert any('`#` is already "the wall"' in m for m in seen)
        assert row.g.value == "C" and "C" in doc.data["legend"] and doc.data["legend"]["#"]["name"] == "the wall"
        row.name_in.value = "a crate"
        row.tags_in.value = "crate, cover"
        row.blocks.value = True
        await settled(pilot)
        assert doc.data["legend"]["C"] == {"name": "a crate", "tags": ["crate", "cover"], "blocks": True}
        (await legend_panel(app, pilot, "#")).blocks.value = False  # unchecked: the key goes
        await settled(pilot)
        assert doc.data["legend"]["#"] == {"name": "the wall", "tags": ["wall"]}
        assert not app.map_form.painter().grid["cells"][(0, 0)]["blocks"]

    drive(editor_app(data), test)


def test_legend_cost_and_sight(data):
    """A slow crowd: cost 2 and opaque; empty cost and sight "as blocks" remove the keys; the summary lists the
    terrain and counts the crowd's cells as walkable."""

    async def test(app, pilot):
        doc = await open_map(app, pilot)
        stand = sum(not c["blocks"] for c in app.map_form.painter().grid["cells"].values())
        app.map_form.add_legend()
        await settled(pilot)
        row = await legend_panel(app, pilot, "C")
        row.name_in.value = "a crowd"
        row.cost_in.value = "2"
        row.opaque.value = "opaque"
        await settled(pilot)
        assert doc.data["legend"]["C"] == {"name": "a crowd", "tags": [], "cost": 2, "opaque": True}
        await paint(pilot, app.map_form.painter(), "C", (3, 3), (4, 3))
        assert sum(not c["blocks"] for c in app.map_form.painter().grid["cells"].values()) == stand  # walkable
        assert (
            app.map_form.painter().grid["cells"][(3, 3)]["opaque"]
            and app.map_form.painter().grid["cells"][(3, 3)]["cost"] == 2
        )
        await until(pilot, lambda: "a crowd: slow, cost 2; blocks sight" in str(app.stats_box().render()))
        row.cost_in.value = ""
        row.opaque.value = E.Select.NULL
        await settled(pilot)
        assert doc.data["legend"]["C"] == {"name": "a crowd", "tags": []}
        (await legend_panel(app, pilot, "#")).cost_in.value = "3"  # a blocking one with a cost: crossable
        await settled(pilot)
        assert app.map_form.painter().grid["cells"][(0, 0)]["cross"]
        await until(pilot, lambda: "crossable, cost 3" in str(app.stats_box().render()))

    drive(editor_app(data), test)


def test_giving_a_bench_cover(data):
    """The legend's cover: unset removes the key, low cover writes `"cover": 1` and nothing else; saved in the
    file's own layout. The summary and the cell's words say it."""
    path = data / "maps" / "park.json"
    before = path.read_bytes()

    async def test(app, pilot):
        doc = await open_map(app, pilot, "City Park")
        row = await legend_panel(app, pilot, "n")
        assert row.cover.value == 1
        row.cover.value = E.Select.NULL
        await settled(pilot)
        assert "cover" not in doc.data["legend"]["n"]
        row.cover.value = 1
        await settled(pilot)
        assert doc.data["legend"]["n"] == {
            "name": "a bench",
            "tags": [],
            "blocks": True,
            "cost": 2,
            "opaque": False,
            "tile": "bench",
            "cover": 1,
        }
        await until(pilot, lambda: "low cover" in str(app.stats_box().render()))
        await press(pilot, "ctrl+s")

    drive(editor_app(data), test)
    after = json.loads(path.read_text(encoding="utf-8"))
    assert after["legend"]["n"]["cover"] == 1 and after == json.loads(before)
    assert (
        MV.terrain_mark(
            R.load_map(str(path))["cells"][
                next((x, y) for y, r in enumerate(after["rows"]) for x, g in enumerate(r) if g == "n")
            ]
        )
        == " (climb 2, low cover)"
    )


def test_a_dark_attic(data):
    """terrain-slide-dark-soft: the map form's dark tick writes `"dark": true`, unticking removes the key; a dark
    map with no light gets the lint's warning."""
    path = data / "maps" / "arena.json"

    async def test(app, pilot):
        doc = await open_map(app, pilot, "Arena")
        dark = app.main.query_one("#map-dark", Checkbox)
        assert dark.value is False and "dark" not in doc.data
        dark.value = True
        await settled(pilot)
        assert doc.data["dark"] is True and doc.source.dirty
        await until(pilot, lambda: "nothing is lit" in str(app.main.query_one("#problems", Static).render()))
        await press(pilot, "ctrl+s")
        assert json.loads(path.read_text(encoding="utf-8"))["dark"] is True
        dark.value = False
        await settled(pilot)
        assert "dark" not in doc.data
        await press(pilot, "ctrl+s")
        assert "dark" not in json.loads(path.read_text(encoding="utf-8"))

    drive(editor_app(data), test)


def test_a_sliding_floor(data):
    """The legend's slide tick writes `"slide": true` (unticked: no key); soft picks 1 or 2 (unset: no key)."""
    path = data / "maps" / "park.json"

    async def test(app, pilot):
        doc = await open_map(app, pilot, "City Park")
        row = await legend_panel(app, pilot, "n")
        before = dict(doc.data["legend"]["n"])
        assert row.slide.value is False and row.soft.value is E.Select.NULL
        row.slide.value = True
        await settled(pilot)
        assert doc.data["legend"]["n"] == {**before, "slide": True}
        row.soft.value = 2
        await settled(pilot)
        assert doc.data["legend"]["n"] == {**before, "slide": True, "soft": 2}
        await press(pilot, "ctrl+s")
        saved = json.loads(path.read_text(encoding="utf-8"))["legend"]["n"]
        assert saved["slide"] is True and saved["soft"] == 2
        row.slide.value = False
        row.soft.value = E.Select.NULL
        await settled(pilot)
        assert doc.data["legend"]["n"] == before

    drive(editor_app(data), test)


def test_terrain_fields_untouched_are_kept(data):
    """Opening the bar and browsing its legend writes nothing back: cost, opaque and effects stay as loaded."""

    async def test(app, pilot):
        doc = await open_map(app, pilot, "The Bar")
        before = json.dumps(doc.data["legend"])
        assert (await legend_panel(app, pilot, "B")).cost_in.value == "3"
        assert (await legend_panel(app, pilot, "%")).opaque.value == "opaque"
        assert (await legend_panel(app, pilot, "W")).opaque.value == "clear"
        assert (await legend_panel(app, pilot, "#")).opaque.value is E.Select.NULL
        for g in doc.data["legend"]:
            (await legend_panel(app, pilot, g)).cost_in.focus()
            await settled(pilot)
        assert json.dumps(doc.data["legend"]) == before and not doc.source.dirty
        await until(pilot, lambda: "trips over a chair" in str(app.stats_box().render()))  # effects, in the summary

    drive(editor_app(data), test)


def test_removing_a_used_legend_entry(data):
    async def test(app, pilot):
        doc = await open_map(app, pilot, "Warehouse")
        crates = sum(r.count("C") for r in doc.data["rows"])
        assert crates
        await click(pilot, (await legend_panel(app, pilot, "C")).query_one(".ldel"))
        assert isinstance(app.screen, EH.ConfirmScreen)
        await click(pilot, "#no")
        assert "C" in doc.data["legend"] and not doc.source.dirty and app.map_form.panel().glyph == "C"
        app.map_form.remove_legend(app.map_form.panel())
        await settled(pilot)
        await click(pilot, "#yes")
        assert "C" not in doc.data["legend"] and not any("C" in r for r in doc.data["rows"])
        pal = app.main.query_one("#palette", E.OptionList)
        assert pal.get_option_at_index(pal.highlighted).id == "." and app.map_form.painter().glyph == "."
        assert app.map_form.panel().glyph == "." and app.map_form.panel().name_in.value == "the floor"

    drive(editor_app(data), test)


# --------------------------------------------------------------------------- the legend entry panel


def panel_widgets(panel) -> dict:
    """Every field of the legend panel, by what it edits."""
    return {
        "glyph": panel.g,
        "name": panel.name_in,
        "tags": panel.tags_in,
        "cost": panel.cost_in,
        "sight": panel.opaque,
        "cover": panel.cover,
        "blocks": panel.blocks,
        "hidden": panel.hidden,
        "tile": panel.tile,
        "effects": panel.more,
        "remove": panel.query_one(".ldel"),
        "between levels": panel.between,
    }


@pytest.mark.parametrize("size", [(200, 50), (80, 24)], ids=["200x50", "80x24"])
def test_every_legend_field_is_visible(data, size):
    """The bar's table highlighted in the palette: the panel shows its whole name and every field inside the
    palette box, at 200x50 and at 80x24, and each can take the focus."""

    async def test(app, pilot):
        await open_map(app, pilot, "The Bar")
        panel = await legend_panel(app, pilot, "T")
        assert panel.name_in.value == "a table"
        for what, w in panel_widgets(panel).items():  # each shown (the browser places them in the box)
            assert w.display, what
        for what, w in panel_widgets(panel).items():
            w.focus()
            await settled(pilot)
            assert app.focused is w, what

    drive(editor_app(data), test, size=size)


def test_the_eyedropper_shows_the_entry(data):
    async def test(app, pilot):
        doc = await open_map(app, pilot, "The Bar")
        p = app.map_form.painter()
        p.focus()
        p.cursor = next((x, y) for y, r in enumerate(doc.data["rows"]) for x, g in enumerate(r) if g == "T")
        await press(pilot, "e")
        pal, panel = app.main.query_one("#palette", E.OptionList), app.map_form.panel()
        await until(pilot, lambda: panel.glyph == "T")
        assert pal.get_option_at_index(pal.highlighted).id == "T"
        assert panel.name_in.value == "a table" and panel.g.value == "T"

    drive(editor_app(data), test)


def legend_kind(entry: dict) -> str:
    """The shape of a legend entry, as the legend browse samples them: a hidden trap, a feature with effects, a
    blocking one, an exit, or the rest."""
    if entry.get("hidden"):
        return "hidden"
    if entry.get("effects"):
        return "effects"
    if entry.get("blocks"):
        return "blocks"
    return "exit" if "exit" in (entry.get("tags") or []) else "other"


# every legend entry with --full: about 40 s on 16 local workers, 5x that
@pytest.mark.timeout(240)
def test_browsing_the_legend_changes_nothing(data, full):
    """Every glyph of every shipped map highlighted in turn, without an edit: no map is unsaved or changed.
    Without --full, a sample per map: the floor, the first glyph of each kind, and the first and the last."""

    async def test(app, pilot):
        for doc in app.maps:
            before = json.dumps(doc.data)
            await open_map(app, pilot, doc.name)
            legend = doc.data["legend"]
            glyphs = sample([g for g in legend if g != "."], lambda g: legend_kind(legend[g]), full)
            for g in ["."] + glyphs:
                await legend_panel(app, pilot, g)
            await settled(pilot)
            assert json.dumps(doc.data) == before and not doc.source.dirty and not doc.undo, doc.name
        assert not any(d.source.dirty for d in app.maps)

    drive(editor_app(data), test)


def test_plain_floor(data):
    write_map(
        data / "maps" / "bare.json",
        ["###", "#.#", "###"],
        {"#": {"name": "the wall", "tags": ["wall"], "blocks": True}},
        name="Bare",
    )

    async def test(app, pilot):
        await open_map(app, pilot, "Bare")
        panel = app.map_form.panel()
        await legend_panel(app, pilot, "#")
        assert panel.query_one("#legend-fields").display and not panel.note.display
        pal = app.main.query_one("#palette", E.OptionList)
        pal.highlighted = 0
        await until(pilot, lambda: panel.glyph is None)
        assert app.map_form.painter().glyph == "."
        assert "plain floor" in str(panel.note.render()) and panel.note.display
        assert not panel.query_one("#legend-fields").display

    drive(editor_app(data), test)


def test_undo_drops_the_shown_entry(data):
    """A new feature, shown in the panel, undone: the palette and the panel fall back to the floor."""

    async def test(app, pilot):
        doc = await open_map(app, pilot)
        app.map_form.add_legend()
        await settled(pilot)
        panel = app.map_form.panel()
        assert panel.glyph == "C"
        panel.name_in.focus()
        await press(pilot, "ctrl+z")
        assert "C" not in doc.data["legend"]
        pal = app.main.query_one("#palette", E.OptionList)
        await until(pilot, lambda: panel.glyph == ".")
        assert pal.get_option_at_index(pal.highlighted).id == "." and panel.name_in.value == "the floor"
        await press(pilot, "ctrl+y")  # back again: the panel stays where it is
        assert "C" in doc.data["legend"] and panel.glyph == "."

    drive(editor_app(data), test)


def test_palette_hints(data):
    """Each palette line: the glyph, its name, then what it does, dimmed and cut to the box."""

    async def test(app, pilot):
        await open_map(app, pilot, "The Bar")
        pal = app.main.query_one("#palette", E.OptionList)
        lines = {pal.get_option_at_index(i).id: pal.get_option_at_index(i).prompt for i in range(pal.option_count)}
        assert all(len(t.plain) <= EM.PALETTE_TEXT for t in lines.values())
        assert "B  the bar  crossable, cost 3" in lines["B"].plain
        assert lines["#"].plain.endswith("the wall  blocks")
        assert any(t.plain.endswith("…") for t in lines.values())  # a long one, cut
        dim = [str(s.style) for s in lines["B"].spans]
        assert "dim" in dim
        panel = await legend_panel(app, pilot, "T")
        panel.cost_in.value = "4"  # the hint follows an edit
        await until(pilot, lambda: "cost 4" in pal.get_option_at_index(pal.highlighted).prompt.plain)

    drive(editor_app(data), test)


def test_resize(data):
    async def test(app, pilot):
        doc = await open_map(app, pilot)
        w, h = app.main.query_one("#map-w", Input), app.main.query_one("#map-h", Input)
        w.value = "12"
        w.focus()
        await press(pilot, "enter")
        assert all(len(r) == 12 and r.endswith("..") for r in doc.data["rows"])
        assert app.map_form.painter().grid["w"] == 12
        h.focus()
        await settled(pilot)
        h.value = "8"  # the bottom wall and the door would go: asks first
        await press(pilot, "enter")
        assert isinstance(app.screen, EH.ConfirmScreen) and "loses 12 cells" in str(app.screen.question)
        await click(pilot, "#no")
        assert len(doc.data["rows"]) == 10 and h.value == "10"
        h.value = "8"
        app.map_form.apply_size()
        await settled(pilot)
        await click(pilot, "#yes")
        assert len(doc.data["rows"]) == 8 and app.map_form.painter().grid["h"] == 8
        h.value = "121"
        app.map_form.apply_size()
        assert len(doc.data["rows"]) == 8 and h.value == "8"

    drive(editor_app(data), test)


def test_new_map_saved(data):
    """editor, "New walled map": saved as data/maps/<uuid4>.json."""
    made = []

    async def test(app, pilot):
        await open_map(app, pilot)
        await press(pilot, "ctrl+n")
        assert isinstance(app.screen, EH.NewMapScreen)
        app.screen.query_one("#newmap-name", Input).value = "arena"  # taken (case doesn't matter)
        await click(pilot, "#newmap-create")
        assert "Another map is named 'arena'" in str(app.screen.query_one("#newmap-error", Static).render())
        app.screen.query_one("#newmap-name", Input).value = "Back Alley"
        app.screen.query_one("#newmap-w", Input).value = "12"
        app.screen.query_one("#newmap-h", Input).value = "8"
        app.screen.query_one("#newmap-create", E.Button).press()  # (a second click right away is a double click)
        await settled(pilot)
        doc = app.map
        made.append(doc.source.path)
        assert doc.name == "Back Alley" and doc.new and doc.source.dirty and not doc.source.path.exists()
        assert doc.source.path.parent == data / "maps" and FN.is_uuid_name(doc.source.path)
        assert tree_label(app, node_id(app, doc)) == "* Back Alley"
        await press(pilot, "ctrl+s")
        assert not doc.source.dirty and not doc.new

    drive(editor_app(data), test)
    target = made[0]
    assert not (data / "maps" / "back_alley.json").exists()
    grid = R.load_map(str(target))
    assert (grid["w"], grid["h"]) == (12, 8)
    assert all(grid["cells"][(x, y)]["blocks"] for x in range(12) for y in (0,))
    assert grid["cells"][(6, 7)]["tags"] == ["exit"] and grid["cells"][(0, 4)]["blocks"]
    data_ = json.loads(target.read_text(encoding="utf-8"))
    assert B.lint_map(data_)[0] == []
    assert target.read_text(encoding="utf-8") == E.map_json_compact(data_) + "\n"


def test_new_map_not_saved_is_not_written(data):
    async def test(app, pilot):
        await open_map(app, pilot)
        app.map_form.add_map(E.new_map_data("Yard", 6, 6, walls=False), data / "maps" / "yard.json")
        await settled(pilot)
        assert app.map.data["rows"] == ["......"] * 6 and list(app.map.data["legend"]) == ["."]
        await press(pilot, "ctrl+q")
        assert isinstance(app.screen, EH.ConfirmScreen) and "yard.json" in app.screen.question
        await click(pilot, "#yes")

    drive(editor_app(data), test)
    assert not (data / "maps" / "yard.json").exists()


def test_copy_map(data):
    async def test(app, pilot):
        arena = await open_map(app, pilot)
        await click(pilot, "#copy")
        doc = app.map
        assert doc is not arena and doc.name == "Arena copy" and doc.source.dirty
        assert doc.source.path.parent == data / "maps" and FN.is_uuid_name(doc.source.path)
        assert doc.data["rows"] == arena.data["rows"] and doc.data["legend"] == arena.data["legend"]
        assert doc.data["legend"] is not arena.data["legend"]
        assert "* Arena copy" in tree_labels(app, "group:map")
        app.map_form.select_map(arena)
        app.action_copy()  # the name is taken now: numbered; the file is another uuid
        await settled(pilot)
        assert app.map.name == "Arena copy 2" and FN.is_uuid_name(app.map.source.path)
        assert app.map.source.path != doc.source.path
        assert app.map.source.layout == "compact"

    drive(editor_app(data), test)


def test_map_saves_refused_on_errors(data):
    async def test(app, pilot):
        seen = notes(app)
        app.map_form.add_map(E.new_map_data("Box", 5, 5, walls=True), data / "maps" / "box.json")
        await settled(pilot)
        p = app.map_form.painter()
        p.glyph = "#"
        p.cursor = (0, 0)
        p.action_tool("fill")
        p.cursor = (4, 4)
        p.action_tool("fill")
        await settled(pilot)
        await press(pilot, "ctrl+s")
        assert any("the map has no cell to stand on" in m for m in seen) and not (data / "maps" / "box.json").exists()
        await until(
            pilot, lambda: "the map has no cell to stand on" in str(app.main.query_one("#problems", Static).render())
        )
        app.map.source.dirty = False  # out of the way
        await open_map(app, pilot)  # a ragged map from the JSON tab
        raw = json.loads(arena_file(data).read_text(encoding="utf-8"))
        raw["rows"][3] = raw["rows"][3][:-1]
        app.main.query_one("#json", E.TextArea).load_text(json.dumps(raw))
        app.apply_json()
        await settled(pilot)
        seen.clear()
        before = arena_file(data).read_bytes()
        await press(pilot, "ctrl+s")
        assert any("rows must all have the same length" in m for m in seen)
        assert arena_file(data).read_bytes() == before

    drive(editor_app(data), test)


def test_map_save_refused_for_a_numbered_feature(data):
    """A legend name with a digit would put a number in the narrator's summary: balance.lint_map() counts it as an
    error (map_name_errors()), so the editor won't save it."""

    async def test(app, pilot):
        seen = notes(app)
        await open_map(app, pilot)
        raw = json.loads(arena_file(data).read_text(encoding="utf-8"))
        raw["legend"]["T"] = {"name": "table 2", "tags": [], "blocks": True}
        raw["rows"][2] = "#T" + raw["rows"][2][2:]
        app.main.query_one("#json", E.TextArea).load_text(json.dumps(raw))
        app.apply_json()
        await settled(pilot)
        seen.clear()
        before = arena_file(data).read_bytes()
        await press(pilot, "ctrl+s")
        assert any("name 'table 2' has a digit" in m for m in seen), seen
        assert arena_file(data).read_bytes() == before

    drive(editor_app(data), test)


def test_map_warnings_dont_block_and_the_engine_sees_the_save(data):
    path = str(arena_file(data))
    sheet = data / "fighters" / "pete_rammer.json"
    sheet_before = sheet.read_bytes()

    async def test(app, pilot):
        assert not R.blocking(R.load_map(path), (4, 4))  # cached before the edit
        doc = await open_map(app, pilot)
        await paint(pilot, app.map_form.painter(), "#", (4, 9), (4, 4))
        await until(pilot, lambda: "warning: no exit" in str(app.main.query_one("#problems", Static).render()))
        await press(pilot, "ctrl+s")
        await until(pilot, lambda: not doc.source.dirty)

    drive(editor_app(data), test)
    grid = R.load_map(path)
    assert R.blocking(grid, (4, 4)) and R.blocking(grid, (4, 9))
    # nothing that refers to the map is touched: sheets, no fight.state, no fight.settings
    assert sheet.read_bytes() == sheet_before
    assert sorted(p.name for p in data.iterdir()) == [
        "campaigns",
        "common_actions",
        "common_creatures",
        "fighters",
        "logs",
        "maps",
        "objects",
        "refs",
        "scenarios",
        "tiles",
        "tournaments",
        "worlds",
    ]
    assert not list(mirror(data).iterdir()) and not list((data / "logs").iterdir())


def test_an_unsaved_map_tag_silences_the_action_lint(data):
    async def test(app, pilot):
        a = await pick(app, pilot, "jab")
        app.rows["requires.self_near"].query_one(Input).value = "ladder"
        await settled(pilot)
        assert any("no map has a feature tagged ladder" in w for w in app.records.problems(app.owner, a)[1])
        doc = await open_map(app, pilot)
        app.map_form.add_legend()
        await settled(pilot)
        (await legend_panel(app, pilot, "C")).tags_in.value = "ladder"
        await settled(pilot)
        assert doc.source.dirty
        assert not any("feature tagged" in w for w in app.records.problems(*find(app, "jab"))[1])

    drive(editor_app(data), test)


def test_the_hidden_checkbox(data):
    async def test(app, pilot):
        doc = await open_map(app, pilot)
        seen = notes(app)
        wall = await legend_panel(app, pilot, "#")
        wall.hidden.value = True  # a hidden wall would give itself away: refused
        await until(pilot, lambda: any("a hidden entry must look like floor" in m for m in seen))
        await until(pilot, lambda: not wall.hidden.value)
        assert "hidden" not in doc.data["legend"]["#"] and not doc.source.dirty
        door = await legend_panel(app, pilot, "D")
        door.hidden.value = True  # floor-like: fine (the lint then asks for an effect)
        await until(pilot, lambda: doc.data["legend"]["D"].get("hidden") is True)
        await until(
            pilot, lambda: "a hidden entry needs an effect" in str(app.main.query_one("#problems", Static).render())
        )
        door.hidden.value = False
        await until(pilot, lambda: "hidden" not in doc.data["legend"]["D"])

    drive(editor_app(data), test)


def test_the_author_sees_hidden_cells(data):
    async def test(app, pilot):
        await open_map(app, pilot, "The Bar")
        p = app.map_form.painter()
        await until(pilot, lambda: p.grid is not None)
        text = MV.map_text(p.grid, [], rows=mapdoc(app, "The Bar").data["rows"])  # what the painter draws
        assert text.plain.split("\n")[1][40:42] == "pp"  # the plate at 20,1, with its glyph
        at = len(text.plain.split("\n")[0]) + 1 + 40
        assert [str(s.style) for s in text.spans if s.start <= at < s.end] == [MV.HIDDEN_STYLE]  # dimmed
        assert app.tileset["name"] == "dark"  # the default theme is dark
        assert str(p.render()).split("\n")[1][40:42] == "× "  # the painter: the plate's own tile, dimmed
        drawn = MV.map_text(p.grid, [], rows=mapdoc(app, "The Bar").data["rows"], tileset=app.tileset)
        assert drawn.plain.split("\n")[1][40:42] == "× "
        assert [str(s.style) for s in drawn.spans if s.start <= at < s.end] == [MV.HIDDEN_STYLE]
        assert "1 hidden" in str(app.main.query_one("#stats", Static).render())

    drive(editor_app(data), test)


def test_the_tile_picker_writes_and_removes_tile(data):
    """The warehouse's crates drawn as wooden tables: the picker writes `tile`, the painter draws it, the summary
    says so, ctrl+s saves it; back to "(default: crate)" removes the key (the warehouse names crate itself, so
    the default the rules give it is the wall's, stone_wall)."""

    async def test(app, pilot):
        doc = await open_map(app, pilot, "Warehouse")
        p = app.map_form.painter()
        cell = next(c for c, e in p.grid["cells"].items() if e["name"] == "a stack of crates")
        row = await legend_panel(app, pilot, "C")
        assert row.tile.value == "crate" and row.tile.prompt == "(default: stone_wall)"
        assert [v for _, v in row.tile._options if v is not Select.NULL] == list(app.tileset["tiles"])
        row.tile.value = "wood_table"
        await settled(pilot)
        assert doc.data["legend"]["C"]["tile"] == "wood_table" and doc.source.dirty
        drawn = MV.map_text(p.grid, [], rows=doc.data["rows"], tileset=app.tileset)
        lines = drawn.plain.split("\n")
        assert lines[cell[1]][2 * cell[0] : 2 * cell[0] + 2] == "▬▬"
        assert MV.tile_of(p.grid, cell, app.tileset, "C", shown=False)[0] == "wood_table"
        await until(pilot, lambda: "a stack of crates: wood_table (named)" in str(app.stats_box().render()))
        await press(pilot, "ctrl+s")
        saved = json.loads((data / "maps" / "warehouse.json").read_text(encoding="utf-8"))
        assert saved["legend"]["C"]["tile"] == "wood_table"
        row.tile.value = Select.NULL  # "(default: stone_wall)"
        await settled(pilot)
        assert "tile" not in doc.data["legend"]["C"]
        assert MV.tile_of(p.grid, cell, app.tileset, "C", shown=False)[0] == "stone_wall"
        await until(pilot, lambda: "a stack of crates: stone_wall (default)" in str(app.stats_box().render()))
        app.map_form.action_map_undo()
        await settled(pilot)
        assert doc.data["legend"]["C"]["tile"] == "wood_table"  # one undo step

    drive(editor_app(data), test)


def test_a_missing_tile_is_a_warning(data):
    async def test(app, pilot):
        doc = await open_map(app, pilot, "Arena")
        doc.data["legend"]["D"]["tile"] = "portcullis"
        app.map_form.map_changed(now=True)
        await settled(pilot)
        problems = str(app.main.query_one("#problems", Static).render())
        assert "tile 'portcullis' isn't in the dark tileset: drawn as its default" in problems

    drive(editor_app(data), test)


def test_the_painter_follows_tiles(data):
    async def test(app, pilot):
        await open_map(app, pilot, "Arena")
        assert app.tileset["name"] == "light"
        assert "╔═" in str(app.map_form.painter().render())

    async def ascii_(app, pilot):
        await open_map(app, pilot, "Arena")
        assert app.tileset["name"] == "ascii" and "##" in str(app.map_form.painter().render())

    app = editor_app(data)
    app.theme = "textual-light"
    drive(app, test)
    drive(editor_app(data, tiles="ascii"), ascii_)


# --------------------------------------------------------------------------- scenarios


def scndoc(app, name):
    return next(s for s in app.scenarios if s.name == name)


async def open_scenario(app, pilot, name="Dogs in the Alley"):
    doc = scndoc(app, name)
    app.scenario_form.select_scenario(doc)
    await settled(pilot)
    return doc


async def placer_at(app, pilot, cell):
    """The placer focused, its cursor on `cell`."""
    p = app.scenario_form.placer()
    p.focus()
    await settled(pilot)
    p.cursor = cell
    p.draw()
    return p


async def select_entry(app, pilot, kind, *index):
    """Highlight an entry of the placer's list: (kind, i), or ("wave_fighters", wave, i)."""
    ol = app.main.query_one("#entries", E.OptionList)
    oid = ":".join(map(str, (kind, *index)))
    ol.highlighted = [ol.get_option_at_index(j).id for j in range(ol.option_count)].index(oid)
    await until(pilot, lambda: app.entry == (kind, *index))
    await settled(pilot)


async def pick_option(pilot, screen, oid):
    ol = screen.query_one("#picklist", E.OptionList)
    ol.highlighted = [ol.get_option_at_index(j).id for j in range(ol.option_count)].index(oid)
    await settled(pilot)
    await press(pilot, "enter")


def problems_text(app) -> str:
    return str(app.main.query_one("#problems", Static).render())


def test_scenarios_in_the_tree(data):
    scn = data / "scenarios"
    (scn / "broken.json").write_text(
        json.dumps({"name": "Broken", "map": "alley.json", "fighters": [{"at": [1, 1]}]}), encoding="utf-8"
    )
    (scn / "list.json").write_text("[1, 2]", encoding="utf-8")

    async def test(app, pilot):
        assert tree_labels(app, "group:scenario") == [
            "Bar Brawl",
            "Broken",
            "Death Match",
            "Dogs in the Alley",
            "Loft Brawl",
            "Road Ambush",
            "Tournament Duel",
            "Tournament Teams",
            "Wolves in the Park",
        ]
        assert app.skipped_scenarios == ["list.json"]
        assert app.scenario_form.scenario_problems(scndoc(app, "Broken"))[0] == [
            "fighters: an entry needs a 'sheet' or a 'creature'"
        ]
        for name in ("Death Match", "Dogs in the Alley", "Wolves in the Park"):
            assert app.scenario_form.scenario_problems(scndoc(app, name)) == ([], [])
        await tree_to(app, pilot, node_id(app, scndoc(app, "Dogs in the Alley")))
        await until(pilot, lambda: app.mode == "scenario")
        await settled(pilot)
        assert app.main.query_one("#forms", E.ContentSwitcher).current == "form-scenario"
        assert not any(m.display for m in app.main.query(".matchup"))
        assert app.main.query_one("#scn-name", Input).value == "Dogs in the Alley"
        assert app.main.query_one("#scn-map", Select).value == "alley.json"
        assert app.main.query_one("#scn-briefing", E.TextArea).text.startswith("Three guard dogs")
        ol = app.main.query_one("#entries", E.OptionList)
        assert [str(ol.get_option_at_index(i).prompt) for i in range(ol.option_count)] == [
            "Preset: Guard dog 1 (dogs, AI) 29,4",
            "Preset: Guard dog 2 (dogs, AI) 28,5",
            "Preset: Guard dog 3 (dogs, AI) 29,6",
            "Slot S1: First in (players) zone 1,3–3,5",
            "Slot S2: Second in (players) zone 1,3–3,5",
            "Object: iron pipe 6,6",
            "Object: brick 10,9",
            'Objective 1: players: escape, 1 out  "one of them got away"',
            'Objective 2: players: defeat every enemy  "the dogs are done"',
            'Objective 3: dogs: last side standing  "the alley is theirs"',
            'Wave 1: round 4  "A fourth dog slips out of the back door."',
            "Wave 1: Guard dog 4 (dogs, AI) 11,10",
        ]
        p = app.scenario_form.placer()
        await until(pilot, lambda: "G1" in str(p.render()) and "G3" in str(p.render()))
        assert sorted(s["name"] for s in p.stubs) == ["Guard dog 1", "Guard dog 2", "Guard dog 3"]
        assert p.zones == {(x, y) for x in range(1, 4) for y in range(3, 6)} - {(0, 0)}
        assert "no problems" in problems_text(app)
        summary = str(app.main.query_one("#stats", Static).render())
        assert "players 1,3–3,5: 9 free cells for 2 slots (S1, S2)" in summary
        assert "iron pipe 6,6" in summary
        assert 'players: escape, 1 out  "one of them got away"' in summary
        assert 'dogs: last side standing  "the alley is theirs"' in summary
        assert 'round 4: guard_dog  "A fourth dog slips out of the back door."' in summary
        await open_scenario(app, pilot, "Death Match")
        assert {s["name"]: R.st(s)["position"] for s in p.stubs} == {
            "Blade trap 1": [12, 9],
            "Blade trap 2": [17, 10],
            "S1": [14, 1],
            "S2": [15, 18],
        }
        await open_scenario(app, pilot, "Broken")
        assert "an entry needs a 'sheet' or a 'creature'" in problems_text(app)

    drive(editor_app(data), test)


def entry_kind(doc, sel: tuple):
    """The shape of a scenario entry, as the scenario browse samples them: its list, and an objective's type."""
    if sel[0] == "objectives":
        return sel[0], doc.data["objectives"][sel[1]].get("type")
    return sel[0]


# every scenario with --full: about 27 s on 16 local workers, 5x that
@pytest.mark.timeout(180)
def test_browsing_every_scenario_changes_nothing(data, full):
    """Without --full, a sample per scenario: the first entry of each list (each objective type), and the first and
    the last."""

    async def test(app, pilot):
        for doc in app.scenarios:
            before = json.dumps(doc.data)
            app.scenario_form.select_scenario(doc)
            await settled(pilot)
            sels = sample(app.scenario_form.entry_sels(doc), lambda sel: entry_kind(doc, sel), full)
            for sel in sels:  # presets, slots, objects, objectives, waves and their fighters
                await select_entry(app, pilot, *sel)
            assert json.dumps(doc.data) == before, doc.name
        assert not any(d.source.dirty for d in app.scenarios)

    drive(editor_app(data), test)


def test_adding_a_preset_a_slot_and_an_object(data):
    async def test(app, pilot):
        doc = await open_scenario(app, pilot)
        await placer_at(app, pilot, (22, 4))
        await press(pilot, "f")
        assert isinstance(app.screen, E.PresetPickScreen)
        await pick_option(pilot, app.screen, "creature:guard_dog")
        assert doc.data["fighters"][-1] == {"creature": "guard_dog", "at": [22, 4]}
        assert app.entry == ("fighters", 3) and doc.source.dirty
        p = app.scenario_form.placer()
        assert ("Guard dog 4", None, {"hp": 1, "max_hp": 1, "conditions": {}, "position": [22, 4]}) in [
            (s["name"], s["side"], R.st(s)) for s in p.stubs
        ]  # a stand-in's id: its place
        assert "G4" in str(p.render())
        await select_entry(app, pilot, "slots", 0)
        p.focus()
        await settled(pilot)
        p.cursor = (20, 6)
        await press(pilot, "s")  # on the selected slot's side
        assert doc.data["slots"][-1] == {"label": "Slot 3", "side": "players", "at": [20, 6]}
        p.cursor = (21, 6)
        await press(pilot, "o")
        assert isinstance(app.screen, E.ObjectPickScreen)
        await pick_option(pilot, app.screen, "object:wrench")
        assert doc.data["objects"][-1] == {"name": "wrench", "at": [21, 6]}
        assert any(o["at"] == [21, 6] for o in p.objects)
        await press(pilot, "f")  # Esc on the picker adds nothing
        await press(pilot, "escape")
        assert len(doc.data["fighters"]) == 4
        await until(pilot, lambda: "no problems" in problems_text(app))
        # a sheet: written relative to the folder holding the fighters folder
        p.cursor = (24, 8)
        await press(pilot, "f")
        await pick_option(pilot, app.screen, f"sheet:{data / 'fighters' / 'pete_rammer.json'}")
        assert doc.data["fighters"][-1] == {"sheet": "fighters/pete_rammer.json", "at": [24, 8]}
        assert app.scenario_form.entry_names(doc)[("fighters", 4)] == "Pete Rammer"
        await until(pilot, lambda: "no problems" in problems_text(app))

    drive(editor_app(data), test)


def test_moving_entries_and_refusals(data):
    async def test(app, pilot):
        seen = notes(app)
        doc = await open_scenario(app, pilot)
        await select_entry(app, pilot, "fighters", 0)
        before = copy_of(doc.data)
        await placer_at(app, pilot, (0, 0))
        await press(pilot, "enter")
        assert doc.data == before and not doc.source.dirty
        assert any("Guard dog 1: cell 0,0 blocks (the wall)" in m for m in seen)
        app.scenario_form.placer().cursor = (28, 5)  # Guard dog 2's cell
        await press(pilot, "enter")
        assert doc.data == before and any("Guard dog 2 and Guard dog 1 share cell 28,5" in m for m in seen)
        app.scenario_form.placer().cursor = (25, 5)
        await press(pilot, "enter")
        assert doc.data["fighters"][0]["at"] == [25, 5] and doc.source.dirty
        await select_entry(app, pilot, "objects", 0)  # an object may lie under a fighter
        app.scenario_form.placer().focus()
        await settled(pilot)
        app.scenario_form.placer().cursor = (28, 5)
        await press(pilot, "enter")
        assert doc.data["objects"][0] == {"name": "iron pipe", "at": [28, 5]}
        await select_entry(app, pilot, "slots", 1)  # a slot with a zone moved to a cell loses the zone
        app.scenario_form.placer().focus()
        await settled(pilot)
        app.scenario_form.placer().cursor = (6, 4)
        await press(pilot, "enter")
        assert doc.data["slots"][1] == {"label": "Second in", "side": "players", "at": [6, 4]}

    drive(editor_app(data), test)


def copy_of(d):
    return json.loads(json.dumps(d))


def test_zones_clear_delete_and_undo(data):
    async def test(app, pilot):
        seen = notes(app)
        doc = await open_scenario(app, pilot)
        doc.data["slots"][1] = {"label": "Second in", "side": "players", "at": [6, 4]}
        app.scenario_form.select_scenario(doc)
        await select_entry(app, pilot, "slots", 0)
        p = await placer_at(app, pilot, (1, 3))
        await press(pilot, "z")
        assert p.zoning
        await press(pilot, "enter")
        assert p.anchor == (1, 3)
        p.cursor = (4, 6)
        p.draw()
        assert len(p.zone_preview()) == 16
        await press(pilot, "enter")
        assert not p.zoning
        assert doc.data["slots"] == [
            {"label": "First in", "side": "players", "zone": [1, 3, 4, 6]},
            {"label": "Second in", "side": "players", "zone": [1, 3, 4, 6]},
        ]
        await press(pilot, "z")  # Esc cancels a zone
        await press(pilot, "escape")
        assert not p.zoning and doc.data["slots"][0]["zone"] == [1, 3, 4, 6]
        await press(pilot, "c")
        assert doc.data["slots"][0] == {"label": "First in", "side": "players"}
        await press(pilot, "ctrl+z")
        assert doc.data["slots"][0]["zone"] == [1, 3, 4, 6]
        await press(pilot, "ctrl+y")
        assert "zone" not in doc.data["slots"][0]
        # no side: no zone
        app.main.query_one("#ent-side", Input).value = ""
        await until(pilot, lambda: "side" not in doc.data["slots"][0])
        p.focus()
        await settled(pilot)
        await press(pilot, "z")
        assert not p.zoning and any("slot 'First in': a zone needs a side" in m for m in seen)
        # delete an object, undo, redo
        await select_entry(app, pilot, "objects", 1)
        p.focus()
        await settled(pilot)
        await press(pilot, "delete")
        assert [o["name"] for o in doc.data["objects"]] == ["iron pipe"]
        await press(pilot, "ctrl+z")
        assert [o["name"] for o in doc.data["objects"]] == ["iron pipe", "brick"]
        await press(pilot, "ctrl+y")
        assert [o["name"] for o in doc.data["objects"]] == ["iron pipe"]

    drive(editor_app(data), test)


def test_an_undone_edit_isnt_unsaved(data):
    async def test(app, pilot):
        doc = await open_scenario(app, pilot)
        before = copy_of(doc.data)
        await placer_at(app, pilot, (20, 8))
        await press(pilot, "o")
        await pick_option(pilot, app.screen, "object:brick")
        assert doc.source.dirty and tree_label(app, node_id(app, doc)) == "* Dogs in the Alley"
        app.scenario_form.placer().focus()
        await settled(pilot)
        await press(pilot, "ctrl+z")
        assert doc.data == before and not doc.source.dirty
        assert tree_label(app, node_id(app, doc)) == "Dogs in the Alley" and app.title == "Brawl editor"

    drive(editor_app(data), test)


def test_entry_fields(data):
    async def test(app, pilot):
        doc = await open_scenario(app, pilot)
        await select_entry(app, pilot, "fighters", 1)
        assert app.main.query_one("#ent-side", Input).value == "dogs"
        assert app.main.query_one("#ent-auto", Checkbox).value is True
        assert not app.main.query_one("#ent-label-line").display
        app.main.query_one("#ent-auto", Checkbox).value = False
        await until(pilot, lambda: doc.data["fighters"][1].get("auto") is False)
        app.main.query_one("#ent-auto", Checkbox).value = True  # back to the default: removed
        await until(pilot, lambda: "auto" not in doc.data["fighters"][1])
        app.main.query_one("#ent-lethal", Select).value = "dead"
        await until(pilot, lambda: doc.data["fighters"][1].get("lethality") == "dead")
        app.main.query_one("#ent-side", Input).value = "pound"
        await until(pilot, lambda: doc.data["fighters"][1].get("side") == "pound")
        await select_entry(app, pilot, "slots", 0)
        assert app.main.query_one("#ent-label-line").display
        assert app.main.query_one("#ent-auto", Checkbox).value is False
        app.main.query_one("#ent-label", Input).value = "Lead"
        await until(pilot, lambda: doc.data["slots"][0]["label"] == "Lead")
        app.main.query_one("#ent-auto", Checkbox).value = True
        await until(pilot, lambda: doc.data["slots"][0].get("auto") is True)
        await select_entry(app, pilot, "objects", 0)
        assert not app.main.query_one("#ent-side-line").display
        # header fields
        app.main.query_one("#scn-name", Input).value = "Dogs at Night"
        await until(pilot, lambda: doc.data["name"] == "Dogs at Night")
        assert tree_label(app, node_id(app, doc)) == "* Dogs at Night"
        app.main.query_one("#scn-tags", Input).value = "blinding"
        await until(pilot, lambda: doc.data["tags"] == ["blinding"])
        app.main.query_one("#scn-briefing", E.TextArea).load_text("")
        await until(pilot, lambda: "briefing" not in doc.data)
        app.main.query_one("#scn-map", Select).value = "pit_arena.json"
        await until(pilot, lambda: doc.data["map"] == "pit_arena.json")
        await until(
            pilot, lambda: app.scenario_form.placer().grid is not None and app.scenario_form.placer().grid["w"] == 30
        )
        await until(pilot, lambda: "blocks" in problems_text(app))  # the dogs stand on the pit's walls now

    drive(editor_app(data), test)


def test_an_unsaved_map_edit_counts_and_errors_block_the_save(data):
    before = (data / "scenarios" / "dogs_in_the_alley.json").read_bytes()
    alley_before = (data / "maps" / "alley.json").read_bytes()

    async def test(app, pilot):
        seen = notes(app)
        doc = await open_scenario(app, pilot)
        await placer_at(app, pilot, (22, 4))
        await press(pilot, "f")
        await pick_option(pilot, app.screen, "creature:guard_dog")
        await open_map(app, pilot, "Night Alley")
        await paint(pilot, app.map_form.painter(), "#", (22, 4))
        await open_scenario(app, pilot)
        assert "error: Guard dog 4: cell 22,4 blocks (the wall)" in problems_text(app)
        assert app.scenario_form.scenario_problems(doc)[0] == ["Guard dog 4: cell 22,4 blocks (the wall)"]
        await press(pilot, "ctrl+s")
        assert any("Dogs in the Alley: Guard dog 4: cell 22,4 blocks (the wall)" in m for m in seen)
        assert doc.source.dirty

    drive(editor_app(data), test)
    assert (data / "scenarios" / "dogs_in_the_alley.json").read_bytes() == before
    assert (data / "maps" / "alley.json").read_bytes() == alley_before


@pytest.mark.parametrize("newline", ["\n", "\r\n"], ids=["lf", "crlf"])
def test_scenario_round_trip(data, newline):
    for f in (data / "scenarios").glob("*.json"):
        f.write_bytes(f.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", newline.encode()))
    before = {f.name: f.read_bytes() for f in (data / "scenarios").glob("*.json")}

    async def test(app, pilot):
        assert {d.source.layout for d in app.scenarios} == {"compact"}
        for d in app.scenarios:
            d.source.dirty = True
        await press(pilot, "ctrl+s")
        assert not any(d.source.dirty for d in app.scenarios)

    drive(editor_app(data), test)
    assert {f.name: f.read_bytes() for f in (data / "scenarios").glob("*.json")} == before


def test_new_and_copied_scenarios(data):
    """editor, "A new scenario": ctrl+s writes data/scenarios/<uuid4>.json; a copy gets its own uuid file."""
    made = []

    async def test(app, pilot):
        seen = notes(app)
        await open_scenario(app, pilot)
        await press(pilot, "ctrl+n")
        assert isinstance(app.screen, E.NewScenarioScreen)
        await click(pilot, "#newscn-create")
        assert "A scenario needs a name." in str(app.screen.query_one("#newscn-error", Static).render())
        app.screen.query_one("#newscn-name", Input).value = "death match"
        app.screen.query_one("#newscn-create", E.Button).press()
        await settled(pilot)
        assert "Another scenario is named 'death match'." in str(app.screen.query_one("#newscn-error", Static).render())
        app.screen.query_one("#newscn-name", Input).value = "Rooftop"
        sel = app.screen.query_one("#newscn-map", Select)
        sel.value = next(v for label, v in app.screen.maps if label == "The Bar")
        await settled(pilot)
        app.screen.query_one("#newscn-create", E.Button).press()
        await settled(pilot)
        doc = app.scenario
        target = doc.source.path
        made.append(target)
        assert target.parent == data / "scenarios" and FN.is_uuid_name(target)
        assert doc.name == "Rooftop" and doc.new and doc.source.dirty and not target.exists()
        assert doc.data == {
            "name": "Rooftop",
            "map": "bar.json",
            "tags": [],
            "fighters": [],
            "objects": [],
            "slots": [],
        }
        assert "* Rooftop" in tree_labels(app, "group:scenario")
        await until(pilot, lambda: B.TOO_FEW in problems_text(app))
        await press(pilot, "ctrl+s")  # nobody in it yet: refused
        assert not target.exists() and any(B.TOO_FEW in m for m in seen)
        p = await placer_at(app, pilot, (4, 8))
        await press(pilot, "s")
        p.cursor = (8, 8)
        await press(pilot, "s")
        await press(pilot, "ctrl+s")
        assert target.exists() and not doc.new and not doc.source.dirty
        # copy
        dogs = await open_scenario(app, pilot)
        await click(pilot, "#copy")
        cp = app.scenario
        assert cp is not dogs and cp.name == "Dogs in the Alley copy" and cp.source.dirty
        assert FN.is_uuid_name(cp.source.path) and cp.source.path != target and cp.source.layout == "compact"
        made.append(cp.source.path)
        assert cp.data["fighters"] == dogs.data["fighters"] and cp.data["fighters"] is not dogs.data["fighters"]
        app.scenario_form.select_scenario(dogs)
        app.action_copy()
        await settled(pilot)
        assert app.scenario.name == "Dogs in the Alley copy 2"
        assert FN.is_uuid_name(app.scenario.source.path) and app.scenario.source.path not in made

    drive(editor_app(data), test)
    target = made[0]
    saved = json.loads(target.read_text(encoding="utf-8"))
    assert saved == {
        "name": "Rooftop",
        "map": "bar.json",
        "tags": [],
        "fighters": [],
        "objects": [],
        "slots": [{"label": "Slot 1", "at": [4, 8]}, {"label": "Slot 2", "at": [8, 8]}],
    }
    assert target.read_text(encoding="utf-8") == E.scenario_json_compact(saved) + "\n"
    assert B.lint_scenario(saved, target) == ([], [])
    assert not made[1].exists()  # quit without saving the copies


def test_scenario_json_tab_and_quit_prompt(data):
    async def test(app, pilot):
        doc = await open_scenario(app, pilot)
        raw = json.loads(app.main.query_one("#json", E.TextArea).text)
        assert raw == doc.data
        raw["objects"] = []
        app.main.query_one("#json", E.TextArea).load_text(json.dumps(raw))
        app.apply_json()
        await settled(pilot)
        assert doc.data["objects"] == [] and doc.source.dirty
        assert (
            not app.main.query_one("#entries", E.OptionList)
            .get_option_at_index(app.main.query_one("#entries", E.OptionList).option_count - 1)
            .id.startswith("objects")
        )
        app.scenario_form.placer().focus()
        await settled(pilot)
        await press(pilot, "ctrl+z")  # one step
        assert len(doc.data["objects"]) == 2 and not doc.source.dirty
        await press(pilot, "ctrl+y")
        await press(pilot, "ctrl+q")
        assert isinstance(app.screen, EH.ConfirmScreen) and "dogs_in_the_alley.json" in app.screen.question
        await click(pilot, "#yes")

    before = (data / "scenarios" / "dogs_in_the_alley.json").read_bytes()
    drive(editor_app(data), test)
    assert (data / "scenarios" / "dogs_in_the_alley.json").read_bytes() == before


def test_renamed_sheets_and_gone_creatures(data):
    """Scenarios name sheets by file and creatures by id: a rename in the editor keeps them working; an id that's
    gone is a lint error."""
    (data / "scenarios" / "pete.json").write_text(
        json.dumps(
            {
                "name": "Pete's Night",
                "map": "arena.json",
                "fighters": [{"sheet": "fighters/pete_rammer.json", "at": [2, 2]}, {"creature": "wolf", "at": [6, 6]}],
                "slots": [{"label": "You", "at": [4, 4]}],
            }
        ),
        encoding="utf-8",
    )

    async def test(app, pilot):
        doc = scndoc(app, "Pete's Night")
        assert app.scenario_form.scenario_problems(doc) == ([], [])
        pete = next(o for o in app.owners if o.scope == "sheet")
        app.select_char(pete)
        await settled(pilot)
        app.char_rows["sheet"]["name"].query_one(Input).value = "Pete the Ram"
        await until(pilot, lambda: pete.source.data["name"] == "Pete the Ram")
        assert app.scenario_form.scenario_problems(doc) == ([], [])
        await open_scenario(app, pilot, "Pete's Night")
        assert app.scenario_form.entry_names(doc)[("fighters", 0)] == "Pete the Ram"
        wolf = next(o for o in app.owners if o.scope == "creature" and o.creature.get("id") == "wolf")
        wolf.creature["id"] = "grey_wolf"
        assert "fighters: unknown creature 'wolf'" in app.scenario_form.scenario_problems(doc)[0]

    drive(editor_app(data), test)


def test_objective_and_wave_lines():
    """The scenario summary's objectives and waves, in words; malformed entries said, not raised."""
    data = {"fighters": [{"side": "dogs"}], "slots": [{"side": "players"}, {}]}
    assert E.objective_lines(data) == ["none: last side standing wins (dogs, players)"]
    assert E.wave_lines(data) == ["none"]
    data["objectives"] = [
        {"type": "survive", "side": "players", "rounds": 8},
        {"type": "protect", "side": "players", "who": ["witness"]},
        {"type": "defeat", "side": "players"},
        {"type": "take", "side": "p", "object": "brick"},
        {"type": "reach", "side": "p", "zone": [1, 2, 3, 4]},
        "junk",
    ]
    assert E.objective_lines(data) == [
        "players: survive 8 rounds",
        "players: protect witness (or lose)",
        "players: defeat every enemy",
        "p: take the brick",
        "p: reach [1, 2, 3, 4]",
        "'junk' (not an objective)",
    ]
    data["waves"] = [
        {
            "when": {"entered": [1, 1, 2, 2], "side": "players"},
            "message": "Sirens.",
            "fighters": [{"creature": "wolf"}, {"sheet": "cop.json"}],
        },
        {"when": {"down": "dogs", "count": 2}, "message": "m", "fighters": []},
        3,
    ]
    assert E.wave_lines(data) == [
        'players enter [1, 1, 2, 2]: wolf, cop.json  "Sirens."',
        '2 of dogs down: nobody  "m"',
        "3 (not a wave)",
    ]


# --------------------------------------------------------------------------- party-and-scenario-rating: the scenario
# form's difficulty panel and the strength panel's roster line and pack figure


@pytest.fixture
def quick_ratings(monkeypatch):
    """Few runs: one playout a rung, a batch of two, one duel a roster member, two skirmishes a pack group."""
    from fights.engine import difficulty as DF

    monkeypatch.setattr(DF, "SCENARIO_RUNS", 1)
    monkeypatch.setattr(DF, "RUNS", 2)
    monkeypatch.setattr(DF, "BATCH", 2)
    monkeypatch.setattr(DF, "PACK_SKIRMISHES", 2)
    monkeypatch.setattr(RT, "ROSTER_DUELS", 1)


def all_fighters(data: Path) -> None:
    """Every fixture fighter in the editor's fighters folder."""
    for f in (paths.DATA / "fighters").glob("*.json"):
        shutil.copy(f, data / "fighters" / f.name)


def panel(app) -> str:
    return str(app.main.query_one("#stats", Static).render())


def test_the_scenario_level_appears(data, scenario_rating, quick_ratings):
    async def test(app, pilot):
        app.scenario_form.select_scenario(scndoc(app, "Wolves in the Park"))  # no settled(): the worker runs
        level = await until(pilot, lambda: app.scenario_form.rating.shown.get("level"), timeout=90, what="the level")
        assert level["size"] == 3 and level["low"] <= level["level"] <= level["high"] and level["rungs"]
        assert "for 3" in panel(app) and "Difficulty" in panel(app)

    drive(editor_app(data), test)


def test_a_scenario_rated_for_a_party(data, scenario_rating, quick_ratings):
    all_fighters(data)

    async def test(app, pilot):
        app.scenario_form.select_scenario(scndoc(app, "Dogs in the Alley"))  # no settled(): the rating's worker runs
        app.main.query_one("#scn-ratefor", Input).value = "Aida Grassi, Zoie Ross"
        d = await until(
            pilot, lambda: app.scenario_form.rating.shown.get("difficulty"), timeout=90, what="the difficulty"
        )
        assert d["runs"] == 2 and d["band"] in ("trivial", "easy", "hard", "deadly")  # the first batch
        names = [f["name"] for f in d["fighters"]]
        assert names[:2] == ["Aida Grassi", "Zoie Ross"] and {"Guard dog 1", "Guard dog 2", "Guard dog 3"} <= set(names)
        text = panel(app)
        assert "For Aida Grassi, Zoie Ross" in text and "Guard dog 1" in text and d["band"] in text
        assert "rate for" not in json.dumps(app.scenario.data).lower()  # not saved in the scenario

    drive(editor_app(data), test)


def test_rated_for_nobody_by_that_name(data, scenario_rating, quick_ratings, monkeypatch):
    from fights.engine import difficulty as DF

    monkeypatch.setattr(DF, "scenario_level", lambda *a, **kw: {"error": "skipped"})  # the level isn't the point

    async def test(app, pilot):
        app.scenario_form.select_scenario(scndoc(app, "Dogs in the Alley"))  # no settled(): the rating's worker runs
        app.main.query_one("#scn-ratefor", Input).value = "Nobody Atall"
        await until(pilot, lambda: "Rate for: no fighter named Nobody Atall" in panel(app), timeout=30)
        assert app.scenario_form.rating.shown.get("difficulty") is None

    drive(editor_app(data), test)


def test_a_creatures_pack(data, rating, quick_ratings):
    async def test(app, pilot):
        app.select_char(owner(app, "creature", "Rat"))
        await until(pilot, lambda: (app.last_rating or {}).get("pack"), timeout=90, what="the pack figure")
        assert "Pack" in panel(app) and "level-5 person" in panel(app)

    drive(editor_app(data), test)


def test_a_sheets_roster_line(data, rating, quick_ratings):
    all_fighters(data)
    others = len(list((data / "fighters").glob("*.json"))) - 1

    async def test(app, pilot):
        app.select_char(owner(app, "sheet", "Aida Grassi"))
        ro = await until(pilot, lambda: (app.last_rating or {}).get("roster"), timeout=120, what="the roster line")
        assert ro["of"] == others and 0 <= ro["beats"] <= others
        assert f"of {others}" in panel(app) and "Roster" in panel(app)

    drive(editor_app(data), test)
