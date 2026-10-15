## 1. Model

- [ ] 1.1 `Owner`: `new` and `deleted` flags; `load_owners()` unchanged for existing files
- [ ] 1.2 Stable matchup keys (`sheet:<path>`, `creature:<file>#<id>`) in `matchup_options()` / `fighter_for()`;
  `rebuild_matchups()` after add, delete and rename; a deleted selection falls back to `base:5`

## 2. Create

- [ ] 2.1 `NewFighterScreen` (name, tier, style): draft at the tier's average, `balance.builder().build()` (or
  `balance.derived()` without the skill); refuse empty / taken names and an existing file for `R.file_slug(name)`
- [ ] 2.2 Add the new sheet as an `Owner` (scope sheet, `new`, `orig_start` = its starting status), a tree node, dirty,
  selected
- [ ] 2.3 `NewCreatureScreen` (id, name, creature type, target file or new file name): refuse non-snake_case and taken
  ids; append the template (stats 5, no actions) to the file's `creatures` list, or a new `Source` for a new file
- [ ] 2.4 `sheet_to_save()`: a sheet with no file yet saves with current status = starting status

## 3. Duplicate and delete

- [ ] 3.1 Copy on a fighter: new unique name / slug, same stats and actions, fresh status; on a creature: new unique
  id / name in the same file
- [ ] 3.2 Delete with `ConfirmScreen`; a second confirmation when `fresh()` is false; mark `deleted`, hide from the tree
  and matchups, mark dirty
- [ ] 3.3 `action_save`: remove deleted sheet files and deleted creature entries; create new files; drop deleted owners
  afterwards
- [ ] 3.4 New / Copy / Delete buttons and ctrl+n dispatch on the mode (character vs action) and on a highlighted group
  node

## 4. Tests (`tests/test_editor.py`, `data` fixture copies)

- [ ] 4.1 New fighter: written only on save, `R.load` accepts it, `lint_sheet` has no errors, it appears in the tree
- [ ] 4.2 New fighter with a taken name or an existing file is refused
- [ ] 4.3 New creature in an existing and in a new file: after save `R.check_creature` passes and `R.spawn_creature`
  works; a taken id is refused
- [ ] 4.4 Delete a sheet and a creature: gone after save, present before; cancelling keeps everything; a mid-fight sheet
  asks twice
- [ ] 4.5 Duplicate a fighter and a creature
- [ ] 4.6 Matchup selection survives deleting another character; deleting the selected one falls back to every stat 5
- [ ] 4.7 Quitting without saving after a create or a delete leaves the folders untouched

## 5. Docs

- [ ] 5.1 `CLAUDE.md`: the editor's fighters and creatures paragraph (create, duplicate, delete, save-time files) and
  the matchup keys
