## Why

A fighter's label is two letters in their side's colour, and in the browser everything that tells the fight's story
can now cover it: dirt by damage type (soiled-fighters) paints over the glyphs, shade darkens them, the acid film,
blood and grass under them share their hues (a green side on acid, an orange one near fire). The user's principle:
diegetic effects may make things hard to read (a fighter covered in blood on a red floor would be hard to see in real
life too); non-diegetic ones must not. Talking it through, the side itself turned out mostly diegetic: in a messy
brawl you can lose track of who is with whom. What is not diegetic is the player's right to know, on demand. So the
default view stays the story, and a **side overlay** the player can turn on shows every fighter's side clearly, above
everything.

## What Changes

- **A side overlay** on the browser's map: every living fighter's label (or icon figure) drawn again on its own layer
  above every other (fog, flames, spray, gore bursts, light and shade), in its side's colour, clean (no dirt, no
  shade), with a glow and a dark keyline so it reads on any ground. Bodies lying on the floor get none.
- **A key**: `S` turns it on and off in the fight and in the replay viewer (the sub-title says when it is on, as the
  threat and sight overlays do).
- **On by itself while a player picks a target**: while the fighter whose turn it is is played by the player (not by
  the AI) and their highlighted action takes a target or an aim (an opponent action, an aimed area, the target list
  open), the overlay shows whatever the key says; once the pick is over it goes back to the key's state. Never for an
  AI-played turn.
- **Always on top, overlay or not**: the acting fighter's highlight and the move, target and aim previews stay drawn
  above the diegetic layers: they are controls, not the world.
- The default view changes nothing else: labels keep their side colour as their look, and dirt, shade and ground may
  hide it.

## Capabilities

### New Capabilities
- `side-overlay`: the side overlay, its key, its auto-on while the player picks, and the controls kept on top.

### Modified Capabilities
(none)

## Impact

- Present: `present/fight/keys.py` (`S`), `present/fight/logic.py` / `board.py` (the overlay's state, the auto-on
  from `aiming()` and the picks), `web/replay.py` (the key), `present/map/layers.py` (the node's field and the living
  entries' side colour), `present/kit.py`, `web/tree.py`.
- Client: `web/client/src/` (a new overlay canvas over the fog's, in `kit/Map.svelte`; the label and figure drawing
  reused for it), the bundle.
- Docs: the manual's fight keys (generated) and the page on the fight map; `docs/dev/web.md` (the canvas order).
