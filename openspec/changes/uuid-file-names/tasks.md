## 1. Naming and lookup (engine)

- [ ] 1.1 Add `src/fights/engine/filenames.py`: `UUID_RE`, `is_uuid_name(path)`, `new_path(folder)` (`<uuid4>.json`, retried if it exists), and `find_by_name(arg, folder)` (path first, then stem or `name` in any case in `R.data_files(folder)` order; ambiguous names exit naming both files). No Textual.
- [ ] 1.2 Make `R.find_scenario` and `tournament.find_tournament` call `find_by_name` (same behaviour).
- [ ] 1.3 Resolve sheet arguments by name in `fights-resolve` (every subcommand and `--with`), `fights-rating`, `fights-balance --sheet/--attacker/--defender`, and `fight` (positional sheets, `--resume` extras). Resolve `--map` by name in `resolve.py` and `fight.py`.
- [ ] 1.4 Replace `R.DEFAULT_MAP` with a lookup: the map of `MAPS_PATH` named "Arena", else `MAPS_PATH / "arena.json"`. Update every user of `DEFAULT_MAP`.
- [ ] 1.5 `tilesets.load_tileset(name)`: try a path, then `TILES/<name>.json`, then the tileset file whose `name` matches. The editor's "ascii aside" lint rule and `pick_tiles()` key on the name, not the stem.
- [ ] 1.6 Add `paths.EXPORTS = DATA / "exports"`, and add `data/exports/` to `.gitignore`.

## 2. Migration command

- [ ] 2.1 `filenames.migrate(data, logs, *, dry_run)`: plan uuids for non-uuid files in `fighters/`, `maps/`, `scenarios/`, `tournaments/`, `tiles/`. Rewrite links (scenario `map` and preset `sheet`; tournament participant `sheet` and stem-named `rounds`; `fight.settings` `sheets`, `map` and `scenario`, and tournament state under `logs`, absolute or relative). Keep each file's indent, key order and newline (bytes in, detect `\r\n`). Write links before renaming, keep the plan in `data/.uuid-migration.json` until done, and return the old→new report.
- [ ] 2.2 Entry point `fights-uuid-names [--data DIR] [--logs DIR] [--dry-run]` in `pyproject.toml` (also `python -m fights.engine.filenames`). It prints old → new, and "nothing to rename" on a rerun.
- [ ] 2.3 Tests (`tests/test_filenames.py`, tmp copies of `tests/fixtures/data/` plus a synthetic fight folder): a scenario's links follow the rename and `R.load_scenario` resolves them; a tournament's sheets and stem rounds follow, and name rounds are untouched; a migrated `fight.settings` resumes (`fight.load_settings` or the resume path); a CRLF file stays CRLF; `--dry-run` writes nothing; a second run is byte-identical; `find_by_name` by stem, by name in any case, ambiguous, and missing.

## 3. Editor

- [ ] 3.1 New and Copy save to `filenames.new_path(root)` for fighters (`editor_records.new_fighter/copy_fighter`), maps (`editor_maps`, `EditorApp.copy_doc`), scenarios (`editor_scenarios`), tournaments (`editor_tournaments`) and tilesets (`editor_tiles`). Drop the "file already exists" refusals and keep the name checks. Creature, object and tile copies are unchanged.
- [ ] 3.2 Export: ctrl+e binding and a tree `export` button next to `copy` (`editor_tree.py`). A folder dialog prefilled with `paths.EXPORTS`, then write `<slug(name)>.json` (numbered `_2`, ...) with the item's own writer, layout and newline, from the in-memory record, and notify the path. A non-file record notifies "only files export". Put the code in the area it belongs to, keeping `EditorApp` CBO ≤ 15.
- [ ] 3.3 Tests (`tui_editor`): a new map, fighter, scenario and tournament save as uuid names; a copied tournament saves to a uuid file and no `_copy.json`; export of a fighter to a tmp folder equals the sheet's JSON; a second export is `_2`; a creature export writes nothing. Update existing tests that assert `<slug>.json` / `<slug>_copy.json` file names.

## 4. Fight screen and CLI tests

- [ ] 4.1 Tests: `fights-resolve initiative "aida grassi" "Zoya Mitchell"` on the fixtures; `--map` by name; the default map found by name when the arena's file is renamed (tmp data folder); `--tiles light` with uuid-named tilesets (tmp tiles folder); `uv run fight` argument parsing by name (`tui_fight` only if it starts the app).

## 5. Run the migration on the shipped data

- [ ] 5.1 `uv run fights-uuid-names --dry-run`, then `uv run fights-uuid-names`. Delete `data/tournaments/back_alley_cup_copy.json` first only if the user says so; otherwise migrate it like the rest. Commit the renames as their own commit ("data: uuid file names").
- [ ] 5.2 Check that `tests/test_shipped_data.py` and `tests/select.py` name no shipped file by stem (they read globs). Run `test_shipped_data.py` and confirm every scenario and tournament loads and resolves its links.
- [ ] 5.3 Tell the user in the PR to run `uv run fights-uuid-names` after pulling, to migrate their local `data/logs/`.

## 6. Docs and specs

- [ ] 6.1 `docs/dev/`: `editor.md` (uuid New/Copy, Export), `cli.md` (name lookup, default map, `fights-uuid-names`), `engine.md` (file names), `scenarios.md` (links are uuid paths, rounds), `fight-screen.md` (arguments by name, `--tiles`), `testing.md` (`test_filenames.py`; fixtures keep readable names on purpose).
- [ ] 6.2 Replace example paths like `data/fighters/aida_grassi.json` / `data/maps/arena.json` with names or globs in `README.md`, `CLAUDE.md`'s commands, and the manual: `command-line.md`, `getting-started.md`, `characters.md`, `maps.md`, `scenarios.md`, `tournaments.md`, `editor.md` (Export, uuid files), `creatures.md`, `objects.md`, `actions.md`, `ai.md`, `playing.md`. Add a short note on why file names are uuids and how to export.
- [ ] 6.3 The brawl-character skill: say in `SKILL.md` that a delivered `<char_name>.json` dropped into `data/fighters/` gets a uuid name with `uv run fights-uuid-names`.
- [ ] 6.4 Rerun `uv run python docs/manual/generate.py` (the new ctrl+e key) and `uv run python docs/manual/screenshots.py --only editor-action --only editor-strength --only editor-object --only tileset-editor --only editor-tournament --only map-painter --only scenario-placer` (the tree's new `export` button). Make sure the recipes find their items by name, not file name.
- [ ] 6.5 Run the selection: `uv run python tests/select.py --run`. ruff format and check are clean, and pyscn complexity is ≤ 19.
