"""A scenario fighter's loadout (scenario-entry-loadout): the file, the status, the waves, the lint."""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from conftest import initiative
from fight_harness import RecordingFight, harness_for
from fights.present.fight import setup as PF_SETUP
from fights import fight as F
from fights.engine import balance as B
from fights.engine import dice as D
from fights.engine import playout as PO
from fights.engine import resolve as R
from fights.engine import schema as S

ANVIL = {"name": "anvil", "tags": ["heavy"], "weight": 8, "value": 1}
ZONE = [1, 1, 2, 3]
FOE = {"creature": "guard_dog", "at": [8, 8], "side": "dogs"}
SLOT = {"label": "One", "side": "players", "zone": [7, 1, 8, 2]}


def common(name: str) -> dict:
    """A copy of the fixtures' common object `name`."""
    return copy.deepcopy(next(o for o in R.common_objects() if o["name"] == name))


def scenario(fighters: list[dict], waves: tuple = (), slots: tuple = (SLOT,)) -> dict:
    return {"name": "Loadout", "map": "arena.json", "fighters": fighters, "slots": list(slots), "waves": list(waves)}


def wave(*fighters: dict, **extra) -> dict:
    return {"when": {"round": 2}, "message": "More come.", "fighters": list(fighters), **extra}


def ghouls(n: int = 2, **extra) -> dict:
    return {"creature": "ghoul", "count": n, "zone": [3, 3, 4, 5], "side": "dogs", **extra}


def load(tmp_path: Path, data: dict) -> dict:
    path = tmp_path / "scenarios" / "s.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")
    return R.load_scenario(path)


def ghoul_with(**over) -> dict:
    """A ghoul's sheet from its template with `over` on the template."""
    tpl = {**copy.deepcopy(R.creature_template("ghoul")), **over}
    return {**R.creature_sheet(tpl, "Ghoul"), "_id": "ghoul"}


class TestStart:
    """scenarios "A scenario fighter's loadout": the file and the status at the start."""

    def test_armed_clones(self, tmp_path, _fight):
        sc = load(
            tmp_path, scenario([{"creature": "ghoul", "count": 3, "zone": ZONE, "holding": common("kitchen knife")}, FOE], slots=())
        )
        grid = R.load_map(sc["map_path"])
        chars, *_ = PF_SETUP.scenario_setup(_fight, sc, [], _fight.folder, grid)
        three = [c for c in chars if c["name"].startswith("Ghoul")]
        held = [_fight.state.fighters[R.fid(c)]["holding"] for c in three]
        assert len(three) == 3 and all(h["name"] == "kitchen knife" for h in held)
        assert held[0] is not held[1] and held[1] is not held[2]

    def test_only_whats_named_changes(self):
        status = R.preset_status(ghoul_with(pack=[common("bandage")]), {"holding": common("kitchen knife")})
        assert status["holding"] == common("kitchen knife")
        assert [o["name"] for o in status["pack"]] == ["bandage"]

    def test_worn_from_the_start(self):
        c = ghoul_with()
        status = R.preset_status(c, {"worn": [common("leather jacket")]})
        assert [o["name"] for o in status["worn"]] == ["leather jacket"]
        assert R.pack_load(R.Fighter.stub(c, status)) == R.weight(common("leather jacket"))

    def test_a_copy_not_the_entrys(self):
        entry = {"holding": common("kitchen knife"), "worn": [common("leather jacket")]}
        status = R.preset_status(ghoul_with(), entry)
        assert status["holding"] is not entry["holding"] and status["worn"][0] is not entry["worn"][0]

    def test_nothing_to_apply(self):
        assert R.preset_status(ghoul_with(), {"creature": "ghoul", "side": "dogs"}) is None

    @pytest.mark.parametrize("bad", [None, {**common("kitchen knife"), "at": [2, 2]}, "kitchen knife", {"tags": []}])
    @pytest.mark.parametrize("where", ["preset", "wave"])
    def test_a_bad_holding(self, bad, where):
        f = {"creature": "ghoul", "holding": bad}
        data = scenario([{**f, "at": [2, 2]}, FOE]) if where == "preset" else scenario([FOE], (wave(f),))
        errors = S.scenario_errors(data)
        assert len(errors) == 1 and "holding" in errors[0]

    def test_a_wave_fighter_takes_each_field(self):
        f = {"creature": "ghoul", "holding": common("kitchen knife"), "pack": [common("bandage")], "worn": [common("leather jacket")]}
        assert S.scenario_errors(scenario([FOE], (wave(f),))) == []

    def test_a_peaceful_places_remembered_empty_hand(self):
        """peace.setup() puts `holding: None` on an entry after validation: it still means empty hands."""
        assert R.preset_status(ghoul_with(pack=[common("bandage")]), {"holding": None})["holding"] is None


class TestWaves:
    """scenarios "A scenario fighter's loadout": a wave's fighters arrive with theirs, in a fight and in a playout."""

    def fight(self, make_char, tmp_path, waves: list, init: tuple) -> RecordingFight:
        a, b = make_char("A", initiative=5), make_char("B", initiative=1)
        R.place_scene(a, (2, 4), [])
        R.place_scene(b, (7, 4), [a])
        app = RecordingFight(
            [a, b],
            "",
            None,
            creature_dir=tmp_path / "fight",
            sides={"A": "players", "B": "dogs"},
            objectives=[{"type": "survive", "side": "players", "rounds": 8}],
            waves=waves,
        )
        app.dice = initiative([a, b], (1, 1, *init))
        harness_for(app)
        return app

    def held_by(self, app: RecordingFight) -> list[str]:
        return [
            app.session.state.fighters[R.fid(c)]["holding"]["name"] for c in app.chars if c["name"].startswith("Ghoul")
        ]

    def test_a_wave_comes_armed(self, make_char, tmp_path):
        app = self.fight(make_char, tmp_path, [wave(*self.two())], (1, 1))
        app.bring_wave(0)
        assert self.held_by(app) == ["kitchen knife"] * 2

    def two(self) -> list[dict]:
        one = {"creature": "ghoul", "zone": [3, 3, 4, 5], "side": "dogs", "holding": common("kitchen knife")}
        return R.expand_counts({"fighters": [{**one, "count": 2}]})["fighters"]

    def test_a_repeating_wave_comes_armed_each_time(self, make_char, tmp_path):
        app = self.fight(make_char, tmp_path, [wave(*self.two(), times=2, every=8)], (1, 1, 1, 1))
        app.bring_wave(0)
        app.bring_wave(0)
        assert self.held_by(app) == ["kitchen knife"] * 4

    def test_the_log_replays_the_arrival(self, make_char, tmp_path):
        """A joiner's status is in `fight.commands`, so a replay and a resume need nothing new."""
        app = self.fight(make_char, tmp_path, [wave(*self.two())], (1, 1))
        app.bring_wave(0)
        log = [json.loads(line) for line in (app.session.folder / "fight.commands").read_text().splitlines()]
        joins = [e for e in log if e.get("op") == "join" and (e.get("status") or {}).get("holding")]
        assert [e["status"]["holding"]["name"] for e in joins] == ["kitchen knife"] * 2

    def test_a_sheet_in_a_wave(self, make_char, tmp_path):
        c = make_char("Cal")
        path = tmp_path / "cal.json"
        data = {k: v for k, v in c.items() if not k.startswith("_")}
        data["starting_status"] = {**data["starting_status"], "pack": [common("kitchen knife")]}
        path.write_text(json.dumps(data), encoding="utf-8")
        f = {"sheet": str(path), "zone": [3, 3, 4, 5], "side": "dogs", "pack": [common("bandage")]}
        app = self.fight(make_char, tmp_path, [wave(f)], (1,))
        app.bring_wave(0)
        assert [o["name"] for o in app.session.state.fighters["cal"]["pack"]] == ["bandage"]

    def test_a_wave_with_no_loadout_is_as_before(self, make_char, tmp_path):
        f = {"creature": "ghoul", "zone": [3, 3, 4, 5], "side": "dogs"}
        app = self.fight(make_char, tmp_path, [wave(f)], (1,))
        app.bring_wave(0)
        ghoul = next(c for c in app.chars if c["name"].startswith("Ghoul"))
        assert app.session.state.fighters[R.fid(ghoul)]["holding"] is None

    def test_a_simulated_wave(self, tmp_path):
        data = scenario([FOE, {"creature": "ghoul", "at": [8, 1], "side": "dogs"}], (wave(ghouls(holding=common("kitchen knife"))),))
        run = PO._Run(PO.setup(load(tmp_path, data), []), D.Dice(1))
        run.roll_order()
        before = set(run.state.present)
        run.bring_wave(0)
        arrived = run.state.present - before
        assert len(arrived) == 2 and all(run.state.fighters[i]["holding"]["name"] == "kitchen knife" for i in arrived)

    def test_a_simulated_wave_with_no_loadout(self, tmp_path):
        data = scenario([FOE, {"creature": "ghoul", "at": [8, 1], "side": "dogs"}], (wave(ghouls(1)),))
        run = PO._Run(PO.setup(load(tmp_path, data), []), D.Dice(1))
        run.roll_order()
        before = set(run.state.present)
        run.bring_wave(0)
        assert all(run.state.fighters[i]["holding"] is None for i in run.state.present - before)


class TestLint:
    """scenarios "A scenario fighter's loadout": the lint."""

    def lint(self, data: dict) -> tuple[list[str], list[str]]:
        return B.lint_scenario(data)

    def test_too_much_to_carry(self):
        """A ghoul carries 2 x 5 + 2 = 12: the anvil's 8 and two jackets' 6 are over it."""
        boots = {"name": "boots", "tags": ["equipment"], "weight": 3, "wear": {"slot": "feet", "immune": ["slowed"]}}
        f = {"creature": "ghoul", "zone": [3, 3, 4, 5], "pack": [ANVIL], "worn": [common("leather jacket"), boots]}
        errors, _ = self.lint(scenario([FOE, {"creature": "ghoul", "at": [8, 1], "side": "x"}], (wave(f),)))
        assert errors == ["wave 1: Ghoul: pack: load 14 of 12 (2 x STR + 2)"]

    def test_the_sheet_or_creature_counts_where_the_entry_says_nothing(self):
        """A worn jacket on top of the template's own pack goes over, though the entry has no `pack`."""
        tpl = {**copy.deepcopy(R.creature_template("ghoul")), "pack": [ANVIL, {**ANVIL, "weight": 2}]}
        preset = {"creature": "ghoul", "at": [3, 3], "side": "x", "worn": [common("leather jacket")]}
        errors, _ = B.lint_scenario(scenario([FOE, preset]), creatures=[*R.common_creatures(), tpl])
        assert errors == ["fighters: Ghoul: pack: load 13 of 12 (2 x STR + 2)"]

    def test_armour_that_isnt(self):
        preset = {"creature": "ghoul", "at": [3, 3], "side": "x", "worn": [common("kitchen knife")]}
        errors, _ = self.lint(scenario([FOE, preset]))
        assert errors == ["fighters: Ghoul: worn: kitchen knife isn't equipment"]

    def test_said_once(self):
        worn = [common("motorcycle helmet"), common("gas mask")]
        errors, _ = self.lint(scenario([FOE, {"creature": "ghoul", "count": 6, "zone": [3, 3, 5, 5], "worn": worn}]))
        assert errors == ["fighters: Ghoul: worn: two pieces for the head (motorcycle helmet, gas mask)"]

    def test_a_pack_on_a_beast(self):
        preset = {"creature": "wolf", "at": [3, 3], "side": "x", "pack": [common("bandage")]}
        errors, _ = self.lint(scenario([FOE, preset]))
        assert errors == ["fighters: Wolf: pack: only humanoids carry one"]

    def test_a_wave_fighters_pack_needs_no_value(self):
        f = {"creature": "ghoul", "zone": [3, 3, 4, 5], "pack": [common("bandage")]}
        errors, warnings = self.lint(scenario([FOE, {"creature": "ghoul", "at": [8, 1], "side": "x"}], (wave(f),)))
        assert errors == [] and not any("not for sale" in w for w in warnings)

    def test_a_presets_pack_still_does(self):
        preset = {"creature": "ghoul", "at": [3, 3], "side": "x", "pack": [common("bandage")]}
        _, warnings = self.lint(scenario([FOE, preset]))
        assert "Ghoul: bandage has no value: it is not for sale" in warnings

    def test_a_holding_alone_is_not_checked_as_a_load(self):
        preset = {"creature": "ghoul", "at": [3, 3], "side": "x", "holding": common("kitchen knife")}
        assert self.lint(scenario([FOE, preset]))[0] == []
