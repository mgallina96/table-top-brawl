## 1. Links follow a moved file (engine)

- [x] 1.1 `filenames.py`: `find_moved(path, root) -> Path | None`: when `path` doesn't exist and its name is a uuid name, the single file of that name under `root` (`data_files()`, hidden skipped); None on zero or several hits.
- [x] 1.2 `resolve.resolve_scenario_path()`: the fallback through `find_moved()` with the kind's root (maps: `MAPS_PATH`, sheets: `FIGHTERS`); callers that pass the bases learn which root applies. `tournament._fighter` and the scenario lint get it through the same function.
- [x] 1.3 Resume: `fight.py`'s sheet and map paths from `fight.settings`, and `tournament.py`'s sheets from `tournament.json`, go through `find_moved()` when missing.
- [x] 1.4 Other flat spots: `fight.py` roster `candidates()` and `unknown_entries()`, `balance.feature_tags` read subfolders.
- [x] 1.5 Tests (no Textual, tmp data): a scenario whose uuid map was moved into a subfolder loads and lints clean; a readable-named map isn't searched; two hits → not found; a saved fight's sheet moved → resume reads it (engine level); a tournament participant's sheet moved → `load_tournament()` finds it.

## 2. The editor: loading and the tree

- [x] 2.1 `editor_docs.py`: fighters and tilesets loaded recursively, `rel` relative to their root (New and Copy too).
- [x] 2.2 New area `src/fights/ui/editor_folders.py` (`app.folders`): the per-kind folder model (on disk at load, created, renamed, deleted), folder nodes in the tree (`data={"folder": (kind, rel)}`, label "name (n)", folders first by casefold name, nested), records under their folder without the ` (rel)` suffix.
- [x] 2.3 Routing: a folder node acts as its group for New (into that folder) and Delete is a folder delete; Copy writes next to the original; `FN.new_path(folder)` everywhere New/Copy wrote to the root (`editor_records.py`, `editor_maps.py`, `editor_scenarios.py`, `editor_tournaments.py`, `editor_tiles.py`, `EditorApp.copy_doc`).

## 3. Folder operations, marks and moves

- [x] 3.1 Buttons Folder / Rename / Move under the tree; tree keys `m` (mark/unmark) and `escape` (clear marks); marks one kind at a time, "● " before a marked label.
- [x] 3.2 New folder and Rename (`AskScreen` with a `check()`: empty, separator, leading dot, taken); Delete folder (`ConfirmScreen` naming the record count; records and subfolders into the parent, same-name subfolders merged, a file-name clash refuses naming it).
- [x] 3.3 Move: a `PickScreen` of the kind's folders by path ("(root)" first); marked records or the highlighted one; a name clash in the target refuses naming it; marks cleared; nodes re-parented at once.
- [x] 3.4 Save: write each moved record at its new path, rewrite and save the referrers the editor holds (scenario `map` via `map_ref()`, preset/wave `sheet` and tournament `sheet` via `sheet_ref()`), then unlink old files; create new empty folders; `rmdir` folders emptied by a rename or delete (never recursive; a folder still holding unknown files stays and the save says so). Quit without saving changes nothing.
- [x] 3.5 Keep `EditorApp` coupling at 15 or less and every function at pyscn complexity 19 or less (the code lives in `editor_folders.py`).
- [x] 3.6 Tests (`tests/test_editor_folders.py`, `tui_editor`, tmp data copied from the fixtures into subfolders): a sheet in a subfolder shows under its folder and saves in place; nested counts; New in a folder and Copy next to the original land there on save; new folder created on save (empty); rename a maps folder → the map moved and the scenario's `map` rewritten, lint clean; delete a fighters folder → records and subfolder in the parent; bad names refused; marks one kind; multi-move of sheets rewrites scenarios and tournaments; move with nothing marked; a name clash refused; quit without saving changes nothing on disk.

## 4. Data tests, docs and checks

- [x] 4.1 `tests/test_shipped_data.py` `files()` and `tests/test_data.py` globs read subfolders (`R.data_files()`).
- [x] 4.2 Manual: `docs/manual/editor.md` (folders, New/Copy in a folder, marking, Move, deleting a folder, that links follow); rerun `uv run python docs/manual/generate.py`; add or refresh an editor tree screenshot with folders (`docs/manual/screenshots.py`, a fixture-based setup).
- [x] 4.3 `docs/dev/editor.md` (the folder model, `app.folders`, marks, save order) and `docs/dev/scenarios.md` (`find_moved()` and where it applies).
- [x] 4.4 `uv run ruff format --check .`, `uv run ruff check .`, `pyscn analyze src` (grade B or better), then `uv run python tests/select.py --run`. No AI change: no snapshot refreeze, no rating rerun.
