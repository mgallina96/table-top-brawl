"""The saves root, portable paths in saves and the saves repo (the save-repo spec; the settings delta's saves root).

The git tests run real git in tmp_path, a bare repo standing in for the remote: one bare repo with a first commit is
made per module (`template`) and copied for each test, so a test costs a clone and its own commands. They are skipped
when git is missing. The web server's sync is driven through `server.serve()` with uvicorn stubbed (`served`): no
socket, no browser; what a session plays is a function run where uvicorn would serve.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import platformdirs
import pytest

from fights.engine import fightfiles as FIGHTFILES
from fights import fight as F
from fights.engine import campaign as C
from fights.engine import filenames as FN
from fights.engine import paths
from fights.engine import resolve as R
from fights.engine import saverepo as SR
from fights.engine import settings as SET
from fights.engine import world as W
from fights.present.fight import setup as FS
from fights.present.fight.screen import FightProgram
from fights.present.start import runs as RN
from fights.present.start import screens as PS
from fights.web import host as WH
from fights.web import server as WEB
from present import Harness

needs_git = pytest.mark.skipif(shutil.which("git") is None, reason="git is not installed")
WHO = ["-c", "user.name=test", "-c", "user.email=test@localhost"]  # the tests' own commits, whatever the machine
SIZE = (160, 45)
ASHFORD = paths.DATA / "worlds" / "ashford.json"
AIDA = {"sheet": "fighters/aida_grassi.json"}
SETTINGS_TREE = Path(__file__).resolve().parent / "fixtures" / "settings"


def g(root: Path, *args: str) -> str:
    """A git command in `root` (failing the test when it fails): its output, stripped."""
    out = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, check=False)
    assert out.returncode == 0, out.stderr
    return out.stdout.strip()


def commit_all(root: Path, message: str) -> None:
    g(root, "add", "-A")
    g(root, *WHO, "commit", "--quiet", "-m", message)


def subjects(root: Path) -> list[str]:
    """The repo's commit subjects, newest first."""
    return g(root, "log", "--format=%s").splitlines()


def fight_in(folder: Path) -> Path:
    """A fight folder as fights-resolve leaves one: a session that joined Aida (its log and state written)."""
    R.open_fight(folder).join(R.load(str(paths.FIGHTERS / "aida_grassi.json")))
    return folder


def chronicle_in(folder: Path) -> W.Chronicle:
    """A chronicle of the fixtures' Ashford with Aida, written in `folder`."""
    return W.Chronicle.start(folder, W.load_world(ASHFORD), [C.entry(AIDA, paths.DATA)], seed=1)


# --------------------------------------------------------------------------- the saves root


def test_the_override(tmp_path):
    """save-repo, "The override": with FIGHTS_SAVES set, the start menu's fights go under it, not under data/logs/."""
    mine = tmp_path / "my-saves"
    code = (
        "from fights import fight as F; from fights.present.fight.setup import new_fight_folder;"
        "logs = F.parser().parse_args([]).logs; print(logs); print(new_fight_folder(logs))"
    )
    env = {**__import__("os").environ, "FIGHTS_SAVES": str(mine)}
    out = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, check=True).stdout
    logs, folder = (Path(line) for line in out.splitlines()[:2])
    assert logs == mine and folder.parent == mine
    assert not folder.is_relative_to(paths.ROOT)
    assert paths.saves_root({"FIGHTS_SAVES": str(mine), "FIGHTS_DATA": str(paths.DATA)}) == mine


def test_the_per_user_default():
    """save-repo, "The per-user default": neither variable set, the platform's per-user folder plus `saves`."""
    want = Path(platformdirs.user_data_dir("fights", appauthor=False, roaming=True)) / "saves"
    assert paths.saves_root({}) == want
    assert not want.is_relative_to(paths.ROOT)


def test_a_data_root_keeps_its_logs():
    """save-repo, "A data root keeps its logs": FIGHTS_DATA alone puts the saves root in its logs/."""
    fixtures = Path(__file__).resolve().parent / "fixtures" / "data"
    assert paths.saves_root({"FIGHTS_DATA": str(fixtures)}) == fixtures / "logs"


def test_every_settings_fights_in_one_saves_root(tmp_path, monkeypatch):
    """settings, "Every setting's fights in one saves root": a fight in `base`, one in the default setting, both
    under FIGHTS_SAVES (conftest's, for this test)."""
    root = tmp_path / "data"
    shutil.copytree(SETTINGS_TREE, root)
    monkeypatch.setattr(paths, "DATA", root)
    monkeypatch.delenv(SET.ENV, raising=False)
    saves = Path(__import__("os").environ["FIGHTS_SAVES"])
    folders = []
    for setting in (["--setting", "base"], []):
        p = F.parser()
        args = p.parse_args(setting)
        F.apply_setting(p, args)
        folder = FS.new_fight_folder(args.logs)
        folder = folder.with_name(f"{folder.name}_{len(folders)}")
        R.open_fight(folder).join(R.load(str(FN.data_files(R.FIGHTERS_PATH)[0])))
        folders.append(folder)
    assert all(f.is_relative_to(saves) and (f / "fight.commands").is_file() for f in folders)


# --------------------------------------------------------------------------- portable paths


def setup_of(logs: Path, *extra: str) -> FS.FightSetup:
    """The fixture duo on the alley, side by side, as `fight` reads its command line (logs in `logs`)."""
    p = F.parser()
    args = p.parse_args([
        "Aida Grassi", "Zoie Ross", "--map", str(R.MAPS_PATH / "alley.json"), "--place", "Zoie Ross=2,5",
        "--place", "Aida Grassi=3,5", "--logs", str(logs), "--seed", "3", *extra,
    ])  # fmt: skip
    F.apply_setting(p, args)
    F._apply_paths(p, args)  # noqa: SLF001  the command line's own step
    return FS.fight_setup(p, args)


def resumed(folder: Path) -> FS.FightSetup:
    """The fight in `folder` resumed as `fight --resume` reads it."""
    p = F.parser()
    args = p.parse_args(["--resume", str(folder)])
    F.apply_setting(p, args)
    F._apply_paths(p, args)  # noqa: SLF001  the command line's own step
    return FS.fight_setup(p, args)


def played(logs: Path, *extra: str) -> Path:
    """A new fight started on the web host (its files written): its folder."""
    session = WH.Session(FightProgram(setup_of(logs, *extra)), SIZE)
    session.handle({"type": "key", "key": "ctrl+q"})  # closed: its narrator's log let go
    assert session.exited
    (folder,) = [f for f in logs.iterdir() if f.is_dir()]
    return folder


def test_written_portable(tmp_path):
    """save-repo, "Written portable": fight.settings and the fight.commands head name the sheets and the map under
    the data root as `$DATA/...`, with no drive or user folder."""
    folder = played(tmp_path / "logs")
    settings = json.loads((folder / FIGHTFILES.SETTINGS).read_text(encoding="utf-8"))
    head = json.loads((folder / "fight.commands").read_text(encoding="utf-8").splitlines()[0])
    assert settings["sheets"] == ["$DATA/fighters/aida_grassi.json", "$DATA/fighters/zoie_ross.json"]
    assert settings["map"] == head["map"] == "$DATA/maps/alley.json"
    assert sorted(head["sheets"].values()) == settings["sheets"]
    text = (folder / FIGHTFILES.SETTINGS).read_text(encoding="utf-8") + (folder / "fight.commands").read_text(encoding="utf-8")
    assert str(Path.home()) not in text and str(paths.DATA) not in text and ":\\\\" not in text


def test_a_save_from_another_checkout_resumes(tmp_path):
    """save-repo, "A save from another checkout resumes": its paths name a checkout that isn't here (the fixtures'
    layout under `C:\\elsewhere\\Fights\\data\\`); it loads from this data root and no file of it is rewritten."""
    folder = played(tmp_path / "logs")
    elsewhere = json.dumps("C:\\elsewhere\\Fights\\data\\")[1:-1]
    for name in (FIGHTFILES.SETTINGS, "fight.commands"):
        f = folder / name
        f.write_bytes(f.read_bytes().replace(b"$DATA/", elsewhere.encode()))
    before = {f.name: f.read_bytes() for f in folder.iterdir()}
    assert b"elsewhere" in before[FIGHTFILES.SETTINGS] and b"elsewhere" in before["fight.commands"]
    setup = resumed(folder)
    assert sorted(c["name"] for c in setup.chars) == ["Aida Grassi", "Zoie Ross"]
    assert Path(setup.map_path) == paths.DATA / "maps" / "alley.json"
    session = R.replay(folder)
    assert sorted(c["name"] for c in session.chars) == ["Aida Grassi", "Zoie Ross"]
    assert {f.name: f.read_bytes() for f in folder.iterdir()} == before


def test_a_sheet_of_the_fights_own_folder(tmp_path):
    """save-repo, "A sheet of the fight's own folder": a creature's sheet copied into the fight folder is read from
    the folder moved under another saves root."""
    folder = played(tmp_path / "logs", "--creature", "rat", "--auto-place")
    settings = json.loads((folder / FIGHTFILES.SETTINGS).read_text(encoding="utf-8"))
    own = [s for s in settings["sheets"] if s.startswith("$FIGHT/")]
    assert own, settings["sheets"]
    moved = tmp_path / "other-saves" / folder.name
    moved.parent.mkdir()
    shutil.move(str(folder), str(moved))
    setup = resumed(moved)
    creature = next(c for c in setup.chars if c["name"].startswith("Rat"))
    assert Path(creature["_path"]).parent == moved


def test_found_by_its_uuid(tmp_path, monkeypatch):
    """save-repo, "Found by its uuid": `D:\\old\\fighters\\<uuid>.json` (no `data` segment) found in the active
    setting's fighters by its uuid stem."""
    uuid = "0f6a1c2e-3b4d-4e5f-8a6b-7c8d9e0f1a2b"
    fighters = tmp_path / "fighters"
    fighters.mkdir()
    shutil.copy(paths.FIGHTERS / "aida_grassi.json", fighters / f"{uuid}.json")
    monkeypatch.setattr(R, "FIGHTERS_PATH", fighters)
    stored = f"D:\\old\\fighters\\{uuid}.json"
    assert FN.located(stored) == str((fighters / f"{uuid}.json").resolve())
    folder = played(tmp_path / "logs")
    settings = json.loads((folder / FIGHTFILES.SETTINGS).read_text(encoding="utf-8"))
    settings["sheets"][0] = stored
    (folder / FIGHTFILES.SETTINGS).write_text(json.dumps(settings), encoding="utf-8")
    setup = resumed(folder)
    assert any(Path(c["_path"]).name == f"{uuid}.json" and c["name"] == "Aida Grassi" for c in setup.chars)


# --------------------------------------------------------------------------- the saves repo


@pytest.fixture(scope="module")
def template(tmp_path_factory) -> Path:
    """A bare repo holding a saves repo's first commit (its ignore rules and attributes), made once per module."""
    if shutil.which("git") is None:
        pytest.skip("git is not installed")
    base = tmp_path_factory.mktemp("saves-template")
    bare = base / "remote.git"
    g(base, "init", "--bare", "--quiet", str(bare))
    assert SR.init(base / "work", str(bare)) == 0
    return bare


@pytest.fixture
def repo(tmp_path, template) -> tuple[Path, Path]:
    """(a saves repo cloned from a copy of the template, that copy: its remote)."""
    bare = tmp_path / "remote.git"
    shutil.copytree(template, bare)
    return clone_of(bare, tmp_path / "saves"), bare


def clone_of(bare: Path, root: Path) -> Path:
    g(bare.parent, "clone", "--quiet", str(bare), str(root))
    return root


def branch_of(bare: Path, local: Path) -> str:
    """The remote's commit of the local branch."""
    return g(bare, "rev-parse", g(local, "branch", "--show-current"))


@pytest.fixture
def served(monkeypatch):
    """serve() with uvicorn stubbed: `run(saves, play)` serves until `play()` (the session) is done, as ctrl+c."""
    seen: dict = {}

    def run(saves: Path, play=lambda: None, launched=None) -> int:
        class Uvicorn:
            def __init__(self, _config) -> None:
                self.started = True

            def run(self) -> None:
                seen["at_launch"] = subjects(saves) if SR.is_repo_root(saves) else None
                play()
                raise KeyboardInterrupt

        monkeypatch.setattr(WEB.uvicorn, "Server", Uvicorn)
        return WEB.serve(lambda: None, port=1, browser=False, saves=saves, launched=launched)

    run.seen = seen
    return run


@needs_git
def test_inside_the_games_checkout(tmp_path, served):
    """save-repo, "Inside the game's checkout": `--logs <checkout>/data/logs`, played and stopped, changes nothing of
    the checkout's git status or log."""
    checkout = tmp_path / "checkout"
    checkout.mkdir()
    g(checkout, "init", "--quiet")
    (checkout / ".gitignore").write_text("data/logs/\n", encoding="utf-8")
    commit_all(checkout, "the game")
    logs = checkout / "data" / "logs"
    fight_in(logs / "left-over")
    before = (g(checkout, "status", "--porcelain"), g(checkout, "log", "--format=%H"))
    assert not SR.is_repo_root(logs)
    assert served(logs, lambda: fight_in(logs / "played")) == 130  # stopped as by ctrl+c
    assert (g(checkout, "status", "--porcelain"), g(checkout, "log", "--format=%H")) == before


@needs_git
def test_git_missing(tmp_path, monkeypatch, served, capsys, repo):
    """save-repo, "Git missing": no git on the PATH, the session plays and saves, the console says it once."""
    root, _ = repo
    monkeypatch.setenv("PATH", str(tmp_path / "nowhere"))
    assert served(root, lambda: fight_in(root / "played")) == 130  # stopped as by ctrl+c
    assert (root / "played" / "fight.commands").is_file()
    assert capsys.readouterr().out.count(SR.NO_GIT) == 1


@needs_git
def test_leftovers_committed_at_launch(served, repo):
    """save-repo, "Leftovers committed at launch": a fight fights-resolve left uncommitted is committed before the
    first tab connects."""
    root, _ = repo
    fight_in(root / "cli-made")
    assert served(root) == 130  # stopped as by ctrl+c
    assert served.seen["at_launch"][0] == SR.LEFTOVERS
    assert "cli-made/fight.commands" in g(root, "show", "--name-only", "--format=", "HEAD~0")


@needs_git
def test_another_machines_session_arrives(tmp_path, served, repo):
    """save-repo, "Another machine's session arrives": a chronicle pushed from a second clone is pulled at launch
    and the start menu's Resume list shows it."""
    root, bare = repo
    other = clone_of(bare, tmp_path / "other")
    chronicle_in(other / "2026-11-02_201500_chronicle")
    commit_all(other, "from the laptop")
    g(other, "push", "--quiet")
    runs = {}
    served(root, lambda: runs.update({Path(r["path"]).name: r for r in RN.saved_runs(root)}))
    assert (root / "2026-11-02_201500_chronicle" / W.STATE_FILE).is_file()
    assert runs["2026-11-02_201500_chronicle"]["kind"] == RN.CHRONICLE
    assert not runs["2026-11-02_201500_chronicle"].get("error")


@needs_git
def test_a_session_committed_and_pushed(served, repo):
    """save-repo, "A session committed and pushed": one `Play session ...` commit holds the fight, the remote's
    branch points at it."""
    root, bare = repo
    assert served(root, lambda: fight_in(root / "2026-12-03_140000")) == 130  # stopped as by ctrl+c
    assert subjects(root)[0].startswith("Play session ") and " on " in subjects(root)[0]
    assert "- 2026-12-03_140000" in g(root, "log", "-1", "--format=%b")
    assert "2026-12-03_140000/fight.commands" in g(root, "show", "--name-only", "--format=", "HEAD")
    assert branch_of(bare, root) == g(root, "rev-parse", "HEAD")


@needs_git
def test_interrupted_while_it_pushes(served, capsys, repo, monkeypatch):
    """save-repo, "Interrupted while it pushes": a second ctrl+c during the close's push is a warning, not a traceback;
    the commit is local and the next launch pushes it."""
    root, bare = repo
    real = SR.git

    def impatient(at, *args, **kw):
        if args[0] == "push":
            raise KeyboardInterrupt
        return real(at, *args, **kw)

    before = branch_of(bare, root)

    def play() -> None:
        fight_in(root / "played")
        monkeypatch.setattr(SR, "git", impatient)

    assert served(root, play) == 130
    out = capsys.readouterr().out
    assert "saves: syncing with origin/" in out
    assert "saves: committed the session (played)" in out and f"saves: warning: {SR.CUT_SHORT}" in out
    assert subjects(root)[0].startswith("Play session ") and branch_of(bare, root) == before
    monkeypatch.setattr(SR, "git", real)
    assert not SR.launch(root).warnings
    assert branch_of(bare, root) == g(root, "rev-parse", "HEAD")


@needs_git
def test_offline(tmp_path, served, capsys, repo):
    """save-repo, "Offline": the remote unreachable at launch and close, the session plays, the close commit is
    local and the console warns twice; with the remote back, the next close pushes both."""
    root, bare = repo
    g(root, "remote", "set-url", "origin", str(tmp_path / "gone.git"))
    served(root, lambda: fight_in(root / "first"))
    out = capsys.readouterr().out
    assert out.count("saves: warning: ") == 2, out
    assert "couldn't pull" in out and "couldn't push" in out
    assert subjects(root)[0].startswith("Play session ")
    fight_in(root / "second")
    g(root, "remote", "set-url", "origin", str(bare))
    report = SR.close(root, __import__("datetime").datetime.now())
    assert not report.warnings, report.warnings
    assert subjects(bare)[:2] == subjects(root)[:2] and subjects(root)[1].startswith("Play session ")


@needs_git
def test_nothing_played(served, repo):
    """save-repo, "Nothing played": the start menu opened and the server stopped make no commit."""
    root, _ = repo
    head = g(root, "rev-parse", "HEAD")
    served(root, lambda: PS.StartMenu(logs=root, fighters=F.FIGHTERS_PATH, scenarios=R.SCENARIOS_PATH, tournaments=R.TOURNAMENTS_PATH))
    assert g(root, "rev-parse", "HEAD") == head


@needs_git
def test_different_fights_on_two_machines(tmp_path, served, repo):
    """save-repo, "Different fights on two machines": both sides moved on, in folders of their own: joined and pushed
    at launch, and again at close when the other machine pushed meanwhile."""
    root, bare = repo
    other = clone_of(bare, tmp_path / "other")

    def from_the_laptop(name: str) -> None:
        g(other, "pull", "--quiet")
        fight_in(other / name)
        commit_all(other, name)
        g(other, "push", "--quiet")

    from_the_laptop("on-the-laptop")
    fight_in(root / "on-the-desktop")
    reports = []

    def play() -> None:
        assert (root / "on-the-laptop" / "fight.commands").is_file()
        assert branch_of(bare, root) == g(root, "rev-parse", "HEAD")  # the leftovers are pushed at launch already
        from_the_laptop("meanwhile")
        fight_in(root / "this-session")

    served(root, play, launched=reports.append)
    assert not reports[0].warnings
    assert (root / "meanwhile").is_dir()
    assert branch_of(bare, root) == g(root, "rev-parse", "HEAD")


@needs_git
def test_the_log_is_closed_before_the_commit(served, repo, monkeypatch):
    """save-repo, "A fight still open when the server stops": its log file is closed before the close commit, which
    holds the whole log."""
    root, _ = repo
    servers = []
    make = WEB.Server
    monkeypatch.setattr(WEB, "Server", lambda *a: servers.append(make(*a)) or servers[-1])

    def play() -> None:
        servers[0].sessions.by_id["tab"] = WH.Session(FightProgram(setup_of(root)), SIZE)

    served(root, play)
    fight = servers[0].sessions.by_id["tab"].stack[0].presenter
    assert fight.log_file is None
    name = fight.log_path.relative_to(root).as_posix()
    assert "Fight started" in g(root, "show", f"HEAD:{name}")
    assert not SR.dirty(root)


@needs_git
def test_not_synced_is_said(tmp_path, served, capsys):
    """save-repo, "Not synced": a saves root that isn't a repo, or has no remote, says so on the console."""
    root = tmp_path / "plain"
    root.mkdir()
    served(root)
    assert SR.NOT_A_REPO in capsys.readouterr().out
    assert SR.init(root) == 0
    served(root)
    assert SR.NO_UPSTREAM in capsys.readouterr().out


@needs_git
def test_played_on_two_machines(tmp_path, served, repo):
    """save-repo, "The same fight on two machines": one folder changed on both sides; no merge, the start menu's line
    names it, the session's commit stays local, the remote's branch is unchanged."""
    root, bare = repo
    other = clone_of(bare, tmp_path / "other")
    fight_in(other / "the-same")
    fight_in(other / "on-the-laptop")
    commit_all(other, "the laptop's")
    g(other, "push", "--quiet")
    fight_in(root / "the-same")
    commit_all(root, "the desktop's")
    remote = branch_of(bare, root)
    notes: list[str] = []
    menu: dict = {}

    def play() -> None:
        args = F.parser().parse_args(["--logs", str(root)])
        args.sync_note = notes[0]
        menu["line"] = Harness(WEB.start_menu(args), SIZE).message
        fight_in(root / "this-session")

    served(root, play, launched=lambda r: notes.append(r.note))
    assert "both moved on" in menu["line"] and "the-same" in menu["line"]
    assert f"git -C {root} pull" in menu["line"] and "fights-saves sync" in menu["line"]
    assert g(root, "rev-list", "--merges", "--count", "HEAD") == "0"
    assert subjects(root)[0].startswith("Play session ")
    assert branch_of(bare, root) == remote
    assert not (root / "on-the-laptop").exists()


@needs_git
def test_a_chronicle_with_autosaves(repo):
    """save-repo, "A chronicle with autosaves": the close commit holds the log, the state and the quick-save, none
    of the autosave slot, the lock or the heartbeat."""
    root, _ = repo
    chron = chronicle_in(root / "2026-11-02_201500_chronicle").folder
    for slot in ("auto-day3", "quick-quick"):
        (chron / "saves" / slot).mkdir(parents=True)
        (chron / "saves" / slot / "meta.json").write_text("{}", encoding="utf-8")
    (chron / W.LOCK_FILE).write_text("1", encoding="utf-8")
    (chron / SR.DM.HEARTBEAT_FILE).write_text("1 1", encoding="utf-8")
    SR.close(root, __import__("datetime").datetime.now())
    files = g(root, "show", "--name-only", "--format=", "HEAD").splitlines()
    name = chron.name
    assert f"{name}/{W.LOG_FILE}" in files and f"{name}/{W.STATE_FILE}" in files
    assert f"{name}/saves/quick-quick/meta.json" in files
    assert not [f for f in files if "auto-day3" in f or f.endswith((W.LOCK_FILE, SR.DM.HEARTBEAT_FILE))], files


@needs_git
def test_bytes_as_written(tmp_path, repo):
    """save-repo, "Bytes as written": a fight.commands with LF line ends, committed with core.autocrlf=true, comes
    back byte for byte in a new clone."""
    root, bare = repo
    g(root, "config", "core.autocrlf", "true")
    folder = fight_in(root / "lf")
    raw = (folder / "fight.commands").read_bytes().replace(b"\r\n", b"\n")  # LF, whatever this system writes
    (folder / "fight.commands").write_bytes(raw)
    assert b"\n" in raw and b"\r\n" not in raw
    SR.close(root, __import__("datetime").datetime.now())
    again = clone_of(bare, tmp_path / "again")
    g(again, "config", "core.autocrlf", "true")
    g(again, "checkout", "--quiet", "--", ".")
    assert (again / "lf" / "fight.commands").read_bytes() == raw


# --------------------------------------------------------------------------- the command


@needs_git
def test_a_new_machine(tmp_path, capsys, repo):
    """save-repo, "A new machine": `fights-saves clone` into an empty root; a chronicle there resumes."""
    root, bare = repo
    chronicle_in(root / "2026-11-02_201500_chronicle")
    commit_all(root, "a chronicle")
    g(root, "push", "--quiet")
    fresh = tmp_path / "new-machine"
    fresh.mkdir()
    assert SR.main(["clone", str(bare), "--saves", str(fresh)]) == 0
    chron = W.Chronicle.load(fresh / "2026-11-02_201500_chronicle")
    assert [f["name"] for f in chron.state["fighters"]] == ["Aida Grassi"]
    assert Path(chron.sheet_for(chron.party[0])).is_file()
    assert "cloned" in capsys.readouterr().out


@needs_git
def test_clone_into_a_used_folder(tmp_path, capsys, repo):
    """save-repo, "Clone into a used folder": exits non-zero naming what is there, nothing changed."""
    _, bare = repo
    used = tmp_path / "used"
    fight_in(used / "2026-10-15_140442")
    before = sorted(p.relative_to(used) for p in used.rglob("*"))
    assert SR.main(["clone", str(bare), "--saves", str(used)]) == 1
    assert "2026-10-15_140442" in capsys.readouterr().err
    assert sorted(p.relative_to(used) for p in used.rglob("*")) == before


@needs_git
def test_migrating_the_old_logs(tmp_path, capsys, repo):
    """save-repo, "Migrating the old logs": the .txt and the chronicle move in and are committed; the fight whose
    name is taken stays and is named as skipped."""
    root, _ = repo
    old = tmp_path / "old"
    fight_in(old / "2026-10-15_140442")
    (old / "2026-10-15_140442.txt").write_text("the narrator\n", encoding="utf-8")
    chronicle_in(old / "2026-11-02_201500_chronicle")
    fight_in(root / "2026-10-15_140442")
    commit_all(root, "already here")
    assert SR.main(["migrate", "--from", str(old), "--saves", str(root)]) == 0
    out = capsys.readouterr().out
    assert "skipped 2026-10-15_140442" in out
    assert sorted(p.name for p in old.iterdir()) == ["2026-10-15_140442"]
    assert (root / "2026-10-15_140442.txt").is_file() and (root / "2026-11-02_201500_chronicle").is_dir()
    assert subjects(root)[0].startswith("Saves moved in from ") and not g(root, "status", "--porcelain")


@needs_git
def test_where(capsys, repo):
    """save-repo, "Where": one commit ahead with an uncommitted file: the root, the upstream, ahead 1, behind 0,
    dirty."""
    root, _ = repo
    fight_in(root / "committed")
    commit_all(root, "one ahead")
    (root / "loose.txt").write_text("x", encoding="utf-8")
    assert SR.main(["where", "--saves", str(root)]) == 0
    out = capsys.readouterr().out
    assert str(root) in out and "upstream: origin/" in out and "ahead 1, behind 0" in out and "dirty" in out


# --------------------------------------------------------------------------- the start menu


def test_before_migrating(tmp_path):
    """save-repo, "Before migrating": an empty saves root and a fight in data/logs/: the start menu says to migrate."""
    fight_in(Path(paths.OLD_LOGS) / "2026-10-15_140442")
    menu = PS.StartMenu(
        logs=paths.SAVES, fighters=F.FIGHTERS_PATH, scenarios=R.SCENARIOS_PATH, tournaments=R.TOURNAMENTS_PATH
    )
    assert Harness(menu, SIZE).message == SR.OLD_SAVES == "Your saves are still in data/logs: run fights-saves migrate"
    elsewhere = PS.StartMenu(
        logs=tmp_path / "elsewhere", fighters=F.FIGHTERS_PATH, scenarios=R.SCENARIOS_PATH, tournaments=R.TOURNAMENTS_PATH
    )
    assert Harness(elsewhere, SIZE).message == ""  # not the default root: no hint
