## 1. Delay state and keys

- [x] 1.1 Add `DELAYS` and `MIN_DELAY` next to `DELAY` in `fight.py`, and `delay` to `FightApp.__init__` (None ->
  `DELAY`)
- [x] 1.2 Use `max(self.delay, MIN_DELAY)` in `start_auto()` instead of `DELAY`
- [x] 1.3 Add the `plus`/`equals_sign` -> `faster` and `minus` -> `slower` bindings with a shared stepping helper (
  ladder, off-ladder start, ends); each change logs, notifies, updates the sub-title and calls `save_settings()`
- [x] 1.4 Add `update_subtitle()` (ground objects plus `AI delay N s` while `self.auto` is non-empty) and call it where
  the sub-title is set and when `self.auto` changes

## 2. Settings and command line

- [x] 2.1 Add `delay` to `settings()` and to `load_settings()` (default `DELAY` for older files)
- [x] 2.2 Add `--delay SECONDS` to `main()` (float, `p.error` for negative or non-finite), resolve option > saved >
  `DELAY`, pass it to `FightApp`, and mention it in the `--resume` help and the module docstring

## 3. Tests (`tests/test_fight.py`)

- [x] 3.1 `+`/`-` step through the ladder, stop at both ends, and start from an off-ladder `--delay` value
- [x] 3.2 `start_auto()` schedules with the app's delay (0 uses `MIN_DELAY`), and an already scheduled turn keeps its
  old delay
- [x] 3.3 `--delay` validation (negative, non-numeric) through `main()`/the parser
- [x] 3.4 Settings round trip: a change is saved, `--resume` restores it, `--delay` wins, an older file loads with the
  default
- [x] 3.5 The sub-title shows the delay only while someone is AI-played
- [x] 3.6 Run `uv run pytest -n auto`; existing tests that monkeypatch `F.DELAY` still pass

## 4. Docs

- [x] 4.1 Update `CLAUDE.md` (the auto-play bullet, the saved settings list in the `fight.settings` paragraph, the
  Commands block with `--delay`) and the `README.md` auto-play sentence
