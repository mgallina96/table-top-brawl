"""Where a fight's state lives: fight.state in the fight's folder (R.open_fight / save / save_all / save_pool), the
sheets only definitions, and the old fight folders whose sheets still carry a current_status."""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from fights.engine import resolve as R
from conftest import sheet, state_of

BOTTLE = {"name": "beer bottle", "tags": ["light", "swingable", "throwable", "breakable"]}


def write_sheet(folder: Path, name: str, current: dict | None = None) -> Path:
    """A definition (no current_status), or with `current` laid over the starting status as a leftover."""
    data = sheet(name)
    data.pop("current_status")
    if current is not None:
        data["current_status"] = dict(copy.deepcopy(data["starting_status"]), **current)
    path = folder / f"{name.lower()}.json"
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return path


class TestLoad:
    def test_fresh_in_a_new_fight(self, tmp_path):
        R.open_fight(tmp_path / "new")
        marco = R.load(str(write_sheet(tmp_path, "Marco")))
        assert marco["current_status"] == marco["starting_status"]
        assert "position" not in marco["current_status"]

    def test_the_starting_status_has_no_cell(self, tmp_path):
        path = write_sheet(tmp_path, "Marco")
        data = json.loads(path.read_text())
        data["starting_status"]["position"] = [3, 4]
        data["starting_status"]["died_at"] = [3, 4]
        path.write_text(json.dumps(data))
        cur = R.load(str(path))["current_status"]
        assert "position" not in cur and "died_at" not in cur

    def test_the_fights_entry_wins(self, tmp_path):
        folder = tmp_path / "x"
        folder.mkdir()
        entry = dict(sheet("Marco")["starting_status"], hp=6, position=[3, 4])
        (folder / R.STATE).write_text(json.dumps({"version": 2, "status": {"marco": entry}, "ground": []}))
        R.open_fight(folder)
        cur = R.load(str(write_sheet(tmp_path, "Marco")))["current_status"]  # marco.json: its id is "marco"
        assert cur["hp"] == 6 and cur["position"] == [3, 4]
        cur["hp"] = 1
        assert R.FIGHT["status"]["marco"]["hp"] == 6  # a copy: nothing changes until it is saved

    def test_a_leftover_is_ignored(self, tmp_path):
        R.open_fight(tmp_path / "new")
        c = R.load(str(write_sheet(tmp_path, "Marco", {"hp": 2})))
        assert c["current_status"]["hp"] == 20

    def test_without_a_fight_always_the_starting_status(self, tmp_path):
        R.close_fight()
        c = R.load(str(write_sheet(tmp_path, "Marco", {"hp": 2})))
        assert c["current_status"] == c["starting_status"]

    def test_a_leftover_is_still_checked_for_shape(self, tmp_path):
        path = write_sheet(tmp_path, "Marco")
        data = json.loads(path.read_text())
        data["current_status"] = []
        path.write_text(json.dumps(data))
        assert R.load(str(path))["current_status"]["hp"] == 20  # load stays lenient: ignored
        from fights.engine.schema import sheet_errors

        assert sheet_errors(data)  # the editor's check reports it


class TestSave:
    def test_save_leaves_the_sheet_alone(self, tmp_path):
        R.open_fight(tmp_path / "x")
        path = write_sheet(tmp_path, "Marco")
        before = path.read_bytes()
        c = R.load(str(path))
        c["current_status"]["hp"] = 4
        R.save(c)
        assert path.read_bytes() == before
        assert state_of(tmp_path / "x", "marco")["hp"] == 4

    def test_save_all_writes_once_with_both(self, tmp_path, monkeypatch):
        folder = tmp_path / "logs" / "x"
        R.open_fight(folder)
        marco, dario = (R.load(str(write_sheet(tmp_path, n))) for n in ("Marco", "Dario"))
        R.set_range(marco, dario, "striking")
        writes = []
        real = R._write_fight
        monkeypatch.setattr(R, "_write_fight", lambda: (writes.append(1), real()))
        R.save_all([marco, dario])
        assert len(writes) == 1
        data = state_of(folder)
        assert data["version"] == 2
        assert set(data["status"]) == {"marco", "dario"} and data["ground"] == []  # by id: the files' stems
        assert data["status"]["marco"]["range"] == {"dario": "striking"}

    def test_the_folder_is_made_on_the_first_save(self, tmp_path):
        folder = tmp_path / "a" / "b"
        R.open_fight(folder)
        assert not folder.exists()
        R.save(R.load(str(write_sheet(tmp_path, "Marco"))))
        assert sorted(p.name for p in folder.iterdir()) == [R.STATE]  # no temporary file left

    def test_entries_of_absent_fighters_are_kept(self, tmp_path):
        R.open_fight(tmp_path / "x")
        lucia, marco = R.load(str(write_sheet(tmp_path, "Lucia"))), R.load(str(write_sheet(tmp_path, "Marco")))
        lucia["current_status"]["hp"] = 5
        R.save_all([lucia, marco])
        R.open_fight(tmp_path / "x")  # Lucia fled: a later scene without her
        marco = R.load(str(tmp_path / "marco.json"))
        R.save(marco)
        assert state_of(tmp_path / "x", "lucia")["hp"] == 5
        assert R.load(str(tmp_path / "lucia.json"))["current_status"]["hp"] == 5  # back as she left

    def test_forget_status(self, tmp_path):
        R.open_fight(tmp_path / "x")
        c = R.load(str(write_sheet(tmp_path, "Marco")))
        c["current_status"]["hp"] = 4
        R.save(c)
        R.forget_status(["marco", "nobody"])
        assert state_of(tmp_path / "x")["status"] == {}
        assert R.load(str(tmp_path / "marco.json"))["current_status"]["hp"] == 20

    def test_the_ground_is_saved(self, tmp_path):
        R.open_fight(tmp_path / "x")
        R.POOL.append(dict(BOTTLE, at=[3, 3]))
        R.save_pool()
        assert state_of(tmp_path / "x")["ground"] == [dict(BOTTLE, at=[3, 3])]
        R.save_all([], pool=True)
        assert state_of(tmp_path / "x")["ground"] == [dict(BOTTLE, at=[3, 3])]

    def test_two_fights_keep_separate_grounds(self, tmp_path):
        R.open_fight(tmp_path / "a")
        R.POOL.append(dict(BOTTLE, at=[3, 3]))
        R.save_pool()
        R.open_fight(tmp_path / "b")
        assert R.POOL == []
        R.save_pool()
        assert state_of(tmp_path / "b")["ground"] == [] and len(state_of(tmp_path / "a")["ground"]) == 1

    @pytest.mark.parametrize("call", [lambda c: R.save(c), lambda c: R.save_all([c]), lambda c: R.save_pool()])
    def test_nothing_is_saved_without_a_fight(self, tmp_path, call):
        path = write_sheet(tmp_path, "Marco")
        c = R.load(str(path))
        R.close_fight()
        before = sorted(p.name for p in tmp_path.rglob("*"))
        with pytest.raises(RuntimeError, match="no fight open"):
            call(c)
        assert sorted(p.name for p in tmp_path.rglob("*")) == before

    def test_close_fight_empties_the_ground(self, tmp_path):
        R.open_fight(tmp_path / "x")
        R.POOL.append(dict(BOTTLE, at=[3, 3]))
        R.close_fight()
        assert R.FIGHT is None and R.POOL == []

    def test_an_interrupted_write_keeps_the_old_file(self, tmp_path, monkeypatch):
        R.open_fight(tmp_path / "x")
        c = R.load(str(write_sheet(tmp_path, "Marco")))
        R.save(c)
        before = (tmp_path / "x" / R.STATE).read_bytes()
        c["current_status"]["hp"] = 1

        def boom(*a, **kw):
            raise OSError("disk full")

        monkeypatch.setattr(R.json, "dump", boom)
        with pytest.raises(OSError):
            R.save(c)
        assert (tmp_path / "x" / R.STATE).read_bytes() == before
        assert sorted(p.name for p in (tmp_path / "x").iterdir()) == [R.STATE]


class TestTerrain:
    """The traps (R.TRAPS) are the room's state, kept with the ground."""

    def spring(self):
        R.TRAPS["spent"].add((20, 1, 0))
        R.TRAPS["revealed"].add((20, 1))

    def test_saved_and_resumed(self, tmp_path):
        R.open_fight(tmp_path / "x")
        self.spring()
        R.save_pool()
        assert state_of(tmp_path / "x")["terrain"] == {"spent": [[20, 1, 0]], "revealed": [[20, 1]]}
        R.close_fight()
        assert R.TRAPS == {"spent": set(), "revealed": set()}
        R.open_fight(tmp_path / "x")
        assert R.TRAPS == {"spent": {(20, 1, 0)}, "revealed": {(20, 1)}}

    def test_every_save_writes_them(self, tmp_path):
        R.open_fight(tmp_path / "x")
        c = R.load(str(write_sheet(tmp_path, "Marco")))
        self.spring()
        R.save(c)  # a skipped turn's stay effect may spend one: saved with the statuses too
        assert state_of(tmp_path / "x")["terrain"]["spent"] == [[20, 1, 0]]

    def test_an_older_state_has_none(self, tmp_path):
        folder = tmp_path / "x"
        folder.mkdir()
        (folder / R.STATE).write_text(json.dumps({"status": {}, "ground": []}))
        self.spring()
        R.open_fight(folder)
        assert R.TRAPS == {"spent": set(), "revealed": set()}

    def test_two_fights_keep_separate_traps(self, tmp_path):
        R.open_fight(tmp_path / "a")
        self.spring()
        R.save_pool()
        R.open_fight(tmp_path / "b")
        assert R.TRAPS == {"spent": set(), "revealed": set()}

    def test_the_clis_reset_clears_them(self, tmp_path, capsys):
        path = write_sheet(tmp_path, "Marco")
        R.open_fight(R.CLI_FIGHT)
        self.spring()
        R.save_pool()
        assert R.main(["reset", str(path)]) == 0
        assert state_of(R.CLI_FIGHT)["terrain"] == {"spent": [], "revealed": []}
        assert R.TRAPS == {"spent": set(), "revealed": set()}


class TestBroken:
    @pytest.mark.parametrize("text", ["[1, 2]", '{"status": []}', '{"status": {}, "ground": {}}', "{oops"])
    def test_a_broken_state_names_the_file(self, tmp_path, text):
        folder = tmp_path / "x"
        folder.mkdir()
        (folder / R.STATE).write_text(text)
        with pytest.raises(SystemExit, match="fight.state"):
            R.open_fight(folder)


class TestLegacy:
    def test_an_old_fight_uses_the_leftover_then_writes_a_state(self, tmp_path):
        folder = tmp_path / "old"
        folder.mkdir()
        (folder / "fight.settings").write_text("{}")
        R.open_fight(folder)
        assert R.FIGHT["legacy"]
        marco = R.load(str(write_sheet(tmp_path, "Marco", {"hp": 6})))
        dario = R.load(str(write_sheet(tmp_path, "Dario")))  # no leftover: fresh
        assert marco["current_status"]["hp"] == 6 and dario["current_status"]["hp"] == 20
        R.save_all([marco, dario])
        assert state_of(folder, "marco")["hp"] == 6
        R.open_fight(folder)  # from now on an ordinary fight
        assert not R.FIGHT["legacy"]
        assert R.load(str(tmp_path / "marco.json"))["current_status"]["hp"] == 6

    def test_a_new_folder_is_not_legacy(self, tmp_path):
        assert not R.open_fight(tmp_path / "new")["legacy"]
