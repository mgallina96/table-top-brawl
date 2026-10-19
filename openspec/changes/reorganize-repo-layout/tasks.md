## 1. Moves (one commit, `git mv` only)

- [ ] 1.1 Start after `add-user-manual` has merged (branch from the `origin/main` that has it)
- [ ] 1.2 `git mv` `common_actions/` → `data/common/actions/`, `common_objects/` → `data/common/objects/`, `common_creatures/` → `data/common/creatures/`, and `fighters/`, `maps/`, `scenarios/`, `tiles/` → `data/`
- [ ] 1.3 `git mv` `resolve.py`, `ai.py`, `rating.py`, `balance.py`, `schema.py`, `vocab.py`, `tilesets.py`, `objectives.py` → `engine/`; `mapview.py` → `ui/`; add empty `engine/__init__.py` and `ui/__init__.py`
- [ ] 1.4 Commit the moves alone

## 2. Paths and imports

- [ ] 2.1 `engine/paths.py`: `ROOT`, `DATA`, `COMMON_ACTIONS`, `COMMON_OBJECTS`, `COMMON_CREATURES`, `FIGHTERS`, `MAPS`, `SCENARIOS`, `TILES`, `LOGS`, `SKILL`
- [ ] 2.2 Set the modules' own constants from `paths` (`R.COMMON_PATH`, `R.COMMON_OBJECTS_PATH`, `R.COMMON_CREATURES_PATH`, `R.CLI_FIGHT`, `R.MAPS_PATH`, `R.SCENARIOS_PATH`, `tilesets.TILES_PATH`, `balance.BUILDER_PATH`, `fight.LOG_DIR`, `fight.FIGHTERS_PATH`, `editor.FIGHTERS_PATH`, `editor.MIRROR_PATH`); remove `R.HERE` and replace each use with `ROOT` or `DATA`
- [ ] 2.3 `scenario_map_bases()` → `(MAPS_PATH, DATA, ROOT)`, `scenario_sheet_bases()` → `(DATA, ROOT)`; the editor's overrides use `ROOT` in place of `R.HERE`; the shipped scenarios' JSON is unchanged
- [ ] 2.4 Imports everywhere (`engine/`, `ui/`, `fight.py`, `editor.py`, `tests/`, benchmarks) become `from engine import X as ALIAS` / `from ui import mapview as MV` / `from ui.mapview import (...)`, keeping each file's aliases; any import inside a function too
- [ ] 2.5 `--resume`: a recorded sheet that is missing is looked for next to the settings, then by file name in the fighters folder (`--fighters`, default `data/fighters/`)
- [ ] 2.6 `.gitignore`: `logs` → `data/logs/`
- [ ] 2.7 The skill: `build_character.py`, `SKILL.md`, `references/action_schema.md` name the new paths and commands; the mirror folders keep their names

## 3. Tests

- [ ] 3.1 Update `tests/conftest.py`, every test, the benchmarks and `tests/fixtures/standoff_warehouse.json` (`_doc` text) to the new imports and paths; `test_data.py`'s mirror check compares `data/common/{actions,objects}` with the skill's references
- [ ] 3.2 New test: importing every `engine` module in a fresh interpreter (subprocess) loads no `textual` module
- [ ] 3.3 New test: every `paths` folder exists, and every default constant listed in 2.2 is under `paths.ROOT` (none under `engine/` or `ui/`)
- [ ] 3.4 New test: a shipped scenario's `"fighters/<name>.json"` preset and `"map": "alley.json"` resolve under `data/`
- [ ] 3.5 New test: resuming a fight whose settings name a missing `.../fighters/x.json` finds `x.json` in the fighters folder
- [ ] 3.6 New test: `python -m engine.resolve --help`, `-m engine.rating --help` and `-m engine.balance --help` exit 0 (subprocess)
- [ ] 3.7 `uv run pytest -n auto` passes; `tests/stress.sh`; `uv run python tests/bench_grid.py --check` (frozen_ai.json must match unchanged: no behaviour change)
- [ ] 3.8 By hand: `uv run python -m engine.rating data/fighters/aida_grassi.json --creature wolf -n 4 -j 2` runs its workers; `uv run python fight.py --scenario dogs_in_the_alley` and `uv run python editor.py` start

## 4. Docs

- [ ] 4.1 CLAUDE.md: what-this-is paragraph (packages, data folder), the Commands section (`python -m engine.*`, `data/fighters/*.json`), test rules (`data/fighters/*.json`, `data/common/*`), Rules that bite (paths)
- [ ] 4.2 `docs/dev/*`: module and path names (`engine/`, `ui/`, `engine/paths.py`, `data/...`); `docs/dev/testing.md` lists the new tests
- [ ] 4.3 `openspec/config.yaml`: the context's module map and the house rules' commands and paths; `.claude/agents/change-implementer.md` and `.claude/commands/opsx/*` / `.claude/skills/openspec-*` where they name paths
- [ ] 4.4 `README.md`, `docs/manual/*.md`, `docs/manual/generate.py`, `docs/manual/screenshots.py`: new commands and paths; regenerate the generated sections; the manual's tests pass
- [ ] 4.5 Open changes in `openspec/changes/` (not `archive/`): proposals, designs, tasks and delta specs say the new paths and module names
- [ ] 4.6 `next_features/` notes: paths and commands
- [ ] 4.7 PR description: ask for a merge commit (not squash) to keep the move commit; the after-merge step (`mv logs data/logs` on the main checkout); a note to check Obsidian links into the repo's folders
