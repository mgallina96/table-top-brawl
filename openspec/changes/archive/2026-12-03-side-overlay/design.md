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

## What changed in practice

- **The wire.** A `living` entry is now `[col, row, key, soil, material, colour, label]`: the material ("" for plain
  blood) is always there, so the colour and the label have fixed places. The colour is the side's, unfaded
  (`layers.side_hex()`); the label is map_text()'s, a sleeper's "z" included (`layers.overlay_label()`). The node's
  `side_overlay` rides the ground layers, so an old client gets neither.
- **The controls as a cell flag.** The controls' cells are flagged CONTROL (2048, `CONTROL_META`) by
  `map_text(floor_flag=True)`: the actor's cells (label or footprint, where the frame shows them), the cursor's, the
  destination's and the away cell's landings, and the aim's cells (`Board.aim_controls()`: the area preview but the
  other fighters' cells). A flag follows a motion's frames with no bookkeeping, and the replay viewer and the icon
  preview get the actor's for free.
- **The controls are copied, not redrawn.** The client copies each CONTROL cell's pixels from the map's canvas onto the
  overlay (a bare floor one at 0.55) and lays the paths' image whole, rather than drawing the cells from the node: the
  copy is exactly the map's drawing (a figure's mosaic, a tilted label, a path's slice), so it is identical in place.
  A consequence: the actor's soil shows on their reversed label on top too (the fog, flames and shade don't).
- **No overlay label on a control fighter.** A CONTROL cell holding a fighter (the actor, the cursor on someone)
  keeps the map's drawing: a glowing side-coloured label on the actor's reversed (side-coloured) background didn't read.
- **A figure's shape is its silhouette.** The overlay draws the icon's body shapes as a smooth silhouette instead of
  the mosaic's mask (design 2): grown for the edge and the keyline, the braille dots each got a ring and the figure
  looked noisy. The figure is clipped to its footprint (nothing in the cells round it); a label's glow is not clipped.
- **The redraw.** The overlay is drawn whole after every paint of the map's canvas (MapCanvas.onDrawn, coalesced), not
  only when `living`, the window or the flag change: the control copies must follow every frame. Labels follow a
  motion by their characters (the SOLID label cell holding them), figures by their `figures` entry.
- **The pick (design 4).** "The highlighted action takes an opponent" is `target` "opponent" (the default); the
  target list sets `target_list_open` while it is up. The sub-title says "sides" (the fight) and "· sides" (the
  replay viewer) while the key has it on.
- **Tuning (task 2.3, Chromium, the grocery store: three women against a ghoul pack and a cyclops, blood and acid
  round everyone, soiled fighters, fog 0.55 on the dark tileset and 0.8 on the light one).** Kept: the glow at 0.5,
  blurred a third of a cell; the keyline 1 px of #0a0a0a at 0.85; a figure's fill at 0.35 with a 1.5 px coloured
  edge. Changed: the edge and the keyline are grown by whole device pixels (a 1.5 + 1 px dilation left the keyline at
  half alpha). Off, the soiled labels in fog were unreadable; on, every side read at a glance on both tilesets, with
  the glow quiet enough that a full map doesn't look busy. A yellow side's figure on the light tileset reads weakest
  (its faint fill muddies on pale fog) but its edge and keyline still carry it.
