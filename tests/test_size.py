"""Fighter size (fighter-size): the size scale and the footprint, the engine floor on moving and holding someone bigger,
the size requirements, the migration of the size tags, and every grid rule read through the footprint.

Maps are small rooms written to tmp_path (`room()`); fighters are synthetic sheets (`make_char(..., size="large")`),
placed with `put()`; the dice are scripted by name (ScriptedDice).
"""

from __future__ import annotations

import copy
import json

import pytest

from conftest import ScriptedDice, action, clinch, common, use_grid
from fights.present.fight import logic as PF_LOGIC
from fights.engine import events as EV
from fights.engine import paths
from fights.engine import resolve as R
from fights.engine import steps as ST
from fights.engine.steps.migrate import migrate_action, migrate_sheet

WALL = {"name": "the wall", "tags": ["wall"], "blocks": True}
SPIKES = {"name": "the spikes", "tags": [], "effects": [{"when": "enter", "damage": "1d4", "text": "treads on spikes"}]}
MATTRESS = {"name": "a mattress", "tags": [], "soft": 2}
CRATE = {"name": "a crate", "tags": [], "blocks": True, "opaque": True}
OPEN = ["." * 14] * 10
HIT = {"attack": 9, "defense": 2}


def room(tmp_path, rows, **legend) -> dict:
    path = tmp_path / f"room{len(list(tmp_path.glob('room*.json')))}.json"
    path.write_text(json.dumps({"name": "Room", "rows": rows, "legend": {"#": WALL, **legend}}), encoding="utf-8")
    return R.load_map(str(path))


def put(fight, grid, *placed):
    """Each (fighter, cell) placed on `grid`, in order."""
    use_grid(fight, grid)
    for c, cell in placed:
        fight.place(c, cell)


def why(fight, actor, act, target, **kw):
    return R.why_not(fight.state, R.Command(actor=actor, action=act, target=target, **kw))


@pytest.fixture
def open_room(tmp_path, fight):
    g = room(tmp_path, OPEN)
    use_grid(fight, g)
    return g


# =========================================================================== size and footprint


class TestSizeAndFootprint:
    def test_a_cyclops_takes_four_cells(self, make_char, fight, open_room):
        cy = make_char("Cyclops", size="large")
        put(fight, open_room, (cy, (5, 5)))
        assert R.cells_of(cy) == ((5, 5), (6, 5), (5, 6), (6, 6))

    def test_a_rat_is_still_one_cell(self, make_char, fight, open_room):
        rat, man = make_char("Rat", size="small"), make_char("Man")
        put(fight, open_room, (rat, (2, 2)))
        assert R.cells_of(rat) == ((2, 2),)
        assert R.size_rank(rat) < R.size_rank(man)

    def test_no_size_given(self, make_char):
        assert R.size(make_char("A")) == "medium"

    def test_huge_is_three_by_three(self, make_char, fight, open_room):
        g = make_char("Giant", size="huge")
        put(fight, open_room, (g, (1, 1)))
        assert len(R.cells_of(g)) == 9 and (3, 3) in R.cells_of(g)


# =========================================================================== standing


class TestStanding:
    def test_under_the_cyclops(self, make_char, fight, open_room):
        cy, a = make_char("Cyclops", size="large"), make_char("A")
        put(fight, open_room, (cy, (5, 5)))
        assert R.place_problem(a, (6, 6), [cy, a], open_room) == "cell 6,6 is taken by Cyclops"

    def test_no_room_for_the_cyclops(self, make_char, tmp_path, fight):
        rows = list(OPEN)
        rows[5] = "......#......."
        g = room(tmp_path, rows)
        cy = make_char("Cyclops", size="large")
        assert R.place_problem(cy, (5, 5), [cy], g) == "cell 6,5 blocks (the wall)"
        with pytest.raises(ValueError, match="cell 6,5 blocks"):
            put(fight, g, (cy, (5, 5)))


# =========================================================================== distance


class TestDistance:
    def test_surrounding_the_cyclops(self, make_char, fight, open_room):
        cy = make_char("Cyclops", size="large")
        others = [make_char(n) for n in "ABCDE"]
        put(fight, open_room, (cy, (5, 5)), *zip(others, [(4, 4), (7, 5), (5, 7), (7, 7), (8, 5)], strict=True))
        for o in others[:4]:
            assert R.band_between(o, cy) == "striking"
        assert R.band_between(others[4], cy) == "apart"
        assert R.dist(others[4], cy, open_room) == 2

    def test_a_clinch_with_the_cyclops_holds_from_any_cell(self, make_char, fight, open_room):
        cy, a = make_char("Cyclops", size="large"), make_char("A")
        put(fight, open_room, (cy, (5, 5)), (a, (7, 6)))
        clinch(a, cy)
        assert R.state_band(fight.state, "A", "Cyclops") == "clinch"


# =========================================================================== moving


class TestRoomToMove:
    def wall_with_a_gap(self, tmp_path, gap_rows=(3,)):
        rows = [list("." * 14) for _ in range(10)]
        for y in range(10):
            if y not in gap_rows:
                rows[y][6] = "#"
        return room(tmp_path, ["".join(r) for r in rows])

    def test_too_big_for_the_door(self, make_char, fight, tmp_path):
        g = self.wall_with_a_gap(tmp_path)
        cy, a = make_char("Cyclops", size="large", speed=20), make_char("A", speed=20)
        put(fight, g, (cy, (2, 2)))
        assert (10, 2) not in R.reachable(cy, [cy], g)
        assert R.move_path(cy, (10, 2), [cy], g) is None
        fight.place(cy, (2, 6))
        fight.place(a, (2, 2))
        assert (10, 2) in R.reachable(a, [a, cy], g)
        assert (6, 3) in R.move_path(a, (10, 2), [a, cy], g)

    def test_a_wide_door_lets_it_through(self, make_char, fight, tmp_path):
        g = self.wall_with_a_gap(tmp_path, gap_rows=(3, 4))
        cy = make_char("Cyclops", size="large", speed=20)
        put(fight, g, (cy, (2, 2)))
        way = R.move_path(cy, (10, 2), [cy], g)
        assert way and way[-1] == (10, 2) and (6, 3) in way

    def test_pushing_someone_big(self, make_char, fight, tmp_path):
        rows = list(OPEN)
        rows[4] = "........#....."
        g = room(tmp_path, rows)
        huge, big = make_char("Giant", size="huge"), make_char("Cyclops", size="large")
        put(fight, g, (huge, (3, 3)), (big, (6, 4)))
        out = fight.resolve(R.Command(actor=huge, action=common("shove"), target=big), ScriptedDice(HIT, spare=True))
        pushed = out.first(EV.Pushed)
        assert pushed.to is None and pushed.against == "the wall"
        assert R.position(big) == (6, 4)

    def test_a_push_moves_the_whole_square(self, make_char, fight, open_room):
        huge, big = make_char("Giant", size="huge"), make_char("Cyclops", size="large")
        put(fight, open_room, (huge, (3, 3)), (big, (6, 4)))
        fight.resolve(R.Command(actor=huge, action=common("shove"), target=big), ScriptedDice(HIT, spare=True))
        assert R.position(big) == (7, 4)

    def test_a_small_fighter_is_not_slowed_by_a_big_ones_room(self, make_char, fight, open_room):
        """A medium fighter walking past the cyclops one cell clear of its footprint walks a medium fighter's cells,
        and a cell next to any cell of the footprint ends the move (zone of control).
        """
        cy, a = make_char("Cyclops", size="large"), make_char("A", speed=6)
        put(fight, open_room, (cy, (5, 3)), (a, (3, 6)))
        way = R.move_path(a, (9, 6), [a, cy], open_room, zoc=False)
        assert way == [(4, 6), (5, 6), (6, 6), (7, 6), (8, 6), (9, 6)]
        assert (9, 6) in R.reachable(a, [a, cy], open_room)  # two cells clear: nothing holds them
        fight.place(a, (7, 5))  # next to the footprint's bottom-right cell only: caught, one cell
        assert all(R.cell_dist(x, (7, 5)) <= 1 for x in R.reachable(a, [a, cy], open_room))

    def test_the_ai_view_of_threat_reaches_from_every_cell(self, make_char, fight, open_room):
        from fights.engine import ai as AI

        cy, a = make_char("Cyclops", size="large"), make_char("A")
        put(fight, open_room, (cy, (5, 3)), (a, (1, 8)))
        hit = AI.threat_cells(a, [a, cy], open_room)
        assert (7, 5) in hit and (4, 2) in hit  # next to the far corner and the near one
        assert not set(R.cells_of(cy)) & set(hit)


# =========================================================================== terrain


class TestTerrain:
    def test_one_foot_on_the_trap(self, make_char, fight, tmp_path):
        rows = list(OPEN)
        rows[2] = ".......^......"
        g = room(tmp_path, rows, **{"^": SPIKES})
        cy = make_char("Cyclops", size="large")
        put(fight, g, (cy, (5, 2)))
        out = fight.resolve(R.Command(actor=cy, action=common("wait"), to=(6, 2)), ScriptedDice({"cell_damage": 2}))
        assert len(out.of(EV.TerrainEffect)) == 1 and out.first(EV.TerrainEffect).at == (7, 2)

    def test_soft_under_one_corner(self, make_char, fight, tmp_path):
        """A giant throws the cyclops down west of itself: one of the four cells it lands on is a mattress."""
        rows = list(OPEN)
        rows[5] = ".m............"
        g = room(tmp_path, rows, m=MATTRESS)
        giant, cy = make_char("Giant", stats={"TEC": 6}, size="huge"), make_char("Cyclops", size="large")
        lost = []
        for land in ((0, 2), (0, 4)):  # on the floor, then with a corner on the mattress
            fight.set_status(cy, R.fresh_status(cy.sheet))
            put(fight, g, (giant, (2, 3)), (cy, (5, 3)))
            clinch(giant, cy)
            out = fight.resolve(
                R.Command(actor=giant, action=common("throw"), target=cy, land=land), ScriptedDice({**HIT, "damage": 5})
            )
            assert R.position(cy) == land
            lost.append(R.st(cy)["max_hp"] - R.st(cy)["hp"])
        assert (1, 5) in R.cells_of(cy)
        assert len(out.of(EV.Cushioned)) == 1 and out.first(EV.Cushioned).feature == "a mattress"
        assert lost[1] == lost[0] - 2

    def test_no_stairs_for_the_cyclops(self, make_char, fight):
        g = R.load_map(str(paths.DATA / "maps" / "two_level_loft.json"))
        top = R.to_cell([1, 4, 1], g)
        cy, a = make_char("Cyclops", size="large", speed=12), make_char("A", speed=12)
        put(fight, g, (cy, (1, 3)))
        assert (1, 4) in R.cells_of(cy)
        reach = R.reachable(cy, [cy], g)
        assert top not in reach and all(R.level_of(x, g) == 0 for x in reach)
        fight.place(cy, (5, 1))
        fight.place(a, (1, 4))
        assert top in R.reachable(a, [a, cy], g)


# =========================================================================== sight


class TestSight:
    def test_peeking_over_the_crate(self, make_char, fight, tmp_path):
        rows = list(OPEN)
        rows[3] = ".....c........"
        g = room(tmp_path, rows, c=CRATE)
        shooter, cy = make_char("A"), make_char("Cyclops", size="large")
        put(fight, g, (shooter, (2, 3)), (cy, (7, 3)))
        assert not R.sees((2, 3), (7, 3), g)  # the crate hides the top-left cell
        rock = action(roll={"attack": "AGI", "defense": "AGI"}, range=["apart"], damage="1d4")
        assert R.sight_problem(rock, shooter, cy, g) is None
        pair = R.sight_pair(shooter, cy, g)
        assert pair[1] != (7, 3) and R.sees(*pair, g)
        assert R.throw_dist(shooter, cy, g) == R.shot_dist(*pair, g)


# =========================================================================== the floor


class TestTheFloor:
    def clinched(self, make_char, fight, open_room, a_size=None, b_size="large", **stats):
        a = make_char("A", stats=stats or None, **({"size": a_size} if a_size else {}))
        cy = make_char("Cyclops", stats=stats or None, size=b_size)
        put(fight, open_room, (a, (3, 3)), (cy, (R.foot(a) + 3, 3)))
        clinch(a, cy)
        return a, cy

    def test_throwing_a_cyclops(self, make_char, fight, open_room):
        a, cy = self.clinched(make_char, fight, open_room, TEC=6)
        assert why(fight, a, common("throw"), cy) == "Cyclops is too big to throw"
        assert why(fight, a, common("drag"), cy) == "Cyclops is too big to move"
        assert why(fight, a, common("shove"), cy) == "Cyclops is too big to move"

    def test_no_pin_nor_hold_on_someone_bigger(self, make_char, fight, open_room):
        a, cy = self.clinched(make_char, fight, open_room)
        pin = action(range=["clinch"], on_hit=["pinned"])
        hold = action(range=["clinch"], on_hit=[{"step": "submission"}])
        assert ST.bigger_problem(pin, a, cy) == "Cyclops is too big to pin"
        assert ST.bigger_problem(hold, a, cy) == "Cyclops is too big to hold"

    def test_hanging_on(self, make_char, fight, open_room):
        a, cy = make_char("A"), make_char("Cyclops", size="large")
        put(fight, open_room, (a, (3, 3)), (cy, (4, 4)))
        assert why(fight, a, common("grab"), cy) is None
        fight.resolve(R.Command(actor=a, action=common("grab"), target=cy), ScriptedDice(HIT, spare=True))
        assert R.state_band(fight.state, "A", "Cyclops") == "clinch"

    def test_the_cyclops_throws_you(self, make_char, fight, open_room):
        cy = make_char("Cyclops", stats={"TEC": 6}, size="large")
        a = make_char("A")
        put(fight, open_room, (cy, (4, 3)), (a, (3, 3)))
        clinch(cy, a)
        assert why(fight, cy, common("throw"), a) is None
        out = fight.resolve(R.Command(actor=cy, action=common("throw"), target=a), ScriptedDice({**HIT, "damage": 2}))
        landed = out.first(EV.Landed)
        assert landed is not None and R.fighter_cell_dist(a, cy) == 1

    def test_same_size_changes_nothing(self, make_char, fight, open_room):
        a, b = self.clinched(make_char, fight, open_room, a_size="large", TEC=6)
        assert ST.bigger_problem(common("throw"), a, b) is None
        assert why(fight, a, common("throw"), b) is None


# =========================================================================== requirements


class TestRequirements:
    def test_holding_something_smaller(self, make_char, fight, open_room):
        cy = make_char("Cyclops", stats={"STR": 10}, size="large")
        thug, devil = make_char("Thug"), make_char("Devil", size="large")
        put(fight, open_room, (cy, (4, 4)), (thug, (3, 4)), (devil, (6, 4)))
        hold = common("hold_creature")
        assert hold["requires"]["self_size"] == {"min": "large"}
        assert why(fight, cy, hold, thug) is None
        assert why(fight, cy, hold, devil) == "needs a target smaller than you (Devil is large)"

    def test_only_the_huge_stomp(self, make_char, fight, open_room):
        big, a = make_char("Cyclops", size="large"), make_char("A")
        put(fight, open_room, (big, (4, 4)), (a, (3, 4)))
        stomp = action(range=["striking"], damage="1d6", requires={"self_size": {"min": "huge"}})
        assert why(fight, big, stomp, a) == "needs you huge (you are large)"

    def test_the_words(self):
        assert ST.needs({"self_size": {"min": "large"}, "target_vs_self": "smaller"}) == [
            "you: large or bigger",
            "defender: smaller than you",
        ]
        assert ST.needs({"target_size": {"min": "small", "max": "medium"}}) == ["defender: small to medium"]

    def test_the_target_size(self, make_char, fight, open_room):
        a, rat = make_char("A"), make_char("Rat", size="small")
        put(fight, open_room, (a, (3, 4)), (rat, (4, 4)))
        squash = action(range=["striking"], damage="1d6", requires={"target_size": {"min": "medium"}})
        assert why(fight, a, squash, rat) == "needs a target medium or bigger (Rat is small)"

    def test_scenarios_arrange_the_sizes(self):
        from fights.engine import balance as B

        for req in ({"self_size": {"min": "huge"}}, {"target_vs_self": "smaller"}, {"target_vs_self": "larger"},
                    {"target_size": {"max": "small"}}):  # fmt: skip
            a = action(range=["striking"], damage="1d4", requires=req)
            sc = B.scenario(a, B.baseline(), B.baseline())
            assert R.why_not(sc["state"], B.scenario_command(a, sc)) is None, req


# =========================================================================== migration


class TestMigration:
    def test_an_old_creature(self):
        t = {"id": "x", "name": "X", "stats": {}, "tags": ["male", "large"]}
        assert migrate_sheet(copy.deepcopy(t)) == {
            "id": "x",
            "name": "X",
            "stats": {},
            "size": "large",
            "tags": ["male"],
        }

    def test_medium_is_no_size(self):
        t = {"name": "X", "stats": {}, "tags": ["medium"]}
        assert migrate_sheet(t) == {"name": "X", "stats": {}}
        assert migrate_sheet({"name": "Y", "stats": {}, "size": "medium"}) == {"name": "Y", "stats": {}}

    def test_the_old_hold_creature(self):
        old = {"id": "h", "requires": {"min_stat": {"STR": 10}, "self_tags": ["large"],
                                       "target_tags_any": ["small", "medium"]}}  # fmt: skip
        new = migrate_action(old)
        assert new["requires"] == {"min_stat": {"STR": 10}, "self_size": {"min": "large"}, "target_vs_self": "smaller"}

    def test_other_size_words_become_spans(self):
        a = {"id": "x", "requires": {"self_tags": ["small", "rat"], "target_tags_any": ["large", "huge"]}}
        assert migrate_action(a)["requires"] == {
            "self_tags": ["rat"],
            "self_size": {"min": "small", "max": "small"},
            "target_size": {"min": "large", "max": "huge"},
        }

    def test_the_migrations_are_idempotent(self):
        a = migrate_action({"id": "h", "requires": {"self_tags": ["large"], "target_tags_any": ["small", "medium"]}})
        assert migrate_action(a) is a
        t = migrate_sheet({"name": "X", "stats": {}, "tags": ["female", "small"]})
        assert migrate_sheet(copy.deepcopy(t)) == t

    def test_a_loaded_sheet_has_its_size(self, tmp_path):
        p = tmp_path / "rat.json"
        data = {"name": "Rat", "stats": dict.fromkeys(R.STATS, 3), "actions": [], "tags": ["small"],
                "starting_status": {"hp": 10, "max_hp": 10, "stamina": 5, "max_stamina": 5, "conditions": {},
                                    "holding": None, "low_hp_checked": False}}  # fmt: skip
        p.write_text(json.dumps(data), encoding="utf-8")
        c = R.load(str(p))
        assert c["size"] == "small" and "tags" not in c


# =========================================================================== creatures


class TestCreatures:
    DEVIL = {"id": "devil", "name": "Devil", "size": "large", "stats": dict.fromkeys(R.STATS, 5), "actions": []}

    def test_spawning_the_devil(self, fight, open_room):
        sheet = R.creature_sheet(self.DEVIL, "Devil 1")
        devil = fight.join(sheet)
        fight.place(devil, (3, 3))
        assert R.size(devil) == "large" and R.cells_of(devil) == ((3, 3), (4, 3), (3, 4), (4, 4))

    def test_nowhere_to_put_the_devil(self, fight, tmp_path):
        g = room(tmp_path, ["#.#.#", ".#.#.", "#.#.#"])
        use_grid(fight, g)
        devil = fight.join(R.creature_sheet(self.DEVIL, "Devil 1"))
        assert R.room_problem(devil, [devil], g) == "no room for a large creature"

    def test_the_cyclops_of_the_fixtures_is_large(self):
        assert R.size(R.creature_template("cyclops")) == "large"
        assert R.size(R.creature_template("rat")) == "small"


# =========================================================================== random fights


@pytest.mark.parametrize("seed", range(4))
def test_random_fights_with_big_fighters_keep_the_invariants(make_char, fight, tmp_path, seed):
    """Seeded random fights with a large and a huge fighter among medium and small ones: after every turn no two
    footprints share a cell and every footprint stands on walkable cells (invariants.check_grid()).
    """
    from invariants import fight as random_fight

    g = room(tmp_path, ["." * 16] * 12)
    chars = [
        make_char("Cyclops", stats={"STR": 7, "TEC": 6}, size="large", actions=[common("throw"), common("shove")]),
        make_char("Giant", stats={"STR": 8}, size="huge"),
        make_char("A", actions=[common("drag"), common("throw")]),
        make_char("Rat", size="small"),
    ]
    assert random_fight(chars, seed, max_turns=80, grid=g) > 0


# =========================================================================== the AI


class TestAI:
    ENV = {"open"}

    def test_around_the_gap(self, make_char, fight, tmp_path):
        """The foe is beyond a wall with a 1-cell gap near the cyclops and a 2-cell opening farther down."""
        rows = [list("." * 14) for _ in range(10)]
        for y in range(10):
            if y not in (2, 7, 8):
                rows[y][6] = "#"
        g = room(tmp_path, ["".join(r) for r in rows])
        cy, b = make_char("Cyclops", size="large"), make_char("B")
        put(fight, g, (cy, (3, 2)), (b, (10, 2)))
        from fights.engine import ai as AI

        best = AI.suggest(cy, [cy, b], self.ENV, deep=False, grid=g)[0]
        field = R.path_steps(g, R.position(b), 2)
        to = tuple(best["to"])
        assert to[1] > 2 and field[to] < field[(3, 2)]  # down towards the 2-cell opening, not into the 1-cell gap
        assert all(R.cell_dist(x, (6, 2)) > 0 for x in R.square(to, 2))

    def test_no_throwing_the_giant(self, make_char, fight, open_room):
        from fights.engine import ai as AI

        a = make_char("A", stats={"TEC": 6, "STR": 7}, actions=[common("throw"), common("drag"), common("shove")])
        cy = make_char("Cyclops", size="large")
        put(fight, open_room, (a, (3, 3)), (cy, (4, 3)))
        clinch(a, cy)
        moves = AI.moves(a, [cy], R.all_actions(a), self.ENV, [a, cy], grid=open_room)
        assert moves
        mine = [m for m in moves if m.target is cy]
        assert all(ST.bigger_problem(m.action, a, cy) is None for m in mine)
        assert not any(m.action["id"] in ("throw", "drag", "shove", "pin") for m in mine)

    def test_ganging_up(self, make_char, fight, open_room):
        from fights.engine import ai as AI

        a, b = make_char("A", side="us"), make_char("B", side="us")
        cy = make_char("Cyclops", size="large")
        put(fight, open_room, (cy, (5, 5)), (a, (2, 8)), (b, (7, 6)))
        jab = common("jab")
        tos = {tuple(m.to) for m in AI.moves(a, [cy], [jab], self.ENV, [a, b, cy], grid=open_room) if m.to is not None}
        assert tos and all(R.fighter_cell_dist(cy, a) is not None for _ in tos)
        assert all(R.foot_dist((t,), R.cells_of(cy), stairs=False) == 1 for t in tos)
        assert any(R.cell_dist(t, R.position(cy)) > 1 for t in tos)  # next to a cell of the footprint but its top-left
        fight.place(a, (4, 5))
        assert R.flank_ally(a, cy, [a, b, cy]) is b
        assert R.flank_ally(b, cy, [a, b, cy]) is a


# =========================================================================== scenarios


class TestScenarios:
    WALL = {"#": {"name": "the wall", "tags": ["wall"], "blocks": True}}

    def lint(self, tmp_path, rows, fighters, **over):
        from fights.engine import balance as B

        room_ = {"name": "Room", "rows": rows, "legend": self.WALL}
        maps = {(tmp_path / "maps" / "room.json").resolve(): room_}
        creatures = [{"id": "cyclops", "name": "Cyclops", "size": "large"}, {"id": "imp", "name": "Imp"}]
        data = {"name": "Big", "map": "room.json", "fighters": fighters, "slots": [{"label": "you", "at": [1, 1]}],
                **over}  # fmt: skip
        return B.lint_scenario(data, tmp_path / "s.json", grid_for=lambda p: maps.get(p.resolve()),
                               map_bases=[tmp_path / "maps"], creatures=creatures, objects=[])  # fmt: skip

    def test_a_cyclops_in_the_alley(self, tmp_path):
        rows = ["######", "#....#", "#....#", "#....#", "#..#.#", "#....#", "######"]
        errors, _ = self.lint(
            tmp_path, rows, [{"creature": "cyclops", "at": [3, 3]}, {"creature": "imp", "at": [1, 5]}]
        )
        assert errors == ["Cyclops 1: cell 3,4 blocks (the wall)"]

    def test_two_footprints_on_one_cell(self, tmp_path):
        rows = ["######", "#....#", "#....#", "#....#", "######"]
        errors, _ = self.lint(
            tmp_path, rows, [{"creature": "cyclops", "at": [2, 2]}, {"creature": "imp", "at": [3, 3]}]
        )
        assert errors == ["Cyclops 1 and Imp 1 share cell 3,3"]

    def test_stuck_in_the_corner(self, tmp_path):
        rows = ["#########", "#...#...#", "#...#...#", "#.......#", "#...#...#", "#########"]
        errors, warnings = self.lint(
            tmp_path, rows, [{"creature": "cyclops", "at": [5, 1]}, {"creature": "imp", "at": [2, 2]}]
        )
        assert errors == [] and "Cyclops 1 can't reach anyone from where it starts" in warnings
        rows[2] = "#.......#"  # the door 2 cells high: it gets out
        _, warnings = self.lint(
            tmp_path, rows, [{"creature": "cyclops", "at": [5, 1]}, {"creature": "imp", "at": [2, 2]}]
        )
        assert not any("can't reach" in w for w in warnings)

    def test_a_devil_arrives(self, make_char, fight, tmp_path):
        from types import SimpleNamespace

        from fights import fight as F

        g = room(tmp_path, ["." * 14] * 10)
        use_grid(fight, g)
        devil = fight.join(R.creature_sheet(TestCreatures.DEVIL, "Devil 1"))
        a = make_char("A")
        fight.place(a, (10, 5))
        app = SimpleNamespace(chars=[a, devil], grid=g)
        cell = PF_LOGIC.FightLogic.wave_cell(app, {"at": [10, 5]}, devil)
        assert R.place_problem(devil, cell, [a, devil], g) is None
        assert R.foot_dist(R.square(cell, 2), ((10, 5),), stairs=False) == 1  # the nearest free square
