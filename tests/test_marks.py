"""Ground marks (map-effects): what leaves a mark, how the fight state keeps them, how they replay.

Maps are small rooms written to tmp_path (`room()`); fighters are synthetic sheets placed with `put()`; the dice are
scripted by name. Every scenario of "Marks on the ground are kept in the fight state", "What leaves a mark" and
"Marks replay with the fight".
"""

from __future__ import annotations

import copy
import json
import zlib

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
        """Scenario "Standing and bleeding": two upkeeps: two blood records at 4,4, different seeds, the second last."""
        a = make_char("A", current={"conditions": {"bleeding": [5], "down": None}, "hp": 0})
        put(fight, open_room, (a, (4, 4)))
        fight.upkeep(a, ScriptedDice(otherwise=1))
        first = [m for m in fight.state.marks if m["kind"] == "blood"]
        fight.turn(no=7)
        fight.upkeep(a, ScriptedDice(otherwise=1))
        blood = [m for m in fight.state.marks if m["kind"] == "blood"]
        assert len(first) == 1 and len(blood) == 2  # noqa: PLR2004  the two upkeeps' records
        assert blood[0] == first[0] and all(m["at"] == (4, 4) for m in blood)
        assert blood[1]["seed"] == MK.seed_of(7, (4, 4), "blood") and blood[0]["seed"] != blood[1]["seed"]
        assert fight.state.marks[-1] == blood[1]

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

    def test_no_cap(self, open_room):
        """Scenario "No cap": a state holding 400 marks gets one more: 401, the first still first, the new one last."""
        old = tuple({"at": (i % 14, i // 14 % 12), "kind": MK.KINDS[i // 168], "seed": i} for i in range(400))
        new = {"at": (0, 0), "kind": "singe", "seed": -1}
        got = MK.merged(old, [new])
        assert len(got) == 401  # noqa: PLR2004  the scenario's count
        assert got[0] == old[0] and got[-1] == new

    def test_two_of_a_kind_in_one_turn(self, make_char, fight, open_room):
        """Scenario "Two of a kind in one turn": one stain() call adds two sprays on 4,5 in turn 7: the first seeded
        from "7:4:5:spray", the second from "7:4:5:spray:1"."""
        a, b = make_char("A"), make_char("B")
        put(fight, open_room, (a, (2, 5)), (b, (3, 5)))
        heavy = EV.Damaged(who="B", amount=10, cause="hit", max_hp=20)
        marks = stained(fight, lambda f: f.turn(no=7), heavy, heavy, target="B")
        sprays = made(marks, "spray")
        assert [m["at"] for m in sprays] == [(4, 5), (4, 5)]
        assert [m["seed"] for m in sprays] == [zlib.crc32(b"7:4:5:spray"), zlib.crc32(b"7:4:5:spray:1")]

    def test_stamped_with_the_round(self, make_char, fight, open_room):
        """Scenario "Stamped with the round": a fight in round 3 plays a turn that makes a pool: it carries round 3,
        and still does once fight.state is written and read back."""
        a = make_char("A", lethality="dead")
        b = make_char("B", current={"hp": 1})
        put(fight, open_room, (a, (6, 7)), (b, (7, 7)))
        fight.turn(no=1, scenario={"round": 3})
        fight.act(R.Command(actor=a, action=action(**KILLER), target=b, others=()), ScriptedDice(KILL, otherwise=1))
        (pool,) = of_kind(fight, "pool")
        assert pool["round"] == 3  # noqa: PLR2004  the scenario's round
        saved = json.loads((fight.folder / R.STATE).read_text(encoding="utf-8"))
        assert {m["round"] for m in saved["marks"] if m["kind"] == "pool"} == {3}
        (back,) = [m for m in R.open_fight(fight.folder).state.marks if m["kind"] == "pool"]
        assert back["round"] == 3  # noqa: PLR2004

    def test_no_rounds(self, make_char, fight, open_room):
        """Scenario "No rounds": a state with no scenario progress gets a mark: it carries round 0."""
        a = make_char("A", current=BLEEDING)
        put(fight, open_room, (a, (2, 2)))
        assert fight.state.scenario is None
        fight.act(walk(a, (3, 2)), ScriptedDice(otherwise=1))
        assert fight.state.marks and {m["round"] for m in fight.state.marks} == {0}

    def test_marks_without_a_round(self, make_char, fight, open_room):
        """Scenario "An older fight" (map-effects): a fight.state whose marks carry no `round` reads each as round 0."""
        a = make_char("A", current=BLEEDING)
        put(fight, open_room, (a, (2, 2)))
        fight.turn(no=1, scenario={"round": 4})
        fight.act(walk(a, (5, 2)), ScriptedDice(otherwise=1))
        assert {m["round"] for m in fight.state.marks} == {4}
        recs = MK.record(fight.state.marks, open_room)
        for r in recs:
            del r["round"]
        back = MK.from_record(json.loads(json.dumps(recs)), open_room)
        assert len(back) == len(recs) and {m["round"] for m in back} == {0}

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
        dice = ScriptedDice(
            {"area_precision": 10, "attack": 6, "defense:B": 1, "defense:C": 9, "damage": 3}, otherwise=1
        )  # on the mark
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

        sheet = {
            "name": "X",
            "stats": dict.fromkeys(R.STATS, 5),
            "actions": [],
            "starting_status": {},
            "blood": "green",
        }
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


# =========================================================================== gore marks (gore-effects)

KNIFE = {"name": "kitchen knife", "tags": ["light", "sharp", "swingable"], "damage": "1d4"}
PISTOL = {"name": "pistol", "tags": ["ranged"], "damage": "1d6"}
HIT = {"attack": 7, "defense": 6}


def of_kind(fight, kind) -> list[dict]:
    return [m for m in fight.state.marks if m["kind"] == kind]


def stained(fight, mutate, *events, actor="A", target=None, command=None) -> tuple:
    """MK.stain() of a turn whose outcome is `events`: the states before and after `mutate(fight)` (a placement)."""
    before = fight.state
    mutate(fight)
    after = fight.state
    out = EV.Outcome(actor=actor, target=target, events=tuple(events))
    return MK.stain(before, after, out, command)


def made(marks, kind) -> list[dict]:
    return [m for m in marks if m["kind"] == kind]


class TestKeptGore:
    def test_smudges_stack(self):
        """Scenario "Smudges stack": a cell holding three smudges gets a fourth: four, the new one last."""
        old = tuple({"at": (3, 2), "kind": "smudge", "seed": i, "dir": (1, 0)} for i in range(3))
        new = {"at": (3, 2), "kind": "smudge", "seed": 9, "dir": (0, 1)}
        assert MK.merged(old, [new]) == (*old, new)

    def test_other_kinds_stack_too(self):
        old = ({"at": (3, 2), "kind": "track", "seed": 1, "dir": (1, 0), "left": 4},)
        new = {"at": (3, 2), "kind": "track", "seed": 2, "dir": (1, 0), "left": 2}
        assert MK.merged(old, [new]) == (*old, new)

    def test_kept_in_the_record(self, open_room):
        marks = (
            {"at": (3, 2), "kind": "spray", "seed": 1, "dir": (1, 0), "cut": "slash", "over": 0.3, "gore": "oil"},
            {"at": (4, 2), "kind": "track", "seed": 2, "dir": (1, 0), "left": 3},
            {"at": (5, 2), "kind": "debris", "seed": 3, "tone": "#88aa99"},
        )
        marks = tuple({**m, "round": 2} for m in marks)
        recs = json.loads(json.dumps(MK.record(marks, open_room)))
        assert MK.from_record(recs, open_room) == marks


class TestGoreSources:
    def kill(self, make_char, fight, open_room, amount):
        """A on 3,5 hits B (max HP 20, 3 HP left) on 4,5 for `amount`, B dies."""
        a = make_char("A", lethality="dead")
        b = make_char("B", current={"hp": 3})
        put(fight, open_room, (a, (3, 5)), (b, (4, 5)))
        out = fight.act(
            R.Command(actor=a, action=action(damage="4d6"), target=b, others=()),
            ScriptedDice({**HIT, "damage": amount}, otherwise=1),
        )
        assert out.has(EV.Died, who="B") and out.first(EV.Damaged, cause="hit").amount == amount
        return out

    def test_crushed(self, make_char, fight, open_room):
        """Scenario "Crushed": B (20 max, 3 left) on 4,5 hit for 19, 6 HP past the death line (-10): a spray with
        over 0.3, lumps at 4,5 with dir [1, 0] and over 0.3."""
        self.kill(make_char, fight, open_room, 19)
        (spray,) = of_kind(fight, "spray")
        assert spray["over"] == 0.3
        assert spray["share"] == 0.95  # "A heavy blow's share": 19 damage over 20 max HP
        (lumps,) = of_kind(fight, "lumps")
        assert lumps["at"] == (4, 5) and lumps["dir"] == (1, 0) and lumps["over"] == 0.3

    def test_only_just_dead(self, make_char, fight, open_room):
        """Scenario "Only just dead": hit for 14 with 3 left, 1 HP past the death line: a pool and no lumps."""
        self.kill(make_char, fight, open_room, 14)
        assert of_kind(fight, "pool") and not of_kind(fight, "lumps")

    def test_a_knockout(self, make_char, fight, open_room):
        """Scenario "A knockout": B goes down unconscious, alive: no lumps."""
        a = make_char("A", lethality="unconscious")
        b = make_char("B", current={"hp": 3})
        put(fight, open_room, (a, (3, 5)), (b, (4, 5)))
        out = fight.act(
            R.Command(actor=a, action=action(damage="3d6"), target=b, others=()),
            ScriptedDice({**HIT, "damage": 9}, otherwise=1),
        )
        assert not out.has(EV.Died) and out.has(EV.Down, who="B")
        assert not of_kind(fight, "lumps")

    def strike(self, make_char, fight, open_room, held, act, dice, at=(4, 5)):
        a = make_char("A", current={"holding": copy.deepcopy(held)})
        b = make_char("B")
        put(fight, open_room, (a, (3, 5)), (b, at))
        fight.act(R.Command(actor=a, action=common(act), target=b, others=()), ScriptedDice(dice, otherwise=1))
        return of_kind(fight, "spray")

    def test_a_slash(self, make_char, fight, open_room):
        """Scenario "A slash": an untyped kitchen knife's crit: the spray carries cut slash."""
        (spray,) = self.strike(make_char, fight, open_room, KNIFE, "stab", CRIT)
        assert spray["cut"] == "slash"

    def test_a_stab_that_isnt_a_crit(self, make_char, fight, open_room):
        """Scenario "A stab that isn't a crit": an untyped pistol hits B for a quarter of max HP: no cut."""
        (spray,) = self.strike(make_char, fight, open_room, PISTOL, "shoot", {**HIT, "damage": 5}, at=(6, 5))
        assert "cut" not in spray

    def test_a_stab_that_is_a_crit(self, make_char, fight, open_room):
        """Scenario "A stab that is a crit": an untyped pistol crits B: cut stab."""
        (spray,) = self.strike(make_char, fight, open_room, PISTOL, "shoot", CRIT, at=(6, 5))
        assert spray["cut"] == "stab"

    def test_dragged_away(self, make_char, fight, open_room):
        """Scenario "Dragged away": A drags B from 6,2 to 5,2: a smear at 5,2 with dir [-1, 0]."""
        a, b = make_char("A"), make_char("B")
        put(fight, open_room, (a, (5, 2)), (b, (6, 2)))

        def drag(f):
            f.place(a, (4, 2))
            f.place(b, (5, 2))

        moved = EV.Moved(who="A", phase="before", frm=(5, 2), to=(4, 2), path=((4, 2),), how="drag", dragging="B")
        marks = stained(fight, drag, moved, EV.Dragged(who="B", by="A", to=(4, 2), place={}), target="B")
        assert [(m["at"], m["dir"]) for m in made(marks, "smear")] == [((5, 2), (-1, 0))]

    def test_crawling(self, make_char, fight, open_room):
        """Scenario "Crawling": A, prone, moves from 6,2 to 4,2: smears at 5,2 and 4,2, each dir [-1, 0].

        The rules have no crawl yet: the move is the event a crawl would make (a prone fighter's `Moved`)."""
        a = make_char("A", current={"conditions": {"prone": None}})
        put(fight, open_room, (a, (6, 2)))
        moved = EV.Moved(who="A", phase="before", frm=(6, 2), to=(4, 2), path=((5, 2), (4, 2)))
        marks = stained(fight, lambda f: f.place(a, (4, 2)), moved)
        assert [(m["at"], m["dir"]) for m in made(marks, "smear")] == [((5, 2), (-1, 0)), ((4, 2), (-1, 0))]

    def test_through_the_pool(self, make_char, fight, open_room):
        """Scenario "Through the pool": a pool at 3,2, A walks 1,2 to 9,2: a splash at 3,2, tracks 4..7 left 4 to 1."""
        a = make_char("A", speed=8)
        put(fight, open_room, (a, (1, 2)))
        fight.state = fight.state.replace(marks=({"at": (3, 2), "kind": "pool", "seed": 1},))
        assert R.why_not(fight.state, walk(a, (9, 2))) is None
        fight.act(walk(a, (9, 2)), ScriptedDice(otherwise=1))
        assert [m["at"] for m in of_kind(fight, "splash")] == [(3, 2)]
        tracks = of_kind(fight, "track")
        assert [(m["at"], m["left"]) for m in tracks] == [((4, 2), 4), ((5, 2), 3), ((6, 2), 2), ((7, 2), 1)]
        assert all(m["dir"] == (1, 0) for m in tracks)

    def test_a_hard_fall(self, make_char, fight, open_room):
        """Scenario "A hard fall": A falls a level and lands on 3,2 taking 6 damage: a splat at 3,2."""
        a = make_char("A")
        put(fight, open_room, (a, (2, 2)))
        fell = EV.Fell(who="A", frm=(2, 2), to=(3, 2), levels=1, damage=6, prone=True, check={}, edge="", level="",
                       place={})  # fmt: skip
        marks = stained(fight, lambda f: f.place(a, (3, 2)), fell)
        assert [m["at"] for m in made(marks, "splat")] == [(3, 2)]

    def test_a_bottle_on_the_head(self, make_char, fight, open_room):
        """Scenario "A bottle on the head": A smashes a breakable bottle on B, on 2,2: debris at 2,2."""
        bottle = {"name": "beer bottle", "tags": ["light", "breakable"], "debris": "#3c6e48"}
        a = make_char("A", current={"holding": bottle})
        b = make_char("B")
        put(fight, open_room, (a, (1, 2)), (b, (2, 2)))
        marks = stained(fight, lambda f: None, EV.ObjectBroke(by="A", item="beer bottle"), target="B")
        assert [(m["at"], m.get("tone")) for m in made(marks, "debris")] == [((2, 2), "#3c6e48")]

    def test_burnt_to_death(self, make_char, fight, open_room):
        """Scenario "Burnt to death": B, burning, dies on 3,2: a pool and then a charred at 3,2."""
        b = make_char("B", current=BURNING)
        put(fight, open_room, (b, (3, 2)))
        marks = stained(fight, lambda f: None, EV.Died(who="B"), actor="B")
        assert [(m["kind"], m["at"]) for m in marks if m["kind"] in {"pool", "charred"}] == [
            ("pool", (3, 2)),
            ("charred", (3, 2)),
        ]

    def test_a_struggle(self, make_char, fight, open_room):
        """Scenario "A struggle": A holding B, bleeding on 3,2, makes progress: a smudge at 3,2, dir one of eight."""
        a, b = make_char("A"), make_char("B", current=BLEEDING)
        put(fight, open_room, (a, (2, 2)), (b, (3, 2)))
        marks = stained(fight, lambda f: None, EV.SubmissionProgress(who="B", by="A", progress=1), target="B")
        (smudge,) = made(marks, "smudge")
        assert smudge["at"] == (3, 2) and smudge["dir"] in MK.STEPS

    def test_a_held_fighter_who_isnt_bleeding(self, make_char, fight, open_room):
        """Scenario "A held fighter who isn't bleeding": a squeeze leaves no smudge."""
        a, b = make_char("A"), make_char("B")
        put(fight, open_room, (a, (2, 2)), (b, (3, 2)))
        marks = stained(fight, lambda f: None, EV.HoldSqueezed(who="B", by="A", hold="choke"), actor="B")
        assert not made(marks, "smudge")


class TestMaterial:
    def test_a_robots_marks(self, make_char, fight, open_room):
        """Scenario "A robot's marks": a creature template with gore oil; a fighter spawned from it takes a crit."""
        tpl = {"id": "bot", "name": "Bot", "stats": dict.fromkeys(R.STATS, 5), "gore": "oil"}
        sheet = R.creature_sheet(tpl, "Bot 1")
        assert sheet["gore"] == "oil"
        a, b = make_char("A"), make_char("B", gore=sheet["gore"])
        put(fight, open_room, (a, (3, 5)), (b, (4, 5)))
        fight.act(R.Command(actor=a, action=action(**STRIKE), target=b, others=()), ScriptedDice(CRIT, otherwise=1))
        assert [m.get("gore") for m in of_kind(fight, "spray")] == ["oil"]

    def test_plain_blood(self, make_char, fight, open_room):
        """Scenario "Plain blood": a sheet with no gore takes a crit: the spray carries no gore."""
        a, b = make_char("A"), make_char("B")
        put(fight, open_room, (a, (3, 5)), (b, (4, 5)))
        fight.act(R.Command(actor=a, action=action(**STRIKE), target=b, others=()), ScriptedDice(CRIT, otherwise=1))
        assert [m.get("gore") for m in of_kind(fight, "spray")] == [None]

    def test_a_bad_material(self):
        """Scenario "A bad material": a sheet with gore slime is refused, naming gore and the materials."""
        from fights.engine import schema as S

        sheet = {"name": "X", "stats": dict.fromkeys(R.STATS, 5), "actions": [], "starting_status": {}, "gore": "slime"}
        with pytest.raises(Exception, match="gore") as err:
            S.LoadSheet.model_validate(sheet)
        assert all(m in str(err.value) for m in ("ichor", "oil", "bone", "ash"))
        tpl = {"id": "x", "name": "X", "stats": dict.fromkeys(R.STATS, 5), "gore": "slime"}
        with pytest.raises(Exception, match="gore"):
            S.CreatureTemplate.model_validate(tpl)


class TestBursts:
    def test_a_squeeze(self, make_char, fight, open_room):
        """Scenario "A squeeze": A's hold on B, on 3,2, makes a HoldSqueezed: ("crack", (3, 2), None, "act")."""
        a, b = make_char("A"), make_char("B")
        put(fight, open_room, (a, (2, 2)), (b, (3, 2)))
        out = EV.Outcome(actor="B", events=(EV.HoldSqueezed(who="B", by="A", hold="choke"),))
        assert MK.bursts(fight.state, out) == (("crack", (3, 2), None, "act"),)

    def test_shoved_into_the_wall(self, make_char, fight, tmp_path):
        """Scenario "Shoved into the wall": B pushed from 3,2 toward a wall at 7,2 stops on 6,2, blocked 1."""
        rows = ["." * 10] * 5
        rows[2] = ".......#.."
        g = room(tmp_path, rows)
        a, b = make_char("A"), make_char("B")
        put(fight, g, (a, (2, 2)), (b, (3, 2)))
        pushed = EV.Pushed(who="B", by="A", cells=3, blocked=1, frm=(3, 2), to=(6, 2))
        out = EV.Outcome(actor="A", target="B", events=(pushed,))
        assert MK.bursts(fight.state, out) == (("dust", (6, 2), (1, 0), "end"),)

    def test_a_knockdown_and_a_fall(self, make_char, fight, open_room):
        a, b = make_char("A"), make_char("B")
        put(fight, open_room, (a, (2, 2)), (b, (3, 2)))
        fell = EV.Fell(who="A", frm=(2, 2), to=(2, 3), levels=1, damage=0, prone=True, check={}, edge="", level="",
                       place={})  # fmt: skip
        out = EV.Outcome(actor="A", target="B", events=(EV.Knockdown(who="B"), fell))
        assert MK.bursts(fight.state, out) == (("dust", (3, 2), None, "act"), ("dust", (2, 3), None, "end"))


# =========================================================================== the overkill (overkill-unbound)


class TestOverkill:
    def test_a_hard_kill(self, make_char, fight, open_room):
        """Scenario "A hard kill": B (30 of 30) hit for 75 blunt: overkill 1.0 by blunt harm, as the lumps carry."""
        a, b = make_char("A", lethality="dead"), make_char("B", current={"hp": 30, "max_hp": 30})
        put(fight, open_room, (a, (3, 5)), (b, (4, 5)))
        before = fight.state
        out = fight.act(
            R.Command(actor=a, action=action(damage="20d6"), target=b, others=()),
            ScriptedDice({**HIT, "damage": 75}, otherwise=1),
        )
        assert out.has(EV.Died, who="B") and out.first(EV.Damaged, cause="hit").amount == 75
        assert MK.overkills(before, out) == {"B": MK.Overkill(1.0, "blunt")}
        assert [m["over"] for m in of_kind(fight, "lumps")] == [1.0]

    def test_a_flurry_on_the_body(self, make_char, fight, open_room):
        """Scenario "A flurry on the body": 5 HP past the line of 20, then 10 more: 0.75; the harm is the killing
        hit's largest part."""
        put(fight, open_room, (make_char("A"), (3, 5)), (make_char("B"), (4, 5)))

        def hit(amount, *parts):
            return EV.Damaged(who="B", amount=amount, cause="hit", max_hp=20, parts=parts)

        events = (hit(35, ("fire", 5), ("slashing", 30)), EV.Died(who="B"), hit(10, ("blunt", 10)))
        out = EV.Outcome(actor="A", target="B", events=events)
        assert MK.overkills(fight.state, out) == {"B": MK.Overkill(0.75, "slashing")}
        (lumps,) = made(MK.stain(fight.state, fight.state, out), "lumps")
        assert lumps["over"] == 0.75

    def test_bled_out(self, make_char, fight, open_room):
        """Scenario "Bled out": a death by bleeding has no overkill."""
        b = make_char("B", current={"hp": -10, "conditions": {"down": None, "bleeding": [3]}})
        put(fight, open_room, (b, (4, 5)))
        before = fight.state
        out = fight.upkeep(b, ScriptedDice({}, otherwise=1))
        assert out.has(EV.Died, who="B") and MK.overkills(before, out) == {}


# =========================================================================== blood on cover (gore-stains)

SANDBAGS = {"name": "sandbags", "tags": [], "blocks": True, "opaque": False, "cover": 2}
CRATE = {"name": "a low crate", "tags": [], "cover": 1}
COVER_ROWS = ["..........", "....S.....", "..........", "....#.....", "..........", "....c....."]


class TestBloodOnCover:
    def hit(self, make_char, fight, tmp_path, at, **sheet):
        """A west of `at` hits B (`sheet`) on `at` for 6 of their 20 HP (a heavy hit: a spray away from A)."""
        g = room(tmp_path, COVER_ROWS, S=SANDBAGS, c=CRATE)
        a = make_char("A")
        b = make_char("B", **sheet)
        put(fight, g, (a, (at[0] - 1, at[1])), (b, at))
        self.a, self.b = a, b
        fight.act(
            R.Command(actor=a, action=action(damage="2d6"), target=b, others=()),
            ScriptedDice({**HIT, "damage": 6}, otherwise=1),
        )
        return of_kind(fight, "spray"), of_kind(fight, "stain")

    def test_shot_behind_the_sandbags(self, make_char, fight, tmp_path):
        """Scenario "Shot behind the sandbags": B west of a sandbag cell (cover 2) takes a heavy hit spraying east: a
        `stain` on the sandbag cell with B's blood and material, the round, kept in the record."""
        (spray,), (stain,) = self.hit(make_char, fight, tmp_path, (3, 1), blood="#1a4fd0", gore="oil")
        assert spray["dir"] == (1, 0)
        assert stain["at"] == (4, 1) and stain["blood"] == "#1a4fd0" and stain["gore"] == "oil"
        assert "dir" not in stain and stain["round"] == MK.round_of(fight.state)
        recs = json.loads(json.dumps(MK.record(fight.state.marks, fight.state.defs.grid)))
        assert MK.from_record(recs, fight.state.defs.grid) == fight.state.marks

    def test_a_plain_wall(self, make_char, fight, tmp_path):
        """Scenario "A plain wall": the same spray pointing at a wall with no `cover`: no `stain`."""
        (spray,), stains = self.hit(make_char, fight, tmp_path, (3, 3))
        assert spray["dir"] == (1, 0) and stains == []

    def test_a_spray_on_low_cover(self, make_char, fight, tmp_path):
        """A spray landing on a cover cell that doesn't block (a crate) stains that cell."""
        (spray,), (stain,) = self.hit(make_char, fight, tmp_path, (3, 5))
        assert spray["at"] == (4, 5) and stain["at"] == (4, 5)

    def test_no_cover_no_stain(self, make_char, fight, open_room):
        """A spray on an open floor stains nothing."""
        a, b = make_char("A"), make_char("B")
        put(fight, open_room, (a, (3, 5)), (b, (4, 5)))
        fight.act(
            R.Command(actor=a, action=action(damage="2d6"), target=b, others=()),
            ScriptedDice({**HIT, "damage": 6}, otherwise=1),
        )
        assert of_kind(fight, "spray") and not of_kind(fight, "stain")

    def test_stains_stack(self, make_char, fight, tmp_path):
        """A second heavy hit adds a second `stain` on the same sandbags (marks stack)."""
        self.hit(make_char, fight, tmp_path, (3, 1))
        fight.act(
            R.Command(actor=self.a, action=action(damage="2d6"), target=self.b, others=()),
            ScriptedDice({**HIT, "damage": 6}, otherwise=1),
        )
        assert kinds(fight, "stain") == [("stain", (4, 1)), ("stain", (4, 1))]


# =========================================================================== scuffs at a wall (map-3d-wall-stains)

WALL_ROWS = [".........."] * 2 + [".......#.."] + [".........."] + [".....=...."]


class TestScuffs:
    """Requirement "Scuffs at a wall": a push or a slide a wall stopped leaves a `scuff`, whatever the gore flag."""

    def grid(self, tmp_path) -> dict:
        return room(tmp_path, WALL_ROWS, **{"=": COUNTER})

    def shove(self, make_char, fight, tmp_path, *, c_at=None) -> tuple:
        """A on 2,2 pushes B (3,2) east, stopped on 6,2 with `blocked` 1: the turn's marks."""
        a, b = make_char("A"), make_char("B")
        placed = [(a, (2, 2)), (b, (6, 2))]
        if c_at is not None:
            placed.append((make_char("C"), c_at))
        put(fight, self.grid(tmp_path), *placed)
        pushed = EV.Pushed(who="B", by="A", cells=4, blocked=1, frm=(3, 2), to=(6, 2))
        return MK.stain(fight.state, fight.state, EV.Outcome(actor="A", target="B", events=(pushed,)))

    def test_shoved_into_the_wall(self, make_char, fight, tmp_path):
        """Scenario "Shoved into the wall": a `scuff` at 6,2 with dir [1, 0], its seed and round, no blood."""
        (scuff,) = made(self.shove(make_char, fight, tmp_path), "scuff")
        assert scuff["at"] == (6, 2) and scuff["dir"] == (1, 0)
        assert scuff["round"] == MK.round_of(fight.state) and isinstance(scuff["seed"], int)
        assert not set(scuff) & {"blood", "gore", "over", "cut"}
        recs = json.loads(json.dumps(MK.record([scuff], fight.state.defs.grid)))
        assert recs[0]["dir"] == [1, 0] and MK.from_record(recs, fight.state.defs.grid) == (scuff,)

    def test_stopped_by_a_fighter(self, make_char, fight, tmp_path):
        """Scenario "Stopped by a fighter": C on open floor at 7,1 (the push toward 7,1 is stopped by C): no scuff."""
        a, b, c = make_char("A"), make_char("B"), make_char("C")
        put(fight, self.grid(tmp_path), (a, (2, 1)), (b, (6, 1)), (c, (7, 1)))
        pushed = EV.Pushed(who="B", by="A", cells=4, blocked=1, frm=(3, 1), to=(6, 1))
        marks = MK.stain(fight.state, fight.state, EV.Outcome(actor="A", target="B", events=(pushed,)))
        assert made(marks, "scuff") == []

    def test_slid_into_the_bar(self, make_char, fight, tmp_path):
        """Scenario "Slid into the bar": B slides from 2,4 over 3,4 to 4,4; 5,4 is a counter: a scuff at 4,4, [1, 0]."""
        b = make_char("B")
        put(fight, self.grid(tmp_path), (b, (2, 4)))
        slid = EV.Slid(who="B", cells=((3, 4), (4, 4)), on="ice")
        marks = MK.stain(fight.state, fight.state, EV.Outcome(actor="B", events=(slid,)))
        assert [(m["at"], m["dir"]) for m in made(marks, "scuff")] == [((4, 4), (1, 0))]

    def test_a_slide_on_open_floor(self, make_char, fight, tmp_path):
        """A slide that ends on open floor leaves no scuff."""
        b = make_char("B")
        put(fight, self.grid(tmp_path), (b, (0, 1)))
        slid = EV.Slid(who="B", cells=((1, 1), (2, 1)), on="ice")
        assert made(MK.stain(fight.state, fight.state, EV.Outcome(actor="B", events=(slid,))), "scuff") == []

    def test_a_diagonal_into_a_corner(self, make_char, fight, tmp_path):
        """A diagonal push whose x step is a wall (7,2 from 6,1) leaves a scuff with the diagonal dir."""
        a, b = make_char("A"), make_char("B")
        put(fight, self.grid(tmp_path), (a, (4, 0)), (b, (6, 1)))
        pushed = EV.Pushed(who="B", by="A", cells=2, blocked=1, frm=(5, 0), to=(6, 1))
        marks = MK.stain(fight.state, fight.state, EV.Outcome(actor="A", target="B", events=(pushed,)))
        assert [(m["at"], m["dir"]) for m in made(marks, "scuff")] == [((6, 1), (1, 1))]

    def test_gore_off(self, make_char, fight, tmp_path):
        """Scenario "Gore off": the stainer has no gore flag (marks are made whatever it says): the scuff is made, and
        the gore flag only decides what the client draws."""
        assert "scuff" not in MK.GORE_KINDS
        assert made(self.shove(make_char, fight, tmp_path), "scuff")

    def test_not_on_the_floor(self, open_room):
        """Scenario "Not on the floor": 6,2 holds a pool and then a scuff: map_text() draws the pool's colour and glyph."""
        from fights.present.map import draw as MD  # noqa: PLC0415  the presenter's map, only here

        pool = {"at": (6, 2), "kind": "pool", "seed": 5, "round": 1}
        scuff = {"at": (6, 2), "kind": "scuff", "seed": 9, "round": 1, "dir": (1, 0)}
        drawn = MD.map_text(open_room, [], ground_marks=[pool, scuff])
        assert drawn == MD.map_text(open_room, [], ground_marks=[pool])
        assert MD.map_text(open_room, [], ground_marks=[scuff]) == MD.map_text(open_room, [])

    def test_undone(self, make_char, fight, tmp_path):
        """Scenario "Undone": a real shove into the wall leaves a scuff on 6,2; the undo takes it away."""
        a, b = make_char("A"), make_char("B")
        put(fight, self.grid(tmp_path), (a, (4, 2)), (b, (5, 2)))
        push = action(on_hit=[{"step": "push", "cells": 3}])
        out = fight.act(R.Command(actor=a, action=push, target=b, others=()), ScriptedDice(HIT, otherwise=1))
        assert out.has(EV.Pushed, who="B")
        assert kinds(fight, "scuff") == [("scuff", (6, 2))]
        fight.undo()
        assert kinds(fight, "scuff") == []
