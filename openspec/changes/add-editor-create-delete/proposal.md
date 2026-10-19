## Why

The editor edits existing fighter sheets and creature templates, and creates and deletes actions, but new characters
still have to come from the brawl-character skill. Quick NPCs and new monsters should be possible from the editor, and
so should removing ones that are no longer wanted.

## What Changes

- **New fighter:** a dialog (name, tier, style) builds a sheet with the builder (stats at the tier's budget, initiative,
  HP, stamina, fresh status, no own actions) and adds it to the tree; the file `data/fighters/<slug>.json` is written on
  save. A name another sheet already uses, or an existing file, is refused.
- **New creature:** a dialog (id, name, creature type, target file in `data/common/creatures/` or a new file name) adds a
  template with every stat at 5 and no actions; written on save. An id another creature already uses is refused.
- **Delete** a fighter or a creature, after confirmation; it disappears on save, not before. A sheet in the middle of a
  fight needs a second confirmation.
- **Duplicate** a fighter or a creature under a new name / id.
- The New / Copy / Delete buttons (and ctrl+n) act on the character when a fighter or creature is selected, and on
  actions as today otherwise.
- The attacker / defender lists follow added and removed characters, and identify them by a stable key rather than by
  position.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `editor`: creating, duplicating and deleting fighter sheets and creature templates; save-time file creation and
  removal; matchup lists keyed by stable ids.

## Impact

- `editor.py`: new dialogs (`NewFighterScreen`, `NewCreatureScreen`), `Owner` (a `deleted` / `new` flag), `action_new` /
  `action_copy` / `action_delete` dispatch by mode, `action_save` (create and delete files, remove creature entries),
  `sheet_to_save()` (a new sheet has no file on disk yet), `matchup_options()` / `fighter_for()` /
  `rebuild_matchups()` (stable keys).
- `engine/balance.py`: uses the builder's `build()` through `balance.builder()` (already imported there).
- Tests: `tests/test_editor.py` on `tmp_path` copies (the `data` fixture).
- Docs: `CLAUDE.md` (editor: fighters and creatures paragraph, saving sheets).
