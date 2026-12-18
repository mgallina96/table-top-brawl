"""tests/select.py: the changed paths to the pytest selection, the markers it relies on, and the CI workflow."""

from __future__ import annotations

import importlib.util
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import pytest

from conftest import check_web_marker, sample

TESTS = Path(__file__).resolve().parent
ROOT = TESTS.parent
WORKFLOW = ROOT / ".github" / "workflows" / "tests.yml"

# loaded under its own name: as `select` it would stand in for the standard library's module
_spec = importlib.util.spec_from_file_location("select_rules", TESTS / "select.py")
S = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(S)

CORE = "not web and not slow"
WITH_WEB = f"({CORE}) or ((web) and not slow)"


# --------------------------------------------------------------------------- the spec's scenarios


def test_a_data_only_change_runs_the_core():
    """test-suite, "A data-only change": a scenario and a sheet changed: the core only."""
    assert S.select(["data/scenarios/death_match_copy.json", "data/fighters/aida_grassi.json"]) == set()
    assert S.expression(set()) == CORE


def test_an_editor_form_change_adds_web():
    """test-suite, "An editor form change": the editor's map form: the core plus `web`."""
    assert S.select(["src/fights/present/editor/maps.py"]) == {"web"}
    assert S.expression({"web"}) == WITH_WEB


def test_a_new_module_adds_web():
    """test-suite, "A new module": a new presenter module: the core plus `web`."""
    assert S.select(["src/fights/present/something_new.py"]) == {"web"}


def test_an_engine_change_runs_the_core():
    """test-suite, "An engine change": the rules' module: the core only."""
    assert S.select(["src/fights/engine/resolve.py"]) == set()


def test_the_client_adds_web():
    """test-suite, "The client": a Svelte file of the client: the core plus `web`."""
    assert S.select(["web/client/src/App.svelte"]) == {"web"}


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
        "src/fights/engine/ai.py",
        "src/fights/engine/rating.py",
        "src/fights/engine/steps/move.py",
        "src/fights/dmcli.py",
        "src/fights/__init__.py",
    ],
)
def test_paths_outside_the_screens_add_nothing(path):
    assert S.select([path]) == set()


@pytest.mark.parametrize(
    "path",
    [
        "pyproject.toml",
        "uv.lock",
        "tests/conftest.py",
        "tests/present.py",
        "tests/fixtures/data/maps/arena.json",
        "tests/test_web_fight.py",
        "tests/web_browser.py",
        "docs/manual/screenshots.py",
        "src/fights/web/host.py",
        "src/fights/present/fight/screen.py",
        "src/fights/fight.py",
        "src/fights/editor.py",
        "web/client/src/kit/Footer.svelte",
    ],
)
def test_what_the_browser_shows_adds_web(path):
    assert S.select([path]) == {"web"}


def test_paths_are_read_as_posix():
    assert S.select(["src\\fights\\present\\editor\\maps.py"]) == {"web"}
    assert S.select(["./src/fights/fight.py"]) == {"web"}


def test_groups_add_up():
    assert S.select(["src/fights/engine/ai.py", "src/fights/web/host.py", "docs/x.md"]) == {"web"}
    assert S.select([]) == set()


def test_the_expression_never_includes_slow():
    assert S.expression(set()) == CORE
    assert S.expression({"web"}) == WITH_WEB
    assert "and not slow" in S.expression({"web"})
    assert S.pytest_args({"web"}) == ["-n", "auto", "--dist", "worksteal", "-m", WITH_WEB]


# --------------------------------------------------------------------------- the table against the tree


def test_every_module_is_matched():
    """Every module in src/fights/ is matched by a rule: a new top-level module shows up here and is placed knowingly
    (an unmatched src/ path would add `web`, the safe default)."""
    for f in sorted((ROOT / "src" / "fights").rglob("*.py")):
        path = f.relative_to(ROOT).as_posix()
        assert any(S.fnmatchcase(path, glob) for glob, _ in S.RULES), f"{path}: add a rule to tests/select.py"


def _files_marked(marker: str) -> set[str]:
    return {
        f"tests/{f.name}"
        for f in TESTS.glob("test_*.py")
        if re.search(rf"\bmark\.{marker}\b", f.read_text(encoding="utf-8")) and f.name != "test_select.py"
    }


def test_the_web_test_files_select_web():
    """A test file with a browser test selects `web`, so a change to it runs it."""
    marked = _files_marked("web")
    assert marked
    for path in sorted(marked):
        if "zz_tmp" not in path:
            assert S.select([path]) == {"web"}, path


def test_the_markers():
    """test-suite: pyproject.toml declares `web` and `slow`, and no `tui_editor` or `tui_fight`."""
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    declared = re.findall(r'^\s*"(\w+):', text.split("markers = [", 1)[1].split("]", 1)[0], re.MULTILINE)
    assert declared == ["web", "slow"]


def test_an_old_marker_fails_collection(tmp_path):
    """test-suite, "An old marker": a test carrying @pytest.mark.tui_fight fails collection under --strict-markers,
    naming the marker (the project's own configuration)."""
    f = tmp_path / "test_old.py"
    f.write_text("import pytest\n\n\n@pytest.mark.tui_fight\ndef test_old():\n    pass\n", encoding="utf-8")
    args = [sys.executable, "-m", "pytest", str(f), "-p", "no:cacheprovider", "-q", "-c", str(ROOT / "pyproject.toml")]
    args += ["--confcutdir", str(tmp_path)]  # else it lists the shared temp folder, whose folders come and go
    out = subprocess.run(args, capture_output=True, text=True, cwd=ROOT, check=False)
    assert out.returncode != 0
    assert "'tui_fight' not found in `markers` configuration option" in out.stdout + out.stderr


def test_the_core_starts_no_browser():
    """test-suite, "The core": `-m "not web and not slow"` deselects every test that takes the `chromium` fixture,
    and keeps the engine, CLI, presenter, layout, data and manual tests."""
    args = [sys.executable, "-m", "pytest", "--collect-only", "-q", "-m", CORE, "-p", "no:randomly"]
    files = ["test_resolve.py", "test_cli.py", "test_presenters.py", "test_layout.py", "test_data.py"]
    files += ["test_manual.py", "test_web_client.py"]
    out = subprocess.run([*args, *files], capture_output=True, text=True, cwd=TESTS, check=True).stdout
    ids = [line for line in out.splitlines() if "::" in line]
    kept = {Path(line.split("::")[0]).name for line in ids}
    assert kept >= {f for f in files if f != "test_web_client.py"}
    for line in ids:
        assert "chromium" not in line, line
    every = subprocess.run(
        [sys.executable, "-m", "pytest", "--collect-only", "-q", "-m", "web", "test_web_client.py"],
        capture_output=True,
        text=True,
        cwd=TESTS,
        check=True,
    ).stdout
    browser = [line for line in every.splitlines() if "::" in line]
    assert browser and not set(browser) & set(ids)


SCREEN_GROUPS = 8  # web-app, "A browser smoke test per screen": the screen groups, each with a browser test


def smoke_tests() -> list[tuple[str, str]]:
    """docs/dev/testing.md's table of the browser smoke tests: (group, node id), one row per screen group."""
    text = (ROOT / "docs" / "dev" / "testing.md").read_text(encoding="utf-8")
    rows = re.findall(r"^\| ([^|`]+?) \| `(tests/test_\w+\.py)` \| `(test_\w+)` \|\s*$", text, re.MULTILINE)
    return [(group, f"{file}::{test}") for group, file, test in rows]


def test_every_group_has_one():
    """web-app, "Every group has one": docs/dev/testing.md names a browser test for each of the eight screen groups,
    and each is collected under `-m web`."""
    rows = smoke_tests()
    assert len({group for group, _ in rows}) == SCREEN_GROUPS, rows
    ids = [node for _, node in rows]
    args = [sys.executable, "-m", "pytest", "--collect-only", "-q", "-m", "web", "-p", "no:randomly", *ids]
    out = subprocess.run(args, capture_output=True, text=True, cwd=ROOT, check=False).stdout
    collected = {line.split("[")[0].replace("\\", "/") for line in out.splitlines() if "::" in line}
    assert set(ids) <= collected, sorted(set(ids) - collected)


# --------------------------------------------------------------------------- the workflow (tests.yml)


def _job(name: str) -> str:
    """The text of the workflow's job `name`: from its line to the next job's."""
    text = WORKFLOW.read_text(encoding="utf-8").replace("\r\n", "\n")
    jobs = text.split("\njobs:\n", 1)[1]
    parts = re.split(r"\n  (?=[a-z]+:\n)", "\n" + jobs)
    return next(p for p in parts if p.startswith(f"{name}:\n"))


def test_a_docs_only_pull_request_runs_the_core():
    """test-suite, "A docs-only pull request": a `ci` PR runs tests/select.py's selection for its paths, which for a
    manual page is the core, with no web and no slow test."""
    job = _job("pytest")
    assert "contains(github.event.pull_request.labels.*.name, 'ci')" in job
    assert 'uv run python tests/select.py --base "$BASE" --run' in job
    assert S.pytest_args(S.select(["docs/manual/playing.md"])) == ["-n", "auto", "--dist", "worksteal", "-m", CORE]


def test_a_pull_request_without_a_label_runs_only_lint():
    """test-suite, "A pull request without a label": the test job asks for `ci` or `full-tests`; lint runs on every
    PR and never blocks."""
    head = _job("pytest").split("runs-on:", 1)[0]
    assert "github.event_name == 'pull_request'" in head and "'full-tests')" in head
    lint = _job("lint")
    assert "github.event_name != 'schedule'" in lint and "continue-on-error: true" in lint


def test_after_the_merge_nothing_runs_on_main():
    """test-suite, "After the merge": the workflow has no `push` trigger, so a merge starts no test run."""
    on = WORKFLOW.read_text(encoding="utf-8").split("\njobs:", 1)[0]
    assert "push:" not in on and "pull_request:" in on and "schedule:" in on


def test_a_night_with_changes_runs_the_full_suite():
    """test-suite, "A night with changes": the nightly job installs Chromium and runs the full suite, every marker."""
    job = _job("full")
    assert "uv run playwright install --with-deps chromium" in job
    assert "uv run pytest -n auto --dist worksteal --full" in job
    assert "uv run playwright install --with-deps chromium" in _job("pytest")  # the PR job's web tests run too


def test_a_quiet_night_skips():
    """test-suite, "A quiet night": the nightly job compares main's head with the last scheduled run's and skips
    every later step when they match, saying so."""
    job = _job("full")
    assert 'if [ "$last" = "$GITHUB_SHA" ]' in job and "no tests run" in job and "skip=true" in job
    steps = job.split("- name: ")[2:]
    assert steps and all("steps.changed.outputs.skip != 'true'" in s for s in steps)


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
    assert S.select(paths) == {"web"}  # a deleted path counts like a changed one


def test_the_command_line(tmp_path, monkeypatch, capsys):
    assert S.main(["--paths", "src/fights/fight.py", "data/x.json", "--print"]) == 0
    assert capsys.readouterr().out.strip() == f"-n auto --dist worksteal -m '{WITH_WEB}'"
    monkeypatch.chdir(_repo(tmp_path))
    assert S.main(["--base", "base", "--print", "--full"]) == 0
    assert capsys.readouterr().out.strip() == f"-n auto --dist worksteal -m '{WITH_WEB}' --full"
    assert S.main(["--paths", "docs/a.md"]) == 0
    out = capsys.readouterr().out
    assert "the core" in out and "web" not in out.splitlines()[0]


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
    assert "((web) and not slow)" in out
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


def test_a_browser_test_without_the_marker_fails():
    """test-suite, "A new editor test without the marker" and web-app, "A browser test without the marker": a test that
    takes the `chromium` fixture and carries no `web` fails naming the marker; with it, it runs."""
    with pytest.raises(pytest.fail.Exception, match="uses the chromium fixture: mark it web"):
        check_web_marker(_Node(), ["tmp_path", "chromium"])
    check_web_marker(_Node("web"), ["chromium"])
    check_web_marker(_Node(), ["tmp_path"])


def test_the_guard_runs_before_the_browser(tmp_path):
    """Through pytest itself: an unmarked editor test on the `chromium` fixture fails naming `web`, before any browser
    is launched (the fixture that launches it is never reached)."""
    f = tmp_path / "test_unmarked.py"
    f.write_text("def test_the_editor(chromium):\n    raise AssertionError('reached')\n", encoding="utf-8")
    conftest = (TESTS / "conftest.py").read_text(encoding="utf-8")
    (tmp_path / "conftest.py").write_text(conftest, encoding="utf-8")
    env = {**os.environ, "PYTHONPATH": str(TESTS)}
    args = [sys.executable, "-m", "pytest", str(f), "-p", "no:cacheprovider", "-q", "-c", str(ROOT / "pyproject.toml")]
    out = subprocess.run(args, capture_output=True, text=True, cwd=tmp_path, env=env, check=False)
    assert out.returncode == 1, out.stdout + out.stderr
    assert "mark it web" in out.stdout and "reached" not in out.stdout


class _Node:
    def __init__(self, *markers):
        self.markers = set(markers)

    def get_closest_marker(self, name):
        return name if name in self.markers else None


def test_the_sample():
    items = [("a", 1), ("a", 2), ("b", 3), ("a", 4), ("c", 5), ("b", 6), ("a", 7)]
    assert sample(items, key=lambda x: x[0]) == [("a", 1), ("b", 3), ("c", 5), ("a", 7)]
    assert sample(items, key=lambda x: x[0], full=True) == items
    assert sample(items[:2], key=lambda x: x[0]) == items[:2]
    assert sample([], key=lambda x: x) == []
