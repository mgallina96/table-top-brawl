## Why

The fight screen has over sixty keys and no rule that says where one is. Lowercase letters stop meaning the same thing
once the map has the focus (`h`, `l` and `c` move it). Shift focuses panels (`F`, `D`, `N`), turns views (`O`, `S`, `R`)
and edits the fight (`E`). The log is on `N`. And `m`, `N` and `V` do something else when pressed twice, so a player who
forgot where the focus is maximises or hides a panel they only wanted to go to.

## What Changes

- **Three layers.** Lowercase letters act or go to a panel, from any panel. Shift is for edits, dialogs and rarer
  features. Ctrl is for the view.
- **A panel's key only goes there** (**BREAKING**: `m`, `N`, `V` no longer cycle): `a` actions, `m` map, `l` log, `f`
  fighters, `d` details, `s` story. It shows the panel if it is hidden, and pressed again it does nothing.
- **Three keys for the focused panel:** `z` maximises it and back, `q` hides it, `v` switches its view (blocked actions,
  the fighters' order, hidden passages, 3D or tactical). Any panel can be maximised, and any but the actions hidden.
- **The view from any panel:** ctrl+arrows pan, ctrl+plus and ctrl+minus zoom, ctrl+0 fits, ctrl+`,` and ctrl+`.` change
  level, ctrl+home recentres, ctrl+i shows names and sides.
- **`ctrl+k` opens a small list of the rarer settings,** each on one more key: overlays, rulers, the log strip, motion,
  the speeds, positions in the summary.
- **`?` finds and runs.** The keys screen filters as you type, and Enter runs the highlighted command.
- **Moved letters** (**BREAKING**), among them: dry run `X`, where it hits `h`, narrate `N`, add object `O`, add or remove
  fighters `F`, sides `S`, scene tags `G`, copy the summary `Y`. The old letters aren't kept as second keys.
- **Peace and the world follow:** trade is `B` in both, pick a fight `P`, the next party fighter `n`, "AI or you" `A` as in a
  fight, the DM's overlay under `ctrl+k`.
- **The map's middle size goes** (over the panels, second `m`): it is normal or maximised.
- `h j k l` no longer move the cursor on a fight's map. The editor's keys don't change; the replay viewer's change only
  in `ctrl+i` for the sides.

## Capabilities

### New Capabilities

- `keyboard`: the layers, the panel keys, the focused panel's keys, the view keys, the `ctrl+k` list, the keys screen,
  and the table of the keys of the fight, peace and world screens.

### Modified Capabilities

- `fight-screen`: the map pane, moving around it, the expanded map, the log strip, the footer, small windows and what
  never waits; "The log can be hidden", "Every panel of the fight screen has a focus key" and "The keys screen" move to
  `keyboard`.
- `web-mapview`: a fight's map has fewer keys of its own.
- `web-map-3d`: the view switch is the focused map's `v`.
- `web-client`: any panel maximised or hidden, in the browser.
- `llm-narration`: one key, `N`, that opens the chooser ready to go; the story panel's keys.
- `side-overlay`: `ctrl+i`.
- `peace-mode`: `P` and `B`.

## Impact

- Presenters: `present/fight/keys.py`, `present/keys.py`, `present/presenter.py` (the keys screen, the `ctrl+k` list),
  `present/map/state.py`, `present/fight/` (screen, roster, log, narrate, turn), `present/world/` (peace, screen, dm).
- Client: `screen.ts`, `layout.ts`, `input.ts`, `view.ts`, `App.svelte`, `kit/Map.svelte`; the bundle.
- Host: one new message, the key that the keys screen asks the page to press.
- Tests: many press keys by letter; they change with the table.
- Docs: every manual page that names a key, the generated key reference, the screenshots that show a panel's title.
- No rule, no saved fight and no setting changes.
- Goes after `map-3d-levels`, which changes the same client files and is tested with `<` and `>`.
