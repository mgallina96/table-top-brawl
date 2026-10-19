## Context

Today every module sits at the root and finds its data next to itself: `resolve.HERE = Path(__file__).parent` and `COMMON_PATH = HERE / "common_actions"`, `MAPS_PATH = HERE / "maps"`, `SCENARIOS_PATH = HERE / "scenarios"`, `CLI_FIGHT = HERE / "logs" / "cli"`; `tilesets.TILES_PATH`, `fight.LOG_DIR`, `fight.FIGHTERS_PATH = R.HERE / "fighters"`, `editor.FIGHTERS_PATH`, `editor.MIRROR_PATH` and `balance.BUILDER_PATH` do the same. Scenario files name their map by file name (`"map": "alley.json"`) and preset sheets as `fighters/<name>.json`, resolved by `resolve_scenario_path()` against the scenario's folder and then `scenario_map_bases()` = `(MAPS_PATH, HERE)` or `scenario_sheet_bases()` = `(HERE,)`. Modules import each other by top-level name (`import resolve as R`, `import ai as AI`, `import balance as B`, `import rating as RT`, `import objectives as OB`, `import mapview as MV`), and the tests import and monkeypatch them the same way (`R.CLI_FIGHT`, `fight.LOG_DIR`, `R.COMMON_PATH`). `pyproject.toml` sets pytest's `pythonpath = ["."]`. The rating's duels run in a `ProcessPoolExecutor`, so its workers import the modules by name. A fight's settings record its sheets as absolute paths; `--resume` already falls back to a sheet next to the settings file.

## Goals / Non-Goals

**Goals:**
- Root holds the two apps, the packages, `data/`, `docs/`, `tests/`, `openspec/`, `next_features/` and the project files: nothing else.
- `engine/` contains no Textual import; `ui/` holds Textual code shared by the apps.
- Every default location derives from one place, so a future move is one line.
- Same results: same seeds, same outcomes, same ratings, `frozen_ai.json` untouched.
- History preserved: `git mv` for every moved file, in commits that only move, so `git log --follow` and blame keep working.

**Non-Goals:**
- No change to rules, the AI, the apps' screens or the data's content.
- No split of the big modules (`resolve.py`, `fight.py`, `editor.py`) into smaller ones.
- No installable distribution (`[project.scripts]`, a build backend): `python -m` from the root is enough.
- The `brawl-character` skill's folder layout (`references/common_actions/`, `references/common_objects/`) stays: only what it points to changes.
- Local fight logs are not migrated by code.

## Decisions

### Layout

```
fight.py, editor.py            the apps (entry points: uv run python fight.py / editor.py)
engine/                        __init__.py (empty), paths.py, resolve.py, ai.py, rating.py, balance.py,
                               schema.py, vocab.py, tilesets.py, objectives.py
ui/                            __init__.py (empty), mapview.py
data/
  common/actions/  common/objects/  common/creatures/
  fighters/  maps/  scenarios/  tiles/
  logs/                        gitignored (fight folders, the CLI's logs/cli scratch fight)
docs/  tests/  openspec/  next_features/  .claude/  pyproject.toml  uv.lock  README.md  CLAUDE.md
```

`data/common/` groups the three common folders because they are one idea (the shared library every sheet builds on); the three names lose their `common_` prefix inside it. Alternative: flat `data/common_actions/`; rejected by the user for the nested form.

### One place for the locations: `engine/paths.py`

`engine/paths.py` defines `ROOT = Path(__file__).resolve().parent.parent`, `DATA = ROOT / "data"` and the folders under it (`COMMON_ACTIONS`, `COMMON_OBJECTS`, `COMMON_CREATURES`, `FIGHTERS`, `MAPS`, `SCENARIOS`, `TILES`, `LOGS`) and `SKILL = ROOT / ".claude" / "skills" / "brawl-character"`. The modules keep their own constants (`R.COMMON_PATH`, `R.MAPS_PATH`, `R.CLI_FIGHT`, `fight.LOG_DIR`, `TILES_PATH`, ...) set from `paths`, because the command lines and the tests reassign those (`R.COMMON_PATH = Path(args.common)`, conftest's `R.CLI_FIGHT`): renaming them would touch every test for nothing. `R.HERE` goes away; each use is replaced by the `paths` name it meant (`ROOT` or `DATA`).

Alternative: compute `ROOT` in each module (`Path(__file__).parent.parent`). Rejected: eight copies of the same guess, and the next move breaks them all.

### Scenario paths resolve against `data/`

`scenario_map_bases()` becomes `(MAPS_PATH, DATA, ROOT)` and `scenario_sheet_bases()` becomes `(DATA, ROOT)`. A shipped scenario's `"fighters/aida_grassi.json"` then finds `data/fighters/aida_grassi.json` without editing the file, and a path written relative to the root (`data/fighters/x.json`, `tests/fixtures/...`) still works. The editor's two overrides (`(self.maps_root, R.HERE)`, `(Path(self.fighters_root).parent, R.HERE)`) use `ROOT` in place of `HERE`. The scenarios' JSON is not rewritten; the editor keeps writing preset sheets relative to the fighters folder's parent, so a new scenario still says `fighters/<name>.json`.

### Imports: absolute, package-qualified, same aliases

Every import becomes `from engine import resolve as R`, `from engine import ai as AI`, `from ui import mapview as MV` (and `from ui.mapview import (...)` for fight.py's re-exports), keeping the alias each file uses today, so the bodies don't change. Inside `engine/` the imports are absolute too (`from engine import schema as S`), not relative: one form everywhere, and `python -m engine.resolve` works because `-m` puts the root on `sys.path`. The packages' `__init__.py` files are empty: no re-exports, so `import engine` costs nothing and there is one name per module.

The ProcessPoolExecutor workers unpickle functions by their qualified module name (`engine.rating.<fn>`), which spawn re-imports from the root on `sys.path`; the parallel-equals-serial rating test covers it. When `rating` itself runs as `__main__` (`python -m engine.rating`), its functions pickle as `__main__.<fn>`; spawn re-runs the main module in each worker as `__mp_main__` and multiprocessing maps `__main__` to it, as it does for `python rating.py` today. The implementation checks this with a `-j 2` run.

### Command lines: `python -m`

`uv run python -m engine.resolve ...`, `uv run python -m engine.rating ...`, `uv run python -m engine.balance ...`. Each module keeps `if __name__ == "__main__": sys.exit(main())`. The apps stay `uv run python fight.py` / `editor.py`. Alternative: `[project.scripts]` entry points; rejected: it needs a build backend and an installed project for three commands. Alternative: root shims; rejected: they bring the clutter back.

### Resuming fights recorded with the old paths

`--resume` tries, for each recorded sheet path that doesn't exist: the sheet next to the settings file (as today), then a file of the same name in the fighters folder (`--fighters`, default `data/fighters/`). A fight recorded as `.../Fights/fighters/zoie_ross.json` resumes with `data/fighters/zoie_ross.json`. This is general (it also covers a renamed fighters folder), not a one-off migration.

### Moves in their own commits

1. `git mv` the data folders and the modules, nothing else (the tree doesn't run at this commit);
2. fix imports and paths until the tests pass;
3. docs, specs, skill, open changes.

Squash-merging the PR would lose the separation; the PR body asks for a merge commit.

### What else follows the paths

- `.gitignore`: `logs` → `data/logs/`.
- `tests/conftest.py`, every test, the benchmarks and `tests/fixtures/standoff_warehouse.json` (its `"map": "maps/warehouse.json"` and `fighters/...` sheets resolve through the bases above; the `_doc` text is updated).
- `test_data.py`'s skill mirror check compares `data/common/actions` and `data/common/objects` with the skill's `references/common_actions` and `references/common_objects`.
- The skill: `SKILL.md`, `references/action_schema.md`, `scripts/build_character.py` (any default path to the repo's folders).
- `openspec/config.yaml` (module map, house rules' commands and paths), CLAUDE.md, `docs/dev/*`, `.claude/agents/change-implementer.md`, the `opsx` commands that name paths, `next_features/` notes.
- `README.md` and `docs/manual/` with its generator and screenshot scripts, if `add-user-manual` has merged (the manual's test checks that named files and flags exist, so it catches what is missed).
- Open changes in `openspec/changes/` (not `archive/`): their proposals, designs, tasks and delta specs say the new paths and module names.

## Risks / Trade-offs

- [A path built from `HERE` is missed and points into `engine/`] → `R.HERE` is removed, so a leftover use fails loudly; a test asserts every `paths` folder exists and every default (`R.COMMON_PATH`, `R.MAPS_PATH`, `R.SCENARIOS_PATH`, `TILES_PATH`, `fight.FIGHTERS_PATH`, `fight.LOG_DIR`, `editor.FIGHTERS_PATH`, `editor.MIRROR_PATH`, `balance.BUILDER_PATH`) is under `ROOT`.
- [`engine/` gains a Textual import later] → a test imports every `engine` module in a fresh interpreter and asserts `textual` is not in `sys.modules`.
- [Open branches and changes conflict with the moves] → land after `add-user-manual`; git follows renames when merging later branches, but imports in new code must be fixed by hand.
- [Old fight logs stay in `logs/`] → the user moves them by hand after the merge (`logs/` → `data/logs/`); the resume fallback handles their sheet paths.
- [Obsidian links into the repo's folders (from `../People`, `../Scenes`) break] → none are known; noted in the PR for the user to check.

## Migration Plan

After the merge, on the main checkout: `git pull`, then move the local logs (`mv logs data/logs`), and remove the empty old folders git leaves behind if any (`__pycache__` directories). No data rewrite. Rollback: revert the merge commit.
