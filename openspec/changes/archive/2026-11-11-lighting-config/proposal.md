## Why

The web light's look is tuned with constants in `web/client/src/light.ts`:

- the eye: its target brightness, its limits and how fast it opens and closes;
- the ambient darkness of a dark map;
- the glow and the tint;
- the brightness, colour and reach of an action's flames.

Changing any of them means editing the client and rebuilding the bundle. Every fiery action also lights the map
alike, so fire breath can't be made brighter than a firebomb. The user wants all of this tunable from data, without
touching code.

## What Changes

- **A lighting file per setting:** an optional `lighting.json` in a setting folder holds the look's numbers:
  - `eye`: `key`, `min`, `max`, `open_s`, `close_s`;
  - `ambient`: a dark map's darkness;
  - `glow` and `tint`;
  - `effects`: the default `brightness`, `color` and `radius` of an action's flames.
- **Inheritance:** each key falls back along the setting's chain, as the other settings data does. `base` ships the
  file with today's values, so nothing looks different until someone edits it. A setting can override one key.
- **An action's own light:** an action may carry `light: {brightness, color, radius}` (each optional). It sets how
  its fiery areas light the map, over the file's `effects` defaults.
- **The server sends it:** the map's `light` field carries the setting's look, and each fire effect carries its
  action's light. The client reads both in the place of its constants.
- **Big lights (added during the work, by the user):**
  - an effect's reach grows with its brightness: `LIGHT_REACH × radius × √brightness` (the core likewise), as an
    inverse-square light that much brighter would carry; brightness 1 is today's look;
  - `brightness` goes up to 100 and `radius` up to 20 (an action's `light` and the file's `effects`);
  - a map's (legend or tile) `light` goes up to 20 (`schema.LIGHT_MAX`, was 8): a reach of 70 cells for the rules
    too, so `light.light_levels()` leaves out shares too faint to matter (under `LIT_LEVEL / 50`) to bound its cost.
- **The rules aren't touched:** the light model's numbers (reach, core, cover, lit level) stay in
  `fights.engine.light`, since they decide who is lit for the rules.

## Capabilities

### New Capabilities

(none)

### Modified Capabilities

- `settings`: a setting's `lighting.json` (new requirement).
- `data-validation`: an action's `light` and the lighting file's validation (new requirements).
- `web-mapview`: the light's look and the effect lights come from the setting and the action (new requirement).
- `data-validation`: "Map records" (a map light's bound, 1 to 20).
- `grid-movement`: "Darkness" (a faint share left out of a cell's level).

## Impact

- **Engine:** `src/fights/engine/schema.py` (`Action.light`, a `Lighting` model, `LIGHT_MAX` 20), `settings.py`
  (reading and merging `lighting.json`), `marks.py` (`FireArea` with its action's light), `light.py`
  (`FALLOFF_FLOOR`).
- **Presenters:** `src/fights/present/map/layers.py` (`light_field()`'s `look`, `fire_effects()`' `light`).
- **Client:** `web/client/src/light.ts` (the look from the data, the constants as fallbacks) and the bundle.
- **Data:** `data/settings/base/lighting.json`.
- **Docs:** the manual's settings and actions pages (and generate.py's field reference), `docs/dev/web.md`.
- **Mirror:** the base common actions are mirrored into the skill only if one gains a `light`. No action is required
  to change.
