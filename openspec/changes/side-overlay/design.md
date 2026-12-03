## Context

A living fighter's label is drawn by the server as cell text (`draw._fighter_content()`: bold, the side colour from
the tileset's `sides` palette or `draw.SIDE_COLORS`, reversed for the actor, underlined when the AI plays them); for
a layers client the map node also carries `living` (`[x, y, key, soil, material?]`), and the client draws icons
(`icons.ts`), the soil over labels and figures (`bloodied.ts`), the marks and films under the glyphs (`ground.ts`,
`wet.ts`, `acid.ts`), the light and shade, and two canvases over the map's: the effects (`fire.ts`'s FireLayer:
flames, spray, gore bursts) and the fog (`fog.ts`'s FogLayer). The fight already has view overlays cycled by `O`
(`draw.OVERLAYS`: threat, sight) and `board.aiming()` (an aimed area highlighted).

Decided with the user: the side is mostly diegetic; the overlay is the player's knowledge on demand. Their choices:
a toggle (not hold-to-show), auto-on during targeting **only for fighters the player plays (not AI-played)**, the
acting fighter's highlight and the previews always on top, the fight and the replay viewer.

## Goals / Non-Goals

**Goals:** with the overlay on, every living fighter's side reads at a glance on any ground, under any dirt, in any
shade, through fog and flames; off, the map is exactly what it is today, except the controls kept on top.

**Non-Goals:** other tactical info in the overlay (HP, the AI marker, conditions): later; hold-to-show (needs key
releases from the client); the terminal (frozen); a palette change (the default view may clash, by the principle);
the DM view of worlds (no fighters).

## Decisions

1. **The client draws it, from data the server sends.** The node gets `side_overlay: true` when it should show, and
   each `living` entry gains its side colour (`#rrggbb`) and its label text, so the client can draw the overlay
   without reading the cells (which carry dirt-free text anyway, but a figure's cells don't carry its letters). The
   overlay redraws only when `living`, the window or the flag change.
2. **Its own canvas, the topmost**, over the fog's (`pointer-events: none`): drawing on the map's canvas would put
   it under the effects and the fog. Labels: the two characters in the map's font, bold, in the side colour, a 1 px
   dark keyline (`#0a0a0a` at 0.85) and a soft glow of the same colour (blur about a third of a cell, alpha 0.5).
   Figures: the figure's own mask (as `bloodied.ts` gets it for stains), filled in the side colour at 0.35 with the
   keyline and the glow along its outline, so the shape reads and the side is clear. No soil, no shade, no fog.
3. **The key `S`** (free in the fight and the replay viewer), an action `side_overlay` beside `overlay_cycle`, the
   sub-title naming it as it names threat and sight. It is screen state: not saved in `fight.settings`.
4. **Auto-on.** The overlay shows when the key says so, or when the actor is not in the fight's `auto` set and a pick
   is under way: `board.aiming()`, the target list (`T`) open, or the highlighted action targets an opponent (its
   target cursor on the map). During an AI-played turn the key alone decides. A consequence worth knowing: on a
   player's turn with an attack highlighted it is on; that is the point.
5. **Controls on top.** The actor's reversed label and the move, path, target and aim previews are drawn on the
   overlay's canvas too (their cells as the node gives them), above fog and flames, whether the overlay is on or not.
   With the overlay off, only those are drawn there.
6. **The replay viewer** gets the key (`S`), no auto-on (nobody picks there).

## Risks / Trade-offs

- [Drawing the controls a second time on top could double them visibly] → the map's canvas still draws them below;
  the top copy is identical in place, so it only shows where something covered the lower one.
- [A glow on many labels in a big fight is busy] → it is on demand; the glow is soft and small.
