## Why

Everything but a scenario needs command-line arguments: a tournament needs `--tournament NAME`, a saved fight or
tournament needs `--resume data/logs/<folder>`, a free fight needs the sheet paths. Bare `uv run fight` only opens
the scenario picker. A start menu makes the fight screen playable without remembering folder names or flags.

## What Changes

- **Bare `uv run fight`** (no sheets, `--creature`, `--resume`, `--scenario` or `--tournament`) opens a **start
  menu** instead of the scenario picker. Every command-line option keeps working as today and skips the menu.
- **Resume**: the menu lists what can be resumed from the logs folder (`--logs`, default `data/logs/`), newest first:
  free fights, scenario fights and tournaments, each with its kind, name (the scenario's or tournament's name, else
  the fighters' names), when it started, and how far it got (the round; a tournament's next match or its winner).
  Enter goes on with it, exactly as `--resume <folder>` does.
- **New**:
  - **Fight**: pick two or more fighters from the fighters folder and any number of common creatures, then the fight
    starts with the map picker over the maps folder (as `--maps` does today); sides, AI and placement go through the
    screens the fight already has.
  - **Scenario**: the scenario picker and slot screen, as bare `uv run fight` opens today.
  - **Tournament**: a list of the tournaments folder's tournaments (an unusable one listed with its first problem),
    with a summary of the highlighted one (format, entrants, rounds, recovery); Enter starts it, as `--tournament`.
- **Back to the menu**: when something started from the menu ends or is quit, the menu comes back (its own `q` or
  ctrl+q quits the program). Started from the command line, the program exits as today.
- **The manual**: the getting-started and playing pages start from the menu; a screenshot of it; its keys in the
  generated reference.

## Capabilities

### New Capabilities

(none: the menu is part of the fight screen)

### Modified Capabilities

- `fight-screen`: the start menu (resume, new fight, new tournament), what bare `fight` opens, returning to the menu.
- `scenarios`: the scenario picker is reached from the menu (and no longer opened directly by bare `fight`).
- `user-docs`: the README and the players' pages start from the menu; the start menu's screenshot and keys.

## Impact

- New: `src/fights/ui/fight_start.py` (the menu app and its screens; Textual, beside `fight_tournament.py`); tests
  `tests/test_start_menu.py` (`tui_fight`); a fixture logs folder built in `tmp_path` by the tests (no committed
  fight logs).
- Changed: `src/fights/fight.py` (`main()` dispatches to the menu, and runs what it returns through the existing
  paths: `_main_picker()` / `run_scenario()`, `FT.run_tournament()` / `FT.resume_tournament()`, the free-fight path
  with the sheets and creatures picked), `src/fights/ui/fight_tournament.py` (only if a tournament needs starting
  from a path rather than `args`), `docs/manual/` (getting started, playing, tournaments, keys; a `start-menu` shot),
  `README.md`, `docs/dev/fight-screen.md`.
- No engine change, no AI change.
