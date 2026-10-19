## 1. Fix

- [x] 1.1 `editor.py` `EditorApp.__init__()`: start the resource tracker only when `RATING_JOBS > 1 and os.name == "posix"`, with a comment saying why

## 2. Tests

- [x] 2.1 `tests/test_editor.py`: with `RATING_JOBS = 2`, the app builds under `os.name == "nt"` without calling `resource_tracker.ensure_running` (spy), and calls it once under `"posix"`
- [x] 2.2 `uv run pytest -n auto` passes locally on Windows with no failure (`test_strength_panel` included); CI green

## 3. Docs

- [x] 3.1 `docs/dev/editor.md` (the tracker note) and `docs/dev/testing.md` (drop the known Windows failure)
- [x] 3.2 `docs/manual/screenshots.py`: the `RATING_JOBS = 1` workaround is no longer needed on Windows; drop it, or keep it with an updated comment (same rating)
