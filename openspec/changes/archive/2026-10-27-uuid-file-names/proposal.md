## Why

Copying a fighter, map, scenario, tournament or tileset in the editor names its file `<slug>_copy.json`, and the file
is never renamed afterwards (renaming would break the links other files hold to it). After a few copies and renames,
file names say nothing about what is inside them (`death_match_no_waves_copy.json` holds whatever the author turned it
into). If file names never carry meaning, nothing can contradict them: name every one-file item `<uuid4>.json`, show
the human name from the file's `name`, and add an Export command for when a readable file name is needed.

## What Changes

- **BREAKING** New and Copy in the editor save fighter sheets, maps, scenarios, tournaments and tilesets as
  `<uuid4>.json` (full uuid4, e.g. `9b2c4e1a-7f3d-4c8e-a1b2-3c4d5e6f7a8b.json`) in the item's top-level folder. A file is
  never renamed. "A file with that name already exists" refusals go away. Names stay unique as they are today.
- **BREAKING** A one-off migration, `uv run fights-uuid-names` (rerunnable and idempotent), renames every file in
  `data/fighters`, `data/maps`, `data/scenarios`, `data/tournaments` and `data/tiles` whose stem is not already a uuid4,
  and rewrites every link to it: scenario `map` and preset `sheet`, tournament participant `sheet` and `rounds`, and the
  sheet, map and scenario paths saved in fight folders and tournament folders under `data/logs/`. It is run once on the
  shipped data in this change. It is rerun later on sheets dropped in by hand (the brawl-character skill still delivers
  `<char_name>.json`).
- Creatures, objects, actions and tiles are records inside shared files: their ids and names don't change (a creature
  copy is still `<id>_copy`).
- The command lines accept a display name wherever they accept one of these files, case-insensitive, after trying it as
  a path: fighter sheets (`uv run fight "Aida Grassi" "Zoya Mitchell"`, `fights-resolve`, `fights-rating`,
  `fights-balance --sheet`), `--map`, `--tiles` and `--resume`'s extra sheets. `--scenario` and `--tournament` already
  do this. The default map is found by its name "Arena", not by `arena.json`, and the tilesets `dark`, `light` and
  `ascii` by their `name`.
- The editor gains **Export** (ctrl+e and a tree button): it writes the selected fighter, map, scenario, tournament or
  tileset as `<slug of its name>.json` (numbered `_2`, `_3`, ... when taken) into a folder asked in a prompt (default
  `data/exports/`, gitignored). The file is written as the record stands in the editor, in the item's own layout, with
  the links inside unchanged.
- Docs, manual and specs drop example paths like `data/fighters/aida_grassi.json` for names or globs.

## Capabilities

### New Capabilities

- `data-file-names`: one-file items are named `<uuid4>.json`, the migration command (what it renames, which links it
  rewrites, idempotence), and finding an item by display name.

### Modified Capabilities

- `editor`: New and Copy name files with a uuid4 (fighters, maps, scenarios, tilesets, tournaments). The "file already
  exists" refusals go away. Export is added.
- `resolve-cli`: sheet arguments and `--map` accept a display name. The default map is the one named "Arena".
- `fight-screen`: sheet arguments, `--map` and `--tiles` accept a display name.

## Impact

- Code: `src/fights/engine/resolve.py` (finding sheets and maps by name, `DEFAULT_MAP`), `src/fights/engine/tilesets.py`
  (`load_tileset` by `name`), a new `src/fights/engine/filenames.py` (uuid naming, name lookup, the migration) with the
  `fights-uuid-names` entry point in `pyproject.toml`, `src/fights/engine/paths.py` (`EXPORTS`), the editor's
  New/Copy in `editor.py`, `ui/editor_records.py`, `ui/editor_maps.py`, `ui/editor_scenarios.py`,
  `ui/editor_tournaments.py`, `ui/editor_tiles.py`, `ui/editor_tree.py` (Export), and `fight.py`'s argument handling.
- Data: every file in `data/fighters`, `data/maps`, `data/scenarios`, `data/tournaments` and `data/tiles` is renamed,
  and the links inside them are rewritten. `data/logs/` (gitignored) is rewritten in place on the machine that runs the
  migration. `tests/fixtures/data/` keeps its readable names, since any name loads.
- Docs: `docs/dev/editor.md`, `docs/dev/cli.md`, `docs/dev/scenarios.md`, `docs/dev/fight-screen.md`,
  `docs/dev/engine.md`, the manual (`command-line.md`, `getting-started.md`, `characters.md`, `maps.md`,
  `scenarios.md`, editor pages), `README.md`, and `CLAUDE.md`'s command examples.
- Hand-written links get opaque (`"sheet": "fighters/9b2c….json"`). The editor's pickers and the name lookup on the
  command line are how people refer to items.
