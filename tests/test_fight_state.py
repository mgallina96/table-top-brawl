"""Where a fight's state lives: a fight is a value (`FightState`), kept by a `Session` in the fight's folder
(`fight.state`, version 6, and the command log `fight.commands`), the sheets only definitions; replay, undo, and the
older fight folders (before fight states, by name, by id)."""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest
from conftest import ScriptedDice, action, common, sheet, state_of, rec

from fights.engine import dice as D
from fights.engine import resolve as R
from fights.engine import session as SE

BOTTLE = {"name": "beer bottle", "tags": ["light", "swingable", "throwable", "breakable"]}
HIT = {"attack": 7, "defense": 6, "damage": 3}


def write_sheet(folder: Path, name: str, current: dict | None = None, **extra) -> Path:
    """A definition (no current_status), or with `current` laid over the starting status as a leftover."""
    data = sheet(name, **extra)
    data.pop("_id")
    if current is not None:
        data["current_status"] = dict(copy.deepcopy(data["starting_status"]), **current)
    path = folder / f"{name.lower()}.json"
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return path


def fight_of(tmp_path: Path, *names: str, folder: str = "x", **kw) -> tuple[SE.Session, list]:
    """A session on tmp_path/folder with the fighters `names` (sheets written to tmp_path) joined."""
    session = R.open_fight(tmp_path / folder, **kw)
    return session, [session.join(R.load(str(write_sheet(tmp_path, n)))) for n in names]


def jab(a, b, **kw) -> R.Command:
    return R.Command(actor=a, action=common("jab"), target=b, others=(), **kw)


def entries(folder: Path) -> list[dict]:
    """The log's entries (the header left out)."""
    lines = (folder / SE.COMMANDS).read_text(encoding="utf-8").splitlines()
    return [json.loads(x) for x in lines[1:]]


class TestValue:
    """fight-state, "A fight is a value"."""

    def test_two_states_of_one_fight(self, tmp_path):
        session, (a, b) = fight_of(tmp_path, "a", "b")
        session.set_range(a, b, "striking")
        before = session.state
        after, ev = R.resolve(before, jab(a, b), ScriptedDice(HIT))
        ev = rec(ev)
        assert ev["damage"] == 3
        assert after.fighters["b"]["hp"] == 17 and before.fighters["b"]["hp"] == 20
        assert after.defs.sheets["b"] is before.defs.sheets["b"]  # both share B's sheet

    def test_two_fights_at_once(self, tmp_path):
        one, _ = fight_of(tmp_path, "a", "b", folder="one")
        two, _ = fight_of(tmp_path, "c", "d", folder="two")
        one.set_ground([dict(BOTTLE, at=[3, 3])])
        assert list(two.state.ground) == [] and len(one.state.ground) == 1

    def test_the_input_is_untouched(self, tmp_path):
        session, (a, b) = fight_of(tmp_path, "a", "b")
        session.set_range(a, b, "striking")
        status = copy.deepcopy(R.st(a))
        status["holding"] = dict(BOTTLE)
        session.set_status(a, status)
        state = session.state
        snap = state.snapshot()
        new, ev = R.resolve(
            state, R.Command(actor=a, action=common("swing_object"), target=b, others=()), ScriptedDice(HIT)
        )
        ev = rec(ev)
        assert state.snapshot() == snap  # nothing the call was given changed
        assert new.fighters["a"]["holding"] is None and state.fighters["a"]["holding"] == BOTTLE

    def test_the_same_command_twice(self, tmp_path):
        session, (a, b) = fight_of(tmp_path, "a", "b")
        session.set_range(a, b, "striking")
        state = session.state
        one = R.resolve(state, jab(a, b), ScriptedDice(HIT))
        two = R.resolve(state, jab(a, b), ScriptedDice(HIT))
        assert one[1] == two[1] and one[0] == two[0]

    def test_a_pick_up_from_the_ground_by_index(self, tmp_path):
        session, (a, b) = fight_of(tmp_path, "a", "b")
        session.set_range(a, b, "striking")
        cell = R.st(a)["position"]
        session.set_ground(
            [
                {"name": "stone", "tags": ["light"], "at": cell},
                {"name": "stone", "tags": ["light", "throwable"], "at": cell},
            ]
        )
        state = session.state
        new, _ = R.resolve(state, R.Command(actor=a, action=common("pick_up"), object=1, others=()), ScriptedDice())
        assert list(new.ground) == [state.ground[0]]
        assert new.fighters["a"]["holding"]["tags"] == ["light", "throwable"]
        assert len(state.ground) == 2  # the given state still has both

    def test_scene_tags_from_the_command(self, tmp_path):
        session, (a, b) = fight_of(tmp_path, "a", "b")
        session.set_range(a, b, "striking")
        use = action(id="shove_wall", requires={"env_tag": "wall"})
        assert R.why_not(session.state, R.Command(actor=a, action=use, target=b, others=())) is not None
        assert R.why_not(session.state, R.Command(actor=a, action=use, target=b, others=(), env={"wall"})) is None

    def test_others_absent_means_everyone_present(self, tmp_path):
        session, (a, b, c) = fight_of(tmp_path, "a", "b", "c")
        session.set_range(a, b, "striking")
        new, _ = R.resolve(session.state, R.Command(actor=a, action=common("jab"), target=b), ScriptedDice(HIT))
        assert set(new.fighters) == {"a", "b", "c"}


class TestLoad:
    def test_fresh_in_a_new_fight(self, tmp_path):
        _, (marco,) = fight_of(tmp_path, "Marco")
        assert R.st(marco) == marco["starting_status"]
        assert "position" not in R.st(marco)

    def test_the_starting_status_has_no_cell(self, tmp_path):
        path = write_sheet(tmp_path, "Marco")
        data = json.loads(path.read_text())
        data["starting_status"]["position"] = [3, 4]
        data["starting_status"]["died_at"] = [3, 4]
        path.write_text(json.dumps(data))
        session = R.open_fight(tmp_path / "x")
        cur = R.st(session.join(R.load(str(path))))
        assert "position" not in cur and "died_at" not in cur

    def test_the_fights_entry_wins(self, tmp_path):
        folder = tmp_path / "x"
        folder.mkdir()
        entry = dict(sheet("Marco")["starting_status"], hp=6, position=[3, 4])
        record = {"version": 3, "seq": 0, "fighters": {"marco": entry}, "present": ["marco"], "ground": []}
        (folder / R.STATE).write_text(json.dumps(record))
        session = R.open_fight(folder)
        marco = session.join(R.load(str(write_sheet(tmp_path, "Marco"))))  # marco.json: its id is "marco"
        assert R.st(marco)["hp"] == 6 and R.st(marco)["position"] == [3, 4]

    def test_a_leftover_is_ignored(self, tmp_path):
        session = R.open_fight(tmp_path / "new")
        loaded = R.load(str(write_sheet(tmp_path, "Marco", {"hp": 2})))
        assert "current_status" not in loaded
        assert R.st(session.join(loaded))["hp"] == 20

    def test_a_leftover_is_still_checked_for_shape(self, tmp_path):
        path = write_sheet(tmp_path, "Marco")
        data = json.loads(path.read_text())
        data["current_status"] = []
        path.write_text(json.dumps(data))
        assert "current_status" not in R.load(str(path))  # load stays lenient: dropped
        from fights.engine.schema import sheet_errors

        assert sheet_errors(data)  # the editor's check reports it


class TestFile:
    def test_saving_leaves_the_sheet_alone(self, tmp_path):
        session, (c,) = fight_of(tmp_path, "marco")
        before = Path(c["_path"]).read_bytes()
        R.st(c)["hp"] = 4  # an arrangement in place (the current state)
        session.save()
        assert Path(c["_path"]).read_bytes() == before
        assert state_of(tmp_path / "x", "marco")["hp"] == 4

    def test_two_fighters_one_file(self, tmp_path):
        session, (marco, dario) = fight_of(tmp_path, "marco", "dario", folder="logs/x")
        session.set_range(marco, dario, "striking")
        data = state_of(tmp_path / "logs" / "x")
        assert data["version"] == 7 and data["ground"] == [] and data["terrain"] == {"spent": [], "revealed": []}
        assert set(data["fighters"]) == {"marco", "dario"} and data["present"] == ["marco", "dario"]  # by id
        assert "range" not in data["fighters"]["marco"] and data["grapples"] == []  # nothing stores a range
        assert data["sides"] == {} and data["env"] == [] and data["seq"] == len(entries(tmp_path / "logs" / "x"))

    def test_the_folder_is_made_on_the_first_change(self, tmp_path):
        folder = tmp_path / "a" / "b"
        session = R.open_fight(folder)
        assert not folder.exists()
        session.join(R.load(str(write_sheet(tmp_path, "Marco"))))
        assert sorted(p.name for p in folder.iterdir()) == [SE.COMMANDS, R.STATE]  # no temporary file left

    def test_a_fighter_who_left(self, tmp_path):
        session, (lucia, marco) = fight_of(tmp_path, "lucia", "marco")
        session.leave(lucia)
        session.set_status(marco, {**R.st(marco), "hp": 5})
        data = state_of(tmp_path / "x")
        assert "lucia" in data["fighters"] and data["present"] == ["marco"]
        again = R.open_fight(tmp_path / "x")
        assert R.st(again.join(R.load(str(tmp_path / "lucia.json"))))["hp"] == 20  # back as she left

    def test_the_ground_is_saved(self, tmp_path):
        session, _ = fight_of(tmp_path, "a")
        session.set_ground([dict(BOTTLE, at=[3, 3])])
        assert state_of(tmp_path / "x")["ground"] == [dict(BOTTLE, at=[3, 3])]
        session.save()
        assert state_of(tmp_path / "x")["ground"] == [dict(BOTTLE, at=[3, 3])]

    def test_each_fight_its_own_ground(self, tmp_path):
        one, _ = fight_of(tmp_path, "a", folder="a")
        one.set_ground([dict(BOTTLE, at=[3, 3])])
        two = R.open_fight(tmp_path / "b")
        assert list(two.state.ground) == []
        assert len(state_of(tmp_path / "a")["ground"]) == 1

    def test_nothing_is_saved_without_a_fight(self, tmp_path):
        memory = SE.Session(R.new_state(R.make_defs([R.load(str(write_sheet(tmp_path, "Marco")))]), ["marco"]))
        before = sorted(p.name for p in tmp_path.rglob("*"))
        with pytest.raises(RuntimeError, match="no fight open"):
            memory.save()
        memory.set_ground([dict(BOTTLE, at=[3, 3])])  # changes work in memory, writing nothing
        assert sorted(p.name for p in tmp_path.rglob("*")) == before

    def test_an_interrupted_write_keeps_the_old_file(self, tmp_path, monkeypatch):
        session, (c,) = fight_of(tmp_path, "marco")
        before = (tmp_path / "x" / R.STATE).read_bytes()

        def boom(*a, **kw):
            raise OSError("disk full")

        monkeypatch.setattr(SE.json, "dump", boom)
        with pytest.raises(OSError):
            session.set_status(c, {**R.st(c), "hp": 1})
        assert (tmp_path / "x" / R.STATE).read_bytes() == before
        assert sorted(p.name for p in (tmp_path / "x").iterdir()) == [SE.COMMANDS, R.STATE]

    @pytest.mark.parametrize("text", ["[1, 2]", '{"status": []}', '{"status": {}, "ground": {}}', "{oops"])
    def test_a_broken_state_names_the_file(self, tmp_path, text):
        folder = tmp_path / "x"
        folder.mkdir()
        (folder / R.STATE).write_text(text)
        with pytest.raises(SystemExit, match="fight.state"):
            R.open_fight(folder)

    def test_a_newer_version_stops(self, tmp_path):
        folder = tmp_path / "x"
        folder.mkdir()
        (folder / R.STATE).write_text(json.dumps({"version": 8, "fighters": {}, "ground": []}))
        with pytest.raises(SystemExit, match="fight.state: version 8 is newer than this program"):
            R.open_fight(folder)


class TestTraps:
    """The traps are the room's state, kept with the ground."""

    def sprung(self, session):
        session.state = session.state.replace(traps=R.Traps(frozenset({(20, 1, 0)}), frozenset({(20, 1)})))
        session.save()

    def test_saved_and_resumed(self, tmp_path):
        session, _ = fight_of(tmp_path, "a")
        self.sprung(session)
        assert state_of(tmp_path / "x")["terrain"] == {"spent": [[20, 1, 0]], "revealed": [[20, 1]]}
        again = R.open_fight(tmp_path / "x")
        assert again.state.traps == R.Traps(frozenset({(20, 1, 0)}), frozenset({(20, 1)}))

    def test_an_older_state_has_none(self, tmp_path):
        folder = tmp_path / "x"
        folder.mkdir()
        (folder / R.STATE).write_text(json.dumps({"status": {}, "ground": []}))
        assert R.open_fight(folder).state.traps == R.Traps()

    def test_two_fights_keep_separate_traps(self, tmp_path):
        one, _ = fight_of(tmp_path, "a", folder="a")
        self.sprung(one)
        assert R.open_fight(tmp_path / "b").state.traps == R.Traps()

    def test_the_clis_reset_clears_them(self, tmp_path):
        session = R.open_fight(R.CLI_FIGHT)
        path = write_sheet(tmp_path, "Marco")
        session.join(R.load(str(path)))
        self.sprung(session)
        assert R.main(["reset", str(path)]) == 0
        assert state_of(R.CLI_FIGHT)["terrain"] == {"spent": [], "revealed": []}


class TestOlderFolders:
    def test_an_old_fight_uses_the_leftover_then_writes_version_6(self, tmp_path):
        folder = tmp_path / "old"
        folder.mkdir()
        (folder / "fight.settings").write_text("{}")
        marco_path = write_sheet(tmp_path, "Marco", {"hp": 6})
        session = R.open_fight(folder, sheets=[str(marco_path)])
        marco = session.join(R.load(str(marco_path)))
        dario = session.join(R.load(str(write_sheet(tmp_path, "Dario"))))  # no leftover: fresh
        assert R.st(marco)["hp"] == 6 and R.st(dario)["hp"] == 20
        data = state_of(folder)
        assert data["version"] == 7 and data["fighters"]["marco"]["hp"] == 6
        assert (folder / SE.COMMANDS).exists()

    def test_a_state_from_before_version_3_takes_sides_and_tags_from_the_settings(self, tmp_path):
        folder = tmp_path / "x"
        folder.mkdir()
        marco_path = write_sheet(tmp_path, "Marco")
        entry = dict(sheet("Marco")["starting_status"], hp=6)
        (folder / R.STATE).write_text(json.dumps({"version": 2, "status": {"marco": entry}, "ground": []}))
        (folder / "fight.settings").write_text(
            json.dumps({"version": 2, "sheets": [str(marco_path)], "sides": {"marco": "red"}, "env": "wall"})
        )
        session = R.open_fight(folder, sheets=[str(marco_path)])
        assert R.st(session.fighter("marco"))["hp"] == 6
        assert dict(session.state.sides) == {"marco": "red"} and set(session.state.env) == {"wall"}
        assert session.state.ids() == ["marco"]
        session.set_env(["wall"])  # the next write is version 6
        assert state_of(folder)["version"] == 7 and state_of(folder)["sides"] == {"marco": "red"}

    def test_an_old_state_without_settings_has_everyone_present(self, tmp_path):
        folder = tmp_path / "x"
        folder.mkdir()
        paths_ = [write_sheet(tmp_path, n) for n in ("Marco", "Dario")]
        status = {n: sheet(n.title())["starting_status"] for n in ("marco", "dario")}
        (folder / R.STATE).write_text(json.dumps({"version": 2, "ground": [], "status": status}))
        session = R.open_fight(folder, sheets=[str(p) for p in paths_])
        assert session.state.ids() == ["marco", "dario"] and not session.state.sides and not session.state.env

    def test_a_version_3_state_takes_its_scenario_from_the_settings(self, tmp_path):
        folder = tmp_path / "x"
        folder.mkdir()
        entry = dict(sheet("Marco")["starting_status"], hp=6)
        record = {"version": 3, "seq": 0, "fighters": {"marco": entry}, "present": ["marco"], "ground": []}
        (folder / R.STATE).write_text(json.dumps(record))
        (folder / "fight.settings").write_text(
            json.dumps({"version": 2, "round": 5, "scenario_state": {"round": 5, "waves_done": [0]}})
        )
        session = R.open_fight(folder, sheets=[str(write_sheet(tmp_path, "Marco"))])
        assert session.state.scenario == {"round": 5, "waves_done": [0]} and session.state.turns is None
        session.set_env(["wall"])
        assert state_of(folder)["version"] == 7 and state_of(folder)["scenario"]["waves_done"] == [0]

    def test_a_version_3_state_without_a_scenario_state_takes_the_round(self, tmp_path):
        folder = tmp_path / "x"
        folder.mkdir()
        record = {"version": 3, "seq": 0, "fighters": {}, "present": [], "ground": []}
        (folder / R.STATE).write_text(json.dumps(record))
        (folder / "fight.settings").write_text(json.dumps({"version": 2, "round": 3, "scenario_state": None}))
        assert R.open_fight(folder).state.scenario == {"round": 3}

    def test_a_name_keyed_settings_scenario_state_is_translated(self, tmp_path):
        folder = tmp_path / "x"
        folder.mkdir()
        marco_path = write_sheet(tmp_path, "Marco")
        record = {"version": 3, "seq": 0, "fighters": {"marco": sheet("Marco")["starting_status"]}, "ground": []}
        record["present"] = ["marco"]
        (folder / R.STATE).write_text(json.dumps(record))
        (folder / "fight.settings").write_text(
            json.dumps({"sheets": [str(marco_path)], "scenario_state": {"round": 2, "fled": ["Marco"]}})
        )
        session = R.open_fight(folder, sheets=[str(marco_path)])
        assert session.state.scenario["fled"] == ["marco"] and session.state.scenario["round"] == 2

    def test_a_version_3_fight_keeps_its_log(self, tmp_path):
        session, (a, b) = fight_of(tmp_path, "a", "b")
        session.set_range(a, b, "striking")
        session.act(jab(a, b), ScriptedDice(HIT))
        data = state_of(tmp_path / "x")
        data["version"] = 3
        (tmp_path / "x" / R.STATE).write_text(json.dumps(data))
        again = R.open_fight(tmp_path / "x", sheets=[a["_path"], b["_path"]])
        assert len(again.entries) == 4 and again.undo()["op"] == "act"


class TestTurns:
    """fight-state, "The fight state file": turns and scenario."""

    def test_the_turn_order_is_kept(self, tmp_path):
        session, _ = fight_of(tmp_path, "a", "b")
        keys = {"a": (14, 6, 0.31), "b": (9, 4, 0.72)}
        session.turn(order=["a", "b"], keys=keys, at=0, no=12, scenario={"round": 3})
        data = state_of(tmp_path / "x")
        assert data["version"] == 7 and data["scenario"] == {"round": 3}
        assert data["turns"] == {
            "order": ["a", "b"],
            "keys": {"a": [14, 6, 0.31], "b": [9, 4, 0.72]},
            "at": 0,
            "no": 12,
            "due": False,
            "acted": False,
        }
        again = R.open_fight(tmp_path / "x", sheets=[session.fighter("a")["_path"], session.fighter("b")["_path"]])
        assert again.state == session.state and again.state.turns.keys["a"] == (14, 6, 0.31)

    def test_reset_clears_them(self, tmp_path):
        session, (a, b) = fight_of(tmp_path, "a", "b")
        session.turn(order=["a", "b"], keys={}, at=0, no=1, scenario={"round": 2})
        session.reset(["a", "b"])
        assert session.state.turns is None and session.state.scenario is None
        assert "turns" not in state_of(tmp_path / "x") and "scenario" not in state_of(tmp_path / "x")

    def test_marks_are_kept(self, tmp_path):
        """Scenario "Marks are kept": B dies on 7,7, the session is opened again: fight.state's marks end with B's
        pool (a kill only just past the death line: no lumps after it, gore-effects), and the reopened state holds
        the same marks."""
        session = R.open_fight(tmp_path / "x")
        a = session.join(R.load(str(write_sheet(tmp_path, "a", lethality="dead"))))
        b = session.join(R.load(str(write_sheet(tmp_path, "b"))))
        session.place(a, (6, 7))
        session.place(b, (7, 7))
        session.set_status(b, {**session.fighter("b").status, "hp": 1})
        killer = action(damage="3d6")
        session.act(R.Command(actor=a, action=killer, target=b, others=()), ScriptedDice({"attack": 7, "defense": 6, "damage": 12}, otherwise=1))
        data = state_of(tmp_path / "x")
        assert data["marks"][-1]["at"] == [7, 7] and data["marks"][-1]["kind"] == "pool"
        again = R.open_fight(tmp_path / "x", sheets=[session.fighter("a")["_path"], session.fighter("b")["_path"]])
        assert again.state.marks == session.state.marks
        assert again.state == session.state

    def test_a_replay_with_turn_and_say_entries_equals_the_state(self, tmp_path):
        session, (a, b) = fight_of(tmp_path, "a", "b")
        session.set_range(a, b, "striking")
        session.turn(order=["a", "b"], keys={"a": (9, 1, 0.5), "b": (3, 0, 0.1)}, at=0, no=1, scenario={"round": 1})
        session.turn(begin=True)
        session.act(jab(a, b), ScriptedDice(HIT))
        session.say("A jabs B.")
        session.turn(at=1, no=2, scenario={"round": 1, "waves_done": [0]})
        again = R.replay(tmp_path / "x")
        assert state_of(tmp_path / "x") == SE.state_record(again.state, again.seq)
        assert again.state == session.state and again.state.turns.at == 1 and not again.state.turns.acted

    def test_uuid_names_rewrite_the_ids_of_turn_entries(self, tmp_path):
        from fights.engine import filenames as FN  # noqa: PLC0415

        session, _ = fight_of(tmp_path, "a", "b")
        session.turn(order=["a", "b"], keys={"a": (9, 1, 0.5), "b": (3, 0, 0.1)}, at=0, no=1, scenario={"round": 1})
        path = tmp_path / "x" / SE.COMMANDS
        ids = {"a": "11111111-1111-4111-8111-111111111111"}
        FN._rewrite_commands(path, ids, FN.Links(tmp_path, []), [tmp_path], dry_run=False)  # noqa: SLF001
        turn = entries(tmp_path / "x")[-1]
        assert turn["order"] == [ids["a"], "b"] and ids["a"] in turn["keys"] and "a" not in turn["keys"]


class TestLog:
    """fight-state, "The command log"."""

    def test_an_act_is_one_entry(self, tmp_path):
        session, (a, b) = fight_of(tmp_path, "a", "b")
        session.set_range(a, b, "striking")
        n = len(entries(tmp_path / "x"))
        session.act(jab(a, b), ScriptedDice(HIT))
        log = entries(tmp_path / "x")
        assert len(log) == n + 1 and log[-1]["op"] == "act" and log[-1]["command"]["action"] == "jab"
        assert state_of(tmp_path / "x", "b")["hp"] == 17 and state_of(tmp_path / "x")["seq"] == n + 1

    def test_the_dice_are_kept_by_name(self, tmp_path):
        session, (a, b) = fight_of(tmp_path, "a", "b")
        session.set_range(a, b, "striking")
        session.act(jab(a, b), ScriptedDice(HIT))
        assert entries(tmp_path / "x")[-1]["dice"] == [
            ["attack", "a", "1d10", 7],
            ["defense", "b", "1d10", 6],
            ["damage", "b", "1d4", 3],
        ]

    def test_the_log_opens_with_the_state_it_starts_from(self, tmp_path):
        fight_of(tmp_path, "a", "b")
        head = json.loads((tmp_path / "x" / SE.COMMANDS).read_text().splitlines()[0])
        assert head["format"] == 1 and head["opening"]["fighters"] == {}  # the first entry joins the first fighter

    def test_nothing_outside_the_methods(self, tmp_path):
        session, (a, b) = fight_of(tmp_path, "a", "b")
        session.place(a, (3, 4))
        last = entries(tmp_path / "x")[-1]
        assert last == {"n": last["n"], "op": "place", "id": "a", "cell": [3, 4]}

    def test_a_dry_run_leaves_no_trace(self, tmp_path):
        session, (a, b) = fight_of(tmp_path, "a", "b")
        session.set_range(a, b, "striking")
        before = (tmp_path / "x" / SE.COMMANDS).read_bytes(), (tmp_path / "x" / R.STATE).read_bytes()
        state = session.state
        R.step(state, jab(a, b), ScriptedDice(HIT))
        assert ((tmp_path / "x" / SE.COMMANDS).read_bytes(), (tmp_path / "x" / R.STATE).read_bytes()) == before
        assert session.state is state

    def test_a_folder_without_a_log_starts_one_at_its_first_change(self, tmp_path):
        folder = tmp_path / "x"
        folder.mkdir()
        entry = dict(sheet("Marco")["starting_status"], hp=6)
        (folder / R.STATE).write_text(json.dumps({"version": 2, "status": {"marco": entry}, "ground": []}))
        session = R.open_fight(folder, sheets=[str(write_sheet(tmp_path, "Marco"))])
        assert not (folder / SE.COMMANDS).exists()
        session.set_env(["wall"])
        head = json.loads((folder / SE.COMMANDS).read_text().splitlines()[0])
        assert head["opening"]["fighters"]["marco"]["hp"] == 6

    def test_interrupted_between_the_two_files(self, tmp_path):
        session, (a, b) = fight_of(tmp_path, "a", "b")
        session.set_range(a, b, "striking")
        n = len(entries(tmp_path / "x"))
        state_before = (tmp_path / "x" / R.STATE).read_text()
        session.act(jab(a, b), ScriptedDice(HIT))
        (tmp_path / "x" / R.STATE).write_text(state_before)  # the state was not rewritten after the entry
        again = R.open_fight(tmp_path / "x", sheets=[a["_path"], b["_path"]])
        assert R.st(again.fighter("b"))["hp"] == 17
        assert state_of(tmp_path / "x")["seq"] == n + 1

    OPS = {
        "act": lambda s, a, b: s.act(jab(a, b), ScriptedDice(HIT)),
        "upkeep": lambda s, a, b: s.upkeep(b, ScriptedDice()),
        "place": lambda s, a, b: s.place(a, (1, 1)),
        "range": lambda s, a, b: s.set_range(a, b, "apart"),
        "grapples": lambda s, a, b: s.update(lambda sc: R.make_clinch(sc.by_id[R.fid(a)], sc.by_id[R.fid(b)])),
        "leave": lambda s, a, b: s.leave(b),
        "status": lambda s, a, b: s.set_status(b, {**R.st(b), "hp": 5}),
        "ground": lambda s, a, b: s.set_ground([dict(BOTTLE, at=[3, 3])]),
        "sides": lambda s, a, b: s.set_sides({"a": "red"}),
        "env": lambda s, a, b: s.set_env(["wall"]),
        "reset": lambda s, a, b: s.reset(["a"]),
        "map": lambda s, a, b: s.use_map(R.default_grid()),
    }

    @pytest.mark.parametrize("op", sorted(OPS))
    def test_every_method_writes_exactly_one_entry(self, tmp_path, op):
        session, (a, b) = fight_of(tmp_path, "a", "b")
        session.set_range(a, b, "striking")
        n = len(entries(tmp_path / "x"))
        self.OPS[op](session, a, b)
        log = entries(tmp_path / "x")
        assert len(log) == n + 1 and log[-1]["op"] == op

    def test_an_edit_in_place_is_logged_at_the_next_change(self, tmp_path):
        session, (a, b) = fight_of(tmp_path, "a", "b")
        session.edit(b)["hp"] = 9
        session.set_env(["wall"])
        ops = [e["op"] for e in entries(tmp_path / "x")]
        assert ops[-2:] == ["status", "env"] and state_of(tmp_path / "x", "b")["hp"] == 9


class TestReplay:
    def play(self, tmp_path, turns=10) -> SE.Session:
        session, (a, b) = fight_of(tmp_path, "a", "b")
        session.set_range(a, b, "striking")
        dice = D.Dice(5)
        for i in range(turns):
            x, y = (a, b) if i % 2 == 0 else (b, a)
            if not R.can_act(x):
                break
            session.act(jab(x, y), dice)
        return session

    def test_a_whole_fight_again(self, tmp_path):
        session = self.play(tmp_path)
        again = R.replay(tmp_path / "x")
        assert state_of(tmp_path / "x") == SE.state_record(again.state, again.seq)
        assert again.state == session.state

    def test_an_edited_sheet_stops_naming_the_entry(self, tmp_path):
        self.play(tmp_path, turns=4)
        path = tmp_path / "a.json"
        data = json.loads(path.read_text())
        data["actions"] = [action(id="jab", name="jab", damage="1d6", attack="STR", defense="AGI", range=["striking"])]
        path.write_text(json.dumps(data))
        R.reload_library()
        with pytest.raises(SE.ReplayError, match="replay: entry"):
            R.replay(tmp_path / "x")

    def test_the_replay_follows_the_names_of_the_dice(self):
        dice = SE.ReplayDice([["attack", "a", "1d10", 7]], "replay: entry 12")
        assert dice.roll("attack", {"_id": "a"}, "1d10") == 7
        with pytest.raises(SE.ReplayError, match="replay: entry 12 rolled damage 1d6"):
            dice.roll("damage", {"_id": "b"}, "1d6")


class TestUndo:
    def test_taking_a_jab_back(self, tmp_path):
        session, (a, b) = fight_of(tmp_path, "a", "b")
        session.set_range(a, b, "striking")
        n = len(entries(tmp_path / "x"))
        session.act(jab(a, b), ScriptedDice(HIT))
        assert R.st(b)["hp"] == 17
        undone = session.undo()
        assert undone["op"] == "act" and R.st(b)["hp"] == 20
        assert state_of(tmp_path / "x", "b")["hp"] == 20 and len(entries(tmp_path / "x")) == n

    def test_a_reopened_fight_undoes_through_the_log(self, tmp_path):
        session, (a, b) = fight_of(tmp_path, "a", "b")
        session.set_range(a, b, "striking")
        session.act(jab(a, b), ScriptedDice(HIT))
        again = R.open_fight(tmp_path / "x", sheets=[a["_path"], b["_path"]])
        assert again.undo()["op"] == "act" and R.st(again.fighter("b"))["hp"] == 20
        assert state_of(tmp_path / "x", "b")["hp"] == 20

    @pytest.mark.parametrize("op", ["place", "ground", "leave", "sides"])
    def test_undoing_a_change(self, tmp_path, op):
        session, (a, b) = fight_of(tmp_path, "a", "b")
        session.set_range(a, b, "striking")
        before = session.state.snapshot()
        TestLog.OPS[op](session, a, b)
        assert session.undo()["op"] == op
        assert session.state.snapshot() == before

    def test_undoing_a_join(self, tmp_path):
        session, _ = fight_of(tmp_path, "a")
        session.join(R.load(str(write_sheet(tmp_path, "B"))))
        assert session.undo()["op"] == "join" and session.state.ids() == ["a"]

    def test_at_the_opening(self, tmp_path):
        session = R.open_fight(tmp_path / "x")
        assert session.undo() is None
        assert not (tmp_path / "x").exists()

    def test_the_cli_undoes_a_jab(self, tmp_path, capsys):
        a, b = write_sheet(tmp_path, "A"), write_sheet(tmp_path, "B")
        assert R.main(["range", str(a), str(b), "striking"]) == 0
        assert R.main(["act", str(a), "jab", str(b), "--seed", "3"]) == 0
        capsys.readouterr()
        assert R.main(["undo"]) == 0
        out = json.loads(capsys.readouterr().out)
        assert out["undone"]["op"] == "act" and state_of(R.CLI_FIGHT, "b")["hp"] == 20

    def test_the_cli_on_a_fresh_fight(self, tmp_path, capsys):
        assert R.main(["--fight", str(tmp_path / "new"), "undo"]) == 1
        assert json.loads(capsys.readouterr().out) == {"error": "nothing to undo"}
        assert not (tmp_path / "new").exists()
