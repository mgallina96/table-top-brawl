"""A fighter's rips (torn-clothes): what leaves one, where it is, how long it lasts.

One test per Scenario of the `torn-clothes` spec's rules (the pictures are Vitest's: web/client/test/tears.test.ts and
shoes.test.ts; the wire's in tests/test_web_mapview.py). Fighters are synthetic sheets in the test's fight; dice are
scripted by name.
"""

from __future__ import annotations

import copy
from collections import Counter

import pytest
from conftest import ScriptedDice, action, sheet
from test_campaigns import AIDA, WIN, WOLF, branching, start
from test_marks import OPEN
from test_soil import HIT, facing, heal, hit, strike
from test_spills import on_map, room

from fights.engine import dice as D
from fights.engine import rating
from fights.engine import resolve as R
from fights.engine import rest as RS
from fights.engine import rips as RIPS
from fights.engine import session as SE
from fights.engine import state as STATE
from fights.engine import tournament as T
from fights.engine import vocab

ONE = {"kind": "slashing", "hp": 4, "seed": 9, "part": "torso", "side": "front"}
TWO = {"kind": "fire", "hp": 2, "seed": 5, "part": "left_hand", "side": "back", "at": [3, 4]}


def rips(c) -> list[dict]:
    return RIPS.rips_of(R.st(c))


def short(c) -> list[tuple[str, int]]:
    return [(r["kind"], r["hp"]) for r in rips(c)]


class TestHitsLeaveRips:
    def test_a_cut_and_a_burn(self, make_char, fight):
        """Scenario "A cut and a burn": 5 slashing, then 3 and 2 HP from burning: one of 5 slashing, one of 5 fire."""
        a, b = facing(fight, make_char, "A", "B")
        hit(fight, a, b, strike("slashing"), {**HIT, "damage": 5})
        for stacks in ([2, 2, 2], [2, 2]):
            fight.set_status(b, {**R.st(b), "conditions": {"burning": stacks}})
            fight.upkeep(b, ScriptedDice())
        assert short(b) == [("slashing", 5), ("fire", 5)]
        for r in rips(b):
            assert set(r) <= {"kind", "hp", "seed", "part", "side", "at"}
            assert r["part"] in RIPS.PARTS and r["side"] in {"front", "back"}

    def test_what_leaves_none(self, make_char, fight):
        """Scenario "What leaves none": bleeding, poison and a `self_damage` step."""
        a, b = facing(fight, make_char, "A", "B", B={"current": {"conditions": {"bleeding": [5], "poisoned": [5]}}})
        fight.upkeep(b, ScriptedDice())
        hit(fight, a, b, action(on_hit=[{"step": "self_damage", "hp": 2}]), HIT)
        assert R.st(b)["hp"] < 20 and R.st(a)["hp"] == 18
        assert "rips" not in R.st(a) and "rips" not in R.st(b)

    def test_resistant(self, make_char, fight):
        """Scenario "Resistant": 6 of fire on one resistant to it: a rip of 3 HP."""
        a, b = facing(fight, make_char, "A", "B", B={"resistant": ["fire"]})
        hit(fight, a, b, strike("fire"), {**HIT, "damage": 6})
        assert short(b) == [("fire", 3)]

    def test_same_dice(self, monkeypatch):
        """Scenario "Same dice": a seeded duel draws the same dice with rips kept or not; twice, the same rips."""
        made: list[D.Dice] = []
        init = D.Dice.__init__

        def recording(self, source=None, *, record=False) -> None:  # noqa: ARG001  every die recorded
            init(self, source, record=True)
            made.append(self)

        monkeypatch.setattr(D.Dice, "__init__", recording)
        burner = sheet("B", actions=[{**strike("fire"), "id": "torch", "name": "torch", "source": "B"}])
        real, written = RIPS.rip, []

        def keeping(status, parts, who, **kw) -> None:
            real(status, parts, who, **kw)
            written.append(copy.deepcopy(status.get("rips")))

        def play() -> tuple:
            made.clear()
            r = rating.duel(sheet("A"), burner, 5, R.common_actions(), max_turns=30)
            return [d.asked for d in made], r["winner"], r["turns"], r["dealt"], r["taken"]

        monkeypatch.setattr(RIPS, "rip", keeping)
        kept, first = play(), list(written)
        written.clear()
        assert play() == kept and written == first and any(first)
        monkeypatch.setattr(RIPS, "rip", lambda *_a, **_kw: None)
        assert play() == kept

    def test_a_long_fight(self, make_char, fight):
        """Scenario "A long fight": 60 hits of 1: 40 rips, 60 HP in all."""
        a, b = facing(fight, make_char, "A", "B", B={"hp": 200})
        for _ in range(60):
            fight.set_status(b, {**R.st(b), "hp": 200})  # no low-HP nerve check
            hit(fight, a, b, strike("slashing"), {**HIT, "damage": 1})
        assert len(rips(b)) == 40 and sum(r["hp"] for r in rips(b)) == 60

    def test_the_seed_is_the_fighters_and_the_hits(self):
        """Of the id, how many rips and the damage: another fighter's, the next one's and a worse one's are others."""
        seeds = {RIPS.seed_of(*v) for v in (("a", 0, "fire", 3), ("b", 0, "fire", 3), ("a", 1, "fire", 3), ("a", 0, "fire", 4))}
        assert len(seeds) == 4 and RIPS.seed_of("a", 0, "fire", 3) in seeds

    def test_the_cell_they_stood_on(self, tmp_path, make_char, fight):
        """On a map a rip has its cell, a killing blow's too, for the shoe it may knock off."""
        a, b = make_char("A"), make_char("B", current={"hp": 3})
        on_map(fight, room(tmp_path, OPEN), (a, (5, 5)), (b, (6, 5)))
        hit(fight, a, b, strike("slashing"), {**HIT, "damage": 1, "nerve": 10})
        hit(fight, a, b, strike("fire"), {**HIT, "damage": 6})
        killed = R.st(b)
        assert killed["hp"] < 0 and [r["at"] for r in killed["rips"]] == [[6, 5], [6, 5]]


class TestWhere:
    def aimed(self, make_char, fight, spot: str | None, kind: str = "blunt") -> dict:
        a, b = facing(fight, make_char, "A", "B")
        act = {**strike(kind), "hit_spot": True}
        fight.act(R.Command(actor=a, action=act, target=b, spot=spot), ScriptedDice({**HIT, "damage": 3}))
        [r] = rips(b)
        return r

    @pytest.mark.parametrize(("spot", "part", "side"), [("the jaw", "head", "front"), ("the back", "torso", "back")])
    def test_aimed(self, make_char, fight, spot, part, side):
        """Scenario "Aimed": "the jaw" is the head's front, "the back" the torso's back."""
        r = self.aimed(make_char, fight, spot)
        assert (r["part"], r["side"]) == (part, side)

    def test_every_aim(self):
        """Each of vocab.SPOTS names a part; on the back only the two that say so; a limb's side is the seed's."""
        assert set(RIPS.AIMS) == set(vocab.SPOTS)
        for spot in vocab.SPOTS:
            places = {RIPS.place_of(seed, spot) for seed in range(40)}
            assert {part for part, _ in places} <= set(RIPS.PARTS)
            assert {side for _, side in places} == {"back" if spot in {"the back", "the back of the head"} else "front"}
            assert len(places) == (1 if RIPS.AIMS[spot] in {"head", "torso"} else 2)
        assert {p for s in range(20) for p, _ in [RIPS.place_of(s, "the shin")]} == {"left_lower_leg", "right_lower_leg"}

    def test_in_their_own_words(self, make_char, fight):
        """Scenario "In their own words": the part is by the seed, as with no aim."""
        r = self.aimed(make_char, fight, "right where it hurts")
        assert (r["part"], r["side"]) == RIPS.place_of(r["seed"])

    def test_all_over(self):
        """Scenario "All over": 2000 hits with no aim: 12% to 18% on the head, some on each part, 65% in front."""
        s = {"hp": 1}
        places = Counter()
        for n in range(2000):
            t = {}
            RIPS.rip(t, [("blunt", 1 + n % 7)], f"fighter {n}")
            places[t["rips"][0]["part"], t["rips"][0]["side"]] += 1
        parts = Counter()
        for (part, _side), n in places.items():
            parts[part] += n
        assert s == {"hp": 1}
        assert 0.12 <= parts["head"] / 2000 <= 0.18
        assert all(parts[p] for p in RIPS.PARTS)
        front = sum(n for (_p, side), n in places.items() if side == "front")
        assert 0.6 <= front / 2000 <= 0.7


class TestHowLong:
    def test_healed(self, make_char, fight):
        """Scenario "Healed": healed in full, they still have both."""
        a, b = facing(fight, make_char, "A", "B", B={"current": {"hp": 15, "rips": [ONE, TWO]}})
        hit(fight, a, b, heal(), {"heal": 5})
        assert R.st(b)["hp"] == 20 and rips(b) == [ONE, TWO]

    def test_recovered(self):
        """Between a tournament's matches they stay, without their cell: another map's."""
        s = {"hp": 6, "max_hp": 20, "stamina": 1, "max_stamina": 10, "conditions": {}, "rips": [ONE, TWO]}
        assert T.recover(s, who="B")["rips"] == [ONE, {k: v for k, v in TWO.items() if k != "at"}]

    def test_a_nights_sleep(self):
        """Scenario "A night's sleep": a world's rest leaves no `rips`."""
        out = RS.slept({"hp": 3, "max_hp": 20, "stamina": 1, "conditions": {}, "rips": [ONE]})
        assert out["hp"] == 20 and "rips" not in out

    def test_a_short_rest_leaves_them(self):
        assert RS.short_rest({"hp": 3, "max_hp": 20, "rips": [ONE]})["rips"] == [ONE]

    def test_undo(self, tmp_path, make_char, fight):
        """Scenario "Undo": the rips are what they were before it; and the replay's are the fight's."""
        a, b = facing(fight, make_char, "A", "B", B={"current": {"rips": [ONE]}})
        hit(fight, a, b, strike("slashing"), {**HIT, "damage": 4})
        assert len(rips(b)) == 2
        after = rips(b)
        assert SE.replay(tmp_path / "fight").state.fighters["B"]["rips"] == after
        fight.undo()
        assert rips(b) == [ONE]

    def test_undo_of_a_tick(self, make_char, fight):
        """One that grew is as large as it was, too."""
        b = make_char("B", current={"rips": [ONE, TWO], "conditions": {"burning": [2, 2]}})
        a = make_char("A")
        fight.set_range(a, b, "striking")
        before = copy.deepcopy(rips(b))
        s = STATE.copy_status(R.st(b))
        RIPS.rip(s, [("fire", 3)], "B", cause="burning")
        assert s["rips"][1]["hp"] == 5 and rips(b) == before

    def test_saved_with_the_fight(self, tmp_path, make_char, fight):
        a, b = facing(fight, make_char, "A", "B")
        hit(fight, a, b, strike("acid"), {**HIT, "damage": 4})
        again = R.open_fight(tmp_path / "fight", sheets=[str(tmp_path / "A.json"), str(tmp_path / "B.json")])
        assert again.state.fighters["B"]["rips"] == rips(b)

    def test_into_the_next_fight(self, tmp_path):
        """Scenario "Into the next fight": the campaign's next fight opens with the same rip, with no cell."""
        state = start(tmp_path, branching(tmp_path), picks=(AIDA, WOLF))
        state.open_step(state.living())
        out = {f: state.fresh(f) for f in state.current["fighters"]}
        out["aida_grassi"] = out["aida_grassi"] | {"hp": 4, "rips": [ONE, TWO]}
        state.record_step(WIN, out, {})
        want = [ONE, {k: v for k, v in TWO.items() if k != "at"}]
        assert state.status["aida_grassi"]["rips"] == want
        m = state.open_step(state.living())
        assert m["session"].state.fighters["aida_grassi"]["rips"] == want
