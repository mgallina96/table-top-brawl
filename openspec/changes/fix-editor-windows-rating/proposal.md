## Why

On Windows the editor doesn't start whenever its strength rating would use worker processes, which is any machine with more than two cores (`RATING_JOBS = cpu_count - 1`). `EditorApp.__init__()` calls `multiprocessing.resource_tracker.ensure_running()` before Textual takes over stderr, which is needed on Linux and macOS. On Windows the resource tracker is a POSIX-only helper, so the call fails with `ModuleNotFoundError: No module named '_posixsubprocess'`. The same failure is the one test that has always failed locally, `tests/test_editor.py::test_strength_panel`. With the call skipped, that test passes on Windows, worker processes included.

## What Changes

- The editor starts the resource tracker only where multiprocessing uses one (`os.name == "posix"`). On Windows it doesn't, and the rating's process pool works without it.
- A test that the editor builds with `RATING_JOBS > 1` on every platform, plus a check that the tracker is started on POSIX and not called on Windows (both platforms simulated through `os.name`).
- `docs/dev/testing.md` and `docs/dev/editor.md` drop the note about the Windows-only failure. `docs/manual/screenshots.py` no longer needs to force `RATING_JOBS = 1` on Windows (keep or drop it; the rating is the same either way).

## Capabilities

### New Capabilities
<!-- none -->

### Modified Capabilities
- `editor`: the editor starts on every platform with the rating in worker processes.

## Impact

- `editor.py` (`EditorApp.__init__`), `tests/test_editor.py`, `docs/dev/editor.md`, `docs/dev/testing.md`, optionally `docs/manual/screenshots.py`.
- No behaviour change on Linux or macOS. No AI or rating change.
