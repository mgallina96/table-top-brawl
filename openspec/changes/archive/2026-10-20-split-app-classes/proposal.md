## Why

After `src-layout-and-lint`, pyscn rates `src/` B (76). Its remaining critical findings are all class coupling
(CBO, the number of other classes a class uses). Two of them are real design problems:
- **`EditorApp`** (`src/fights/editor.py`) is about 4600 lines and 288 methods, and uses 37 classes. It holds every
  editing area in one class: the record forms (actions, fighters, creatures), maps, scenarios, tilesets and objects.
- **`FightApp`** (`src/fights/fight.py`) is about 3200 lines and 200 methods, and uses 22 classes. It holds the map
  pane, the log strip, the roster, the action and target panel, auto-play and the layout.

The other eight critical classes are screens and forms that use 8 to 12 classes. Most of those are Textual
widgets they compose (`Horizontal`, `Static`, `Button`, ...), because pyscn's threshold of 7 counts every widget. Those
are accepted where splitting buys nothing, and recorded.

## What Changes

- **`EditorApp` is split by editing area.** Each area becomes a Textual container widget in `src/fights/ui/` that
  composes its own form and handles its own events: the record forms, maps, scenarios, tilesets and objects, plus the
  tree and the JSON view. `EditorApp` keeps what spans areas: selection, the dirty and unsaved state, save, the
  New / Copy / Delete dispatch and quit.
- **`FightApp` is split by panel.** The map pane, the log strip, the roster, the action and target panel and the
  layout become widgets or helper classes in `src/fights/ui/`, and auto-play becomes a controller class. `FightApp`
  keeps the turn flow, the scenario tick and waves, and the settings.
- **A coupling bound.** No class in `src/` uses more than 20 classes; `EditorApp` and `FightApp` use at most 15 each.
  A test checks it with pyscn (skipped when pyscn isn't installed). Every class still above pyscn's default threshold of 7 is
  listed in the design with its reason.
- **No behaviour change.** Widget ids, CSS, keys, layout and the screens stay the same, and so does every rendered
  screenshot. The tests change only at call sites (`app.painter()` becomes `app.maps.painter()`), never in what
  they assert.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `dev-tooling`: the complexity requirement no longer exempts class coupling; a new requirement bounds it.

## Impact

- `src/fights/editor.py` and `src/fights/fight.py` shrink; new modules in `src/fights/ui/` (one per area or panel).
- Tests: call sites that reach into the apps' methods (about 700 calls across 91 methods), and a CBO bound test in
  `tests/test_layout.py`.
- Docs: `docs/dev/editor.md`, `docs/dev/fight-screen.md` and `docs/dev/testing.md` (where each part lives, and how
  tests reach it). The manual doesn't change.
- Open changes: `legend-entry-panel` edits the editor's map form. Its design and tasks get the new home of the map
  form's methods.
