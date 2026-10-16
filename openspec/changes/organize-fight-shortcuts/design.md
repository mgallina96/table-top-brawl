## Context

Keys of the fight screen live in four places today:

- `FightApp.BINDINGS` (`fight.py`, about line 885): 25 bindings, 23 with `show=True` (only `equals_sign` and `v` are
  hidden). The `Footer()` composed in `FightApp.compose()` shows them all, plus Textual's `^p palette` entry.
- `MapView.BINDINGS` (`mapview.py`, line 402): 8 step keys and 8 pan keys (no description, hidden), PgUp/PgDn and
  `[` `]` (hidden), Enter "Go there", Esc "Stay", `c` "Recentre", `z` "Overview" (shown while the map is focused, on
  top of the app's). `MapView` is also used by `PlacementScreen` (`#placemap`).
- Modal screens: `PlacementScreen` (`a`, `u`, `z`, hidden Esc), `RosterScreen` (Esc, `r`, hidden `ctrl+r`),
  `SpawnScreen` and `SidesScreen` (Esc). None composes a `Footer`; each has a hint line at the top naming its keys.
- Textual's own: `App.BINDINGS` (`ctrl+q` hidden, `ctrl+c` system) and the command palette (`ctrl+p`,
  `App.COMMAND_PALETTE_BINDING`), whose footer entry is docked right.

`FightApp` overrides `ctrl+q` and `ctrl+c` with priority bindings. Keys typed while an `Input` has the focus (the
scene tags, the roster's path, the spawn cell) go to the input first; that stays as it is.

## Goals / Non-Goals

**Goals:**

- A footer that fits 120 columns and shows only what is used every turn.
- One place that lists every key, grouped by what it is for, built from the bindings themselves so it can't drift.
- A test that fails when a binding is added without a group or a description.

**Non-Goals:**

- Rebinding any key or changing what any key does; user-configurable keymaps.
- The editor's footer (three keys; see the proposal).
- Textual's command palette: it stays as Textual ships it (`ctrl+p`, its footer entry kept), only listed in the keys
  screen.

## Decisions

### 1. The core footer set

`x` Act, `d` Dry run, `i` AI suggest, `m` Map, `f` Fighters, `?` Keys, `ctrl+q` Quit: the only bindings of the
fight screen with `show=True`. Kept to seven so it fits 120 columns with the palette entry. `w` (only for slipping
and throwing actions), `A`/`p`/`.` (only with auto fighters) and `ctrl+c` (a mouse selection is needed anyway) were
considered and left out: each is used in some fights, not every turn. `f`'s footer label becomes "Fighters" (shorter
than "Add/remove fighters"; the keys screen gives the long one through the description). `ctrl+q` is re-declared
with `show=True` in `KEY_GROUPS` (Textual's own is hidden).

Contextual bindings keep their footer entries: with the map focused the footer still adds Enter "Go there", Esc
"Stay", `c` "Recentre", `z` "Overview" (11 entries; the map is focused only while picking a cell, when those are the
keys that matter). Modal screens keep their hint line and get no `Footer`: their hint already lists their keys, and
a second footer would cover the dimmed one behind. So no new footers anywhere.

### 2. Groups are declared with the bindings

`fight.py` gets an ordered module-level table:

```python
KEY_GROUPS: list[tuple[str, list[Binding]]] = [
    ("General", [Binding("question_mark", "keys", "Keys"), Binding("ctrl+c", "copy_log", "Copy", show=False, ...), ...]),
    ("Turn", [...]), ("Panes", [...]), ("AI", [...]), ("Map", [...]), ("Fight", [...]),
]
FightApp.BINDINGS = [b for _, bs in KEY_GROUPS for b in bs]
```

A binding can't be added to the fight screen without picking a group, short of appending to `BINDINGS` directly,
which the test catches (`BINDINGS` must equal the flattened table). `MapView` (in `mapview.py`, which must not import
`fight.py`) and the modal screens carry a class attribute `HELP_GROUP` ("Map"; "Placing", "Roster", "Sides",
"Add object"): every binding of the class goes in that group. Widgets whose bindings belong to one group per class
are the common case, so a per-class name is enough there and nothing has to be kept in sync per key.

Alternatives considered: a `{action: group}` mapping next to `BINDINGS` (two lists to keep in sync, and an action
like `focus_pane('pool')` is an awkward key); a naming convention on descriptions ("AI: faster") (it leaks into the
footer text); Textual's `Binding.group` (it exists, but it is a footer feature that collapses several keys into one
entry, not a section name, and would change how the footer draws them).

### 3. A custom `KeysScreen`, not Textual's keys panel

Textual has `App.action_show_help_panel()` (`HelpPanel` + `KeyPanel`, reachable from the command palette's "Keys").
It was considered and not picked:

- it lists `screen.active_bindings`, i.e. only the focus chain of the moment: the map's keys appear only while the map
  is focused, the app's keys under the focused widget's, so "every key" can't be shown at once;
- its sections are one per class (`BINDING_GROUP_TITLE`), not Turn / Panes / AI / Map / Fight;
- it docks at a third of the width beside the panes, shrinking the screen it explains;
- its content is a rendered table from Textual internals, harder to assert on in tests.

`KeysScreen(ModalScreen)` instead: centred box (`width: auto`, `max-height: 90%`), a `VerticalScroll` with one
`Static` per group (a bold title, then rows `keys  description`), closed by Esc, `?` or `q` (its own bindings, with
`HELP_GROUP = None`: they are not listed). The content comes from a pure function:

```python
def key_rows(app, screen=None) -> list[tuple[str, list[tuple[str, str]]]]   # [(group, [(keys, description)])]
```

- It walks `KEY_GROUPS` in order; the "Map" group gets `MapView.BINDINGS` appended after the app's map keys, under a
  dim sub-line "on the focused map".
- `screen`: when `?` is pressed on a modal screen that has `HELP_GROUP`, that screen's group comes first.
- Rows merge bindings of the same group with the same description into one row, keys joined with " " in declaration
  order, each through `app.get_key_display(binding)` (so `question_mark` reads `?`, `full_stop` `.`, `shift+left`
  `shift+←`): the 8 step bindings become one row "← → ↑ ↓ h l k j  Move the cursor (overview: move the window)",
  `plus`/`equals_sign` one row "+ =  AI faster", `r`/`ctrl+r` one row.
- `ctrl+p` "Command palette" is added to General when `app.ENABLE_COMMAND_PALETTE` (it isn't in any `BINDINGS`).
- Descriptions are the bindings' own; bindings that had none (the step and pan keys) get one. Long descriptions for
  the keys screen only would need a second field; the bindings' `tooltip` is used for that when set (`f`: description
  "Fighters", tooltip "Add or remove fighters"; the row shows the tooltip when there is one).

The `?` binding is on `FightApp`, so it also works over a modal screen (the app is always in the binding chain);
`action_keys()` does nothing when a `KeysScreen` is already on top.

### 4. The test that keeps it honest

In `tests/test_fight.py`:

- `FightApp.BINDINGS == flatten(KEY_GROUPS)`; every binding there and in `MapView.BINDINGS` and the modal screens'
  `BINDINGS` has a non-empty description; every `Screen`/`Widget` subclass defined in `fight.py` or `mapview.py` that
  declares `BINDINGS` (found by scanning the modules' classes) has `HELP_GROUP` set or is `KeysScreen`. A new
  widget with keys and no group, or a key with no description, fails here.
- The footer set: `{b.key for b in FightApp.BINDINGS if b.show} == {"x", "d", "i", "m", "f", "question_mark",
  "ctrl+q"}`, and headless, the `Footer`'s `FooterKey` widgets on the fight screen show exactly those (plus the
  palette).
- Every key of every binding appears in `key_rows(app)` exactly once; group names and order are
  General, Turn, Panes, AI, Map, Fight.
- Headless: `?` opens the screen, Esc/`?`/`q` close it, a turn is not affected (no action played, selection kept);
  `?` over the roster lists the roster's group first; every former footer key still works (a parametrized check that
  each binding's action still resolves to a method on its class).

## Risks / Trade-offs

- [Rarely used keys become less discoverable] → `?` Keys is always in the footer, and the modal screens keep their
  hints.
- [`?` typed into an Input (scene tags, roster path) types a `?` instead of opening the screen] → same as every other
  letter key today; Esc leaves the input first. Noted in the screen's hint line.
- [Textual changes `get_key_display()` output] → tests compare against `app.get_key_display()`, not literal glyphs,
  except for `?`.
- [`HELP_GROUP` per class can't split one widget's keys across groups] → no widget needs that today; if one does,
  `KEY_GROUPS`'s shape can be reused for it.

## Migration Plan

Display only: no saved data, settings or sheets change. Rollback is reverting the commit.

## Open Questions

None.
