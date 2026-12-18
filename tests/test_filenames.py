"""filenames.py (uuid-file-names): uuid4 names, finding an item by its name on the command lines, and the migration
(`fights-uuid-names`) on tmp copies of tests/fixtures/data/ plus a synthetic fight folder. The fixtures keep their
readable names on purpose: any file name loads."""

from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path

import pytest
from fight_harness import served_fights

from fights.engine import fightfiles as FIGHTFILES
from fights.present.fight import setup as PF_SETUP
from fights import fight as F
from fights.engine import filenames as FN
from fights.engine import paths
from fights.engine import resolve as R
from fights.engine import tilesets as T
from fights.engine import tournament as TN


def uuid_file(p: Path) -> bool:
    return p.suffix == ".json" and bool(FN.UUID_RE.match(p.stem))


def tree_bytes(root: Path) -> dict:
    """Every file under `root` by its relative path, with its bytes."""
    return {f.relative_to(root).as_posix(): f.read_bytes() for f in sorted(root.rglob("*")) if f.is_file()}


@pytest.fixture
def data(tmp_path, monkeypatch):
    """A copy of the fixtures' data (no common folders needed but kept), the data folder the loaders look in."""
    root = tmp_path / "data"
    shutil.copytree(paths.DATA, root)
    monkeypatch.setattr(paths, "DATA", root)
    monkeypatch.setattr(R, "MAPS_PATH", root / "maps")
    monkeypatch.setattr(R, "FIGHTERS_PATH", root / "fighters")
    return root


def renamed(renames, old: Path) -> Path:
    return next(new for o, new in renames if o == old)


# --------------------------------------------------------------------------- naming


def test_new_path_is_a_uuid4(tmp_path):
    a, b = FN.new_path(tmp_path), FN.new_path(tmp_path)
    assert uuid_file(a) and uuid_file(b) and a != b and a.parent == tmp_path and not a.exists()
    assert FN.is_uuid_name(a) and not FN.is_uuid_name(tmp_path / "aida_grassi.json")
    assert not FN.is_uuid_name(tmp_path / "9B2C4E1A-7F3D-4C8E-A1B2-3C4D5E6F7A8B.json")  # lowercase only


class TestFindByName:
    def test_by_stem_and_by_name_in_any_case(self):
        folder = paths.DATA / "fighters"
        aida = (folder / "aida_grassi.json").resolve()
        assert FN.find_by_name("aida_grassi", folder) == aida
        assert FN.find_by_name("aida grassi", folder) == aida
        assert FN.find_by_name("AIDA GRASSI", folder) == aida

    def test_a_path_first(self, tmp_path):
        f = tmp_path / "x.json"
        f.write_text('{"name": "Aida Grassi"}', encoding="utf-8")
        assert FN.find_by_name(str(f), paths.DATA / "fighters") == f.resolve()

    def test_missing(self, tmp_path):
        assert FN.find_by_name("Nobody", paths.DATA / "fighters") is None
        assert FN.find_by_name("Nobody", tmp_path / "no_such_folder") is None
        assert FN.lookup("Nobody", paths.DATA / "fighters") == "Nobody"  # as given: its load says why

    def test_ambiguous(self, tmp_path):
        for stem in ("rex1", "rex2"):
            (tmp_path / f"{stem}.json").write_text('{"name": "Rex"}', encoding="utf-8")
        with pytest.raises(SystemExit) as e:
            FN.find_by_name("rex", tmp_path)
        assert "rex1.json" in str(e.value.code) and "rex2.json" in str(e.value.code)

    def test_scenarios_and_tournaments_go_through_it(self):
        assert R.find_scenario("dogs in the alley", paths.DATA / "scenarios").endswith("dogs_in_the_alley.json")
        assert TN.find_tournament("back alley cup", paths.DATA / "tournaments").endswith("back_alley_cup.json")


# --------------------------------------------------------------------------- the command lines


def test_resolve_sheets_by_name(capsys):
    """data-file-names, "A sheet by name"."""
    assert R.main(["initiative", "aida grassi", "Zoya Mitchell", "--seed", "1"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert set(out["order"]) == {"aida_grassi", "zoya_mitchell"}  # by id, the names in `names`
    assert set(out["names"].values()) == {"Aida Grassi", "Zoya Mitchell"}
    assert {Path(r["file"]).name for r in out["rolls"]} == {"aida_grassi.json", "zoya_mitchell.json"}


def test_resolve_map_by_name(capsys):
    """resolve-cli, "Map by name"."""
    R.main(["--map", "the bar", "place", "Aida Grassi", "3,4"])
    assert "(the bar)" in json.loads(capsys.readouterr().out)["reason"]  # 3,4 is the bar's counter: on The Bar
    ns = R.parser().parse_args(["--map", "the bar", "place", "aida grassi", "3,4"])
    R.by_name(ns)
    assert Path(ns.map) == (paths.DATA / "maps" / "bar.json").resolve()
    assert Path(ns.file) == (paths.DATA / "fighters" / "aida_grassi.json").resolve()


def test_default_map_by_name(capsys, tmp_path, monkeypatch):
    """resolve-cli, "Default map by name": the arena's file has a uuid name."""
    maps = tmp_path / "maps"
    maps.mkdir()
    arena = FN.new_path(maps)
    shutil.copy(paths.DATA / "maps" / "arena.json", arena)
    shutil.copy(paths.DATA / "maps" / "bar.json", FN.new_path(maps))
    monkeypatch.setattr(R, "MAPS_PATH", maps)
    assert R.default_map_path() == arena
    assert R.default_grid()["name"] == "Arena"
    code = R.main(["range", "Aida Grassi", "Zoya Mitchell", "striking"])
    assert code == 0 and capsys.readouterr().out


def test_default_map_falls_back_to_arena_json(tmp_path, monkeypatch):
    maps = tmp_path / "maps"
    maps.mkdir()
    monkeypatch.setattr(R, "MAPS_PATH", maps)
    assert R.default_map_path() == maps / "arena.json"


def test_tilesets_by_name_with_uuid_files(tmp_path, monkeypatch):
    """fight-screen, "--tiles light" with uuid-named tilesets."""
    tiles = tmp_path / "tiles"
    tiles.mkdir()
    for f in (paths.DATA / "tiles").glob("*.json"):
        shutil.copy(f, FN.new_path(tiles))
    monkeypatch.setattr(T, "TILES_PATH", tiles)
    monkeypatch.setattr(T, "_TILESETS", {})
    monkeypatch.setattr(T, "_FROM", {})
    for name in T.TILESETS:
        assert T.load_tileset(name)["name"] == name


def test_rating_and_balance_take_names(monkeypatch):
    from fights.engine import balance as B

    assert B.matchup_arg("aida grassi")["name"] == "Aida Grassi"
    assert B.matchup_arg("5")["stats"]


class TestFightByName:
    @pytest.fixture
    def ran(self, monkeypatch):
        apps = []
        served_fights(monkeypatch, apps)  # the fight main() would serve, not started
        return apps

    def argv(self, monkeypatch, *args):
        monkeypatch.setattr(sys, "argv", ["fight.py", *map(str, args)])

    def test_a_fight_by_names(self, monkeypatch, ran):
        """fight-screen, "A fight by names"."""
        self.argv(monkeypatch, "Aida Grassi", "Zoya Mitchell", "--map", "Arena", "--tiles", "light", "--no-log")
        assert F.main() == 0
        app = ran[0]
        assert [c["name"] for c in app.chars] == ["Aida Grassi", "Zoya Mitchell"]
        assert app.grid["name"] == "Arena"
        assert T.load_tileset(app.tiles)["name"] == "light"

    def test_ambiguous_name(self, monkeypatch, ran, tmp_path, capsys):
        """data-file-names, "Ambiguous name"."""
        folder = tmp_path / "fighters"
        shutil.copytree(paths.DATA / "fighters", folder)
        for stem in ("rex_a", "rex_b"):
            sheet = json.loads((folder / "pete_rammer.json").read_text(encoding="utf-8")) | {"name": "Rex"}
            (folder / f"{stem}.json").write_text(json.dumps(sheet), encoding="utf-8")
        self.argv(monkeypatch, "Rex", "Zoya Mitchell", "--fighters", folder, "--no-log")
        with pytest.raises(SystemExit) as e:
            F.main()
        err = capsys.readouterr().err
        assert e.value.code == 2 and "rex_a.json" in err and "rex_b.json" in err and ran == []

    def test_a_readable_name_still_loads(self, monkeypatch, ran, tmp_path):
        """data-file-names, "A readable name still loads"."""
        folder = tmp_path / "fighters"
        folder.mkdir()
        for f in ("aida_grassi.json", "zoya_mitchell.json"):
            shutil.copy(paths.DATA / "fighters" / f, folder / ("new_guy.json" if f.startswith("aida") else f))
        self.argv(monkeypatch, *sorted(folder.glob("*.json")), "--no-log")
        assert F.main() == 0
        assert sorted(c["name"] for c in ran[0].chars) == ["Aida Grassi", "Zoya Mitchell"]


# --------------------------------------------------------------------------- the migration


def test_a_scenarios_links_follow_the_rename(data):
    """data-file-names, "A scenario's links follow the rename"."""
    sc = data / "scenarios" / "dogs_in_the_alley.json"
    raw = json.loads(sc.read_text(encoding="utf-8"))
    raw["fighters"].append({"sheet": "fighters/aida_grassi.json", "at": [5, 5], "side": "players"})
    sc.write_text(json.dumps(raw, indent=2), encoding="utf-8")
    renames = FN.migrate(data)
    new_sc = renamed(renames, sc)
    alley, aida = (
        renamed(renames, data / "maps" / "alley.json"),
        renamed(renames, data / "fighters" / "aida_grassi.json"),
    )
    assert all(uuid_file(new) and not old.exists() and new.exists() for old, new in renames)
    got = json.loads(new_sc.read_text(encoding="utf-8"))
    assert got["map"] == alley.name and got["fighters"][-1]["sheet"] == f"fighters/{aida.name}"
    loaded = R.load_scenario(new_sc)
    assert loaded["map_path"] == str(alley.resolve()) and loaded["fighters"][-1]["sheet"] == str(aida.resolve())


def test_every_item_folder_is_renamed(data):
    renames = FN.migrate(data)
    for folder in FN.FOLDERS:
        files = list((data / folder).rglob("*.json"))
        assert files and all(uuid_file(f) for f in files), folder
    assert len(renames) == sum(1 for _ in renames) and not (data / FN.PLAN_FILE).exists()
    assert not any(uuid_file(f) for f in (data / "common").rglob("*.json"))  # records in shared files: untouched


def test_a_tournaments_sheets_and_stem_rounds_follow(data):
    cup = data / "tournaments" / "back_alley_cup.json"
    text = cup.read_text(encoding="utf-8").replace(
        '"rounds": ["tournament_duel", "tournament_duel"]', '"rounds": ["tournament_duel", "Tournament Duel"]'
    )
    cup.write_text(text, encoding="utf-8")
    renames = FN.migrate(data)
    new_cup = renamed(renames, cup)
    duel = renamed(renames, data / "scenarios" / "tournament_duel.json")
    aida = renamed(renames, data / "fighters" / "aida_grassi.json")
    got = json.loads(new_cup.read_text(encoding="utf-8"))
    assert got["rounds"] == [duel.stem, "Tournament Duel"]  # a round by name is left alone
    assert got["participants"][0]["sheet"] == f"fighters/{aida.name}"
    after = new_cup.read_text(encoding="utf-8")
    assert f'\n    {{"sheet": "fighters/{aida.name}"}},\n' in after.replace("\r\n", "\n")  # the layout kept
    rec = TN.load_tournament(new_cup, data / "scenarios")
    assert rec["rounds"] == [str(duel.resolve())] * 2 and rec["fighters"][0]["sheet"] == str(aida.resolve())


def settings_folder(data: Path, *sheets: str, **more) -> Path:
    """A fight folder under data/logs whose fight.settings lists these sheets of data/fighters (absolute)."""
    folder = data / "logs" / "2026-10-01_120000"
    folder.mkdir(parents=True)
    body = {
        "sheets": [os.path.abspath(data / "fighters" / s) for s in sheets],
        "sides": {},
        "lethal": {},
        "env": "",
        "auto": [],
        **more,
    }
    (folder / FIGHTFILES.SETTINGS).write_text(json.dumps(body, indent=2), encoding="utf-8")
    return folder


def test_resuming_a_migrated_fight(data, monkeypatch):
    """data-file-names, "Resuming a migrated fight"."""
    folder = settings_folder(
        data,
        "aida_grassi.json",
        "zoya_mitchell.json",
        map=os.path.abspath(data / "maps" / "bar.json"),
        scenario=os.path.abspath(data / "scenarios" / "death_match.json"),
        elsewhere=os.path.abspath(data.parent / "fighters" / "aida_grassi.json"),
    )
    renames = FN.migrate(data)
    saved = FIGHTFILES.load_settings(folder)
    aida = renamed(renames, data / "fighters" / "aida_grassi.json")
    assert saved["sheets"][0] == os.path.abspath(aida) and all(Path(s).is_file() for s in saved["sheets"])
    assert saved["map"] == os.path.abspath(renamed(renames, data / "maps" / "bar.json"))
    assert saved["scenario"] == os.path.abspath(renamed(renames, data / "scenarios" / "death_match.json"))
    raw = json.loads((folder / FIGHTFILES.SETTINGS).read_text(encoding="utf-8"))
    assert raw["elsewhere"] == os.path.abspath(data.parent / "fighters" / "aida_grassi.json")  # outside data: as is
    apps = []
    served_fights(monkeypatch, apps)  # the fight main() would serve, not started
    monkeypatch.setattr(sys, "argv", ["fight.py", "--resume", str(folder), "--no-log"])
    assert F.main() == 0
    assert [c["name"] for c in apps[0].chars] == ["Aida Grassi", "Zoya Mitchell"]


def test_a_tournament_state_follows(data):
    folder = data / "logs" / "2026-10-01_130000_tournament"
    folder.mkdir(parents=True)
    state = {
        "tournament": {
            "path": os.path.abspath(data / "tournaments" / "crew_cup.json"),
            "rounds": [os.path.abspath(data / "scenarios" / "tournament_teams.json")],
            "fighters": [{"sheet": os.path.abspath(data / "fighters" / "luz_avalos.json")}],
        },
        "stages": [{"scenario": {"map": "alley.json"}}],
    }
    (folder / "tournament.json").write_text(json.dumps(state, indent=2), encoding="utf-8")
    renames = FN.migrate(data)
    got = json.loads((folder / "tournament.json").read_text(encoding="utf-8"))
    assert got["tournament"]["path"] == os.path.abspath(renamed(renames, data / "tournaments" / "crew_cup.json"))
    assert Path(got["tournament"]["rounds"][0]).is_file() and Path(got["tournament"]["fighters"][0]["sheet"]).is_file()
    assert got["stages"][0]["scenario"]["map"] == renamed(renames, data / "maps" / "alley.json").name


def test_crlf_stays_crlf(data):
    sc = data / "scenarios" / "death_match.json"
    text = sc.read_bytes().decode("utf-8").replace("\r\n", "\n").replace("\n", "\r\n")
    sc.write_bytes(text.encode("utf-8"))
    renames = FN.migrate(data)
    out = renamed(renames, sc).read_bytes()
    assert b"\r\n" in out and out.count(b"\n") == out.count(b"\r\n")
    assert json.loads(out)["map"] == renamed(renames, data / "maps" / "pit_arena.json").name


def test_dry_run_writes_nothing(data, capsys):
    before = tree_bytes(data)
    assert FN.main(["--data", str(data), "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "fighters/aida_grassi.json -> fighters/" in out and "dry run" in out
    assert tree_bytes(data) == before


def test_a_second_run_changes_nothing(data, capsys):
    settings_folder(data, "aida_grassi.json")
    assert FN.main(["--data", str(data)]) == 0
    assert "maps/arena.json -> maps/" in capsys.readouterr().out
    after = tree_bytes(data)
    assert FN.main(["--data", str(data)]) == 0
    assert capsys.readouterr().out.strip() == "nothing to rename"
    assert tree_bytes(data) == after


def test_an_unfinished_migration_completes(data):
    """A crash after the links were written: the saved plan is taken again, and the renames finish."""
    plan = FN.plan(data)
    FN._save_plan(data, plan)  # as migrate() leaves it before it renames
    links = FN.Links(data, plan)
    for f, rounds in FN.link_files(data, data / "logs"):
        FN.rewrite_file(f, links, rounds=rounds)
    FN.migrate(data)
    assert all(new.exists() and not old.exists() for old, new in plan) and not (data / FN.PLAN_FILE).exists()
    sc = renamed(plan, data / "scenarios" / "dogs_in_the_alley.json")
    assert json.loads(sc.read_text(encoding="utf-8"))["map"] == renamed(plan, data / "maps" / "alley.json").name


def test_the_map_picker_leaves_uuid_file_names_out(tmp_path):
    maps = tmp_path / "maps"
    maps.mkdir()
    uuid_map = FN.new_path(maps)
    shutil.copy(paths.DATA / "maps" / "warehouse.json", uuid_map)
    shutil.copy(paths.DATA / "maps" / "warehouse.json", maps / "warehouse.json")
    assert (
        PF_SETUP.file_note(str(uuid_map), maps) == "" and PF_SETUP.file_note(str(maps / "warehouse.json"), maps) == "  warehouse.json"
    )
    entry = next(m for m in R.map_catalog(maps) if m["path"] == str(uuid_map))
    assert PF_SETUP.map_preview(entry, [], 60, 20, maps).plain.split("\n")[0] == "Warehouse  50x50"


def test_a_high_risk_rounds_stem_follows(data):
    cup = data / "tournaments" / "back_alley_cup.json"
    raw = json.loads(cup.read_text(encoding="utf-8"))
    raw["rounds"] = ["tournament_duel", {"scenario": "tournament_duel", "high_risk": True}]
    cup.write_text(json.dumps(raw, indent=2), encoding="utf-8")
    renames = FN.migrate(data)
    duel = renamed(renames, data / "scenarios" / "tournament_duel.json")
    got = json.loads(renamed(renames, cup).read_text(encoding="utf-8"))
    assert got["rounds"] == [duel.stem, {"scenario": duel.stem, "high_risk": True}]
