## Context

One-file items (fighter sheets in `data/fighters/`, maps in `data/maps/`, scenarios in `data/scenarios/`, tournaments in
`data/tournaments/`, tilesets in `data/tiles/`) are named after a slug of their name when created, and
`<slug>_copy.json` when copied (`EditorApp.copy_doc`, `editor_records.copy_fighter`, `editor_tiles.copy_tileset`,
`editor_tournaments.copy_tournament`). Files are never renamed, because other files link to them by path:

- a scenario's `map` (`"alley_court.json"`, resolved by `R.resolve_scenario_path` against `MAPS_PATH`, `DATA`, `ROOT`)
  and its presets' `sheet` (`"fighters/x.json"`);
- a tournament's participants' `sheet` and its `rounds` (scenario stem or name, `R.find_scenario`);
- a fight folder's `fight.settings` (`sheets` as absolute paths, `map`, `scenario`), and a tournament folder's state;
- `R.DEFAULT_MAP = MAPS_PATH / "arena.json"`, and `tilesets.load_tileset("dark")`, which looks for
  `data/tiles/dark.json`.

`--scenario` and `--tournament` already find a file by its stem or its `name`.

## Goals / Non-Goals

**Goals:**
- File names carry no meaning: `<uuid4>.json`, assigned once and never changed.
- People keep using names: on the command line, in the editor, and in an exported copy.
- One migration brings the shipped data and the local `data/logs/` in line, and can be rerun.

**Non-Goals:**
- Records inside shared files (creatures, objects, actions, tiles) keep their ids. A creature copy stays `<id>_copy`.
- No `id` field inside the files: the file name is the identity.
- `tests/fixtures/data/` is not migrated, since any file name loads.
- Export doesn't bundle linked files or rewrite links.

## Decisions

**Full uuid4, lowercase with dashes (`str(uuid.uuid4())`).** It is standard, and recognised by a strict regex
(`^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$`) so the migration can tell what's already done.
The user chose the full form over 8 hex.

**A new engine module `src/fights/engine/filenames.py`.** It holds:
- `new_path(folder) -> Path`: a fresh `<uuid4>.json`.
- `is_uuid_name(path)`.
- `find_by_name(arg, folder, *, key="name") -> Path | None`: `arg` as a file first, then a file of `folder`
  (`R.data_files` order) whose stem or `name` matches, ignoring case. It generalises `R.find_scenario` /
  `tournament.find_tournament`, which become thin callers.
- `migrate(data_root, logs_root, *, dry_run) -> report`.

It stays Textual-free, and the editor and the apps call it. Alternative: put this in `resolve.py`. Rejected, because
resolve.py is already very large.

**Name lookup is a fallback after the path.** `uv run fight data/fighters/*.json` and every absolute path keep
working. When a name matches two files, the lookup reports the ambiguity and names both files, rather than picking one.
The editor already refuses duplicate names, so this only happens with hand-made files.

**Links stay paths (now uuid paths).** The migration rewrites `"fighters/aida_grassi.json"` to `"fighters/<uuid>.json"`
and a map `"alley_court.json"` to `"<uuid>.json"`. Tournament `rounds` that named a scenario by stem are rewritten to
the new stem. Rounds that named a scenario by its `name` are left alone. Alternative: links by name, which read better
but break on rename, the very thing uuid names exist to avoid.

**The default map is found by name.** `R.DEFAULT_MAP` becomes `default_map_path()`: the map of `MAPS_PATH` named
"Arena", falling back to `arena.json` (the test fixtures keep that file). A uuid constant in code was rejected, because
the uuid is random per migration and would tie code to data.

**Tilesets are found by `name` too.** `load_tileset("dark")` tries a path, then `TILES/<name>.json`, then the file
whose `name` is "dark". `TILESETS = ("dark", "light", "ascii")` stays a list of names. The editor's "ascii aside" lint
rule keys on the `name`, not the file stem.

**The migration is a command, `fights-uuid-names [--data DIR] [--logs DIR] [--dry-run]`.** It works in phases:
1. Plan a uuid for each non-uuid file of the five folders.
2. Rewrite links in every scenario, tournament, `fight.settings` and tournament state (JSON in, JSON out, keeping each
   file's indent and newline, CRLF included: read bytes, detect `\r\n`).
3. Rename the files.

It prints old name → new name. A rerun with nothing to rename changes nothing. Links that point outside `data/` are
left alone. Alternative: a throwaway `.scratch/` script. Rejected, because sheets built by the brawl-character skill
arrive with readable names and need the same treatment later.

**Export.** Export uses ctrl+e plus a tree button `export` beside `copy`, and only applies to fighters, maps,
scenarios, tournaments and tilesets. On any other record it notifies "only files export". It asks for a folder in a
small dialog prefilled with `paths.EXPORTS` (`DATA / "exports"`, added to `.gitignore`), and creates the folder if
needed. It writes `<slug(name)>.json`, numbered `_2`, `_3`, ... when taken, through the same writer save uses (the item's
own layout, `Source` indent and newline), from the record as it stands in the editor, unsaved edits included. A notify
names the written path. Alternative: export the file on disk. Rejected, because what you see is what you export.

**Editor New/Copy.** Every `<slug>.json` / `<slug>_copy.json` construction becomes `filenames.new_path(root)`. The New
dialogs drop their "file already exists" checks and keep the name checks. `Source.rel` stays the path relative to the
root, as now.

## Risks / Trade-offs

- [Hand-editing JSON gets harder: `"sheet": "fighters/9b2c….json"` says nothing] → The editor's pickers show names.
  The command line takes names. Export gives a readable copy.
- [A partial migration (crash between rewriting and renaming) leaves dangling links] → Every rewrite and rename is
  planned first, and the dry run prints it. Links are written before files are renamed, so a crash leaves files whose
  links point at names that don't exist yet. Rerunning plans the same renames (deterministic order plus the saved plan
  `data/.uuid-migration.json`, deleted at the end), so it completes.
- [Docs, specs and tests mention `aida_grassi.json` and `arena.json`] → Tests read the fixtures, which keep their names.
  Docs switch to names or globs. `tests/test_shipped_data.py` must not name shipped files.
- [Fights in `data/logs/` on another machine] → They are rewritten when that machine runs `fights-uuid-names`. A fight
  folder that wasn't migrated fails to resume with the usual "sheet not found" error.
- [Two items with the same name made by hand] → The lookup reports it as ambiguous. The editor already prevents it.

## Migration Plan

1. Land the code (uuid naming, name lookup, Export, the command) with tests on tmp copies of the fixtures.
2. In the same branch, run `uv run fights-uuid-names --dry-run`, then `uv run fights-uuid-names` on the shipped data,
   and commit the renames (git sees them as renames). `data/logs/` is local and gitignored, so the user reruns the
   command after pulling to migrate their own fight folders. It is idempotent on the already-renamed data.
3. Rollback: revert the commit. Local `data/logs/` would need the reverse mapping, which the command prints. Not
   automated.

## Open Questions

- None blocking. Whether to also uuid-name the CLI's scratch fight or log folders: no, they are dated folders, not
  items.

## What changed in practice

- `data_files()` moved from `resolve.py` to `filenames.py` (`R.data_files` re-exports it): `resolve.py` imports
  `filenames` for `find_scenario()` and the name lookups, so `filenames` can't import `resolve`.
- `find_scenario()` and `find_tournament()` now match a file's raw `name` (a scenario that doesn't load can be
  found by name too, as a tournament already could), and two matches exit naming both, as the lookup requires.
- The default map is cached per maps folder (`R._DEFAULT_MAP`, cleared by `R.forget_map()`): `default_grid()` is
  in the AI's hot loops and must not scan the folder on every call.
- The links of the fight and tournament folders are rewritten wherever they sit in the JSON (any string that is
  an absolute path to a renamed file, or a relative one under the data folder's maps/ or the data folder), not only
  under the named keys: a tournament's state copies scenarios and the tournament record into its stages.
- A sheet path recorded before the sheets moved under `data/` (`<root>/fighters/x.json`) is outside the data folder
  and left alone, as the spec says; such an old fight no longer finds the sheet by its file name in the fighters
  folder after the migration.
- Small display follow-ups so uuid names don't show where a name already says it: the map picker's line and preview
  leave a uuid file name out (`fight.file_note()`), and a tileset's tree label adds its file only when the stem is
  not a uuid. `fights-rating` labels a sheet by its `name` instead of its file stem.
- ctrl+e is a priority binding like ctrl+n and ctrl+s, so it exports from inside a form field too (an Input's own
  ctrl+e, end of line, gives way; End still works).
- The editor's quit and save messages still list the files they write (uuid names for new items): unchanged.
