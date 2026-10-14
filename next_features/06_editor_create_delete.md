# 6. Create and delete fighters and creatures in the editor

## Why

The editor (`editor.py`) edits existing sheets and creature templates and creates or deletes actions, but new
characters still come from the brawl-character skill (`build_character.py`). Quick NPCs and new monsters
would be easier from the editor.

## Current state

- `load_owners()` builds one `Owner` per common file, creature template and sheet. Each has a `Source` (one JSON
  file: indent, newline style, dirty flag).
- **Sheets:** `fighters/<slug>.json`, saved by `EditorApp.sheet_to_save()`. It re-reads `current_status` from
  disk; `Owner.orig_start` / `reset_current` decide whether it follows the new starting status.
- **Creatures:** templates inside `common_creatures/*.json` (`{"creatures": [...]}`); several per file.
- The tree: `EditorApp.on_mount` builds the "Common actions" / "Creatures" / "Fighters" groups.
  `fill_owner()` builds each owner's category nodes. `new_owner` is where New puts an action.
- The builder's `build(draft)` returns `(char, errors, warnings)`: stats normalized to the tier budget,
  initiative, HP and stamina, status. `balance.builder()` imports it.

## Approach

1. **New fighter:** a small modal with name, tier and style.
   - Make a draft with stats at the tier's average and no own actions, run the builder's `build()`, and write
     `fighters/<slug>.json` (slug like `R.file_slug`; refuse an existing file).
   - Then add an `Owner` (scope sheet, `orig_start` = the new starting status) and its tree node, and select it.
   - Saving works as for other sheets (the file exists, so `sheet_to_save` can re-read it). Alternatively, keep
     it in memory with a "new" flag and create the file on save.
2. **New creature:** pick a target file in `common_creatures/` (or a new file name).
   - Append `{id, name, creature_type, stats (all 5), actions: [], description}` to that `Source.data["creatures"]`.
   - Add an `Owner` (scope creature), mark the source dirty, select it.
   - `lint_creature` already requires a unique id and `R.check_creature` validity.
3. **Delete:** confirm with `ConfirmScreen`.
   - A creature: remove it from its file's list (dirty, saved with ctrl+s).
   - A sheet: delete the file on save, not immediately. Keep a "deleted" flag on the Owner; `action_save`
     removes the file and the owner. Refuse to delete a sheet that is mid-fight (`EditorApp.fresh()` is false)
     unless confirmed twice.
4. **Duplicate** (nice to have): copy a fighter or creature under a new name/id.

## Pitfalls

- Names are identities in fights (ranges, pins, compulsions): new names must be unique among sheets
  (`lint_sheet` warns on duplicates; consider making it an error for new sheets).
- Creature ids must be unique across all of `common_creatures/` (`R.load_entries` refuses duplicates at load).
- The matchup selects in the right panel (`matchup_options`) are built once at compose. Rebuild their options
  when owners are added or removed.
- Tests must work on `tmp_path` copies (`data` fixture in `tests/test_editor.py`).

## Tests

- New fighter: the file is written and `R.load` accepts it; it appears in the tree; `lint_sheet` has no errors.
- New creature: after save, `R.check_creature` passes and `R.spawn_creature` works on it.
- Delete: the file or entry is gone after save, and not before; cancelling keeps everything.
