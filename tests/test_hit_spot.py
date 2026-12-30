"""Where a blow is aimed (an action's `hit_spot`, a command's `spot`): the summary's words, the log, what is refused,
the turn panel's line and its list, the narrator's request."""

from __future__ import annotations

import asyncio
import dataclasses

import pytest
from conftest import ScriptedDice, action, common, initiative
from fight_harness import HarnessFight, press, settled, start, until

from fights.engine import narration as N
from fights.engine import narrator as NR
from fights.engine import resolve as R
from fights.engine import schema
from fights.present.fight.screens import SpotPick
from fights.present.fight.text import ANYWHERE

HIT = {"attack": 9, "defense": 5, "damage": 3}
MISS = {"attack": 1, "defense": 9}
JAB = {"id": "poke", "name": "poke", "category": "strike", "target": "opponent", "range": ["striking"], "cost": 1,
       "roll": {"attack": "TEC", "defense": "AGI"}, "on_hit": [{"step": "damage", "dice": "1d4"}],
       "hit_spot": True}  # fmt: skip


@pytest.fixture
def duo(make_char):
    """A, with a poke that takes a spot and a shin kick that doesn't, next to B."""
    plain = {k: v for k, v in JAB.items() if k != "hit_spot"} | {"id": "shin", "name": "shin kick"}
    a = make_char("A", initiative=5, actions=[action(**JAB), action(**plain)])
    b = make_char("B", initiative=1)
    for c, x in ((a, 2), (b, 3)):
        R.place_scene(c, (x, 4), [])
    a.session.set_range(a, b, "striking")
    return [a, b]


def poke(a, b, spot=None, aid="poke", **kw) -> R.Command:
    return R.Command(actor=a, action=R.find_action(a, aid), target=b, spot=spot, **kw)


def unplaced(state) -> object:
    """The state with its fighters' rips but for the place of each (torn-clothes): the aim's, or by chance."""
    for fid, status in state.fighters.items():
        if rips := status.get("rips"):
            bare = [{k: v for k, v in r.items() if k not in {"part", "side"}} for r in rips]
            state = state.with_status(fid, {**status, "rips": bare})
    return state


def test_aimed_at_the_jaw(duo):
    """Scenario "Aimed at the jaw": said on a hit and a miss, nothing else changes but the place of
    the rip, a replay says the same."""
    a, b = duo
    state = a.session.state
    for dice, said in (
        (HIT, "poke aimed at the jaw against B: "),
        (MISS, "poke aimed at the jaw against B, but it misses"),
    ):
        after, out = R.step(state, poke(a, b, "  the  jaw "), ScriptedDice(dice))
        plain_after, plain = R.step(state, poke(a, b), ScriptedDice(dice))
        assert said in N.summary(out) and "aimed" not in N.summary(plain)
        assert dataclasses.replace(out, spot=None) == plain and unplaced(after) == unplaced(plain_after)
        assert "spot" not in plain.to_json() and out.to_json()["spot"] == "the jaw"
    a.session.act(poke(a, b, "the jaw"), ScriptedDice(HIT))
    (entry,) = [e for e in a.session.entries if e["op"] == "act"]
    assert entry["command"]["spot"] == "the jaw"
    again = R.open_fight(a.session.folder)
    (told,) = [o for o in NR.outcomes(again, [len(again.entries) - 1])]
    assert "aimed at the jaw" in N.summary(told)


def test_several_blows(make_char):
    """Scenario "Several blows": where they are aimed is said once."""
    two = JAB | {"id": "combo", "name": "combo", "hits": 2}
    a, b = make_char("A", actions=[action(**two)]), make_char("B")
    for c, x in ((a, 2), (b, 3)):
        R.place_scene(c, (x, 4), [])
    a.session.set_range(a, b, "striking")
    dice = ScriptedDice({"attack": [9, 9], "defense": [5, 5], "damage": [1, 1]})
    _, out = R.step(a.session.state, poke(a, b, "the ribs", "combo"), dice)
    text = N.summary(out)
    assert text.count("aimed at the ribs") == 1 and "And again against B" in text


@pytest.mark.parametrize(
    ("spot", "aid", "why"),
    [
        ("the jaw", "shin", "hit_spot"),
        ("rib 3", "poke", "no numbers"),
        ("the jaw. He falls", "poke", "full stops"),
        ("the jaw this turn", "poke", "'turn'"),
        ("x" * 81, "poke", "80 characters"),
        ("just under the left eye", "poke", None),
    ],
)
def test_a_spot_refused(duo, spot, aid, why):
    """Scenario "A spot refused"."""
    a, b = duo
    said = R.why_not(a.session.state, poke(a, b, spot, aid))
    assert said is None if why is None else why in said


def test_only_for_an_opponent_action():
    """Validation refuses `hit_spot` on a self action; a common one without it has none."""
    bad = {"id": "x", "name": "x", "category": "recovery", "target": "self", "hit_spot": True}
    with pytest.raises(ValueError, match="hit_spot is for an opponent action"):
        schema.Action.model_validate(bad)
    assert not common("guard").get("hit_spot")


def test_the_narrator_knows(duo):
    """Scenario "A blow aimed": the exchange and the autopsy's list both say where."""
    a, b = duo
    a.session.act(poke(a, b, "the jaw"), ScriptedDice(HIT))
    req = NR.request(a.session, NR.window(a.session.entries), choices=NR.Choices(autopsy=R.fid(b)))
    assert "aimed at the jaw" in req.turns[0].summary and "aimed at the jaw" in req.autopsies[0].wounds[0]


# --------------------------------------------------------------------------- the turn panel


def run(chars, test) -> None:
    async def go():
        app = HarnessFight(chars, "", None, None)
        app.dice = initiative(chars, (1, 1))
        async with app.run_test(size=(180, 60)) as pilot:
            await start(app, pilot)
            await test(app, pilot)

    asyncio.run(go())


async def choose(app, pilot, aid: str) -> None:
    """Action `aid` highlighted."""
    ol = app.query_one("#actions")
    ol.highlighted = ol.get_option_index(aid)
    await settled(pilot)


def test_a_place_from_the_list(duo):
    """Scenario "A place from the list"."""

    async def t(app, pilot):
        h = pilot.harness
        await choose(app, pilot, "poke")
        assert app.part("spot").display and app.part("spot").value == ANYWHERE
        await press(pilot, "h")
        assert isinstance(h.presenter, SpotPick)
        h.set_field(SpotPick.FIELD, "jaw")
        h.press("enter")
        assert app.spot == "the jaw" and app.part("spot").value == "the jaw"
        app.dice = ScriptedDice(HIT)
        turn = app.turn_no
        app.do_action(dry=False)
        await until(pilot, lambda: app.turn_no > turn, what="the next turn")
        (e,) = [e for e in app.session.entries if e["op"] == "act"]
        assert e["command"]["spot"] == "the jaw" and app.spot is None

    run(duo, t)


def test_the_players_own_words(duo):
    """Scenario "The player's own words": taken as written, or refused with the list still open; Esc changes nothing."""

    async def t(app, pilot):
        h = pilot.harness
        await choose(app, pilot, "poke")
        await press(pilot, "h")
        h.set_field(SpotPick.FIELD, "just under the left eye")
        h.press("enter")
        assert app.part("spot").value == "just under the left eye"
        await press(pilot, "h")
        h.set_field(SpotPick.FIELD, "rib 3")
        h.press("enter")
        assert isinstance(h.presenter, SpotPick) and "no numbers" in h.presenter.title
        h.press("escape")
        assert app.spot == "just under the left eye"
        await press(pilot, "h")
        h.set_field(SpotPick.FIELD, ANYWHERE)
        h.press("enter")
        assert app.spot is None

    run(duo, t)


def test_an_action_that_takes_none(duo):
    """Scenario "An action that takes none": the line is hidden, h only says so, a choice made before isn't used."""

    async def t(app, pilot):
        h = pilot.harness
        await choose(app, pilot, "poke")
        app.actions.set_spot("the jaw")
        await choose(app, pilot, "shin")
        assert not app.part("spot").display
        await press(pilot, "h")
        assert not isinstance(h.presenter, SpotPick)
        a = app.selected_action()
        assert app.actions.chosen_spot(a) is None and app.actions.check(a, real=True) is None
        await choose(app, pilot, "poke")
        assert app.part("spot").value == "the jaw"

    run(duo, t)
