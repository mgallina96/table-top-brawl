Needs `map-view-client` merged. Read `design.md` first, then `docs/dev/web.md`'s "Focus, keys and typing" and "The map",
and `docs/dev/ui.md`'s "The fight screen". Tests that press `3` or `N`, or send a `setting`, point the data root at
`tmp_path`. "At once" is tested with a server that doesn't answer, never with a clock.
A scenario of the deltas not named below is unchanged and has its test already: keep it green.

## 1. The layout in the client

- [ ] 1.1 `web/client/src/layout.ts`: `fight_layout()` with its constants and rounding; applied to a container with `layout:
      "fight"`, by its panes' ids; every pane kept in the page and hidden, not removed
- [ ] 1.2 `screen.py` (one tree: the bar, the turn panel, the details, the map, the strip, the log, no sizes) and
      `web/replay.py`; `present/fight/layout.py` goes
- [ ] 1.3 `web/client/src/screen.ts`: the pane states and what `m`, `M`, `N` and Esc do to them, as `logic.py`'s
      `action_map()`, `action_expand()`, `show_log()` and `set_log_tall()` do today
- [ ] 1.4 The tree's `switches` and `acts` from the bindings (`present/fight/keys.py`); App.svelte answers the switches; the
      notices in the client's toast rack
- [ ] 1.5 Tests (vitest): the sizes of `TestLayout` ("The warehouse at 160×45", "The arena at 200×55", "90×30", "The map on a
      short terminal"), "The tall map", "Hidden and shown", "Esc hides nothing", "The log on the whole screen", "The big
      log over the big map", "Back to the fixed size", "A hidden pane"
- [ ] 1.6 Tests: "The map cell by cell", "The same fighters' bar as the fight screen" (`tests/test_web_replay.py`)

## 2. The focus

- [ ] 2.1 The client moves it on a panel key, Esc and a click, sends `focus` with its number before any later key, and
      ignores an older answer; the host takes `focus` and answers with the number
- [ ] 2.2 What follows from it on the server stays: the footer's map keys, the cursor's words, the router
- [ ] 2.3 Tests: "Every key has one side" (each binding of `FightPresenter` against `switches` and `view_keys`); "A panel key
      moves the focus", "Enter in a field goes to the presenter" (kept)
- [ ] 2.4 Tests (`web`, a slow server): "The focus doesn't wait", "A key after the focus"

## 3. Settings

- [ ] 3.1 The host's `setting` message (`map_3d`, `hide_log`, a boolean) through `SET.set_flag()`; both in the first view
- [ ] 3.2 Tests: "Remembered", "Another key" (`tests/test_web_shell.py`)

## 4. The 3D switch and the side overlay

- [ ] 4.1 `floor` and `solids` in the node in both views; `view3d` and `view_key` go; `3` flips the client's flag, then
      `setting`; `opens` the same whatever view shows, a small map growing only when it opens in 3D
- [ ] 4.2 `picking` in place of `side_overlay`; `S` in the client; "sides" in the map's border; `logic.py`'s `side_overlay`,
      `view3d` and their actions go
- [ ] 4.3 Tests: "On the wire", "Not for an old client", "Aiming", "Not for the AI" (harness); "Toggled", "In the replay",
      "The key wins after the pick", "Off" (vitest)
- [ ] 4.4 Tests (`web`): "Switching on and off", "Remembered" (the 3D view), "A switch with a server that doesn't answer",
      "Sides shown", "While picking a target"

## 5. The levels

- [ ] 5.1 The node's `levels`, each with the fields that depend on it; the draw key per level (with what shows through from
      the one below and above); the first view with one level, the others in the next patch
- [ ] 5.2 The `level` message goes; `view.ts`: the level shown, `<`, `>`, `[`, `]` and a `look` onto another level, the cursor to the nearest shaded cell;
      `MapState`'s level and `level_step()` go; the painter's level bar and the world placer set it with a `look`
- [ ] 5.3 A motion's frames for each level it touches
- [ ] 5.4 Tests (harness): "Only the level that changed", "A map with one level", a fall's frames on both levels
- [ ] 5.5 Tests (vitest): "Up a level", "One level", "Following the turn", "Looking left", "Looking right", "The end of the
      levels", "A single-level map"
- [ ] 5.6 Tests (`web`): "Up a level at once"

## 6. Together

- [ ] 6.1 The sides' colours given out in the fight's order when it opens, with a test (harness) that they don't depend on
      what is drawn first
- [ ] 6.2 Tests (`web`, a server that doesn't answer): "A pane hidden with a server that doesn't answer", "Nothing sent for a
      switch", "A pane keeps its place", "While the AI thinks", "During a turn"

## 7. Docs and finish

- [ ] 7.1 `docs/dev/web.md`: who owns which switch, the focus's number, `setting`, the levels. `docs/dev/ui.md`: the layout's
      new home. `docs/dev/presenters.md`: what the harness can no longer ask (a pane's size, what is hidden)
- [ ] 7.2 `CLAUDE.md`'s pointers where a named module is gone
- [ ] 7.3 Manual: `map.md` (`S`'s word in the border, switching while a turn plays), `fight-screen.md`; `generate.py`
- [ ] 7.4 Screenshots: `fight`, `big-map`, `levels`, `map-3d`
- [ ] 7.5 `npm test`, `npm run build`, `uv run ruff check .`, `uv run python tests/select.py --run`
