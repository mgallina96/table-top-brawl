"""The fight screen (multi-hit-actions): each blow of a spread action sent to a fighter of its own (the blows'
selectors, a click on the map), each shell of a spread area aimed in turn. Driven on the presenter harness
(test_fight's `drive()`), the dice scripted by name; the command sent is read off the fight's log."""

from __future__ import annotations

import copy

from conftest import ScriptedDice, always
from fight_harness import settled, until
from fights.engine import resolve as R
from test_fight import choose, drive, on_map
from test_multi_hit import FLURRY, barrage


def sent(app) -> dict:
    """The command of the last action the fight played (its log entry)."""
    return next(e for e in reversed(app.session.entries) if e["op"] == "act")["command"]


def trio(make_char, *actions):
    a = make_char("A", actions=[copy.deepcopy(x) for x in actions], side="red")
    b, c = make_char("B", side="blue"), make_char("C", side="blue")
    return a, b, c


def test_the_second_hit_picked(make_char):
    a, b, c = trio(make_char, FLURRY)
    chars = on_map((a, 4, 4), (b, 5, 4), (c, 4, 5))

    async def t(app, pilot):
        await choose(app, pilot, "flurry", "B")
        row = app.part("hit2")
        assert row.display and [i for i, _ in row.items] == ["B", "C"] and row.value == "B"
        assert not app.part("hit3").display
        row.pick("C")
        await settled(pilot)
        app.dice = ScriptedDice({"attack": [5, 5], "defense": [1, 1], "damage": [1, 1]})
        app.do_action(dry=False)
        await until(pilot, lambda: any(e["op"] == "act" for e in app.session.entries))
        assert sent(app)["targets"] == ["B", "C"]

    drive(chars, t, init=(9, 1, 1))


def test_a_click_sends_the_next_blow(make_char):
    a, b, c = trio(make_char, FLURRY)
    chars = on_map((a, 4, 4), (b, 5, 4), (c, 4, 5))

    async def t(app, pilot):
        await choose(app, pilot, "flurry", "B")
        app.board.map_pick((4, 5))
        await settled(pilot)
        assert app.part("hit2").value == "C" and app.dest is None
        assert app.actions.chosen_targets(app.selected_action()) == ("B", "C")

    drive(chars, t, init=(9, 1, 1))


def test_two_shells_aimed(make_char):
    a, b, c = trio(make_char, barrage())
    chars = on_map((a, 1, 1), (b, 5, 5), (c, 8, 5))

    async def t(app, pilot):
        await choose(app, pilot, "barrage")
        app.board.map_pick((5, 5))
        await settled(pilot)
        assert app.board.aiming()  # still aiming: the next shell
        app.board.map_pick((8, 5))
        await settled(pilot)
        assert app.shell_aims(app.selected_action()) == ((5, 5), (8, 5))
        app.dice = ScriptedDice(
            {"area_precision": always(10), "attack": [1, 1, 1], "defense:B": [9, 9], "defense:C": [9]}
        )  # every shell on its mark
        app.do_action(dry=False)
        await until(pilot, lambda: any(e["op"] == "act" for e in app.session.entries))
        cmd = R.Command.from_record(sent(app), app.grid)
        assert cmd.aims == ((5, 5), (8, 5)) and cmd.aim == (5, 5)  # the third falls on the first

    drive(chars, t, init=(9, 1, 1))
