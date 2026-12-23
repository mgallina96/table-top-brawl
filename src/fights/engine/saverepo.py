"""The saves repo: the saves root as a git repository of its own, synced around a web session (`fights-saves`).

Engine only. Git runs as a subprocess, with `GIT_TERMINAL_PROMPT=0` (a missing credential fails, it never
waits for typing) and a timeout on every call. A root is a saves repo only when it is the top of its own work tree: a
folder inside another work tree (the game's checkout) is never committed to, pulled or pushed. Every outcome is a
value (`SyncReport`), never an exception: the web server prints it and goes on.

    launch(root)            # before the server takes connections: commit leftovers, take in the remote's saves, push
    close(root, started)    # after it stops: commit the session, push
"""

from __future__ import annotations

import argparse
import datetime as dt
import os
import shutil
import socket
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from fights.engine import dm as DM
from fights.engine import paths
from fights.engine import saves as SV
from fights.engine import world as W

if TYPE_CHECKING:
    from collections.abc import Callable

LOCAL_S = 10  # a git call that stays on this machine
NETWORK_S = 30  # a pull, a push or a clone: bounds how long ctrl+c waits on a hanging remote
LEFTOVERS = "Saves left uncommitted, found at launch"
SESSION = "Play session {date} {start}–{end} on {host}"
MIGRATED = "Saves moved in from {src}"
FIRST = "Saves repo"
NO_GIT = "git not found: the saves aren't synced"
NOT_A_REPO = "isn't a git repo: these saves stay on this machine (fights-saves init or clone)"
NO_UPSTREAM = "has no remote: these saves stay on this machine (fights-saves init --remote URL)"
CUT_SHORT = "the sync was interrupted: what isn't pushed stays on this machine, the next session syncs it"
OLD_SAVES = "Your saves are still in data/logs: run fights-saves migrate"
CLI = "cli"  # the CLI's scratch fight (resolve.CLI_FIGHT's folder name under the saves root)
IGNORED = (  # never committed: the lock and heartbeat, saves being written, the autosave slots, the CLI's scratch
    W.LOCK_FILE,
    DM.HEARTBEAT_FILE,
    f"*{SV.TMP}",
    SV.STAGE,
    f"**/{SV.FOLDER}/{SV.AUTO}-*/",  # at any depth: a pattern with an inner slash is anchored at the root
    f"/{CLI}/",
)
GITIGNORE = ".gitignore"
GITATTRIBUTES = ".gitattributes"
ATTRIBUTES = "* -text\n"  # bytes as written: no line-ending conversion of a log
OWN_FILES = (GITIGNORE, GITATTRIBUTES)
FALLBACK_NAME, FALLBACK_EMAIL = "fights", "fights@localhost"
TIMED_OUT = 124
NOT_RUN = 127


@dataclass
class SyncReport:
    """What a sync step did (`done`) and what went wrong (`warnings`), for the console and the start menu."""

    root: Path
    done: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def note(self) -> str:
        """The start menu's message line: the first warning, else nothing."""
        return self.warnings[0] if self.warnings else ""

    def lines(self) -> list[str]:
        """The report as console lines: what was done, then each warning."""
        return [f"saves: {d}" for d in self.done] + [f"saves: warning: {w}" for w in self.warnings]


# --------------------------------------------------------------------------- git


def git_found() -> bool:
    """Whether a `git` executable is on the PATH."""
    return shutil.which("git") is not None


def git(root: str | Path, *args: str, timeout: float = LOCAL_S) -> subprocess.CompletedProcess[str]:
    """`git -C root args...`: never prompts, never raises (a missing git or a timeout is a failed process)."""
    exe = shutil.which("git")
    cmd = [exe or "git", "-C", str(root), *args]
    if exe is None:
        return subprocess.CompletedProcess(cmd, NOT_RUN, "", NO_GIT)
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
    env.setdefault("GIT_SSH_COMMAND", "ssh -oBatchMode=yes")  # an ssh remote fails instead of asking
    try:
        return subprocess.run(  # noqa: S603  git with arguments of our own, no shell
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            env=env,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(cmd, TIMED_OUT, "", f"git {args[0]} gave no answer in {timeout:g} s")
    except OSError as e:
        return subprocess.CompletedProcess(cmd, NOT_RUN, "", str(e))


def _why(proc: subprocess.CompletedProcess[str]) -> str:
    """A failed git call's reason: the last line it wrote."""
    lines = [ln.strip() for ln in (proc.stderr or proc.stdout or "").splitlines() if ln.strip()]
    return lines[-1] if lines else f"git exited with {proc.returncode}"


def is_repo_root(root: str | Path) -> bool:
    """Whether `root` is the top of a git work tree (a folder inside another repo is not)."""
    root = Path(root)
    if not root.is_dir() or not git_found():
        return False
    proc = git(root, "rev-parse", "--show-toplevel")
    if proc.returncode != 0:
        return False
    try:
        return Path(proc.stdout.strip()).samefile(root)
    except OSError:
        return False


def upstream(root: Path) -> str | None:
    """The current branch's upstream (`origin/main`), or None."""
    proc = git(root, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}")
    if proc.returncode != 0:
        return None
    return proc.stdout.strip() or None


def ahead_behind(root: Path) -> tuple[int, int] | None:
    """How many commits the branch has that its upstream lacks, and the reverse (None: no upstream)."""
    proc = git(root, "rev-list", "--left-right", "--count", "HEAD...@{u}")
    if proc.returncode != 0:
        return None
    ahead, behind = proc.stdout.split()
    return int(ahead), int(behind)


def dirty(root: Path) -> bool:
    """Whether the work tree has anything to commit (ignored files aside)."""
    return bool(git(root, "status", "--porcelain").stdout.strip())


def _identity(root: Path) -> list[str]:
    """The `-c` options a commit needs when git knows no user here (the fallback identity), else none."""
    out = []
    if not git(root, "config", "user.name").stdout.strip():
        out += ["-c", f"user.name={FALLBACK_NAME}"]
    if not git(root, "config", "user.email").stdout.strip():
        out += ["-c", f"user.email={FALLBACK_EMAIL}"]
    return out


def commit(root: Path, message: str, *, listing: bool = False) -> tuple[list[str], str | None]:
    """Commit everything: (the top-level entries the commit touched, why it failed). Nothing to commit: ([], None).

    `listing`: the message's body names each top-level folder touched (the repo's own files aside).
    """
    if (proc := git(root, "add", "-A")).returncode != 0:
        return [], _why(proc)
    names = git(root, "diff", "--cached", "--name-only", "-z").stdout.split("\0")
    touched = sorted({n.split("/", 1)[0] for n in names if n})
    if not touched:
        return [], None
    folders = [n for n in touched if n not in OWN_FILES]
    body = "Folders touched:\n" + "\n".join(f"- {n}" for n in folders) if listing and folders else ""
    message_args = ["-m", message] + (["-m", body] if body else [])
    if (proc := git(root, *_identity(root), "commit", "--quiet", *message_args)).returncode != 0:
        return [], _why(proc)
    return touched, None


def diverged(root: Path, up: str, why: str) -> str:
    """The warning for a branch and its upstream that can't be joined (`why`), with the commands to reconcile them."""
    return (
        f"the saves here and on {up} have both moved on and can't be joined ({why}): nothing was merged. "
        f"Reconcile them by hand with git -C {root} pull (or pull --rebase), then run fights-saves sync"
    )


def _moved(root: Path, revs: str) -> set[str]:
    """The top-level entries changed over `revs` (`a...b`: on b's side since the two parted), the own files aside."""
    names = git(root, "diff", "--name-only", "-z", revs).stdout.split("\0")
    return {n.split("/", 1)[0] for n in names if n} - set(OWN_FILES)


def join(root: Path, up: str) -> str | None:
    """The upstream, fetched already, brought into the branch: None, or the warning why it wasn't.

    Fast-forwarded when it can be. When both sides moved on they are merged, but only when no save folder changed on
    both: a fight's log and state are whole files, and lines of two different plays must never be mixed.
    """
    ahead, behind = ahead_behind(root) or (0, 0)
    if not behind:
        return None
    if not ahead:
        proc = git(root, "merge", "--ff-only", "--quiet", "@{u}")
        return None if proc.returncode == 0 else f"couldn't take in the saves from {up} ({_why(proc)})"
    if git(root, "merge-base", "HEAD", "@{u}").returncode != 0:
        return diverged(root, up, "they don't come from the same saves repo")
    if both := sorted(_moved(root, "@{u}...HEAD") & _moved(root, "HEAD...@{u}")):
        return diverged(root, up, f"played on two machines: {', '.join(both)}")
    proc = git(root, *_identity(root), "merge", "--no-edit", "--quiet", "@{u}")
    if proc.returncode != 0:
        git(root, "merge", "--abort")
        return diverged(root, up, _why(proc))
    return None


def _push(root: Path, up: str, report: SyncReport) -> None:
    """The commits the upstream lacks pushed (nothing when there are none), into `report`."""
    ahead, _ = ahead_behind(root) or (0, 0)
    if not ahead:
        return
    proc = git(root, "push", "--quiet", timeout=NETWORK_S)
    if proc.returncode == 0:
        report.done.append(f"pushed to {up}")
    else:
        report.warnings.append(
            f"couldn't push the saves to {up} ({_why(proc)}): they are committed here, the next sync pushes them"
        )


# --------------------------------------------------------------------------- the two steps


def launch(root: str | Path) -> SyncReport:
    """Before a web session: commit what was left uncommitted, take in the upstream's saves, push what it lacks.

    No git: one warning. Not a repo root, or no upstream: a line saying the saves stay on this machine. A failed fetch
    (offline) or a divergence join() can't settle is a warning. Play goes on with the local saves.
    """
    root = Path(root)
    report = SyncReport(root)
    if not git_found():
        report.warnings.append(NO_GIT)
        return report
    if not is_repo_root(root):
        report.done.append(f"{root} {NOT_A_REPO}")
        return report
    touched, err = commit(root, LEFTOVERS)
    if err:
        report.warnings.append(f"couldn't commit the leftover saves ({err})")
    elif touched:
        report.done.append(f"committed what was left uncommitted ({', '.join(touched)})")
    up = upstream(root)
    if up is None:
        report.done.append(f"{root} {NO_UPSTREAM}")
        return report
    proc = git(root, "fetch", "--quiet", timeout=NETWORK_S)
    if proc.returncode != 0:
        report.warnings.append(f"couldn't pull the saves from {up} ({_why(proc)}): playing on the local saves")
        return report
    if warning := join(root, up):
        report.warnings.append(warning)
        return report
    _push(root, up, report)
    if not report.warnings:
        report.done.append(f"up to date with {up}")
    return report


def close(
    root: str | Path,
    started: dt.datetime,
    ended: dt.datetime | None = None,
    *,
    waiting: Callable[[str], None] | None = None,
) -> SyncReport:
    """After a web session: commit what it wrote (one `Play session ...` commit), then push when there is an upstream.

    Nothing to commit makes no commit. What another machine pushed meanwhile is taken in first (join()); no push when
    it can't be (the warning says so). A failed push is a warning (the commit stays here, the next sync pushes it). No
    git or no repo root: nothing. `waiting` is told before the network is asked, which may take a while; ctrl+c
    meanwhile (the player won't wait) is a warning too.
    """
    report = SyncReport(Path(root))
    try:
        _close(report, started, ended, waiting)
    except KeyboardInterrupt:
        report.warnings.append(CUT_SHORT)
    return report


def _close(
    report: SyncReport, started: dt.datetime, ended: dt.datetime | None, waiting: Callable[[str], None] | None
) -> None:
    """close()'s steps, into `report`: what was done before a ctrl+c stays in it."""
    root = report.root
    if not git_found() or not is_repo_root(root):
        return
    ended = ended or dt.datetime.now()  # noqa: DTZ005  the player's own clock, as the session's folders are named
    message = SESSION.format(
        date=f"{started:%Y-%m-%d}", start=f"{started:%H:%M}", end=f"{ended:%H:%M}", host=socket.gethostname()
    )
    touched, err = commit(root, message, listing=True)
    if err:
        report.warnings.append(f"couldn't commit the session ({err})")
    elif touched:
        report.done.append(f"committed the session ({', '.join(touched)})")
    up = upstream(root)
    if up is None or not (ahead_behind(root) or (0, 0))[0]:
        return
    if waiting is not None:
        waiting(f"syncing with {up} (ctrl+c: leave it for the next session)")
    if git(root, "fetch", "--quiet", timeout=NETWORK_S).returncode == 0 and (warning := join(root, up)):
        report.warnings.append(f"not pushed: {warning}")
        return
    _push(root, up, report)


# --------------------------------------------------------------------------- the files and the commands


def write_own_files(root: Path) -> list[str]:
    """The ignore rules and the attributes in `root`, each written when missing (never overwritten); those written."""
    out = []
    if not (root / GITIGNORE).exists():
        (root / GITIGNORE).write_text("".join(f"{p}\n" for p in IGNORED), encoding="utf-8", newline="\n")
        out.append(GITIGNORE)
    if not (root / GITATTRIBUTES).exists():
        (root / GITATTRIBUTES).write_text(ATTRIBUTES, encoding="utf-8", newline="\n")
        out.append(GITATTRIBUTES)
    return out


def entries(folder: Path) -> list[Path]:
    """The saves in `folder`: its entries but hidden ones (`.git`, the ignore rules, the attributes); [] without."""
    if not folder.is_dir():
        return []
    return sorted(p for p in folder.iterdir() if not p.name.startswith("."))


def old_saves_note(logs: str | Path) -> str:
    """The start menu's hint: OLD_SAVES when `logs` is the default saves root, holds no save, and data/logs has."""
    root, old = Path(logs).resolve(), Path(paths.OLD_LOGS).resolve()
    if root != Path(paths.SAVES).resolve() or root == old or entries(root) or not entries(old):
        return ""
    return OLD_SAVES


def init(root: Path, remote: str | None = None) -> int:
    """`fights-saves init`: `root` a repo with the ignore rules and attributes, a first commit, the remote pushed."""
    if not git_found():
        return _fail(NO_GIT)
    root.mkdir(parents=True, exist_ok=True)
    if not is_repo_root(root):
        if (proc := git(root, "init", "--quiet")).returncode != 0:
            return _fail(f"git init failed: {_why(proc)}")
        _say(f"{root}: a git repo now")
    write_own_files(root)
    touched, err = commit(root, FIRST)
    if err:
        return _fail(f"couldn't commit: {err}")
    if touched:
        _say(f"committed {', '.join(touched)}")
    if remote:
        if git(root, "remote", "get-url", "origin").returncode == 0:
            proc = git(root, "remote", "set-url", "origin", remote)
        else:
            proc = git(root, "remote", "add", "origin", remote)
        if proc.returncode != 0:
            return _fail(f"couldn't set the remote: {_why(proc)}")
        proc = git(root, "push", "--quiet", "-u", "origin", "HEAD", timeout=NETWORK_S)
        if proc.returncode != 0:
            return _fail(f"couldn't push to {remote}: {_why(proc)}")
        _say(f"pushed to {remote}")
    return 0


def clone(url: str, root: Path) -> int:
    """`fights-saves clone`: the repo at `url` cloned into `root`, which must be missing or empty (else nothing)."""
    if not git_found():
        return _fail(NO_GIT)
    if root.exists() and (used := sorted(root.iterdir())):
        return _fail(f"{root} isn't empty (it holds {used[0].name}): nothing cloned")
    root.parent.mkdir(parents=True, exist_ok=True)
    proc = git(root.parent, "clone", "--quiet", url, str(root), timeout=NETWORK_S)
    if proc.returncode != 0:
        return _fail(f"couldn't clone {url}: {_why(proc)}")
    if write_own_files(root):
        commit(root, FIRST)
    _say(f"{root}: cloned from {url}")
    return 0


def migrate(src: Path, root: Path) -> int:
    """`fights-saves migrate`: each entry of `src` moved into `root` (one whose name is taken is skipped and named)."""
    found = entries(src)
    if not found:
        _say(f"{src}: nothing to move")
        return 0
    root.mkdir(parents=True, exist_ok=True)
    moved, skipped = [], []
    for p in found:
        if (root / p.name).exists():
            skipped.append(p.name)
            continue
        shutil.move(str(p), str(root / p.name))
        moved.append(p.name)
    for name in moved:
        _say(f"moved {name}")
    for name in skipped:
        _say(f"skipped {name}: {root / name} exists (left in {src})")
    if moved and is_repo_root(root):
        _, err = commit(root, MIGRATED.format(src=src))
        if err:
            return _fail(f"couldn't commit: {err}")
        _say("committed")
    return 0


def where(root: Path) -> int:
    """`fights-saves where`: the root, whether it is a repo, its upstream, how far ahead and behind, dirty or clean."""
    _say(f"saves: {root}")
    if not git_found():
        _say(f"repo: no ({NO_GIT})")
        return 0
    if not is_repo_root(root):
        inside = root.is_dir() and git(root, "rev-parse", "--show-toplevel").returncode == 0
        _say("repo: no (inside another repo: never synced)" if inside else "repo: no")
        return 0
    _say("repo: yes")
    up = upstream(root)
    _say(f"upstream: {up or 'none'}")
    if up and (counts := ahead_behind(root)) is not None:
        _say(f"ahead {counts[0]}, behind {counts[1]}")
    _say("dirty: uncommitted saves" if dirty(root) else "clean")
    return 0


def sync(root: Path) -> int:
    """`fights-saves sync`: the launch step, then the close step, by hand."""
    now = dt.datetime.now()  # noqa: DTZ005  the player's own clock, as the session's folders are named
    for report in (launch(root), close(root, now, now)):
        for line in report.lines():
            _say(line)
    return 0


def _say(line: str) -> None:
    print(line, flush=True)  # noqa: T201  the command line reports on stdout


def _fail(why: str) -> int:
    print(f"fights-saves: {why}", file=sys.stderr, flush=True)  # noqa: T201  the command line's errors
    return 1


def parser() -> argparse.ArgumentParser:
    """The command line's parser: one subcommand each, every one with `--saves`."""
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--saves", help="the saves root (default: FIGHTS_SAVES, else the per-user folder)")
    p = argparse.ArgumentParser(
        prog="fights-saves", description="The saves root and its own git repo: where, init, clone, migrate, sync."
    )
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("where", parents=[common], help="the saves root and its sync status")
    i = sub.add_parser("init", parents=[common], help="make the saves root a git repo (and push it to --remote)")
    i.add_argument("--remote", help="a private repo's URL: added as origin and pushed")
    c = sub.add_parser("clone", parents=[common], help="clone a saves repo into the (missing or empty) saves root")
    c.add_argument("url")
    m = sub.add_parser("migrate", parents=[common], help="move the old data/logs/ folders into the saves root")
    m.add_argument("--from", dest="src", help="the folder to move from (default: the checkout's data/logs/)")
    sub.add_parser("sync", parents=[common], help="commit and pull, then commit and push (what fight --web does)")
    return p


def main(argv: list[str] | None = None) -> int:
    """`fights-saves`: run the subcommand; the exit code."""
    args = parser().parse_args(argv)
    root = Path(args.saves).resolve() if args.saves else Path(paths.SAVES)
    match args.command:
        case "where":
            return where(root)
        case "init":
            return init(root, args.remote)
        case "clone":
            return clone(args.url, root)
        case "migrate":
            return migrate(Path(args.src).resolve() if args.src else Path(paths.OLD_LOGS), root)
        case _:
            return sync(root)


if __name__ == "__main__":
    sys.exit(main())
