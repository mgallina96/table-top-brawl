## Why

Four small things keep the screens from being usable with the keyboard alone, found in play:

1. **`<` and `>` go the wrong way round.** On a map with levels `<` shows "the level above" and `>` "the level below"
   (`MapView.BINDINGS`: `less_than_sign` -> `level(1)`, `greater_than_sign` -> `level(-1)`). Everywhere levels are laid
   out left to right they run ground first: the editor's level bar (`LevelBar`, buttons mounted in `level_names()`
   order, the ground leftmost), the overview (`ov_spot()` moves level `z` by `z * (w + OV_GAP)` to the right) and the
   file's `levels` list. So `<` moves to the tab on the right and `>` to the one on the left.
2. **The editor tree's "Folder" button text sits off.** The seven buttons under the tree are a four-column grid
   (`#tools { grid-size: 4; grid-columns: 1fr; grid-gutter: 0 1 }`) in a 42-wide column: the columns come out 9, 10,
   10 and 10 cells, and every label is centred (`content-align: center middle`), so labels of different lengths start
   at different offsets: in a headless render "New" starts at column 3 and "Folder", right under it, at column 1, and
   "Copy" / "Rename" differ the same way. Row two reads shifted left of row one.
3. **Only some panels have a key.** The fight screen writes a key on two panels (`Action (a)` on the action list, `m`
   for the map) and the target / object / compel lines show theirs (`t`, `o`, `c`); the roster, the details, the log
   and the big map's strip have none, so they need the mouse or Tab. The editor has none for anything: the tree, the
   forms, the JSON tab, the painter, the palette, the placer's lists and the figures are reached with Tab or a click.
4. **Quit is not one key.** `StartApp` (`Binding("q", "quit", "Quit")` shown in the footer, `ctrl+q` hidden) and
   `TournamentApp` (the same) quit on plain `q`; `FightApp`, `ScenarioApp` and `EditorApp` only on `ctrl+q`.

## What Changes

- **`<` goes to the tab on the left and `>` to the tab on the right.** One function says in which order the levels are
  drawn (`level_order()`, ground first), and the key steps along it; the level bar, the overview and the keys use it.
  This flips the keys in the fight screen's map, the placement screen, the editor's painter and the scenario placer
  (all `MapView`). Their descriptions, tooltips, hints and manual lines follow.
- **The tree's buttons line up.** Labels are left-aligned in their cell (`content-align: left middle; text-align:
  left`) in all seven buttons; the dead `#folder-tools` rules in `TreePane.DEFAULT_CSS` go.
- **Every panel has a focus key, written on its border.** A panel is a focusable widget that is more than one control
  (a list, a scroll area, a map, a text area, the figures). Each gets a plain key, the same key is its border title's
  suffix (`Fighters (F)`), and it works whenever no text field has the focus, so it never steals typing. Screens with
  one panel (most dialogs) need none. The table is in design.md (fight screen: `F` fighters, `D` details, `N` log or
  the big map's strip, with the existing `a`, `m`, `t`, `o`, `c`; the pickers and the bracket get their own letters;
  the roster dialog `l` and `d`; the editor: `t` tree, `F` form, `n` JSON, `i` figures, `M` map, `g` glyphs, `e`
  entries, `d` entry details, `b` briefing, `p` people, `T` tiles, `R` tile rules). No `alt` or `ctrl` combinations.
- **Getting back, and out of a field.** `Esc` in a text field (an input, a choice, a text area) leaves it: the focus
  moves to the panel that holds the field, else to the home panel (the editor's tree, the roster dialog's list); then
  the panel keys work. So the flow is "Esc, then the key". On the fight screen `Esc` in a read-only pane or a one-line
  choice returns to the action list. Panels with their own Esc (the map, the painter, the placer, the tree) keep it;
  their way out is another panel's key. In the roster dialog the first Esc leaves the path field and the second closes.
- **A test makes it stick.** A table per app and screen lists the panels; a test walks every screen, finds each
  focusable widget that is not a single control, and fails when it has no table row, no key on its border, or a key
  that another binding already uses. A second test fails when a new `Screen` or `App` class is in neither list.

- **Quit is `ctrl+q` everywhere.** The plain `q` bindings of `StartApp` and `TournamentApp` go; their `ctrl+q` shows in the
  footer (`^q Quit`). `q` is free afterwards (not reused; the keys screen keeps closing on it). The editor already asks
  before quitting with unsaved changes (`action_quit_safely`) and keeps doing so.

## Capabilities

### New Capabilities

None

### Modified Capabilities

- `fight-screen`: the level keys, the map pane's title, the keys screen's Panes group, panel keys on the fight screen
  and on its other screens, getting back.
- `editor`: the level keys in the map form and the placer, panel keys, the tree's button alignment.
- `test-suite`: the panel-key tests.
- `user-docs`: the manual explains keyboard-only use.

## Impact

- `src/fights/ui/mapview.py`: `level_order()`, `MapView.BINDINGS` (`<` -> `level(-1)`, `>` -> `level(1)`, new
  descriptions), `action_level()` steps along the order; `ov_spot()` and `level_names_line()` read the same order.
- `src/fights/ui/panels.py` (new, shared): `Panel`, `title_with_key()`, `panel_bindings()`, `focus_panel()`, the
  `PanelKeys` mixin for screens and the apps other than `FightApp` and `EditorApp`, `CONTROLS`.
- `src/fights/fight.py` (`KEY_GROUPS` Panes: `F`, `D`, `N`, `S`, `Esc`; `action_focus_pane()` shows a toast for a hidden
  pane; screens' `PANELS`), `src/fights/ui/fight/{actions,roster,map,log,panes,start,tournament}.py` (titles,
  `SelectableLog.focus_on_click()`, the strip's top border), `src/fights/editor.py` (panel bindings, one action, the field-leaving Esc, CSS),
  `src/fights/ui/editor/{tree,panes,maps,scenarios,tiles,tournaments,records}.py` (titles, tab labels, tables, the
  `LevelBar` order and tooltips).
- Tests: `tests/test_panel_keys.py` (new, core), `tests/test_panel_keys_fight.py` (new, `tui_fight`),
  `tests/test_panel_keys_editor.py` (new, `tui_editor`), `tests/panel_check.py` (new helper), the level tests
  (`tests/test_levels.py`, `tests/test_editor_levels.py`: keys swapped), `tests/test_fight.py` and
  `tests/test_start_menu.py` (titles that now end in a key), `tests/test_editor.py` (the tree's buttons).
- Docs: `docs/dev/ui.md`, `docs/dev/testing.md`; manual `fight-screen.md`, `playing.md`, `map.md`, `editor.md`,
  `scenarios.md`, `tournaments.md`, `keys.md` (generated) and every screenshot that shows a bordered panel.
- Nothing in `data/`, the engine, the AI, the ratings or the narrator's words changes; no refreeze, no rating rerun.
  `FightApp` and `EditorApp` keep their coupling: they gain bindings and one method each, no new class.
