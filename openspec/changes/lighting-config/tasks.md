## 1. The data

- [ ] 1.1 `schema.py`:
  - a `Lighting` model (`eye`, `ambient`, `glow`, `tint`, `effects`, `_` notes);
  - an `EffectLight` model (`brightness`, `color`, `radius`);
  - `Action.light: EffectLight | None` (an explicit null refused, as for the other fields).
  - The bounds are in design.md.
- [ ] 1.2 `settings.py`: read a setting folder's optional `lighting.json`; `lighting_of(setting)` merges it key by key
  along the chain over the built-in defaults; the setting lint reports a bad file, naming it and the key.
- [ ] 1.3 `data/settings/base/lighting.json` with today's values and a `_doc` saying where the rules' numbers live.
- [ ] 1.4 The action lint: a `light` on an action whose steps give no `burning` gets a warning.
- [ ] 1.5 Tests:
  - "Inherited from base", "One key overridden", "No file anywhere", "A bad value";
  - "A brighter breath", "Out of range", "Null light";
  - "The shipped file", "An unknown key".

## 2. What the server sends

- [ ] 2.1 `marks.FireArea` gains the action's `light` (None without one). `fire_areas()` finds the action as `fiery()`
  does.
- [ ] 2.2 `layers.light_field()` adds `look`. `layers.fire_effects()` adds each effect's `light`, the action's over
  the setting's `effects`. The replay viewer gets the same.
- [ ] 2.3 Tests: "The look sent", "A brighter breath sent", "A plain firebomb sent".

## 3. The client

- [ ] 3.1 `light.ts`:
  - the ambient, the glow, the tint and the eye come from `light.look`; the glow and the tint become uniforms;
  - each effect's flames come from its `light`;
  - the constants stay as the fallbacks;
  - `exposureTarget`, `adapt` and `transientsOf` take the values as arguments.
- [ ] 3.2 vitest: the eye's target and pace with a given look; `transientsOf` with a brightness, a colour and a
  radius; the fallbacks with none.
- [ ] 3.3 Playwright (`tests/test_web_light.py`): "Brighter flames drawn" and "The eye's key drawn".
- [ ] 3.4 Rebuild the bundle (`npm run build` in `web/client`) and commit `src/fights/web/static/`.

## 4. Docs and checks

- [ ] 4.1 The manual:
  - the settings page: `lighting.json`, its keys, what each does, and that the rules' darkness isn't in it;
  - the actions page: `light`;
  - rerun `uv run python docs/manual/generate.py`.
- [ ] 4.2 `docs/dev/web.md`: the look comes from the setting through `light.look` and from the action through each
  effect's `light`; the client's constants are only fallbacks.
- [ ] 4.3 `uv run ruff format . && uv run ruff check --fix .`, then `uv run python tests/select.py --run` within the
  budget.
