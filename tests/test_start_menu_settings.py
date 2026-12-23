"""The start menu in a setting (the settings change's fight-screen scenarios): the active setting under the
buttons, `s` and the settings list, and the setting each saved run belongs to.

The menu runs on a copy of tests/fixtures/settings/ (base, and child extending it, child the default), driven as in
test_start_menu.py (the play loop on the presenter harness, a fight it starts included); the flat fixture root is the
implicit setting Default."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from test_settings import TREE, ZOYA, read, write
from present import Harness
from test_start_menu import argv, highlight, menu_prompts, open_list, quit_menu, scripted

from fights.present.start import runs as PS_RUNS
from fights.engine import fightfiles as FIGHTFILES
from fights import fight as F
from fights.engine import paths
from fights.engine import resolve as R
from fights.engine import settings as SET
from fights.present.start import screens as PS
from fight_harness import press, until
from fights.present.fight.screen import FightPresenter


@pytest.fixture
def tree(tmp_path, monkeypatch) -> Path:
    root = tmp_path / "data"
    shutil.copytree(TREE, root)
    monkeypatch.setattr(paths, "DATA", root)
    monkeypatch.delenv(SET.ENV, raising=False)
    return root


def home_setting(h) -> str:
    return h.text("homesetting")


def test_bare_fight_shows_the_default_setting(monkeypatch, tmp_path):
    shown = {}

    def look(h):
        shown["setting"] = home_setting(h)
        h.press("question_mark")
        shown["home"] = [r[:2] for r in dict(h.presenter.groups)["Home"]]
        h.press("escape")
        h.press("ctrl+q")

    scripted(monkeypatch, [look])
    argv(monkeypatch, tmp_path)
    assert F.main() == 0
    assert shown["setting"] == "setting: Default"
    assert ("s", "Setting") in shown["home"]


def test_another_setting(monkeypatch, tmp_path, tree):
    shown = {}

    def look(h):
        shown["before"] = home_setting(h)
        h.press("s")
        assert isinstance(h.presenter, PS.SettingPick)
        shown["list"] = h.options("settinglist")
        ol = h.find("settinglist")
        shown["highlighted"] = ol.highlighted_option.id
        h.highlight("settinglist", "base")
        h.press("enter")
        assert isinstance(h.presenter, PS.Home)
        shown["after"] = home_setting(h)
        highlight(h, "new_fight")
        h.press("enter")
        assert isinstance(h.presenter, PS.FighterPick)
        shown["sheets"] = h.options("picksheets")
        h.press("ctrl+q")

    scripted(monkeypatch, [look])
    argv(monkeypatch, tmp_path)
    assert F.main() == 0
    assert shown["before"] == "setting: Child" and shown["after"] == "setting: Base"
    assert shown["list"] == ["Base", "Child\nextends Base"] and shown["highlighted"] == "child"
    assert shown["sheets"] == ["Zoya Mitchell"]  # base's sheets only
    assert SET.active().id == "base"


def test_esc_leaves_the_setting_as_it_was(monkeypatch, tmp_path, tree):
    shown = {}

    def look(h):
        h.press("s")
        assert isinstance(h.presenter, PS.SettingPick)
        h.press("home")
        h.press("escape")
        assert isinstance(h.presenter, PS.Home)
        shown["after"] = home_setting(h)
        h.press("ctrl+q")

    scripted(monkeypatch, [look])
    argv(monkeypatch, tmp_path)
    assert F.main() == 0
    assert shown["after"] == "setting: Child"


def base_fight(tree: Path, logs: Path, stamp: str, **extra) -> Path:
    """A saved fight between base's Zoya and a second base sheet, in logs/stamp."""
    zoya = tree / "settings" / "base" / "fighters" / f"{ZOYA}.json"
    other = write(zoya.with_name("6a2b0f7d-8e9c-4d1f-a0b3-5c6d7e8f9a01.json"), {**read(zoya), "name": "Zed Copy"})
    folder = logs / stamp
    write(
        folder / FIGHTFILES.SETTINGS,
        {
            "version": FIGHTFILES.SETTINGS_VERSION,
            "sheets": [str(zoya), str(other)],
            "sides": {},
            "lethal": {},
            "env": "",
            **extra,
        },
    )
    return folder


def test_a_screens_result(tmp_path, tree):
    """The home pushes the setting picker, the picker pops with `base`: the home's callback has it, and its setting
    line says so."""
    h = Harness(
        PS.StartMenu(
            logs=tmp_path / "logs", fighters=F.FIGHTERS_PATH, scenarios=R.SCENARIOS_PATH, tournaments=R.TOURNAMENTS_PATH
        )
    )
    home = h.presenter
    got = []
    original = home.setting_picked
    home.setting_picked = lambda sid: (got.append(sid), original(sid))
    h.press("s")
    picker = h.presenter
    h.highlight("settinglist", "base")
    h.press("enter")
    assert h.presenter is home and picker not in h.screens
    assert got == ["base"] and home.picked_setting == "base"
    assert h.text("homesetting") == "setting: Base"


def test_a_run_of_another_setting(monkeypatch, tmp_path, tree):
    folder = base_fight(tree, tmp_path / "logs", "2026-11-01_100000", setting="base")
    shown = {}

    def pick(h):
        open_list(h, PS_RUNS.RESUME_MENU)
        shown["prompt"] = menu_prompts(h)[0]
        highlight(h, "run0")
        shown["detail"] = h.text("detailtext")
        h.press("enter")

    async def fight(app, pilot):
        await until(pilot, lambda: app.ready)
        shown["setting"] = SET.active().id
        shown["folder"] = app.creature_dir
        await press(pilot, "ctrl+q")

    seen = scripted(monkeypatch, [pick, fight, quit_menu])
    argv(monkeypatch, tmp_path)
    assert F.main() == 0
    assert [type(a) for a in seen] == [PS.Home, FightPresenter, PS.Home]
    assert "fight · Base · " in shown["prompt"] and "Setting: Base" in shown["detail"]
    assert shown["setting"] == "base" and shown["folder"] == folder


def test_a_missing_setting(monkeypatch, tmp_path, tree):
    base_fight(tree, tmp_path / "logs", "2026-11-01_100000", setting="fantasy")
    shown = {}

    def look(h):
        open_list(h, PS_RUNS.RESUME_MENU)
        shown["prompt"] = menu_prompts(h)[0]
        highlight(h, "run0")
        h.press("enter")
        shown["message"] = h.message
        shown["running"] = not h.exited
        h.press("ctrl+q")

    seen = scripted(monkeypatch, [look])
    argv(monkeypatch, tmp_path)
    assert F.main() == 0
    assert [type(a) for a in seen] == [PS.Home]
    assert "unusable" in shown["prompt"]
    assert "unknown setting 'fantasy'" in shown["message"] and shown["running"]
