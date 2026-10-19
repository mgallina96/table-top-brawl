## Context

`load_owners()` builds one `Owner` per common file, creature template and sheet; each has a `Source` (one JSON file:
indent, newline style, dirty flag). Sheets are `data/fighters/<slug>.json`, saved through `EditorApp.sheet_to_save()`, which
re-reads `current_status` from disk and uses `Owner.orig_start` / `reset_current` to decide whether it follows the new
starting status. Creature templates live inside `data/common/creatures/*.json` (`{"creatures": [...]}`), several per file;
`R.load_entries()` refuses duplicate ids across files. Nothing is written until ctrl+s, and ctrl+s refuses while
anything changed has lint errors (`blocking_errors()`).

The tree (`on_mount`, `fill_owner()`) has "Common actions" / "Creatures" / "Fighters" groups. New / Copy / Delete and
ctrl+n act on actions; `new_owner` / `new_category` say where New puts one. The right panel's matchup lists (
`matchup_options()`) name fighters and creatures as `sheet:{i}` / `creature:{i}`, i being the position in `self.owners`;
`rebuild_matchups()` (added for renames) rebuilds them keeping the selection. The builder's `build(draft)` returns
`(char, errors, warnings)`: stats normalized to the tier budget, initiative, HP, stamina, status; `balance.builder()`
imports it.

## Goals / Non-Goals

**Goals:**

- Create, duplicate and delete fighters and creatures from the editor, with the same "nothing is written until save"
  rule as everything else in it.
- New characters are valid at once (the engine loads them, the lint has no errors).

**Non-Goals:**

- Generating own actions or prose (reasons, notes) for a new fighter: that stays the skill's job.
- Moving a creature between files, or renaming files.

## Decisions

1. **Create on save, not immediately.** A new fighter is an `Owner` with a `Source` whose path doesn't exist yet (flag
   `new`), marked dirty; `action_save` writes it like any sheet. `sheet_to_save()` treats a missing file as "fresh" (
   current status = starting status). Rationale: the editor never writes before ctrl+s today; quitting without saving
   must leave no trace. Alternative (the note's first option): write the file at once; rejected for that reason.

2. **Delete on save too.** Deleting marks the owner `deleted`, hides it from the tree and the matchup lists and marks
   its source dirty. `action_save` removes the sheet file, or removes the template from its file's `creatures` list and
   writes the file. Until then the deletion can be undone by quitting without saving. A sheet that is mid-fight (
   `fresh()` false) asks a second, explicit confirmation.

3. **New fighter through the builder.** The dialog asks name, tier and style; the draft has every stat at the tier's
   average and no own actions; `build()` fills the rest. The slug comes from `R.file_slug(name)`. Refused: an empty
   name, a name another sheet already uses (names are identities in fights), and an existing file for the slug.
   Rationale: same numbers as skill-made sheets. If the skill isn't there (`balance.builder()` is None), the editor
   builds the sheet itself with `balance.derived()` and the tier budget.

4. **New creature.** The dialog asks id (snake_case, unique across every creature file), name, creature type and the
   target file (an existing `data/common/creatures/` file or a new file name, created on save as `{"creatures": [...]}`). The
   template has every stat at 5, no actions and an empty description (the lint warns about it). Rationale:
   `lint_creature` and `R.check_creature` already cover validity.

5. **Duplicate.** Copy uses the selected character: a fighter gets a new name and slug (" copy" suffix made unique),
   with its actions and a fresh status; a creature gets a new id and name in the same file.

6. **Buttons by mode.** When the middle panel shows a fighter or creature (`mode` sheet / creature), New / Copy / Delete
   act on characters; with a group node ("Fighters", "Creatures") highlighted, New creates that kind; otherwise they act
   on actions as today. ctrl+n follows the same rule.

7. **Stable matchup keys.** Matchup values become `sheet:<path>` and `creature:<file>#<id>` instead of positions, and
   `rebuild_matchups()` runs after adds, deletes and renames; a selected character that is deleted falls back to "every
   stat 5". Rationale: positions shift when owners are removed, and a selection would silently point to someone else.

## Risks / Trade-offs

- [Duplicate fighter names break fights (ranges, pins and compulsions are keyed by name)] → refused when creating or
  duplicating; the existing lint warning stays for edits.
- [Duplicate creature ids make the whole folder fail to load] → refused in the dialog; `lint_creature` keeps checking.
- [Deleting a sheet a fight still uses] → second confirmation for mid-fight sheets; the fight's own copies of
  creatures (in `data/logs/`) are not affected.
- [A new file that is never saved] → nothing is written before ctrl+s; quitting asks as for any unsaved change.
- [Tests touching real data] → every test runs on the `tmp_path` copies of the `data` fixture.

## Open Questions

- Should the duplicate-name lint for sheets become an error everywhere, not only on creation?
