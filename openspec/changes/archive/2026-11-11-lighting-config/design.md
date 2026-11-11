## Context

- **Settings:** a setting folder (`src/fights/engine/settings.py`) holds `setting.json` and folders of items. A
  setting's library is its own items over its parent's, merged by key along its chain.
- **The light's look:** `web/client/src/light.ts` (web-dynamic-lighting) hard-codes these constants:

  | Constant | Value |
  | --- | --- |
  | `AMBIENT_DARK` | 0.12 |
  | `GLOW` | 0.35 |
  | `TINT` | 0.5 |
  | `KEY` | 0.4 |
  | `MIN_EXPOSURE` | 0.05 |
  | `MAX_EXPOSURE` | 16 |
  | `ADAPT_S` | 0.8 |
  | `CLOSE_S` | 0.15 |
  | `FLAME` | r 2.5, color `#ff8a30` |

  A flame cell's peak is `min(1.2, 3/√n)`.
- **What the server sends:** `layers.light_field()` sends the map's `light`. `layers.fire_effects()` turns a motion's
  fiery areas (`marks.fire_areas()` → `FireArea`) into `{at, kind, origin, cells, aim}`.
- **What makes an action fiery:** `marks.fiery()` decides it from the action's steps, or from the held object's
  `inflicts`.

## Goals / Non-Goals

**Goals:**

- Every number of the light's look editable in one data file.
- Per action brightness, colour and reach of its flames.
- Today's look unchanged by default.

**Non-Goals:**

- Moving the rules' light model into data.
- A light on objects. A firebomb's light is the action's (`lob_firebomb`), not the bottle's.
- Lights carried by fighters: see `next_features/12_light_sources.md`.
- The editor's form for the new fields beyond what its generic action form shows.
- Per-map overrides.

## Decisions

### `lighting.json`

The file sits in a setting folder, beside `setting.json`. Every key is optional:

```json
{
  "_doc": "How the web client's light looks (web-dynamic-lighting). The rules' light model is in the engine.",
  "eye": {"key": 0.4, "min": 0.05, "max": 16, "open_s": 0.8, "close_s": 0.15},
  "ambient": 0.12,
  "glow": 0.35,
  "tint": 0.5,
  "effects": {"brightness": 1.0, "color": "#ff8a30", "radius": 2.5}
}
```

**Bounds:**

| Key | Range |
| --- | --- |
| `eye.key` | (0, 1) |
| `eye.min` | > 0, and ≤ `eye.max` |
| `eye.max` | ≤ 100 |
| `eye.open_s`, `eye.close_s` | (0, 10] |
| `ambient`, `glow`, `tint` | [0, 1] |
| `effects.brightness` | [0, 100] |
| `effects.radius` | (0, 20] |
| `effects.color` | `#rrggbb` |

Unknown keys are refused, except `_`-prefixed notes.

**Merging:** key by key, nested ones too, from the setting up its chain. The first setting that names a key wins,
and the code's defaults fill what none names. `base` ships the file with exactly today's values. A lint error stops a
setting from loading, as a bad `setting.json` does today.

Rejected: one global file at `data/lighting.json` (the user chose the setting), and putting the rules' model numbers
in it (they're rules, and they'd make the lit cells differ by setting with nothing on screen to say so).

### An action's `light`

`Action.light: {brightness?, color?, radius?}`, with the same bounds as `effects`. An explicit null is refused, as
for the other fields.

- **Where it applies:** only to a fiery area the action strikes. A `light` on an action that is never fiery has no
  effect and gets a lint warning, not an error.
- **How it combines:** a missing key falls back to the setting's `effects`.
- **Brightness:** a factor on the flame cells' peak, so `peak = min(1.2, 3/√n) × brightness`, and 1 is today's
  look. It also stretches the curve by `√brightness` (added during the work): the reach is
  `LIGHT_REACH × radius × √brightness` and the core `max(LIGHT_CORE × radius × √brightness, 0.5)`.

### What the server sends

- **The map's look:** `light_field()` adds `look`, the merged lighting minus `effects`, with every key filled.
- **Each fire effect** gains `light: {brightness, color, radius}`, the action's light over the setting's `effects`.
- **Finding the action:** `FireArea` gains the action's `light` (or None). `fire_areas()` finds the action as
  `fiery()` does, through the command's action, and reads its `light`.
- **Replays:** the replay viewer builds its effects the same way.

### The client

- `light.ts` reads `light.look` for the ambient, the glow, the tint and the eye, and each effect's `light` for its
  flames.
- The constants stay as fallbacks for a node without them, as an older server would send. The pure helpers
  (`exposureTarget`, `adapt`, `transientsOf`) take the look or the effect's light as an argument, so vitest covers
  them.
- The glow and the tint go in as uniforms instead of constants inlined in the shader.

## Risks / Trade-offs

- **The rules can't be tuned from the file:** someone tuning the look might expect the lit cells to follow. The
  file's `_doc` says where the rules' numbers live.
- **More fields on actions:** the manual's generated field reference and the schema test pick it up. The skill's
  mirror only changes if a base common action gets a `light`.

## What changed in practice

- **Which chain `lighting()` reads.** `settings.lighting()` merges the active chain's folders (`chain_folders()`),
  so a program that never activated a setting reads `paths.DATA`'s own file alone (the defaults on a settings tree).
  Every program activates one, so this only matters to tests, which point `chain_folders` at a folder of their own.
- **When a bad file stops the setting.** `activate()` reads the chain's lighting, so a malformed `lighting.json` is a
  SystemExit naming the file and the key at start-up, like a bad `setting.json`. The setting lint (`problems()`) lists
  it as an error instead, and adds one more: an `eye.max` below the `eye.min` it inherits (one file alone is checked
  by the schema; the merged pair only along the chain). A data root without `settings/` reads a `lighting.json` at
  its root, as its one setting's folder.
- **Caching.** The merged lighting is cached on the files' paths and modification times; `light_field()` puts the
  lighting's identity in its own cache key, so an unchanged file keeps the same `light` value (nothing resent).
- **The editor's form.** The action form has no row for `light` (a non-goal; it has no number kind for a fraction).
  `test_form_covers_every_field` leaves `light` out of the fields it requires, and the form keeps a written `light`
  as it is (set_path() touches only its own rows). The manual's actions page documents it by hand, and settings.md
  gets a generated `lighting-fields` table (schema descriptions and the built-in defaults).
- **The builder.** The brawl-character builder's `ACTION_KEYS` gains `light`, so a sheet action with one isn't an
  unknown field. No base common action gained a `light`, so the skill's references are unchanged.
- **Messages.** An explicit null reads "light must be an object" (the generic wording the other object fields use);
  an unknown key "unknown light keys [...]"; a bound "light.brightness must be a number from 0 to 10".
- **What `FireArea.light` holds.** The action's own `light` as written (None without one); the setting's `effects`
  fill the missing keys in `layers.effect_light()`, at send time, so the engine stays free of the look.
- **The Playwright scenarios.** "Brighter flames drawn" changes the brightness through the setting's `effects` (the
  same path an action's `light` takes once merged) and holds the eye still with `eye.min` = `eye.max` = 0.4, below
  the level where the darkness beside a burst saturates. "The eye's key drawn" uses a `light: 4` lamp, so the eye
  settles below `eye.max` with either key.
- **Scope added mid-change (the user's).** An effect's reach grows with its brightness, the effect caps rise
  (brightness 100, radius 20) and a map light's cap rises from 8 to 20 (`schema.LIGHT_MAX`).
  - *The reach.* The client gives each flame cell the radius `radius × √brightness`; the shader's falloff, its reach
    (`× LIGHT_REACH`) and its core (`max(× LIGHT_CORE, 0.5)`) then stretch by `√brightness` with no shader change,
    and the far-culling in frame() follows. Brightness 1 multiplies by 1: today's flame exactly.
  - *The cost of a big map light.* Measured: one `light: 20` on an open 150 x 150 map took 0.42 s in
    `light_levels()` (about 15,000 cells traced), cached per map; behind pillars 0.15 s. `FALLOFF_FLOOR`
    (`LIT_LEVEL / 50`) skips a cell whose falloff alone is under it, untraced: 0.29 s (11,800 cells). With three big
    lights it moved 4 of 5,715 lit cells below `LIT_LEVEL` (faint shares adding up), so the grid-movement "Darkness"
    requirement now says a faint share is left out. The shader still draws the whole curve: the picture and the
    rules differ there by under 0.002 a light.
  - *Specs.* data-validation "Map records" is modified (1 to 20, scenarios "A light too far" with 21 and "A big
    light"); grid-movement "Darkness" is modified (the floor, scenario "A faint share left out"). No tileset
    requirement names the bound. The editor's light fields read `S.LIGHT_MAX` (their tooltips say 1-20); the
    manual's maps page says 1 to 20 and the actions page the new effect bounds and the reach.
  - *"A blast lights far"* is a Playwright test on a 44-cell hall with the firebomb's burst (radius 4 from the
    setting's `effects`, brightness 9 against 1), the eye held at 1.
