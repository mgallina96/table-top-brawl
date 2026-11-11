"""Taking a turn back in the engine (`Session.undo_turn()`): the `turn` and `say` entries, `acted`, the rewind of the
log and the state (fight-state, "The command log" and "Undoing a turn"). No app: sessions on `make_char` sheets."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from conftest import ScriptedDice, common, sheet, state_of

from fights.engine import resolve as R
from fights.engine import session as SE

HIT = {"attack": 7, "defense": 6, "damage": 3}
KEYS = {"a": (9, 1, 0.5), "b": (3, 0, 0.1)}


def write_sheet(folder: Path, name: str) -> Path:
    data = sheet(name)
    data.pop("_id")
    path = folder / f"{name.lower()}.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def fight(tmp_path: Path) -> tuple[SE.Session, dict, dict]:
    """A session with a and b at striking range, the turn order a > b written (turn 0, round 1)."""
    session = R.open_fight(tmp_path / "x")
    a = session.join(R.load(str(write_sheet(tmp_path, "a"))))
    b = session.join(R.load(str(write_sheet(tmp_path, "b"))))
    session.set_range(a, b, "striking")
    session.turn(order=["a", "b"], keys=KEYS, at=0, no=0, scenario={"round": 1})
    return session, a, b


def jab(a, b) -> R.Command:
    return R.Command(actor=a, action=common("jab"), target=b, others=())


def play_turn(session: SE.Session, a, b, *, no: int, at: int, rnd: int = 1) -> None:
    """What the fight screen logs for a turn: its begin, the act, the narrator line, then the next actor."""
    session.turn(at=at, no=no, scenario={"round": rnd}, begin=True)
    x, y = (a, b) if at == 0 else (b, a)
    session.act(jab(x, y), ScriptedDice(HIT))
    session.say(f"{x['name']} jabs {y['name']}.")
    session.turn(at=1 - at, scenario={"round": rnd})


def ops(session: SE.Session) -> list[str]:
    return [e["op"] for e in session.entries]


def log_ops(folder: Path) -> list[str]:
    lines = (folder / SE.COMMANDS).read_text(encoding="utf-8").splitlines()
    return [json.loads(x)["op"] for x in lines[1:]]


def folder_bytes(folder: Path) -> dict[str, bytes]:
    return {p.name: p.read_bytes() for p in folder.iterdir()}


class TestTurnEntries:
    def test_only_the_fields_that_changed_are_written(self, tmp_path):
        session, _a, _b = fight(tmp_path)
        n = len(session.entries)
        session.turn(order=["a", "b"], keys=KEYS, at=0, no=0, due=False, scenario={"round": 1})
        assert len(session.entries) == n  # nothing differs: nothing written
        session.turn(at=1, no=1)
        assert session.entries[-1] == {"n": n + 1, "op": "turn", "at": 1, "no": 1}
        assert (session.state.turns.at, session.state.turns.no) == (1, 1)

    def test_begin_is_kept_in_the_entry_even_when_nothing_else_differs(self, tmp_path):
        session, _a, _b = fight(tmp_path)
        session.turn(begin=True)
        assert session.entries[-1]["op"] == "turn" and session.entries[-1]["begin"] is True

    def test_the_first_entry_writes_the_order(self, tmp_path):
        session, _a, _b = fight(tmp_path)
        first = next(e for e in session.entries if e["op"] == "turn")
        assert first["order"] == ["a", "b"] and first["keys"]["a"] == [9, 1, 0.5] and first["scenario"] == {"round": 1}

    def test_an_act_marks_the_turns_acted_and_the_next_turn_entry_clears_it(self, tmp_path):
        session, a, b = fight(tmp_path)
        session.turn(begin=True, no=1)
        assert not session.state.turns.acted
        session.act(jab(a, b), ScriptedDice(HIT))
        assert session.state.turns.acted
        session.turn(at=1)
        assert not session.state.turns.acted

    def test_an_upkeep_marks_acted_too(self, tmp_path):
        session, a, _b = fight(tmp_path)
        session.upkeep(a, ScriptedDice({}, spare=True))
        assert session.state.turns.acted

    def test_bookkeeping_in_the_same_turn_keeps_acted(self, tmp_path):
        session, a, b = fight(tmp_path)
        session.turn(begin=True, no=1)
        session.act(jab(a, b), ScriptedDice(HIT))
        session.turn(scenario={"round": 1, "waves_done": [0]})  # a wave came in, the actor is the same
        assert session.state.turns.acted
        assert SE.replay(tmp_path / "x").state == session.state

    def test_a_say_changes_nothing(self, tmp_path):
        session, _a, _b = fight(tmp_path)
        before = session.state
        session.say("Something happens.")
        assert session.state == before and session.entries[-1]["text"] == "Something happens."
        assert SE.replay(tmp_path / "x").state == session.state

    def test_the_cli_fights_have_no_turns(self, tmp_path):
        session = R.open_fight(tmp_path / "y")
        session.join(R.load(str(write_sheet(tmp_path, "a"))))
        assert session.state.turns is None and session.state.scenario is None


class TestUndoTurn:
    def test_taking_a_turn_back(self, tmp_path):
        session, a, b = fight(tmp_path)
        play_turn(session, a, b, no=1, at=0)
        session.turn(at=1, no=2, begin=True)
        session.act(jab(b, a), ScriptedDice(HIT))
        session.turn(at=0)
        assert session.state.fighters["a"]["hp"] == 17
        undone = session.undo_turn()
        assert undone.no == 2 and undone.actor == "b" and [e["op"] for e in undone.entries] == ["act", "turn"]
        # the state is the one just after turn 2's begin entry: a has not been hit, b is up
        assert session.state.fighters["a"]["hp"] == 20 and session.state.fighters["b"]["hp"] == 17
        assert session.state.turns.at == 1 and session.state.turns.no == 2 and not session.state.turns.acted
        assert session.seq == len(session.entries) == len(log_ops(tmp_path / "x"))
        assert state_of(tmp_path / "x")["seq"] == session.seq

    def test_twice_down_to_the_floor(self, tmp_path):
        session, a, b = fight(tmp_path)
        play_turn(session, a, b, no=1, at=0)
        play_turn(session, a, b, no=2, at=1)
        assert session.undo_turn().no == 2
        assert session.undo_turn().no == 1
        assert session.state.fighters["b"]["hp"] == 20 and session.state.turns.no == 1
        assert session.undo_turn() is None
        assert ops(session)[-1] == "turn" and session.entries[-1]["begin"] is True

    def test_skipped_turns_and_the_next_begin_go_with_it(self, tmp_path):
        session, a, b = fight(tmp_path)
        session.turn(begin=True, at=0, no=1)
        session.act(jab(a, b), ScriptedDice(HIT))
        session.say("A jabs B.")
        session.turn(at=1)
        session.upkeep(b, ScriptedDice({}, spare=True))
        session.turn(at=0, no=2)
        session.turn(begin=True)
        undone = session.undo_turn()
        assert session.entries[-1].get("begin") and len(session.entries) == len(log_ops(tmp_path / "x"))
        assert {e["op"] for e in undone.entries} == {"act", "say", "turn", "upkeep"}
        assert undone.says() == ["A jabs B."]
        assert session.state.turns.no == 1

    def test_a_join_a_wave_and_the_scenario_progress_go(self, tmp_path):
        session, a, b = fight(tmp_path)
        session.turn(begin=True, at=0, no=1, scenario={"round": 4, "waves_done": []})
        session.act(jab(a, b), ScriptedDice(HIT))
        session.join(R.load(str(write_sheet(tmp_path, "c"))))
        session.turn(scenario={"round": 4, "waves_done": [0]})
        session.set_sides({"c": "red"})
        assert "c" in session.state.ids()
        session.undo_turn()
        assert session.state.ids() == ["a", "b"] and session.state.scenario == {"round": 4, "waves_done": []}
        assert dict(session.state.sides) == {}

    def test_the_state_from_history_equals_the_state_from_a_replay(self, tmp_path):
        session, a, b = fight(tmp_path)
        play_turn(session, a, b, no=1, at=0)
        play_turn(session, a, b, no=2, at=1)
        again = R.open_fight(tmp_path / "x", sheets=[a["_path"], b["_path"]])
        assert again.history == []  # a reopened session has no states in memory: it replays
        session.undo_turn()
        again.undo_turn()
        assert again.state == session.state and again.entries == session.entries
        assert state_of(tmp_path / "x")["seq"] == again.seq

    def test_a_resumed_session_then_one_it_played_itself(self, tmp_path):
        session, a, b = fight(tmp_path)
        play_turn(session, a, b, no=1, at=0)
        again = R.open_fight(tmp_path / "x", sheets=[a["_path"], b["_path"]])
        x, y = again.fighter("b"), again.fighter("a")
        again.turn(at=1, no=2, begin=True)
        again.act(jab(x, y), ScriptedDice(HIT))
        assert again.undo_turn().no == 2 and again.state.turns.no == 2  # from memory
        assert again.undo_turn().no == 1 and again.state.turns.no == 1  # from the log
        assert again.state.fighters["b"]["hp"] == 20

    def test_a_log_with_acts_and_no_begin(self, tmp_path):
        session, a, b = fight(tmp_path)
        session.act(jab(a, b), ScriptedDice(HIT))
        files = folder_bytes(tmp_path / "x")
        assert session.undo_turn() is None
        assert folder_bytes(tmp_path / "x") == files

    def test_nothing_to_undo_without_an_act(self, tmp_path):
        assert R.open_fight(tmp_path / "z").undo_turn() is None

    def test_a_replay_that_cannot_be_made_changes_nothing(self, tmp_path):
        session, a, b = fight(tmp_path)
        play_turn(session, a, b, no=1, at=0)
        play_turn(session, a, b, no=2, at=1)
        again = R.open_fight(tmp_path / "x", sheets=[a["_path"], b["_path"]])
        again.entries[1] = {"n": 2, "op": "range", "a": "a", "b": "nobody", "r": "apart"}  # no longer applies
        files = folder_bytes(tmp_path / "x")
        n, state = len(again.entries), again.state
        with pytest.raises(SE.ReplayError):
            again.undo_turn()
        assert len(again.entries) == n and again.state is state
        assert folder_bytes(tmp_path / "x") == files

    def test_undo_still_takes_one_entry(self, tmp_path):
        session, a, b = fight(tmp_path)
        play_turn(session, a, b, no=1, at=0)
        n = len(session.entries)
        assert session.undo()["op"] == "turn"
        assert len(session.entries) == n - 1
        assert session.undo()["op"] == "say"

    def test_the_log_file_and_the_state_file_agree(self, tmp_path):
        session, a, b = fight(tmp_path)
        play_turn(session, a, b, no=1, at=0)
        play_turn(session, a, b, no=2, at=1)
        session.undo_turn()
        assert log_ops(tmp_path / "x") == ops(session)
        assert SE.replay(tmp_path / "x").state == session.state


class TestLiveIsTheReplay:
    def test_a_status_with_a_stored_pin_lands_as_the_replay_has_it(self, tmp_path):
        session, a, _b = fight(tmp_path)
        status = dict(session.state.fighters["a"], conditions={"pinned": {"turns": 2}})
        session.set_status(a, status)
        assert "pinned" not in session.state.fighters["a"]["conditions"]
        assert SE.replay(tmp_path / "x").state == session.state

    def test_a_trade_with_a_stored_pin_lands_as_the_replay_has_it(self, tmp_path):
        session, _a, _b = fight(tmp_path)
        status = dict(session.state.fighters["b"], conditions={"pinned": {"turns": 2}})
        session.trade({"b": status})
        assert "pinned" not in session.state.fighters["b"]["conditions"]
        assert SE.replay(tmp_path / "x").state == session.state
