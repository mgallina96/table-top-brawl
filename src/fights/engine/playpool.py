"""Persistent worker processes for the AI's playouts (ai-speed): a big fight's moves played out side by side.

A pruned FIGHT suggestion (ai.suggest() -> suggest_near() -> _near_sampled() -> play_out()) hands each move's runs
to a worker as one task: the move, the actor, the scene it is played in and lookahead()'s arguments, with the
context the worker must set again (ai.playout_context()). The worker plays `lookahead()` with the same seeded dice and
returns the same run values, so a suggestion with the pool is the one without it. Only the fight screen's picks use
the pool (shared()): inside the pick process (pickproc), or in the screen's process when they fall back there; duels,
ratings, skirmishes, the CLI and the tests stay in their own process.

The fight's definitions (the sheets, the library, the map) travel by name: each task carries them pickled once (the
bytes kept here) and a worker unpickles each only the first time, then keeps it, so its caches keyed on the map
(paths, sight, cover) and its own lasting potential cache stay warm from one task, and one turn, to the next.

`FIGHTS_AI_JOBS` sets the number of workers (default `min(4, cpu_count - 1)`); 1 or 0 keeps everything in-process.
"""

from __future__ import annotations

import atexit
import io
import logging
import multiprocessing
import os
import pickle
import signal
import threading
import uuid
from concurrent.futures import ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool
from typing import TYPE_CHECKING

from fights.engine import ai as AI

if TYPE_CHECKING:
    from collections.abc import Sequence

log = logging.getLogger(__name__)

JOBS_ENV = "FIGHTS_AI_JOBS"  # the number of playout workers; 1 (or 0) keeps the playouts in-process
MAX_JOBS = 4  # jobs()'s default is at most this many (and one core is left to the screen)
KEPT_DEFS = 4  # a pool's pickled definitions kept (one fight's; a few more for tournaments and tests)
WORKER_CONSTS = 64  # a worker forgets every definition it keeps past this many (they come again with the next task)
WORKER_CACHES = 2  # a worker's lasting potential caches (one per caller's cache: a fight's)

_LOCK = threading.Lock()
_SHARED: PlayoutPool | None = None
_FAILED = False  # starting the shared pool failed (or it broke): in-process for the rest of the program


def jobs() -> int:
    """The number of playout workers: FIGHTS_AI_JOBS, else min(MAX_JOBS, cpu_count - 1), at least 1."""
    raw = os.environ.get(JOBS_ENV, "").strip()
    if raw:
        try:
            return max(1, int(raw))
        except ValueError:
            log.info("%s=%r is not a number: the default is used", JOBS_ENV, raw)
    return max(1, min(MAX_JOBS, (os.cpu_count() or 1) - 1))


class _Pickler(pickle.Pickler):
    """A pickler that names the fight's definitions instead of pickling them (`named`: id() -> name)."""

    def __init__(self, f: io.BytesIO, named: dict[int, tuple], skip: object = None) -> None:
        super().__init__(f, protocol=pickle.HIGHEST_PROTOCOL)
        self.named, self.skip = named, skip

    def persistent_id(self, obj: object) -> tuple | None:
        if obj is self.skip:
            return None
        return self.named.get(id(obj))


def dumps(obj: object, named: dict[int, tuple], skip: object = None) -> bytes:
    """`obj` pickled with the definitions in `named` (id() -> name) by name, `skip` itself pickled whole."""
    f = io.BytesIO()
    _Pickler(f, named, skip).dump(obj)
    return f.getvalue()


class Names:
    """The fight's definitions by name (the maps, the libraries, the `Defs` and their sheets), each pickled once.

    Shared by the playout pool and the pick process (pickproc): `of()` names a fighter's fight and gives the pickle of
    each definition, kept here (with the object, so no id() is reused while it is named) for the next task. A worker
    unpickles each name once (keep_consts()) and keeps it.
    """

    def __init__(self) -> None:
        """No definition named yet."""
        self.kept: dict[int, tuple] = {}  # id(definition) -> (it, its name, its pickle): kept alive while named

    def of(self, actor: dict, grid: dict | None) -> tuple[dict[int, tuple], list[tuple[tuple, bytes]]]:
        """The definitions of `actor`'s fight by name, and the (name, pickle) of each, maps first, the sheets last."""
        sc = actor.scene
        defs = sc.state.defs if sc.state is not None else None
        parts: list = [g for g in (grid, sc.grid, defs.grid if defs else None) if g is not None]
        parts += [lib for lib in (sc.library, defs.library if defs else None) if lib is not None]
        if defs is not None and id(defs) not in self.kept and self.defs_kept() >= KEPT_DEFS:
            self.kept.clear()  # other fights': they are pickled again (under new names) if they come back
        for obj in parts:
            if id(obj) not in self.kept:
                self.kept[id(obj)] = (obj, ("obj", uuid.uuid4().hex), None)
        if defs is not None and id(defs) not in self.kept:
            name = ("defs", uuid.uuid4().hex)
            self.kept[id(defs)] = (defs, name, None)
            for fid, sheet in defs.sheets.items():  # by the newest definitions (a join shares the others' sheets)
                self.kept[id(sheet)] = (sheet, ("sheet", name[1], fid), b"")
        named = {i: e[1] for i, e in self.kept.items()}
        consts = []
        for obj in [*parts, *([defs] if defs is not None else [])]:
            entry = self.kept[id(obj)]
            if entry[2] is None:
                blob = dumps(obj, named, skip=obj) if obj is not defs else _dumps_defs(defs, named)
                entry = self.kept[id(obj)] = (obj, entry[1], blob)
            if entry[1] not in (c[0] for c in consts):
                consts.append((entry[1], entry[2]))
        return named, consts

    def objects(self) -> dict[tuple, object]:
        """Every named definition by its name (what a worker's answer names comes back as these)."""
        return {e[1]: e[0] for e in self.kept.values()}

    def defs_kept(self) -> int:
        """How many fights' definitions are kept."""
        return sum(1 for e in self.kept.values() if e[1][0] == "defs")


class PlayoutPool:
    """A pool of `n` worker processes (spawned, warmed on creation) that play out moves (lookaheads())."""

    def __init__(self, n: int) -> None:
        """Start `n` workers and wait until each has imported the engine."""
        self.n = n
        self.sent = self.played = 0  # tasks sent, and tasks whose values came back (the tests read them)
        self.broken = False
        self.names = Names()  # the fight's definitions by name, pickled once
        self.executor = ProcessPoolExecutor(
            n, mp_context=multiprocessing.get_context("spawn"), initializer=quiet_worker
        )
        try:
            for f in [self.executor.submit(ping) for _ in range(n)]:
                f.result()
        except BaseException:
            self.executor.shutdown(wait=False, cancel_futures=True)
            raise

    def defs_kept(self) -> int:
        """How many fights' definitions are kept."""
        return self.names.defs_kept()

    def lookaheads(self, actor: dict, tasks: Sequence[tuple[dict, list, dict]], context: dict) -> list | None:
        """ai.lookahead() of each (move, scene, keyword arguments) for `actor`, on the workers, in task order.

        A move is a task: its runs share the worker's caches, and a stage has as many moves as there are workers,
        about (splitting a move's runs into chunks measured no faster: the chunks lose the sharing). None when the
        pool can't (broken, or a task failed): the caller plays them in-process, with the same result.
        """
        if self.broken:
            return None
        try:
            named, consts = self.names.of(actor, next((kw.get("grid") for _, _, kw in tasks), None))
            blobs = [
                dumps(({k: r[k] for k in AI.LOOKAHEAD_KEYS if k in r}, actor, sc, kw, context), named)
                for r, sc, kw in tasks
            ]
            futures = [self.executor.submit(run_task, consts, b) for b in blobs]
            self.sent += len(futures)
            out = [f.result() for f in futures]
            self.played += len(out)
            return out
        except (BrokenProcessPool, OSError, pickle.PicklingError) as e:
            log.info("the playout pool broke (%r): in-process from now on", e)
            self.fail()
        except Exception as e:  # noqa: BLE001  a task's failure: this suggestion plays in-process (and says why)
            log.info("a playout task failed (%r): in-process for this suggestion", e)
        return None

    def fail(self) -> None:
        """Mark the pool broken and stop its workers (shared() then hands out none)."""
        self.broken = True
        self.executor.shutdown(wait=False, cancel_futures=True)

    def close(self) -> None:
        """Stop the workers."""
        self.broken = True
        self.executor.shutdown(wait=True, cancel_futures=True)


def _dumps_defs(defs: object, named: dict[int, tuple]) -> bytes:
    """The definitions pickled whole, their sheets included (named elsewhere), the maps and libraries by name."""
    inner = {i: n for i, n in named.items() if n[0] != "sheet"}
    return dumps(defs, inner, skip=defs)


# --------------------------------------------------------------------------- the worker's side

_CONSTS: dict[tuple, object] = {}  # name -> the definition, as this worker unpickled it once
_CACHES: dict[str, AI.PotentialCache] = {}  # the caller's cache token -> this worker's lasting potential cache


class _Unpickler(pickle.Unpickler):
    def persistent_load(self, pid: tuple) -> object:
        return kept_const(pid)


def loads(blob: bytes) -> object:
    """In a worker: `blob` unpickled, the definitions it names from those keep_consts() keeps."""
    return _Unpickler(io.BytesIO(blob)).load()


def keep_consts(consts: list[tuple[tuple, bytes]]) -> None:
    """In a worker: the definitions `consts` unpickled, each only the first time its name comes (then kept)."""
    if len(_CONSTS) > WORKER_CONSTS:
        _CONSTS.clear()
    for name, data in consts:
        if name not in _CONSTS:
            _CONSTS[name] = loads(data)


def worker_cache(token: str | None) -> AI.PotentialCache:
    """In a worker: its lasting potential cache for the caller's cache `token` (None: a new one, not kept)."""
    if token is None:
        return AI.PotentialCache()
    cache = _CACHES.get(token)
    if cache is None:
        while len(_CACHES) >= WORKER_CACHES:
            del _CACHES[next(iter(_CACHES))]
        cache = _CACHES[token] = AI.PotentialCache()
    return cache


def kept_const(name: tuple) -> object:
    """In a worker: the definition kept under `name` (a sheet by its definitions' name and its id)."""
    if name[0] == "sheet":
        return _CONSTS["defs", name[1]].sheets[name[2]]
    return _CONSTS[name]


def quiet_worker() -> None:
    """A worker's start: Ctrl+C is the parent's to answer (it closes the pool at exit), not each worker's.

    The console sends Ctrl+C to every process attached to it: without this, each idle worker printed a
    KeyboardInterrupt traceback when the server was stopped.
    """
    signal.signal(signal.SIGINT, signal.SIG_IGN)


def ping() -> int:
    """A warm-up task: the worker's process id (the engine is imported by then)."""
    return os.getpid()


def run_task(consts: list[tuple[tuple, bytes]], blob: bytes) -> list[float]:
    """In a worker: one move's lookahead(), the definitions `consts` unpickled only the first time."""
    keep_consts(consts)
    r, actor, sc, kw, ctx = loads(blob)
    cache = worker_cache(ctx["cache"])
    with AI.played_as_context(actor, ctx):
        return AI.lookahead(r, actor, sc, cache=cache, **kw)


# --------------------------------------------------------------------------- the program's pool


def shared() -> PlayoutPool | None:
    """The program's pool, started on the first call (None: one job, or the pool failed once).

    A pool that broke is dropped, and none is started again: the rest of the program plays in-process.
    """
    global _SHARED, _FAILED  # noqa: PLW0603  the program's one pool
    with _LOCK:
        if _SHARED is not None and _SHARED.broken:
            _SHARED, _FAILED = None, True
        if _SHARED is None and not _FAILED and jobs() > 1:
            try:
                _SHARED = PlayoutPool(jobs())
            except Exception as e:  # noqa: BLE001  no pool is no error: the playouts run in-process
                log.info("the playout pool didn't start (%r): in-process", e)
                _FAILED = True
        return _SHARED


def ready() -> PlayoutPool | None:
    """The program's pool if it is up already (never starts one: for the main thread)."""
    pool = _SHARED
    return pool if pool is not None and not pool.broken else None


def warm_up() -> None:
    """Start the program's pool in a background thread (a big fight opens), unless one job or it is up already."""
    if jobs() > 1 and _SHARED is None and not _FAILED:
        threading.Thread(target=shared, name="playpool", daemon=True).start()


def start_tracker() -> None:
    """Start multiprocessing's resource tracker before an app owns stderr (POSIX only; only with more than one job).

    The workers need it on POSIX, and it can't start once Textual has taken over stderr (as for the ratings).
    """
    if jobs() > 1 and os.name == "posix":
        from multiprocessing import resource_tracker  # noqa: PLC0415  POSIX only, and only with jobs

        resource_tracker.ensure_running()


def close() -> None:
    """Stop the program's pool (at exit; the tests between modules): the next shared() starts a new one."""
    global _SHARED, _FAILED
    with _LOCK:
        pool, _SHARED, _FAILED = _SHARED, None, False
    if pool is not None:
        pool.close()


atexit.register(close)
