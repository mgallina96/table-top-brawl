"""editor-folders, the engine side: a link to a uuid-named sheet or map follows the file into another subfolder.

`FN.find_moved()`, `R.resolve_scenario_path()`'s fallback, the scenario and tournament lint, and the resume paths of a
saved fight (`fight.settings`) and tournament (`tournament.json`), on tmp copies of tests/fixtures/data/ migrated to
uuid names (test_filenames' `data` fixture points the loaders at the copy)."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest
from fight_harness import served_fights

from fights.engine import fightfiles as FIGHTFILES
from fights.present.fight import setup as PF_SETUP
from fights import fight as F
from fights.engine import balance as B
from fights.engine import filenames as FN
from fights.engine import resolve as R
from fights.engine import tournament as TN
from test_filenames import data, renamed  # noqa: F401  (fixture)


def move(path: Path, folder: Path) -> Path:
    """`path` moved by hand into `folder` (made first), its name kept."""
    folder.mkdir(parents=True, exist_ok=True)
    new = folder / path.name
    path.replace(new)
    return new


@pytest.fixture
def uuid_data(data):
    """The copy, every item file renamed to a uuid4 and every link rewritten; (data, renames)."""
    return data, FN.migrate(data)


# --------------------------------------------------------------------------- find_moved


def test_find_moved(tmp_path):
    root = tmp_path / "maps"
    name = f"{FN.new_path(root).stem}.json"
    old = root / name
    assert FN.find_moved(old, root) is None  # nowhere
    (root / "city" / "harbour").mkdir(parents=True)
    new = root / "city" / "harbour" / name
    new.write_text("{}", encoding="utf-8")
    assert FN.find_moved(old, root) == new.resolve()
    assert FN.find_moved(new, root) == new  # where it says: itself
    (root / ".hidden").mkdir()
    (root / ".hidden" / name).write_text("{}", encoding="utf-8")
    assert FN.find_moved(old, root) == new.resolve()  # hidden folders skipped
    (root / "old").mkdir()
    (root / "old" / name).write_text("{}", encoding="utf-8")
    assert FN.find_moved(old, root) is None  # two hits: not found


def test_a_readable_name_is_never_searched(tmp_path):
    root = tmp_path / "maps"
    (root / "old").mkdir(parents=True)
    (root / "old" / "alley.json").write_text("{}", encoding="utf-8")
    assert FN.find_moved(root / "alley.json", root) is None


# --------------------------------------------------------------------------- scenarios


def test_a_map_moved_by_hand(uuid_data):
    """scenarios, "A map moved by hand": the scenario loads with the map in its new place, its lint is clean."""
    data, renames = uuid_data
    sc = renamed(renames, data / "scenarios" / "dogs_in_the_alley.json")
    alley = renamed(renames, data / "maps" / "alley.json")
    assert json.loads(sc.read_text(encoding="utf-8"))["map"] == alley.name
    new = move(alley, data / "maps" / "city")
    loaded = R.load_scenario(sc)
    assert loaded["map_path"] == str(new.resolve())
    assert B.lint_scenario(json.loads(sc.read_text(encoding="utf-8")), sc)[0] == []


def test_a_sheet_moved_by_hand(uuid_data):
    data, renames = uuid_data
    sc = renamed(renames, data / "scenarios" / "dogs_in_the_alley.json")
    aida = renamed(renames, data / "fighters" / "aida_grassi.json")
    raw = json.loads(sc.read_text(encoding="utf-8"))
    raw["fighters"].append({"sheet": f"fighters/{aida.name}", "at": [8, 6], "side": "dogs"})
    sc.write_text(json.dumps(raw, indent=2), encoding="utf-8")
    new = move(aida, data / "fighters" / "act_one")
    assert R.load_scenario(sc)["fighters"][-1]["sheet"] == str(new.resolve())
    assert B.lint_scenario(raw, sc)[0] == []


def test_a_readable_map_name_is_not_searched(data):
    """scenarios, "A readable name is not searched": the map is not found, and the lint says so."""
    sc = data / "scenarios" / "dogs_in_the_alley.json"
    move(data / "maps" / "alley.json", data / "maps" / "old")
    with pytest.raises(SystemExit, match="map 'alley.json' not found"):
        R.load_scenario(sc)
    assert "map 'alley.json' not found" in B.lint_scenario(json.loads(sc.read_text(encoding="utf-8")), sc)[0]


def test_two_copies_are_not_found(uuid_data):
    data, renames = uuid_data
    sc = renamed(renames, data / "scenarios" / "dogs_in_the_alley.json")
    alley = renamed(renames, data / "maps" / "alley.json")
    (data / "maps" / "b").mkdir()
    (data / "maps" / "b" / alley.name).write_bytes(alley.read_bytes())
    move(alley, data / "maps" / "a")
    with pytest.raises(SystemExit, match="not found"):
        R.load_scenario(sc)


# --------------------------------------------------------------------------- tournaments


def test_a_tournaments_sheet_moved(uuid_data):
    data, renames = uuid_data
    cup = renamed(renames, data / "tournaments" / "back_alley_cup.json")
    aida = renamed(renames, data / "fighters" / "aida_grassi.json")
    new = move(aida, data / "fighters" / "act_one")
    assert B.tournament_errors(json.loads(cup.read_text(encoding="utf-8")), cup, scenarios=data / "scenarios") == []
    rec = TN.load_tournament(cup, data / "scenarios")
    assert rec["fighters"][0]["sheet"] == str(new.resolve())


def test_a_saved_tournament_after_a_move(uuid_data):
    data, renames = uuid_data
    cup = renamed(renames, data / "tournaments" / "back_alley_cup.json")
    folder = data / "logs" / "2026-10-01_130000_tournament"
    state = TN.TournamentState.start(folder, TN.load_tournament(cup, data / "scenarios"), seed=1)
    aida = renamed(renames, data / "fighters" / "aida_grassi.json")
    assert state.record["fighters"][0]["sheet"] == str(aida.resolve())
    new = move(aida, data / "fighters" / "act_one")
    again = TN.TournamentState.load(folder)
    assert again.record["fighters"][0]["sheet"] == str(new.resolve())
    assert Path(again.sheet_for(again.record["fighters"][0]["id"])).is_file()


# --------------------------------------------------------------------------- a saved fight


def test_a_saved_fight_after_a_move(uuid_data, monkeypatch):
    """scenarios, "A saved fight after a move": the fight resumes with that fighter, read from its new place."""
    data, renames = uuid_data
    aida = renamed(renames, data / "fighters" / "aida_grassi.json")
    zoya = renamed(renames, data / "fighters" / "zoya_mitchell.json")
    bar = renamed(renames, data / "maps" / "bar.json")
    folder = data / "logs" / "2026-10-01_120000"
    folder.mkdir(parents=True)
    body = {
        "sheets": [os.path.abspath(aida), os.path.abspath(zoya)],
        "sides": {},
        "lethal": {},
        "env": "",
        "auto": [],
        "map": os.path.abspath(bar),
    }
    (folder / FIGHTFILES.SETTINGS).write_text(json.dumps(body, indent=2), encoding="utf-8")
    new_aida = move(aida, data / "fighters" / "act_one")
    new_bar = move(bar, data / "maps" / "city")
    apps = []
    served_fights(monkeypatch, apps)  # the fight main() would serve, not started
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "fight.py",
            "--resume",
            str(folder),
            "--no-log",
            "--fighters",
            str(data / "fighters"),
            "--maps",
            str(data / "maps"),
        ],
    )
    assert F.main() == 0
    app = apps[0]
    assert [c["name"] for c in app.chars] == ["Aida Grassi", "Zoya Mitchell"]
    assert Path(app.chars[0]["_path"]).resolve() == new_aida.resolve()
    assert Path(app.map_path).resolve() == new_bar.resolve()


# --------------------------------------------------------------------------- the other flat spots


def test_unknown_entries_read_subfolders(tmp_path, monkeypatch):
    fighters = tmp_path / "fighters"
    monkeypatch.setattr(R, "FIGHTERS_PATH", fighters)
    (fighters / "act_one").mkdir(parents=True)
    (fighters / "act_one" / "x.json").write_text(json.dumps({"name": "Fled Fighter"}), encoding="utf-8")
    session = R.open_fight(tmp_path / "fight")
    session.state = session.state.replace(fighters={"x": {}})  # Fled Fighter's id: the stem of act_one/x.json
    assert "x" not in PF_SETUP.unknown_entries(session, [], fighters)


def test_feature_tags_read_subfolders(tmp_path, monkeypatch):
    maps = tmp_path / "maps"
    (maps / "city").mkdir(parents=True)
    (maps / "city" / "m.json").write_text(json.dumps({"legend": {"T": {"tags": ["odd_feature"]}}}), encoding="utf-8")
    monkeypatch.setattr(R, "MAPS_PATH", maps)
    B.forget_feature_tags()
    try:
        assert "odd_feature" in B.feature_tags()
    finally:
        B.forget_feature_tags()
