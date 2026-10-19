## Context

`editor.RATING_JOBS = max(1, cpu_count - 1)`. The strength panel calls `RT.rate(..., jobs=RATING_JOBS)`, which plays duels in a `ProcessPoolExecutor` (`rating.pool_for()`). On POSIX the pool's workers need multiprocessing's resource tracker, and the tracker can't be started once Textual has replaced stderr, so `EditorApp.__init__()` starts it early. On Windows, `resource_tracker.ensure_running()` imports `_posixsubprocess`, which doesn't exist there, so the app fails while it is being built. Running `tests/test_editor.py::test_strength_panel` with the call replaced by a no-op passes on Windows (4 s, worker processes and all).

## Goals / Non-Goals

**Goals:** the editor starts on Windows, and its rating uses worker processes there too.

**Non-Goals:** no change to how the rating runs, to `RATING_JOBS`, or to POSIX behaviour.

## Decisions

- Guard the call: `if RATING_JOBS > 1 and os.name == "posix":`. `os.name` rather than `sys.platform`, because the tracker exists on every POSIX system (Linux, macOS) and is unused only on Windows (`nt`). The comment explains why.
- Alternative: wrap the call in `try/except ImportError`. Rejected: it would hide a real failure on POSIX.
- Test: monkeypatch `editor.os.name` to `"nt"` with `RATING_JOBS = 2` and a spy on `resource_tracker.ensure_running`. The app builds and the spy isn't called. Under `"posix"` the spy is called once. `test_strength_panel` stays as it is and now passes on Windows.

## Risks / Trade-offs

- [A future Python starts using a tracker on Windows] → the pool would start it itself, before Textual. The concern is only stderr on POSIX.
