"""The pick process (ai-pick-process): a fight screen's AI suggestions computed in a process of their own.

The fight screen's picks (`Inputs.suggest()`: the auto turn's, the suggest key's, the AI turn stream's) are
pure-Python work that held the GIL against the screen even in a worker thread. With the pick process up the calling
thread only waits: the whole `ai.suggest()` runs in one spawned worker per program, which plays its playouts on a
playout pool of its own (`playpool.shared()` there), so a pick is as parallel as before and the screen's process starts
no pool.

A task crosses as a playout task does: the fight's definitions by name (`playpool.Names`, pickled once, kept by the
worker), the scene and the call's arguments as values, the context a worker must set again (`ai.playout_context()`).
The ranking comes back by name too: the task's fighters by their index in the scene, the ground's objects by index,
the actor's actions by their index in its pool and the named definitions by name, so the caller gets its own objects
back (identity kept: `actions.check()`, the explanation and the panes compare by `is`) and the rest as equal copies.
The same `ai.suggest()` on the same values gives the same ranking: the process changes where the work runs, never
what it finds.

A cancel flag reaches the worker through a shared number (the task to stop); `ai.suggest()` reads it as its own flag.
`FIGHTS_AI_PROCESS=0` (`false`, `off`) keeps every pick in-process; a process that can't start or breaks is dropped
for the rest of the program, and a task that fails is computed in-process (the caller's fallback, `None` here).
"""

from __future__ import annotations

import atexit
import io
import logging
import multiprocessing
import os
import pickle
import threading
from concurrent.futures import ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool
from typing import TYPE_CHECKING

from fights.engine import ai as AI
from fights.engine import playpool
from fights.engine import resolve as R

if TYPE_CHECKING:
    from concurrent.futures import Future

log = logging.getLogger(__name__)

PROCESS_ENV = "FIGHTS_AI_PROCESS"  # 0, false or off: no pick process (every pick in-process)
OFF = frozenset({"0", "false", "off", "no"})
POLL = 0.05  # seconds between two looks at a caller's cancel flag while its pick runs
NO_TASK = -1  # the shared number when no task is to stop

_LOCK = threading.Lock()
_SHARED: PickProcess | None = None
_FAILED = False  # starting the pick process failed (or it broke): in-process for the rest of the program


def enabled() -> bool:
    """Whether the fight screen's picks go to a pick process (FIGHTS_AI_PROCESS not 0, false or off)."""
    return os.environ.get(PROCESS_ENV, "").strip().lower() not in OFF


class PickProcess:
    """One spawned worker process that computes suggest() rankings (suggest()), with a playout pool of its own."""

    def __init__(self) -> None:
        """Start the worker and wait until it has imported the engine (its playout pool starts behind, in it)."""
        ctx = multiprocessing.get_context("spawn")
        self.stop = ctx.RawValue("q", NO_TASK)  # the number of the task the worker must stop
        self.names = playpool.Names()
        self.lock = threading.Lock()  # the names and the task numbers: the screen's thread and a worker thread
        self.number = 0
        self.sent = self.done = 0  # tasks sent, and rankings that came back (the tests read them)
        self.running = 0  # tasks sent and not yet answered
        self.broken = False
        self.executor = ProcessPoolExecutor(1, mp_context=ctx, initializer=_init_worker, initargs=(self.stop,))
        try:
            self.pid = self.executor.submit(_start).result()
        except BaseException:
            self.executor.shutdown(wait=False, cancel_futures=True)
            raise

    def suggest(
        self,
        actor_id: str,
        scene: list,
        kwargs: dict,
        repeats: tuple[tuple, tuple],
        *,
        cache: AI.PotentialCache | None,
        cancel: threading.Event | None = None,
    ) -> list[dict] | None:
        """ai.suggest() for fighter `actor_id` of `scene`, computed in the worker; None: compute it in-process.

        `kwargs` are suggest()'s arguments as values (env, sides, lethal, grid, budget, order, stall, attitudes,
        goals), `repeats` the repeat penalty's (played, fingerprint) (ai.Repeats.counted()), `cache` the caller's
        lasting potentials (the worker keeps its own under the same token). Raises ai.Cancelled when `cancel` is set
        before the ranking is in; the worker stops that task.
        """
        if self.broken:
            return None
        if cancel is not None and cancel.is_set():
            raise AI.Cancelled
        actor = next(c for c in scene if R.fid(c) == actor_id)
        try:
            with self.lock:
                self.number += 1
                number = self.number
                named, consts = self.names.of(actor, kwargs.get("grid"))
                context = AI.playout_context(actor, cache if cache is not None else {})
                self.running += 1
                blob = playpool.dumps((actor_id, scene, kwargs, repeats, context), named)
                objects = self.names.objects()
            future = self.executor.submit(run_pick, consts, blob, number if cancel is not None else None)
            self.sent += 1
            try:
                answer = self._wait(future, number, cancel)
            finally:
                with self.lock:
                    self.running -= 1
            ranked = _load_answer(answer, scene, actor, objects)
        except AI.Cancelled:
            raise
        except (BrokenProcessPool, OSError, pickle.PicklingError) as e:
            log.info("the pick process broke (%r): in-process from now on", e)
            self.fail()
            return None
        except Exception as e:  # noqa: BLE001  a task's failure: this pick is computed in-process (and says why)
            log.info("a pick task failed (%r): in-process for this pick", e)
            return None
        self.done += 1
        return ranked

    def _wait(self, future: Future, number: int, cancel: threading.Event | None) -> bytes:
        """The worker's answer to task `number`; with `cancel`, looked at every POLL seconds (Cancelled once set)."""
        if cancel is None:
            return future.result()
        while True:
            try:
                return future.result(timeout=POLL)
            except TimeoutError:
                if cancel.is_set():
                    self.stop.value = number
                    future.cancel()
                    raise AI.Cancelled from None

    def busy(self) -> bool:
        """Whether a task is being computed (a new one would wait for it)."""
        return self.running > 0

    def fail(self) -> None:
        """Mark the process broken and stop it (shared() then hands out none)."""
        self.broken = True
        self.executor.shutdown(wait=False, cancel_futures=True)

    def close(self) -> None:
        """Stop the worker (and, with it, its playout pool)."""
        self.broken = True
        self.executor.shutdown(wait=True, cancel_futures=True)


class _AnswerUnpickler(pickle.Unpickler):
    """The worker's ranking read back against the caller's scene, ground, actions and named definitions."""

    def __init__(self, f: io.BytesIO, scene: list, actor: dict, objects: dict[tuple, object]) -> None:
        super().__init__(f)
        self.scene, self.objects = scene, objects
        self.ground = actor.scene.ground
        self.acts = R.all_actions(actor)

    def persistent_load(self, pid: tuple) -> object:
        kind = pid[0]
        if kind == "fighter":
            return self.scene[pid[1]]
        if kind == "ground":
            return self.ground[pid[1]]
        if kind == "act":
            return self.acts[pid[1]]
        return self.objects[pid]


def _load_answer(blob: bytes, scene: list, actor: dict, objects: dict[tuple, object]) -> list[dict]:
    """The ranking the worker pickled (answer()), its named objects the caller's own."""
    return _AnswerUnpickler(io.BytesIO(blob), scene, actor, objects).load()


# --------------------------------------------------------------------------- the worker's side

_WORKER: dict[str, object] = {}  # "stop": the shared number of the task to stop (set by the initializer)


class _Stop:
    """A task's cancel flag in the worker: set once the caller names this task as the one to stop."""

    __slots__ = ("number",)

    def __init__(self, number: int) -> None:
        self.number = number

    def is_set(self) -> bool:
        """Whether the caller asked this task to stop."""
        return _WORKER["stop"].value == self.number  # type: ignore[attr-defined]


def _init_worker(stop: object) -> None:
    """The worker's start: quiet on Ctrl+C (as a playout worker), the shared stop number kept."""
    playpool.quiet_worker()
    _WORKER["stop"] = stop


def _start() -> int:
    """The warm-up task: the worker's process id; its own playout pool starts behind it (playpool.warm_up())."""
    playpool.warm_up()
    return os.getpid()


class _AnswerPickler(pickle.Pickler):
    """A pickler that names what the caller holds itself (`named`: id() -> name)."""

    def __init__(self, f: io.BytesIO, named: dict[int, tuple]) -> None:
        super().__init__(f, protocol=pickle.HIGHEST_PROTOCOL)
        self.named = named

    def persistent_id(self, obj: object) -> tuple | None:
        return self.named.get(id(obj))


def answer(ranked: list[dict], scene: list, actor: dict, consts: list[tuple[tuple, bytes]]) -> bytes:
    """In the worker: `ranked` pickled, what the caller holds itself by name (_load_answer() reads it back).

    By name: the scene's fighters, the ground's objects, the actor's actions and the task's definitions.
    """
    named: dict[int, tuple] = {}
    for i, c in enumerate(scene):
        named.setdefault(id(c), ("fighter", i))
    for i, o in enumerate(actor.scene.ground):
        named.setdefault(id(o), ("ground", i))
    for i, a in enumerate(R.all_actions(actor)):
        named.setdefault(id(a), ("act", i))
    for name, _ in consts:
        obj = playpool.kept_const(name)
        named.setdefault(id(obj), name)
        if name[0] == "defs":
            for fid, sheet in obj.sheets.items():  # type: ignore[attr-defined]
                named.setdefault(id(sheet), ("sheet", name[1], fid))
    f = io.BytesIO()
    _AnswerPickler(f, named).dump(ranked)
    return f.getvalue()


def run_pick(consts: list[tuple[tuple, bytes]], blob: bytes, number: int | None) -> bytes:
    """In the worker: one suggest() (the definitions `consts` unpickled only the first time), its ranking pickled.

    `number` names the task for its cancel flag (None: no flag). The worker's playout pool plays the playouts.
    """
    playpool.keep_consts(consts)
    actor_id, scene, kwargs, (played, fingerprint), ctx = playpool.loads(blob)
    actor = next(c for c in scene if R.fid(c) == actor_id)
    cache = playpool.worker_cache(ctx["cache"]) if ctx["cache"] is not None else None
    with AI.played_as_context(actor, ctx):
        ranked = AI.suggest(
            actor,
            scene,
            **kwargs,
            repeats=AI.Repeats.counted(actor_id, fingerprint, played),
            cache=cache,
            pool=playpool.shared(),
            cancel=_Stop(number) if number is not None else None,
        )
    return answer(ranked, scene, actor, consts)


def worker_pool_state() -> tuple[bool, int]:
    """In the worker: whether its playout pool is up, and the playout tasks it played (the tests ask)."""
    pool = playpool.ready()
    return pool is not None, pool.played if pool is not None else 0


# --------------------------------------------------------------------------- the program's pick process


def shared() -> PickProcess | None:
    """The program's pick process, started on the first call (None: switched off, or it failed once).

    A process that broke is dropped, and none is started again: the rest of the program picks in-process.
    """
    global _SHARED, _FAILED  # noqa: PLW0603  the program's one pick process
    with _LOCK:
        if _SHARED is not None and _SHARED.broken:
            _SHARED, _FAILED = None, True
        if _SHARED is None and not _FAILED and enabled():
            try:
                _SHARED = PickProcess()
            except Exception as e:  # noqa: BLE001  no process is no error: the picks run in-process
                log.info("the pick process didn't start (%r): in-process", e)
                _FAILED = True
        return _SHARED


def ready() -> PickProcess | None:
    """The program's pick process if it is up and idle (never starts one, never queues: for the screen's thread)."""
    proc = _SHARED
    return proc if proc is not None and not proc.broken and not proc.busy() else None


def in_use() -> bool:
    """Whether the fight screen's picks go to the pick process (up, or on and not failed).

    The screen's process then warms no playout pool of its own.
    """
    proc = _SHARED
    if proc is not None:
        return not proc.broken
    return enabled() and not _FAILED


def warm_up() -> None:
    """Start the program's pick process in a background thread (a fight opens), unless off or up already."""
    if enabled() and _SHARED is None and not _FAILED:
        threading.Thread(target=shared, name="pickproc", daemon=True).start()


def start_tracker() -> None:
    """Start multiprocessing's resource tracker before an app owns stderr (POSIX only; only when the process is on).

    The worker (and its playout pool) need it on POSIX, and it can't start once Textual has taken over stderr.
    """
    if enabled() and os.name == "posix":
        from multiprocessing import resource_tracker  # noqa: PLC0415  POSIX only, and only when on

        resource_tracker.ensure_running()


def close() -> None:
    """Stop the program's pick process (at exit; the tests): the next shared() starts a new one."""
    global _SHARED, _FAILED
    with _LOCK:
        proc, _SHARED, _FAILED = _SHARED, None, False
    if proc is not None:
        proc.close()


atexit.register(close)
