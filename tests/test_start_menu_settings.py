"""The start menu in a setting (the settings change's fight-screen scenarios): the active setting under the
buttons, `s` and the settings list, and the setting each saved run belongs to.

The menu runs on a copy of tests/fixtures/settings/ (base, and child extending it, child the default), driven as in
test_start_menu.py; the flat fixture root is the implicit setting Default."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from test_settings import TREE, ZOYA, read, write
from test_start_menu import argv, exited, highlight, menu_prompts, open_list, quit_menu, scripted
from textual.widgets import OptionList, SelectionList, Static

from fights import fight as F
from fights.engine import paths
from fights.engine import settings as SET
from fights.ui.fight import start as FS
from tui import press, settled, until

pytestmark = pytest.mark.tui_fight


@pytest.fixture
def tree(tmp_path, monkeypatch) -> Path:
    root = tmp_path / "data"
    shutil.copytree(TREE, root)
    monkeypatch.setattr(paths, "DATA", root)
    monkeypatch.delenv(SET.ENV, raising=False)
    return root


def home_setting(app) -> str:
    return str(app.screen.query_one("#homesetting", Static).render())


def test_bare_fight_shows_the_default_setting(monkeypatch, tmp_path):
    shown = {}

    async def look(app, pilot):
        shown["setting"] = home_setting(app)
        await press(pilot, "question_mark")
        shown["home"] = dict(app.screen.groups)["Home"]
        await press(pilot, "escape")
        await press(pilot, "ctrl+q")

    scripted(monkeypatch, [look])
    argv(monkeypatch, tmp_path)
    assert F.main() == 0
    assert shown["setting"] == "setting: Default"
    assert ("s", "Setting") in shown["home"]


def test_another_setting(monkeypatch, tmp_path, tree):
    shown = {}

    async def look(app, pilot):
        shown["before"] = home_setting(app)
        await press(pilot, "s")
        await until(pilot, lambda: isinstance(app.screen, FS.SettingScreen))
        ol = app.screen.query_one("#settinglist", OptionList)
        shown["list"] = [str(ol.get_option_at_index(i).prompt) for i in range(ol.option_count)]
        shown["highlighted"] = ol.get_option_at_index(ol.highlighted).id
        ol.highlighted = ol.get_option_index("base")
        await settled(pilot)
        await press(pilot, "enter")
        await until(pilot, lambda: isinstance(app.screen, FS.HomeScreen))
        shown["after"] = home_setting(app)
        await highlight(app, pilot, "new_fight")
        await press(pilot, "enter")
        await until(pilot, lambda: isinstance(app.screen, FS.FighterPickScreen))
        picks = app.screen.query_one("#picksheets", SelectionList)
        shown["sheets"] = [str(picks.get_option_at_index(i).prompt) for i in range(picks.option_count)]
        await press(pilot, "ctrl+q")

    scripted(monkeypatch, [look])
    argv(monkeypatch, tmp_path)
    assert F.main() == 0
    assert shown["before"] == "setting: Child" and shown["after"] == "setting: Base"
    assert shown["list"] == ["Base", "Child\nextends Base"] and shown["highlighted"] == "child"
    assert shown["sheets"] == ["Zoya Mitchell"]  # base's sheets only
    assert SET.active().id == "base"


def test_esc_leaves_the_setting_as_it_was(monkeypatch, tmp_path, tree):
    shown = {}

    async def look(app, pilot):
        await press(pilot, "s")
        await until(pilot, lambda: isinstance(app.screen, FS.SettingScreen))
        app.screen.query_one("#settinglist", OptionList).highlighted = 0
        await press(pilot, "escape")
        await until(pilot, lambda: isinstance(app.screen, FS.HomeScreen))
        shown["after"] = home_setting(app)
        await press(pilot, "ctrl+q")

    scripted(monkeypatch, [look])
    argv(monkeypatch, tmp_path)
    assert F.main() == 0
    assert shown["after"] == "setting: Child"


def base_fight(tree: Path, logs: Path, stamp: str, **extra) -> Path:
    """A saved fight between base's Zoya and a second base sheet, in logs/stamp."""
    zoya = tree / "settings" / "base" / "fighters" / f"{ZOYA}.json"
    other = write(zoya.with_name("6a2b0f7d-8e9c-4d1f-a0b3-5c6d7e8f9a01.json"), {**read(zoya), "name": "Zed Copy"})
    folder = logs / stamp
    write(folder / F.SETTINGS, {"version": F.SETTINGS_VERSION, "sheets": [str(zoya), str(other)], "sides": {},
                                "lethal": {}, "env": "", **extra})
    return folder


def test_a_run_of_another_setting(monkeypatch, tmp_path, tree):
    folder = base_fight(tree, tmp_path / "logs", "2026-11-01_100000", setting="base")
    shown = {}

    async def pick(app, pilot):
        await open_list(app, pilot, FS.RESUME_MENU)
        shown["prompt"] = menu_prompts(app)[0]
        await highlight(app, pilot, "run0")
        shown["detail"] = app.screen.detail.plain
        await press(pilot, "enter")

    async def fight(app, pilot):
        await until(pilot, lambda: app.ready)
        shown["setting"] = SET.active().id
        shown["folder"] = app.creature_dir
        await press(pilot, "ctrl+q")

    seen = scripted(monkeypatch, [pick, fight, quit_menu])
    argv(monkeypatch, tmp_path)
    assert F.main() == 0
    assert [type(a) for a in seen] == [FS.StartApp, F.FightApp, FS.StartApp]
    assert "fight · Base · " in shown["prompt"] and "Setting: Base" in shown["detail"]
    assert shown["setting"] == "base" and shown["folder"] == folder


def test_a_missing_setting(monkeypatch, tmp_path, tree):
    base_fight(tree, tmp_path / "logs", "2026-11-01_100000", setting="fantasy")
    shown = {}

    async def look(app, pilot):
        await open_list(app, pilot, FS.RESUME_MENU)
        shown["prompt"] = menu_prompts(app)[0]
        await highlight(app, pilot, "run0")
        await press(pilot, "enter")
        shown["message"] = app.message
        shown["running"] = not exited(app)
        await press(pilot, "ctrl+q")

    seen = scripted(monkeypatch, [look])
    argv(monkeypatch, tmp_path)
    assert F.main() == 0
    assert [type(a) for a in seen] == [FS.StartApp]
    assert "unusable" in shown["prompt"]
    assert "unknown setting 'fantasy'" in shown["message"] and shown["running"]

