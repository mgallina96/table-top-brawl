## Why

In the 3D view every fighter without an icon is the same person shape in their side's colour, so who is who rests on
the label. A picture of the character, reduced to a small mosaic, makes each fighter recognisable. The look was tuned
with the user on Hatsumi Masane's renders and approved on 2026-12-25 (`prototype/look.png`, the "soft" figure).

## What Changes

- **A portrait file:** a setting gets a `portraits/` folder; a portrait is a small JSON file of palette-indexed pixels
  (96 rows, at most 16 colours), found along the setting's chain as an icon is.
- **A sheet field:** `portrait` names one. The lint reports a name with no valid file.
- **An importer:** `uv run fights-portrait NAME PICTURE` makes the portrait from a full-body render on a plain
  backdrop and names it in the sheet; `--preview` only writes a picture to look at.
- **The 3D card:** a fighter with a portrait is drawn as it, in its own colours, rather than as the person shape or
  their icon. It has no chest label. The soil, the side ring, the tag, lying and the
  fall stay as they are.
- **Content:** Hatsumi Masane's portrait.

Not in this change: the ragdoll and the T-pose parts it needs (`map-3d-ragdoll`, next), an editor screen for importing,
the flat map (a fighter there keeps their label or icon), background removal or pose detection by a model.

## Capabilities

### New Capabilities
- `fighter-portraits`: the portrait file, the sheet's field, and the importer that makes one from a render

### Modified Capabilities
- `web-map-3d`: a fighter with a portrait is drawn as it on their card

## Impact

- New: `src/fights/engine/portraits.py`, `src/fights/portraiter.py` (the `fights-portrait` entry point), the
  `portraits/` folder of a setting, `paths.PORTRAITS`.
- Changed: `schema.py`, `settings.py`, `balance.py`, the editor's sheet fields, `present/map/layers.py`,
  `present/kit.py`, `web/tree.py`, `map3d/cards.ts` and `scene.ts`, the client bundle, the JSON Schemas.
- Dependencies: Pillow, NumPy and SciPy for the importer only, as the optional extra `portraits` and in the dev group.
