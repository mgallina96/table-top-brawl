"""tests/select.py: the changed paths to the pytest selection, and the markers it relies on."""

from __future__ import annotations

import importlib.util
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import pytest

from conftest import app_marker, check_app_marker, sample

TESTS = Path(__file__).resolve().parent
ROOT = TESTS.parent

# loaded under its own name: as `select` it would stand in for the standard library's module
_spec = importlib.util.spec_from_file_location("select_rules", TESTS / "select.py")
S = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(S)

CORE = "not tui_editor and not tui_fight and not slow"


# --------------------------------------------------------------------------- the spec's scenarios


def test_a_data_only_change_runs_the_core():
    assert S.select(["data/scenarios/death_match_copy.json", "data/fighters/aida_grassi.json"]) == set()
    assert S.expression(set()) == CORE


def test_an_editor_form_change_adds_the_editor_group():
    assert S.select(["src/fights/ui/editor/maps.py"]) == {"tui_editor"}


def test_an_engine_change_adds_the_fight_group():
    assert S.select(["src/fights/engine/resolve.py"]) == {"tui_fight"}


def test_a_new_module_adds_both_groups():
    assert S.select(["src/fights/ui/something_new.py"]) == {"tui_editor", "tui_fight"}


def test_a_docs_only_change_runs_the_core():
    assert S.select(["docs/manual/playing.md"]) == set()


@pytest.mark.parametrize(
    "path",
    [
        "data/maps/bar.json",
        "docs/dev/testing.md",
        "openspec/specs/test-suite/spec.md",
        ".claude/agents/change-implementer.md",
        "tests/test_resolve.py",
        "tests/select.py",
        "tests/test_select.py",
        "CLAUDE.md",
    ],
)
def test_paths_outside_the_ui_add_nothing(path):
    assert S.select([path]) == set()


@pytest.mark.parametrize(
    "path",
    [
        "pyproject.toml",
        "uv.lock",
        "tests/conftest.py",
        "tests/tui.py",
        "tests/fixtures/data/maps/arena.json",
        "src/fights/engine/schema.py",
        "src/fights/engine/vocab.py",
        "src/fights/engine/tilesets.py",
        "src/fights/engine/paths.py",
        "src/fights/engine/rating.py",
        "src/fights/__init__.py",
    ],
)
def test_shared_paths_add_both_groups(path):
    assert S.select([path]) == {"tui_editor", "tui_fight"}


@pytest.mark.parametrize(
    ("path", "groups"),
    [
        ("src/fights/editor.py", {"tui_editor"}),
        ("src/fights/engine/balance.py", {"tui_editor"}),
        ("tests/test_editor_records.py", {"tui_editor"}),
        ("src/fights/fight.py", {"tui_fight"}),
        ("src/fights/ui/mapview.py", {"tui_fight"}),
        ("src/fights/ui/fight/roster.py", {"tui_fight"}),
        ("src/fights/engine/ai.py", {"tui_fight"}),
        ("src/fights/engine/objectives.py", {"tui_fight"}),
        ("tests/test_fight.py", {"tui_fight"}),
    ],
)
def test_the_rules(path, groups):
    assert S.select([path]) == groups


def test_paths_are_read_as_posix():
    assert S.select(["src\\fights\\ui\\editor\\maps.py"]) == {"tui_editor"}
    assert S.select(["./src/fights/fight.py"]) == {"tui_fight"}


def test_groups_add_up():
    assert S.select(["src/fights/editor.py", "src/fights/fight.py", "docs/x.md"]) == {"tui_editor", "tui_fight"}
    assert S.select([]) == set()


def test_the_expression_never_includes_slow():
    for groups in (set(), {"tui_editor"}, {"tui_fight"}, {"tui_editor", "tui_fight"}):
        expr = S.expression(groups)
        assert expr.startswith(f"({CORE}) or (") or expr == CORE
        assert "and not slow" in expr
    assert S.expression({"tui_fight", "tui_editor"}) == f"({CORE}) or ((tui_editor or tui_fight) and not slow)"
    assert S.pytest_args({"tui_editor"}) == [
        "-n",
        "auto",
        "--dist",
        "worksteal",
        "-m",
        f"({CORE}) or ((tui_editor) and not slow)",
    ]


# --------------------------------------------------------------------------- the table against the tree


def test_every_module_is_matched_or_knowingly_left_to_the_default():
    """Every module in src/fights/ is matched by a rule, or is one of the modules that fall to the default (both
    groups) on purpose: a new module shows up here and is placed knowingly."""
    default = {
        "src/fights/__init__.py",
        "src/fights/engine/__init__.py",
        "src/fights/ui/__init__.py",
        "src/fights/engine/rating.py",
    }
    for f in sorted((ROOT / "src" / "fights").rglob("*.py")):
        path = f.relative_to(ROOT).as_posix()
        matched = any(S.fnmatchcase(path, glob) for glob, _ in S.RULES)
        assert matched or path in default, f"{path}: add a rule to tests/select.py, or to this list"
        assert S.select([path]), path  # every src/ path adds a UI group


def _files_marked(marker: str) -> set[str]:
    return {
        f"tests/{f.name}"
        for f in TESTS.glob("test_*.py")
        if re.search(rf"\bmark\.{marker}\b|['\"]{marker}['\"]", f.read_text(encoding="utf-8"))
        and f.name != "test_select.py"
    }


def test_the_fight_test_files_are_the_marked_ones():
    """A test file whose tests carry tui_fight selects tui_fight; one with no such test doesn't."""
    marked = _files_marked("tui_fight")
    assert marked
    for f in TESTS.glob("test_*.py"):
        path = f"tests/{f.name}"
        assert ("tui_fight" in S.select([path])) == (path in marked), path


def test_the_editor_test_files_select_the_editor():
    for path in _files_marked("tui_editor"):
        assert "tui_editor" in S.select([path]), path


# --------------------------------------------------------------------------- the changed paths


def _repo(tmp_path: Path) -> Path:
    def git(*args):
        subprocess.run(
            ["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=tmp_path, check=True, capture_output=True
        )

    git("init", "-q", "-b", "main")
    (tmp_path / "src" / "fights").mkdir(parents=True)
    (tmp_path / "src" / "fights" / "editor.py").write_text("x = 1\n")
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "a.md").write_text("a\n")
    git("add", ".")
    git("commit", "-q", "-m", "base")
    git("branch", "base")
    git("checkout", "-q", "-b", "work")
    git("rm", "-q", "src/fights/editor.py")
    git("commit", "-q", "-m", "delete")
    (tmp_path / "docs" / "a.md").write_text("b\n")  # uncommitted
    (tmp_path / "docs" / "new.md").write_text("n\n")  # untracked
    return tmp_path


def test_changed_paths_include_deleted_uncommitted_and_untracked(tmp_path, monkeypatch):
    monkeypatch.chdir(_repo(tmp_path))
    paths = S.changed("base")
    assert paths == ["docs/a.md", "docs/new.md", "src/fights/editor.py"]
    assert S.select(paths) == {"tui_editor"}  # a deleted path counts like a changed one


def test_the_command_line(tmp_path, monkeypatch, capsys):
    assert S.main(["--paths", "src/fights/fight.py", "data/x.json", "--print"]) == 0
    assert capsys.readouterr().out.strip() == (f"-n auto --dist worksteal -m '({CORE}) or ((tui_fight) and not slow)'")
    monkeypatch.chdir(_repo(tmp_path))
    assert S.main(["--base", "base", "--print", "--full"]) == 0
    assert capsys.readouterr().out.strip() == (
        f"-n auto --dist worksteal -m '({CORE}) or ((tui_editor) and not slow)' --full"
    )
    assert S.main(["--paths", "docs/a.md"]) == 0
    out = capsys.readouterr().out
    assert "the core" in out and "tui_" not in out.splitlines()[0]


def test_run_hands_the_selection_to_pytest(monkeypatch):
    calls = []
    monkeypatch.setattr(S, "run_pytest", lambda args, limit: calls.append((args, limit)) or 0)
    assert S.main(["--paths", "docs/a.md", "--run", "--full", "-x"]) == 0
    assert calls == [
        (
            [
                "-n",
                "auto",
                "--dist",
                "worksteal",
                "-m",
                CORE,
                "--full",
                "-x",
                "--durations=15",
                "--session-timeout=300",
            ],
            330,
        )
    ]


def test_a_run_over_the_budget_fails(capsys):
    assert S.budget(0, 120) == 0
    assert "2.0 min of 5 min" in capsys.readouterr().out
    assert S.budget(1, 120) == 1  # a failed run within the budget keeps its own status
    assert S.budget(0, S.BUDGET_S + 1) == S.OVER_BUDGET
    assert "EXCEEDED" in capsys.readouterr().out
    assert S.budget(2, S.BUDGET_S + 1) == S.OVER_BUDGET  # stopped by the session timeout: over budget, as a failure


def test_a_run_past_the_limit_is_killed(tmp_path):
    """The hard stop: a pytest still running at the limit is killed with its workers, and the run is over budget."""
    slow = tmp_path / "test_slow.py"
    slow.write_text("import time\n\n\ndef test_slow():\n    time.sleep(60)\n")
    start = time.monotonic()
    args = [str(slow), "-p", "no:cacheprovider", "-n", "2", "--rootdir", str(tmp_path), "-c", os.devnull, "-q"]
    assert S.run_pytest(args, 2) == S.OVER_BUDGET  # killed at 2 s: the slow test is still asleep
    assert time.monotonic() - start < 30


def test_the_script_runs_and_keeps_the_real_select():
    """As a script (tests/ first on sys.path) it prints the selection; imported as `select` it hands over the
    standard library's module, so asyncio still works."""
    out = subprocess.run(
        [sys.executable, str(TESTS / "select.py"), "--paths", "uv.lock", "--print"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    assert "tui_editor or tui_fight" in out
    code = "import select, asyncio; assert hasattr(select, 'select'), select; print('ok')"
    out = subprocess.run(
        [sys.executable, "-c", f"import sys; sys.path.insert(0, {str(TESTS)!r}); {code}"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    assert out.strip() == "ok"
    import select as stdlib_select

    assert hasattr(stdlib_select, "select")


# --------------------------------------------------------------------------- the marker guard and the sample


class _Node:
    def __init__(self, *markers):
        self.markers = set(markers)

    def get_closest_marker(self, name):
        return name if name in self.markers else None


def test_an_unmarked_editor_test_fails_naming_its_marker():
    from fights import editor as E
    from fights import fight as F

    class Sub(E.EditorApp):
        pass

    editor = E.EditorApp.__new__(Sub)
    with pytest.raises(pytest.fail.Exception, match="this test starts Sub: mark it tui_editor"):
        check_app_marker(_Node(), editor)
    with pytest.raises(pytest.fail.Exception, match="mark it tui_editor"):
        check_app_marker(_Node("tui_fight"), editor)
    check_app_marker(_Node("tui_editor"), editor)
    fight = F.FightApp.__new__(F.FightApp)
    assert app_marker(fight) == "tui_fight"
    with pytest.raises(pytest.fail.Exception, match="this test starts FightApp: mark it tui_fight"):
        check_app_marker(_Node("tui_editor"), fight)


def test_the_guard_wraps_run_test(tmp_path):
    """Through App.run_test() itself: unmarked, the call fails before any app starts."""
    from fights import editor as E

    app = E.EditorApp.__new__(E.EditorApp)
    with pytest.raises(pytest.fail.Exception, match="mark it tui_editor"):
        app.run_test()


@pytest.mark.tui_editor
def test_a_marked_editor_test_may_start_the_app():
    from fights import editor as E

    app = E.EditorApp.__new__(E.EditorApp)
    ctx = app.run_test()  # the context manager, not entered: no app starts
    assert hasattr(ctx, "__aenter__")


def test_the_sample():
    items = [("a", 1), ("a", 2), ("b", 3), ("a", 4), ("c", 5), ("b", 6), ("a", 7)]
    assert sample(items, key=lambda x: x[0]) == [("a", 1), ("b", 3), ("c", 5), ("a", 7)]
    assert sample(items, key=lambda x: x[0], full=True) == items
    assert sample(items[:2], key=lambda x: x[0]) == items[:2]
    assert sample([], key=lambda x: x) == []
