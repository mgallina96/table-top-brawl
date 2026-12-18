"""A count of creatures and presets in a zone (scenario-creature-counts): the file, the loader, placement, the lint.

Scenario files live in tmp_path; the map is the fixtures' arena (interior 1,1 to 8,8, its door on the south wall), so
every zone of six cells below is free.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from fights.present.fight import setup as PF_SETUP
from fights import fight as F
from fights.engine import balance as B
from fights.engine import dice as D
from fights.engine import paths
from fights.engine import playout as PO
from fights.engine import resolve as R
from fights.engine import schema as S

ZONE = [1, 1, 2, 3]  # six free cells
ZONE_CELLS = {(x, y) for x in (1, 2) for y in (1, 2, 3)}
AIDA = paths.DATA / "fighters" / "aida_grassi.json"


def scenario(fighters: list[dict], slots: tuple = (), waves: tuple = ()) -> dict:
    return {"name": "Counts", "map": "arena.json", "fighters": fighters, "slots": list(slots), "waves": list(waves)}


def wolves(n: int, zone: list[int] | None = None, **extra) -> dict:
    return {"creature": "wolf", "count": n, "zone": zone or ZONE, "side": "pack", **extra}


FOE = {"creature": "guard_dog", "at": [8, 8], "side": "dogs"}
SLOT = {"label": "One", "side": "players", "zone": [7, 1, 8, 2]}


def load(tmp_path: Path, data: dict) -> dict:
    path = tmp_path / "scenarios" / "s.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")
    return R.load_scenario(path)


def big_stub(size: str = "large") -> dict:
    """A big fighter not on the map yet (large: a 2x2 footprint, huge: 3x3)."""
    return R.Fighter.stub({"_id": "big", "name": "Big", "size": size}, {"hp": 1, "max_hp": 1, "conditions": {}})


@pytest.fixture
def setup(tmp_path, _fight):
    """scenario_setup() of a scenario written to tmp_path, in conftest's fight: (sc, grid, its result)."""

    def go(data: dict, files: tuple = ()) -> tuple:
        sc = load(tmp_path, data)
        grid = R.load_map(sc["map_path"])
        return sc, grid, PF_SETUP.scenario_setup(_fight, sc, [str(f) for f in files], _fight.folder, grid)

    return go


class TestFile:
    """scenarios "Scenario files" and the refusals of "A count of creatures"."""

    def test_a_preset_with_a_cell_and_a_zone(self):
        errors = S.scenario_errors(scenario([{"creature": "wolf", "at": [2, 4], "zone": [1, 3, 4, 6]}]))
        assert errors == ["fighters: a preset has an 'at' and a 'zone': give one"]

    def test_a_preset_with_neither(self):
        assert S.scenario_errors(scenario([{"creature": "wolf"}])) == ["fighters: a preset needs an 'at' or a 'zone'"]

    @pytest.mark.parametrize("where", ["preset", "wave"])
    def test_a_count_of_a_sheet(self, where):
        f = {"sheet": "fighters/aida_grassi.json", "count": 2}
        data = (
            scenario([{**f, "zone": ZONE}])
            if where == "preset"
            else scenario([FOE], waves=[{"when": {"round": 2}, "message": "More.", "fighters": [f]}])
        )
        assert "a sheet is one person" in S.scenario_errors(data)[0]

    def test_a_count_with_an_id(self):
        errors = S.scenario_errors(scenario([{"id": "alpha", "creature": "wolf", "zone": [1, 1, 3, 3], "count": 2}]))
        assert "an id names one fighter" in errors[0]

    def test_a_count_on_one_cell(self):
        errors = S.scenario_errors(scenario([{"creature": "wolf", "at": [2, 4], "count": 2}]))
        assert "can't stand on one 'at' cell" in errors[0]

    def test_a_count_of_nothing(self):
        assert S.scenario_errors(scenario([wolves(0)]))

    def test_a_count_of_one(self, setup):
        sc, _, (chars, *_) = setup(scenario([{"creature": "wolf", "at": [2, 4], "count": 1}, FOE]))
        assert "count" not in sc["fighters"][0]
        assert R.position(chars[0]) == (2, 4) and chars[0]["name"] == "Wolf 1"


class TestExpansion:
    """scenarios "A count of creatures"."""

    def test_six_in_one_entry(self, setup):
        sc, _, (chars, sides, *_) = setup(scenario([wolves(6), FOE]))
        assert sc["fighters"][:6] == [{"creature": "wolf", "zone": ZONE, "side": "pack", "auto": True}] * 6
        assert sc["fighters"][6]["creature"] == "guard_dog"  # in its place in the list
        assert [c["name"] for c in chars[:6]] == [f"Wolf {i}" for i in range(1, 7)]
        assert all(sides[R.fid(c)] == "pack" for c in chars[:6])

    def test_copies_not_aliases(self, tmp_path):
        sc = load(tmp_path, scenario([wolves(2), FOE]))
        assert sc["fighters"][0] is not sc["fighters"][1] and sc["fighters"][0]["zone"] is not sc["fighters"][1]["zone"]

    def test_the_raw_record_is_left_alone(self):
        data = scenario([wolves(2), FOE])
        assert len(R.expand_counts(data)["fighters"]) == 3
        assert len(data["fighters"]) == 2 and data["fighters"][0]["count"] == 2  # the editor's document round-trips

    def test_a_wave_of_six_twice(self, tmp_path):
        wave = {
            "when": {"round": 2},
            "times": 2,
            "every": 3,
            "message": "More come.",
            "fighters": [{"creature": "wolf", "count": 6, "zone": [3, 3, 4, 5], "side": "pack"}],
        }
        one = {"creature": "wolf", "at": [8, 1], "side": "pack"}
        sc = load(tmp_path, scenario([one, FOE], slots=[SLOT], waves=[wave]))
        assert len(sc["waves"][0]["fighters"]) == 6 and all("count" not in f for f in sc["waves"][0]["fighters"])
        run = PO._Run(PO.setup(sc, []), D.Dice(1))
        run.roll_order()
        run.sc.start(run.chars, run.state.sides)
        counts = {}
        for rnd in range(1, 7):
            run.sc.round = rnd
            run.tick(round_started=True)
            counts[rnd] = sum(1 for c in run.chars if c["name"].startswith("Wolf"))
        assert counts == {1: 1, 2: 7, 3: 7, 4: 7, 5: 13, 6: 13}


class TestPlacement:
    """scenarios "Presets in a zone"."""

    def test_filling_a_zone(self, setup):
        _, _, (chars, *_) = setup(scenario([wolves(6), FOE]))
        assert {R.position(c) for c in chars[:6]} == ZONE_CELLS

    def test_big_fighters(self, setup):
        _, _, (chars, *_) = setup(scenario([{"creature": "cyclops", "count": 2, "zone": [1, 1, 6, 2], "side": "big"}, FOE]))
        assert [R.position(c) for c in chars[:2]] == [(3, 1), (5, 1)]

    def test_after_every_cell_given(self, setup):
        """A preset with an `at` later in the file still keeps its cell; the zone's fall around it."""
        _, _, (chars, *_) = setup(scenario([wolves(5), {**FOE, "at": [1, 2]}]))
        assert R.position(chars[5]) == (1, 2)
        assert {R.position(c) for c in chars[:5]} == ZONE_CELLS - {(1, 2)}

    def test_no_side_needed(self, setup):
        _, _, (chars, _, _, _, zones, *_) = setup(scenario([{"creature": "wolf", "zone": ZONE}, FOE]))
        assert R.position(chars[0]) in ZONE_CELLS and zones == {}

    def test_a_full_zone_needs_no_side(self, setup):
        with pytest.raises(ValueError, match=r"the zone 1,1 to 2,3 is full"):
            setup(scenario([{"creature": "wolf", "count": 7, "zone": ZONE}, FOE]))

    def test_not_a_deploy_zone(self, tmp_path):
        """The wave fighter with no cell comes in by the arena's door (4,9), not in the preset's zone."""
        wave = {"when": {"round": 2}, "message": "More.", "fighters": [{"creature": "guard_dog", "side": "raiders"}]}
        sc = load(tmp_path, scenario([wolves(1, side="raiders"), FOE], slots=[SLOT], waves=[wave]))
        pl = PO.setup(sc, [])
        assert "raiders" not in pl.zones
        run = PO._Run(pl, D.Dice(1))
        run.roll_order()
        run.bring_wave(0)
        cell = R.position(next(c for c in run.chars if c["name"] == "Guard dog 2"))
        assert cell not in ZONE_CELLS and cell[1] > ZONE[3]

    def test_a_slots_zone_is_kept(self, setup):
        slot = {"label": "One", "side": "players", "zone": [6, 6, 7, 7]}
        data = scenario([{"creature": "wolf", "zone": [1, 1, 2, 2], "side": "players"}, FOE], slots=[slot])
        _, _, (chars, *_, zones, _, _, _, _) = setup(data, (AIDA,))
        assert zones == {"players": (6, 6, 7, 7)} and R.position(chars[-1]) in {(6, 6), (7, 6), (6, 7), (7, 7)}

    def test_a_big_slot_fits_its_zone_when_it_can(self):
        """A huge slot on top-left 2,2 (its square inside the zone), not the centre 3,3 hanging over the edge."""
        grid, big, got = R.default_grid(), big_stub("huge"), []
        placed = [(big, {"label": "L", "side": "p", "zone": [2, 2, 4, 4]})]
        PO.place_in_zones(placed, [big], grid, {}, lambda _, x: got.append(x))
        assert got == [(2, 2)]

    def test_a_big_slot_in_a_narrow_zone_still_arrives(self):
        """A zone narrower than a slot's footprint: as before, the free cell nearest its centre, never an error."""
        grid, big, got = R.default_grid(), big_stub(), []
        zones: dict = {}
        placed = [(big, {"label": "L", "side": "p", "zone": [3, 3, 3, 3]})]
        PO.place_in_zones(placed, [big], grid, zones, lambda _, x: got.append(x))
        assert got == [(3, 3)] and zones == {"p": (3, 3, 3, 3)}

    def test_the_playout_agrees(self, setup):
        sc, _, (chars, *_) = setup(scenario([wolves(6), FOE], slots=[SLOT]), (AIDA,))
        pl = PO.setup(sc, [R.load(str(AIDA))])
        opening = {c["name"]: R.position(c) for c in pl.state.view().fighters}
        assert opening == {c["name"]: R.position(c) for c in chars}
        assert PO.play(pl, D.Dice(3), max_rounds=1)["rounds"] >= 1


class TestLint:
    """scenarios "Presets in a zone": the lint."""

    @staticmethod
    def errors(data: dict) -> list[str]:
        return B.lint_scenario(data)[0]

    def test_a_zone_too_small(self):
        assert self.errors(scenario([wolves(6), FOE])) == []
        errors = self.errors(scenario([wolves(7), FOE]))
        assert errors == ["Wolf 7: zone 1,1 to 2,3 has no room left"]

    def test_a_preset_on_a_cell_takes_room(self):
        assert self.errors(scenario([wolves(6), {**FOE, "at": [2, 2]}])) == ["Wolf 6: zone 1,1 to 2,3 has no room left"]

    def test_a_zone_off_the_map(self):
        errors = self.errors(scenario([wolves(2, [8, 8, 40, 40]), FOE]))
        assert errors[0].startswith("Wolf 1: zone 8,8 to 40,40 is outside the map")

    def test_a_zone_on_the_wall(self):
        assert "has no cell to stand on" in self.errors(scenario([wolves(1, [0, 0, 0, 0]), FOE]))[0]

    def test_presets_fill_a_slots_zone(self):
        slot = {"label": "One", "side": "players", "zone": [1, 1, 2, 3]}
        assert "holds 0 free cells for 1 slots" in self.errors(scenario([wolves(6), FOE], slots=[slot]))[0]

    def test_big_fighters_by_the_greedy_rule(self):
        """Two 2x2 in a 4x2 zone: the first takes the centre and strands the second (accepted, and reported)."""
        data = scenario([{"creature": "cyclops", "count": 2, "zone": [1, 1, 4, 2], "side": "big"}, FOE])
        assert self.errors(data) == ["Cyclops 2: zone 1,1 to 4,2 has no room left"]
        wide = scenario([{"creature": "cyclops", "count": 2, "zone": [1, 1, 6, 2], "side": "big"}, FOE])
        assert self.errors(wide) == []
