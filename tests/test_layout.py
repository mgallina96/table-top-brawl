"""The project's layout (src-layout-and-lint): all the program's Python in the package `fights` under src/, installed
by `uv sync` with its entry points; the engine in fights.engine (no Textual), the shared Textual code in fights.ui;
every default location from fights/engine/paths.py, under data/ and never under src/."""

from __future__ import annotations

import ast
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from fights import editor as E
from fights import fight as F
from fights.engine import balance as B
from fights.engine import paths
from fights.engine import resolve as R
from fights.engine import tilesets as T

ENGINE = (
    "resolve",
    "ai",
    "rating",
    "balance",
    "schema",
    "vocab",
    "tilesets",
    "objectives",
    "paths",
    "state",
    "session",
    "events",
    "narration",
    "expect",
)
# the only module state the engine keeps: caches and counters (a fight's state lives in a FightState, not here)
GLOBALS = {
    "balance.py": {"_BUILDER", "_FEATURE_TAGS"},
    "pickproc.py": {"_SHARED", "_FAILED"},
    "playpool.py": {"_SHARED", "_FAILED"},
    "resolve.py": {"path_searches", "path_cells"},
}
PACKAGE = paths.ROOT / "src" / "fights"
BIN = Path(sys.executable).parent  # the venv's scripts folder: where uv sync installs the entry points


def run(*args, **kw) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, *args], capture_output=True, text=True, cwd=paths.ROOT, timeout=120, **kw)


def entry(name: str, *args) -> subprocess.CompletedProcess:
    exe = shutil.which(name, path=str(BIN))
    assert exe, f"entry point {name} isn't installed in {BIN}: run uv sync"
    return subprocess.run([exe, *args], capture_output=True, text=True, cwd=paths.ROOT, timeout=300)


def test_engine_imports_no_textual():
    """Importing every engine module (in a fresh interpreter) loads no Textual module: the UI lives in fights.ui and
    the two apps."""
    code = (
        "import sys; "
        + "; ".join(f"import fights.engine.{m}" for m in ENGINE)
        + "; print(sorted(m for m in sys.modules if m == 'textual' or m.startswith('textual.')))"
    )
    out = run("-c", code)
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == "[]"


def test_the_engine_keeps_no_fight_in_module_state():
    """No `global` statement in src/fights/engine/ but the caches and counters listed above: the ground, the traps,
    the fighters' statuses and the rest of a fight are values (FightState), never module variables."""
    found = {}
    for path in sorted((PACKAGE / "engine").glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        names = {n for node in ast.walk(tree) if isinstance(node, ast.Global) for n in node.names}
        if names:
            found[path.name] = names
    assert found == GLOBALS


def imported_names(path: Path, root: Path = PACKAGE.parent) -> set[str]:
    """Every module name an import in the file can bind, fully qualified: `import a.b` gives a.b, `from a.b import c`
    gives a.b and a.b.c (c may be a module), a relative import is resolved against the file's package (its path from
    `root`, the folder holding the package)."""
    package = ".".join(path.relative_to(root).with_suffix("").parts[:-1])
    names = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names.update(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ""
            if node.level:
                parent = package.rsplit(".", node.level - 1)[0] if node.level > 1 else package
                base = f"{parent}.{base}" if base else parent
            names.add(base)
            names.update(f"{base}.{a.name}" for a in node.names)
    return names


@pytest.mark.parametrize(("area", "other"), [("editor", "fight"), ("fight", "editor")])
def test_the_apps_areas_do_not_import_each_other(area, other):
    """No module under src/fights/ui/<area>/ imports the other app's areas (fights.ui.<other> or anything under it) or
    the other app (fights.<other>). Every import counts wherever it is: at the top, inside a function (a lazy import)
    or under `if TYPE_CHECKING:` (a type-only import still ties the packages together); `from fights.ui import fight`
    and relative imports are resolved to the module they name. Shared code goes in fights.ui (mapview, ticks) or the
    engine."""
    banned = (f"fights.ui.{other}", f"fights.{other}")
    found = sorted(
        f"{f.relative_to(PACKAGE)}: {name}"
        for f in (PACKAGE / "ui" / area).rglob("*.py")
        for name in imported_names(f)
        if any(name == b or name.startswith(b + ".") for b in banned)
    )
    assert found == []


def test_the_web_package_never_imports_textual():
    """fights.web (the web host, the server, the replay program and spans) imports no Textual module itself, lazily or
    under TYPE_CHECKING either; the replay may import fights.ui.mapview and fights.ui.fight.roster for their drawing
    functions, which still sit beside Textual widgets until web-mapview and web-fight. theme.py, the build-time tool
    that asks Textual for its theme's variables, is the one exception."""
    found = sorted(
        f"{f.relative_to(PACKAGE)}: {name}"
        for f in (PACKAGE / "web").rglob("*.py")
        if f.name != "theme.py"
        for name in imported_names(f)
        if name == "textual" or name.startswith("textual.")
    )
    assert found == []


def test_the_web_package_imports_nothing_of_fights_ui():
    """fights.web imports nothing of fights.ui (web-fight): the replay viewer reads the fight screen's layout, roster,
    panels and words from fights.present.fight. theme.py, the build-time tool, is the one exception."""
    found = sorted(
        f"{f.relative_to(PACKAGE)}: {name}"
        for f in (PACKAGE / "web").rglob("*.py")
        if f.name != "theme.py"
        for name in imported_names(f)
        if name == "fights.ui" or name.startswith("fights.ui.")
    )
    assert found == []


def test_the_fights_setup_is_under_the_presenters_rule():
    """fights.present.fight and fights.present.scenario (the fight's setup, its words, layout, keys and roster) are
    checked as every presenter module is, and hold no banned import."""
    for module in (
        "fight/setup.py",
        "fight/text.py",
        "fight/layout.py",
        "fight/keys.py",
        "fight/roster.py",
        "scenario.py",
    ):
        assert (PACKAGE / "present" / module).is_file()
    assert not [m for m in present_imports() if m.startswith(("fights.present.fight", "fights.present.scenario"))]


PRESENT_BANNED = ("textual", "fights.ui", "fights.web", "fights.fight", "fights.editor")  # they load Textual, or host


def present_imports(root: Path = PACKAGE.parent) -> list[str]:
    """Every import of a banned module (Textual, fights.ui, fights.web) in fights/present/ under `root`: "module:
    name", lazy and TYPE_CHECKING imports included."""
    folder = root / "fights" / "present"
    return sorted(
        f"{'.'.join(f.relative_to(root).with_suffix('').parts)}: {name}"
        for f in folder.rglob("*.py")
        for name in imported_names(f, root)
        if any(name == b or name.startswith(b + ".") for b in PRESENT_BANNED)
    )


def test_presenters_import_neither_textual_nor_the_hosts():
    """fights.present (the presenters, the kit, the start menu's screens) imports neither Textual, nor fights.ui, nor
    fights.web: the hosts import it, never the other way round."""
    assert present_imports() == []


def test_a_presenter_that_imports_textual(tmp_path):
    """The check names the module that imports Textual (a lazy import counts)."""
    folder = tmp_path / "fights" / "present" / "start"
    folder.mkdir(parents=True)
    (folder / "ok.py").write_text("from fights.present import kit as K\n", encoding="utf-8")
    (folder / "bad.py").write_text("def f():\n    from textual.widgets import Static\n", encoding="utf-8")
    assert present_imports(tmp_path) == [
        "fights.present.start.bad: textual.widgets",
        "fights.present.start.bad: textual.widgets.Static",
    ]


def test_the_map_is_under_the_presenters_rule(tmp_path):
    """fights.present.map (the map's drawing, MapState) is checked as every presenter module is: a module of it that
    imports the Textual widget fails, and the real package imports none."""
    assert (PACKAGE / "present" / "map" / "state.py").is_file()
    folder = tmp_path / "fights" / "present" / "map"
    folder.mkdir(parents=True)
    (folder / "bad.py").write_text("from fights.ui.mapview import MapView\n", encoding="utf-8")
    assert present_imports(tmp_path) == [
        "fights.present.map.bad: fights.ui.mapview",
        "fights.present.map.bad: fights.ui.mapview.MapView",
    ]
    assert not [m for m in present_imports() if m.startswith("fights.present.map")]


def test_the_web_host_imports_no_textual_app():
    """fights.web.host (the web host) imports neither Textual nor the apps nor the replay (which draws with the fight
    screen's Textual-side functions): a web start menu loads no Textual (tests/test_web_shell.py's fresh interpreter
    checks the whole chain)."""
    banned = ("textual", "fights.ui", "fights.fight", "fights.editor", "fights.web.replay", "fights.web.server")
    found = sorted(
        name
        for name in imported_names(PACKAGE / "web" / "host.py")
        if any(name == b or name.startswith(b + ".") for b in banned)
    )
    assert found == []


def test_the_engine_imports_no_presenter():
    """The engine imports nothing of fights.present: presenters sit above it, as the apps do."""
    found = sorted(
        f"{f.name}: {name}"
        for f in (PACKAGE / "engine").rglob("*.py")
        for name in imported_names(f)
        if name == "fights.present" or name.startswith("fights.present.")
    )
    assert found == []


def test_no_test_waits_real_time():
    """No test waits a set time (a pause with a number of seconds): an app's timers go through tests/tui.py's
    ManualTimers, and "nothing happened" is asserted on the state that rules it out, so how fast the machine is
    decides nothing."""
    timed = re.compile(r"pilot\.pause\(\s*[0-9.]")
    found = [
        f"{f.name}:{n}"
        for f in sorted((paths.ROOT / "tests").glob("*.py"))
        for n, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1)
        if timed.search(line)
    ]
    assert found == []


RAW_TICKS = ("Checkbox(", "SelectionList(", "SelectionList[", "RadioButton(", "RadioSet(")


def test_ticks_are_drawn_as_brackets():
    """Every checkbox and selection list is fights.ui.ticks's Tick / TickList ([x] / [ ]): Textual's own draw an X that
    is always there, on or off, and only recolour it. fights.present and fights.web are left out: the kit's
    SelectionList is plain data (it imports no Textual), drawn as a TickList by the adapter and as a list of
    `[x]` / `[ ]` rows by the web client."""
    raw = [
        f"{f.relative_to(PACKAGE)}: {s}"
        for f in sorted(PACKAGE.rglob("*.py"))
        if f.name != "ticks.py" and not {"present", "web"} & set(f.relative_to(PACKAGE).parts)
        for s in RAW_TICKS
        if s in f.read_text(encoding="utf-8").replace("class Tick(Checkbox)", "")
    ]
    assert raw == []


FOLDERS = (
    "DATA",
    "COMMON",
    "COMMON_ACTIONS",
    "COMMON_OBJECTS",
    "COMMON_CREATURES",
    "FIGHTERS",
    "MAPS",
    "SCENARIOS",
    "TILES",
    "SKILL",
)


@pytest.mark.parametrize("name", FOLDERS)
def test_paths_folders_exist(name):
    folder = getattr(paths, name)
    assert folder.is_dir() and folder.is_relative_to(paths.ROOT), folder
    assert not folder.is_relative_to(paths.ROOT / "src"), folder


def test_paths_root_is_the_project_folder():
    assert (paths.ROOT / "pyproject.toml").is_file() and (paths.ROOT / "data").is_dir()
    assert paths.LOGS == paths.SAVES and paths.SHIPPED == paths.ROOT / "data"
    assert paths.saves_root({"FIGHTS_DATA": str(paths.DATA)}) == paths.DATA / "logs"  # conftest's own root aside


def test_the_tests_read_the_fixtures():
    """conftest sets FIGHTS_DATA before fights is imported: every default location is under tests/fixtures/data/,
    never under the shipped data/ (tests-independent-of-data)."""
    fixtures = paths.ROOT / "tests" / "fixtures" / "data"
    assert paths.DATA == fixtures.resolve()
    for name in FOLDERS[:-1]:  # all but SKILL, which isn't data
        assert getattr(paths, name).is_relative_to(paths.DATA), name
        assert not getattr(paths, name).is_relative_to(paths.SHIPPED), name
    for p in (
        R.COMMON_PATH,
        R.COMMON_OBJECTS_PATH,
        R.COMMON_CREATURES_PATH,
        R.MAPS_PATH,
        R.SCENARIOS_PATH,
        T.TILES_PATH,
        F.FIGHTERS_PATH,
        E.FIGHTERS_PATH,
    ):
        assert Path(p).is_relative_to(paths.DATA), p


def test_without_the_variable_the_defaults_are_the_shipped_data():
    """With FIGHTS_DATA unset (a fresh interpreter), every default location is under the project's data/.

    The saves aren't data: their root is FIGHTS_SAVES (conftest's, here), checked by tests/test_saverepo.py.
    """
    code = (
        "import json; from fights.engine import paths, resolve as R; from fights import fight as F; "
        "print(json.dumps([str(p) for p in (paths.DATA, paths.FIGHTERS, paths.MAPS, paths.SCENARIOS, paths.TILES, "
        "paths.COMMON_ACTIONS, R.COMMON_PATH, R.MAPS_PATH, R.SCENARIOS_PATH)]))"
    )
    env = {k: v for k, v in os.environ.items() if k != "FIGHTS_DATA"}
    out = run("-c", code, env=env)
    assert out.returncode == 0, out.stderr
    found = [Path(p) for p in json.loads(out.stdout)]
    assert found[0] == paths.ROOT / "data"
    assert all(p.is_relative_to(paths.ROOT / "data") for p in found), found


def test_an_unknown_data_folder_is_refused(tmp_path):
    out = run("-c", "import fights.engine.paths", env={**os.environ, "FIGHTS_DATA": str(tmp_path / "nowhere")})
    assert out.returncode != 0 and "no data folder" in out.stderr and "FIGHTS_DATA" in out.stderr


def test_the_entry_points_read_the_fixtures(tmp_path):
    """A subprocess inherits FIGHTS_DATA: `fights-resolve status fighters/a.json fighters/b.json`, run from the data
    folder, reads the fixtures' sheets, and its defaults are the fixtures."""
    exe = shutil.which("fights-resolve", path=str(BIN))
    assert exe, "run uv sync"
    out = subprocess.run(
        [exe, "--fight", str(tmp_path / "f"), "status", "fighters/aida_grassi.json", "fighters/zoie_ross.json"],
        capture_output=True,
        text=True,
        cwd=paths.DATA,
        timeout=300,
    )
    assert out.returncode == 0, out.stderr
    assert "Aida" in out.stdout
    shown = run("-c", "from fights.engine import resolve as R; print(R.COMMON_PATH)")
    assert Path(shown.stdout.strip()) == paths.DATA / "common" / "actions"


def test_nothing_left_at_the_root():
    """No Python module of the program at the project folder's root; src/fights/ holds the apps, engine/ and ui/."""
    assert not sorted(p.name for p in paths.ROOT.glob("*.py"))
    assert (PACKAGE / "__init__.py").is_file()
    assert (PACKAGE / "fight.py").is_file() and (PACKAGE / "editor.py").is_file()
    assert (PACKAGE / "engine" / "__init__.py").is_file() and (PACKAGE / "ui" / "__init__.py").is_file()
    assert (PACKAGE / "ui" / "editor" / "__init__.py").is_file() and (
        PACKAGE / "ui" / "fight" / "__init__.py"
    ).is_file()
    assert {f"{m}.py" for m in ENGINE} <= {p.name for p in (PACKAGE / "engine").glob("*.py")}
    assert not (paths.ROOT / "engine").exists() and not (paths.ROOT / "ui").exists()


def test_the_package_is_installed_from_src():
    """pytest imports the editable install (no pythonpath), from src/fights/."""
    import fights

    assert Path(fights.__file__).resolve().parent == PACKAGE.resolve()
    assert Path(R.__file__).resolve().parent == (PACKAGE / "engine").resolve()


def test_defaults_come_from_paths():
    """Every default location is under the project folder and none under src/ (a path still built from a module's
    own folder would land there). conftest points R.CLI_FIGHT and fight.LOG_DIR into tmp_path, so those two are
    checked against paths in a fresh interpreter."""
    defaults = {
        "R.COMMON_PATH": R.COMMON_PATH,
        "R.COMMON_OBJECTS_PATH": R.COMMON_OBJECTS_PATH,
        "R.COMMON_CREATURES_PATH": R.COMMON_CREATURES_PATH,
        "R.MAPS_PATH": R.MAPS_PATH,
        "R.SCENARIOS_PATH": R.SCENARIOS_PATH,
        "TILES_PATH": T.TILES_PATH,
        "B.BUILDER_PATH": B.BUILDER_PATH,
        "fight.FIGHTERS_PATH": F.FIGHTERS_PATH,
        "editor.FIGHTERS_PATH": E.FIGHTERS_PATH,
        "editor.MIRROR_PATH": E.MIRROR_PATH,
    }
    for name, p in defaults.items():
        assert p.exists(), name
        assert p.is_relative_to(paths.ROOT), name
        assert not Path(p).is_relative_to(paths.ROOT / "src"), name
    assert Path(R.COMMON_PATH) == paths.DATA / "common" / "actions"
    assert Path(R.MAPS_PATH) == paths.DATA / "maps" and Path(R.SCENARIOS_PATH) == paths.DATA / "scenarios"
    assert not hasattr(R, "HERE")
    out = run(
        "-c", "import fights.fight as fight, fights.engine.resolve as R; print(fight.LOG_DIR); print(R.CLI_FIGHT)"
    )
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
    sc.write_text(
        json.dumps(
            {"name": "S", "map": "alley.json", "fighters": [{"sheet": "fighters/aida_grassi.json", "at": [1, 1]}]}
        ),
        encoding="utf-8",
    )
    loaded = R.load_scenario(sc)
    assert loaded["fighters"][0]["sheet"] == str((paths.FIGHTERS / "aida_grassi.json").resolve())
    assert loaded["map_path"] == str((paths.MAPS / "alley.json").resolve())
    from_root = paths.DATA.relative_to(paths.ROOT) / "fighters" / "aida_grassi.json"  # tests/fixtures/data/...
    assert (
        R.resolve_scenario_path(from_root, None, R.scenario_sheet_bases())
        == (paths.FIGHTERS / "aida_grassi.json").resolve()
    )  # a path from the root still works


@pytest.mark.parametrize(
    "module",
    [
        "fights.engine.resolve",
        "fights.engine.rating",
        "fights.engine.balance",
        "fights.fight",
        "fights.editor",
        "fights.web",
    ],
)
def test_command_lines_run_as_modules(module):
    out = run("-m", module, "--help")
    assert out.returncode == 0, out.stderr
    assert "usage:" in out.stdout


@pytest.mark.parametrize(
    "name", ["fights-resolve", "fights-rating", "fights-balance", "fights-world", "fight", "editor", "fights-web"]
)
def test_entry_points_run(name):
    out = entry(name, "--help")
    assert out.returncode == 0, out.stderr
    assert "usage:" in out.stdout


def test_rating_entry_point_rates_a_baseline():
    out = entry("fights-rating", "--level", "5", "-n", "2")
    assert out.returncode == 0, out.stderr
    assert out.stdout.startswith("baseline 5")


def test_rating_workers_find_the_package():
    """The spawned rating workers import fights.engine.rating from the install: -j 2 rates as -j 1 does."""
    one = entry("fights-rating", "--level", "5", "-n", "4", "-j", "1")
    two = entry("fights-rating", "--level", "5", "-n", "4", "-j", "2")
    assert one.returncode == 0 and two.returncode == 0, one.stderr + two.stderr
    assert one.stdout == two.stdout


def test_module_and_entry_point_print_the_same(tmp_path):
    sheets = [str(paths.FIGHTERS / "aida_grassi.json"), str(paths.FIGHTERS / "zoie_ross.json")]
    by_entry = entry("fights-resolve", "--fight", str(tmp_path / "f"), "status", *sheets)
    by_module = run("-m", "fights.engine.resolve", "--fight", str(tmp_path / "f"), "status", *sheets)
    assert by_entry.returncode == 0, by_entry.stderr
    assert by_module.returncode == 0, by_module.stderr
    assert by_entry.stdout == by_module.stdout and "Aida" in by_entry.stdout


@pytest.mark.parametrize("args", [("-m", "engine.resolve", "--help"), ("fight.py", "--help")])
def test_the_old_commands_are_gone(args):
    """There is no engine package and no fight.py at the project folder's root any more."""
    out = run(*args)
    assert out.returncode != 0
