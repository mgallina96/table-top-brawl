"""A fighter edited by hand: engine/arrange.py, Session.arrange(), the dialog behind `E` and the narrator after it."""

from __future__ import annotations

import asyncio
from dataclasses import replace

import pytest

from conftest import ScriptedDice, common, initiative
from fight_harness import HarnessFight, press, settled, start, until
from fights.engine import arrange as AR
from fights.engine import narrator as NR
from fights.engine import resolve as R
from fights.engine import session as S
from fights.present.fight.fighteredit import FighterEdit

HIT = {"attack": 9, "defense": 5, "damage": 3}


@pytest.fixture
def trio(make_char):
    """A, B and C in a row, A first in the order."""
    chars = [make_char(n, initiative=i) for n, i in (("A", 5), ("B", 3), ("C", 1))]
    for x, c in enumerate(chars, 2):
        c.session.place(c, (x, 4))
    return chars


def scene_of(c) -> R.Fighter:
    return c.session.view_scene().by_id[R.fid(c)]


def stands(c) -> AR.Edit:
    return AR.read(scene_of(c))


def edit(c, **changes) -> bool:
    return c.session.arrange(c, replace(stands(c), **changes))


# =========================================================================== the rules of an edit


def test_reading_and_applying_nothing(trio):
    """An edit that says what already is changes nothing and logs nothing."""
    a = trio[0]
    edit(a, conditions=frozenset({"dazed"}))
    n = len(a.session.entries)
    assert edit(a) is False and len(a.session.entries) == n


def test_the_line_of_death(trio):
    """The brink is alive and down; a point less is dead, off the grid; raised, back on the cell they died on."""
    b = trio[1]
    top = R.st(b)["max_hp"]
    edit(b, hp=AR.brink(top))
    assert not R.dead(b) and {"down", "wounded"} <= set(R.st(b)["conditions"]) and R.st(b)["knockdowns"] == 1
    edit(b, hp=AR.brink(top) - 1)
    assert R.dead(b) and R.position(b) is None
    edit(b, hp=top, knockdowns=0)
    assert R.position(b) == (3, 4) and not R.st(b)["conditions"] and "died_at" not in R.st(b)


def test_raised_where_someone_stands(trio):
    """Brought back to life with the cell taken: on a free one next to it."""
    a, b, _ = trio
    edit(b, hp=-99)
    edit(a, cell=(3, 4))
    edit(b, hp=5)
    assert R.position(b) != (3, 4) and R.cell_dist(R.position(b), (3, 4)) == 1


def test_conditions_keep_their_timers(trio):
    """A condition already there keeps its turns, a new one gets its usual time, a pair that cancels doesn't meet."""
    b = trio[1]
    b.session.set_status(b, {**R.st(b), "conditions": {"dazed": 1}})
    edit(b, conditions=frozenset({"dazed", "bleeding", "wet"}))
    assert R.st(b)["conditions"] == {"dazed": 1, "bleeding": [5], "wet": 3}
    edit(b, conditions=frozenset({"burning", "wet"}))
    assert R.st(b)["conditions"] == {"burning": [4]}


def test_out_cold_drops_what_they_hold(trio):
    b = trio[1]
    name = R.common_objects()[0]["name"]
    edit(b, holding=name)
    assert R.st(b)["holding"]["name"] == name
    edit(b, conditions=frozenset({"unconscious"}))
    assert not R.can_act(b) and R.st(b)["holding"] is None
    assert [o["name"] for o in b.session.state.ground] == [name]
    with pytest.raises(ValueError, match="can't hold"):
        edit(b, holding=name)


def test_a_pin(trio):
    """Scenario "A pin": the clinch and the pin; a grip with nobody ends both."""
    a, b, c = trio
    edit(b, grip=(AR.PINNED, R.fid(a)))
    assert R.pinned_by(scene_of(b)) == R.fid(a) and R.clinch_partners(scene_of(b)) == [R.fid(a)]
    assert stands(a).grip == (AR.PINS, R.fid(b))
    edit(b, grip=None)
    assert b.session.state.grapples == ()
    n = len(a.session.entries)
    with pytest.raises(ValueError, match="adjacent"):
        edit(a, hp=1, grip=(AR.CLINCH, R.fid(c)))
    assert len(a.session.entries) == n and R.st(a)["hp"] > 1


def test_an_edit_replays(trio):
    """Scenario "An edit replays"."""
    a, b, _ = trio
    edit(b, hp=1, grip=(AR.PINNED, R.fid(a)), conditions=frozenset({"bleeding"}))
    edit(b, hp=-99)
    edit(b, hp=3)
    a.session.save()
    assert S.replay(a.session.folder).state.snapshot() == a.session.state.snapshot()


# =========================================================================== the dialog


def make_app(chars, answers=()) -> HarnessFight:
    app = HarnessFight(chars, "", None, None)
    app.dice = initiative(chars, (1,) * len(chars))
    app.narrator = NR.ScriptedProvider(list(answers))
    return app


def run(app, test) -> None:
    async def go():
        async with app.run_test(size=(180, 60)) as pilot:
            await start(app, pilot)
            await test(pilot, pilot.harness)

    asyncio.run(go())


async def jab(app, pilot, target) -> None:
    app.dice = ScriptedDice(HIT)
    app.actions.set_target(R.fid(target))
    await settled(pilot)
    ol = app.query_one("#actions")
    ol.highlighted = ol.get_option_index("jab")
    await settled(pilot)
    turn = app.turn_no
    app.do_action(dry=False)
    await until(pilot, lambda: app.turn_no > turn or app.over, what="the jab to be played")
    await settled(pilot)


def test_one_hit_from_death(trio):
    """Scenario "One hit from death": the dialog opens on the target, the button applies, Esc goes on with the turn."""
    b = trio[1]
    app = make_app(trio)

    async def test(pilot, h):
        await press(pilot, "E")
        assert isinstance(h.presenter, FighterEdit) and h.presenter.who == app.target_id == R.fid(b)
        h.click("edbrink")
        top = R.st(b)["max_hp"]
        assert R.st(b)["hp"] == -(top // 2) and not R.dead(b)
        assert h.text("edmsg").startswith(f"B: {-(top // 2)}/{top} HP, down")
        turn = app.turn_no
        await press(pilot, "escape")
        assert h.presenter is app and app.actor["name"] == "A" and app.turn_no == turn

    run(app, test)


def test_the_form(trio):
    """The fields are the highlighted fighter's; Enter applies them all; what can't be is refused whole."""
    a, b, c = trio
    app = make_app(trio)

    async def test(pilot, h):
        await press(pilot, "E")
        h.highlight("edwho", R.fid(c))
        assert h.find("edcell").value == "4,4"
        h.pick("edgrip", f"pinned:{R.fid(b)}")
        h.set_field("edhp", "2")
        await press(pilot, "enter")  # the list: on to the HP field
        assert h.focused == "edhp"
        await press(pilot, "enter")
        assert R.st(c)["hp"] == 2 and R.pinned_by(scene_of(c)) == R.fid(b)
        h.set_field("edhp", "1")
        h.set_field("edcell", "2,4")
        h.click("edapply")
        assert "taken by A" in h.text("edmsg") and R.st(c)["hp"] == 2
        h.set_field("edhp", "")
        h.click("edapply")
        assert h.text("edmsg") == "HP: a whole number"

    run(app, test)


def test_the_actor_put_down(trio):
    """Scenario "The actor put down": their turn is skipped, the next fighter's begins."""
    a = trio[0]
    app = make_app(trio)

    async def test(pilot, h):
        await press(pilot, "E")
        h.highlight("edwho", R.fid(a))
        h.click("eddown")
        assert app.actor["name"] == "A"
        await press(pilot, "escape")
        assert app.actor["name"] == "B" and not app.over

    run(app, test)


def test_back_from_the_dead(trio):
    """Scenario "Back from the dead": killed by edits the fight ends; one raised, it resumes."""
    _, b, c = trio
    app = make_app(trio)

    async def test(pilot, h):
        await press(pilot, "E")
        for x in (b, c):
            h.highlight("edwho", R.fid(x))
            h.click("eddead")
        await press(pilot, "escape")
        assert app.over
        await press(pilot, "E")
        h.highlight("edwho", R.fid(b))
        h.click("edfresh")
        await press(pilot, "escape")
        assert not app.over and R.position(b) == (3, 4) and app.actor["name"] == "A"
        assert R.st(b)["hp"] == R.st(b)["max_hp"] and not R.st(b)["conditions"] and not R.st(b)["knockdowns"]

    run(app, test)


def test_undo_after_an_edit(trio):
    """Scenario "Undo after an edit": the turn taken back, the edit kept; taken back again, the edit goes too."""
    b = trio[1]
    app = make_app(trio)

    async def test(pilot, h):
        full = R.st(b)["hp"]
        await jab(app, pilot, b)
        hurt = R.st(b)["hp"]
        assert hurt < full and app.actor["name"] == "B"
        app.session.arrange(b, replace(stands(b), hp=7))
        app.after_edit()
        await jab(app, pilot, trio[0])
        await press(pilot, "u")
        assert app.actor["name"] == "B" and R.st(b)["hp"] == 7
        await press(pilot, "u")
        assert app.actor["name"] == "A" and R.st(b)["hp"] == full

    run(app, test)


# =========================================================================== the narrator


def test_a_fresh_start_after_an_edit(trio):
    """Scenario "A fresh start after an edit": only the turn after it, from how they stand then, with no old passage."""
    a, b, _ = trio
    session = a.session

    def hit() -> None:
        session.act(R.Command(actor=a, action=common("jab"), target=b, others=()), ScriptedDice(HIT))

    hit()
    session.tell("An old passage.", session.entries[-1]["n"], "scripted")
    hit()
    edit(b, hp=1, conditions=frozenset({"prone"}))
    hit()
    win = NR.window(session.entries)
    req = NR.request(session, win)
    assert len(req.turns) == 1 and not req.earlier and req.last_lines == ()
    assert any(s.startswith("B is barely standing, is on the ground") for s in req.standing)
    old = NR.last_tell(session.entries)
    assert len(NR.request(session, NR.retold_window(session.entries, old), upto=old).turns) == 1  # its own turn still
