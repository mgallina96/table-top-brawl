"""The narrator's summary: `ev["summary"]` from resolve() and upkeep(), the whole turn in plain words without
rolls, stats or HP numbers, and the TUI's "» " line in its own color at the end of every real turn.

Synthetic fighters (every stat 5, 20 HP): (6, 5) is a plain hit, (10, 1) a crit, (1, 10) a miss.
"""

from __future__ import annotations

import asyncio

import pytest
from textual.widgets import OptionList

import fight as F
import resolve as R
from conftest import ScriptedRNG, action, common

HIT, CRIT, MISS = (6, 5), (10, 1), (1, 10)


@pytest.fixture(autouse=True)
def _own_pool(tmp_path, monkeypatch):
    monkeypatch.setattr(R, "POOL_PATH", tmp_path / "objects.json")
    monkeypatch.setattr(R, "POOL", [])


def run(a, act, b, rng, scene=None):
    return R.resolve(a, act, b, None, rng, scene or [a, b])["summary"]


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
        assert run(a, act, b, ScriptedRNG(*HIT, 3)) == "A: haymaker against B: a solid hit. B is dazed."

    def test_crit(self, pair):
        a, b = pair
        text = run(a, action(name="haymaker", damage="1d4"), b, ScriptedRNG(*CRIT, 4))
        assert text.startswith("A: haymaker against B: a heavy hit, perfectly placed.")

    def test_miss(self, pair):
        a, b = pair
        act = action(name="haymaker", damage="1d8", on_miss_self=["off_balance"])
        assert run(a, act, b, ScriptedRNG(*MISS)) == "A: haymaker against B, but it fails. A is off balance."

    def test_description_follows_the_name(self, pair):
        a, b = pair
        act = action(name="the Glasgow kiss", description="a headbutt to the face", damage="1d4")
        assert run(a, act, b, ScriptedRNG(*HIT, 3)) == "A: the Glasgow kiss (a headbutt to the face) against B: a solid hit."

    def test_no_numbers_and_the_target_state(self, pair):
        a, b = pair
        R.st(b)["hp"] = 7  # 7 - 4 = 3 of 20 left; the nerve check (9) passes
        text = run(a, action(name="kick", damage="1d4"), b, ScriptedRNG(*HIT, 4, 9))
        assert text == "A: kick against B: a heavy hit. B looks barely standing."

    def test_self_actions_say_their_effects(self, pair):
        a, b = pair
        assert run(a, common("guard"), None, ScriptedRNG()) == "A covers up."
        assert run(a, common("wait"), None, ScriptedRNG()) == "A: do nothing (too spent or stunned to act; the turn passes)."

    def test_movement_and_range(self, pair):
        a, b = pair
        R.set_range(a, b, "apart")
        assert run(a, common("close_in"), b, ScriptedRNG()) == (
            "A: close the distance facing B. They are within arm's reach."
        )

    def test_numbers_in_flags_are_reworded(self, pair):
        a, b = pair
        R.st(b)["conditions"]["bleeding"] = [3, 3]
        R.st(b)["submission_hold"] = {
            "by": "A", "action": "lock", "name": "lock", "escape_penalty": 0, "hold": {"damage": "1d4"},
        }
        ev = R.upkeep(b, ScriptedRNG(2))
        assert "B loses 2 HP to bleeding" in ev["flags"] and "B takes 2 damage from the hold" in ev["flags"]
        assert ev["summary"] == (
            "B does nothing and loses the turn. B keeps bleeding. B is held in a lock. B is hurt by the hold."
        )

    def test_skipped_turns(self, pair):
        a, b = pair
        R.st(b)["hp"] = 0
        R.st(b)["conditions"]["down"] = None
        assert R.upkeep(b, ScriptedRNG())["summary"].startswith("B is down and loses the turn.")
        R.st(a)["conditions"]["unconscious"] = 2
        assert R.upkeep(a, ScriptedRNG())["summary"] == "A is out cold and loses the turn."

    def test_events(self, pair):
        a, b = pair
        R.st(b)["hp"] = 3
        text = run(a, action(name="haymaker", damage="1d8"), b, ScriptedRNG(*HIT, 8))
        assert text == "A: haymaker against B: a brutal hit. B goes down."

    def test_compelled(self, pair):
        a, b = pair
        R.set_range(a, b, "apart")
        a["stats"]["WIT"] = 7
        text = run(a, common("compel_duel"), b, ScriptedRNG(4, 5))  # 4 + 7 vs 5 + 5: margin 1
        assert text == "A: call them out (points at them across the room and dares them to come and settle it) against B: it works. B is compelled to use close in against A."


class TestTUI:
    def drive(self, chars, test, init=()):
        from test_fight import RecordingApp

        app = RecordingApp(chars, "", None)
        app.rng = ScriptedRNG(*init)

        async def go():
            async with app.run_test(size=(180, 60)) as pilot:
                await pilot.pause()
                await test(app, pilot)

        asyncio.run(go())
        return app

    def test_summary_closes_every_real_turn(self, make_char, monkeypatch):
        a, b = make_char("A", initiative=9), make_char("B", initiative=1, current={"hp": 0, "conditions": {"down": None}})
        c = make_char("C", initiative=0)
        styles = []
        orig = F.FightApp.log_line

        def spy(self, text, style=""):
            styles.append((text, style))
            orig(self, text, style)

        monkeypatch.setattr(F.FightApp, "log_line", spy)

        async def t(app, pilot):
            ol = app.query_one("#actions", OptionList)
            ol.highlighted = ol.get_option_index("guard")
            await pilot.pause()
            app.action_dry_run()
            await pilot.pause()
            assert not any(x.startswith("» ") for x in app.logged)  # dry runs aren't narrated
            app.action_act()
            await pilot.pause()
            summaries = [x for x in app.logged if x.startswith("» ")]
            assert summaries == ["» A covers up.", "» B is down and loses the turn."]
            i = app.logged.index("» A covers up.")
            assert app.logged[i + 1].startswith("--- Turn 2: B")  # the last line of A's turn
            assert {s for x, s in styles if x.startswith("» ")} == {F.SUMMARY_STYLE}
            assert all(s != F.SUMMARY_STYLE for x, s in styles if not x.startswith("» "))

        self.drive([a, b, c], t, init=(1, 1, 1))
