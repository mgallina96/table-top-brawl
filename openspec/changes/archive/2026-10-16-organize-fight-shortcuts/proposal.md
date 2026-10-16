## Why

The fight screen's footer lists 23 of the 25 bindings of `FightApp.BINDINGS` (`fight.py`, about line 885), and with
the map focused `MapView` adds four more (Go there, Stay, Recentre, Overview). At 200 columns it already runs off
the edge; at 120 most of it is cut, so the keys that matter every turn (`x` Act, `d` Dry run, `i` AI suggest) share
the line with rarely used ones (`n` Add object, `g` Sides, `+`/`-` AI speed) and several keys (`v`, `=`, the map's
pan, page and jump keys) are shown nowhere at all. The viewport change just added a dozen map keys, so now is the
time to sort them.

## What Changes

- **A short footer**: on the fight screen the footer shows only the keys used every turn: `x` Act, `d` Dry run,
  `i` AI suggest, `m` Map, `f` Fighters, `?` Keys, `ctrl+q` Quit. Every other binding stays bound and works exactly as
  before; only its footer entry goes (`show=False`). `ctrl+c` (copy the selection) moves to the keys screen.
- **`?` opens a keys screen** (a new `KeysScreen`, a `ModalScreen`): every key of the fight screen in groups:
  General (`?`, `ctrl+c`, `ctrl+q`, `ctrl+p`), Turn (`x`, `d`, `w`, `r`), Panes (`t`, `a`, `e`, `o`, `c`), AI (`i`,
  `A`, `p`, `.`, `+`/`=`, `-`), Map (`m`, `M`, `v`, then the focused map's keys from `MapView`: arrows/`hjkl`,
  `HJKL`/shift+arrows, PgUp/PgDn, Enter, Esc, `c`, `[` `]`, `z`), Fight (`f`, `g`, `n`, `s`). Opened from a modal
  screen (placement, roster, sides, add object), it first lists that screen's own keys. Esc, `?` or `q` close it.
- **Generated from the bindings**: the fight screen's bindings are declared in named groups (`KEY_GROUPS`) and
  `BINDINGS` is built from them; `MapView` and each modal screen name the group their bindings go in. The keys screen
  is built from those declarations, never from a hand-written list, and a test fails when a binding has no group or
  no description, or when the footer's set differs from the agreed core set.
- **Contextual footers stay small**: with the map focused the footer still adds the map's four shown keys (Enter,
  Esc, `c`, `z`); modal screens keep their hint lines at the top and get no footer of their own.

The editor (`editor.py`) has the same `Footer()` but only three bindings (`ctrl+s` Save, `ctrl+n` New action,
`ctrl+q` Quit), so its footer is not crowded: it is **out of scope**. A possible follow-up, if the editor grows keys,
is to reuse the keys screen there (the grouping helper is not tied to `FightApp`).

## Capabilities

### New Capabilities

None

### Modified Capabilities

- `fight-screen`: which keys the footer shows, a keys screen on `?` listing every key in groups, and every binding
  belonging to a group.

## Impact

- `fight.py`: `FightApp.BINDINGS` built from `KEY_GROUPS`, a `?` binding, `KeysScreen`, `HELP_GROUP` on the modal
  screens, descriptions for bindings that had none.
- `mapview.py`: `MapView.HELP_GROUP = "Map"` and descriptions for the step and pan bindings (still `show=False`); no
  dependency on `fight.py` is added.
- `tests/test_fight.py`: footer, keys screen and grouping tests (headless `App.run_test()` through `asyncio.run`).
- `CLAUDE.md`: the fight screen's keys section.
- No engine change, no new package, no change to any key's behaviour.
