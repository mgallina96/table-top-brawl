"""The shipped data (the real data/, paths.SHIPPED) is valid: the only test file that reads it, and it asserts
nothing about what the content says (tests-independent-of-data).

- the settings tree loads and the setting lint reports no error;
- for every shipped setting, every common action, object and creature, sheet, map, scenario and tileset of its merged
  library loads, and the lint reports no error for it (warnings are the author's call; balance.library_errors());
- the brawl-character skill's references/common_actions/ and common_objects/ mirror data/settings/base/common/;
- balance.scenario() makes every shipped action legal somewhere;
- smoke fights: a few seeded random legal fights between each setting's fighters on each of its maps, to the end or
  a round cap, with nothing asserted about the outcome (only the software's own invariants, invariants.fight());
- the manual's start-menu shots, drawn again through the presenters, equal the committed ones (`tui_fight`).

Every other test reads tests/fixtures/data/ (conftest sets FIGHTS_DATA).
"""

from __future__ import annotations

import json
import os
import random
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from invariants import RandomChooser, fresh, play, start

from fights.engine import balance as B
from fights.engine import campaign as C
from fights.engine import dice as D
from fights.engine import paths
from fights.engine import resolve as R
from fights.engine import settings as SET
from fights.engine import tilesets as T
from fights.engine import world as W

SKILL_REFS = paths.SKILL / "references"
FIXTURES = Path(__file__).resolve().parent / "fixtures" / "data"  # the tests' own flat data root
BASE = paths.SHIPPED / "settings" / "base"  # the setting the skill mirrors
SMOKE_SEEDS = 3
SMOKE_ROUNDS = 40
KIND_PATH = {  # a kind (settings.KINDS) -> the module constant activate() sets for it
    "fighters": (R, "FIGHTERS_PATH"),
    "maps": (R, "MAPS_PATH"),
    "scenarios": (R, "SCENARIOS_PATH"),
    "tournaments": (R, "TOURNAMENTS_PATH"),
    "campaigns": (R, "CAMPAIGNS_PATH"),
    "worlds": (R, "WORLDS_PATH"),
    "tiles": (T, "TILES_PATH"),
    "actions": (R, "COMMON_PATH"),
}


def shipped_settings() -> list[str]:
    """The shipped settings' ids (read at collection: the parametrized tests run once per setting)."""
    return list(SET.read_settings(paths.SHIPPED))


def use_setting(monkeypatch, root: Path, setting: str | None = None) -> SET.Setting:
    """Make `setting` of the data root `root` active (default: its default), every cache dropped."""
    monkeypatch.setattr(paths, "SHIPPED", root)
    monkeypatch.setattr(paths, "DATA", root)
    monkeypatch.delenv(SET.ENV, raising=False)
    chosen = SET.choose(setting, root)
    SET.activate(chosen, SET.read_settings(root))
    B.forget_feature_tags()
    return chosen


@pytest.fixture(autouse=True)
def shipped(monkeypatch):
    """The real data/, in its default setting, for every test here."""
    use_setting(monkeypatch, paths.SHIPPED)
    yield paths.SHIPPED
    B.forget_feature_tags()


def files(kind: str) -> list[Path]:
    """The active setting's files of `kind` (its merged view: subfolders too, hidden ones skipped)."""
    module, attr = KIND_PATH[kind]
    try:
        return R.data_files(getattr(module, attr))
    except SystemExit:
        return []


def read(path: Path) -> object:
    return json.loads(path.read_text(encoding="utf-8"))


def data_errors() -> list[str]:
    """Every error the loaders and the lint find in the active setting's library, each naming its file."""
    return B.library_errors()


def tree(root: Path) -> dict:
    return {f.relative_to(root).as_posix(): json.loads(f.read_text(encoding="utf-8")) for f in R.data_files(root)}


def shipped_actions() -> list[tuple[str, dict]]:
    out = [("common", a) for a in R.common_actions()]
    out += [(t["id"], a) for t in R.common_creatures() for a in t.get("actions", [])]
    for f in files("fighters"):
        out += [(f.stem, a) for a in read(f).get("actions", [])]
    return out


def smoke_fight(map_path: Path, seed: int) -> None:
    """A seeded random legal fight between 2 to 4 of the setting's fighters on `map_path`, at most SMOKE_ROUNDS."""
    sheets = files("fighters")
    if len(sheets) < 2:  # a setting without fighters of its own (base): nothing to fight
        return
    rng = random.Random(f"{map_path.stem}-{seed}")
    chars = [fresh(str(p)) for p in rng.sample(sheets, min(len(sheets), rng.randint(2, 4)))]
    names = [c["name"] for c in chars]
    assert len(set(names)) == len(names), names
    fight_rng = random.Random(seed)
    env = {"wall", "blinding", "open"} if seed % 2 else set()
    play(
        start(chars, R.load_map(str(map_path))),
        [R.fid(c) for c in chars],
        D.Dice(fight_rng),
        RandomChooser(fight_rng),
        env=env,
        max_turns=SMOKE_ROUNDS * len(chars),
    )


def kind_files(setting: str, kind: str) -> list[Path]:
    """A shipped setting's files of `kind`, its merged view (read at collection, before any setting is active)."""
    known = SET.read_settings(paths.SHIPPED)
    view = SET.layers(known[setting], kind, known)
    return R.data_files(view) if any(f.exists() for f in view.folders) else []


def smoke_cases() -> list[tuple[str, Path]]:
    """(setting, map) for every shipped setting with fighters and every map of its merged library."""
    return [(s, f) for s in shipped_settings() if len(kind_files(s, "fighters")) > 1 for f in kind_files(s, "maps")]


# --------------------------------------------------------------------------- the real data


def test_the_settings_lint_has_no_error():
    errors, _ = SET.problems(paths.SHIPPED)
    assert not errors, "\n".join(errors)


def test_the_shipped_lighting_file():
    """Scenario "The shipped file": base's lighting.json is valid and equals the built-in defaults."""
    value, found = SET.read_lighting(paths.SHIPPED / "settings" / "base")
    assert not found, found
    assert value == SET.DEFAULT_LIGHTING


@pytest.mark.parametrize("setting", shipped_settings())
def test_every_shipped_file_loads_and_lints_without_errors(setting, monkeypatch):
    """Per shipped setting: errors fail, naming the file and the message; warnings pass."""
    use_setting(monkeypatch, paths.SHIPPED, setting)
    errors = data_errors()
    assert not errors, "\n".join(errors)


@pytest.mark.parametrize("setting", shipped_settings())
def test_shipped_icons_load(setting, monkeypatch):
    """Scenario "Shipped icons load": every icon of every setting loads, and each shipped template's icon is found;
    the base setting's four big creatures name theirs."""
    from fights.engine import icons as I

    use_setting(monkeypatch, paths.SHIPPED, setting)
    for name in I.names():
        assert I.load(name), name
    for t in R.common_creatures():
        if t.get("icon"):
            assert I.find(t["icon"]) is not None, (t["id"], t["icon"])
    named = {t["id"]: t.get("icon") for t in R.common_creatures()}
    for creature in ("dragon", "drake", "cyclops", "siege_mech", "war_colossus"):
        if creature in named:
            assert named[creature] == creature


def test_the_dragons_wings_in_dots(monkeypatch):
    """Scenario "The dragon's wings in dots": the base dragon has four shapes in dots (its two wings' body, shade
    and line), the cyclops's club, the siege mech's missile pod and the war colossus's missile rack one each; the drake
    none."""
    from fights.engine import icons as I

    use_setting(monkeypatch, paths.SHIPPED, "base")
    dotted = {name: [i for i, shape in enumerate(I.load(name)) if shape[3]] for name in I.names()}
    assert dotted["dragon"] == [0, 1, 4, 5]
    assert len(dotted["cyclops"]) == 1 and len(dotted["siege_mech"]) == 1 and len(dotted["war_colossus"]) == 1
    assert dotted["drake"] == []
    assert {n: I.baseline(n) for n in dotted} == {
        "dragon": 90,
        "siege_mech": 90,
        "drake": 85,
        "cyclops": 93,
        "war_colossus": 94,
    }


@pytest.mark.parametrize("path", kind_files(SET.default_id(paths.SHIPPED) or "", "campaigns"), ids=lambda p: p.stem)
def test_every_shipped_campaign_loads(path):
    """A shipped campaign loads as the fight screen loads it (its steps' scenarios and sheets the setting's)."""
    record = C.load_campaign(path, R.SCENARIOS_PATH)
    assert record["steps"] and all(st["scenario_name"] for st in record["steps"])


@pytest.mark.parametrize("path", kind_files(SET.default_id(paths.SHIPPED) or "", "worlds"), ids=lambda p: p.stem)
def test_every_shipped_world_loads(path):
    """A shipped world loads as the fight screen loads it (its maps and places' scenarios the setting's)."""
    world = W.load_world(path)
    assert world["maps"] and all(p["scenario_name"] for p in world["places"].values())


@pytest.mark.parametrize("folder", ["actions", "objects"])
def test_skill_copy_in_sync(folder):
    """The skill's references/common_<folder> mirror base's common/<folder> file for file, so the builder sees the
    same pool."""
    assert tree(SKILL_REFS / f"common_{folder}") == tree(BASE / "common" / folder)


def test_every_shipped_action_is_legal_somewhere():
    """balance.scenario() sets up a scene where each shipped action (common, creature, sheet) can be used."""
    blocked = [
        f"{src}.{a['id']}: {rep}" for src, a in shipped_actions() if (rep := B.analyze(a, n=5)["blocked"]) is not None
    ]
    assert not blocked, blocked


@pytest.mark.parametrize("seed", range(SMOKE_SEEDS))
@pytest.mark.parametrize(("setting", "map_path"), smoke_cases(), ids=lambda v: v if isinstance(v, str) else v.stem)
def test_smoke_fights_on_every_shipped_map(setting, map_path, seed, monkeypatch):
    """Random legal fights between a setting's fighters run without an exception; who wins is not looked at."""
    use_setting(monkeypatch, paths.SHIPPED, setting)
    smoke_fight(map_path, seed)


def test_without_the_variable_the_defaults_are_the_default_settings():
    """test-suite, "Without the variable": with FIGHTS_DATA unset every default location is in the default
    setting's chain under data/settings/, and the logs in data/logs/ (paths only, in a fresh interpreter)."""
    env = {k: v for k, v in os.environ.items() if k not in ("FIGHTS_DATA", SET.ENV)}
    code = (
        "import json; from fights.engine import paths, settings as S, resolve as R;"
        "s = S.choose(); S.activate(s);"
        "print(json.dumps({'setting': s.id, 'logs': str(paths.LOGS), 'chain': [str(f) for f in S.chain_folders()],"
        "'kinds': {a: [str(f) for f in getattr(R, a).folders] for _, a, _ in S.TARGETS if hasattr(R, a)}}))"
    )
    out = json.loads(
        subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, check=True).stdout
    )
    default = SET.default_id(paths.SHIPPED)
    assert out["setting"] == default and Path(out["logs"]) == paths.SHIPPED / "logs"
    chain = [Path(f) for f in out["chain"]]
    assert chain[0] == paths.SHIPPED / "settings" / default
    for kind, folders in out["kinds"].items():
        assert all(any(Path(f).is_relative_to(c) for c in chain) for f in folders), kind


def test_playing_as_before():
    """settings, "Playing as before": the default setting is modern-city, and every shipped scenario loads in it
    (its map, fighters and common actions found through the layers)."""
    assert SET.active().id == "modern-city"
    scenarios = files("scenarios")
    assert scenarios
    for f in scenarios:
        sc = R.load_scenario(f)
        assert sc["map_path"] is None or Path(sc["map_path"]).is_file()


# --------------------------------------------------------------------------- the checks themselves


def copy_of_shipped(tmp_path: Path) -> Path:
    """A data folder known to be valid, to break or edit: a copy of the fixtures (the real data/ may be mid-edit,
    and these tests check the checks, not the content)."""
    root = tmp_path / "data"
    shutil.copytree(FIXTURES, root, ignore=shutil.ignore_patterns("logs"))
    return root


def test_a_broken_sheet_is_reported_with_its_file(tmp_path, monkeypatch):
    """A sheet with a stat of 25: the check fails, naming the file and the error."""
    root = copy_of_shipped(tmp_path)
    use_setting(monkeypatch, root)
    sheet = files("fighters")[0]
    data = read(sheet)
    data["stats"]["STR"] = 25
    sheet.write_text(json.dumps(data, indent=2), encoding="utf-8")
    errors = data_errors()
    assert errors and all(e.startswith(f"{sheet.name}: ") for e in errors), errors
    assert any("STR" in e or "25" in e for e in errors), errors


def test_a_lint_warning_passes(tmp_path, monkeypatch):
    """A shipped action whose description is 164 characters long: a warning at most, so the check passes."""
    root = copy_of_shipped(tmp_path)
    use_setting(monkeypatch, root)
    f = sorted(files("actions"))[0]
    data = read(f)
    data["actions"][0]["description"] = "x" * 164
    f.write_text(json.dumps(data, indent=2), encoding="utf-8")
    assert data_errors() == []


def test_content_edits_keep_the_checks_green(tmp_path, monkeypatch):
    """A scenario added, one renamed, a fighter's holding set to null, a new map: still valid data, so the checks
    pass, and the smoke fights run on the new map too."""
    root = copy_of_shipped(tmp_path)
    use_setting(monkeypatch, root)
    scenarios = files("scenarios")
    copy = read(scenarios[0])
    copy["name"] = f"{copy['name']} again"
    (root / "scenarios" / f"{scenarios[0].stem}_copy.json").write_text(json.dumps(copy), encoding="utf-8")
    scenarios[-1].rename(scenarios[-1].with_name(f"{scenarios[-1].stem}_renamed.json"))
    sheet = files("fighters")[0]
    data = read(sheet)
    data["starting_status"]["holding"] = None
    sheet.write_text(json.dumps(data, indent=2), encoding="utf-8")
    new_map = root / "maps" / "tiny_yard.json"
    new_map.write_text(
        json.dumps(
            {
                "name": "Tiny yard",
                "rows": ["#" * 12] + ["#" + "." * 10 + "#"] * 6 + ["#####DD#####"],
                "legend": {
                    "#": {"name": "the fence", "tags": ["wall"], "blocks": True},
                    "D": {"name": "the gate", "tags": ["exit"]},
                },
            }
        ),
        encoding="utf-8",
    )
    assert data_errors() == []
    refs = tmp_path / "references"  # the skill's mirror of this copy (the real one mirrors the real base)
    shutil.copytree(root / "common" / "actions", refs / "common_actions")
    monkeypatch.setattr(sys.modules[__name__], "SKILL_REFS", refs)
    monkeypatch.setattr(sys.modules[__name__], "BASE", root)
    assert test_skill_copy_in_sync("actions") is None
    smoke_fight(new_map, 0)


def test_a_broken_setting(tmp_path, monkeypatch):
    """test-suite, "A broken setting": a setting extending "bsae": the settings check fails, naming it."""
    root = tmp_path / "data"
    shutil.copytree(Path(__file__).resolve().parent / "fixtures" / "settings", root)
    path = root / "settings" / "child" / "setting.json"
    path.write_text(json.dumps({"name": "Child", "extends": "bsae"}), encoding="utf-8")
    errors, _ = SET.problems(root)
    assert any("'bsae'" in e for e in errors), errors


def test_the_shipped_data_is_in_the_step_format():
    """`fights-migrate-actions` has been run on the data, the skill's mirror and the test fixtures: a second run
    leaves every file as it is (no old action field is left anywhere)."""
    from fights.engine.steps import migrate as M  # noqa: PLC0415

    roots = [
        *(
            f
            for s in (paths.SHIPPED / "settings").iterdir()
            for f in (s / "common" / "actions", s / "common" / "creatures", s / "fighters")
        ),
        SKILL_REFS / "common_actions",
        Path(__file__).resolve().parent / "fixtures" / "data" / "common",
        Path(__file__).resolve().parent / "fixtures" / "data" / "fighters",
    ]
    old = [str(f) for root in roots if root.exists() for f in M.json_files(root) if M.rewrite(f, dry_run=True)]
    assert not old, old


SKILL_SCRIPTS = SKILL_REFS.parent / "scripts"


def test_the_skills_copy_of_the_migration_is_the_engines():
    """The builder carries steps/migrate.py as scripts/migrate_actions.py (it is stdlib-only and the skill runs without
    the project), so a draft written the old way still builds: the two stay equal."""
    mine = (SKILL_SCRIPTS / "migrate_actions.py").read_bytes().replace(b"\r\n", b"\n")
    engines = (
        Path(paths.ROOT / "src" / "fights" / "engine" / "steps" / "migrate.py").read_bytes().replace(b"\r\n", b"\n")
    )
    assert mine == engines


def test_the_builder_builds_an_old_style_draft_and_a_new_one_to_the_same_sheet():
    import importlib.util  # noqa: PLC0415

    spec = importlib.util.spec_from_file_location("build_character_t", SKILL_SCRIPTS / "build_character.py")
    b = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(b)
    old = {"id": "rugby_tackle", "name": "rugby tackle", "description": "low and through the hips",
           "category": "grapple", "target": "opponent", "range": ["apart", "striking"], "cost": 4,
           "attack": "STR", "defense": "STR|AGI", "damage": "1d6", "damage_stat": "STR",
           "requires": {"target_not": ["prone"]}, "on_hit": ["prone"], "set_range": "clinch",
           "on_miss_self": ["off_balance"]}  # fmt: skip
    new = {"id": "rugby_tackle", "name": "rugby tackle", "description": "low and through the hips",
           "category": "grapple", "target": "opponent", "range": ["apart", "striking"], "cost": 4,
           "roll": {"attack": "STR", "defense": "STR|AGI"}, "requires": {"target_not": ["prone"]},
           "before": [{"step": "close_in"}],
           "on_hit": [{"step": "damage", "dice": "1d6", "stat": "STR"}, {"step": "clinch"},
                      {"step": "condition", "cond": "prone"}],
           "on_miss": [{"step": "condition", "on": "self", "cond": "off_balance"}]}  # fmt: skip
    draft = {"name": "Marta Ferri", "tier": "fit", "style": "grappler",
             "reasons": dict.fromkeys(("STR", "AGI", "END", "TEC", "WIT", "NRV"), "why"),
             "stats": {"STR": 8, "AGI": 5, "END": 7, "TEC": 4, "WIT": 5, "NRV": 4}}  # fmt: skip
    sheets = []
    for action in (old, new):
        char, errors, _ = b.build({**draft, "actions": [action]})
        assert not errors, errors
        sheets.append(char)
    assert sheets[0] == sheets[1] and sheets[0]["schema_version"] == 2
    _, errors, _ = b.build({**draft, "actions": [{**new, "on_hit": [{"step": "zap"}]}]})
    assert any("unknown step 'zap'" in e for e in errors)


def test_the_fire_water_and_poison_content_is_shipped():
    """The elemental-conditions content: three common actions, four objects, the fire tile in the drawn tilesets, the
    creatures that burn and poison, the maps that light and soak people."""
    actions = {a["id"] for a in R.common_actions()}
    assert {"put_out", "smother", "throw_firebomb"} <= actions
    objects = {o["name"]: o for o in R.common_objects()}
    assert objects["torch"]["inflicts"] == [{"cond": "burning", "min_margin": 2}]
    assert objects["molotov"]["inflicts"] == ["burning"] and "molotov" in objects["molotov"]["tags"]
    assert objects["water bucket"]["inflicts"] == ["wet"] and objects["water bucket"]["requires"] == {"STR": 3}
    assert objects["poisoned dagger"]["inflicts"] == [{"cond": "poisoned", "min_margin": 2}]
    assert all(R.check_object(o, template=True) is None for o in objects.values())


def test_the_common_pieces():
    """The worn-equipment change's eight common pieces, each tagged equipment with its slot, all passing the lint;
    the two common actions that put them on and take them off."""
    objects = {o["name"]: o for o in R.common_objects()}
    slots = {
        "leather jacket": "body", "kevlar vest": "body", "motorcycle helmet": "head", "gas mask": "head",
        "work gloves": "hands", "brass knuckles": "hands", "steel-toe boots": "feet", "lucky charm": "accessory",
    }  # fmt: skip
    for name, slot in slots.items():
        o = objects[name]
        assert "equipment" in o["tags"] and o["wear"]["slot"] == slot, name
        assert B.lint_object(o, [n for n in objects if n != name])[0] == [], name
    assert objects["kevlar vest"]["wear"] == {"slot": "body", "stats": {"AGI": -1}, "resistant": ["piercing"]}
    for name in ("leather jacket", "motorcycle helmet"):
        assert objects[name]["wear"]["mods"] == {"defense": {"strike": 1}}, name
    assert set(objects["steel-toe boots"]["wear"]) == {"slot", "resist"}
    assert objects["molotov"]["damage_type"] == "fire"
    assert {objects[n]["damage_type"] for n in ("shuriken", "kunai")} == {"piercing"}
    assert objects["gas mask"]["wear"]["immune"] == ["poisoned", "blinded"]
    assert {"wear", "take_off"} <= {a["id"] for a in R.common_actions()}


def test_every_common_object_has_a_value():
    """The trade change: every base common object has a value, except money (the measure) and the containers."""
    data = json.loads((BASE / "common" / "objects" / "objects.json").read_text(encoding="utf-8"))
    for o in data["objects"]:
        if "money" in o["tags"] or "container" in o["tags"]:
            assert "value" not in o, o["name"]
        else:
            assert isinstance(o.get("value"), int) and o["value"] >= 0, o["name"]


def cond_names(steps: list) -> list[str]:
    return [s["cond"] for s in steps if s["step"] == "condition"]


def test_the_creatures_that_burn_and_poison():
    by_id = {t["id"]: {a["id"]: a for a in t.get("actions", [])} for t in R.common_creatures()}
    claw = by_id["devil"]["hellfire_claw"]["on_hit"]
    assert "burning" in cond_names(claw) and "bleeding" not in cond_names(claw)
    assert [s["min_margin"] for s in claw if s["step"] == "condition"] == [2]
    bite = by_id["plague_rat"]["dirty_bite"]["on_hit"]
    assert cond_names(bite) == ["bleeding", "poisoned"]
    needle = by_id["kunoichi"]["poison_needle"]["on_hit"]
    assert cond_names(needle) == ["slowed", "poisoned"]
    assert [s["min_margin"] for s in needle if s["step"] == "condition" and s["cond"] == "poisoned"] == [2]


def test_the_dragon():
    dragon = R.creature_template("dragon")
    assert (dragon["size"], dragon["creature_type"], dragon["willing_to_yield"]) == ("huge", "beast", False)
    acts = {a["id"]: a for a in dragon["actions"]}
    assert acts["dragon_stomp"]["requires"]["self_size"] == {"min": "huge"}
    assert acts["dragonfire"]["area"] == {"shape": "cone", "size": 5}
    assert acts["dragonfire"]["requires"]["self_not"] == ["winded"]
    assert acts["tail_sweep"]["area"]["shape"] == "around"


TUNNEL_TOP = 17  # the Dragon's Lair rows from here down: the cave's narrow end and the 2-wide tunnel


def test_attack_on_the_dragon_counts(monkeypatch):
    """Two entries in the file, the same fight loaded: six women in the entrance, six more every 8 rounds from 11."""
    use_setting(monkeypatch, paths.SHIPPED, "modern-city")
    path = paths.SHIPPED / "settings/modern-city/scenarios/42f1e404-807a-493f-a3a6-e0ebc2f746c5.json"
    raw = json.loads(path.read_text(encoding="utf-8"))
    assert sum(1 for f in raw["fighters"] if f.get("creature") == "woman") == 1
    assert len(raw["waves"][0]["fighters"]) == 1
    sc = R.load_scenario(path)
    women = [f for f in sc["fighters"] if f.get("creature") == "woman"]
    assert len(women) == 6 and all(f["zone"] == [9, 19, 10, 21] and f["side"] == "raiders" for f in women)
    w = sc["waves"][0]
    assert (w["when"], w["times"], w["every"]) == ({"round": 11}, 6, 8)
    assert len(w["fighters"]) == 6 and all(f["zone"] == [9, 19, 10, 22] for f in w["fighters"])


def test_the_dragon_fits_its_lair_but_not_the_tunnel():
    lair = next(f for f in files("maps") if json.loads(f.read_text(encoding="utf-8"))["name"] == "Dragon's Lair")
    grid = R.load_map(lair)
    dragon = start([R.creature_sheet(R.creature_template("dragon"), "Dragon 1")], grid).view().fighters[0]
    assert R.place_problem(dragon, (28, 3), [], grid) is None  # on the hoard
    below_the_cave = [x for x in grid["cells"] if x[1] >= TUNNEL_TOP]
    assert all(R.place_problem(dragon, x, [], grid) for x in below_the_cave)
    assert grid["dark"]


CIVILIAN_TOP_STAT = 5  # an ordinary person: no stat above this


@pytest.mark.parametrize("cid", ["man", "woman"])
def test_ordinary_people_are_civilians_not_fighters(cid):
    t = R.creature_template(cid)
    assert t["creature_type"] == "humanoid"
    assert "civilian" in t["tags"]
    assert t.get("willing_to_yield", True)
    assert max(t["stats"].values()) <= CIVILIAN_TOP_STAT
    assert len(t["actions"]) == 1
    assert t["attitude"] == "passive"  # a bystander: never attacks (ai-attitudes)
    assert R.creature_sheet(t, f"{t['name']} 1")["attitude"] == "passive"  # every one spawned is passive


def test_the_siege_mech():
    mech = R.creature_template("siege_mech")
    assert (mech["size"], mech["creature_type"], mech["willing_to_yield"]) == ("huge", "construct", False)
    acts = {a["id"]: a for a in mech["actions"]}
    assert acts["mech_stomp"]["requires"]["self_size"] == {"min": "huge"}
    assert acts["chaingun"]["area"] == {"shape": "line", "size": 8}
    assert acts["rocket_salvo"]["area"]["shape"] == "burst"
    assert acts["rocket_salvo"]["requires"]["self_not"] == ["winded"]
    assert acts["steam_vent"]["area"]["shape"] == "around"


def test_the_war_colossus():
    """The war colossus: a huge construct no shrapnel knocks down, built to take on an army (multi-hit guns)."""
    colossus = R.creature_template("war_colossus")
    assert (colossus["size"], colossus["creature_type"], colossus["willing_to_yield"]) == ("huge", "construct", False)
    assert {"prone", "burning", "off_balance"} <= set(colossus["immune"])
    assert colossus["hp"] > R.creature_template("siege_mech")["hp"]
    acts = {a["id"]: a for a in colossus["actions"]}
    assert (acts["twin_autocannons"]["hits"], acts["twin_autocannons"]["spread"]) == (6, True)
    assert (acts["missile_storm"]["hits"], acts["missile_storm"]["area"]["shape"]) == (2, "burst")
    for a in colossus["actions"]:
        assert B.engine_errors(a) == [], a["id"]


def test_the_battlefield_has_no_dry_crossing():
    """The Battlefield's river has no bridge or ford: every cell of its middle columns is the river."""
    m = shipped_map("Battlefield")
    assert all(m["legend"][row[c]]["name"] == "the river" for row in m["rows"] for c in range(22, 26))


def test_the_battlefield_scenario():
    """The colossus alone on the east; the west's platoons, and a platoon every five rounds from round six."""
    sc = next(
        d for f in files("scenarios") if (d := json.loads(f.read_text(encoding="utf-8")))["name"] == "Battlefield"
    )
    east = [f for f in sc["fighters"] if f["side"] == "east"]
    assert [(f["creature"], f.get("count", 1)) for f in east] == [("war_colossus", 1)]
    (wave,) = sc["waves"]
    assert (wave["when"], wave["every"], {f["side"] for f in wave["fighters"]}) == ({"round": 6}, 5, {"west"})


SERVICE_CORRIDOR_TOP = 19  # the Foundry Floor rows from here down: the 2-wide service corridor


def test_the_mech_fits_its_bay_but_not_the_service_corridor():
    foundry = next(f for f in files("maps") if json.loads(f.read_text(encoding="utf-8"))["name"] == "Foundry Floor")
    grid = R.load_map(foundry)
    mech = start([R.creature_sheet(R.creature_template("siege_mech"), "Siege mech 1")], grid).view().fighters[0]
    assert R.place_problem(mech, (27, 3), [], grid) is None  # in the assembly bay
    corridor = [x for x in grid["cells"] if x[1] >= SERVICE_CORRIDOR_TOP]
    assert all(R.place_problem(mech, x, [], grid) for x in corridor)


@pytest.mark.parametrize("tileset", ["dark", "light"])
def test_every_shipped_map_is_drawn_by_the_dark_and_light_tilesets(tileset):
    ts = next(t for f in files("tiles") if (t := json.loads(f.read_text(encoding="utf-8"))).get("name") == tileset)
    assert "fire" in ts["tiles"] and len(ts["tiles"]["fire"]["glyph"]) == 2
    for f in files("maps"):
        for entry in json.loads(f.read_text(encoding="utf-8"))["legend"].values():
            assert entry.get("tile") is None or entry["tile"] in ts["tiles"], (f.stem, entry["tile"])


@pytest.mark.parametrize("tileset", ["dark", "light"])
def test_the_shipped_liquids(tileset):
    """Scenario "The shipped liquids": `water` is liquid water, `lava` liquid lava, and the lair's fissure and the
    foundry's slag channel draw as lava (burning oil stays `fire`)."""
    ts = next(t for f in files("tiles") if (t := json.loads(f.read_text(encoding="utf-8"))).get("name") == tileset)
    assert ts["tiles"]["water"]["liquid"] == "water"
    assert ts["tiles"]["lava"]["liquid"] == "lava"
    assert "liquid" not in ts["tiles"]["fire"]
    molten = {"Dragon's Lair": "a lava fissure", "Foundry Floor": "a slag channel"}
    for name, entry in molten.items():
        legend = shipped_map(name)["legend"]
        assert next(e for e in legend.values() if e["name"] == entry)["tile"] == "lava"


@pytest.mark.parametrize("tileset", ["dark", "light"])
def test_the_shipped_wet_tiles(tileset):
    """Scenario "The shipped wet tiles": `puddle` is wet water, `oil_spill` wet oil, the Grocery Store's cooking oil
    draws as `oil_spill`, and every shipped legend entry whose tile is wet names an `under` the tileset has (a dry
    one); the grocery store's meltwater lies on two floors, so it is two entries (wet-surfaces)."""
    ts = next(t for f in files("tiles") if (t := json.loads(f.read_text(encoding="utf-8"))).get("name") == tileset)
    assert ts["tiles"]["puddle"]["wet"] == "water"
    assert ts["tiles"]["oil_spill"]["wet"] == "oil"
    legend = shipped_map("Grocery Store")["legend"]
    assert next(e for e in legend.values() if e["name"] == "a spill of cooking oil")["tile"] == "oil_spill"
    melt = sorted(e["under"] for e in legend.values() if e["name"] == "a puddle of meltwater")
    assert melt == ["court_floor", "floor"]
    wet = 0
    for f in files("maps"):
        for g, entry in json.loads(f.read_text(encoding="utf-8"))["legend"].items():
            if entry.get("tile") in ts["tiles"] and ts["tiles"][entry["tile"]].get("wet"):
                wet += 1
                under = ts["tiles"].get(entry.get("under") or "")
                assert under is not None and not under.get("wet") and not under.get("liquid"), (f.stem, g)
    assert wet >= 12  # noqa: PLR2004  the twelve maps' puddles and spills


def shipped_map(name: str) -> dict:
    for f in files("maps"):
        d = json.loads(f.read_text(encoding="utf-8"))
        if d["name"] == name:
            return d
    raise AssertionError(name)


def effects_of(d: dict, glyph: str) -> list[dict]:
    return d["legend"][glyph]["effects"]


GROCERY_STORE = "settings/modern-city/maps/8bee649b-61ad-46f4-98e3-576a92efa81d.json"
GROCERY_SCENARIO = "settings/modern-city/scenarios/2b3ad9c7-f637-4a55-858b-c80d79ed4775.json"


def test_the_aisle_is_open(monkeypatch):
    """ceiling-lights, "The aisle is open": the Grocery Store's (5, 4) is walkable floor under a ceiling lamp of
    `light: 6` (#f4f8ff), no legend entry is "a hanging light", the eight lamps hang from the ceiling, and the map and
    its scenario lint clean."""
    use_setting(monkeypatch, paths.SHIPPED, "modern-city")
    path = paths.SHIPPED / GROCERY_STORE
    m = read(path)
    assert all(e["name"] != "a hanging light" for e in m["legend"].values())
    grid = R.load_map(path)
    assert not grid["cells"][(5, 4)]["blocks"] and grid["cells"][(5, 4)]["name"] == "the tiled floor"
    lamps = {cell: (n, colour, kind) for cell, n, colour, kind in grid["ceiling_lights"]}
    assert lamps[(5, 4)] == (6, "#f4f8ff", "steady") and len(lamps) == 8  # noqa: PLR2004  the eight hanging lights
    assert any(e.get("light") for e in m["legend"].values())  # the end-cap lights stay legend lights
    assert B.lint_map(m) == ([], [])
    sc_path = paths.SHIPPED / GROCERY_SCENARIO
    assert sc_path.is_file()
    errors, _warnings = B.lint_scenario(read(sc_path), sc_path)
    assert errors == []


def test_fire_and_water_on_the_shipped_maps():
    warehouse = shipped_map("Warehouse")
    oil = warehouse["legend"]["O"]
    assert oil["name"] == "burning oil" and oil["tile"] == "fire"
    assert {e["when"] for e in oil["effects"]} == {"enter", "stay"} and all("check" not in e for e in oil["effects"])
    cells = {(x, y) for y, row in enumerate(warehouse["rows"]) for x, g in enumerate(row) if g == "O"}
    assert cells == {(32, 31), (33, 31), (32, 32), (33, 32), (19, 18), (20, 18), (19, 19)}
    for name, glyph in (("The Pit", "B"), ("The Bar", "F")):
        shoved = [e for e in effects_of(shipped_map(name), glyph) if e["when"] == "shoved"]
        assert any(e.get("damage") == "1d6" for e in shoved)
        assert any(e.get("conditions") == [{"cond": "burning", "turns": 3}] for e in shoved)
    for name, glyph in (
        ("Night Alley", "~"),
        ("Alley Court", "~"),
        ("Rec Center Court", "~"),
        ("The Spike Bridge", "~"),
        ("The Spike Bridge", "w"),
        ("Park Square", "w"),
        ("City Park", "w"),
    ):
        wet = [e for e in effects_of(shipped_map(name), glyph) if e.get("conditions") == [{"cond": "wet", "turns": 3}]]
        assert wet and all(e["when"] in ("enter", "shoved") and "check" not in e for e in wet), (name, glyph)
    for name in ("Park Square", "City Park"):
        assert {
            e["when"]
            for e in effects_of(shipped_map(name), "w")
            if e.get("conditions") == [{"cond": "wet", "turns": 3}]
        } == {"enter", "shoved"}


# ---------------------------------------------------------------------------- the start menu's pictures


START_SHOTS = ("start-menu", "start-resume")  # the manual's shots of the start menu, drawn through the presenters
FIGHT_SHOTS = (
    "scenario-picker",
    "slot-screen",
    "map-picker",
    "placement",
    "fight",
    "move-preview",
    "then-preview",
    "ai-suggestion",
    "big-map",
    "overview",
    "levels",
    "threat-overlay",
    "keys",
)  # the fight's (web-fight)


def normalised(svg: str) -> str:
    """An SVG export with Textual's generated ids (`terminal-<hash>`) made equal."""
    return re.sub(r"terminal-\d+", "terminal-X", svg.replace("\r\n", "\n"))


PICTURES = (*START_SHOTS, *FIGHT_SHOTS)
PICTURE_CHUNKS = 4  # one fresh interpreter each, so xdist workers share the shots
PICTURES_S = 300  # a chunk's subprocess: about a quarter of the shots, each a Textual app on the shipped data


@pytest.mark.tui_fight
# the recipes' subprocess runs for up to PICTURES_S under load (about 10 s a chunk unloaded)
@pytest.mark.timeout(PICTURES_S + 60)
@pytest.mark.parametrize("chunk", range(PICTURE_CHUNKS))
def test_the_same_pictures(tmp_path, chunk):
    """The ui-presenters spec: the start menu on presenters draws the manual's start-menu and start-resume shots as
    they are committed, once Textual's generated ids are normalised (the recipes run on the shipped data, in a fresh
    interpreter, as the manual's shots are made); and web-fight's: the fight's thirteen shots, its screens on
    presenters (FightApp, its dialogs, the scenario screens), as they are committed. The shots are split in
    PICTURE_CHUNKS runs (every PICTURE_CHUNKS-th from `chunk`)."""
    names = PICTURES[chunk::PICTURE_CHUNKS]
    env = {k: v for k, v in os.environ.items() if k != "FIGHTS_DATA"}
    args = [sys.executable, str(paths.ROOT / "docs" / "manual" / "screenshots.py"), "--out", str(tmp_path)]
    for name in names:
        args += ["--only", name]
    out = subprocess.run(args, capture_output=True, text=True, cwd=paths.ROOT, env=env, timeout=PICTURES_S)
    assert out.returncode == 0, out.stderr
    images = paths.ROOT / "docs" / "manual" / "images"
    for name in names:
        shot = (tmp_path / f"{name}.svg").read_text(encoding="utf-8")
        assert normalised(shot) == normalised((images / f"{name}.svg").read_text(encoding="utf-8")), name


def test_barrage_in_the_shipped_data():
    """multi-hit-actions: the Mortar's barrage, three shells it may spread, and it validates."""
    acts = {a["id"]: a for a in R.creature_template("mortar")["actions"]}
    barrage = acts["barrage"]
    assert (barrage["hits"], barrage["spread"], barrage["cost"], barrage["target"]) == (3, True, 4, "area")
    assert barrage["on_hit"] == acts["mortar_round"]["on_hit"]
    assert B.engine_errors(barrage) == []


def test_flurry_in_the_pool():
    """multi-hit-actions: a humanoid with no actions of their own may throw the common flurry at a foe next to them."""
    ann, ben = B.baseline(name="Ann"), B.baseline(name="Ben")
    state = R.place(R.place(start([ann, ben]), "ann", (3, 4)), "ben", (4, 4))
    flurry = next(a for a in R.all_actions(state.view().by_id["ann"]) if a["id"] == "flurry")
    assert (flurry["hits"], flurry["spread"]) == (2, True)
    assert R.why_not(state, R.Command(actor="ann", action="flurry", target="ben")) is None


ROOFTOP_RUN = "settings/modern-city/scenarios/36ccd55a-b195-4489-a46a-c8da676dc2ae.json"
ROOFTOP_CHASE = "settings/modern-city/scenarios/e55a8931-a84a-44e7-9ef3-7b0eed3cfa0b.json"


def test_the_courses_are_shipped_and_clean(monkeypatch):
    """obstacle-courses, "Shipped and clean": Rooftop Run and Rooftop Chase lint with no errors and no warnings."""
    use_setting(monkeypatch, paths.SHIPPED, "modern-city")
    for rel in (ROOFTOP_RUN, ROOFTOP_CHASE):
        path = paths.SHIPPED / rel
        assert B.lint_scenario(read(path), path) == ([], []), rel
    run, chase = (read(paths.SHIPPED / rel) for rel in (ROOFTOP_RUN, ROOFTOP_CHASE))
    assert [o["type"] for o in run["objectives"]] == ["finish"] and not run["fighters"]
    assert len(run["slots"]) == 4
    assert [o["type"] for o in chase["objectives"]] == ["finish", "last_side"]
    assert sum(f.get("side") == "guards" for f in chase["fighters"]) == 2


def test_somebody_makes_it(monkeypatch):
    """obstacle-courses, "Somebody makes it": Rooftop Run auto-played with one AI runner, 30 rounds, a fixed seed."""
    from fights.engine import playout as PO  # noqa: PLC0415

    use_setting(monkeypatch, paths.SHIPPED, "modern-city")
    sc = R.load_scenario(paths.SHIPPED / ROOFTOP_RUN)
    runner = next(f for f in files("fighters") if read(f)["name"] == "Zoie Ross")
    pl = PO.setup(sc, [R.load(str(runner))])
    out = PO.play(pl, D.Dice(7), max_rounds=30)
    assert out["outcome"] is not None and out["outcome"]["type"] == "finish", out
    assert out["outcome"]["result"] == "win", out["outcome"]


THE_GAUNTLET = "settings/modern-city/scenarios/ebb5e97e-6747-4827-aa6a-cde18af31950.json"


def gauntlet(monkeypatch) -> tuple[dict, dict]:
    """The Gauntlet's scenario (the file) and its map (loaded), modern-city active."""
    use_setting(monkeypatch, paths.SHIPPED, "modern-city")
    sc = read(paths.SHIPPED / THE_GAUNTLET)
    return sc, R.load_map(str(paths.SHIPPED / "settings/modern-city/maps" / sc["map"]))


def walked(grid: dict, start: tuple) -> set:
    """The cells of `start`'s level a walk reaches from it, stairs not taken (8 directions, no corner cut)."""
    seen, todo = {start}, [start]
    while todo:
        x, y = todo.pop()
        for dx, dy in R.DIRECTIONS.values():
            n = (x + dx, y + dy)
            corner = dx and dy and R.blocking(grid, (x + dx, y)) and R.blocking(grid, (x, y + dy))
            if n not in seen and n in grid["cells"] and not R.blocking(grid, n) and not corner:
                seen.add(n)
                todo.append(n)
    return seen


def pit_rooms(grid: dict) -> dict:
    """{the stair cell of a pit room: the cells of the room}, for every room a fall from the course lands in."""
    rooms: dict = {}
    for air in grid["open_cells"]:
        landing = R.fall_landing(air, None, (), grid)[3]
        if any(landing in cells for cells in rooms.values()):
            continue
        cells = walked(grid, landing)
        stairs = [c for c in cells if grid["cells"][c].get("up")]
        assert len(stairs) == 1, (R.fmt_cell(landing, grid), [R.fmt_cell(s, grid) for s in stairs])
        rooms[stairs[0]] = cells
    return rooms


def test_the_gauntlet_is_shipped_and_clean(monkeypatch):
    """obstacle-courses, "Shipped and clean": The Gauntlet's map and scenario lint with no errors and no warnings."""
    sc, _ = gauntlet(monkeypatch)
    path = paths.SHIPPED / THE_GAUNTLET
    assert B.lint_scenario(sc, path) == ([], [])
    m = read(paths.SHIPPED / "settings/modern-city/maps" / sc["map"])
    assert B.lint_map(m) == ([], [])
    assert [(o["type"], o["side"]) for o in sc["objectives"]] == [("finish", "players")] and not sc["fighters"]
    assert 1 <= len(sc["slots"]) <= 4  # noqa: PLR2004  one to four runners
    pushes = [e for e in m["legend"].values() for x in e.get("effects", []) if x.get("push")]
    assert any(e.get("hidden") for e in pushes) and any(not e.get("hidden") for e in pushes)


def test_every_fall_leads_back(monkeypatch):
    """obstacle-courses, "Every fall leads back": each pit room's landings walk to its one stair, and nowhere else."""
    _, g = gauntlet(monkeypatch)
    rooms = pit_rooms(g)
    assert len(rooms) == 4  # noqa: PLR2004  three sections and the finish stretch
    for stair, cells in rooms.items():
        field = R.path_steps(g, stair)
        assert all(c in field for c in cells)
        assert not any(cells & other for s, other in rooms.items() if s != stair)


def test_a_fall_loses_the_section_not_the_course(monkeypatch):
    """obstacle-courses: a fall among the pillars comes back up on the platform that ends them, before the finish."""
    sc, g = gauntlet(monkeypatch)
    landing = R.fall_landing(R.to_cell([36, 6, 1], g), None, (), g)[3]  # between the first two pillars
    stair = next(s for s, cells in pit_rooms(g).items() if landing in cells)
    top = next(c for c in g["links"][stair] if R.level_of(c, g) == 1)
    x, _, z = R.from_cell(top, g)
    assert z == 1 and 42 <= x <= 43  # noqa: PLR2004  the platform after the pillars
    assert x < sc["objectives"][0]["zone"][0]  # short of the finish
    assert R.to_cell([44, 7, 1], g) in g["open_cells"]  # the finish stretch's gap still ahead


def test_somebody_gets_through(monkeypatch):
    """obstacle-courses, "Somebody gets through": The Gauntlet auto-played with an AGI 8 runner, 40 rounds, a seed."""
    from fights.engine import playout as PO  # noqa: PLC0415

    use_setting(monkeypatch, paths.SHIPPED, "modern-city")
    sc = R.load_scenario(paths.SHIPPED / THE_GAUNTLET)
    runner = next(f for f in files("fighters") if read(f)["name"] == "Britney Rogers")
    assert read(runner)["stats"]["AGI"] >= 7  # noqa: PLR2004
    out = PO.play(PO.setup(sc, [R.load(str(runner))]), D.Dice(7), max_rounds=40)
    assert out["outcome"] is not None and out["outcome"]["type"] == "finish", out
