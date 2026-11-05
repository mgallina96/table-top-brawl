"""Ground marks (map-effects): what leaves a mark, how the fight state keeps them, how they replay.

Maps are small rooms written to tmp_path (`room()`); fighters are synthetic sheets placed with `put()`; the dice are
scripted by name. Every scenario of "Marks on the ground are kept in the fight state", "What leaves a mark" and
"Marks replay with the fight".
"""

from __future__ import annotations

import copy
import json

import pytest

from conftest import ScriptedDice, action, common, status, use_grid
from fights.engine import ai as AI
from fights.engine import events as EV
from fights.engine import marks as MK
from fights.engine import resolve as R
from fights.engine import session as SE

WALL = {"name": "the wall", "tags": ["wall"], "blocks": True}
COUNTER = {"name": "the counter", "tags": ["bar"], "blocks": True, "opaque": False, "cost": 2}
OPEN = ["." * 14] * 12
MOLOTOV = {"name": "molotov", "tags": ["light", "throwable", "breakable", "molotov"], "damage": "1d4",
           "inflicts": ["burning"]}  # fmt: skip
BLEEDING = {"conditions": {"bleeding": [3]}}
BURNING = {"conditions": {"burning": 3}}
CRIT = {"attack": 10, "defense": 1, "damage": 1}
STRIKE = {"damage": "1d6"}
KILL = {"attack": 7, "defense": 6, "damage": 18}
KILLER = {"damage": "3d6"}


def room(tmp_path, rows, **legend) -> dict:
    path = tmp_path / f"room{len(list(tmp_path.glob('room*.json')))}.json"
    path.write_text(json.dumps({"name": "Room", "rows": rows, "legend": {"#": WALL, **legend}}), encoding="utf-8")
    return R.load_map(str(path))


def put(fight, grid, *placed):
    use_grid(fight, grid)
    for c, cell in placed:
        fight.place(c, cell)


def walk(a, to) -> R.Command:
    return R.Command(actor=a, action=common("wait"), others=(), to=to)


def kinds(fight, kind=None) -> list[tuple]:
    """(kind, cell) of every mark, in order (of `kind` only, when given)."""
    return [(m["kind"], tuple(m["at"])) for m in fight.state.marks if kind is None or m["kind"] == kind]


@pytest.fixture
def open_room(tmp_path, fight):
    g = room(tmp_path, OPEN)
    use_grid(fight, g)
    return g


# =========================================================================== kept in the fight state


class TestKept:
    def test_a_bleeding_walk(self, make_char, fight, open_room):
        """Scenario "A bleeding walk": three drips at 3,2, 4,2 and 5,2, each with dir [1, 0]."""
        a = make_char("A", current=BLEEDING)
        put(fight, open_room, (a, (2, 2)))
        fight.act(walk(a, (5, 2)), ScriptedDice(otherwise=1))
        drips = [m for m in fight.state.marks if m["kind"] == "drip"]
        assert [(tuple(m["at"]), tuple(m["dir"])) for m in drips] == [
            ((3, 2), (1, 0)),
            ((4, 2), (1, 0)),
            ((5, 2), (1, 0)),
        ]
        last_moves = [m for m in fight.state.marks if m["kind"] in {"drip", "singe"}]
        assert last_moves[-3:] == drips

    def test_standing_and_bleeding(self, make_char, fight, open_room):
        """Scenario "Standing and bleeding": two upkeeps, one blood record at 4,4, the second upkeep's."""
        a = make_char("A", current={"conditions": {"bleeding": [5], "down": None}, "hp": 0})
        put(fight, open_room, (a, (4, 4)))
        fight.upkeep(a, ScriptedDice(otherwise=1))
        first = [m for m in fight.state.marks if m["kind"] == "blood"]
        fight.turn(no=7)
        fight.upkeep(a, ScriptedDice(otherwise=1))
        blood = [m for m in fight.state.marks if m["kind"] == "blood"]
        assert len(first) == 1 and len(blood) == 1
        assert blood[0]["at"] == (4, 4) and blood[0]["seed"] == MK.seed_of(7, (4, 4), "blood")
        assert fight.state.marks[-1] == blood[0]

    def test_not_on_the_bar(self, make_char, fight, tmp_path):
        """Scenario "Not on the bar": the spray would land on the counter at 6,3: it is on the fighter's own cell."""
        rows = ["." * 10] * 6
        rows[3] = "......=..."
        g = room(tmp_path, rows, **{"=": COUNTER})
        a, b = make_char("A"), make_char("B", current=BLEEDING)
        put(fight, g, (a, (4, 3)), (b, (5, 3)))
        fight.act(R.Command(actor=a, action=action(**STRIKE), target=b, others=()), ScriptedDice(CRIT, otherwise=1))
        sprays = [m for m in fight.state.marks if m["kind"] == "spray"]
        assert [tuple(m["at"]) for m in sprays] == [(5, 3)]
        assert all(tuple(m["at"]) != (6, 3) for m in fight.state.marks)

    def test_the_cap(self, open_room):
        """Scenario "The cap": a state holding 400 marks gets one more: 400, the first gone, the new one last."""
        old = tuple({"at": (i % 14, i // 14 % 12), "kind": MK.KINDS[i // 168], "seed": i} for i in range(MK.MARKS_MAX))
        new = {"at": (0, 0), "kind": "singe", "seed": -1}
        got = MK.merged(old, [new])
        assert len(got) == MK.MARKS_MAX
        assert got[0] == old[1] and got[-1] == new

    def test_never_read_by_the_ai(self, make_char, fight, open_room):
        a = make_char("A", current=BLEEDING)
        put(fight, open_room, (a, (2, 2)))
        fight.act(walk(a, (5, 2)), ScriptedDice(otherwise=1))
        assert fight.state.marks and fight.state.ai_view().marks == ()
        assert AI.suggest is not None  # the AI reads its view (ai_view()), which carries none


# =========================================================================== what leaves a mark


class TestSources:
    def test_a_firebomb_lobbed_into_a_crowd(self, make_char, fight, tmp_path):
        """Scenario "A firebomb lobbed into a crowd": a scorch on each non-blocking cell of the burst round 10,5."""
        rows = ["." * 14] * 10
        rows[4] = "..........#..."
        g = room(tmp_path, rows)
        a = make_char("A", current={"holding": copy.deepcopy(MOLOTOV)})
        b, c = make_char("B"), make_char("C")
        put(fight, g, (a, (5, 5)), (b, (10, 5)), (c, (11, 5)))
        dice = ScriptedDice({"attack": 6, "defense:B": 1, "defense:C": 9, "damage": 3}, otherwise=1)
        fight.act(R.Command(actor=a, action=common("lob_firebomb"), aim=(10, 5)), dice)
        burst = {(x, y) for x in (9, 10, 11) for y in (4, 5, 6)} - {(10, 4)}
        scorch = [m for m in fight.state.marks if m["kind"] == "scorch"]
        assert {tuple(m["at"]) for m in scorch} == burst
        assert all(tuple(m["origin"]) == (10, 5) for m in scorch)

    def test_a_thrown_firebomb_that_misses(self, make_char, fight, open_room):
        """Scenario "A thrown firebomb that misses": the bottle lands on 8,4, a scorch there."""
        a = make_char("A", current={"holding": copy.deepcopy(MOLOTOV)})
        b = make_char("B")
        put(fight, open_room, (a, (5, 4)), (b, (8, 4)))
        out = fight.act(
            R.Command(actor=a, action=common("throw_firebomb"), target=b, others=()),
            ScriptedDice({"attack": 1, "defense": 9}, otherwise=1),
        )
        assert out.first(EV.ObjectThrown).to == (8, 4)
        assert ("scorch", (8, 4)) in kinds(fight)

    def test_a_crit(self, make_char, fight, open_room):
        """Scenario "A crit": A on 3,5 crits B on 4,5, 5,5 is floor: a spray at 5,5 with dir [1, 0]."""
        a, b = make_char("A"), make_char("B")
        put(fight, open_room, (a, (3, 5)), (b, (4, 5)))
        out = fight.act(
            R.Command(actor=a, action=action(**STRIKE), target=b, others=()), ScriptedDice(CRIT, otherwise=1)
        )
        assert out.first(EV.Attacked).result == "crit"
        sprays = [m for m in fight.state.marks if m["kind"] == "spray"]
        assert [(tuple(m["at"]), tuple(m["dir"])) for m in sprays] == [((5, 5), (1, 0))]

    def test_a_crit_that_does_no_damage(self, make_char, fight, open_room):
        """Scenario "A crit that does no damage": a perfect back-off from B leaves no spray."""
        a, b = make_char("A"), make_char("B")
        put(fight, open_room, (a, (3, 5)), (b, (4, 5)))
        perfect = ScriptedDice({"attack": 10, "defense": 1}, otherwise=1)
        out = fight.act(R.Command(actor=a, action=common("back_off"), target=b, others=()), perfect)
        assert out.first(EV.Attacked).result == "crit"
        assert not out.has(EV.Damaged)
        assert fight.state.marks == ()

    def test_a_death(self, make_char, fight, open_room):
        """Scenario "A death": B dies on 7,7: a pool at 7,7."""
        a = make_char("A", lethality="dead")
        b = make_char("B", current={"hp": 1})
        put(fight, open_room, (a, (6, 7)), (b, (7, 7)))
        out = fight.act(
            R.Command(actor=a, action=action(**KILLER), target=b, others=()), ScriptedDice(KILL, otherwise=1)
        )
        assert out.has(EV.Died, who="B")
        assert ("pool", (7, 7)) in kinds(fight)

    def test_walking_while_on_fire(self, make_char, fight, open_room):
        """Scenario "Walking while on fire": A, burning, moves 1,1 to 1,3: a singe at 1,2 and 1,3."""
        a = make_char("A", current=BURNING)
        put(fight, open_room, (a, (1, 1)))
        fight.act(walk(a, (1, 3)), ScriptedDice(otherwise=1))
        assert {("singe", (1, 2)), ("singe", (1, 3))} <= set(kinds(fight))

    def test_nothing_happened(self, make_char, fight, open_room):
        """Scenario "Nothing happened": a jab that misses, nobody bleeds or burns: the marks are unchanged."""
        a, b = make_char("A"), make_char("B")
        put(fight, open_room, (a, (3, 5)), (b, (4, 5)))
        before = fight.state.marks
        out = fight.act(
            R.Command(actor=a, action=common("jab"), target=b, others=()), ScriptedDice({"attack": 1, "defense": 9})
        )
        assert out.first(EV.Attacked).result == "miss"
        assert fight.state.marks == before == ()


# =========================================================================== a sheet's own blood colour

GREEN = "#0d5a0d"


class TestOwnBlood:
    def test_their_own_blood(self, make_char, fight, open_room):
        """Scenario "Their own blood": B's sheet has blood #0d5a0d; A crits B: the spray carries "blood": "#0d5a0d"."""
        a, b = make_char("A"), make_char("B", blood=GREEN)
        put(fight, open_room, (a, (3, 5)), (b, (4, 5)))
        fight.act(R.Command(actor=a, action=action(**STRIKE), target=b, others=()), ScriptedDice(CRIT, otherwise=1))
        assert [m.get("blood") for m in fight.state.marks if m["kind"] == "spray"] == [GREEN]

    def test_every_blood_mark_and_no_scorch(self, make_char, fight, open_room):
        """A green bleeder's drips and pool carry their colour; another fighter's marks and the scorch carry none."""
        a = make_char("A", current={"conditions": {"bleeding": [3], "burning": 3}}, lethality="dead", blood=GREEN)
        b = make_char("B", current={"hp": 1})
        put(fight, open_room, (a, (2, 7)), (b, (7, 7)))
        fight.act(walk(a, (6, 7)), ScriptedDice(otherwise=1))
        fight.act(R.Command(actor=a, action=action(**KILLER), target=b, others=()), ScriptedDice(KILL, otherwise=1))
        by_kind = {}
        for m in fight.state.marks:
            by_kind.setdefault(m["kind"], set()).add(m.get("blood"))
        assert by_kind["drip"] == {GREEN}
        assert by_kind["singe"] == {None}
        assert by_kind["pool"] == {None}  # B's: no colour of their own

    def test_kept_in_the_record(self, make_char, fight, open_room):
        """The colour survives fight.state: written by record(), read back by from_record()."""
        a = make_char("A", current=BLEEDING, blood=GREEN)
        put(fight, open_room, (a, (2, 2)))
        fight.act(walk(a, (4, 2)), ScriptedDice(otherwise=1))
        recs = MK.record(fight.state.marks, open_room)
        assert {r.get("blood") for r in recs} == {GREEN}
        assert MK.from_record(json.loads(json.dumps(recs)), open_room) == fight.state.marks

    def test_a_bad_colour(self, make_char):
        """Scenario "A bad colour": a sheet with blood "green" is refused, naming blood."""
        from fights.engine import schema as S

        sheet = {"name": "X", "stats": dict.fromkeys(R.STATS, 5), "actions": [], "starting_status": {}, "blood": "green"}
        with pytest.raises(Exception, match="blood"):
            S.LoadSheet.model_validate(sheet)

    def test_a_creature_passes_it_on(self):
        """A creature template's blood goes onto every sheet spawned from it."""
        tpl = {"id": "slime", "name": "Slime", "stats": dict.fromkeys(R.STATS, 5), "blood": GREEN}
        assert R.creature_sheet(tpl, "Slime 1")["blood"] == GREEN


# =========================================================================== replay, undo, older fights


def bleed_and_die(make_char, fight, grid):
    """A bleeds across the room, then kills B on 7,7."""
    a = make_char("A", current=BLEEDING, lethality="dead")
    b = make_char("B", current={"hp": 1})
    put(fight, grid, (a, (2, 7)), (b, (7, 7)))
    fight.act(walk(a, (6, 7)), ScriptedDice(otherwise=1))
    fight.act(R.Command(actor=a, action=action(**KILLER), target=b, others=()), ScriptedDice(KILL, otherwise=1))
    return a, b


class TestReplay:
    def test_replayed_marks(self, make_char, fight, open_room):
        """Scenario "Replayed marks": the replayed state's marks equal those in fight.state."""
        bleed_and_die(make_char, fight, open_room)
        assert any(m["kind"] == "pool" for m in fight.state.marks)
        replayed = R.replay(fight.folder).state
        assert replayed.marks == fight.state.marks
        saved = json.loads((fight.folder / R.STATE).read_text(encoding="utf-8"))
        assert saved["marks"] == MK.record(replayed.marks, replayed.defs.grid)

    def test_undoing_a_death(self, make_char, fight, open_room):
        """Scenario "Undoing a death": the act in which B died is undone: no pool of B's."""
        bleed_and_die(make_char, fight, open_room)
        assert ("pool", (7, 7)) in kinds(fight)
        fight.undo()
        assert ("pool", (7, 7)) not in kinds(fight)
        assert kinds(fight, "drip")  # the walk's marks stay

    def test_an_older_fight(self, make_char, fight, open_room):
        """Scenario "An older fight": a fight.state without `marks` opens with no marks."""
        bleed_and_die(make_char, fight, open_room)
        path = fight.folder / R.STATE
        data = json.loads(path.read_text(encoding="utf-8"))
        del data["marks"]
        path.write_text(json.dumps(data), encoding="utf-8")
        assert R.open_fight(fight.folder).state.marks == ()
