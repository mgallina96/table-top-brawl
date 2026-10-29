"""The typed events of a turn (v2-typed-events): every fact one frozen value, serialised and read back, said by its
Tell in narration.py, and the narrator's words built from them."""

from __future__ import annotations

import dataclasses
import json
import re

import pytest

from conftest import Events, ScriptedDice, common, made
from fights.engine import ai as AI
from fights.engine import events as EV
from fights.engine import narration as N
from fights.engine import resolve as R
from invariants import GRAPPLE, fight

KINDS = sorted(EV.Event.REGISTRY.values(), key=lambda c: c.__name__)

SAMPLES = {  # a value for each field type an event has
    "FighterId": "A",
    "str": "x",
    "int": 2,
    "bool": True,
    "dict": {"rel": "by", "name": "a pillar", "at": [3, 3]},
    "Cell": (1, 2),
    "RollTotal": EV.RollTotal(total=7, parts=(("d10", 4), ("STR", 3))),
}


def sample(kind: str) -> object:
    """A value for the field annotation `kind` (a string: the module uses postponed annotations)."""
    first = kind.split(" | ")[0]
    if first.startswith(("tuple[tuple[", "tuple[Cell")):
        return ((1, 2), (1, 3))
    if first.startswith("tuple[FighterId"):
        return ("A", "B")
    if first.startswith("tuple[str"):
        return ("x", "y")
    return SAMPLES[first]


def built(cls: type[EV.Event], **over: object) -> EV.Event:
    """One instance of an event type: every field given a value of its type."""
    kwargs = {f.name: sample(str(f.type)) for f in dataclasses.fields(cls)}
    return cls(**{**kwargs, **over})


def outcome_with(event: EV.Event, **kw: object) -> EV.Outcome:
    """A turn of `A` against `B` that holds this event."""
    return EV.Outcome(
        actor="A",
        target="B",
        action="jab",
        action_name="jab",
        category="strike",
        result="hit",
        events=(event,),
        names={"A": "A", "B": "B"},
        **kw,
    )


@pytest.mark.parametrize("cls", KINDS, ids=lambda c: c.__name__)
def test_every_event_has_a_tell(cls):
    assert cls in N.TELL, f"{cls.__name__} needs its Tell in narration.py"


def test_there_is_a_tell_for_nothing_else():
    assert set(N.TELL) == set(KINDS)


@pytest.mark.parametrize("cls", KINDS, ids=lambda c: c.__name__)
def test_every_event_round_trips_through_json(cls):
    e = built(cls)
    data = json.loads(json.dumps(e.to_json()))
    assert data["type"] == cls.__name__
    assert EV.event_from_json(data) == e


def test_from_is_written_for_frm():
    data = built(EV.Landed).to_json()
    assert "from" in data and "frm" not in data


def test_an_unknown_type_raises():
    with pytest.raises(ValueError, match="Nope"):
        EV.event_from_json({"type": "Nope"})


@pytest.mark.parametrize("cls", KINDS, ids=lambda c: c.__name__)
def test_no_digits_in_what_a_notice_says(cls):
    """The narrator never hears a number: not from any notice (bleeding and the hold say it without one)."""
    over = {"cause": "bleeding"} if cls is EV.Damaged else {}
    e = built(cls, **over)
    out = outcome_with(e)
    notice = N.TELL[cls].notice
    text = notice(e, out) if notice else None
    assert text is None or not re.search(r"\d", text), text


def test_a_hold_hurts_without_a_number():
    out = outcome_with(EV.Damaged(who="B", amount=3, cause="hold", max_hp=20))
    assert N.flags(out) == ["B takes 3 damage from the hold"]
    assert "B is hurt by the hold" in N.summary(out)


def test_bleeding_is_a_flag_with_the_number_and_a_notice_without():
    out = outcome_with(EV.Damaged(who="B", amount=2, cause="bleeding", max_hp=20))
    assert N.flags(out) == ["B loses 2 HP to bleeding"]
    assert "B keeps bleeding" in N.summary(out) and "2" not in N.summary(out)


def test_a_knockout_blow_says_out_cold_once():
    out = made(
        actor="A",
        target="B",
        action_name="choke",
        category="grapple",
        result="hit",
        target_conditions=["unconscious"],
        flags=["B:unconscious"],
    )
    text = N.summary(out)
    assert text.count("out cold") == 1 and "passes out" not in text


def test_a_push_against_a_wall_says_it_once():
    out = made(
        actor="Ana",
        target="Dario",
        action_name="shove",
        category="strike",
        result="hit",
        pushed=0,
        push_blocked=1,
        against="a stack of crates",
        flags=["Dario:driven_back"],
    )
    text = N.summary(out)
    assert "Ana drives Dario back against a stack of crates" in text and "driven back" not in text


def test_a_note_is_a_flag_and_neither_summary_nor_beat():
    out = outcome_with(EV.Note(kind="forced", text="forced: wrong range"))
    assert N.flags(out) == ["forced: wrong range"]
    assert "wrong range" not in N.summary(out) and "wrong range" not in N.beat(out)


def test_the_record_adds_events_and_names_to_every_key():
    out = made(
        actor="A",
        target="B",
        action_name="jab",
        category="strike",
        result="hit",
        damage=2,
        target_state={"hp_band": "fresh", "stamina_band": "fresh", "max_hp": 20, "range": {}},
    )
    rec = N.record(out)
    assert rec["damage"] == 2 and rec["summary"] and rec["beat"] and rec["flags"] == []
    assert [e["type"] for e in rec["events"]] == ["Damaged"] and "names" in rec


def test_resolve_builds_no_prose(make_char, monkeypatch):
    """Playouts, ratings and the balance figures never pay for the summary or the beat."""

    def boom(*_a: object, **_k: object) -> None:
        raise AssertionError("prose built")

    monkeypatch.setattr(N, "summary", boom)
    monkeypatch.setattr(N, "beat", boom)
    a, b = make_char("A"), make_char("B")
    R.set_range_scene(a, b, "striking")
    out = a.session.resolve(
        R.Command(actor=a, action=common("jab"), target=b, others=[a, b]),
        ScriptedDice({"attack": 9, "defense": 2, "damage": 2}),
    )
    assert out.has(EV.Attacked) and out.has(EV.Damaged, who="B")
    _, ev = AI.play_turn(a.session.state, "B", ScriptedDice(otherwise=5))
    assert ev is None or isinstance(ev, EV.Outcome)


def test_a_turn_is_events_in_order(make_char):
    a, b = make_char("A"), make_char("B")
    R.set_range_scene(a, b, "striking")
    out = a.session.resolve(
        R.Command(actor=a, action=common("jab"), target=b, others=[a, b]),
        ScriptedDice({"attack": 9, "defense": 2, "damage": 2}),
    )
    assert [type(e).__name__ for e in out.events][:2] == ["Attacked", "Damaged"]
    assert out.names == {"A": "A", "B": "B"} and out.target == "B" and out.result in ("hit", "crit")


def test_seeded_fights_round_trip_and_name_everyone(make_char):
    """Every outcome of seeded fights goes through JSON and back whole, and everyone its events name has a name."""
    log: list = []
    for seed in range(3):
        a, b, c = (make_char(f"{n}{seed}", stats={"STR": 6, "TEC": 9, "END": 3}) for n in "ABC")
        a.session.set_range(a, b, "clinch")
        fight([a, b, c], seed, max_turns=25, prefer=GRAPPLE, log=log)
    assert log
    for out in log:
        back = EV.outcome_from_json(json.loads(json.dumps(out.to_json())))
        assert back == out
        for e in out.events:
            assert all(i in out.names for i in e.ids()), (type(e).__name__, e.ids(), out.names)


def test_events_helpers():
    ev = Events()
    ev.emit(EV.Down(who="A"))
    ev.emit(EV.Down(who="B"))
    assert ev.has(EV.Down, who="B") and not ev.has(EV.Died) and ev.first(EV.Down).who == "A"
    assert [e.who for e in ev.of(EV.Down)] == ["A", "B"]


def test_a_jab_that_downs(make_char):
    """narration-output, "A jab that downs": Attacked, then Damaged, then Down, and names for both."""
    a, b = make_char("A"), make_char("B", current={"hp": 3})
    R.set_range_scene(a, b, "striking")
    out = a.session.resolve(
        R.Command(actor=a, action=common("jab"), target=b, others=[a, b]),
        ScriptedDice({"attack": 9, "defense": 2, "damage": 3}),
    )
    kinds = [type(e).__name__ for e in out.events]
    assert kinds[:3] == ["Attacked", "Damaged", "Down"]
    assert out.first(EV.Damaged).amount >= 3 and out.first(EV.Damaged).cause == "hit" and out.has(EV.Down, who="B")
    assert out.names == {"A": "A", "B": "B"}


def test_bleeding_on_a_skipped_turn(make_char):
    """narration-output, "Bleeding on a skipped turn": Skipped (is down), then the bleeding as Damaged."""
    b = make_char("B", current={"hp": 0, "conditions": {"down": None, "bleeding": [3, 3]}})
    out = R.upkeep_scene(b, ScriptedDice())
    assert [type(e).__name__ for e in out.events] == ["Skipped", "Damaged"]
    assert out.first(EV.Skipped).why == "is down"
    assert out.first(EV.Damaged).amount == 2 and out.first(EV.Damaged).cause == "bleeding"
