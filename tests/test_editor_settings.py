"""The editor in a setting (the settings change's editor, data-validation and data-file-names scenarios).

The editor runs on a copy of tests/fixtures/settings/ (base, and child extending it), the active setting chosen as a
program chooses it, with the skill's mirror folders in tmp_path."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
from test_editor import drive, fewer_sims, find, open_map, pick  # noqa: F401  (fewer_sims: autouse)
from test_editor_records import ask, tree_to
from test_settings import ARENA, TREE, base_jab, child_actions
from textual.widgets import Input

from fights import editor as E
from fights.engine import filenames as FN
from fights.engine import paths
from fights.engine import resolve as R
from fights.engine import settings as SET
from fights.engine import tilesets as TS
from fight_harness import click, press, settled, until
import editor_harness as EH
from editor_harness import editor_app


@pytest.fixture
def tree(tmp_path, monkeypatch) -> Path:
    """A copy of the settings fixture as the data root, with empty mirror folders and logs."""
    root = tmp_path / "data"
    shutil.copytree(TREE, root)
    monkeypatch.setattr(paths, "DATA", root)
    monkeypatch.delenv(SET.ENV, raising=False)
    (tmp_path / "refs" / "common_actions").mkdir(parents=True)
    (tmp_path / "refs" / "common_objects").mkdir()
    (root / "logs").mkdir()
    return root


def mirror(root: Path) -> Path:
    return root.parent / "refs" / "common_actions"


def app_in(root: Path, setting: str) -> E.EditorApp:
    """The editor on `setting`'s layers, as `editor --setting NAME` opens it."""
    SET.activate(SET.choose(setting))
    return E.EditorApp(
        R.COMMON_PATH,
        R.COMMON_CREATURES_PATH,
        R.FIGHTERS_PATH,
        mirror(root),
        R.MAPS_PATH,
        scenarios=R.SCENARIOS_PATH,
        objects=R.COMMON_OBJECTS_PATH,
        tilesets=TS.TILES_PATH,
        logs=root / "logs",
        tournaments=R.TOURNAMENTS_PATH,
        campaigns=R.CAMPAIGNS_PATH,
    )


def harness_app_in(root: Path, setting: str) -> EH.HarnessEditor:
    """app_in()'s editor on the presenter harness (tests/editor_harness.py)."""
    SET.activate(SET.choose(setting))
    return EH.HarnessEditor(
        R.COMMON_PATH, R.COMMON_CREATURES_PATH, R.FIGHTERS_PATH, mirror(root), R.MAPS_PATH,
        scenarios=R.SCENARIOS_PATH, objects=R.COMMON_OBJECTS_PATH, tilesets=TS.TILES_PATH, logs=root / "logs",
        tournaments=R.TOURNAMENTS_PATH, campaigns=R.CAMPAIGNS_PATH)  # fmt: skip


def read(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def base(root: Path, *parts: str) -> Path:
    return root.joinpath("settings", "base", *parts)


def child(root: Path, *parts: str) -> Path:
    return root.joinpath("settings", "child", *parts)


def leaf(app, aid: str) -> str:
    o, a = find(app, aid)
    return str(o.nodes[id(a)].label)


async def set_cost(app, pilot, aid: str, cost: int) -> dict:
    a = await pick(app, pilot, aid)
    app.rows["cost"].query_one(Input).value = str(cost)
    await settled(pilot)
    return a


# =========================================================================== the setting


def test_inherited_actions(tree):
    async def test(app, pilot):
        assert app.title == "Brawl editor: Child"
        assert leaf(app, "jab") == "jab · from base"
        o, _ = find(app, "jab")
        assert o.source.origin == "base"

    drive(harness_app_in(tree, "child"), test)


def test_a_new_sheet(tree):
    """A new sheet with child active: in child's own fighters folder, base unchanged."""
    made, before = [], sorted(base(tree, "fighters").iterdir())

    async def test(app, pilot):
        await tree_to(app, pilot, app.groups["sheet"])
        await until(pilot, lambda: app.target_kind() == "fighter")
        await press(pilot, "ctrl+n")
        await ask(app, pilot, name="Dock Worker", tier="fit", style="brawler")
        made.append(app.owner.source.path)
        await press(pilot, "ctrl+s")

    drive(harness_app_in(tree, "child"), test)
    assert made[0].parent == child(tree, "fighters") and FN.is_uuid_name(made[0]) and made[0].is_file()
    assert sorted(base(tree, "fighters").iterdir()) == before


def test_a_new_map_gets_a_uuid_name_in_the_own_folder(tree):
    made = []

    async def test(app, pilot):
        await open_map(app, pilot, "Arena")
        await press(pilot, "ctrl+n")
        assert isinstance(app.screen, EH.NewMapScreen)
        app.screen.query_one("#newmap-name", Input).value = "Back Alley"
        app.screen.query_one("#newmap-create", E.Button).press()
        await settled(pilot)
        made.append(app.map.source.path)
        await press(pilot, "ctrl+s")

    drive(harness_app_in(tree, "child"), test)
    assert made[0].parent == child(tree, "maps") and FN.is_uuid_name(made[0])
    assert read(made[0])["name"] == "Back Alley"


# =========================================================================== overrides


def test_changing_a_base_action_in_a_child(tree):
    before = base(tree, "common", "actions", "actions.json").read_bytes()
    labels = {}

    async def test(app, pilot):
        await set_cost(app, pilot, "jab", 3)
        await press(pilot, "ctrl+s")
        await settled(pilot)
        labels["jab"] = leaf(app, "jab")

    drive(harness_app_in(tree, "child"), test)
    own = read(child(tree, "common", "actions", "actions.json"))["actions"]
    assert [(a["id"], a["cost"]) for a in own] == [("jab", 3)]
    assert base(tree, "common", "actions", "actions.json").read_bytes() == before
    assert labels["jab"] == "jab · overrides base"
    assert not list(mirror(tree).iterdir())  # not from another setting


def test_changing_a_base_map_in_a_child(tree):
    before = base(tree, "maps", f"{ARENA}.json").read_bytes()

    async def test(app, pilot):
        doc = await open_map(app, pilot, "Arena")
        assert doc.source.origin == "base"
        doc.data["dark"] = True
        doc.source.dirty = True
        await press(pilot, "ctrl+s")
        assert doc.source.path == child(tree, "maps", f"{ARENA}.json") and doc.source.overrides == "base"

    drive(harness_app_in(tree, "child"), test)
    assert read(child(tree, "maps", f"{ARENA}.json"))["dark"] is True
    assert base(tree, "maps", f"{ARENA}.json").read_bytes() == before


def test_dropping_an_override(tree):
    child_actions(tree, {**base_jab(tree), "cost": 2})
    labels = {}

    async def test(app, pilot):
        assert leaf(app, "jab") == "jab · overrides base"
        await pick(app, pilot, "jab")
        app.action_delete()
        await settled(pilot)
        assert "Delete 'jab'" in app.screen.question
        await click(pilot, "#yes")
        await press(pilot, "ctrl+s")
        await settled(pilot)
        labels["jab"] = leaf(app, "jab")
        assert find(app, "jab")[1]["cost"] == 1

    drive(harness_app_in(tree, "child"), test)
    assert read(child(tree, "common", "actions", "actions.json"))["actions"] == []
    assert labels["jab"] == "jab · from base"


def test_hiding_a_base_creature(tree):
    before = base(tree, "common", "creatures", "creatures.json").read_bytes()

    async def test(app, pilot):
        wolf = next(o for o in app.owners if o.scope == "creature" and o.creature.get("id") == "wolf")
        app.select_char(wolf)
        await settled(pilot)
        app.action_delete()
        await settled(pilot)
        assert app.screen.question.startswith("Hide Wolf in this setting?")
        await click(pilot, "#yes")
        await press(pilot, "ctrl+s")
        await settled(pilot)
        assert not [o for o in app.owners if o.scope == "creature" and o.creature.get("id") == "wolf"]

    drive(harness_app_in(tree, "child"), test)
    assert "creatures/wolf" in read(child(tree, "setting.json"))["hide"]
    assert base(tree, "common", "creatures", "creatures.json").read_bytes() == before
    assert not (child(tree, "common", "creatures")).exists()
    assert SET.read_settings()["child"].hide == ("creatures/wolf",)


def test_hiding_keeps_the_setting_files_layout(tree):
    path = child(tree, "setting.json")
    path.write_bytes(path.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n").replace(b"  ", b"    "))

    async def test(app, pilot):
        app.inherit.hide("maps", ARENA)

    drive(harness_app_in(tree, "child"), test)
    raw = path.read_bytes()
    assert b"\r\n" in raw and b'\r\n    "hide"' in raw and raw.endswith(b"\r\n")


# =========================================================================== the mirror


def test_mirror_on_save(tree):
    async def test(app, pilot):
        await set_cost(app, pilot, "jab", 2)
        await press(pilot, "ctrl+s")

    drive(harness_app_in(tree, "base"), test)
    saved = base(tree, "common", "actions", "actions.json")
    assert (mirror(tree) / "actions.json").read_bytes() == saved.read_bytes()


def test_objects_mirrored(tree):
    async def test(app, pilot):
        app.objects[0].source.dirty = True  # written as it is
        await press(pilot, "ctrl+s")

    drive(harness_app_in(tree, "base"), test)
    saved = base(tree, "common", "objects", "objects.json")
    assert (mirror(tree).parent / "common_objects" / "objects.json").read_bytes() == saved.read_bytes()


def test_the_editor_reports_a_broken_setting(tree):
    seen = []
    (tree / "settings" / "child" / "setting.json").write_text(
        json.dumps({"name": "Child", "extends": "base", "hide": ["spells/fireball"]}), encoding="utf-8"
    )

    app = harness_app_in(tree, "child")
    app.notify = lambda message, **kw: seen.append((str(message), kw.get("severity")))

    async def test(app, pilot):
        await settled(pilot)

    drive(app, test)
    assert any("'spells/fireball'" in m and sev == "error" for m, sev in seen), seen
