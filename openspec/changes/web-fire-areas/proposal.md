## Why

The dragons' breath (`dragonfire`, a cone of size 5; the Drake's `fire_breath`, a cone of size 3) and a lobbed
firebomb (a burst) are fire area attacks with nothing to show for them on the map but their aftermath. In the
browser, the scorch they leave is also drawn the wrong shape: a round burst centred on the area's origin. For a cone,
the origin is the dragon itself, so the floor behind and beside the dragon is charred too. The user wants fiery areas
to show flames that start at the origin and spread over the area, in the direction the attack goes.

## What Changes

- **Flames in the browser:** a turn with a fiery area attack (one whose action sets targets `burning`, as
  `marks.fiery()` already decides) plays a fire animation in the browser, for a client that draws ground layers:
  - flames start at the area's origin and spread over the area's cells, in the attack's direction: from the
    dragon's mouth out along its cone, from where a line starts along the line, and outward from the landing cell
    for a burst;
  - they flare and die down;
  - the scorch marks then arrive as they do today.
- **When it plays:** the animation goes with the turn's motion, after the actor's move before the action and before
  the motion ends. Walls already stop an area (line of effect), so the flames cover exactly the cells the area
  caught.
- **Scorch shape:** in the browser, the scorch of an area covers that area's own cells, darker toward the origin,
  with the soft charred look it has now. It's no longer a circle round the origin.
- **The terminal:** the TUI, and a browser without ground layers, are unchanged. Cover rules are unchanged too: the
  user is fine with walls stopping areas while cover adds to the defence.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `web-mapview`:
  - a new requirement for the fire animation of fiery areas;
  - the `scorch` shape in "Marks drawn as shapes in the browser" follows the area's cells.

## Impact

- **Server:**
  - the fight board and the host's motion (`motion_frames()`, `src/fights/web/host.py`'s `play`) gain the turn's
    fiery areas: origin, cells and direction, in the map node's cell grid, with their time in the motion;
  - `src/fights/present/map/draw.py` `build_animation()` keeps a hold frame long enough for the flames;
  - `marks.fiery()` decides which areas are fiery.
- **Protocol:** `PlayMessage` gains `effects`.
- **Client:**
  - `web/client/src/player.ts` starts each effect at its time;
  - a new `web/client/src/fire.ts` draws the flames on an effects canvas over the map (the fog canvas's sibling);
  - `web/client/src/ground.ts` gets the scorch's new shape;
  - the committed bundle is rebuilt.
- **Tests:** `tests/test_web_mapview.py` and `tests/test_web_fight.py`, and `web/client/test/`.
- **Docs:** `docs/dev/web.md`.
