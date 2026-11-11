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
| `effects.brightness` | [0, 10] |
| `effects.radius` | (0, 10] |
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
  look.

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

(The implementer records here every decision taken during the work.)
