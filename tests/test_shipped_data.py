"""The shipped data (the real data/, paths.SHIPPED) is valid: the only test file that reads it, and it asserts
nothing about what the content says (tests-independent-of-data).

- every common action, object and creature, sheet, map, scenario and tileset loads, and the lint reports no error
  for it (warnings are the author's call);
- the brawl-character skill's references/common_actions/ and common_objects/ mirror data/common/;
- balance.scenario() makes every shipped action legal somewhere;
- smoke fights: a few seeded random legal fights between shipped fighters on each shipped map, to the end or a round
  cap, with nothing asserted about the outcome (only the software's own invariants, invariants.fight()).

Every other test reads tests/fixtures/data/ (conftest sets FIGHTS_DATA).
"""

from __future__ import annotations

import json
import random
import shutil
import sys
from pathlib import Path

import pytest
from invariants import RandomChooser, fresh, play, start

from fights.engine import balance as B
from fights.engine import campaign as C
from fights.engine import dice as D
from fights.engine import paths
from fights.engine import resolve as R
from fights.engine import tilesets as T

SKILL_REFS = paths.SKILL / "references"
SMOKE_SEEDS = 3
SMOKE_ROUNDS = 40


def use_data(monkeypatch, root: Path) -> None:
    """Point the engine's common folders and maps at the data folder `root`, with every cache dropped."""
    monkeypatch.setattr(paths, "SHIPPED", root)
    monkeypatch.setattr(R, "COMMON_PATH", root / "common" / "actions")
    monkeypatch.setattr(R, "COMMON_OBJECTS_PATH", root / "common" / "objects")
    monkeypatch.setattr(R, "COMMON_CREATURES_PATH", root / "common" / "creatures")
    monkeypatch.setattr(R, "MAPS_PATH", root / "maps")
    monkeypatch.setattr(R, "SCENARIOS_PATH", root / "scenarios")
    R.reload_library()
    B.forget_feature_tags()


@pytest.fixture(autouse=True)
def shipped(monkeypatch):
    """The real data/, for every test here."""
    use_data(monkeypatch, paths.SHIPPED)
    yield paths.SHIPPED
    B.forget_feature_tags()


def files(root: Path, sub: str) -> list[Path]:
    return R.data_files(root / sub) if (root / sub).is_dir() else []  # subfolders too, hidden ones skipped


def read(path: Path) -> object:
    return json.loads(path.read_text(encoding="utf-8"))


def entries(root: Path, key: str, ident) -> list[tuple[Path, dict]]:
    return R.load_entries(root / "common" / key, key, ident)


def action_errors(where: str, actions: list[dict], **scope) -> list[str]:
    out = []
    for a in actions:
        errors, _ = B.lint(a, [x for x in actions if x is not a], **scope)
        out += [f"{where}: action {a.get('id')}: {m}" for m in errors]
    return out


def common_errors(root: Path) -> list[str]:
    """The common actions, objects and creatures: they load, and lint without errors."""
    try:
        acts = entries(root, "actions", lambda a: a.get("id"))
        objs = entries(root, "objects", lambda o: o.get("name"))
        tpls = entries(root, "creatures", lambda t: t.get("id"))
    except SystemExit as e:
        return [f"common: {e}"]
    pool = [a for _, a in acts]
    out = []
    for f, a in acts:
        out += [f"{f.name}: action {a.get('id')}: {m}" for m in B.lint(a, [p for p in pool if p is not a])[0]]
    for f, o in objs:
        out += [f"{f.name}: object {o.get('name')}: {m}" for m in B.lint_object(o, [x for _, x in objs if x is not o])[0]]
    for f, t in tpls:
        others = [x.get("id") for _, x in tpls if x is not t]
        out += [f"{f.name}: creature {t.get('id')}: {m}" for m in B.lint_creature(t, others)[0]]
        out += action_errors(f"{f.name}: creature {t.get('id')}", t.get("actions", []), common=pool, scope="creature",
                             kind=R.creature_type(t))
    return out


def sheet_errors(root: Path, pool: list[dict]) -> list[str]:
    out = []
    for f in files(root, "fighters"):
        c = read(f)
        try:
            R.load(str(f))
        except SystemExit as e:
            out.append(f"{f.name}: {e}")
            continue
        out += [f"{f.name}: {m}" for m in B.lint_sheet(c)[0]]
        out += action_errors(f.name, c.get("actions", []), common=pool, scope="sheet", kind=R.creature_type(c))
    return out


def map_errors(root: Path, pool: list[dict]) -> list[str]:
    out = []
    for f in files(root, "maps"):
        out += [f"{f.name}: {m}" for m in B.lint_map(read(f), asked=pool)[0]]
        try:
            R.load_map(str(f))
        except SystemExit as e:
            out.append(f"{f.name}: {e}")
    return out


def scenario_errors(root: Path) -> list[str]:
    out = []
    for f in files(root, "scenarios"):
        errors, _ = B.lint_scenario(read(f), f, creatures=R.common_creatures(), objects=R.common_objects(),
                                    map_bases=(root / "maps", root, paths.ROOT), sheet_bases=(root, paths.ROOT))
        out += [f"{f.name}: {m}" for m in errors]
        if not errors:
            try:
                R.load_scenario(f)
            except SystemExit as e:
                out.append(f"{f.name}: {e}")
    return out


def tournament_errors(root: Path) -> list[str]:
    """Every shipped tournament lints clean, its rounds' scenarios read from `root` too (and eligible)."""
    out = []
    bases = dict(map_bases=(root / "maps", root, paths.ROOT), sheet_bases=(root, paths.ROOT))

    def problems(path, team_size=1):
        data = read(Path(path))
        errors, _ = B.lint_scenario(data, path, creatures=R.common_creatures(), objects=R.common_objects(), **bases)
        return B.scenario_tournament_problems(data, path, lint_errors=errors, sheet_bases=bases["sheet_bases"],
                                              team_size=team_size)

    for f in files(root, "tournaments"):
        errors = B.tournament_errors(read(f), f, creatures=R.common_creatures(), scenarios=root / "scenarios",
                                     problems=problems, sheet_bases=bases["sheet_bases"])
        out += [f"{f.name}: {m}" for m in errors]
    return out


def campaign_errors(root: Path) -> list[str]:
    """Every shipped campaign lints clean (warnings too), its steps' scenarios and sheets read from `root`."""
    out = []
    bases = dict(map_bases=(root / "maps", root, paths.ROOT), sheet_bases=(root, paths.ROOT))

    def scenario_for(path):
        data = read(Path(path))
        return data, B.lint_scenario(data, path, creatures=R.common_creatures(), objects=R.common_objects(), **bases)[0]

    for f in files(root, "campaigns"):
        errors, warnings = B.campaign_lint(read(f), f, creatures=R.common_creatures(), scenarios=root / "scenarios",
                                           scenario_for=scenario_for, sheet_bases=bases["sheet_bases"],
                                           sheet_root=root / "fighters")
        out += [f"{f.name}: {m}" for m in errors + warnings]
    return out


def tileset_errors(root: Path) -> list[str]:
    out = []
    sets = {f: read(f) for f in files(root, "tiles")}
    for f, data in sets.items():
        out += [f"{f.name}: {m}" for m in B.lint_tileset(data, [d for g, d in sets.items() if g != f])[0]]
        try:
            T.load_tileset(f)
        except SystemExit as e:
            out.append(f"{f.name}: {e}")
    return out


def data_errors(root: Path) -> list[str]:
    """Every error the loaders and the lint find in the data folder `root`, each naming its file."""
    out = common_errors(root)
    if out:
        return out
    pool = R.common_actions()
    out += sheet_errors(root, pool) + map_errors(root, pool) + scenario_errors(root) + tileset_errors(root)
    return out or tournament_errors(root) + campaign_errors(root)  # checked once the files they name are clean


def tree(root: Path) -> dict:
    return {f.relative_to(root).as_posix(): json.loads(f.read_text(encoding="utf-8")) for f in R.data_files(root)}


def shipped_actions(root: Path) -> list[tuple[str, dict]]:
    out = [("common", a) for a in R.common_actions()]
    out += [(t["id"], a) for t in R.common_creatures() for a in t.get("actions", [])]
    for f in files(root, "fighters"):
        out += [(f.stem, a) for a in read(f).get("actions", [])]
    return out


def smoke_fight(root: Path, map_path: Path, seed: int) -> None:
    """A seeded random legal fight between 2 to 4 shipped fighters on `map_path`, for at most SMOKE_ROUNDS rounds."""
    sheets = files(root, "fighters")
    rng = random.Random(f"{map_path.stem}-{seed}")
    chars = [fresh(str(p)) for p in rng.sample(sheets, min(len(sheets), rng.randint(2, 4)))]
    names = [c["name"] for c in chars]
    assert len(set(names)) == len(names), names
    fight_rng = random.Random(seed)
    env = {"wall", "blinding", "open"} if seed % 2 else set()
    play(start(chars, R.load_map(str(map_path))), [R.fid(c) for c in chars], D.Dice(fight_rng),
         RandomChooser(fight_rng), env=env, max_turns=SMOKE_ROUNDS * len(chars))


# --------------------------------------------------------------------------- the real data


def test_every_shipped_file_loads_and_lints_without_errors():
    """Errors fail, naming the file and the message; warnings pass."""
    errors = data_errors(paths.SHIPPED)
    assert not errors, "\n".join(errors)


@pytest.mark.parametrize("path", files(paths.SHIPPED, "campaigns"), ids=lambda p: p.stem)
def test_every_shipped_campaign_loads(path, monkeypatch):
    """A shipped campaign loads as the fight screen loads it (its steps' scenarios and sheets the shipped ones)."""
    monkeypatch.setattr(R, "FIGHTERS_PATH", paths.SHIPPED / "fighters")
    monkeypatch.setattr(R, "scenario_sheet_bases", lambda: [paths.SHIPPED, paths.ROOT])
    record = C.load_campaign(path, paths.SHIPPED / "scenarios")
    assert record["steps"] and all(st["scenario_name"] for st in record["steps"])


@pytest.mark.parametrize("folder", ["actions", "objects"])
def test_skill_copy_in_sync(folder):
    """The skill's references/common_<folder> mirror data/common/<folder> file for file, so the builder sees the
    same pool."""
    assert tree(SKILL_REFS / f"common_{folder}") == tree(paths.SHIPPED / "common" / folder)


def test_every_shipped_action_is_legal_somewhere():
    """balance.scenario() sets up a scene where each shipped action (common, creature, sheet) can be used."""
    blocked = [f"{src}.{a['id']}: {rep}" for src, a in shipped_actions(paths.SHIPPED)
               if (rep := B.analyze(a, n=5)["blocked"]) is not None]
    assert not blocked, blocked


@pytest.mark.parametrize("seed", range(SMOKE_SEEDS))
@pytest.mark.parametrize("map_path", files(paths.SHIPPED, "maps"), ids=lambda p: p.stem)
def test_smoke_fights_on_every_shipped_map(map_path, seed):
    """Random legal fights between shipped fighters run without an exception; who wins is not looked at."""
    smoke_fight(paths.SHIPPED, map_path, seed)


# --------------------------------------------------------------------------- the checks themselves


def copy_of_shipped(tmp_path: Path) -> Path:
    """A data folder known to be valid, to break or edit: a copy of the fixtures (the real data/ may be mid-edit,
    and these tests check the checks, not the content)."""
    root = tmp_path / "data"
    shutil.copytree(paths.DATA, root, ignore=shutil.ignore_patterns("logs"))
    return root


def test_a_broken_sheet_is_reported_with_its_file(tmp_path, monkeypatch):
    """A sheet with a stat of 25: the check fails, naming the file and the error."""
    root = copy_of_shipped(tmp_path)
    use_data(monkeypatch, root)
    sheet = files(root, "fighters")[0]
    data = read(sheet)
    data["stats"]["STR"] = 25
    sheet.write_text(json.dumps(data, indent=2), encoding="utf-8")
    errors = data_errors(paths.SHIPPED)
    assert errors and all(e.startswith(f"{sheet.name}: ") for e in errors), errors
    assert any("STR" in e or "25" in e for e in errors), errors


def test_a_lint_warning_passes(tmp_path, monkeypatch):
    """A shipped action whose description is 164 characters long: a warning at most, so the check passes."""
    root = copy_of_shipped(tmp_path)
    use_data(monkeypatch, root)
    f = sorted(R.data_files(root / "common" / "actions"))[0]
    data = read(f)
    data["actions"][0]["description"] = "x" * 164
    f.write_text(json.dumps(data, indent=2), encoding="utf-8")
    assert data_errors(paths.SHIPPED) == []


def test_content_edits_keep_the_checks_green(tmp_path, monkeypatch):
    """A scenario added, one renamed, a fighter's holding set to null, a new map: still valid data, so the checks
    pass, and the smoke fights run on the new map too."""
    root = copy_of_shipped(tmp_path)
    use_data(monkeypatch, root)
    scenarios = files(root, "scenarios")
    copy = read(scenarios[0])
    copy["name"] = f"{copy['name']} again"
    (root / "scenarios" / f"{scenarios[0].stem}_copy.json").write_text(json.dumps(copy), encoding="utf-8")
    scenarios[-1].rename(scenarios[-1].with_name(f"{scenarios[-1].stem}_renamed.json"))
    sheet = files(root, "fighters")[0]
    data = read(sheet)
    data["starting_status"]["holding"] = None
    sheet.write_text(json.dumps(data, indent=2), encoding="utf-8")
    new_map = root / "maps" / "tiny_yard.json"
    new_map.write_text(json.dumps({"name": "Tiny yard", "rows": ["#" * 12] + ["#" + "." * 10 + "#"] * 6 + ["#####DD#####"],
                                   "legend": {"#": {"name": "the fence", "tags": ["wall"], "blocks": True},
                                              "D": {"name": "the gate", "tags": ["exit"]}}}), encoding="utf-8")
    assert data_errors(paths.SHIPPED) == []
    refs = tmp_path / "references"  # the skill's mirror of this copy (the real one mirrors the real data/)
    shutil.copytree(root / "common" / "actions", refs / "common_actions")
    monkeypatch.setattr(sys.modules[__name__], "SKILL_REFS", refs)
    assert test_skill_copy_in_sync("actions") is None
    smoke_fight(paths.SHIPPED, new_map, 0)


def test_the_shipped_data_is_in_the_step_format():
    """`fights-migrate-actions` has been run on the data, the skill's mirror and the test fixtures: a second run
    leaves every file as it is (no old action field is left anywhere)."""
    from fights.engine.steps import migrate as M  # noqa: PLC0415

    roots = [
        paths.SHIPPED / "common" / "actions",
        paths.SHIPPED / "common" / "creatures",
        paths.SHIPPED / "fighters",
        SKILL_REFS / "common_actions",
        paths.DATA / "common",
        paths.DATA / "fighters",
    ]
    old = [str(f) for root in roots for f in M.json_files(root) if M.rewrite(f, dry_run=True)]
    assert not old, old


SKILL_SCRIPTS = SKILL_REFS.parent / "scripts"


def test_the_skills_copy_of_the_migration_is_the_engines():
    """The builder carries steps/migrate.py as scripts/migrate_actions.py (it is stdlib-only and the skill runs without
    the project), so a draft written the old way still builds: the two stay equal."""
    mine = (SKILL_SCRIPTS / "migrate_actions.py").read_bytes().replace(b"\r\n", b"\n")
    engines = Path(paths.ROOT / "src" / "fights" / "engine" / "steps" / "migrate.py").read_bytes().replace(b"\r\n", b"\n")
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
    assert objects["kevlar vest"]["wear"] == {"slot": "body", "stats": {"AGI": -1}, "soak": {"shot": 3, "sharp": 1}}
    assert objects["gas mask"]["wear"]["immune"] == ["poisoned", "blinded"]
    assert {"wear", "take_off"} <= {a["id"] for a in R.common_actions()}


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


def test_the_dragon_fits_its_lair_but_not_the_tunnel():
    lair = next(
        f for f in files(paths.SHIPPED, "maps") if json.loads(f.read_text(encoding="utf-8"))["name"] == "Dragon's Lair"
    )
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


SERVICE_CORRIDOR_TOP = 19  # the Foundry Floor rows from here down: the 2-wide service corridor


def test_the_mech_fits_its_bay_but_not_the_service_corridor():
    foundry = next(
        f for f in files(paths.SHIPPED, "maps") if json.loads(f.read_text(encoding="utf-8"))["name"] == "Foundry Floor"
    )
    grid = R.load_map(foundry)
    mech = start([R.creature_sheet(R.creature_template("siege_mech"), "Siege mech 1")], grid).view().fighters[0]
    assert R.place_problem(mech, (27, 3), [], grid) is None  # in the assembly bay
    corridor = [x for x in grid["cells"] if x[1] >= SERVICE_CORRIDOR_TOP]
    assert all(R.place_problem(mech, x, [], grid) for x in corridor)


@pytest.mark.parametrize("tileset", ["dark", "light"])
def test_every_shipped_map_is_drawn_by_the_dark_and_light_tilesets(tileset):
    ts = next(
        t
        for f in files(paths.SHIPPED, "tiles")
        if (t := json.loads(f.read_text(encoding="utf-8"))).get("name") == tileset
    )
    assert "fire" in ts["tiles"] and len(ts["tiles"]["fire"]["glyph"]) == 2
    for f in files(paths.SHIPPED, "maps"):
        for entry in json.loads(f.read_text(encoding="utf-8"))["legend"].values():
            assert entry.get("tile") is None or entry["tile"] in ts["tiles"], (f.stem, entry["tile"])


def shipped_map(name: str) -> dict:
    for f in files(paths.SHIPPED, "maps"):
        d = json.loads(f.read_text(encoding="utf-8"))
        if d["name"] == name:
            return d
    raise AssertionError(name)


def effects_of(d: dict, glyph: str) -> list[dict]:
    return d["legend"][glyph]["effects"]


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
    for name, glyph in (("Night Alley", "~"), ("Alley Court", "~"), ("Rec Center Court", "~"), ("The Spike Bridge", "~"),
                        ("The Spike Bridge", "w"), ("Park Square", "w"), ("City Park", "w")):
        wet = [e for e in effects_of(shipped_map(name), glyph) if e.get("conditions") == [{"cond": "wet", "turns": 3}]]
        assert wet and all(e["when"] in ("enter", "shoved") and "check" not in e for e in wet), (name, glyph)
    for name in ("Park Square", "City Park"):
        assert {e["when"] for e in effects_of(shipped_map(name), "w") if e.get("conditions") == [{"cond": "wet", "turns": 3}]} == {"enter", "shoved"}
