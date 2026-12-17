## Why

The superhuman creatures (the Drifter, the Gentleman) and the big monsters routinely kill far past the death line. The
browser's gore stops growing well before that (a spray at an overkill of 0.64, lumps at 1.0, a blow's weight at one and
a half times max HP), so a devastating kill looks like an ordinary one. The narrator isn't told at all: its strongest
word is "a brutal hit", from 35% of max HP on.

## What Changes

- A second viewer flag beside `gore` in `data/settings.json`: `"gore_overkill": true` raises the caps on the overkill's
  effects (how many lumps and drops, how big and how far). **Whatever doesn't pass today's caps is drawn exactly the
  same, drop for drop, with the flag on or off.** The caps are higher, not gone, so no blow can flood the map or stall
  the browser. It does nothing when `gore` is off.
- The narrator is told, in plain words, how far past death each killing went and by what kind of harm, and adjusts the
  severity of the injuries. A requested finisher stays, and the overkill sets its intensity; only a death with no
  finisher, at an overkill of 1.0 or more, has the blow itself told as the finishing act. Autopsies are told too.
  This doesn't depend on either gore flag.

## Capabilities

### New Capabilities

- `overkill-narration`: what the narrator is told of a kill's overkill, and what it does with it.

### Modified Capabilities

- `gore-effects`: the `gore_overkill` flag and the raised caps.

## Impact

- `src/fights/engine/settings.py`, `src/fights/present/map/layers.py`, `kit.Map`, the web tree, the replay viewer.
- `web/client/src/gore.ts`, `ground.ts` and wherever the client reads the map's `gore`; the committed bundle rebuilt.
- `src/fights/engine/marks.py` (the overkill computed by one shared function; marks unchanged),
  `src/fights/engine/narrator.py`.
- `data/settings.json`; manual: `docs/manual/settings.md`, `docs/manual/map.md`, `docs/manual/playing.md`.
- No rule, die, mark, save or AI decision changes.
