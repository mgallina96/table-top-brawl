"""A fighter's soil (fighter-soil): what adds to it, what cleans it, where it goes.

One test per Scenario of the `fighter-soil` spec (the browser's are in tests/test_web_mapview.py and
web/client/test/bloodied.test.ts). Fighters are synthetic sheets in the test's fight; dice are scripted by name.
"""

from __future__ import annotations

import pytest
from conftest import ScriptedDice, action, sheet
from test_campaigns import AIDA, WIN, WOLF, branching, start
from test_spills import CORRIDOR, FAIL, ghoul, on_map, rec_at, room, wait, with_spills

from fights.engine import dice as D
from fights.engine import events as EV
from fights.engine import rating
from fights.engine import resolve as R
from fights.engine import rest as RS
from fights.engine import session as SE
from fights.engine import soil as SOIL
from fights.engine import state as STATE
from fights.engine import tournament as T
from fights.engine import vocab

HIT = {"attack": 6, "defense": 5}  # a hit, no crit


def soil(c) -> dict:
    return SOIL.soil_of(R.st(c))


def strike(kind: str) -> dict:
    """A 1d6 hit of damage type `kind` (no stat added)."""
    return action(on_hit=[{"step": "damage", "dice": "1d6", "type": kind}])


def heal() -> dict:
    """A sure heal of 1d8 on the target."""
    a = action(auto=True, on_hit=[{"step": "heal", "dice": "1d8"}])
    a["category"] = "recovery"
    return a


def hit(fight, a, b, act: dict, dice: dict) -> EV.Outcome:
    return fight.act(R.Command(actor=a, action=act, target=b), ScriptedDice(dice))


def facing(fight, make_char, *names, **kw) -> list:
    out = [make_char(n, **kw.get(n, {})) for n in names]
    fight.set_range(out[0], out[1], "striking")
    return out


class TestDamageSoils:
    def test_the_looks(self):
        assert set(vocab.SOIL_LOOKS) == set(vocab.DAMAGE_TYPES)  # every damage type leaves a look
        assert {vocab.SOIL_LOOKS[k] for k in ("blunt", "slashing", "piercing", "bleed")} == {"blood"}

    def test_a_cut_and_a_burn(self, make_char, fight):
        """Scenario "A cut and a burn": 5 slashing, then 3 HP from a burning tick."""
        a, b = facing(fight, make_char, "A", "B")
        hit(fight, a, b, strike("slashing"), {**HIT, "damage": 5})
        fight.set_status(b, {**R.st(b), "conditions": {"burning": [2, 2, 2]}})
        out = fight.upkeep(b, ScriptedDice())
        assert out.first(EV.Damaged).parts == (("fire", 3),)
        assert R.st(b)["soil"] == {"blood": 5, "burnt": 3}

    def test_what_was_taken_not_what_was_rolled(self, make_char, fight):
        """Scenario "What was taken, not what was rolled": resistant to fire, a 6 of fire soils 3."""
        a, b = facing(fight, make_char, "A", "B", B={"resistant": ["fire"]})
        hit(fight, a, b, strike("fire"), {**HIT, "damage": 6})
        assert soil(b) == {"burnt": 3}

    def test_immune_stays_clean(self, tmp_path, make_char, fight):
        """Scenario "Immune stays clean": a ghoul fails the check in acid and keeps no acid soil."""
        grid = room(tmp_path, CORRIDOR)
        g, b = ghoul(make_char), make_char("B")
        on_map(fight, grid, (g, (1, 1)), (b, (7, 1)))
        with_spills(fight, rec_at((2, 1)))
        wait(fight, g, ScriptedDice({"cell_check": FAIL, "cell_damage": 3}), to=(3, 1))
        assert "acid" not in soil(g) and "soil" not in R.st(g)

    def test_a_price_is_not_dirt(self, make_char, fight):
        """Scenario "A price is not dirt": a `self_damage` of 2 leaves the soil as it was."""
        a, b = facing(fight, make_char, "A", "B", A={"current": {"soil": {"blood": 4}}})
        reckless = action(on_hit=[{"step": "self_damage", "hp": 2}])
        hit(fight, a, b, reckless, HIT)
        assert R.st(a)["hp"] == 18 and soil(a) == {"blood": 4}

    def test_capped(self, make_char, fight):
        """Scenario "Capped": 20 max HP, blood 18, 5 piercing: blood 20."""
        a, b = facing(fight, make_char, "A", "B", B={"current": {"soil": {"blood": 18}}})
        hit(fight, a, b, strike("piercing"), {**HIT, "damage": 5})
        assert soil(b) == {"blood": 20}

    def test_same_dice(self, monkeypatch):
        """Scenario "Same dice": a seeded duel draws the same dice, and goes the same way, with soil kept or not."""
        made: list[D.Dice] = []
        init = D.Dice.__init__

        def recording(self, source=None, *, record=False) -> None:  # noqa: ARG001  every die recorded
            init(self, source, record=True)
            made.append(self)

        monkeypatch.setattr(D.Dice, "__init__", recording)
        burner = sheet("B", actions=[{**strike("fire"), "id": "torch", "name": "torch", "source": "B"}])

        def play() -> tuple:
            made.clear()
            r = rating.duel(sheet("A"), burner, 5, R.common_actions(), max_turns=30)
            return [d.asked for d in made], r["winner"], r["turns"], r["dealt"], r["taken"]

        kept = play()
        written: list = []
        real = SOIL.soil
        monkeypatch.setattr(SOIL, "soil", lambda s, parts: written.append(parts) or real(s, parts))
        assert play() == kept and written  # soil was written in this fight
        monkeypatch.setattr(SOIL, "soil", lambda s, parts: None)
        monkeypatch.setattr(SOIL, "clean", lambda s, amount, who="": None)
        assert play() == kept


class TestHealingCleans:
    def test_a_small_heal(self, tmp_path, make_char, fight):
        """Scenario "A small heal": blood 6, burnt 2, healed 3: soil 5, no look grows, the replay agrees."""
        a, b = facing(fight, make_char, "A", "B", B={"current": {"hp": 12, "soil": {"blood": 6, "burnt": 2}}})
        out = hit(fight, a, b, heal(), {"heal": 3})
        assert out.first(EV.Healed).amount == 3
        after = soil(b)
        assert sum(after.values()) == 5
        assert after.get("blood", 0) <= 6 and after.get("burnt", 0) <= 2
        assert SE.replay(tmp_path / "fight").state.fighters["B"]["soil"] == R.st(b)["soil"]

    def test_the_picks_are_weighted_and_seeded(self):
        s = {"hp": 10, "max_hp": 20, "soil": {"blood": 6, "burnt": 2}}
        once, twice = dict(s), dict(s)
        SOIL.clean(once, 3, "B")
        SOIL.clean(twice, 3, "B")
        assert once["soil"] == twice["soil"]
        firsts = {"blood": 0, "burnt": 0}
        for i in range(400):
            t = {"soil": {"blood": 6, "burnt": 2}}
            SOIL.clean(t, 1, f"F{i}")
            firsts["blood" if t["soil"].get("blood", 0) < 6 else "burnt"] += 1
        assert firsts["blood"] > 2 * firsts["burnt"] > 0  # three to one, by weight

    def test_more_heal_than_dirt(self, make_char, fight):
        """Scenario "More heal than dirt": acid 2, healed 7: clean."""
        a, b = facing(fight, make_char, "A", "B", B={"current": {"hp": 5, "soil": {"acid": 2}}})
        hit(fight, a, b, heal(), {"heal": 7})
        assert soil(b) == {} and "soil" not in R.st(b)

    def test_a_heal_past_the_max_cleans_what_it_gives(self, make_char, fight):
        a, b = facing(fight, make_char, "A", "B", B={"current": {"hp": 18, "soil": {"blood": 5}}})
        hit(fight, a, b, heal(), {"heal": 7})
        assert soil(b) == {"blood": 3}  # 2 HP back, not 7

    def test_a_nights_sleep(self):
        """Scenario "A night's sleep": a world's rest gives the HP back and leaves no soil."""
        out = RS.slept({"hp": 3, "max_hp": 20, "stamina": 1, "conditions": {}, "soil": {"blood": 9, "acid": 4}})
        assert out["hp"] == 20 and "soil" not in out

    def test_a_short_rest_cleans_what_it_gives(self):
        out = RS.short_rest({"hp": 3, "max_hp": 20, "soil": {"blood": 17}})
        assert out["hp"] == 13 and out["soil"] == {"blood": 7}

    def test_between_matches(self):
        """Scenario "Between matches": recover() gives 10 of 20 back, and leaves no soil at all."""
        s = {"hp": 6, "max_hp": 20, "stamina": 1, "max_stamina": 10, "conditions": {}}
        out = T.recover(s | {"soil": {"blood": 14, "burnt": 3}}, who="B")
        assert out["hp"] == 16 and "soil" not in out


class TestCarried:
    def test_undo(self, make_char, fight):
        """Scenario "Undo": a soiling hit undone leaves the soil as before it."""
        a, b = facing(fight, make_char, "A", "B", B={"current": {"soil": {"burnt": 2}}})
        hit(fight, a, b, strike("slashing"), {**HIT, "damage": 4})
        assert soil(b) == {"burnt": 2, "blood": 4}
        fight.undo()
        assert soil(b) == {"burnt": 2}

    def test_saved_with_the_fight(self, tmp_path, make_char, fight):
        a, b = facing(fight, make_char, "A", "B")
        hit(fight, a, b, strike("acid"), {**HIT, "damage": 4})
        again = R.open_fight(tmp_path / "fight", sheets=[str(tmp_path / "A.json"), str(tmp_path / "B.json")])
        assert again.state.fighters["B"]["soil"] == {"acid": 4}

    def test_copy_status_copies_the_soil(self):
        s = {"hp": 1, "soil": {"blood": 2}}
        c = STATE.copy_status(s)
        c["soil"]["blood"] = 9
        assert s["soil"] == {"blood": 2}

    def test_into_the_next_fight(self, tmp_path):
        """Scenario "Into the next fight": the campaign's next fight opens with the soil the fighter was carried with."""
        state = start(tmp_path, branching(tmp_path), picks=(AIDA, WOLF))
        state.open_step(state.living())
        out = {f: state.fresh(f) for f in state.current["fighters"]}
        out["aida_grassi"] = out["aida_grassi"] | {"hp": 4, "soil": {"blood": 20, "burnt": 6}}
        state.record_step(WIN, out, {})
        carried = state.status["aida_grassi"]["soil"]
        assert carried and sum(carried.values()) == 26 - 15  # recovery cleaned what it gave back (15 HP)
        m = state.open_step(state.living())
        assert m["session"].state.fighters["aida_grassi"]["soil"] == carried


@pytest.mark.parametrize("kind", ["bleeding", "poisoned"])
def test_a_tick_soils_by_its_type(make_char, fight, kind):
    b = make_char("B", current={"conditions": {kind: [5]}})
    fight.upkeep(b, ScriptedDice())
    assert soil(b) == {"bleeding": {"blood": 1}, "poisoned": {"poison": 1}}[kind]
