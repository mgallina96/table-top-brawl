"""The fight screen's three layers of keys (openspec/specs/keyboard): what a letter does whatever has the focus, `v` by
the focused panel, the ctrl+k list and the keys screen, on the presenter harness.

The panels' keys are in tests/test_panel_keys_fight.py; what the browser answers by itself in
web/client/test/screen.test.ts and tests/test_web_keyboard.py; peace's and the world's keys beside their screens' tests.
"""

from __future__ import annotations

import pytest

from conftest import ScriptedDice
from fight_harness import press, settled
from fights.present.fight import screens as FDS
from fights.present.presenter import KeysPresenter, MorePresenter
from test_fight import drive, duo, on_map  # noqa: F401
from test_hit_spot import duo as aimed  # noqa: F401  its `poke` can be aimed

NEAR = ((2, 4), (3, 4))
OLD = ("M", "D", "V", "Z", "b", "e", "0", "3")


def fighting(duo, t, **kw) -> object:
    """`t` in a fight of the duo, side by side, the first to act up."""
    (a, b), (at, to) = duo, NEAR
    return drive(on_map((a, *at), (b, *to)), t, init=(5, 1), **kw)


def state_of(app) -> tuple:
    """What a key could change of the fight and of what is picked."""
    return (
        *(len(app.session.entries), app.actor["name"], app.action_id, app.target_id, app.dest, app.focused, app.whole),
        *(set(app.unseen), tuple(app.overlays), app.rulers, app.motion, app.show_blocked, app.strip_size, app.auto),
    )


def test_the_same_on_the_map(aimed):
    """Scenario "The same on the map": `h`, `l` and `c` with the map focused do what they do from the actions, and the
    map's cursor stays."""

    async def t(app, pilot):
        app.action_id = "poke"
        app.actions.set_target("B")
        app.actions.rebuild_actions()
        for key in ("h", "l", "c"):
            seen = []
            for focus in ("a", "m"):
                await press(pilot, focus)
                at = app.maps["map"].cursor
                await press(pilot, key)
                seen.append((type(app.harness.presenter).__name__, app.focused if key == "l" else None))
                assert app.maps["map"].cursor in ({at} if app.focused == "map" else {at, None})
                if app.harness.presenter is not app:
                    await press(pilot, "escape")
            assert seen[0] == seen[1], key
            assert key != "h" or seen[0][0] == FDS.SpotPick.__name__

    fighting(aimed, t)


@pytest.mark.parametrize("focus", ["a", "m", "l"])
def test_old_letters(duo, focus):
    """Scenario "Old letters": the keys of before do nothing, whatever has the focus."""

    async def t(app, pilot):
        await press(pilot, focus)
        before = state_of(app)
        for key in OLD:
            await press(pilot, key)
            assert app.harness.presenter is app and state_of(app) == before, key

    fighting(duo, t)


def test_a_dry_run(duo):
    """Scenario "A dry run": `X` shows it and plays nothing."""

    async def t(app, pilot):
        app.action_id = "jab"
        app.actions.set_target("B")
        app.actions.rebuild_actions()
        played = len(app.session.entries)
        app.dice = ScriptedDice({"attack": 9, "defense": 5, "damage": 3})
        await press(pilot, "X")
        assert any(x.startswith("[DRY RUN") for x in app.logged)
        assert len(app.session.entries) == played and app.actor["name"] == "A"

    fighting(duo, t)


def test_by_the_focus(duo):
    """Scenario "By the focus": `v` on the actions, then on the fighters; on the log and the details, nothing."""

    async def t(app, pilot):
        blocked, order = app.show_blocked, app.status_mode
        await press(pilot, "a", "v")
        assert app.show_blocked != blocked and app.status_mode == order
        await press(pilot, "f", "v")
        assert app.show_blocked != blocked and app.status_mode != order
        before = state_of(app), app.status_mode
        await press(pilot, "l", "v", "d", "v", "l")
        app.focused = "side"
        assert (state_of(app), app.status_mode) == before

    fighting(duo, t)


# =========================================================================== ctrl+k


def lines(app) -> str:
    """The open list's text."""
    return "\n".join(app.harness.text(f"more{i}") for i in range(len(app.harness.presenter.rows)))


def test_one_key_more(duo):
    """Scenario "One key more": ctrl+k and `r`: the rulers, the list closed, the focus where it was."""

    async def t(app, pilot):
        await press(pilot, "f", "ctrl+k")
        assert isinstance(app.harness.presenter, MorePresenter) and "Rulers" in lines(app)
        await press(pilot, "r")
        assert app.rulers and app.harness.presenter is app and app.focused == "side"
        await press(pilot, "ctrl+k")
        assert next(x for x in lines(app).splitlines() if "Rulers" in x).rstrip().endswith("on")
        await press(pilot, "ctrl+k")
        assert app.harness.presenter is app

    fighting(duo, t)


def test_stepping(duo):
    """Scenario "Stepping": `+` twice: 0.4, then 0.2, the list open; Esc closes it."""

    async def t(app, pilot):
        app.delay = 0.8
        await press(pilot, "ctrl+k")
        for shown in ("0.8 s", "0.4 s", "0.2 s"):
            assert shown in lines(app)
            if shown != "0.2 s":
                await press(pilot, "+")
        assert app.delay == pytest.approx(0.2)
        await press(pilot, "escape")
        assert app.harness.presenter is app

    fighting(duo, t)


def test_a_stray_key(duo):
    """Scenario "A stray key": `x` in the list plays nothing and leaves it open."""

    async def t(app, pilot):
        before = state_of(app)
        await press(pilot, "ctrl+k", "x")
        assert isinstance(app.harness.presenter, MorePresenter) and state_of(app) == before

    fighting(duo, t)


def test_every_line_of_the_list(duo):
    """The list's keys, each with what it is now; every setting but the four steps closes it."""

    async def t(app, pilot):
        await press(pilot, "ctrl+k")
        keys = [b.key.removeprefix("ctrl+k ") for b in app.harness.presenter.rows]
        assert len(keys) == len(set(keys)) == 10  # noqa: PLR2004  the spec's ten
        assert all(app.more_value(b.action) for b in app.harness.presenter.rows)
        await press(pilot, "escape")
        for key in keys:
            await press(pilot, "ctrl+k", key)
            still = isinstance(app.harness.presenter, MorePresenter)
            assert still == (key in {"plus", "minus", "right_curly_bracket", "left_curly_bracket"}), key
            if still:
                await press(pilot, "escape")

    fighting(duo, t)


# =========================================================================== the keys screen


async def typed(app, pilot, text: str) -> KeysPresenter:
    """The keys screen opened, `text` typed in its filter."""
    await press(pilot, "question_mark")
    keys = app.harness.presenter
    assert isinstance(keys, KeysPresenter) and app.harness.focused == keys.FIELD
    app.harness.set_field(keys.FIELD, text)
    await settled(pilot)
    return keys


def test_every_key_listed(duo):
    """Scenario "Every key listed": the groups in order, `u ^z` on one row, the overlays as `^k o`."""

    async def t(app, pilot):
        await press(pilot, "question_mark")
        groups = dict(app.harness.presenter.groups)
        assert list(groups) == ["General", "Turn", "Panels", "AI", "Map", "Fight", "More"]
        assert "u ^z" in [r.keys for r in groups["Turn"]]
        assert next(r.keys for r in groups["More"] if "threat" in r.description) == "^k o"

    fighting(duo, t)


def test_find_and_run(duo):
    """Scenario "Find and run": "rulers" and Enter from the log: the rulers, the screen closed, the log focused."""

    async def t(app, pilot):
        await press(pilot, "l")
        await typed(app, pilot, "rulers")
        await press(pilot, "enter")
        assert app.harness.presenter is app and app.rulers and app.focused == "log"

    fighting(duo, t)


def test_a_row_of_the_maps_keys(duo):
    """A row of the focused map's keys focuses the map first."""

    async def t(app, pilot):
        await typed(app, pilot, "next fighter")
        await press(pilot, "enter")
        assert app.harness.presenter is app and app.focused == "map"

    fighting(duo, t)


def test_closing_changes_nothing(duo):
    """Scenario "Closing changes nothing": "undo" typed, then Esc; `?` in the empty field closes it too."""

    async def t(app, pilot):
        app.action_id = "jab"
        app.actions.set_target("B")
        app.dest = (4, 4)
        app.actions.rebuild_actions()
        before = state_of(app)
        await typed(app, pilot, "undo")
        await press(pilot, "escape")
        assert app.harness.presenter is app and state_of(app) == before
        await typed(app, pilot, "?")
        assert app.harness.presenter is app and state_of(app) == before

    fighting(duo, t)


def test_over_the_roster(duo):
    """Scenario "Over the roster": its own keys come before the General group."""

    async def t(app, pilot):
        await press(pilot, "F")
        assert isinstance(app.harness.presenter, FDS.RosterDialog)
        await press(pilot, "question_mark")
        names = [name for name, _ in app.harness.presenter.groups]
        assert names.index("General") > 0 and names[0] == FDS.RosterDialog.HELP_GROUP

    fighting(duo, t)
