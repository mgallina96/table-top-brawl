"""tests/select.py: the changed paths to the pytest selection, the markers it relies on, and the CI workflow."""

from __future__ import annotations

import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import time
import types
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


def test_the_client_adds_web_and_its_own_tests():
    """test-suite, "The client": a Svelte file of the client: the core plus `web` and `client`, and `client` is never
    part of a pytest expression."""
    assert S.select(["web/client/src/App.svelte"]) == {"web", "client"}
    assert S.select(["tests/fixtures/data/portraits/jointed.json"]) == {"web", "client"}
    assert S.expression({"web", "client"}) == WITH_WEB
    assert S.expression({"client"}) == CORE


def test_an_unknown_base_selects_everything_but_slow(tmp_path, monkeypatch, capsys):
    """test-suite, "An unknown base": a commit that isn't in the repository (a first or a forced push)."""
    monkeypatch.chdir(_repo(tmp_path))
    for base in ("0" * 40, "origin/main"):
        assert S.changed(base) is None
        assert S.main(["--base", base, "--jobs"]) == 0
        run = json.loads(capsys.readouterr().out)
        assert {job["job"].split(":")[0] for job in run["tests"]} == {"core", "web"} and run["client"] is True
    assert S.main(["--base", "0" * 40, "--print"]) == 0
    assert WITH_WEB in capsys.readouterr().out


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


# --------------------------------------------------------------------------- the jobs of a run


def _collect(cwd: Path, *args: str) -> subprocess.Popen:
    """pytest started in `cwd`, collecting with `args`."""
    cmd = [sys.executable, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider", *args, "-n", "0"]
    return subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, cwd=cwd)


def _ids(run: subprocess.Popen) -> list[str]:
    out = run.communicate()[0]
    assert run.returncode == 0, out
    return [line for line in out.splitlines() if "::" in line]


def test_the_parts_make_the_whole(tmp_path):
    """test-suite, "The parts make the whole": the core's 4 jobs, as CI runs them, hold every core test of a few files
    exactly once, with recorded durations and without."""
    files = ["tests/test_dice.py", "tests/test_grid.py", "tests/test_manual.py"]  # the last has a `web` test
    whole = _ids(_collect(ROOT, "-m", CORE, *files))
    (tmp_path / "none.json").write_text("{}")
    # uneven, and unknown for one test in five
    times = {test: 0.01 * (i % 37) ** 2 for i, test in enumerate(whole) if i % 5}
    (tmp_path / "some.json").write_text(json.dumps(times))
    n = S.TIERS["core"].jobs
    for record in ("none.json", "some.json"):
        path = ["--durations-path", str(tmp_path / record)]
        runs = [_collect(ROOT, *S.job_args(f"core:{k}/{n}"), *path, *files) for k in range(1, n + 1)]
        parts = [_ids(run) for run in runs]
        assert all(parts)
        assert sorted(test for part in parts for test in part) == sorted(whole), record


def test_one_heavy_file_is_spread(tmp_path):
    """test-suite, "One heavy file": a file with over half of the tier's time has its tests in several jobs, and the
    jobs' times come out even."""
    body = "import pytest\n\npytestmark = pytest.mark.web\n\n\n@pytest.mark.parametrize('i', range(20))\n"
    for name in ("heavy", "light"):
        (tmp_path / f"test_{name}.py").write_text(f"{body}def test_it(i):\n    pass\n")
    (tmp_path / "pytest.ini").write_text("[pytest]\nmarkers = web\n    slow\n")
    times = {f"test_{name}.py::test_it[{i}]": s for name, s in (("heavy", 6.0), ("light", 2.0)) for i in range(20)}
    (tmp_path / "times.json").write_text(json.dumps(times))
    n = S.TIERS["web"].jobs
    path = ["--durations-path", "times.json"]
    parts = [_ids(run) for run in [_collect(tmp_path, *S.job_args(f"web:{k}/{n}"), *path) for k in range(1, n + 1)]]
    assert sum("heavy" in " ".join(part) for part in parts) > 1
    totals = [sum(times[test] for test in part) for part in parts]
    assert sum(totals) == sum(times.values()) and max(totals) - min(totals) <= 6.0


def test_a_job_repeated_by_hand(monkeypatch):
    """test-suite, "A job repeated by hand": `--job core:2/4 --run` runs that part, with the tier's workers."""
    calls = []
    monkeypatch.setattr(S, "run_pytest", lambda args, limit: calls.append((args, limit)) or 0)
    assert S.main(["--job", "core:2/4", "--run"]) == 0
    split = ["--splits", "4", "--group", "2", "--splitting-algorithm", "least_duration"]
    job = ["-n", S.TIERS["core"].workers, "--dist", "worksteal", "-m", CORE, *split]
    assert calls.pop() == ([*job, "--durations=15", "--session-timeout=300"], 330)
    assert S.main(["--job", "web:1/5", "--run", "--durations-path", "d.json", "--store-durations"]) == 0
    args = calls.pop()[0]
    assert args[:2] == ["-n", S.TIERS["web"].workers] and args[args.index("-m") + 1] == "web and not slow"
    assert args[args.index("--durations-path") + 1] == "d.json"
    assert {"--store-durations", "--clean-durations"} <= set(args)


@pytest.mark.parametrize("job", ["core", "core:0/4", "core:5/4", "core:a/4", "tui:1/2"])
def test_a_job_that_is_none(job, capsys):
    with pytest.raises(SystemExit):
        S.main(["--job", job, "--run"])
    assert "TIER:K/N" in capsys.readouterr().err


def test_the_jobs_stay_under_the_cap():
    """test-suite, "Too many jobs": a full run asks for at most 14 pytest jobs, and holds every tier."""
    assert S.MAX_JOBS == 14
    run = S.jobs((), full=True)
    assert len(run["tests"]) == sum(tier.jobs for tier in S.TIERS.values()) <= S.MAX_JOBS
    assert run["client"] is True
    assert {job["job"].split(":")[0] for job in run["tests"]} == {"core", "web", "slow"}
    assert [job["job"] for job in run["tests"] if job["web"]] == ["web:1/5", "web:2/5", "web:3/5", "web:4/5", "web:5/5"]


def test_the_durations_put_back_together(tmp_path, capsys):
    """test-suite: a full run refreshes the record: each job's new times, over the last ones; a job stopped early
    leaves the record as it was given, which must not undo the others' times."""
    last = {"a": 1.0, "b": 2.0, "gone": 3.0}
    assert S.merge_durations(last, [{"a": 1.5}, {"b": 2.5, "new": 4.0}, dict(last)]) == {
        "a": 1.5,
        "b": 2.5,
        "new": 4.0,
        "gone": 3.0,
    }
    files = [tmp_path / name for name in ("last.json", "one.json")]
    files[0].write_text("{}")
    files[1].write_text('{"a": 1.0}')
    assert S.main(["--merge-durations", *map(str, files)]) == 0
    assert json.loads(files[0].read_text()) == {"a": 1.0}


# --------------------------------------------------------------------------- the touched test files


def _runs(monkeypatch, status: int = 0) -> list[list[str]]:
    """The pytest runs main() starts from here on, none of them real, each ending with `status`."""
    calls: list[list[str]] = []
    monkeypatch.setattr(S, "run_pytest", lambda args, limit: calls.append(args) or status)
    return calls


def test_a_module_and_its_test_file(monkeypatch):
    """test-suite, "A module and its test file": the module's test file and the changed one run, without `slow`."""
    calls = _runs(monkeypatch)
    paths = ["--paths", "src/fights/engine/resolve.py", "tests/test_cli.py"]
    assert S.main([*paths, "--touched", "--run"]) == 0
    both = ["-m", "not slow", "tests/test_cli.py", "tests/test_resolve.py"]
    assert calls.pop()[:8] == ["-n", "auto", "--dist", "worksteal", *both]
    assert S.main([*paths, "--run", "--touched", "tests/test_dice.py"]) == 0  # one more, named
    assert calls.pop()[6:9] == ["tests/test_cli.py", "tests/test_dice.py", "tests/test_resolve.py"]


def test_nothing_touched(monkeypatch, capsys):
    """test-suite, "Nothing touched": a page of the docs: no test runs, the exit status is 0 and it says so. Neither
    does a deleted test file or a module without one."""
    calls = _runs(monkeypatch)
    for path in ("docs/dev/web.md", "tests/test_deleted_long_ago.py", "src/fights/engine/no_such_module.py"):
        assert S.main(["--paths", path, "--touched", "--run"]) == 0
        assert "nothing to run" in capsys.readouterr().out
    assert calls == []


def test_only_slow_tests_touched(monkeypatch, capsys):
    """pytest's "no tests ran" is a success for touched files that hold only `slow` tests, and nowhere else."""
    _runs(monkeypatch, S.NO_TESTS)
    assert S.main(["--paths", "tests/test_dice.py", "--touched", "--run"]) == 0
    assert "nothing to run" in capsys.readouterr().out
    assert S.main(["--paths", "tests/test_dice.py", "--touched", "--run", "-k", "typo"]) == S.NO_TESTS
    assert S.main(["--job", "core:1/4", "--run"]) == S.NO_TESTS


# --------------------------------------------------------------------------- the workflow (tests.yml)


def _workflow() -> str:
    return WORKFLOW.read_text(encoding="utf-8").replace("\r\n", "\n")


def _job(name: str) -> str:
    """The text of the workflow's job `name`: from its line to the next job's."""
    parts = re.split(r"\n  (?=[a-z]+:\n)", "\n" + _workflow().split("\njobs:\n", 1)[1])
    return next(p for p in parts if p.startswith(f"{name}:\n"))


def test_a_docs_only_pull_request_runs_the_core(capsys):
    """test-suite, "A docs-only pull request": `plan` asks tests/select.py for the jobs against the PR's base, which
    for a manual page are the core's alone, and the matrix runs what it answers."""
    plan = _job("plan")
    assert "python3 tests/select.py --jobs --base" in plan and "format('origin/{0}', github.base_ref)" in plan
    assert "include: ${{ fromJSON(needs.plan.outputs.tests) }}" in _job("tests")
    assert "needs.plan.outputs.client == 'true'" in _job("client")
    assert S.main(["--paths", "docs/manual/playing.md", "--jobs"]) == 0
    run = json.loads(capsys.readouterr().out)
    assert [job["name"] for job in run["tests"]] == ["core 1/4", "core 2/4", "core 3/4", "core 4/4"]
    assert run["client"] is False and not any(job["web"] for job in run["tests"])


def test_a_pull_request_without_a_label_runs_its_selection():
    """test-suite, "A pull request without a label": only a `labeled` event looks at a label's name; lint never
    blocks."""
    head = _job("plan").split("runs-on:", 1)[0]
    assert "github.event_name != 'pull_request' || github.event.action != 'labeled' ||" in head
    assert "types: [opened, synchronize, reopened, labeled]" in _workflow()
    assert "continue-on-error: true" in _job("lint")


def test_another_label_starts_and_cancels_nothing():
    """test-suite, "Another label": its run has a concurrency group of its own and skips `plan`, hence every test job
    and `pytest`, and lint too."""
    concurrency = _workflow().split("\nconcurrency:", 1)[1].split("\njobs:", 1)[0]
    rule = "github.event.action != 'labeled' || github.event.label.name == 'full-tests'"
    assert f"({rule}) && github.ref || github.run_id" in concurrency
    assert "github.event.label.name == 'full-tests'" in _job("plan").split("runs-on:", 1)[0]
    assert "github.event.label.name == 'full-tests'" in _job("lint").split("runs-on:", 1)[0]
    assert "needs.plan.result != 'skipped'" in _job("pytest").split("runs-on:", 1)[0]
    assert _workflow().count("concurrency:") == 1  # none on a job: it could cancel another run's


def test_after_the_merge_the_selection_runs_on_main():
    """test-suite, "After the merge": a push to main runs the selection against the commit main was at before."""
    assert "  push:\n    branches: [main]\n" in _workflow()
    assert "|| github.event.before }}" in _job("plan")


def test_two_quick_pushes_to_main_both_run():
    """test-suite, "Two quick pushes to main": outside a pull request the concurrency group is the run's own, and
    nothing is cancelled."""
    concurrency = _workflow().split("\nconcurrency:", 1)[1].split("\njobs:", 1)[0]
    assert "tests-${{ github.event_name == 'pull_request' &&" in concurrency and "|| github.run_id }}" in concurrency
    assert "cancel-in-progress: ${{ github.event_name == 'pull_request' }}" in concurrency


def test_a_night_with_changes_runs_the_full_suite():
    """test-suite, "A night with changes": the nightly run and a dispatch ask for the full jobs, the browser's in
    Chromium, and run them with --full."""
    plan, tests = _job("plan"), _job("tests")
    assert "github.event_name == 'schedule' || github.event_name == 'workflow_dispatch'" in plan
    assert "python3 tests/select.py --jobs --full" in plan
    assert "uv run playwright install --with-deps chromium" in tests and "args+=(--full)" in tests


def test_a_quiet_night_skips():
    """test-suite, "A quiet night": `plan` compares main's head with the last scheduled run's and, when they match,
    says so and skips its every later step and the test jobs."""
    plan = _job("plan")
    assert 'if [ "$last" = "$GITHUB_SHA" ]' in plan and "no tests run" in plan and "quiet=true" in plan
    steps = plan.split("\n    steps:\n", 1)[1].split("\n\n")[1:]
    assert steps and all("steps.changed.outputs.quiet != 'true'" in s for s in steps)
    assert "if: needs.plan.outputs.quiet != 'true'" in _job("tests")


def test_every_job_gets_the_same_record():
    """test-suite, "A run's tests are split into even parallel jobs": the durations reach the jobs as the run's
    artifact, only `plan` reads the cache, only a full run on main writes it, and one failure stops no other job."""
    restores = [name for name in ("plan", "tests", "client", "pytest", "durations") if "cache/restore" in _job(name)]
    assert restores == ["plan"] and "test-durations" not in _job("tests").split("download-artifact")[0]
    assert "fail-fast: false" in _job("tests")
    head = _job("durations").split("runs-on:", 1)[0]
    assert "needs.plan.outputs.full == 'true' && github.ref == 'refs/heads/main'" in head


def _gate(tmp_path: Path, **results: str) -> tuple[int, str]:
    """The `pytest` job's own script, run on the other jobs' `results`: its exit status and what it printed.

    `gh` is a stand-in that names one failed job, or fails like GitHub's when NO_API is given."""
    script = _job("pytest").split("        run: |\n", 1)[1]
    gh = tmp_path / "gh"
    gh.write_text('#!/bin/sh\n[ -z "$NO_API" ] || exit 1\necho "web 3/5"\n')
    gh.chmod(0o755)
    passed = {"PLAN": "success", "QUIET": "", "TESTS": "success", "CLIENT_WANTED": "true", "CLIENT": "success"}
    env = {**os.environ, "PATH": f"{tmp_path}{os.pathsep}{os.environ['PATH']}", **passed, **results}
    env |= {"GITHUB_STEP_SUMMARY": str(tmp_path / "summary.md"), "GITHUB_REPOSITORY": "o/r"}
    env |= {"GITHUB_RUN_ID": "1", "GITHUB_RUN_ATTEMPT": "1"}
    cmd = ["bash", "-e", "-c", re.sub(r"(?m)^ {10}", "", script)]
    out = subprocess.run(cmd, capture_output=True, text=True, env=env, check=False)
    return out.returncode, out.stdout + out.stderr


needs_bash = pytest.mark.skipif(shutil.which("bash") is None or os.name != "posix", reason="the runners' shell")


@needs_bash
def test_one_part_fails(tmp_path):
    """test-suite, "One part fails": one web job of 5 fails: the gate fails and names it, even when GitHub can't say
    which."""
    status, out = _gate(tmp_path, TESTS="failure")
    assert status == 1 and "web 3/5" in out
    status, out = _gate(tmp_path, TESTS="failure", NO_API="1")
    assert status == 1 and "tests (failure)" in out


@needs_bash
def test_the_jobs_could_not_be_chosen(tmp_path):
    """test-suite, "The jobs couldn't be chosen": `plan` failed, so the others were skipped: the gate runs and fails."""
    head = _job("pytest").split("runs-on:", 1)[0]
    assert "needs: [plan, tests, client]" in head and "!cancelled()" in head
    nothing = {"TESTS": "skipped", "CLIENT_WANTED": "", "CLIENT": "skipped"}
    status, out = _gate(tmp_path, PLAN="failure", **nothing)
    assert status == 1 and "plan (failure)" in out
    assert _gate(tmp_path, PLAN="success", **nothing)[0] == 1  # nor green when nothing was asked for


@needs_bash
def test_a_tier_that_is_not_needed(tmp_path):
    """test-suite, "A tier that isn't needed": no client job was asked for: the gate passes. One that was asked for and
    didn't run, or was cancelled, fails it."""
    assert _gate(tmp_path, CLIENT_WANTED="false", CLIENT="skipped")[0] == 0
    assert _gate(tmp_path)[0] == 0
    assert _gate(tmp_path, CLIENT="skipped")[0] == 1
    assert _gate(tmp_path, TESTS="cancelled")[0] == 1
    assert _gate(tmp_path, TESTS="skipped")[0] == 1
    assert _gate(tmp_path, QUIET="true", TESTS="skipped", CLIENT_WANTED="", CLIENT="skipped")[0] == 0


def test_a_pull_request_from_a_fork_holds_nothing():
    """test-suite, "A pull request from a fork": no secret is named, the event is `pull_request`, and no checkout
    leaves its token behind."""
    text = "\n".join(line.split(" #")[0] for line in _workflow().splitlines() if not line.startswith("#"))
    assert "secrets." not in text and "pull_request_target" not in text
    assert text.count("actions/checkout@") == text.count("persist-credentials: false") > 0


def test_the_workflow_asks_for_read_permissions_only():
    """test-suite, "A write permission is added": every permission of tests.yml, the workflow's and each job's, is
    `read`."""
    text = _workflow()
    assert "\npermissions:\n  contents: read\n\n" in text
    blocks = re.findall(r"^( *)permissions:(.*)\n((?:\1 +\S.*\n)*)", text, re.MULTILINE)
    assert blocks
    for _, inline, block in blocks:
        assert not inline.strip()  # `write-all`, `{contents: write}`
        for line in block.splitlines():
            assert re.fullmatch(r" +[a-z-]+: read( #.*)?", line), line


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
    assert S.main(["--base", "base", "--print", "--maxfail=1"]) == 0
    assert capsys.readouterr().out.strip() == f"-n auto --dist worksteal -m '{WITH_WEB}' --maxfail=1"
    assert S.main(["--base", "base", "--print", "--full"]) == 0  # every marker, every item
    assert capsys.readouterr().out.strip() == "-n auto --dist worksteal --full"
    assert S.main(["--paths", "docs/a.md"]) == 0
    out = capsys.readouterr().out
    assert "the core" in out and "web" not in out.splitlines()[0]


def test_run_hands_the_selection_to_pytest(monkeypatch):
    calls = []
    monkeypatch.setattr(S, "run_pytest", lambda args, limit: calls.append((args, limit)) or 0)
    assert S.main(["--paths", "docs/a.md", "--run", "-x"]) == 0
    selection = ["-n", "auto", "--dist", "worksteal", "-m", CORE, "-x"]
    assert calls == [([*selection, "--durations=15", "--session-timeout=300"], 330)]


def test_a_slow_night_passes(monkeypatch):
    """test-suite, "A slow night": a job of a full run has no budget: 320 seconds of passing tests pass, and the same
    time fails a selection's job (test-suite, "A job over the budget")."""
    calls = []
    clock = iter([0.0, 320.0])
    monkeypatch.setattr(S, "time", types.SimpleNamespace(monotonic=lambda: next(clock)))
    monkeypatch.setattr(S, "run_pytest", lambda args, limit: calls.append((args, limit)) or 0)
    assert S.main(["--job", "core:1/4", "--run", "--full"]) == 0
    args, limit = calls.pop()
    assert limit is None and "--full" in args and not any("session-timeout" in arg for arg in args)
    assert S.main(["--job", "core:1/4", "--run"]) == S.OVER_BUDGET
    assert calls.pop()[1] == S.BUDGET_S + S.GRACE_S


def test_a_run_over_the_budget_fails(capsys):
    assert S.budget(0, 120) == 0
    assert "2.0 min of 5 min" in capsys.readouterr().out
    assert S.budget(1, 120) == 1  # a failed run within the budget keeps its own status
    assert S.budget(0, S.BUDGET_S + 1) == S.OVER_BUDGET
    said = capsys.readouterr().out
    assert "EXCEEDED" in said and said.index("TIERS") < said.index("RULES") < said.index("faster tests")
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


@pytest.mark.parametrize(("required", "outcome"), [("1", "1 error"), ("", "1 skipped")])
def test_no_browser_in_ci(tmp_path, required, outcome):
    """test-suite, "No browser in CI": with FIGHTS_REQUIRE_CHROMIUM=1 a browser test that finds no Chromium fails,
    saying why; without it, it skips. The workflow sets it."""
    assert 'FIGHTS_REQUIRE_CHROMIUM: "1"' in _job("tests")
    f = tmp_path / "test_browser.py"
    f.write_text("import pytest\n\n\n@pytest.mark.web\ndef test_it(chromium):\n    pass\n", encoding="utf-8")
    (tmp_path / "conftest.py").write_text((TESTS / "conftest.py").read_text(encoding="utf-8"), encoding="utf-8")
    env = {**os.environ, "PYTHONPATH": str(TESTS), "FIGHTS_REQUIRE_CHROMIUM": required}
    env["PLAYWRIGHT_BROWSERS_PATH"] = str(tmp_path / "no-browsers")
    args = [sys.executable, "-m", "pytest", str(f), "-p", "no:cacheprovider", "-q", "-rs"]
    args += ["-c", str(ROOT / "pyproject.toml")]
    out = subprocess.run(args, capture_output=True, text=True, cwd=tmp_path, env=env, check=False).stdout
    assert outcome in out and "Chromium isn't installed" in out, out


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
