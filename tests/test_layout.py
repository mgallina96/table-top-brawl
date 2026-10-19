"""The repository's layout (reorganize-repo-layout): data under data/, the engine in engine/ (no Textual), the map
widget in ui/, every default location from engine/paths.py, and the engine's command lines run as modules."""

from __future__ import annotations

import json
import subprocess
import sys

import pytest

import editor as E
import fight as F
from engine import balance as B
from engine import paths
from engine import resolve as R
from engine import tilesets as T

ENGINE = ("resolve", "ai", "rating", "balance", "schema", "vocab", "tilesets", "objectives", "paths")


def run(*args, **kw) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, *args], capture_output=True, text=True, cwd=paths.ROOT, timeout=120, **kw)


def test_engine_imports_no_textual():
    """Importing every engine module (in a fresh interpreter) loads no Textual module: the UI lives in ui/ and the
    two apps."""
    code = ("import sys; " + "; ".join(f"import engine.{m}" for m in ENGINE)
            + "; print(sorted(m for m in sys.modules if m == 'textual' or m.startswith('textual.')))")
    out = run("-c", code)
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == "[]"


FOLDERS = ("DATA", "COMMON", "COMMON_ACTIONS", "COMMON_OBJECTS", "COMMON_CREATURES", "FIGHTERS", "MAPS", "SCENARIOS",
           "TILES", "SKILL")


@pytest.mark.parametrize("name", FOLDERS)
def test_paths_folders_exist(name):
    folder = getattr(paths, name)
    assert folder.is_dir() and folder.is_relative_to(paths.ROOT), folder


def test_paths_root_is_the_repository():
    assert (paths.ROOT / "fight.py").is_file() and (paths.ROOT / "editor.py").is_file()
    assert paths.LOGS == paths.DATA / "logs" and paths.DATA == paths.ROOT / "data"


def test_defaults_come_from_paths():
    """Every default location is under the repository root and none under engine/ or ui/ (a path still built from
    a module's own folder would land there). conftest points R.CLI_FIGHT and fight.LOG_DIR into tmp_path, so
    those two are checked against paths directly."""
    defaults = {"R.COMMON_PATH": R.COMMON_PATH, "R.COMMON_OBJECTS_PATH": R.COMMON_OBJECTS_PATH,
                "R.COMMON_CREATURES_PATH": R.COMMON_CREATURES_PATH, "R.MAPS_PATH": R.MAPS_PATH,
                "R.SCENARIOS_PATH": R.SCENARIOS_PATH, "TILES_PATH": T.TILES_PATH, "B.BUILDER_PATH": B.BUILDER_PATH,
                "fight.FIGHTERS_PATH": F.FIGHTERS_PATH, "editor.FIGHTERS_PATH": E.FIGHTERS_PATH,
                "editor.MIRROR_PATH": E.MIRROR_PATH}
    for name, p in defaults.items():
        assert p.exists(), name
        assert p.is_relative_to(paths.ROOT), name
        assert not p.is_relative_to(paths.ROOT / "engine") and not p.is_relative_to(paths.ROOT / "ui"), name
    assert not hasattr(R, "HERE")
    out = run("-c", "import fight, engine.resolve as R; print(fight.LOG_DIR); print(R.CLI_FIGHT)")
    assert out.returncode == 0, out.stderr
    assert out.stdout.split("\n")[:2] == [str(paths.LOGS), str(paths.LOGS / "cli")]


def test_scenario_paths_resolve_under_data(tmp_path):
    """A scenario names its map by file name and its presets as fighters/<name>.json: both resolve under data/,
    wherever the scenario file is."""
    alley = R.load_scenario(paths.SCENARIOS / "dogs_in_the_alley.json")
    assert json.loads((paths.SCENARIOS / "dogs_in_the_alley.json").read_text(encoding="utf-8"))["map"] == "alley.json"
    assert alley["map_path"] == str((paths.MAPS / "alley.json").resolve())
    sc = tmp_path / "elsewhere" / "s.json"
    sc.parent.mkdir()
    sc.write_text(json.dumps({"name": "S", "map": "alley.json",
                              "fighters": [{"sheet": "fighters/aida_grassi.json", "at": [1, 1]}]}), encoding="utf-8")
    loaded = R.load_scenario(sc)
    assert loaded["fighters"][0]["sheet"] == str((paths.FIGHTERS / "aida_grassi.json").resolve())
    assert loaded["map_path"] == str((paths.MAPS / "alley.json").resolve())
    assert R.resolve_scenario_path("data/fighters/aida_grassi.json", None, R.scenario_sheet_bases()) \
        == (paths.FIGHTERS / "aida_grassi.json").resolve()  # a path from the root still works


@pytest.mark.parametrize("module", ["engine.resolve", "engine.rating", "engine.balance"])
def test_command_lines_run_as_modules(module):
    out = run("-m", module, "--help")
    assert out.returncode == 0, out.stderr
    assert "usage:" in out.stdout
