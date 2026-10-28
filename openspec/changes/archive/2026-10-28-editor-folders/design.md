## Context

Fighters, maps, scenarios, tournaments and tilesets are `<uuid4>.json` files, one record each. The engine already
reads them recursively wherever it looks one up by name (`FN.data_files()` rglobs, skipping hidden entries;
`find_by_name`, `map_catalog`, `scenario_catalog`, `tournament_catalog`, `default_map_path`, `load_tileset`). The
editor loads maps, scenarios and tournaments recursively (`_load_docs`, `rel` relative to the root) but fighters
(`editor_docs.py` ~314) and tilesets (~729) flat, and its tree puts every record straight under its group
(`editor.py` `on_mount`, `TreePane.add_owner_node`); labels show ` (rel)` for a record in a subfolder. New and Copy
always write to the kind's root (`FN.new_path(root)`, `EditorApp.copy_doc`). Deletes are staged (`drop_doc` → trash,
`remove_file` on save; `ConfirmScreen`). Dialogs: `ConfirmScreen`, `AskScreen` / `Ask` rows with a `check()`,
`RenameScreen`, `PickScreen`.

Links between records are paths: a scenario's `map` (relative to `data/maps/`, written by `map_ref()`), presets' and
waves' `sheet` and a tournament's `sheet` (relative to `data/`, `fighters/<uuid>.json`, written by `sheet_ref()`),
all resolved by `R.resolve_scenario_path()` (a path join, no search). Saved fights (`fight.settings`) and tournaments
(`tournament.json`) keep absolute paths. Tournament rounds name scenarios by stem (recursive lookup) and need nothing.
`filenames.Links` already rewrites links for `fights-uuid-names`, but only swaps the basename.

## Goals / Non-Goals

**Goals:** folders for the five one-file kinds in the editor (create, rename, delete into parent, move, multi-move);
no broken link after a move, whether the editor or the file explorer moved the file.

**Non-Goals:** folders for common actions, objects and creatures (files of lists, already shown per file); moving a
record between kinds; drag and drop; rewriting the logs folder (it is resolved instead); a folder field in the CLI.

## Decisions

### Links: rewrite what the editor holds, resolve the rest by uuid file name

Two layers:
1. On save, the editor rewrites the links in its own records (scenarios, tournaments) from each moved file's old
   absolute path to its new one, through the same writers it uses today (`map_ref()`, `sheet_ref()`), and saves those
   records. Files stay truthful and readable.
2. `R.resolve_scenario_path()` gets a fallback: when nothing is found and `Path(raw).name` is a uuid name
   (`FN.is_uuid_name()`, or the module's existing check), it looks for that file name under a search root (`data/maps/`
   for a map, `data/fighters/` for a sheet) through `FN.data_files()` and returns the single hit. Uuids are unique by
   construction, so there is no ambiguity; readable names are not searched (two `alley.json` can coexist). The resume
   paths of `fight.py` (`fight.settings` sheets and map) and `tournament.py` (`tournament.json` sheets) go through the
   same helper (`FN.find_moved(path, root) -> Path | None`), so the logs are never rewritten.

Alternative: only the fallback (no rewrite). Works, but leaves stale paths in the data files forever and makes the
lint quietly depend on a search. Alternative: only the rewrite. Breaks saved fights and hand moves. Both together are
cheap.

### The model: a record's folder is its `rel`; moves and folder ops are staged

Every doc already has a `source.path` and `rel`. A move sets a pending new path on the doc (`doc.moved_from` = the old
path, `source.path` = the new one); the tree node is re-parented at once; on save, `save_source` writes the record at
its new path (`write_atomic` makes parents) and unlinks the old file after the write succeeds. Folders are a small
staged model per kind, `FolderOps` in a new `src/fights/ui/editor_folders.py` area (`app.folders`): the set of folders
on disk at load (`dirs` of the kind's root, hidden skipped) plus the folders created, renamed and deleted since. A
rename is a move of every record under the folder (and the subfolders' entries in the model); a delete is a move of
every record into the parent plus removing the folder from the model; on save, new empty folders are created
(`mkdir`), and folders that are empty after the moves and were renamed or deleted are removed (`rmdir`, never a
recursive delete: a folder holding a file the editor doesn't know, e.g. a non-JSON file, stays and the save says so).
Undo, if the editor's undo covers the tree, is not extended to folder ops; quitting without saving drops them.

### The tree

Folder nodes carry `data={"folder": (kind, rel_dir)}`; `GROUP_KIND` / highlight routing learn that a folder node acts
like its group for New (with `new_file` pointing into it) and that Delete on it is a folder delete. The label is
`name (n)`, counted recursively; records under a folder lose their ` (rel)` suffix (the tree shows the folder). Sort:
folders by name (casefold), then records as today. Fighters and tilesets switch to `R.data_files()` with `rel`
relative to their root; the shipped tilesets stay found by name.

### Marks and the keys

`TreePane.marks: set` of node data (one kind; marking another kind clears it); a marked record's label gets a leading
"● " (rebuilt from the doc label, never stored in it). Keys on the tree: `m` marks/unmarks, `escape` clears. Buttons
under the tree beside New / Copy / Delete / Export: **Folder** (new folder), **Rename** (enabled on a folder node),
**Move** (on a record or with marks). Move opens a `PickScreen` of the kind's folders by path ("(root)", "city",
"city/harbour", ...), the current one shown dim. The keys reference is generated (`docs/manual/generate.py`).

### Other flat spots

`fight.py` mid-fight roster `candidates()` and `unknown_entries()` use `R.data_files()`; `balance.feature_tags` uses
`R.data_files(R.MAPS_PATH)`; `tests/test_shipped_data.py` `files()` and `tests/test_data.py` read recursively.

## Risks / Trade-offs

- [A save that moves files and then fails halfway] → write the new file first, then the rewritten referrers, then
  unlink the old files; a crash leaves a duplicate (found by the uuid fallback either way), never a missing file.
- [Two files with the same uuid name after a botched hand copy] → the fallback refuses (more than one hit: not found)
  and the lint names the link.
- [`EditorApp` coupling limit 15] → all folder code lives in `editor_folders.py`, reached as `app.folders`; the app
  only dispatches.

## Migration Plan

None: today's flat folders are a tree with no subfolders; existing links stay valid.

## What changed in practice

- **The search root is passed, not guessed.** `R.resolve_scenario_path()` takes `search=` (the kind's folder) and
  `balance._found()` a `search` argument; `lint_scenario()` gained `map_root=` / `sheet_root=`, and
  `scenario_tournament_problems()` / `tournament_errors()` `sheet_root=` (defaults `R.MAPS_PATH` / `R.FIGHTERS_PATH`),
  so the editor passes its own folders. `FN.files_named()` sits beside `FN.find_moved()` for the callers that filter
  the hits through a hook.
- **Before the save, the editor finds a moved record at its old path too.** `ScenarioForm.map_doc_at()` and
  `sheet_owner_at()` match `Source.moved_from` as well as `Source.path`, so a scenario or tournament whose map or sheet
  was just moved lints clean at once; the links are rewritten on save, resolved from the referring record's old folder
  (a moved scenario's own relative links are rewritten too when they would no longer find their file).
- **A moved file that isn't otherwise edited is copied byte for byte** to its new place (then the old one unlinked
  after the writes), instead of being rewritten through its layout, so a hand-formatted file keeps its text.
- **Labels.** A map's, scenario's and tournament's tree label is now its name only (the folder node shows where it
  is; `test_maps_in_the_tree` updated to the folder node); a tileset whose stem isn't a uuid shows its file name, not
  its relative path. The New / Copy table and `show_dirty()` go through `Folders.label()` (mark, unsaved, name).
- **Rename and Move are always enabled**; with no folder highlighted Rename says so, and Move with nothing marked and no
  record highlighted says so. Folder names are compared without case (two folders differing only in case would be one
  folder on Windows).
- **The roster reads subfolders only inside the fighters folder** (`fight.sheet_files()`: recursive within
  `R.FIGHTERS_PATH`, flat elsewhere), so a sheet kept in some other folder never makes the roster walk a whole tree;
  `unknown_entries()` reads the same way.
- **A saved tournament follows more than its participants**: `TournamentState.follow_moves()` also follows each drawn
  stage's scenario `map_path` and its absolute preset and wave sheets.
- **The folder delete asks through its own `ConfirmScreen`** ("... move up into ...; no record is deleted. (Nothing
  changes on disk until ctrl+s.)"), not `confirm_delete()`, whose wording says something is deleted.
- The tree keys (`m`, `escape`) are `TreePane` bindings; the generated keys reference has a "The tree" table
  (`docs/manual/generate.py` lists `editor_tree`). The screenshot is the new `editor-folders` recipe, on a scratch copy
  of the data with fighters and maps moved into folders.
