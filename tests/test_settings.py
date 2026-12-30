"""Settings (the settings spec; the settings change's data-validation, data-file-names and saves scenarios).

Inheritance runs on tests/fixtures/settings/ (settings/base, settings/child extending it, settings.json naming child
the default), copied into tmp_path for each test and made the data root (paths.DATA); the flat fixture root
(tests/fixtures/data/) is the implicit setting `default`. conftest puts back every constant activate() changed."""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

import pytest

from fights.engine import fightfiles as FIGHTFILES
from fights.present.fight import setup as PF_SETUP
from fights import fight as F
from fights.engine import balance as B
from fights.engine import filenames as FN
from fights.engine import paths
from fights.engine import resolve as R
from fights.engine import settings as SET
from fights.engine import tilesets as TS

TREE = Path(__file__).resolve().parent / "fixtures" / "settings"
ARENA = "1b7c5a2e-3f4d-4e6a-9b8c-0d1e2f3a4b5c"  # base's maps, by stem
ALLEY = "2c8d6b3f-4a5e-4f7b-8c9d-1e2f3a4b5c6d"
ZOYA = "3d9e7c4a-5b6f-4a8c-9d0e-2f3a4b5c6d7e"  # base's sheet
DOGS = "4e0f8d5b-6c7a-4b9d-8e1f-3a4b5c6d7e8f"  # child's scenario, on base's alley


@pytest.fixture
def tree(tmp_path, monkeypatch) -> Path:
    """A copy of the settings fixture, the data root for the test."""
    root = tmp_path / "data"
    shutil.copytree(TREE, root)
    monkeypatch.setattr(paths, "DATA", root)
    monkeypatch.delenv(SET.ENV, raising=False)
    return root


def read(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def write(path: Path, data) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return path


def use(name: str | None = None) -> SET.Setting:
    setting = SET.choose(name)
    SET.activate(setting)
    return setting


def jab_of(actions: list[dict]) -> dict | None:
    return next((a for a in actions if a["id"] == "jab"), None)


def base_jab(root: Path) -> dict:
    return jab_of(read(root / "settings" / "base" / "common" / "actions" / "actions.json")["actions"])


def child_actions(root: Path, *actions: dict) -> Path:
    return write(root / "settings" / "child" / "common" / "actions" / "actions.json", {"actions": list(actions)})


def set_hide(root: Path, setting: str, *hide: str) -> None:
    path = root / "settings" / setting / "setting.json"
    write(path, {**read(path), "hide": list(hide)})


# =========================================================================== setting folders


def test_two_settings_and_the_chain(tree):
    known = SET.read_settings()
    assert {k: s.name for k, s in known.items()} == {"base": "Base", "child": "Child"}
    assert [s.id for s in SET.chain(known["child"], known)] == ["child", "base"]
    assert SET.chain(known["base"], known) == [known["base"]]


def test_a_flat_data_root_is_the_default_setting():
    setting = use()
    assert setting.id == SET.DEFAULT_ID
    assert R.FIGHTERS_PATH.folders == (paths.DATA / "fighters",)
    assert R.data_files(R.FIGHTERS_PATH) == R.data_files(paths.DATA / "fighters")


def test_an_unknown_key(tree):
    path = tree / "settings" / "child" / "setting.json"
    write(path, {"name": "Child", "parent": "base"})
    with pytest.raises(SystemExit) as e:
        SET.read_settings()
    assert str(path) in str(e.value) and "parent" in str(e.value)


# =========================================================================== inheritance


def test_an_override(tree):
    child_actions(tree, {**base_jab(tree), "cost": 2})
    use("child")
    assert jab_of(R.common_actions())["cost"] == 2
    use("base")
    assert jab_of(R.common_actions())["cost"] == 1


def test_same_id_in_a_parent_is_no_duplicate(tree):
    """data-validation: base and child both define jab: the child loads its own, no duplicate reported."""
    child_actions(tree, {**base_jab(tree), "cost": 2})
    use("child")
    assert [a["id"] for a in R.common_actions()].count("jab") == 1
    assert not [e for e in B.common_library_errors() if "duplicate" in e]


def test_duplicate_across_files_of_one_setting(tree):
    """data-validation: two files of one setting's common/actions both define jab."""
    first = child_actions(tree, base_jab(tree))
    second = write(first.with_name("more.json"), {"actions": [base_jab(tree)]})
    use("child")
    with pytest.raises(SystemExit, match="duplicate 'jab' in") as e:
        R.load_entries(R.COMMON_PATH, "actions", lambda a: a.get("id"))
    assert str(first) in str(e.value) and str(second) in str(e.value)


def test_an_addition(tree):
    base_maps = {f.stem for f in R.data_files(tree / "settings" / "base" / "maps")}
    extra = tree / "settings" / "child" / "maps" / "0a1b2c3d-4e5f-4a6b-8c7d-9e0f1a2b3c4d.json"
    extra.parent.mkdir(parents=True)
    shutil.copy(tree / "settings" / "base" / "maps" / f"{ARENA}.json", extra)
    use("child")
    assert {f.stem for f in R.data_files(R.MAPS_PATH)} == base_maps | {extra.stem}


def test_same_stem_in_another_subfolder(tree):
    mine = tree / "settings" / "child" / "maps" / "city" / f"{ARENA}.json"
    mine.parent.mkdir(parents=True)
    shutil.copy(tree / "settings" / "base" / "maps" / f"{ARENA}.json", mine)
    use("child")
    assert [f for f in R.data_files(R.MAPS_PATH) if f.stem == ARENA] == [mine]


# =========================================================================== hiding


def test_hiding_an_action(tree):
    set_hide(tree, "child", "actions/jab")
    use("child")
    assert jab_of(R.common_actions()) is None
    use("base")
    assert jab_of(R.common_actions()) is not None


def test_a_grandchild_brings_it_back(tree):
    set_hide(tree, "child", "actions/jab")
    grand = tree / "settings" / "grandchild"
    write(grand / "setting.json", {"name": "Grandchild", "extends": "child"})
    write(grand / "common" / "actions" / "actions.json", {"actions": [{**base_jab(tree), "cost": 3}]})
    use("grandchild")
    assert jab_of(R.common_actions())["cost"] == 3
    set_hide(tree, "grandchild")  # nothing hidden there, nothing own: the child's hide holds
    (grand / "common" / "actions" / "actions.json").unlink()
    use("grandchild")
    assert jab_of(R.common_actions()) is None


def test_hiding_a_map(tree):
    use("child")
    assert FN.find_by_name("Night Alley", R.MAPS_PATH) is not None
    set_hide(tree, "child", f"maps/{ALLEY}")
    use("child")
    assert FN.find_by_name("Night Alley", R.MAPS_PATH) is None
    with pytest.raises(SystemExit):
        R.load_map(FN.lookup("Night Alley", R.MAPS_PATH))


# =========================================================================== the active setting


def test_the_default(tree, capsys):
    """fights-resolve with no --setting: settings.json's default (child), its sheets found by name."""
    assert R.main(["status", "Aida Grassi"]) == 0
    assert SET.active().id == "child"
    assert "Aida Grassi" in capsys.readouterr().out


def test_picked_on_the_command_line(tree):
    """`fight --setting base --creature ...`: base's library, no child sheet offered."""
    p = F.parser()
    args = p.parse_args(["--setting", "base", "--creature", "wolf", "--creature", "wolf"])
    F.apply_setting(p, args)
    assert SET.active().id == "base"
    names = [n for n, _ in FIGHTFILES.sheet_options(args.fighters)]
    assert "Zoya Mitchell" in names and "Aida Grassi" not in names


def test_an_unknown_setting(tree):
    with pytest.raises(SystemExit, match=r"unknown setting 'fantasy' \(known: base, child\)"):
        SET.choose("fantasy")


def test_the_environment_and_names(tree, monkeypatch):
    assert SET.choose("BASE").id == "base" and SET.choose("child").id == "child"
    monkeypatch.setenv(SET.ENV, "Base")
    assert SET.choose().id == "base"


def test_a_folder_option_wins(tree, tmp_path):
    maps = tmp_path / "maps"
    maps.mkdir()
    p = F.parser()
    args = p.parse_args(["--setting", "child", "--maps", str(maps)])
    F.apply_setting(p, args)
    assert Path(args.maps) == maps and not isinstance(args.maps, SET.Layers)
    assert args.scenarios.folders == (
        tree / "settings" / "child" / "scenarios",
        tree / "settings" / "base" / "scenarios",
    )


def test_several_settings_and_no_default(tree):
    (tree / "settings.json").unlink()
    with pytest.raises(SystemExit, match="give --setting"):
        SET.choose()


def test_activate_points_every_constant_at_the_layers(tree):
    """Every constant of settings.TARGETS that is loaded reads the setting's layers (the copied-constant pitfall)."""
    import fights.editor as E  # noqa: F401, PLC0415  so its constants are among the targets

    use("child")
    for module, attr, kind in SET.TARGETS:
        value = getattr(sys.modules[module], attr)
        assert isinstance(value, SET.Layers), (module, attr)
        assert value.own == tree / "settings" / "child" / SET.KINDS[kind]
    assert TS.TILES_PATH.folders[1] == tree / "settings" / "base" / "tiles"


# =========================================================================== links


def test_a_child_scenario_on_a_base_map(tree):
    use("child")
    sc = R.load_scenario(tree / "settings" / "child" / "scenarios" / f"{DOGS}.json")
    assert Path(sc["map_path"]) == (tree / "settings" / "base" / "maps" / f"{ALLEY}.json").resolve()


def test_an_overridden_map(tree):
    mine = tree / "settings" / "child" / "maps" / f"{ALLEY}.json"
    mine.parent.mkdir(parents=True)
    shutil.copy(tree / "settings" / "base" / "maps" / f"{ALLEY}.json", mine)
    use("child")
    sc = R.load_scenario(tree / "settings" / "child" / "scenarios" / f"{DOGS}.json")
    assert Path(sc["map_path"]) == mine.resolve()


def test_a_hidden_map_is_not_linked(tree):
    set_hide(tree, "child", f"maps/{ALLEY}")
    use("child")
    with pytest.raises(SystemExit, match="not found"):
        R.load_scenario(tree / "settings" / "child" / "scenarios" / f"{DOGS}.json")


def fight_folder(tmp_path: Path, sheets: list[str], **extra) -> Path:
    folder = tmp_path / "logs" / "2026-11-01_100000"
    write(
        folder / FIGHTFILES.SETTINGS,
        {"version": FIGHTFILES.SETTINGS_VERSION, "sheets": sheets, "sides": {}, "lethal": {}, "env": "", **extra},
    )
    return folder


def test_a_save_from_before_the_split(tree, tmp_path):
    """fight.settings lists <project>/data/fighters/<uuid>.json; the sheet is now in base: resume finds it."""
    old = str(tmp_path / "project" / "data" / "fighters" / f"{ZOYA}.json")
    aida = str(tree / "settings" / "child" / "fighters" / "aida_grassi.json")
    folder = fight_folder(tmp_path, [aida, old])
    p = F.parser()
    args = p.parse_args(["--resume", str(folder)])
    F.apply_setting(p, args)
    PF_SETUP._resume_settings(args)
    assert args.files == [aida, str((tree / "settings" / "base" / "fighters" / f"{ZOYA}.json").resolve())]


# =========================================================================== saves


def test_resuming_in_its_setting(tree, tmp_path):
    folder = fight_folder(tmp_path, [], setting="base")
    p = F.parser()
    F.apply_setting(p, p.parse_args(["--resume", str(folder)]))
    assert SET.active().id == "base"  # the default is child


def test_a_conflicting_option(tree, tmp_path, capsys):
    folder = fight_folder(tmp_path, [], setting="base")
    p = F.parser()
    with pytest.raises(SystemExit):
        F.apply_setting(p, p.parse_args(["--resume", str(folder), "--setting", "child"]))
    assert "this run belongs to the setting base" in capsys.readouterr().err


def test_an_older_save(tree, tmp_path):
    """No `setting`: the default setting; what the run writes next records it."""
    folder = fight_folder(tmp_path, [])
    p = F.parser()
    F.apply_setting(p, p.parse_args(["--resume", str(folder)]))
    assert SET.active().id == "child"
    assert SET.active_id() == "child"  # the fight's settings() and RunState.save() write this


def test_a_missing_setting(tree, tmp_path):
    folder = fight_folder(tmp_path, [], setting="fantasy")
    with pytest.raises(SystemExit, match="unknown setting 'fantasy'"):
        SET.for_run(folder)


def test_a_tournament_records_its_setting(tree, tmp_path):
    from fights.engine import tournament as T  # noqa: PLC0415

    class Run(T.RunState):
        def to_json(self) -> dict:
            return {"version": 1}

    run = Run.__new__(Run)
    run.folder = tmp_path / "run"
    run.STATE_FILE = T.STATE_FILE
    use("base")
    run.save()
    assert read(tmp_path / "run" / T.STATE_FILE)["setting"] == "base"
    assert SET.run_setting(tmp_path / "run") == "base"


# =========================================================================== the lint


def test_a_cycle(tree):
    for a, b in (("a", "b"), ("b", "a")):
        write(tree / "settings" / a / "setting.json", {"name": a.upper(), "extends": b})
    errors, _ = SET.problems()
    assert "settings: a extends itself through b" in errors


def test_a_hide_that_hides_nothing(tree):
    set_hide(tree, "child", "actions/pistol_shot")
    errors, warnings = SET.problems()
    assert not errors
    assert "child: hide 'actions/pistol_shot' names nothing inherited" in warnings


def test_a_hide_of_an_own_item(tree):
    set_hide(tree, "child", "fighters/aida_grassi")
    _, warnings = SET.problems()
    assert any("child: hide 'fighters/aida_grassi'" in w and "defines itself" in w for w in warnings)


def test_an_unknown_kind(tree):
    set_hide(tree, "child", "spells/fireball")
    errors, _ = SET.problems()
    assert any("'spells/fireball'" in e and "actions" in e and "campaigns" in e for e in errors), errors


def test_an_unknown_parent_and_a_bad_default(tree):
    write(tree / "settings" / "child" / "setting.json", {"name": "Child", "extends": "bsae"})
    write(tree / "settings.json", {"default": "nowhere"})
    errors, _ = SET.problems()
    assert any("'bsae'" in e for e in errors) and any("'nowhere'" in e for e in errors)


def test_each_setting_linted_as_a_library(tree):
    errors, _ = B.setting_errors()
    assert errors == []
    sheet = tree / "settings" / "child" / "fighters" / "aida_grassi.json"
    data = read(sheet)
    data["stats"]["STR"] = 25
    write(sheet, data)
    errors, _ = B.setting_errors()
    assert errors and all(e.startswith("child: aida_grassi.json: ") for e in errors), errors


def test_fights_balance_lints_the_settings(tree, capsys):
    set_hide(tree, "child", "spells/fireball")
    assert B.main(["--lint"]) == 1
    assert "error: child: hide 'spells/fireball'" in capsys.readouterr().out


# =========================================================================== finding by name


def test_a_sheet_by_name(tree):
    use("child")
    assert FN.find_by_name("aida grassi", R.FIGHTERS_PATH).name == "aida_grassi.json"  # a readable name loads
    assert FN.find_by_name("zoya mitchell", R.FIGHTERS_PATH).stem == ZOYA  # base's


def test_an_ambiguous_name(tree):
    for folder, stem in (("base", "5f1a9e6c-7d8b-4c0e-9f2a-4b5c6d7e8f90"), ("child", "rex")):
        data = read(tree / "settings" / "child" / "fighters" / "aida_grassi.json")
        write(tree / "settings" / folder / "fighters" / f"{stem}.json", {**data, "name": "Rex"})
    use("child")
    with pytest.raises(SystemExit, match="names more than one file") as e:
        FN.find_by_name("Rex", R.FIGHTERS_PATH)
    assert "rex.json" in str(e.value) and "5f1a9e6c" in str(e.value)


def test_an_override_is_not_ambiguous(tree):
    mine = tree / "settings" / "child" / "maps" / f"{ARENA}.json"
    mine.parent.mkdir(parents=True)
    shutil.copy(tree / "settings" / "base" / "maps" / f"{ARENA}.json", mine)
    p = F.parser()
    args = p.parse_args(["--setting", "child", "--map", "Arena"])
    F.apply_setting(p, args)
    F._apply_paths(p, args)
    assert Path(args.map) == mine.resolve()


# =========================================================================== fights-uuid-names


def test_uuid_names_per_setting(tree):
    """fights-uuid-names on a data root with settings: each setting's files renamed, links across the chain
    rewritten (a child scenario naming a base map)."""
    alley = tree / "settings" / "base" / "maps" / f"{ALLEY}.json"
    alley.rename(alley.with_name("alley.json"))
    scenario = tree / "settings" / "child" / "scenarios" / f"{DOGS}.json"
    write(scenario, {**read(scenario), "map": "maps/alley.json"})
    renames = FN.migrate(tree)
    olds = {old.relative_to(tree).as_posix() for old, _ in renames}
    assert {"settings/base/maps/alley.json", "settings/child/fighters/aida_grassi.json"} <= olds  # tiles too
    new_alley = next(new for old, new in renames if old.name == "alley.json")
    assert new_alley.parent == tree / "settings" / "base" / "maps" and FN.is_uuid_name(new_alley)
    assert read(scenario)["map"] == f"maps/{new_alley.name}"
    use("child")
    assert Path(R.load_scenario(scenario)["map_path"]) == new_alley.resolve()


# =========================================================================== lighting-config


def test_lighting_inherited_from_base(tree):
    """Scenario "Inherited from base": base's lighting.json has glow 0.35, child has none: child's lighting has glow
    0.35 and every other key at base's value."""
    base = {"glow": 0.35, "ambient": 0.2, "eye": {"key": 0.5}}
    write(tree / "settings" / "base" / "lighting.json", base)
    known = SET.read_settings()
    got = SET.lighting_of(known["child"], known)
    assert got == SET.lighting_of(known["base"], known)
    assert got["glow"] == 0.35 and got["ambient"] == 0.2 and got["eye"]["key"] == 0.5
    assert got["eye"]["max"] == SET.DEFAULT_LIGHTING["eye"]["max"]


def test_lighting_one_key_overridden(tree):
    """Scenario "One key overridden": a child of base with `{"eye": {"key": 0.6}}`: eye.key 0.6, eye.max 16, the glow
    and the rest from base."""
    write(tree / "settings" / "base" / "lighting.json", {**SET.DEFAULT_LIGHTING, "glow": 0.3})
    write(tree / "settings" / "child" / "lighting.json", {"eye": {"key": 0.6}})
    use("child")
    got = SET.lighting()
    assert got["eye"] == {**SET.DEFAULT_LIGHTING["eye"], "key": 0.6}
    assert got["eye"]["max"] == 16 and got["glow"] == 0.3
    assert got["effects"] == SET.DEFAULT_LIGHTING["effects"]


def test_lighting_with_no_file_anywhere(tmp_path, monkeypatch):
    """Scenario "No file anywhere": a data root with no settings/ folder (the default setting) and no lighting.json:
    the built-in defaults."""
    monkeypatch.setattr(paths, "DATA", tmp_path)
    setting = SET.choose()
    assert setting.id == SET.DEFAULT_ID
    assert SET.lighting_of(setting) == SET.DEFAULT_LIGHTING


def test_lighting_a_bad_value(tree):
    """Scenario "A bad value": a setting's lighting.json with `"ambient": 2`: the setting lint reports an error naming
    lighting.json and ambient; activating the setting stops, naming them too."""
    write(tree / "settings" / "child" / "lighting.json", {"ambient": 2})
    errors, _ = SET.problems()
    assert any("lighting.json" in e and "ambient" in e for e in errors), errors
    with pytest.raises(SystemExit, match=r"lighting\.json: ambient"):
        use("child")


def test_lighting_limits_clash_across_the_chain(tree):
    """eye.max below an inherited eye.min: an error of the setting whose merged lighting clashes."""
    write(tree / "settings" / "base" / "lighting.json", {"eye": {"min": 2}})
    write(tree / "settings" / "child" / "lighting.json", {"eye": {"max": 1}})
    errors, _ = SET.problems()
    assert any("child" in e and "eye.max" in e for e in errors), errors


# =========================================================================== the gore flag (gore-effects)


@pytest.mark.parametrize(
    ("text", "on"),
    [
        ('{"default": "modern-city", "gore": true}', True),  # Scenario "Turned on"
        ('{"default": "modern-city"}', False),  # Scenario "Left out"
        ('{"default": "modern-city", "gore": "yes"}', False),  # Scenario "Not a boolean"
        ("not json", False),
    ],
)
def test_the_gore_flag(tmp_path, text, on):
    (tmp_path / "settings.json").write_text(text, encoding="utf-8")
    assert SET.gore(tmp_path) is on


def test_no_settings_file_is_off(tmp_path):
    assert SET.gore(tmp_path) is False
    assert SET.gore_overkill(tmp_path) is False


@pytest.mark.parametrize(("value", "on"), [("true", True), ('"yes"', False), ("1", False), ("false", False), (None, False)])
def test_the_overkill_flag(tmp_path, value, on):
    """Scenario "Anything but true" (overkill-unbound): left out or "yes" is false; gore() doesn't read it."""
    extra = "" if value is None else f', "gore_overkill": {value}'
    (tmp_path / "settings.json").write_text(f'{{"default": "modern-city"{extra}}}', encoding="utf-8")
    assert SET.gore_overkill(tmp_path) is on
    assert SET.gore(tmp_path) is False


@pytest.mark.parametrize(
    ("text", "want"),
    [
        ("0.2", 0.2),
        ("0", 0.0),
        ("1", 1.0),
        ("1.5", None),
        ("-0.1", None),
        ('"0.2"', None),
        ("true", None),
        ("NaN", None),
        ("null", None),
    ],
)
def test_the_stains_on_the_cards(tmp_path, text, want):
    """Scenario "Not a share" (web-map-3d): a number from 0 to 1 is read, anything else is the default."""
    defaults = (SET.GORE_MOST_COVERED, SET.GORE_SPARE_FACE)
    assert (SET.gore_most_covered(tmp_path), SET.gore_spare_face(tmp_path)) == defaults
    (tmp_path / "settings.json").write_text(f'{{"gore_most_covered": {text}, "gore_spare_face": {text}}}', encoding="utf-8")
    got = (SET.gore_most_covered(tmp_path), SET.gore_spare_face(tmp_path))
    assert got == (defaults if want is None else (want, want))


@pytest.mark.parametrize(
    ("text", "want"),
    [
        ("0", 0.0),
        ("0.5", 0.5),
        ("3", 3.0),
        ("5", None),
        ("-1", None),
        ('"2"', None),
        ("true", None),
        ("NaN", None),
        (None, None),
    ],
)
def test_the_tears(tmp_path, text, want):
    """Scenario "Not a number of these" (torn-clothes): from 0 to 3 is read, left out or anything else is the default."""
    assert (SET.tearing(tmp_path), SET.shoes_slip(tmp_path)) == (SET.TEARING, SET.SHOES_SLIP) == (2.0, 1.0)
    body = "" if text is None else f'"tearing": {text}, "shoes_slip": {text}'
    (tmp_path / "settings.json").write_text(f"{{{body}}}", encoding="utf-8")
    assert (SET.tearing(tmp_path), SET.shoes_slip(tmp_path)) == ((2.0, 1.0) if want is None else (want, want))


def test_the_same_fight_either_way(make_char, fight, tmp_path, monkeypatch):
    """Scenario "The same fight either way": a fight folder replayed with gore on and off: equal states, marks too."""
    from test_marks import OPEN, bleed_and_die, room

    bleed_and_die(make_char, fight, room(tmp_path, OPEN))
    states = []
    for on in (True, False):
        monkeypatch.setattr(SET, "gore", lambda _data=None, on=on: on)
        states.append(R.replay(fight.folder).state)
    assert states[0] == states[1] and states[0].marks == fight.state.marks
    assert any(m["kind"] == "pool" for m in states[0].marks)
