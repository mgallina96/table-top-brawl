## Context

With `map-view-client` the client owns each map's window, zoom, following and cursor, the node holds the whole level
shown, and the host draws a map only when what it shows changed. What is left on the server is which level, which view,
which panes and which component has the focus. The fight screen gives its panes explicit sizes in cells from
`fight_layout()`, and builds a different tree for each arrangement, so a switch is a `replace` of `main`.

`map-view-client` as merged (its `design.md`, "What changed in practice") leaves these for this change:

- A look or a jump onto another level makes the browser ask the host for it (the `level` message), one round trip.
- `view_keys` and `free_keys` (the zoom's, which need no focus) are on the map's node, and on the pane that has the focus.
- `opens` says how a map opens; `"grow"` is sent only with the 3D view, so the first `3` on a fight opened flat may fit a
  small map.
- The rulers and the off-screen line are the page's text; the cursor and the callouts are looks put on cells as painted.
- The sides' colours are given out in the order things are first drawn, so the map is drawn before the fighters' bar.

The server uses the focus: it routes keys by it, shows the map's keys in the footer, and names the cursor's cell in the
map's border while the map has it.

## Goals / Non-Goals

**Goals:**

- A switch shows on the next display frame, and nothing is sent back for it but what follows from the focus.
- The same keys, sizes, titles and remembered settings as today.

**Non-Goals:**

- Dialogs, screens and menus: opening one is the program's flow, and stays with the server.
- The narration panel, which opens on what the server receives.
- The overlays of `O` and the rulers' key `R`: `O` needs the rules, and `R` stays a server flag the client draws.
- The editor's layout, focus and keys, but for its maps' levels.
- A list's highlight.

## Decisions

**1. One tree, laid out by the client.** The fight's view always holds the bar, the turn panel, the details, the map,
the big map's strip and the log, whatever is shown. Their container carries `layout: "fight"`; the client's `layout.ts`,
a port of `fight_layout()` with its constants, gives each its place and hides the rest (hidden, not removed, so a log
keeps its scroll and the map its view). *Alternative:* the server sends every arrangement's sizes: they depend on the
window and the switches together, and a resize would still wait.

**2. The pane states are one small machine, `screen.ts`.** `{map: hidden | shown | wide | big, log: shown | full |
hidden, sides, view3d}` with the transitions of `m`, `M`, `N` and Esc as they are today, pure and tested alone.
`map` starts hidden under 100 columns or 30 rows. The server's tree lists the keys (`switches`, made from the bindings,
so the keys screen, the manual and the client read one table) and the keys that act (`acts`), which bring the panes back
from the whole-screen log.

**3. The focus is optimistic, with a number.** A panel key, Esc or a click moves the focus in the page at once and sends
`{type: "focus", id, n}`; every answer carries the last `n` the host has taken, and the client ignores a `focus` made
before its own latest. The server may still move the focus itself (a dialog, a turn's start), which then holds. Keys are
sent in order after the focus message, so the host routes them as the user saw them. *Alternative:* the client alone
owns the focus: every presenter's router reads it, so the server needs it anyway.

**4. The map node carries what both views need.** `floor`, `solids` and `calls` go in the node whatever view shows. The bare
floor is a second drawing of the map, made once per change; `solids` changes rarely. `opens` no longer depends on the view shown: the client
grows a small map in 3D only when it opens there, so a later `3` keeps the window and the zoom. `3` then flips a client flag,
the transition plays as now, and `setting` tells the host to write `map_3d`. *Alternative:* fetching them on the first
`3`: one wait a fight, but two shapes of the node for good.

**5. Every level, each its own layer set.** The node's `levels` is a list in `level_order()`: its cells, floor, solids,
ground, living, light and the rest that depend on the level. The draw key is per level, so a move on the ground doesn't
draw the mezzanine again unless it shows through (`seen_below()`, `overhead()`). The first view carries the level
shown; the others follow in a patch right after it, and a level asked for before it is in shows when it comes. The
`level` message goes. A `look` names a cell, and so its level. A motion plays on the level it happens on, its frames made for each level it touches.

**6. The side overlay is two flags.** `picking` is the server's (an aim, the open target list, an action that takes an
opponent, on the user's turn); the key's flag is the client's; the overlay shows when either is on. `living` already
carries the colours and labels.

**7. Settings by message.** `{type: "setting", key, value}` is taken for `map_3d` and `hide_log` with a boolean, and
nothing else; the first view carries both. The other keys of `settings.json` can't be written this way.

**8. Notices a switch gives are the client's.** "The details aren't shown now", "This map has one level", "No level
above the mezzanine", "3D view" and "Log hidden: N shows it" are raised in the page, in the same rack as the server's.

**9. The sides' colours stay in their order.** One tree and several levels change what is drawn first; the colours are
asked for in the fight's own order of sides when it opens, before anything is drawn.

## What changed in practice

- **A map with one level keeps its node** (decision 5): no `Level` child, its cells and layers on the map's node as
  before, so the painter, the placer and the world's maps needed no new shape.
- **The host still holds the level shown**, told by the page: `level` and `look` ride on the `cursor` message, since the
  cursor's words, a click and the next `home` are about that level. The `level` message is gone, and `level_step()` with it.
- **`focus` says more than the focus** (decision 3): what has the whole screen and which panes are hidden. Only a map
  that shows is animated, and Tab skips a hidden pane. No map or pane comes back for it.
- **`setting` shares the focus's number**: an answer to a `setting` sent before a focus must not move it back either.
- **The page guesses the map's cursor when it focuses the map**, as the host will place it, so arrows typed at once
  move it; the guess goes when the host's answer comes.
- **The panes given back by the host** (a target picked, an undo) are a counter on the `Panes` node, `back`: raised, the
  page drops the big map and the whole-screen log. A map the page had hidden shows when the host focuses it.
- **A switch key that reaches the host** (before the page had the view) comes back as a `map_key`, like a view key.
- **Esc on the map stays the host's**: it also ends an aim and a destination. The replay always shows its map.
- **The panel of the narrator** (`V`) takes its columns by the node's `beside`: whether it opens is the host's.
- **The colours** (decision 9) go down the map's rows, then in the turn order: what the drawing did while the map
  showed. A fight opened with its map hidden gave them in the roster's order, and now gives them as any other.
- **Two notices went**: "Sides shown" and "Sides hidden" (the map's border says "sides"); the header no longer does.
- **`3` keeps the zoom** (decision 4): a small map in a fight opened flat no longer grows to fit at the first `3`.
- **A level's name in the pane's title** is written by the page over a mark the host leaves.
- **What it costs**: the warehouse's first view flat goes from 106 to 202 KB (what the 3D view's always was), and a
  change of the flat map draws its floor too.

## Risks / Trade-offs

- [Two sides route keys] → only the keys in `switches` and `view_keys` are the client's, both made from the bindings the
  server routes by; a test walks every fight binding and checks one side answers it.
- [A focus answer overtaken by another] → the number, tested with a slow server.
- [Levels cost drawing] → the key per level; a one-level map pays nothing.
- [More on the wire for a flat-only player] → the floor and the standing cells once a map, then changes.
- [Sizes in the fight tests] → the arithmetic's tests move with it; what remains on the harness asks what is in the
  view, not where.

## Migration Plan

After `map-view-client`. One branch, in the tasks' order; each group leaves the program working. `settings.json` keeps
its keys. Going back is reverting the merge.

## Open Questions

None.
