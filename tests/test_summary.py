"""The narrator's summary: `ev["summary"]` from resolve() and upkeep(), the whole turn in plain words without
rolls, stats or HP numbers, and the TUI's "[...]" line in its own color at the end of every real turn.

Synthetic fighters (every stat 5, 20 HP): (6, 5) is a plain hit, (10, 1) a crit, (1, 10) a miss.
"""

from __future__ import annotations

import asyncio

import pytest
from textual.widgets import OptionList

from fights import fight as F
from fights.present.fight.screen import FightPresenter
from fights.engine import narration as N
from fights.engine import resolve as R
from conftest import ScriptedDice, action, common, initiative, rec, put
from fight_harness import press, settled, start

HIT, CRIT, MISS = {"attack": 6, "defense": 5}, {"attack": 10, "defense": 1}, {"attack": 1, "defense": 10}


def is_summary(line: str) -> bool:
    return line.startswith("[") and line.endswith(".]")  # beat lines are "[act] ...", not closed by "]"


def run(a, act, b, rng, scene=None):
    return N.summary(a.session.resolve(R.Command(actor=a, action=act, target=b, others=scene or [a, b]), rng))


class TestWording:
    @pytest.mark.parametrize(
        "dmg, word",
        [(1, "a glancing blow"), (2, "a solid hit"), (4, "a heavy hit"), (7, "a brutal hit"), (30, "a brutal hit")],
    )
    def test_severity(self, dmg, word):
        assert R.severity(dmg, 20) == word

    def test_hit_with_damage_and_conditions(self, pair):
        a, b = pair
        act = action(name="haymaker", damage="1d4", on_hit=["dazed"])
        assert run(a, act, b, ScriptedDice(HIT | {"damage": 3})) == "A: haymaker against B: a solid hit. B is dazed."

    def test_crit(self, pair):
        a, b = pair
        text = run(a, action(name="haymaker", damage="1d4"), b, ScriptedDice(CRIT | {"damage": 4}))
        assert text.startswith("A: haymaker against B: a heavy hit, perfectly placed.")

    def test_miss(self, pair):
        a, b = pair
        act = action(name="haymaker", damage="1d8", on_miss_self=["off_balance"])
        assert run(a, act, b, ScriptedDice(MISS)) == "A: haymaker against B, but it misses. A is off balance."

    def test_description_follows_the_name(self, pair):
        a, b = pair
        act = action(name="the Glasgow kiss", description="a headbutt to the face", damage="1d4")
        assert (
            run(a, act, b, ScriptedDice(HIT | {"damage": 3}))
            == "A: the Glasgow kiss (a headbutt to the face) against B: a solid hit."
        )

    def test_narration_replaces_the_description(self, pair):
        a, b = pair
        act = action(
            name="the Glasgow kiss",
            description="headbutt: STR vs END, dazes on a good hit",  # the game's text
            narration="a headbutt to the face",
            damage="1d4",
        )
        assert (
            run(a, act, b, ScriptedDice(HIT | {"damage": 3}))
            == "A: the Glasgow kiss (a headbutt to the face) against B: a solid hit."
        )
        act = action(name="the Glasgow kiss", narration="a headbutt to the face", damage="1d4")  # no description
        assert run(a, act, b, ScriptedDice(HIT | {"damage": 3})).startswith(
            "A: the Glasgow kiss (a headbutt to the face) against"
        )

    def test_the_words_for_a_landing(self, pair):
        a, b = pair
        act = action(
            name="gut rake",
            narration="drives its claws at the gut",
            narration_hit="the claws tearing out sideways",
            narration_crit="the claws opening the belly wide",
            damage="1d4",
        )
        head = "A: gut rake (drives its claws at the gut) against B"
        assert run(a, act, b, ScriptedDice(HIT | {"damage": 3})) == f"{head}: a solid hit, the claws tearing out sideways."
        assert run(a, act, b, ScriptedDice(CRIT | {"damage": 3})).startswith(
            f"{head}: a heavy hit, the claws opening the belly wide."
        )
        assert run(a, act, b, ScriptedDice(MISS)).startswith(f"{head}, but it misses.")

    def test_a_crit_without_its_own_words(self, pair):
        a, b = pair
        act = action(name="gut rake", narration_hit="the claws tearing out sideways", damage="1d4")
        assert run(a, act, b, ScriptedDice(CRIT | {"damage": 3})).startswith(
            "A: gut rake against B: a heavy hit, perfectly placed, the claws tearing out sideways."
        )

    def test_the_words_for_a_landing_without_damage(self, pair):
        a, b = pair
        act = action(name="glare", narration_hit="and B looks away first")
        assert run(a, act, b, ScriptedDice(HIT)) == "A: glare against B: and B looks away first."
        assert run(a, act, b, ScriptedDice(CRIT)).startswith("A: glare against B: it works perfectly, and B looks")

    @pytest.mark.parametrize("bad", ["", "   ", 3, None])
    def test_the_words_for_a_landing_must_be_text(self, bad):
        for key in ("narration_hit", "narration_crit"):
            assert R.check_action_conditions(action(**{key: bad})) == f"{key} must be a non-empty string"

    @pytest.mark.parametrize("bad", ["", "   ", 3, None])
    def test_narration_must_be_text(self, bad):
        assert R.check_action_conditions(action(narration=bad)) == "narration must be a non-empty string"
        assert R.check_action_conditions(action(narration="a jab")) is None

    def test_no_numbers_and_the_target_state(self, pair):
        a, b = pair
        R.st(b)["hp"] = 7  # 7 - 4 = 3 of 20 left; the nerve check (9) passes
        text = run(a, action(name="kick", damage="1d4"), b, ScriptedDice(HIT | {"damage": 4, "nerve": 9}))
        assert text == "A: kick against B: a heavy hit. B looks barely standing."

    def test_self_actions_say_their_effects(self, pair):
        a, b = pair
        assert run(a, common("guard"), None, ScriptedDice()) == "A covers up."
        assert (
            run(a, common("wait"), None, ScriptedDice())
            == "A: do nothing (too spent or stunned to act, and lets the moment pass)."
        )

    def test_movement_and_range(self, pair):
        a, b = pair
        R.set_range_scene(a, b, "apart")
        assert run(a, common("close_in"), b, ScriptedDice()) == (
            "A closes in on B. A: close the distance facing B. They are within arm's reach."
        )

    def test_numbers_in_flags_are_reworded(self, pair):
        a, b = pair
        R.st(b)["conditions"]["bleeding"] = [3, 3]
        put(
            b,
            submission_hold={
                "by": "A",
                "action": "lock",
                "name": "lock",
                "escape_penalty": 0,
                "hold": {"damage": "1d4"},
            },
        )
        ev = rec(R.upkeep_scene(b, ScriptedDice({"hold_damage": 2})))
        assert "B loses 2 HP to bleeding" in ev["flags"] and "B takes 2 damage from the hold" in ev["flags"]
        assert ev["summary"] == ("B does nothing. B keeps bleeding. B is held in a lock. B is hurt by the hold.")

    def test_skipped_turns(self, pair):
        a, b = pair
        R.st(b)["hp"] = 0
        R.st(b)["conditions"]["down"] = None
        assert N.summary(R.upkeep_scene(b, ScriptedDice())).startswith("B is down.")
        R.st(a)["conditions"]["unconscious"] = 2
        assert N.summary(R.upkeep_scene(a, ScriptedDice())) == "A is out cold."

    def test_events(self, pair):
        a, b = pair
        R.st(b)["hp"] = 3
        text = run(a, action(name="haymaker", damage="1d8"), b, ScriptedDice(HIT | {"damage": 8}))
        assert text == "A: haymaker against B: a brutal hit. B goes down."

    def test_compelled(self, pair):
        a, b = pair
        R.set_range_scene(a, b, "apart")
        a["stats"]["WIT"] = 7
        text = run(a, common("compel_duel"), b, ScriptedDice({"attack": 4, "defense": 5}))  # 4 + 7 vs 5 + 5: margin 1
        assert (
            text
            == "A: call them out (points at them across the room and dares them to come and settle it) against B: it works. B is compelled to use close in against A."
        )


class TestTUI:
    def drive(self, chars, test, init=()):
        from test_fight import RecordingApp

        app = RecordingApp(chars, "", None)
        app.dice = initiative(chars, init)

        async def go():
            async with app.run_test(size=(180, 60)) as pilot:
                await start(app, pilot)
                await test(app, pilot)

        asyncio.run(go())
        return app

    def test_summary_closes_every_real_turn(self, make_char, monkeypatch):
        a, b = (
            make_char("A", initiative=9),
            make_char("B", initiative=1, current={"hp": 0, "conditions": {"down": None}}),
        )
        c = make_char("C", initiative=0)
        styles = []
        orig = FightPresenter.log_line

        def spy(self, text, style=""):
            styles.append((text, style))
            orig(self, text, style)

        monkeypatch.setattr(FightPresenter, "log_line", spy)

        async def t(app, pilot):
            ol = app.query_one("#actions", OptionList)
            ol.highlighted = ol.get_option_index("guard")
            await settled(pilot)
            app.action_dry_run()
            await settled(pilot)
            assert not any(is_summary(x) for x in app.logged)  # dry runs aren't narrated
            app.action_act()
            await settled(pilot)
            summaries = [x for x in app.logged if is_summary(x)]
            assert summaries == ["[A covers up.]", "[B is down.]"]
            i = app.logged.index("[A covers up.]")
            assert app.logged[i + 1].startswith("--- Turn 2: B")  # the last line of A's turn
            assert {s for x, s in styles if is_summary(x)} == {F.SUMMARY_STYLE}
            assert all(s != F.SUMMARY_STYLE for x, s in styles if not is_summary(x))

        self.drive([a, b, c], t, init=(1, 1, 1))

    def textual_drive(self, chars, test, init=()):
        """drive() on FightApp under the adapter: the log's mouse selection is Textual's (the adapter's tests)."""
        from test_fight import TextualApp
        from tui import start as tstart

        app = TextualApp(chars, "", None)
        app.fight.dice = initiative(chars, init)

        async def go():
            async with app.run_test(size=(180, 60)) as pilot:
                await tstart(app, pilot)
                await test(app, pilot)

        asyncio.run(go())
        return app

    @pytest.mark.tui_fight
    def test_log_text_can_be_selected_and_copied(self, make_char):
        a, b = make_char("A", initiative=9), make_char("B", initiative=1)

        async def t(app, pilot):
            log = app.query_one("#log", F.SelectableLog)
            log.clear()
            app.fight.log_line("[A covers up.]", F.SUMMARY_STYLE)
            app.fight.log_line("second line")
            app.redrawn()
            await settled(pilot)
            # drag over the first row of text (inside the border) from its first cell to the end of "covers"
            await pilot.mouse_down(app.query_one("#logpane"), offset=(1, 1))
            await pilot.hover(app.query_one("#logpane"), offset=(9, 1))
            await pilot.mouse_up(app.query_one("#logpane"), offset=(9, 1))
            await settled(pilot)
            assert app.screen.get_selected_text() == "[A covers"
            highlight = app.screen.get_component_rich_style("screen--selection").bgcolor
            row = list(log.render_line(0))  # the selected part is highlighted but keeps the summary's color
            picked = "".join(seg.text for seg in row if seg.style.bgcolor == highlight)
            assert picked == "[A covers"
            assert {seg.style.color.name for seg in row if seg.style.bgcolor == highlight} == {"#ff9e3d"}
            await press(pilot, "ctrl+c")  # copies instead of quitting while something is selected
            assert app.clipboard == "[A covers"
            assert app.is_running and app.screen.get_selected_text() is None

        self.textual_drive([a, b], t, init=(1, 1))

    @pytest.mark.tui_fight
    def test_selection_starting_past_a_short_line(self, make_char):
        a, b = make_char("A", initiative=9), make_char("B", initiative=1)

        async def t(app, pilot):
            log = app.query_one("#log", F.SelectableLog)
            log.clear()
            app.fight.log_line("short")
            app.fight.log_line("a much longer second line")
            app.redrawn()
            await settled(pilot)
            # from past the end of "short" to the start of the next line: used to crash while rendering
            await pilot.mouse_down(app.query_one("#logpane"), offset=(20, 1))
            await pilot.hover(app.query_one("#logpane"), offset=(1, 2))
            await pilot.mouse_up(app.query_one("#logpane"), offset=(1, 2))
            await settled(pilot)
            for y in range(3):
                log.render_line(y)
            assert app.screen.get_selected_text().endswith("a")

        self.textual_drive([a, b], t, init=(1, 1))

    def test_s_copies_the_latest_summary(self, make_char):
        a, b = make_char("A", initiative=9), make_char("B", initiative=1)

        async def t(app, pilot):
            await press(pilot, "s")  # nothing narrated yet
            assert app.clipboard == "" and app.notes[-1] == ("No summary yet", "warning")
            ol = app.query_one("#actions", OptionList)
            for summary in ("[A covers up.]", "[B covers up.]"):
                ol.highlighted = ol.get_option_index("guard")
                await settled(pilot)
                app.action_act()
                await settled(pilot)
                await press(pilot, "s")
                assert app.clipboard == summary

        self.drive([a, b], t, init=(1, 1))

    def test_s_copies_the_skipped_turns_with_the_played_one(self, make_char):
        a, c = make_char("A", initiative=9), make_char("C", initiative=0)
        b = make_char("B", initiative=1, current={"hp": 0, "conditions": {"down": None}})
        d = make_char("D", initiative=0, current={"hp": 3, "conditions": {"unconscious": 5}})

        async def t(app, pilot):
            ol = app.query_one("#actions", OptionList)
            ol.highlighted = ol.get_option_index("guard")
            await settled(pilot)
            app.action_act()  # A plays, then B (down) and D (out cold) are skipped on their own
            await settled(pilot)
            assert app.actor["name"] == "C"
            await press(pilot, "s")
            assert app.clipboard == "[A covers up.]\n[B is down.]\n[D is out cold.]"
            assert app.notes[-1] == ("3 summaries copied", "information")
            ol.highlighted = ol.get_option_index("guard")
            await settled(pilot)
            app.action_act()  # C plays: a new group, then A is up
            await settled(pilot)
            await press(pilot, "s")
            assert app.clipboard == "[C covers up.]"

        self.drive([a, b, d, c], t, init=(1, 1, 1, 1))


class TestFates:
    """Nothing about the dead but that they're dead; little about the downed; no distance to a corpse."""

    SQUEEZE = dict(name="squeeze", category="grapple", damage="1d4", on_hit=["dazed", "bleeding"], set_range="clinch")

    def test_dead_target(self, pair):
        a, b = pair
        R.st(b)["hp"] = -9  # down already; the hit takes them past -max_hp/2 (-10)
        R.st(b)["conditions"]["down"] = None
        text = run(a, action(**self.SQUEEZE), b, ScriptedDice(HIT | {"damage": 4}))
        assert text == "A: squeeze against B: a heavy hit, perfectly placed. B is dead."  # down: easy to hit

    def test_downed_target_keeps_what_still_matters(self, pair):
        a, b = pair
        R.st(b)["hp"] = 2
        text = run(a, action(**self.SQUEEZE), b, ScriptedDice(HIT | {"damage": 4}))
        assert "B is dazed" not in text and "B is bleeding" in text and "B goes down" in text
        assert "They are locked together" in text  # down, not dead: still in the clinch

    def test_actor_who_bleeds_out(self, pair):
        a, b = pair
        R.st(a)["hp"] = 1
        R.st(a)["conditions"]["bleeding"] = [3] * 12  # 12 HP at the end of the turn: past -10
        text = run(
            a, action(**dict(self.SQUEEZE, self_conditions=["off_balance"])), b, ScriptedDice(HIT | {"damage": 1})
        )
        assert "A is dead" in text and "A is off balance" not in text and "ocked together" not in text
        assert "B is dazed" in text  # the target is fine: theirs are told
