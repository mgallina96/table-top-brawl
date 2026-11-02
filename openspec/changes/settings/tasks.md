## 1. Settings in the engine

- [ ] 1.1 `src/fights/engine/settings.py` (no Textual): `Setting` (id, name, folder, extends, hide), reading
  `data/settings/*/setting.json` through a pydantic model in `schema.py` (`name`, `extends`, `hide`, `_` notes),
  `data/settings.json` (`default`), the flat root as the implicit `default` setting
- [ ] 1.2 The chain (own first) and `Layers` (ordered folders of one kind, hidden keys of that kind, `.own`); a plain
  folder converts to a one-layer `Layers`
- [ ] 1.3 Choosing the active setting: `--setting` (id or name, ignoring case), `FIGHTS_SETTING`, `default`, the only
  one; the errors of the spec ("unknown setting 'x' (known: ...)", asking for `--setting`)
- [ ] 1.4 `activate(setting)`: reassign every folder constant copied from `paths.py` (`R.COMMON_PATH`,
  `R.COMMON_OBJECTS_PATH`, `R.COMMON_CREATURES_PATH`, `R.MAPS_PATH`, `R.FIGHTERS_PATH`, `R.SCENARIOS_PATH`,
  `R.TOURNAMENTS_PATH`, `R.CAMPAIGNS_PATH`, `tilesets.TILES_PATH`, the apps' `FIGHTERS_PATH`/`TILESETS_PATH`) and
  `R.reload_library()`; `paths.py` gets `SETTINGS` and the setting file's path
- [ ] 1.5 `paths.LOGS` and `paths.EXPORTS` stay at the data root

## 2. Loaders through the layers

- [ ] 2.1 `FN.data_files`, `files_named`, `find_by_name`, `find_moved` accept `Layers`: stem merge (own first), hidden
  stems skipped, ambiguity only between different stems
- [ ] 2.2 `R.load_entries` / `checked_entries` over `Layers`: duplicates refused within one layer, a child entry
  replacing an ancestor's by identity, hidden keys dropped; `R.library()` keyed by the full `Layers`
- [ ] 2.3 `scenario_map_bases()` / `scenario_sheet_bases()` and the tournament and campaign loaders resolve links
  against each layer's setting folder, then by uuid stem across them; `steps/migrate.py`'s roots use the layers
- [ ] 2.4 Tests (`tests/test_settings.py` on `tests/fixtures/settings/`): two shipped-like settings; a flat data root;
  an unknown key; an override; an addition; same stem in another subfolder; hiding an action; a grandchild brings it
  back; hiding a map; a child scenario on a base map; an overridden map; a save from before the split
- [ ] 2.5 Tests (data-validation, data-file-names): duplicate across files (one layer); same id in a parent; a new map
  gets a uuid name (own folder); a readable name still loads; a sheet by name; ambiguous name; an override is not
  ambiguous

## 3. The programs

- [ ] 3.1 `--setting` on `fight`, `editor`, `fights-resolve`, `fights-rating`, `fights-balance`; `activate()` before
  the per-folder options are applied, so a folder option replaces its kind
- [ ] 3.2 `fight.settings`, `tournament.json` (`tournament.py`) and `campaign.json` (`campaign.py`) write `setting`;
  resume activates it, refuses a conflicting `--setting` ("this run belongs to the setting base") and an unknown one;
  no `setting` means the default
- [ ] 3.3 Tests (settings): the default; picked on the command line; an unknown setting; a folder option wins;
  resuming in its setting; a conflicting option; an older save

## 4. The lint

- [ ] 4.1 `balance.setting_errors()` (errors and warnings of the spec) wired into `fights-balance` and the editor's
  checks; each setting's merged library linted as one library
- [ ] 4.2 Tests: a cycle; a hide that hides nothing; an unknown kind

## 5. The start menu

- [ ] 5.1 `ui/fight/start.py`: the active setting's name under the buttons, `s` and the settings list (name and chain),
  Enter activates for the run, Esc back; the key in the keys screen with its group
- [ ] 5.2 Resume list: each run's setting name; Enter activates the run's setting; an unknown setting is unusable
- [ ] 5.3 Tests (`tui_fight`): bare fight; new; another setting; nothing to resume; the command line skips it; newest
  first; going on with a fight; a run of another setting; a broken folder; a missing setting

## 6. The editor

- [ ] 6.1 `--setting`, the setting's name in the header; lists from the merged library, inherited records dimmed
  "from base", overrides marked "overrides base"; new records into the own folder
- [ ] 6.2 Saving an inherited record writes the override (one-file: same name, same relative subfolder; pool entry:
  the own pool file, created when missing); mirror only when saving into base's own common folders
- [ ] 6.3 Delete: an own override removes the own copy; an inherited record asks "Hide <name> in this setting?" and
  adds `<kind>/<key>` to `hide`, keeping `setting.json`'s indent and newline
- [ ] 6.4 Tests (`tui_editor`): mirror on save; objects mirrored; not from another setting; inherited actions; a new
  sheet; changing a base action in a child; changing a base map in a child; dropping an override; hiding a base
  creature

## 7. The data

- [ ] 7.1 `git mv data/common data/tiles data/settings/base/`; `git mv data/fighters data/maps data/scenarios
  data/tournaments data/campaigns data/settings/modern-city/`; `setting.json` for both (Base; Modern City extends
  base); `data/settings.json` `{"default": "modern-city"}`; `.gitignore` still covers `data/logs/` and `data/exports/`
- [ ] 7.2 `fights-uuid-names` plans per setting folder when `--data` has `settings/`
- [ ] 7.3 The skill mirror points at `data/settings/base/common/`; `.claude/skills/brawl-character/SKILL.md` names
  `data/settings/<setting>/fighters/` and `data/settings/base/common/creatures/`
- [ ] 7.4 `tests/fixtures/settings/` (base with a few actions, a map and a sheet; child extending it; `settings.json`)
- [ ] 7.5 `tests/test_shipped_data.py` per setting, the setting lint, the mirror against base; tests: a broken file,
  a lint warning, smoke fights, a broken setting
- [ ] 7.6 Test (test-suite): without the variable, the default locations are in modern-city's chain and the logs in
  `data/logs/` (subprocess with `FIGHTS_DATA` unset, paths only)
- [ ] 7.7 Test (settings): playing as before (the default setting is modern-city and every shipped scenario loads in it)

## 8. Docs

- [ ] 8.1 New `docs/manual/settings.md` (what a setting is, `setting.json`, override and hide, choosing one, saves);
  links from `docs/manual/README.md` and `getting-started.md`; every path to `data/<kind>/` in the manual updated
- [ ] 8.2 `docs/manual/command-line.md`: `--setting` on every command, `FIGHTS_SETTING`; `docs/manual/editor.md`:
  inherited records, overrides, hiding; `uv run python docs/manual/generate.py` (the setting file's fields)
- [ ] 8.3 Screenshots: `uv run python docs/manual/screenshots.py --only start-menu`, `--only start-resume`,
  `--only editor-action`, `--only editor-folders`
- [ ] 8.4 `docs/dev/architecture.md`: settings and layers in "The model"/modules, why `activate()` reassigns
  constants, the merge keys and the pitfall of a copied constant; CLAUDE.md: layout (`data/settings/`), the mirror rule
  (base's common folders), `--setting` in Commands
- [ ] 8.5 `uv run ruff format . && uv run ruff check --fix .`; `uv run python tests/select.py --run` green
