## Why

Every piece of content lives in one library: `data/common/`, `data/fighters/`, `data/maps/`, ... A second setting (a
fantasy world, another city) would either mix its swords and spells into today's modern city or copy the whole common
pool and let the copies drift. The overworld plan (worlds, chronicles, rest and risk) needs a place for a world to
belong to and a library it builds on, and a setting that shares the common moves with the others but adds, replaces
and removes its own.

## What Changes

- **Settings**: `data/settings/<folder>/` holds one setting, laid out like today's `data/` (`common/actions`,
  `common/objects`, `common/creatures`, `fighters`, `maps`, `tiles`, `scenarios`, `tournaments`, `campaigns`), with a
  `setting.json` `{name, extends?, hide?}`. The folder name is the setting's id.
- **Inheritance**: a setting sees its parent's library merged under its own. File items (sheets, maps, tilesets,
  scenarios, tournaments, campaigns) merge by file stem, common pool entries by their id (action id, object name,
  creature id); the child's wins. `hide` (`"maps/<stem>"`, `"actions/pistol_shot"`, ...) removes inherited items from
  the setting and its descendants.
- **The split** (**BREAKING** for paths, not for files): `data/` becomes `data/settings/base/` (the common actions,
  objects and creatures, and the tilesets) and `data/settings/modern-city/` (extends `base`: today's fighters, maps,
  scenarios, tournaments and campaigns). `data/settings.json` names the default setting (`modern-city`). `data/logs/`
  and `data/exports/` stay where they are, shared.
- **Choosing a setting**: `--setting NAME` on `fight`, `editor`, `fights-resolve`, `fights-rating` and
  `fights-balance`; the `FIGHTS_SETTING` environment variable; else the default. The start menu shows the active
  setting and picks another (`s`). The per-folder options (`--maps DIR`, `--common DIR`, ...) still point one kind at
  one folder, outside any setting.
- **Saves record their setting**: `fight.settings`, `tournament.json` and `campaign.json` get a `setting`; resuming
  opens the save's setting. Older saves open in the default setting, and their sheet and map paths are found again by
  their uuid file names in the new folders.
- **The editor** works in the active setting: lists show the merged library with inherited records marked, a save
  always writes into the active setting's own folder (an inherited record becomes an override there), deleting an
  inherited record hides it instead.
- **The lint** checks `setting.json`: unknown parent, a cycle in `extends`, a malformed `hide`; it warns about a hide
  that names nothing inherited. Each setting's merged library is linted like `data/` today.
- A data root with no `settings/` folder (the test fixtures, `FIGHTS_DATA` pointed at an old-style folder) is still
  one setting, `default`, with no parent.
- The `brawl-character` skill's mirror follows `base`'s common actions and objects.

Later changes build on this: `world-and-chronicle` (a world belongs to a setting; a chronicle records it) and
`rest-and-risk`.

## Capabilities

### New Capabilities

- `settings`: setting folders and `setting.json`, inheritance by merge and hide, the active setting and how it is
  chosen, saves recording their setting, the setting lint, the flat data root as one implicit setting.

### Modified Capabilities

- `data-validation`: common pool duplicates are an error within one setting's own folder only (across layers the
  child overrides); the skill mirror follows `base`.
- `data-file-names`: new files go into the active setting's own folder; finding by name and finding a moved file look
  through the setting's layers, child first, never at a hidden item.
- `editor`: works in the active setting (`--setting`), marks inherited records, saves into the setting's own folder,
  hides instead of deleting an inherited record; mirroring only from `base`.
- `fight-screen`: the start menu shows and picks the setting; Resume shows each run's setting and opens it in it.
- `test-suite`: the fixtures stay a flat root (one implicit setting); a small settings tree fixture for inheritance;
  the shipped-data check runs per shipped setting.

## Impact

- New `src/fights/engine/settings.py` (no Textual): reading settings, the layer chain, merging, hide, activating one.
- `src/fights/engine/paths.py` (`SETTINGS`, the default, the active setting's layers), `resolve.py` (`load_entries`,
  `library()`, `scenario_map_bases()`, `scenario_sheet_bases()`, the folder constants), `filenames.py` (`data_files`,
  `find_by_name`, `find_moved`, `files_named`, `fights-uuid-names` per setting), `tilesets.py`, `balance.py` (setting
  lint), `campaign.py` and `tournament.py` (the `setting` in their state), `steps/migrate.py` (its roots).
- `src/fights/fight.py` and `src/fights/ui/fight/start.py` (`--setting`, the start menu, `fight.settings`),
  `src/fights/editor.py` and `src/fights/ui/editor/` (setting, inherited marks, override on save, hide on delete).
- `data/`: moved into `data/settings/base/` and `data/settings/modern-city/` (file names unchanged), plus
  `data/settings.json`.
- Tests: `tests/fixtures/settings/` (new), `tests/test_shipped_data.py`, new `tests/test_settings.py`.
- Docs: new `docs/manual/settings.md`; `docs/manual/command-line.md`, `editor.md`, `getting-started.md`,
  `README.md`; `docs/dev/architecture.md` (paths and layers); CLAUDE.md (layout, the mirror rule);
  `.claude/skills/brawl-character/SKILL.md` (where sheets and creatures go).
