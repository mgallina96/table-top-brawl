## 1. The data

- [x] 1.1 `schema.py`:
  - a `Lighting` model (`eye`, `ambient`, `glow`, `tint`, `effects`, `_` notes);
  - an `EffectLight` model (`brightness`, `color`, `radius`);
  - `Action.light: EffectLight | None` (an explicit null refused, as for the other fields).
  - The bounds are in design.md.
- [x] 1.2 `settings.py`: read a setting folder's optional `lighting.json`; `lighting_of(setting)` merges it key by key
  along the chain over the built-in defaults; the setting lint reports a bad file, naming it and the key.
- [x] 1.3 `data/settings/base/lighting.json` with today's values and a `_doc` saying where the rules' numbers live.
- [x] 1.4 The action lint: a `light` on an action whose steps give no `burning` gets a warning.
- [x] 1.5 Tests:
  - "Inherited from base", "One key overridden", "No file anywhere", "A bad value";
  - "A brighter breath", "Out of range", "Null light";
  - "The shipped file", "An unknown key".

## 2. What the server sends

- [x] 2.1 `marks.FireArea` gains the action's `light` (None without one). `fire_areas()` finds the action as `fiery()`
  does.
- [x] 2.2 `layers.light_field()` adds `look`. `layers.fire_effects()` adds each effect's `light`, the action's over
  the setting's `effects`. The replay viewer gets the same.
- [x] 2.3 Tests: "The look sent", "A brighter breath sent", "A plain firebomb sent".

## 3. The client

- [x] 3.1 `light.ts`:
  - the ambient, the glow, the tint and the eye come from `light.look`; the glow and the tint become uniforms;
  - each effect's flames come from its `light`;
  - the constants stay as the fallbacks;
  - `exposureTarget`, `adapt` and `transientsOf` take the values as arguments.
- [x] 3.2 vitest: the eye's target and pace with a given look; `transientsOf` with a brightness, a colour and a
  radius; the fallbacks with none.
- [x] 3.3 Playwright (`tests/test_web_light.py`): "Brighter flames drawn" and "The eye's key drawn".
- [x] 3.4 Rebuild the bundle (`npm run build` in `web/client`) and commit `src/fights/web/static/`.

## 4. Docs and checks

- [x] 4.1 The manual:
  - the settings page: `lighting.json`, its keys, what each does, and that the rules' darkness isn't in it;
  - the actions page: `light`;
  - rerun `uv run python docs/manual/generate.py`.
- [x] 4.2 `docs/dev/web.md`: the look comes from the setting through `light.look` and from the action through each
  effect's `light`; the client's constants are only fallbacks.
- [x] 4.3 `uv run ruff format . && uv run ruff check --fix .`, then `uv run python tests/select.py --run` within the
  budget.

## 5. Big lights (added mid-change)

- [x] 5.1 `light.ts`: a transient's radius is `radius × √brightness` (reach and core follow); vitest for the scaling.
- [x] 5.2 `schema.py`: `BRIGHTNESS_MAX` 100, `EFFECT_RADIUS_MAX` 20, `LIGHT_MAX` 20; tests for 20 accepted, 21 refused.
- [x] 5.3 `light.light_levels()`: measure an N=20 light; skip shares under `FALLOFF_FLOOR` (`LIT_LEVEL / 50`); test
  "A faint share left out".
- [x] 5.4 Playwright: "A blast lights far".
- [x] 5.5 The specs (data-validation "Map records", grid-movement "Darkness", web-mapview), the manual's maps and actions
  pages, docs/dev.
