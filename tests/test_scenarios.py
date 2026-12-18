"""Scenarios: the file's schema, path resolution, balance.lint_scenario(), the catalog and fight.scenario_setup().

Scenario files and sheets live in tmp_path; maps, creatures and objects are the shipped ones (read only). The fight
conftest opens in tmp_path is where scenario_setup() saves."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from fights.engine import playout as PLAYOUT
from fights.present.fight import setup as PF_SETUP
from fights.present.map import draw as PM_DRAW
from fights.present import scenario as P_SCENARIO
from fights.engine import balance as B
from fights.engine import fightfiles as FF
from fights import fight as F
from fights.engine import ai as AI
from fights.engine import resolve as R
from fights.engine import schema as S
from conftest import sheet, state_of

ALLEY = R.MAPS_PATH / "alley.json"


def write(path: Path, data) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(data if isinstance(data, str) else json.dumps(data, indent=2), encoding="utf-8")
    return path


def sheet_file(folder: Path, name: str, **extra) -> Path:
    data = sheet(name, **extra)
    return write(folder / f"{name.lower().replace(' ', '_')}.json", data)


def dogs(**over) -> dict:
    """The dogs in the alley, as in the design: two dogs and a zone of two slots by the street."""
    data = {
        "name": "Dogs",
        "briefing": "Dogs off the chain.",
        "map": "alley.json",
        "fighters": [
            {"creature": "guard_dog", "at": [29, 4], "side": "dogs"},
            {"creature": "guard_dog", "at": [28, 5], "side": "dogs"},
        ],
        "objects": [{"name": "iron pipe", "at": [6, 6]}, {"name": "Brick", "at": [10, 9]}],
        "slots": [
            {"label": "First in", "side": "players", "zone": [1, 3, 3, 5]},
            {"label": "Second in", "side": "players", "zone": [1, 3, 3, 5]},
        ],
    }
    data.update(over)
    return data


def lint(data, path=None, **kw):
    return B.lint_scenario(data, path, **kw)


# =========================================================================== schema


class TestSchema:
    def test_a_good_record(self):
        assert S.scenario_errors(dogs(_doc="a note", tags=["blinding"])) == []
        assert S.scenario_error(dogs()) is None

    def test_sheet_and_creature(self):
        bad = dogs(fighters=[{"sheet": "fighters/aida_grassi.json", "creature": "wolf", "at": [2, 2]}])
        (msg,) = S.scenario_errors(bad)
        assert "'fighters/aida_grassi.json'" in msg and "'wolf'" in msg and "not both" in msg

    def test_neither_sheet_nor_creature(self):
        assert S.scenario_errors(dogs(fighters=[{"at": [2, 2]}])) == [
            "fighters: an entry needs a 'sheet' or a 'creature'"
        ]

    def test_a_preset_needs_a_cell(self):
        assert S.scenario_errors(dogs(fighters=[{"creature": "wolf"}])) == ["fighters: a preset needs an 'at' or a 'zone'"]

    def test_slot_with_a_cell_and_a_zone(self):
        bad = dogs(slots=[{"label": "First in", "at": [2, 4], "zone": [1, 3, 4, 6]}])
        assert S.scenario_errors(bad) == ["slots: 'First in' has an 'at' and a 'zone': give one"]

    def test_shapes(self):
        bad = dogs(slots=[{"label": "L", "zone": [1, 3]}], objects=[{"name": "brick", "at": [1, -1]}])
        assert S.scenario_errors(bad) == [
            "objects.at: must be [x, y] or [x, y, level], integers >= 0",
            "slots.zone: must be [x1, y1, x2, y2] or [x1, y1, x2, y2, level], integers >= 0",
        ]

    def test_required_and_unknown(self):
        assert S.scenario_errors({"map": "alley.json", "zap": 1}) == ["missing 'name'", "unknown fields ['zap']"]
        assert S.scenario_errors([]) == ["a scenario must be a JSON object"]

    def test_defaults(self):
        m = S.Scenario.model_validate(
            {"name": "x", "map": "y", "fighters": [{"creature": "wolf", "at": [1, 1]}], "slots": [{"label": "L"}]}
        )
        assert m.fighters[0].auto is True and m.slots[0].auto is False and m.tags == [] and m.objects == []


# =========================================================================== paths and loading


class TestLoading:
    def test_resolve_order(self, tmp_path):
        folder, base = tmp_path / "sc", tmp_path / "base"
        write(base / "m.json", "{}")
        assert R.resolve_scenario_path("m.json", folder, [base]) == (base / "m.json").resolve()
        write(folder / "m.json", "{}")  # the scenario's folder first
        assert R.resolve_scenario_path("m.json", folder, [base]) == (folder / "m.json").resolve()
        assert R.resolve_scenario_path(str(base / "m.json"), folder) == (base / "m.json").resolve()
        assert R.resolve_scenario_path("nope.json", folder, [base]) is None

    def test_a_scenario_named_like_its_map(self, tmp_path):
        """The map is looked for in the maps folders only, never as the scenario file itself."""
        sc = write(tmp_path / "alley.json", dogs())
        assert R.load_scenario(sc)["map_path"] == str((R.MAPS_PATH / "alley.json").resolve())
        assert lint(dogs(), sc) == ([], [])
        lone = write(tmp_path / "lone.json", dogs(map="lone.json"))
        with pytest.raises(SystemExit, match="map 'lone.json' not found"):
            R.load_scenario(lone)
        assert "map 'lone.json' not found" in lint(dogs(map="lone.json"), lone)[0]

    def test_a_map_by_its_file_name(self, tmp_path):
        sc = R.load_scenario(write(tmp_path / "s.json", dogs()))
        assert sc["map_path"] == str(ALLEY.resolve())
        assert sc["path"] == str((tmp_path / "s.json").resolve())
        assert sc["slots"][0]["auto"] is False and sc["fighters"][0]["auto"] is True

    def test_the_default_arena_is_none(self, tmp_path):
        assert R.load_scenario(write(tmp_path / "s.json", dogs(map="maps/arena.json")))["map_path"] is None

    def test_maps_never_beside_the_scenario(self, tmp_path):
        write(tmp_path / "alley.json", ALLEY.read_text(encoding="utf-8"))
        sc = R.load_scenario(write(tmp_path / "s.json", dogs()))
        assert sc["map_path"] == str((R.MAPS_PATH / "alley.json").resolve())
        write(tmp_path / "yard.json", ALLEY.read_text(encoding="utf-8"))  # beside the scenario: not a maps folder
        with pytest.raises(SystemExit, match="map 'yard.json' not found"):
            R.load_scenario(write(tmp_path / "s.json", dogs(map="yard.json")))

    def test_sheets_relative_to_the_folder(self, tmp_path):
        sheet_file(tmp_path / "people", "Aida")
        data = dogs(fighters=[{"sheet": "people/aida.json", "at": [5, 5]}, {"sheet": "gone.json", "at": [6, 5]}])
        sc = R.load_scenario(write(tmp_path / "s.json", data))
        assert sc["fighters"][0]["sheet"] == str((tmp_path / "people" / "aida.json").resolve())
        assert sc["fighters"][1]["sheet"] == "gone.json"  # left as written: the lint says so

    @pytest.mark.parametrize(
        "content, words",
        [
            ("{nope", "invalid JSON"),
            (json.dumps({"name": "x"}), "missing 'map'"),
            (json.dumps(dogs(map="nowhere.json")), "map 'nowhere.json' not found"),
        ],
    )
    def test_refused(self, tmp_path, content, words):
        path = write(tmp_path / "s.json", content)
        with pytest.raises(SystemExit) as e:
            R.load_scenario(path)
        assert str(path.resolve()) in str(e.value) and words in str(e.value)

    def test_catalog_keeps_a_broken_file(self, tmp_path):
        write(tmp_path / "a_good.json", dogs())
        write(tmp_path / "b_bad.json", "{nope")
        write(tmp_path / ".hidden" / "c.json", dogs())
        found = R.scenario_catalog(tmp_path)
        assert [Path(e["path"]).name for e in found] == ["a_good.json", "b_bad.json"]
        assert found[0]["scenario"]["name"] == "Dogs" and found[0]["error"] is None
        assert found[1]["scenario"] is None and "invalid JSON" in found[1]["error"]

    def test_catalog_of_a_missing_folder(self, tmp_path):
        with pytest.raises(SystemExit):
            R.scenario_catalog(tmp_path / "none")


# =========================================================================== lint


class TestLint:
    def test_clean(self, tmp_path):
        assert lint(dogs()) == ([], [])

    def test_schema_messages_first(self):
        assert lint({"name": "x"}) == (["missing 'map'"], [])

    def test_a_preset_on_the_wall(self):
        errors, _ = lint(
            dogs(fighters=[{"creature": "guard_dog", "at": [0, 0]}, {"creature": "guard_dog", "at": [28, 5]}])
        )
        assert errors == ["Guard dog 1: cell 0,0 blocks (the wall)"]

    def test_off_the_map(self):
        errors, _ = lint(dogs(objects=[{"name": "brick", "at": [40, 2]}]))
        assert errors == ["brick: cell 40,2 is off the map (32x12)"]

    def test_the_second_creature_is_named_as_spawned(self):
        errors, _ = lint(
            dogs(fighters=[{"creature": "guard_dog", "at": [29, 4]}, {"creature": "guard_dog", "at": [17, 4]}])
        )
        assert errors == ["Guard dog 2: cell 17,4 blocks (the fence)"]

    def test_two_on_one_cell(self):
        errors, _ = lint(dogs(slots=[{"label": "Lead", "at": [29, 4]}]))
        assert errors == ["Guard dog 1 and slot 'Lead' share cell 29,4"]

    def test_two_zones_for_one_side(self):
        errors, _ = lint(
            dogs(
                slots=[
                    {"label": "a", "side": "players", "zone": [1, 3, 4, 6]},
                    {"label": "b", "side": "players", "zone": [27, 3, 30, 6]},
                ]
            )
        )
        assert errors == ["slots of players use two zones"]

    def test_a_zone_needs_a_side(self):
        errors, _ = lint(dogs(slots=[{"label": "a", "zone": [1, 3, 3, 5]}, {"label": "b"}]))
        assert errors == ["slot 'a': a zone needs a side"]

    def test_a_zone_off_the_map(self):
        errors, _ = lint(dogs(slots=[{"label": "a", "side": "p", "zone": [30, 3, 33, 5]}, {"label": "b"}]))
        assert errors == ["the p zone is outside the map (32x12)"]

    def test_a_zone_too_small(self):
        # 1,3 and 2,3 stand; 0,3 is the street (floor too) and a dog takes 2,3
        errors, _ = lint(
            dogs(
                fighters=[{"creature": "guard_dog", "at": [2, 3]}, {"creature": "guard_dog", "at": [28, 5]}],
                slots=[{"label": f"s{i}", "side": "p", "zone": [1, 3, 2, 3]} for i in range(2)],
            )
        )
        assert errors == ["the p zone holds 1 free cells for 2 slots"]

    def test_only_traps_and_one_slot(self):
        errors, _ = lint(
            dogs(
                fighters=[{"creature": "blade_trap", "at": [10, 5]}, {"creature": "blade_trap", "at": [12, 5]}],
                slots=[{"label": "you", "at": [2, 4]}],
            )
        )
        assert errors == [B.TOO_FEW]

    def test_unknown_creature_and_object(self):
        errors, _ = lint(
            dogs(
                fighters=[{"creature": "dragon", "at": [29, 4]}, {"creature": "guard_dog", "at": [28, 5]}],
                objects=[{"name": "laser", "at": [6, 6]}],
            )
        )
        assert errors == ["fighters: unknown creature 'dragon'", "objects: unknown object 'laser'"]

    def test_map_not_found(self):
        errors, _ = lint(dogs(map="nowhere.json"))
        assert errors == ["map 'nowhere.json' not found"]

    def test_sheets(self, tmp_path):
        sheet_file(tmp_path, "Aida")
        write(tmp_path / "bad.json", {"name": "Bad"})
        data = dogs(
            fighters=[
                {"sheet": "aida.json", "at": [29, 4]},
                {"sheet": "bad.json", "at": [28, 5]},
                {"sheet": "gone.json", "at": [28, 6]},
            ]
        )
        errors, _ = lint(data, tmp_path / "s.json")
        assert errors == [
            "fighters: 'bad.json': " + f"{tmp_path / 'bad.json'}: missing 'stats'",
            "fighters: sheet 'gone.json' not found",
        ]

    def test_two_presets_with_one_name(self, tmp_path):
        sheet_file(tmp_path, "Aida")
        sheet_file(tmp_path / "other", "Aida")
        errors, _ = lint(
            dogs(fighters=[{"sheet": "aida.json", "at": [29, 4]}, {"sheet": "other/aida.json", "at": [28, 5]}]),
            tmp_path / "s.json",
        )
        assert errors == ["two fighters are named 'Aida'"]

    def test_no_slots_warns(self):
        assert lint(dogs(slots=[])) == ([], [B.NO_SLOTS])

    def test_hooks_lint_records_in_memory(self, tmp_path):
        """The editor's way: the map, the sheets, the creatures and the objects it holds, none of them on disk."""
        room = {
            "name": "Room",
            "rows": ["#####", "#...#", "#...#", "#####"],
            "legend": {"#": {"name": "the wall", "tags": ["wall"], "blocks": True}},
        }
        maps = {(tmp_path / "maps" / "room.json").resolve(): room}
        sheets = {(tmp_path / "zed.json").resolve(): dict(sheet("Zed"), fixed=False)}
        data = {
            "name": "In memory",
            "map": "room.json",
            "fighters": [{"sheet": "zed.json", "at": [1, 1]}, {"creature": "imp", "at": [2, 1]}],
            "objects": [{"name": "rock", "at": [3, 2]}],
            "slots": [{"label": "you", "at": [1, 2]}],
        }
        got = lint(
            data,
            tmp_path / "s.json",
            grid_for=lambda p: maps.get(p.resolve()),
            map_bases=[tmp_path / "maps"],
            sheet_for=lambda p: sheets.get(p.resolve()),
            creatures=[{"id": "imp", "name": "Imp"}],
            objects=[{"name": "Rock"}],
        )
        assert got == ([], ["map: no exit: flee can't be used here"])

    def test_map_lint_errors(self, tmp_path):
        broken = {"name": "Broken", "rows": ["#?#"], "legend": {"#": {"name": "the wall", "blocks": True}}}
        errors, _ = lint(
            dogs(map="b.json"), tmp_path / "s.json", grid_for=lambda p: broken if p.name == "b.json" else None
        )
        assert errors == ["map: rows: unknown glyph '?'"]

    def test_a_sheet_the_hook_refuses(self, tmp_path):
        def refuse(p):
            raise SystemExit("not a sheet")

        errors, _ = lint(
            dogs(fighters=[{"sheet": "x.json", "at": [29, 4]}, {"creature": "guard_dog", "at": [28, 5]}]),
            tmp_path / "s.json",
            sheet_for=refuse,
        )
        assert errors == ["fighters: 'x.json': not a sheet"]


class TestObjectiveLint:
    """lint_scenario()'s checks of objectives, waves and preset ids."""

    def test_clean(self):
        data = dogs(
            fighters=[
                {"creature": "guard_dog", "at": [29, 4], "side": "dogs", "id": "alpha"},
                {"creature": "guard_dog", "at": [28, 5], "side": "dogs"},
            ],
            objectives=[
                {"type": "escape", "side": "players", "count": 1},
                {"type": "defeat", "side": "players", "who": ["alpha"]},
                {"type": "reach", "side": "players", "zone": [30, 3, 31, 5]},
                {"type": "take", "side": "players", "object": "Iron Pipe"},
                {"type": "last_side", "side": "dogs"},
            ],
            waves=[
                {
                    "when": {"round": 4},
                    "message": "A fourth dog slips out of the back door.",
                    "fighters": [{"creature": "guard_dog", "at": [11, 10], "side": "dogs"}],
                },
                {
                    "when": {"entered": [10, 3, 16, 9], "side": "players"},
                    "message": "More dogs.",
                    "fighters": [
                        {"creature": "guard_dog", "zone": [25, 1, 30, 2], "side": "dogs"},
                        {"creature": "guard_dog", "side": "dogs"},
                    ],
                },
                {
                    "when": {"down": "dogs", "count": 2},
                    "message": "The owner comes out.",
                    "fighters": [{"creature": "guard_dog", "at": [11, 10]}],
                },
            ],
        )
        assert lint(data) == ([], [])

    def test_schema(self):
        errors, _ = lint(dogs(objectives=[{"type": "survive", "side": "players", "rounds": 0}]))
        assert errors == ["objectives.rounds: must be an integer >= 1"]
        errors, _ = lint(dogs(objectives=[{"type": "escape", "side": "players", "count": 0}]))
        assert errors == ["objectives.count: must be an integer >= 1"]
        errors, _ = lint(dogs(objectives=[{"type": "last_side", "side": "players", "rounds": 3}]))
        assert errors == ["objectives: last_side takes no 'rounds'"]
        errors, _ = lint(dogs(objectives=[{"type": "take", "side": "players"}]))
        assert errors == ["objectives: take needs 'object'"]
        errors, _ = lint(
            dogs(
                waves=[
                    {
                        "when": {"round": 1, "down": "dogs", "count": 1},
                        "message": "m",
                        "fighters": [{"creature": "wolf"}],
                    }
                ]
            )
        )
        assert errors == ["waves: 'when' needs exactly one of 'round', 'entered' or 'down'"]

    def test_unknown_id_and_duplicates(self):
        data = dogs(
            fighters=[
                {"creature": "guard_dog", "at": [29, 4], "id": "rex"},
                {"creature": "guard_dog", "at": [28, 5], "id": "rex"},
            ],
            objectives=[{"type": "protect", "side": "players", "who": ["fido"]}],
        )
        errors, _ = lint(data)
        assert errors == ["two presets have the id 'rex'", "objectives: protect for players: unknown id 'fido'"]

    def test_zones_off_the_map_or_blocking(self):
        data = dogs(
            objectives=[{"type": "reach", "side": "players", "zone": [30, 3, 40, 5]}],
            waves=[
                {
                    "when": {"entered": [17, 3, 17, 5], "side": "players"},
                    "message": "m",
                    "fighters": [{"creature": "guard_dog", "zone": [0, 0, 1, 0]}],
                }
            ],
        )
        errors, _ = lint(data)
        assert errors == [
            "objectives: reach for players: zone 30,3 to 40,5 is outside the map (32x12)",
            "wave 1: zone 17,3 to 17,5 has no cell to stand on",
            "wave 1: Guard dog 3: zone 0,0 to 1,0 has no cell to stand on",
        ]

    def test_wave_cells(self):
        data = dogs(
            waves=[
                {
                    "when": {"round": 2},
                    "message": "m",
                    "fighters": [{"creature": "guard_dog", "at": [0, 0]}, {"creature": "wolf", "at": [50, 1]}],
                }
            ]
        )
        errors, _ = lint(data)
        assert errors == [
            "wave 1: Guard dog 3: cell 0,0 blocks (the wall)",
            "wave 1: Wolf 1: cell 50,1 is off the map (32x12)",
        ]

    def test_unknown_object_in_take(self):
        errors, _ = lint(dogs(objectives=[{"type": "take", "side": "players", "object": "laser"}]))
        assert errors == ["objectives: take for players: unknown object 'laser'"]

    def test_a_wave_fighter_that_doesnt_resolve(self, tmp_path):
        data = dogs(
            waves=[{"when": {"round": 2}, "message": "m", "fighters": [{"creature": "dragon"}, {"sheet": "gone.json"}]}]
        )
        errors, _ = lint(data, tmp_path / "s.json")
        assert errors == ["wave 1: unknown creature 'dragon'", "wave 1: sheet 'gone.json' not found"]

    def test_a_digit_in_a_message(self):
        errors, _ = lint(
            dogs(
                waves=[{"when": {"round": 2}, "message": "2 more dogs arrive", "fighters": [{"creature": "guard_dog"}]}]
            )
        )
        assert errors == ["wave 1: the message has a digit (the narrator's words have no numbers)"]

    def test_a_sheet_in_a_repeating_wave(self, tmp_path):
        ann = sheet_file(tmp_path / "f", "Ann")
        data = dogs(
            waves=[
                {
                    "when": {"round": 2},
                    "message": "m",
                    "times": 3,
                    "every": 2,
                    "fighters": [{"creature": "guard_dog"}, {"sheet": str(ann)}],
                }
            ]
        )
        errors, _ = lint(data, tmp_path / "s.json")
        assert errors == ["wave 1: Ann is a sheet, who comes in once: a repeating wave brings creatures"]

    @pytest.mark.parametrize(
        "repeat, message",
        [
            ({"times": 3}, "waves: 'times' goes with an 'every' (the rounds between arrivals)"),
            ({"every": 2}, "waves: 'every' goes with a 'times' of at least 2"),
            ({"times": 1, "every": 2}, "waves: 'every' goes with a 'times' of at least 2"),
        ],
        ids=["times-alone", "every-alone", "every-once"],
    )
    def test_times_and_every_go_together(self, repeat, message):
        data = dogs(waves=[{"when": {"round": 2}, "message": "m", "fighters": [{"creature": "guard_dog"}], **repeat}])
        assert any(message in e for e in S.scenario_errors(data))

    def test_times_with_every_is_fine(self):
        data = dogs(
            waves=[
                {"when": {"round": 2}, "message": "m", "fighters": [{"creature": "guard_dog"}], "times": 10, "every": 2}
            ]
        )
        assert S.scenario_errors(data) == [] and lint(data)[0] == []

    def test_a_side_nobody_is_on(self):
        data = dogs(
            objectives=[{"type": "last_side", "side": "cops"}],
            waves=[{"when": {"down": "cats", "count": 1}, "message": "m", "fighters": [{"creature": "guard_dog"}]}],
        )
        errors, _ = lint(data)
        assert errors == [
            "objectives: last_side for cops: no preset, slot or wave is on side 'cops'",
            "wave 1: no preset, slot or wave is on side 'cats'",
        ]

    def test_a_wave_side_is_a_side(self):
        """A side only a wave brings is known (no error) but has nobody at the start (the warning)."""
        data = dogs(
            objectives=[{"type": "last_side", "side": "cops"}],
            waves=[
                {"when": {"round": 3}, "message": "Sirens.", "fighters": [{"creature": "guard_dog", "side": "cops"}]}
            ],
        )
        assert lint(data) == ([], ["objectives: side 'cops' has no slot and no preset that can act"])

    def test_the_warning_for_fixed_presets_only(self):
        data = dogs(
            fighters=[
                {"creature": "blade_trap", "at": [10, 5], "side": "traps"},
                {"creature": "guard_dog", "at": [28, 5]},
            ],
            objectives=[{"type": "last_side", "side": "traps"}],
        )
        assert lint(data) == ([], ["objectives: side 'traps' has no slot and no preset that can act"])


# =========================================================================== scenario_setup()


@pytest.fixture
def setup(tmp_path, _fight):
    """scenario_setup() of a scenario written to tmp_path, in conftest's fight."""

    def go(data, files=(), **kw):
        sc = R.load_scenario(write(tmp_path / "scenarios" / "s.json", data))
        grid = R.load_map(sc["map_path"])
        return sc, grid, PF_SETUP.scenario_setup(_fight, sc, [str(f) for f in files], _fight.folder, grid, **kw)

    return go


class TestAttitudes:
    """scenarios "Attitude of presets and wave fighters" (ai-attitudes)."""

    def test_a_hostage_to_lead_out(self, setup, tmp_path):
        a, b = sheet_file(tmp_path, "A"), sheet_file(tmp_path, "B")
        data = dogs(
            fighters=[
                {"creature": "guard_dog", "at": [29, 4], "side": "dogs"},
                {"creature": "guard_dog", "at": [28, 5], "side": "players", "attitude": "follow", "id": "hostage"},
            ]
        )
        sc, _, (chars, *_, refs) = setup(data, [a, b])
        attitudes = PF_SETUP.scenario_attitudes(sc, chars)
        hostage = next(c for c in chars if R.fid(c) == refs["hostage"])
        assert attitudes == {R.fid(hostage): "follow"}
        assert AI.attitude_of(hostage, attitudes) == "follow"
        assert PF_SETUP.scenario_attitudes(sc, chars, {"A": "defensive"})["a"] == "defensive"  # the command line's on top

    def test_a_typo(self):
        errors, _ = lint(dogs(fighters=[{"creature": "guard_dog", "at": [29, 4], "attitude": "scared"}]))
        assert errors and "attitude" in errors[0]
        assert all(x in errors[0] for x in ("aggressive", "defensive", "passive", "avoiding", "follow"))
        wave = {"when": {"round": 2}, "message": "More.", "fighters": [{"creature": "guard_dog", "attitude": "x"}]}
        errors, _ = lint(dogs(waves=[wave]))
        assert any("attitude" in e for e in errors)
        wave["fighters"][0]["attitude"] = "avoiding"
        assert not any("attitude" in e for e in lint(dogs(waves=[wave]))[0])


class TestSetup:
    def test_dogs_in_the_alley(self, setup, tmp_path, _fight, fight):
        a, b = sheet_file(tmp_path, "A"), sheet_file(tmp_path, "B")
        sc, grid, (chars, sides, lethal, auto, zones, env, map_path, intro, refs) = setup(dogs(), [a, b])
        assert [c["name"] for c in chars] == ["Guard dog 1", "Guard dog 2", "A", "B"]
        cells = {c["name"]: R.position(c) for c in chars}
        assert cells["Guard dog 1"] == (29, 4) and cells["Guard dog 2"] == (28, 5)
        assert all(PLAYOUT.in_zone(cells[n], (1, 3, 3, 5)) for n in "AB") and cells["A"] != cells["B"]
        assert cells["A"] == (2, 4)  # the zone's centre first
        dog1, dog2 = (R.fid(c) for c in chars[:2])  # spawned: uuid ids; a.json and b.json: "a" and "b"
        assert sides == {dog1: "dogs", dog2: "dogs", "a": "players", "b": "players"}
        assert auto == {dog1, dog2} and lethal == {}
        assert zones == {"players": (1, 3, 3, 5)}
        assert sorted((o["name"], tuple(o["at"])) for o in fight.state.ground) == [
            ("brick", (10, 9)),
            ("iron pipe", (6, 6)),
        ]
        assert map_path == str(ALLEY.resolve()) and env == ""
        assert intro == ["Scenario: Dogs", "Dogs off the chain."] and refs == {}
        assert (_fight.folder / f"{dog1}.json").exists() and (_fight.folder / f"{dog2}.json").exists()
        state = state_of(_fight.folder)
        assert state["fighters"]["a"]["position"] == [2, 4] and len(state["ground"]) == 2
        assert R.band_between(chars[2], next(c for c in chars if R.fid(c) == "b")) == "striking"

    def test_presets_sheets_slots_and_overrides(self, setup, tmp_path):
        aida, a, b = sheet_file(tmp_path, "Aida"), sheet_file(tmp_path, "A"), sheet_file(tmp_path, "B")
        data = dogs(
            tags=["blinding"],
            fighters=[
                {"sheet": str(aida), "at": [20, 6], "side": "dogs", "auto": False, "lethality": "dead"},
                {"creature": "guard_dog", "at": [29, 4]},
            ],
            slots=[
                {"label": "L", "side": "players", "at": [2, 8], "auto": True, "lethality": "unconscious"},
                {"label": "Free"},
            ],
        )
        _, _, (chars, sides, lethal, auto, zones, env, _, intro, _) = setup(
            data, [a, b], sides={"B": "loners"}, lethal={"Aida": "down"}, auto={"B"}, env="wall, blinding"
        )
        by = {c["name"]: c for c in chars}
        assert list(by) == ["Aida", "Guard dog 1", "A", "B"]
        assert R.position(by["Aida"]) == (20, 6) and R.position(by["A"]) == (2, 8)
        assert R.needs_cell(by["B"])  # neither a cell nor a zone: the placement screen's
        assert sides == {"aida": "dogs", "a": "players", "b": "loners"}  # by id; given by name
        assert lethal == {"aida": "down", "a": "unconscious"}
        assert auto == {R.fid(by["Guard dog 1"]), "a", "b"} and zones == {}
        assert env == "blinding,wall"

    def test_creatures_avoid_the_slot_names(self, setup, tmp_path):
        dog = sheet_file(tmp_path, "Guard dog")
        _, _, (chars, *_) = setup(dogs(fighters=[{"creature": "guard_dog", "at": [29, 4]}]), [dog])
        assert [c["name"] for c in chars] == ["Guard dog 2", "Guard dog"]

    def test_a_name_twice(self, setup, tmp_path):
        a = sheet_file(tmp_path, "A")
        with pytest.raises(ValueError, match="A is already in the scene"):
            setup(dogs(), [a, a])

    def test_preset_ids_become_refs(self, setup, tmp_path):
        data = dogs(
            fighters=[
                {"creature": "guard_dog", "at": [29, 4], "id": "rex"},
                {"creature": "guard_dog", "at": [28, 5], "id": "fido"},
            ]
        )
        chars, *_, refs = setup(data, [sheet_file(tmp_path, "A"), sheet_file(tmp_path, "B")])[2]
        assert refs == {"rex": R.fid(chars[0]), "fido": R.fid(chars[1])}  # preset id -> fighter id

    def test_wave_sheets_resolve_like_presets(self, tmp_path):
        sheet_file(tmp_path / "scenarios", "Cop")
        data = dogs(
            waves=[
                {
                    "when": {"round": 2},
                    "message": "m",
                    "fighters": [{"sheet": "cop.json"}, {"creature": "wolf", "auto": False}],
                }
            ]
        )
        sc = R.load_scenario(write(tmp_path / "scenarios" / "s.json", data))
        cop, wolf = sc["waves"][0]["fighters"]
        assert cop["sheet"] == str((tmp_path / "scenarios" / "cop.json").resolve()) and cop["auto"] is True
        assert wolf["auto"] is False and sc["objectives"] == []

    def test_no_briefing(self, setup, tmp_path):
        data = dogs()
        del data["briefing"]
        _, _, result = setup(data, [sheet_file(tmp_path, "A"), sheet_file(tmp_path, "B")])
        assert result[-2] == ["Scenario: Dogs"]


class TestHelpers:
    def test_find_scenario(self, tmp_path):
        write(tmp_path / "dogs_in_town.json", dogs(name="Hounds"))
        path = str((tmp_path / "dogs_in_town.json").resolve())
        assert PF_SETUP.find_scenario("dogs_in_town", tmp_path) == path
        assert PF_SETUP.find_scenario("HOUNDS", tmp_path) == path
        assert PF_SETUP.find_scenario(str(tmp_path / "dogs_in_town.json"), tmp_path / "x") == path
        assert PF_SETUP.find_scenario("cats", tmp_path) is None
        assert PF_SETUP.find_scenario("cats", tmp_path / "missing") is None

    def test_entries_fold_the_lint_in(self, tmp_path):
        write(tmp_path / "a.json", dogs())
        write(tmp_path / "b.json", dogs(objects=[{"name": "laser", "at": [6, 6]}]))
        found = FF.scenario_entries(tmp_path)
        assert found[0]["error"] is None and found[0]["scenario"] is not None
        assert found[1]["error"] == "objects: unknown object 'laser'"

    def test_entries_are_alphabetical(self, tmp_path):
        """Scenarios spec: the list is alphabetical (by name, any case; a file that doesn't load by its file name)."""
        write(tmp_path / "a.json", dogs(name="zoo run"))
        write(tmp_path / "b.json", dogs(name="Market"))
        write(tmp_path / "c.json", dogs(name="Alley"))
        write(tmp_path / "d.json", "not json")
        found = FF.scenario_entries(tmp_path)
        assert [(e["scenario"] or {}).get("name") or Path(e["path"]).name for e in found] == [
            "Alley",
            "d.json",
            "Market",
            "zoo run",
        ]

    def test_picker_says_why_no_scenario_is_usable(self, tmp_path, monkeypatch):
        """Scenarios spec: with no usable scenario the menu says so, with the real loading error."""
        write(tmp_path / "a.json", dogs(name="Market", objects=[{"name": "laser", "at": [6, 6]}]))
        write(tmp_path / "b.json", dogs(name="Alley", objects=[{"name": "laser", "at": [6, 6]}]))
        _, problem = FF.picker_scenarios(tmp_path)
        assert problem == f"no usable scenario in {tmp_path}: Alley: objects: unknown object 'laser' (and 1 more)"
        write(tmp_path / "c.json", dogs())
        assert FF.picker_scenarios(tmp_path)[1] is None
        assert FF.picker_scenarios(tmp_path / "missing")[1].startswith(f"no usable scenario in {tmp_path / 'missing'}: ")

        def broken_pool(path, **kw):
            raise SystemExit("monsters.json: great_blob: duplicate action id 'acid_burst'")

        monkeypatch.setattr(FF, "lint_scenario_file", broken_pool)
        assert FF.picker_scenarios(tmp_path)[1] == (
            f"no usable scenario in {tmp_path}: monsters.json: great_blob: duplicate action id 'acid_burst'"
        )

    def test_entries_lint_errors_only(self, tmp_path, monkeypatch):
        """The list asks the lint for errors only: the map's slow warnings (its regions) aren't looked for."""
        write(tmp_path / "a.json", dogs())
        monkeypatch.setattr(B, "map_regions", lambda grid: pytest.fail("the list walked the map's regions"))
        assert FF.scenario_entries(tmp_path)[0]["error"] is None

    def test_sheet_options(self, tmp_path):
        sheet_file(tmp_path / "f", "Zed")
        sheet_file(tmp_path / "f" / "sub", "Amy")
        write(tmp_path / "f" / "junk.json", {"name": "Junk"})
        assert [n for n, _ in FF.sheet_options(tmp_path / "f")] == ["Amy", "Zed"]
        assert FF.sheet_options(tmp_path / "none") == []

    def test_briefing(self, tmp_path):
        sc = R.load_scenario(write(tmp_path / "s.json", dogs()))
        text = P_SCENARIO.scenario_briefing(sc).plain
        lines = text.split("\n")
        assert lines[0] == "Dogs off the chain."
        # no objectives in the file: last_side for each side (OB.defaults()), in the order they appear
        assert lines[lines.index("Goals") + 1 : lines.index("Goals") + 3] == [
            "  dogs     be the last side standing",
            "  players  be the last side standing",
        ]
        assert "Waves" not in lines  # none
        assert "  dogs  Guard dog 1, Guard dog 2  AI" in lines
        assert lines[-3:] == ["Slots", "  First in   players  zone 1,3 to 3,5", "  Second in  players  zone 1,3 to 3,5"]

    def test_briefing_of_wolves_in_the_park(self):
        sc = R.load_scenario(R.SCENARIOS_PATH / "wolves_in_the_park.json")
        colors = P_SCENARIO.scenario_colors(sc)
        text = P_SCENARIO.scenario_briefing(sc, colors)
        lines = text.plain.split("\n")
        assert lines[0].startswith("A pack came down from the hills")
        assert "  players  survive 8 rounds · they held out until the wardens came" in lines
        assert "  pack     be the last side standing · the park is theirs" in lines
        assert "  when players enter 2,14 to 15,22: Wolf ×2 (pack)" in lines
        assert "  pack  Wolf Alpha 1, Wolf 1, Wolf 2, Wolf 3  AI" in lines
        assert [ln.split()[0] for ln in lines[lines.index("Slots") + 1 :]] == ["Lead", "Second", "Third"]
        # each side in its colour, the same the map gives it
        players = text.plain.index("players  survive")
        assert any(s.start == players and colors["players"] in str(s.style) for s in text.spans)
        palette = PM_DRAW.palette_of(None)
        assert colors == {"pack": palette[0], "players": palette[1]}

    def test_briefing_of_a_bare_scenario(self, tmp_path):
        sc = R.load_scenario(write(tmp_path / "s.json", {"name": "Bare", "map": "alley.json"}))
        assert P_SCENARIO.scenario_briefing(sc).plain == "Slots\n  none"

    @pytest.mark.parametrize(
        "when, words",
        [
            ({"round": 5}, "round 5"),
            ({"entered": [2, 14, 15, 22], "side": "players"}, "when players enter 2,14 to 15,22"),
            ({"down": "dogs", "count": 2}, "when 2 of dogs are down"),
            ({"down": "dogs", "count": 1}, "when 1 of dogs is down"),
        ],
        ids=["round", "entered", "down", "down-one"],
    )
    def test_wave_when(self, when, words):
        assert P_SCENARIO.wave_when(when) == words

    @pytest.mark.parametrize(
        "wave, words",
        [
            ({}, ""),
            ({"times": 1}, ""),
            ({"times": 10, "every": 2}, "then every 2 rounds, 10 times in all"),
            ({"times": 3, "every": 1}, "then every round, 3 times in all"),
        ],
        ids=["once", "times-one", "every-two", "every-round"],
    )
    def test_wave_repeat(self, wave, words):
        assert P_SCENARIO.wave_repeat(wave) == words

    def test_wave_arrivals(self, tmp_path):
        ann = sheet_file(tmp_path / "f", "Ann")
        fighters = [
            {"creature": "wolf", "side": "pack"},
            {"sheet": str(ann), "side": "pack"},
            {"creature": "wolf", "side": "pack"},
            {"creature": "guard_dog", "side": "dogs"},
        ]
        assert P_SCENARIO.wave_arrivals(fighters) == "Wolf ×2, Ann, Guard dog (pack, dogs)"
        assert P_SCENARIO.wave_arrivals([{"creature": "ghoul"}]) == "Ghoul"

    @pytest.mark.parametrize(
        "goal, words",
        [
            ({"type": "last_side"}, "be the last side standing"),
            ({"type": "defeat"}, "defeat every foe"),
            ({"type": "defeat", "who": ["boss"]}, "defeat Big Boss"),
            ({"type": "survive", "rounds": 1}, "survive 1 round"),
            ({"type": "escape", "count": 2}, "get 2 out"),
            ({"type": "escape"}, "get everyone out"),
            ({"type": "reach", "zone": [1, 2, 3, 4]}, "reach 1,2 to 3,4"),
            ({"type": "take", "object": "brick"}, "take the brick"),
            ({"type": "protect", "who": ["boss"]}, "protect Big Boss"),
        ],
    )
    def test_goal_text(self, goal, words):
        assert P_SCENARIO.goal_text({"side": "s", **goal}, {"boss": "Big Boss"}) == words

    def test_scenario_map(self, tmp_path):
        sc = R.load_scenario(
            write(
                tmp_path / "s.json",
                dogs(
                    slots=[
                        {"label": "First in", "side": "players", "zone": [1, 3, 3, 5]},
                        {"label": "Lone", "at": [5, 5]},
                    ]
                ),
            )
        )
        grid = R.load_map(sc["map_path"])
        assert P_SCENARIO.place_cells(sc["slots"][0], grid) == {(x, y) for x in range(1, 4) for y in range(3, 6)}
        assert P_SCENARIO.place_cells(sc["slots"][1], grid) == {(5, 5)}
        assert P_SCENARIO.place_cells({"label": "x"}, grid) == set()
        text, full = P_SCENARIO.scenario_map(sc, grid, 2 * grid["w"], grid["h"], lit=sc["slots"])
        assert full and len(text.plain.split("\n")) == grid["h"]
        rows = text.plain.split("\n")
        assert rows[4][58:60] == "G1" and rows[5][56:58] == "G2"  # the dogs, the fight's markers
        assert rows[5][10:12] == "Lo"  # a slot with a cell: its label
        plain, _ = P_SCENARIO.scenario_map(sc, grid, 2 * grid["w"], grid["h"])
        assert text.plain == plain.plain and text.spans != plain.spans  # the slots' cells only tinted
        small, full = P_SCENARIO.scenario_map(sc, grid, 40, 6)
        assert not full and len(small.plain.split("\n")) <= 6 and max(map(len, small.plain.split("\n"))) <= 40

    def test_bottom_rows(self):
        grid = {"w": 40, "h": 24}
        assert P_SCENARIO.bottom_rows(43, 124, 15, grid) == 15  # the map fits full size above it
        assert P_SCENARIO.bottom_rows(43, 124, 30, grid) == 17  # what the full-size map leaves
        assert P_SCENARIO.bottom_rows(30, 124, 30, grid) == 15  # too little left: half, the map in its overview
        assert P_SCENARIO.bottom_rows(43, 60, 30, grid) == 21  # too narrow for full size
        assert P_SCENARIO.bottom_rows(43, 124, 30, None) == 21

    def test_sheet_card(self):
        card = FF.sheet_card(F.FIGHTERS_PATH / "aida_grassi.json").plain.replace(FF.NBSP, " ")
        assert card.split("\n") == [
            "Aida Grassi",
            "average · dodger",
            "STR 4  AGI 5  END 6  TEC 3  WIT 7  NRV 5",
            "HP 30 · stamina 16",
            "initiative 4 · speed 3",
            "holding hardback library book",
            "4 own actions",
        ]
        assert FF.sheet_card(None).plain == "(choose a sheet)"

    def test_sheet_card_of_a_bad_file(self, tmp_path):
        assert FF.sheet_card(write(tmp_path / "x.json", "{")).plain.startswith("can't read x.json")
        assert FF.sheet_card(write(tmp_path / "y.json", {"name": "Y"})).plain.startswith("y.json: ")
