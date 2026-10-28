## Why

Fighters, maps, scenarios, tournaments and tilesets are one record per `<uuid>.json` file, and the editor shows each
kind as one flat list. As the data grows (a cast per story, maps per setting) the lists get long, and the only way to
group records is to make folders by hand, which half the editor ignores (fighters and tilesets are loaded flat) and
which breaks every scenario that names a moved map or sheet by path.

## What Changes

- The editor's tree shows the subfolders of each one-file kind's folder (fighters, maps, scenarios, tournaments,
  tilesets) as folder nodes, nested, with their records inside. Fighters and tilesets are loaded from subfolders too.
- Folder operations in the editor: **new folder** (in the highlighted folder or the kind's root), **rename folder**,
  **delete folder** (its records and subfolders move up into its parent; nothing is deleted), and **move** records into
  another folder of the same kind (a folder picker). Like every other edit they happen on disk only on save (ctrl+s);
  an empty new folder is created on save.
- **Multi-select**: records can be marked in the tree (a key toggles the mark, Escape clears every mark) and moved
  together; a move with nothing marked moves the highlighted record.
- New and Copy put the new record in the highlighted folder (Copy: next to the original).
- **Links survive a move**: on save the editor rewrites every link to a moved file in the records it holds (a
  scenario's `map` and presets' and waves' `sheet`, a tournament's participants' and members' `sheet`). The engine
  also finds a uuid-named sheet or map that is no longer where a link says by its file name anywhere under its kind's
  folder, so saved fights and tournaments (absolute paths in `data/logs/`) and hand-moved files keep working.
  Tournament rounds name scenarios by stem and already follow a move.
- The other flat spots read subfolders: the fight screen's mid-fight roster and its unknown-entry check, the balance
  tool's map tags, and the shipped-data and data tests.

## Capabilities

### New Capabilities

(none)

### Modified Capabilities

- `editor`: folder nodes in the tree; new/rename/delete folder; marking and moving records; New and Copy into a folder.
- `scenarios`: a scenario's (and a tournament's) link to a uuid-named sheet or map resolves after the file moved to
  another subfolder.

## Impact

- `src/fights/engine/resolve.py` (`resolve_scenario_path()`'s fallback by file name), `src/fights/engine/filenames.py`
  (a helper to find a uuid file under a folder; reuse of `Links` for rewriting moved paths if it fits),
  `src/fights/engine/balance.py` (`feature_tags`), `src/fights/fight.py` (roster candidates, `unknown_entries`, the
  resume's sheet and map paths).
- `src/fights/ui/editor_docs.py` (fighters and tilesets loaded recursively, `rel` relative), `src/fights/ui/editor_tree.py`
  (folder nodes, marks), `src/fights/editor.py` (dispatch on a folder node, save applies moves and folder ops), a new
  `src/fights/ui/editor_folders.py` area (folder ops, the move picker, link rewriting) to keep `EditorApp` coupling at
  15 or less; New/Copy in `editor_records.py`, `editor_maps.py`, `editor_scenarios.py`, `editor_tournaments.py`,
  `editor_tiles.py`.
- Tests: `tests/test_shipped_data.py` and `tests/test_data.py` read subfolders; new editor tests; a resolver test.
- Manual: `docs/manual/editor.md` (folders, marking, moving; the keys in `docs/manual/keys.md` via `generate.py`); shot
  of the editor tree with folders.
- No change to the AI or the rules: no snapshot refreeze, no rating rerun.
