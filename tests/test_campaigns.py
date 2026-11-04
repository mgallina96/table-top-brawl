"""Campaigns without Textual: files and their lint, the party, what it carries, flags and branching, the state, from
the campaigns spec's scenarios.

Campaign files and their scenarios live in tmp_path (a scenario's map is the fixtures', found by name); sheets are
the fixtures' (`fighters/x.json` resolves under paths.DATA). A step is played by open_step() then record_step() with
the statuses and preset fates the fight screen would hand over."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from fights.engine import balance as B
from fights.engine import campaign as C
from fights.engine import objectives as OB
from fights.engine import paths
from fights.engine import resolve as R
from fights.engine import schema as S

AIDA = {"sheet": "fighters/aida_grassi.json"}
ZOIE = {"sheet": "fighters/zoie_ross.json"}
WOLF = {"creature": "wolf"}
WIN = {"side": "players", "result": "win", "type": "defeat", "text": "the gang is done"}
LOSS = {"side": "gang", "result": "win", "type": "last_side", "text": "the alley is theirs"}


def write(path: Path, data) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return path


def scenario(tmp_path, name="Boss Alley", *, boss=True, slots=2, other_side=False) -> str:
    """A scenario in tmp_path (the fixtures' Dogs in the Alley as a gang with a boss), its file name."""
    sc = json.loads((paths.DATA / "scenarios" / "dogs_in_the_alley.json").read_text(encoding="utf-8"))
    sc["name"] = name
    for f in sc["fighters"]:
        f["side"] = "gang"
    if boss:
        sc["fighters"][0]["id"] = "boss"
    sc["objectives"] = [{"type": "defeat", "side": "players"}, {"type": "last_side", "side": "gang"}]
    sc["waves"] = []
    sc["slots"] = [{"label": f"Slot {i}", "side": "players", "zone": [1, 3, 3, 5]} for i in range(1, slots + 1)]
    if other_side:
        sc["slots"].append({"label": "Odd one", "side": "gang", "zone": [20, 3, 22, 5]})
    stem = name.lower().replace(" ", "_")
    write(tmp_path / f"{stem}.json", sc)
    return f"{stem}.json"


def branching(tmp_path, **over) -> dict:
    """The spec's alley: won with the boss spared goes to the rooftop, won otherwise to the warehouse, lost: captured."""
    alley = scenario(tmp_path)
    data = {
        "name": "Night Shift",
        "briefing": "A long night.",
        "party": {"size": 2},
        "start": "alley",
        "steps": [
            {
                "id": "alley",
                "scenario": alley,
                "briefing": "The alley first.",
                "win_text": "The alley is clear.",
                "lose_text": "They dragged you off.",
                "sets": [{"flag": "boss_spared", "when": {"alive": "boss"}}],
                "next": [
                    {"result": "win", "flags": ["boss_spared"], "go": "rooftop"},
                    {"result": "win", "go": "warehouse"},
                    {"go": "captured"},
                ],
            },
            {"id": "rooftop", "scenario": alley, "next": [{"go": "free"}]},
            {"id": "warehouse", "scenario": alley, "next": [{"go": "free"}]},
        ],
        "endings": [
            {"id": "free", "result": "win", "text": "You walk out at dawn."},
            {"id": "captured", "result": "lose", "text": "You wake up in a cell."},
        ],
    }
    data.update(over)
    return data


def cfile(tmp_path, data: dict) -> Path:
    return write(tmp_path / "night_shift.json", data)


def lint(tmp_path, data: dict) -> tuple[list[str], list[str]]:
    return B.campaign_lint(data, cfile(tmp_path, data))


def start(tmp_path, data: dict, picks=(AIDA, WOLF)) -> C.CampaignState:
    record = C.load_campaign(cfile(tmp_path, data))
    return C.CampaignState.start(tmp_path / "run", record, [C.entry(p, tmp_path) for p in picks])


def statuses(state: C.CampaignState, **hp: int) -> dict:
    """The step's fighters at the outcome, each fresh unless given an HP (`aida_grassi=-40`)."""
    out = {}
    for fid in state.current["fighters"]:
        s = state.fresh(fid)
        if fid in hp:
            s = s | {"hp": hp[fid]}
        out[fid] = s
    return out


def play(state: C.CampaignState, outcome: dict, fates=None, **hp: int) -> str:
    """The next step played with the living party in party order, ending at `outcome`."""
    state.open_step(state.living())
    return state.record_step(outcome, statuses(state, **hp), fates or {})


# =========================================================================== files and the lint


def test_a_straight_line(tmp_path):
    alley = scenario(tmp_path)
    data = {
        "name": "Straight",
        "party": {"size": 1},
        "start": "one",
        "steps": [
            {"id": "one", "scenario": alley, "next": [{"go": "two"}]},
            {"id": "two", "scenario": alley, "next": [{"go": "done"}]},
        ],
        "endings": [{"id": "done", "result": "win", "text": "Over."}],
    }
    assert lint(tmp_path, data) == ([], [])
    state = start(tmp_path, data, picks=[AIDA])
    assert state.next == "one"
    assert play(state, LOSS) == "lose"
    assert state.next == "two"
    assert play(state, WIN) == "win"
    assert state.ending == "done" and state.next is None
    assert [h["step"] for h in state.history] == ["one", "two"]


def test_an_unknown_step(tmp_path):
    data = branching(tmp_path)
    data["steps"][0]["next"] = [{"go": "roof"}]
    with pytest.raises(SystemExit) as e:
        C.load_campaign(cfile(tmp_path, data))
    assert "steps: alley: next goes to unknown step 'roof'" in str(e.value)


def test_no_way_on_after_a_loss(tmp_path):
    data = branching(tmp_path)
    data["steps"][0]["next"] = [{"result": "win", "go": "warehouse"}]
    errors, _ = lint(tmp_path, data)
    assert "steps: alley: nothing to go to after a loss" in errors
    assert "steps: alley: nothing to go to after a win" not in errors


def test_a_flag_nobody_sets(tmp_path):
    data = branching(tmp_path)
    data["steps"][0]["sets"] = []
    errors, warnings = lint(tmp_path, data)
    assert errors == []
    assert "flag 'boss_spared' is tested but never set" in warnings


def test_a_preset_the_scenario_doesnt_have(tmp_path):
    data = branching(tmp_path)
    data["steps"][0]["scenario"] = scenario(tmp_path, "Plain Alley", boss=False)
    errors, _ = lint(tmp_path, data)
    assert "steps: alley: unknown preset 'boss'" in errors


def test_the_lints_other_checks(tmp_path):
    data = branching(tmp_path, start="nowhere")
    data["steps"][1]["id"] = "free"
    data["steps"][2]["scenario"] = scenario(tmp_path, "Mixed", other_side=True)
    data["party"] = {"size": 2, "roster": [AIDA]}
    data["steps"].append(
        {"id": "lost", "scenario": "no_such_scenario", "joins": [{"creature": "dragon"}], "next": [{"go": "free"}]}
    )
    errors, warnings = lint(tmp_path, data)
    assert "id 'free' is used twice (steps and endings share their ids)" in errors
    assert "start: unknown step 'nowhere'" in errors
    assert "party: the roster has 1, fewer than the party's 2" in errors
    assert any(e.startswith("steps: warehouse: mixed.json has a slot on side 'gang'") for e in errors)
    assert "steps: lost: no scenario 'no_such_scenario'" in errors
    assert "steps: lost: joins 1: unknown creature 'dragon'" in errors
    assert "steps: lost: no step goes here" in warnings


def test_the_schema_first(tmp_path):
    errors, _ = lint(tmp_path, {"name": "x", "party": {"size": 9}, "start": "a", "steps": []})
    assert "party.size must be a whole number from 1 to 6" in errors
    assert any(e.startswith("steps") for e in errors)


def test_the_catalog_and_find(tmp_path):
    folder = tmp_path / "campaigns"
    good = json.loads(json.dumps(branching(tmp_path)).replace('"boss_alley.json"', '"../boss_alley.json"'))
    write(folder / "good.json", good)
    write(folder / "bad.json", good | {"name": "Broken", "start": "nowhere"})
    rows = {Path(e["path"]).stem: e for e in C.campaign_catalog(folder)}
    assert rows["good"]["campaign"]["name"] == "Night Shift" and rows["good"]["error"] is None
    assert rows["bad"]["campaign"] is None and "start: unknown step 'nowhere'" in rows["bad"]["error"]
    assert C.find_campaign("night shift", folder) == str(folder / "good.json")


def test_the_fixture_campaign_loads():
    found = C.find_campaign("Fixture Night", R.CAMPAIGNS_PATH)
    record = C.load_campaign(found)
    assert record["steps"][0]["side"] == "players"
    assert B.campaign_lint(json.loads(Path(found).read_text(encoding="utf-8")), found)[0] == []


# =========================================================================== the party and what it carries


def test_picking_the_crew(tmp_path):
    state = start(tmp_path, branching(tmp_path), picks=[AIDA, WOLF])
    assert [state.name_of(f) for f in state.party] == ["Aida Grassi", "Wolf"]
    m = state.open_step(state.living())
    assert m["names"] == state.party
    assert [s["label"] for s in m["scenario"]["slots"]] == ["Slot 1", "Slot 2"]


def test_creatures_are_numbered(tmp_path):
    state = start(tmp_path, branching(tmp_path), picks=[WOLF, WOLF])
    assert [state.name_of(f) for f in state.party] == ["Wolf", "Wolf 2"]
    assert state.party == ["wolf", "wolf_2"]


def test_an_ally_joins(tmp_path):
    data = branching(tmp_path)
    data["steps"][0]["joins"] = [ZOIE]
    state = start(tmp_path, data)
    play(state, WIN)
    zoie = state.find("Zoie Ross")
    assert zoie in state.party and state.control[zoie] == "player"
    s = state.fresh(zoie)
    assert s["hp"] == s["max_hp"]
    assert state.living() == ["aida_grassi", "wolf", zoie]  # offered for the next step's slots
    m = state.open_step([zoie])
    assert m["names"] == [zoie] and zoie not in state.status  # joins the fight fresh


def test_a_join_on_a_flag(tmp_path):
    data = branching(tmp_path)
    data["steps"][0]["joins"] = [{"creature": "wolf", "when": {"flag": "boss_spared"}}]
    state = start(tmp_path, data)
    play(state, WIN, fates={"boss": "alive"})
    assert [state.name_of(f) for f in state.party] == ["Aida Grassi", "Wolf", "Wolf 2"]


def test_more_fighters_than_slots(tmp_path):
    data = branching(tmp_path)
    data["party"] = {"size": 3}
    state = start(tmp_path, data, picks=[AIDA, ZOIE, WOLF])
    zoie = state.find("Zoie Ross")
    state.open_step(["aida_grassi", "wolf"])
    state.record_step(WIN, statuses(state, aida_grassi=10), {})
    assert zoie not in state.status  # sat it out: as she was
    assert state.status["aida_grassi"]["hp"] == 10 + 15


def test_hurt_and_loaded(tmp_path):
    state = start(tmp_path, branching(tmp_path), picks=[AIDA])
    state.open_step(["aida_grassi"])
    knife = {"name": "kitchen knife", "tags": ["sharp", "light"]}
    bandage = {"name": "bandage", "tags": ["consumable"], "uses": 1}
    end = state.fresh("aida_grassi") | {
        "hp": 6,
        "max_hp": 28,
        "knockdowns": 1,
        "holding": knife,
        "pack": [bandage],
        "conditions": {"wounded": 1, "dazed": 1},
        "position": [3, 4],
    }
    state.record_step(WIN, {"aida_grassi": end}, {})
    s = state.status["aida_grassi"]
    assert s["hp"] == 20 and s["knockdowns"] == 0
    assert s["holding"] == knife and s["pack"] == [bandage]
    assert s["conditions"] == {} and "position" not in s and s["stamina"] == s["max_stamina"]


def test_gone_for_good(tmp_path):
    state = start(tmp_path, branching(tmp_path))
    play(state, WIN, wolf=-40)
    assert state.dead == ["wolf"]
    assert state.living() == ["aida_grassi"]
    with pytest.raises(ValueError, match="can't fill a slot"):
        state.open_step(["wolf"])


def test_nobody_left(tmp_path):
    state = start(tmp_path, branching(tmp_path))
    play(state, WIN, aida_grassi=-40, wolf=-40)
    assert state.ending == S.PARTY_LOST and state.over
    end = state.ending_record(state.ending)
    assert end == {"id": "party_lost", "result": "lose", "text": "No one is left to go on."}


def test_a_fled_fighter_carries_on(tmp_path):
    state = start(tmp_path, branching(tmp_path))
    play(state, WIN)
    assert state.living() == ["aida_grassi", "wolf"]


# =========================================================================== flags and branching


def test_sparing_the_boss(tmp_path):
    state = start(tmp_path, branching(tmp_path))
    play(state, WIN, fates={"boss": "alive"})
    assert state.flags == ["boss_spared"]
    assert state.next == "rooftop"


def test_the_boss_died(tmp_path):
    state = start(tmp_path, branching(tmp_path))
    play(state, WIN, fates={"boss": "dead"})
    assert "boss_spared" not in state.flags
    assert state.next == "warehouse"


def test_a_loss(tmp_path):
    state = start(tmp_path, branching(tmp_path))
    assert play(state, LOSS, fates={"boss": "alive"}) == "lose"
    assert state.ending == "captured"
    assert state.ending_record("captured")["text"] == "You wake up in a cell."
    assert state.history[-1]["text"] == "They dragged you off."


def test_flags_only_accumulate(tmp_path):
    data = branching(tmp_path)
    data["steps"][0]["next"] = [{"result": "win", "flags": ["boss_spared"], "go": "rooftop"}, {"go": "alley"}]
    data["steps"][0]["sets"].append({"flag": "tried", "when": "always"})
    state = start(tmp_path, data)
    play(state, LOSS, fates={"boss": "alive"})
    assert state.flags == ["boss_spared", "tried"] and state.next == "alley"
    play(state, LOSS, fates={"boss": "dead"})
    assert state.flags == ["boss_spared", "tried"]


def test_the_steps_result():
    assert C.step_result({"side": "players", "result": "win"}, "players") == "win"
    assert C.step_result({"side": "gang", "result": "win"}, "players") == "lose"
    assert C.step_result({"side": "gang", "result": "lose"}, "players") == "win"  # they lost their charge
    assert C.step_result({"side": "players", "result": "lose"}, "players") == "lose"


def test_preset_fates():
    sc = OB.ScenarioState(refs={"boss": "b1", "dog": "d1", "rat": "r1"}, fled=["r1"])
    fates = OB.preset_fates(sc, {"b1": {"hp": -20, "max_hp": 20}, "d1": {"hp": 0, "max_hp": 20}})
    assert fates == {"boss": "dead", "dog": "alive", "rat": "fled"}


def test_next_go_order():
    options = [{"result": "win", "flags": ["a"], "not_flags": ["b"], "go": "x"}, {"go": "y"}]
    assert C.next_go(options, "win", ["a"]) == "x"
    assert C.next_go(options, "win", ["a", "b"]) == "y"
    assert C.next_go(options, "lose", ["a"]) == "y"


# =========================================================================== the state


def test_a_state_round_trip(tmp_path):
    data = branching(tmp_path)
    data["steps"][0]["joins"] = [ZOIE]
    state = start(tmp_path, data)
    play(state, WIN, fates={"boss": "alive"}, wolf=-40)
    state.open_step(state.living())
    again = C.CampaignState.load(tmp_path / "run")
    assert again.to_json() == state.to_json()
    assert again.current["step"] == "rooftop" and again.step_folder() == tmp_path / "run" / "step2_rooftop"
    assert json.loads((tmp_path / "run" / "campaign.json").read_text(encoding="utf-8"))["version"] == 1


def test_a_state_that_isnt_one(tmp_path):
    write(tmp_path / "x" / "campaign.json", {"name": "?"})
    with pytest.raises(SystemExit, match="not a campaign's state"):
        C.CampaignState.load(tmp_path / "x")


def test_open_step_carries_the_status(tmp_path):
    state = start(tmp_path, branching(tmp_path))
    play(state, WIN, aida_grassi=4)
    m = state.open_step(state.living())
    assert m["session"].state.fighters["aida_grassi"]["hp"] == 4 + 15
    assert m["sides"] == {"aida_grassi": "players", "wolf": "players"}
    assert (tmp_path / "run" / "participants" / "wolf.json").is_file()
