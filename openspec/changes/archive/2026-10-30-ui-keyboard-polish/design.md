## Context

What the code does today (all paths under `src/fights/`):

- **Level keys.** `ui/mapview.py`, `MapView.BINDINGS`: `less_than_sign` -> `level(1)` "Level up", `greater_than_sign` ->
  `level(-1)` "Level down"; `action_level(step)` shows `window.level + step` (so `<` is `z + 1`, the level above).
  Levels are laid out ground first, left to right, in every place that lays them out:
  - `ui/editor/maps.py`, `LevelBar` (`#level-bar`, above the painter): `sync()` mounts one `Button` (`.lvpick`,
    `name="level:{z}"`) per `level_names(data)` entry, in order, before `+` and `level…`; the ground is leftmost.
  - `ui/mapview.py`: `ov_spot()` puts level `z` at `z * (w + OV_GAP)` cells to the right; `level_names_line()` writes
    the names in that order.
  - The scenario placer (`ScenarioPlacer`, a `FittedMap`) has no bar, only a hint, "(< > levels)" (`scenarios.py`); the
    fight map and the placement screen (`#placemap`) have no tabs, the title names the level.
  `MapView` is shared by the fight map, the placement screen, the painter and the placer, so one change covers them.
- **The editor's tool buttons.** `ui/editor/tree.py`, `TreePane._compose_tools()`: seven compact `Button`s
  (`#new #copy #export #delete #folder #rename #move`) in `Grid(id="tools")`. `editor.py` CSS:
  `#tools { height: 2; grid-size: 4; grid-columns: 1fr; grid-gutter: 0 1; }`, `#tools Button { width: 100%;
  min-width: 6; }`. `#left` is 42 wide, so the cells are 9, 10, 10, 10 (measured in a headless run:
  `new` x=0 w=9, `copy` x=10 w=10, `export` x=21 w=10, `delete` x=32 w=10; the second row the same). Textual's
  `Button` has `content-align: center middle` and `text-align: center`, so the 5-cell " New " and the 8-cell " Folder "
  sit differently in their cells: rendered, "New" starts at column 3 and "Folder" at column 1 (likewise "Copy" and
  "Rename"): the first letters zigzag and row two reads shifted left. `TreePane.DEFAULT_CSS` still
  has `#folder-tools` rules for a container that no longer exists.
- **Panel keys today.** `FightApp.KEY_GROUPS` "Panes": `t` / `o` / `c` -> `cycle('targets' | 'pool' | 'compel')`
  (they step the `Selector`, they do not focus it; the key is in its text, `1/3 (t)`), `T` -> `pick_target`, `a` ->
  `focus_pane('actions')`; "Map": `m` -> `map` (shows and focuses the map, hides it from the focused map). The key is
  on the border for two panels: `actions.py` sets `ol.border_title = "Action (a)  [cost]  ★ personal ..."`, and
  `RosterPane.refresh_roster_text()` sets `Fighters, by distance (v)` for a big fight (that `v` is the order key, not a
  focus key). The map's border title is just the name (`Board.map_title()`). `#side` (`RosterPane`, a `VerticalScroll`),
  `#detailbox` (`VerticalScroll`) and `#strip` (`StripLog`, a `RichLog`) are focusable and have no key; `#log`
  (`SelectableLog`) is `can_focus = False` so a click on it never takes the focus from the actions (its text is
  selected with the mouse). The editor has no panel key and no border title (its borders are bare).
- **Where bindings live.** The apps' bindings: `FightApp.BINDINGS` (flattened `KEY_GROUPS`), `EditorApp.BINDINGS`
  (`ctrl+s ctrl+n ctrl+e ctrl+q`, all `priority=True`), `StartApp`, `ScenarioApp`, `TournamentApp`. A modal screen
  declares its own (an app's non-priority bindings do not reach a modal). A widget's bindings win over the screen's and
  the app's while it has the focus (`MapView`: `h j k l H J K L`, `c`, `z`, `[ ] < >`, Enter, Esc; `MapPainter`: `r o e -`,
  space; `ScenarioPlacer`: `f s o w z c v`, Enter, Delete; `TreePane`: `m`, Esc). A plain letter typed in an `Input`
  or `TextArea` never reaches a binding (they stop printable keys); a closed `Select` has no letter bindings, and an
  open one takes letters for type-to-search (Esc closes it). The roster dialog already shows the pattern: `r` toggles
  "reset", and `ctrl+r` does it "while typing a path".
- **What Esc does in a text field today.** `Input`: nothing, so Esc reaches the screen: in the roster dialog (and the
  other dialogs) it closes or cancels (`Binding("escape", "dismiss" | "cancel")`); in the editor's main screen it is
  unbound there. `TextArea` with `tab_behavior="indent"` (the JSON text, the briefing) handles Esc itself: it stops
  the event and calls `focus_next()`. `Select`: Esc dismisses its open list (`SelectOverlay`), a closed one ignores it.
- **Coupling.** `FightApp` is at the CBO bound (15), `EditorApp` at 14 (`docs/dev/ui.md`).

## Goals / Non-Goals

**Goals**

- `<` is the tab on the left and `>` the tab on the right, in every place levels are laid out, and stays so if the
  order of the tabs ever changes.
- The tree's seven buttons read as two tidy rows.
- Every panel of both apps is reachable by a key, shows it on its border, and the key never fights another binding or
  eats typing. A test fails when a panel is added without one.

**Non-Goals**

- New actions for the panels (scrolling keys beyond what the widgets have, a command to resize them).
- Keys for single controls (buttons, inputs, selects, ticks, the `Selector` lines, collapsible titles, the tab strip):
  Tab and shift+Tab reach them inside their panel, and `t o c` already cycle the selectors.
- Renaming or rebinding any existing key other than `<` and `>`.
- Mouse behaviour (a click still focuses what it did, the log still doesn't take focus on click).

## Decisions

### 1. `<` and `>` step along the tabs' order

`mapview.level_order(grid) -> list[int]` returns the levels in the order they are drawn from left to right: today
`list(range(grid["levels"]))`, ground first, `[0]` for a map without levels. It is the one place that says it.
`LevelBar.sync()` builds its buttons from it, `level_names_line()` and `ov_spot()` read it (so a future order is
changed in one place), and `MapView.action_level(step)` moves `step` places along it: `-1` is the tab on the left,
`+1` the one on the right.

```python
BINDINGS = [
    Binding("less_than_sign", "level(-1)", "Previous level (the tab on the left)", show=False),
    Binding("greater_than_sign", "level(1)", "Next level (the tab on the right)", show=False),
]
```

- At an end the toast says which way is closed: "No level below the bar floor" (the left end) / "No level above the
  mezzanine" (the right end): the words are about the levels, the key is about the tabs. On a map without levels the
  toast stays "This map has one level".
- The fight screen's map shows no tabs, so `<` there goes "left" in the sense of the overview (`z` toggles it), where
  the levels sit side by side with the ground leftmost.
- Text that said "above / below" for the keys changes: the keys screen rows, `LevelBar`'s tooltips ("paint {name}
  (< / > on the map: the level on the left / right)"), `PAINTER_HELP`, the placer's hint ("(< > levels)" stays, it
  names no direction), the manual's lines.

*Alternative: reverse the tabs (top level on the left) so `<` stays "up".* Rejected: the file lists `levels` bottom up,
the overview and the bar already read ground first, and a stack drawn from the top down would put "the ground" at the
far right of a row, against the way the maps page numbers levels.

*Alternative: keep the keys, label them.* Rejected: the author's request is that the keys follow the tabs.

### 2. The tree's buttons: left-aligned labels

In `EditorApp.CSS`:

```css
#tools Button { width: 100%; min-width: 6; content-align: left middle; text-align: left; }
```

Every label then starts at the same offset in its cell (the button's own 1-cell padding), so columns line up whatever
the cell widths (9 or 10); the one-cell difference between the first column and the others is invisible. The grid,
the 42-wide column and the button order stay (the screenshots keep their layout). The dead
`TreePane #folder-tools` rules (and their `DEFAULT_CSS`) are deleted.

*Alternative: widen `#left` to 43 so the four columns are 10 each.* Rejected for this change: it moves the centre
column of every editor screenshot and test that measures it, for a gain left alignment already gives.
*Alternative: a 3-column grid.* Rejected: 7 buttons make an orphan row either way, and the order New/Copy/Export/Delete
then folders would break across rows.

### 3. What a "panel" is

A **panel** is a widget the user can focus (`can_focus`, displayed, not under a `display: none` ancestor) that is not a
single control. The **controls** are exempt, by class name in `ui/panels.CONTROLS`: `Button`, `Input`, `Select`,
`SelectCurrent`, `Tick`, `Checkbox`, `Switch`, `Selector`, `CollapsibleTitle`, `ContentTabs` (the Form / JSON tab strip;
the tabs carry the keys of the two panels they switch, decision 5). Everything else is a panel: `Tree`, `OptionList`
and its subclasses (`TickList`, `PeopleList`), every `VerticalScroll` / `RichLog` that can focus, `MapView` and its
subclasses, `TextArea`, the editor's record forms (focusable `Vertical`s).

A **screen with one panel** (and an app screen with one) needs no key: there is nothing to move to; `Tab` already
reaches its controls. A **screen with two or more panels** must give each a key and a border title that ends in it.

### 4. Which key, and when it works

A `Panel` is `(id, title, key)`; each app and screen that has panels declares `PANELS` (a tuple of them) and adds
`panel_bindings(PANELS)` to its `BINDINGS` (`Binding(key, "focus_panel('id')", "Focus the <title>", show=False)`).

- **Every panel key is a plain key** (a lower or upper case letter), in both apps and on every screen. A key typed in a
  text field never reaches a binding, so panel keys don't steal typing; they work as soon as the focus is on anything
  that is not a text field. No `alt` or `ctrl` combinations: macOS terminals need Option-as-Meta for `alt`, and the
  editor's `ctrl+` keys are taken.
- **Esc leaves a text field** (decision 6), so "Esc, then the key" reaches any panel from a form.
- The key can be shadowed only by a binding of the focused widget itself (a focused widget's bindings win over the
  screen's and the app's). So a panel key must not equal any binding that is active when no text field has the focus,
  on the widgets the same screen can focus: the editor's painter and placer and the map's own letters are why the
  editor's map key is `M`, the tiles' `T` and the rules' `R`, not `m`, `l`, `r`.
- The border shows exactly what to press: `Fighters (F)`, `Records (t)`.
- A key whose panel is not displayed (the details in the big map, `M` with an action open) does not move the focus and
  says so in a toast. It is not silently swallowed.

*Alternative: `alt+<letter>`.* Rejected: macOS terminals need Option-as-Meta.
*Alternative: `ctrl+<letter>`.* Rejected: terminals send `ctrl+i`, `ctrl+m`, `ctrl+h`, `ctrl+j` as Tab, Enter,
Backspace, and the editor already uses `ctrl+s n e q z y`.

### 5. The key table

Letters are chosen from the ones the screen's own bindings, its focused widgets' bindings and the app's leave free
(conflicts checked, below). `F D N S` are upper case like the fight screen's other variants (`M`, `T`, `W`, `A`).

**The fight screen** (`FightApp`, `MatchApp`; plain letters):

| Panel (widget id) | Key | Border title | Status |
|---|---|---|---|
| Actions (`#actions`) | `a` | `Action (a)  [cost]  ★ personal ...` | existing |
| Map (`#map`) | `m` | `<map name>[ · <level>] (m)` | existing key, new on the border |
| Target / Object / Compel (`#targets #pool #compel`, `Selector`) | `t` `o` `c` | in the line: `1/3 (t)` | existing, cycle (controls) |
| Fighters (`#side`) | `F` | `Fighters (F)`, big fight: `Fighters (F) · by distance (v)` | new |
| Details (`#detailbox`) | `D` | `Details (D)` | new |
| Log (`#log`) | `N` | `Log (N)` | new |
| Log strip (`#strip`, big map only) | `N` | `Log (N)` | new, same key: the log, wherever it is shown |

- `N` focuses `#log`, or `#strip` while the map is big (`.-expanded #log` is `display: none`). The strip gets a top
  border (`border-top: solid $secondary`, one row) to carry the title; `STRIP_SIZES` count lines of text, so the strip's height
  is `lines + 1` and `screen_layout()` adds the row.
- `SelectableLog` becomes focusable (`can_focus = True`) with `focus_on_click() -> False`, so a click selects text as
  before and only the key (or Tab) focuses it. Focused, the `#side`, `#detailbox` and `#log` borders light up like
  `#map:focus` (`round $warning`).
- `FightApp.action_focus_pane(wid)` already exists (`a`); it serves the four new keys, and says why when the pane is
  hidden (the big map hides `#side`, `#work`, `#log`; narrow terminals hide panes).
- Conflicts checked for `F D N S`: `FightApp.BINDINGS` (`? ctrl+c ctrl+q x d w W r h u ctrl+z t T a o c i A p . + = -
  m M v O R b B Z f g e n s P K`), `MapView.BINDINGS` (arrows, `h j k l H J K L`, PgUp, PgDn, Enter, Esc, `c`, `[`, `]`,
  `<`, `>`, `z`), `Selector` (`left right`), `OptionList` / `VerticalScroll` / `RichLog` (arrows, Home, End, PgUp,
  PgDn, Enter), `MatchApp` (adds Enter), Textual's palette (`ctrl+p`). None of `F D N S`. Letters left over after them:
  `q y E G I Q U V X Y`. `h j k l H J K L` are never used for a panel because they are the focused map's keys, and
  an app-level key is shadowed exactly when the map has the focus.

**The fight's other screens:**

| Screen | Panels (widget id) | Keys | Bindings checked |
|---|---|---|---|
| `ScenarioPickScreen` | Scenarios (`#scnlist`), Briefing (`#scnbrief`) | `s`, `b` | Enter, Esc; `ScenarioApp`: `ctrl+q`, `?` |
| `SlotScreen` | Slots (`#slotlist`) only (`#slotcard` and `#scnmap` can't focus) | none | Enter, Esc |
| `FighterPickScreen` | Fighters (`#picksheets`), Creatures (`#pickcreatures`), Fighter (`#pickcard`) | `f`, `c`, `s` | Enter, space, `+`, `-`, Esc; `StartApp`: `ctrl+q`, `?` |
| `TournamentPickScreen` | Tournaments (`#tourlist`), Summary (`#toursum`) | `t`, `s` | Enter, Esc; `StartApp` |
| `MenuScreen` | New / Resume list (`#menu`), Details (`#detail`) | `m`, `d` | Enter, Esc; `StartApp` |
| `HomeScreen` | none (two buttons) | none | `n`, `r`, left, right |
| `TournamentApp` | Bracket (`#stages`), Still in (`#people`) | `b`, `s` | Enter, `a A p`, left, right, `?`, `ctrl+q` |
| `RosterScreen` (dialog) | Roster list (`#rosterlist`), Summary (`#rostersummary`), a path field (control) | `l`, `d` | `r`, `ctrl+r`, Esc (see decision 6); the fight screen's keys don't reach a modal |
| `PlacementScreen` | the map (`#placemap`) | none (one panel) | `a u z`, Esc, `<` `>` |
| `MapPickScreen` | the list (`#picklist`) | none | Esc |
| `TargetScreen`, `EnvScreen`, `SpawnScreen`, `SidesScreen`, `KeysScreen`, `MatchSidesScreen` | one panel each (a list, or a scroll area around controls) | none | Esc, `?`/`q` (keys) |

The two menus' titles become `New (m)` / `Resume (m)`, `Details (d)`; the pickers' `Fighters (f)`, `Creatures (c)`,
`Fighter (s)`, `Tournaments (t)`, `Summary (s)`, `Scenarios (s)`, `Briefing (b)`, the bracket's `<name> (b)` and
`Still in (s)`, the roster dialog's two panes get borders and titles `Roster (l)`, `Summary (d)`. In the
bracket, "any other key but Enter pauses" the auto-start countdown: a panel key pauses it like any key.

**The editor** (`EditorApp`; plain keys):

| Panel (widget id) | Key | Where the key shows | Shown for |
|---|---|---|---|
| Records tree (`#tree`) | `t` | border `Records (t)` | always |
| Form (the open record's form: `#form`, `#form-sheet`, `#form-creature`, `#form-object`, `#form-tournament`; for maps, scenarios and tilesets the first field of `#form-map`, `#form-scenario`, `#form-tileset`) | `F` | tab label `Form (F)` | always; switches to the Form tab |
| JSON (`#json`) | `n` | tab label `JSON (n)` | always; switches to the JSON tab |
| Figures (`#right`, `SidePane`: matchup, lint, stats, strength) | `i` | border `Figures (i)` | always |
| Map (`#painter` or `#placer`) | `M` | border `Map (M)` | a map or a scenario |
| Glyphs (`#palette`) | `g` | border `Glyphs (g)` | a map |
| Entries (`#entries`) | `e` | border `Entries (e)` | a scenario |
| Entry details (`#entry-fields`) | `d` | border `Entry (d)` | a scenario |
| Briefing (`#scn-briefing`) | `b` | border `Briefing (b)` | a scenario |
| People (`#tn-people`) | `p` | border `People (p)` | a tournament |
| Tiles (`#ts-tiles`) | `T` | border `Tiles (T)` | a tileset |
| Tile rules (`#ts-right`) | `R` | border `Rules (R)` | a tileset |

- The form tab is a `TabPane` titled `Form (F)` and the JSON one `JSON (n)`: the forms have no border of their
  own (they fill the tab), and the key sits on the tab that holds them. `#entry-fields`, `#ts-right`, `#tn-people`,
  `#scn-briefing` and `#right` get `border: round $secondary` (lit `$warning` on focus, as `#painter:focus` is lit
  `$accent` now), so a title can show.
- Keys are chosen so that no two panels displayed together share one; `M` serves the painter and the placer
  because only one of them is ever shown.
- Editor modal dialogs (`AskScreen` and its subclasses, `ConfirmScreen`, `PickScreen` and subclasses, `NewMapScreen`,
  `NewScenarioScreen`, `LegendDetailScreen`) each have at most one panel (`PickScreen`'s `OptionList`, `LegendDetailScreen`'s
  `#ld-effects`), so none takes a key.
- Conflicts checked, against every binding active when no text field has the focus: `EditorApp.BINDINGS` (`ctrl+s ctrl+n
  ctrl+e ctrl+q`), `TreePane` (`m`, Esc), Textual's `Tree` (`shift+left`, Enter, space, arrows, Home, End, PgUp, PgDn; no
  type-ahead), `MapPainter` (space, Enter, Esc, `r o e -`, plus `MapView`'s: arrows, `h j k l H J K L`, PgUp, PgDn, `c`,
  `[`, `]`, `<`, `>`, `z`), `ScenarioPlacer` (`f s o w z c v`, Enter, Esc, Delete, plus `MapView`'s), the forms
  (`ctrl+z`, `ctrl+y`), `OptionList` (arrows, Home, End, PgUp, PgDn, Enter), `Select` (Enter, space, arrows; its open list
  types to search and is closed by Esc first), `Collapsible` / `Button` (Enter), `Tick` (space), `Tabs` (left, right),
  the command palette (`ctrl+p`). The letters used are `t F n i M g e d b p T R`; `e` is the painter's eyedropper but the
  painter and the scenario's entries are never shown together; `m f s o w z c v r l h j k` are taken as listed, so they
  are not used.

### 6. Getting back, and out of a field

- **Esc leaves a text field.** A text field is an `Input`, a `Select` (closed; an open list closes first), or a
  `TextArea`. Esc moves the focus to the panel that holds the field (the nearest focusable ancestor in the screen's
  `PANELS`: the open form, the figures, the entry's fields), else to the screen's home panel (the editor's tree; the
  roster dialog's list). Nothing is edited, applied or cancelled; every edit applies as typed, so the field keeps its
  value. *Why move the focus instead of dropping it:* with no focus the arrows and PgUp / PgDn do nothing and the app
  has to guess where a key goes; with the focus on the enclosing panel the user can scroll it, and the panel keys
  work from there (they only fail inside a text field). *Why not always the tree:* the user was working in a form
  and Esc should land next to it; the tree is one key away (`t`).
- **Editor.** A priority binding `escape` -> `leave_field` on `EditorApp`, whose `check_action` is true only when the
  main screen has the focus in an `Input`, a closed `Select` or a `TextArea` (it must beat `TextArea`'s own Esc, which
  calls `focus_next()`; for the JSON text and the briefing, which are panels themselves, Esc goes to the tree). It is
  false on modal screens, so dialogs keep their Esc. The tree, the painter and the placer are not text fields and keep
  theirs. Esc in these fields does nothing else today in the main screen (checked: only the dialogs, the painter, the
  placer and the tree bind it).
- **Roster dialog.** The one fight screen with both a text field and two panels. `RosterScreen`'s `escape` becomes one
  action: with the path field focused it focuses the roster list; otherwise it dismisses. So the first Esc leaves the
  field and the second closes, as the keys screen already hints ("in a text field, Esc leaves it first"); its header
  line says it too. Other dialogs have one panel and no keys, so their Esc closes or cancels at once, as before.
- **Fight screen main.** No text field is on it. `Esc` returns the focus to the action list from the roster, the
  details, the log, and the three selector lines (`FightApp` binding `escape` -> `home_pane`, in the Panes group;
  `check_action` is false otherwise, so it never shadows a widget's own Esc). The map keeps its `Esc` ("Stay"), the strip
  its own (focus back to the map). From anywhere else: the panel's key (`a`).

### 7. Where the code goes (coupling)

`FightApp` (15) and `EditorApp` (14) must not reference a new class. Shared, in `ui/panels.py`: `Panel` (a `NamedTuple`),
`title_with_key(panel, extra="")`, `panel_bindings(panels)`, `focus_panel(root, panel)` (focuses the first displayed
widget matching the id; returns False when none is, the caller toasts), `CONTROLS`, and `PanelKeys`, a mixin with
`action_focus_panel(pid)` for screens and the small apps (`ScenarioApp`, `StartApp`, `TournamentApp`). `FightApp` keeps
`action_focus_pane()` (extended) and `EditorApp` gets one `action_focus_panel()`, both calling `focus_panel()`; their
tables are tuples of `Panel` built in the area modules (`ui/fight/panes.py`, `ui/editor/panes.py`) and imported as
data. Titles are set where the pane's border title is already set (`actions.py`, `roster.py`, `map.py`, `log.py`, the
editor forms' `show_*()`), through `title_with_key()`, so a title and its key can't drift apart.

### 8. Tests

- `tests/panel_check.py` (helper, no waiting logic): `panels_of(app)` is the displayed focusable widgets of the current
  screen that aren't `CONTROLS`; `table_of(app)` is the current screen's `PANELS` plus the app's; `problems(app)` lists
  what is wrong: a panel with no table row, a row with no widget (checked across a run, see below), a border title that
  doesn't end in `(<key>)` (the tab label for the form and JSON), a key bound twice on the screen, a key bound by the
  app / screen / any displayed widget's class (`__mro__` `BINDINGS`) other than as a panel binding, a key with a
  modifier.
- `tests/test_panel_keys_fight.py` (`tui_fight`) opens the fight screen (normal, big map), and each screen of the table
  above through the existing helpers, asserts `problems(app) == []`, and presses each key (`press()`) and waits for the
  focus (`until`).
- `tests/test_panel_keys_editor.py` (`tui_editor`) opens an action, a sheet, a creature, an object, a map, a scenario,
  a tournament, a tileset and the JSON tab, asserts the same, presses Esc and then every key of the table from a focused `Input` (and a `Select`, and the JSON text), and the unions
  of the editor tables' ids are all seen (no stale row).
- `tests/test_panel_keys.py` (core): every `Screen`, `ModalScreen` and `App` subclass in `fights` is in `WITH_PANELS`
  (has a `PANELS` table, and the fight / editor tests open it) or in `ONE_PANEL` (a short list with the reason): a new
  screen fails until it is placed; tables are well formed (unique keys, no modifier, no key equal to a `BINDINGS` key of the same class).

### 9. Quit is `ctrl+q` everywhere

Inventory of quit and exit bindings (`grep` for `"q"`, `ctrl+q`, `quit`, `app.exit`):

| App / screen | Quit today | After |
|---|---|---|
| `FightApp` (`KEY_GROUPS` General), `MatchApp` | `ctrl+q` -> `quit`, priority | unchanged |
| `ScenarioApp` (picker, `SlotScreen`) | `ctrl+q` -> `quit`, priority; Esc also quits (nothing written) | unchanged |
| `StartApp` (home, menus, pickers) | `q` -> `quit` (shown in the footer) and `ctrl+q` (hidden, priority) | only `ctrl+q`, `show=True` (`^q Quit`) |
| `TournamentApp` (bracket) | `q` -> `quit` (shown) and `ctrl+q` (hidden, priority) | only `ctrl+q`, shown |
| `EditorApp` | `ctrl+q` -> `quit_safely` (asks first when unsaved), priority | unchanged |
| Dialogs and pickers (`PlacementScreen`, `MapPickScreen`, `RosterScreen`, `AskScreen`, ...) | Esc closes or cancels; no quit key, the app's priority `ctrl+q` works over them | unchanged |
| `KeysScreen` | `q`, `?`, Esc close it (not a quit) | unchanged |

Only the plain `q` of `StartApp` and `TournamentApp` goes. Their docstrings ("q, ctrl+q", "`q` quits") and the manual
lines (`getting-started.md`, `playing.md`, `tournaments.md`, generated `keys.md`) say `ctrl+q`. `q` is then free in
every app: it is not reused for quitting, and the panel keys of the start menu's screens do not take it either (the
letters above avoid it). The editor's confirm-before-quit and the fight's save-after-every-turn stay as they are.

## Risks / Trade-offs

- **A panel key is dead while typing.** Intended: the cost is one Esc ("Esc, then the key"). An Esc in a field moves
  the focus off it, which a user could press by habit; nothing is lost (edits apply as typed).
- **Esc changes in two places.** `TextArea` used to move to the next widget on Esc (now: the panel / the tree), and the
  roster dialog's Esc used to close from the path field (now: leave, then close). Both are in the specs and the
  manual.
- **The strip's border costs a row.** `STRIP_SIZES` (4, 8, hidden) are text lines; with a border the strip takes
  `lines + 1` rows and `screen_layout()` / `Board.set_expanded()` / the layout tests change by one. Fallback if that
  churn is too much: label the strip with `#stripnote`'s line instead of a border and say so in the spec scenario.
- **Titles that end in a key break exact comparisons.** `tests/test_fight.py` (`view.border_title == "Warehouse"`,
  `"Scenarios"`, `"Briefing"`, `"Slots"` stays), `tests/test_levels.py` (`"Two Level Loft · the mezzanine"`,
  `app.grid["name"]`), `tests/test_start_menu.py` (`#menu`). All are updated in the same change (tasks 1).
- **The level keys flip.** Everyone who learned `<` = up has to relearn; the keys screen rows, the toasts and the manual
  say what each does. No saved data holds a key.
- **`SelectableLog` focusable.** A focused `RichLog` scrolls with the arrows and takes `ctrl+c` as the log's copy when it
  has a selection; `focus_on_click() -> False` keeps the mouse behaviour. Auto-play and turns don't move the focus.
- **The `Esc` rules overlap.** `Esc` already means "Stay", "Cancel", "Drop anchor", "Clear marks" and "Close" depending
  on the widget; the new `Esc`s fire only where the focused widget is a text field or a read-only pane (`check_action`),
  so none of those changes.
- **Coupling.** `ui/panels.py` is imported by both area packages; it imports neither (`tests/test_layout.py`).

## Migration Plan

Nothing is saved: no data, state or settings change. The keys are new or swapped in the same release as their manual
pages. Rollback is a revert.

## Open Questions

- Whether `T` (pick target from a list) should also show on the target line as a hint; out of scope.
- Whether the `Selector` lines should take focus on `t` (today `t` cycles without focusing); left as is, since the
  cycle is what the key is used for and `←` / `→` on the focused line do the same.

## What changed in practice

- The fight screen's table is `ui/fight/keys.py` (not `ui/fight/panes.py`: `actions`, `log`, `roster` and `map` read it, and
  `panes` imports `actions` and `log`, which would be a cycle). The editor's is in `ui/editor/panes.py`.
- A row's `id` may be several ids joined by `|` (`log|strip`, `painter|placer`, and the Form's own `form|form-sheet|...`):
  one key serves whichever is shown, so a key is never on two rows and the tests ask for unique keys without exceptions.
- The panel bindings' descriptions are "Focus <title>" (the generated `keys.md` shows them).
- `ui/panels.py` also holds `shown()` and `hidden_message()`; the editor says "No <panel> for this record".
- `docs/dev/ui.md` and `docs/dev/testing.md` outgrew their budgets (12 and 8 KB): raised to 15 and 9 KB in `tests/test_docs.py`.
- `ruff format` reads the Python block of this file: the two bindings above are written as a list.
