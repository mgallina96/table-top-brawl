## Why

The repository root mixes three kinds of thing: eleven Python modules, seven data folders (`common_actions/`, `common_objects/`, `common_creatures/`, `fighters/`, `maps/`, `scenarios/`, `tiles/`) plus the fight logs (`logs/`), and the project's docs and config. A newcomer can't tell the apps from the engine, or code from data, and every new data kind adds another top-level folder. Grouping the data under one folder and the engine under one package makes the layout say what each part is, and makes the "the engine stays free of UI code" rule visible in the tree instead of only in CLAUDE.md.

## What Changes

- **BREAKING (paths)**: all data moves under `data/`:
  - `common_actions/` → `data/common/actions/`, `common_objects/` → `data/common/objects/`, `common_creatures/` → `data/common/creatures/`;
  - `fighters/` → `data/fighters/`, `maps/` → `data/maps/`, `scenarios/` → `data/scenarios/`, `tiles/` → `data/tiles/`;
  - fight logs and fight folders: `logs/` → `data/logs/` (the CLI's scratch fight: `data/logs/cli/`), still gitignored.
- **BREAKING (modules)**: the engine modules move into a package `engine/`: `resolve`, `ai`, `rating`, `balance`, `schema`, `vocab`, `tilesets`, `objectives`. Imports become `from engine import resolve as R` (the short aliases stay).
- The fight screen's map module `mapview.py` moves into a second package, `ui/` (`from ui import mapview as MV`), so `engine/` holds no Textual code at all.
- `fight.py` and `editor.py` stay at the root as the two apps.
- **BREAKING (commands)**: the engine's command lines run as modules: `uv run python -m engine.resolve act ...`, `uv run python -m engine.rating ...`, `uv run python -m engine.balance ...`. Their options don't change.
- Every default path follows the move; every `--common`, `--fighters`, `--maps`, `--scenarios`, `--tiles`, `--fight`, `--resume` option keeps working with any folder.
- Scenario files keep naming sheets as `fighters/<name>.json` and maps by file name: those resolve against `data/` now.
- `--resume` of a fight whose recorded sheet paths point to the old `fighters/` folder finds the sheet by name in the current fighters folder.
- Tests, benchmarks, the `brawl-character` skill, CLAUDE.md, `docs/dev/`, the specs, the README and the user manual (if `add-user-manual` has landed) are updated to the new paths and commands.

## Capabilities

### New Capabilities
<!-- none -->

### Modified Capabilities
- `resolve-cli`: how the command line is run and its default data and fight locations.
- `data-validation`: the common data folders' locations.
- `objects`, `creatures`: the common template folders' locations.
- `grid-movement`: the maps folder.
- `scenarios`: the scenarios folder and how scenario files' relative sheet and map paths resolve.
- `fight-screen`: default fighters, maps, scenarios, tiles and logs folders; resuming fights recorded with the old paths.
- `fight-state`: where the CLI's scratch fight lives.
- `editor`: default folders for maps, scenarios and fighters.
- `balance-analysis`, `strength-rating`: how the command lines are run.
- `action-resolution`, `narration-output`, `fight-ai`: only where a requirement names a moved file.

## Impact

- Code: `git mv` of eight modules into `engine/`, `mapview.py` into `ui/`, the data folders into `data/`; every import and default path in `engine/`, `ui/`, `fight.py`, `editor.py`, `tests/` and the skill's scripts; `.gitignore` (`data/logs/`); `pyproject.toml` (pytest's `pythonpath` stays `.`).
- No behaviour change beyond paths and how the command lines are started: same rules, same AI, same seeds and results (`frozen_ai.json` unchanged).
- Local fight logs are gitignored, so they don't move with the branch: after merging, move `logs/` to `data/logs/` by hand to keep resuming old fights.
- Docs: CLAUDE.md (commands, module map, rules that bite), `docs/dev/*`, `openspec/config.yaml` (house rules naming modules and paths), the specs (via this change's deltas), `README.md`, `docs/manual/` and its scripts.
- Ordering: lands after `add-user-manual` (which writes many paths and commands); open changes still in `openspec/changes/` that name old paths are updated to the new ones in this change.
