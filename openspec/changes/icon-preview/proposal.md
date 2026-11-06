## Why

An icon is a plain SVG silhouette with classes (`body`, `shade`, `line`, `cut`, `dots`) and a `data-baseline`; the
block-and-braille mosaic players see exists only in the browser (`web/client/src/icons.ts`). Opening the SVG in an
editor shows a black shape, and checking the real look means starting a custom fight, finding the fighter on the map
and reloading after every save. Making or tuning an icon needs a page that draws it as the game does and redraws it
the moment the file is saved.

## What Changes

- A new program mode, `uv run fights-web --icons`, serving an **icon preview** presenter program to the browser
  (the same web host, protocol and client as the replay viewer and `fight --web`; no new client app).
- The page: a control pane (map, fighter or creature, an optional SVG file path, the footprint size, the side colour,
  the fight states, the guides) and the preview: the chosen map with the fighter placed in its middle, drawn by the
  real map path (`map_text(floor_flag=True)` plus `ground_layers()`), so the preview is exactly the fight's look.
- **Live reload**: the preview watches the icon file (the sheet's icon from the setting, or the path given) and, on a
  change, sends the new shapes and baseline; the browser redraws without a page reload.
- **Side colour and the inverted look**: the side colour from the tileset's palette or any `#rrggbb`; a toggle for
  the reversed (active fighter) look.
- **Fight states**: AI underline, bleeding background, lying (turned 90°), dead (the fallen layer), and buttons that
  play a hit and a crit flash.
- **Any size, any file**: a footprint size override (1 to 4 cells) and an SVG path outside any setting (a new icon
  before a sheet names it), from the page or `--icon PATH`.
- **Zoom strip**: the same figure at several fixed zooms side by side (seams and rounding show at once).
- **Live problems and guides**: the icon loader's error (`IconError`) shown in the page as soon as a save breaks the
  file, the last good shapes still drawn and marked stale; an optional overlay of the cell grid and the icon's
  baseline.
- Command line: `fights-web --icons [--map NAME] [--fighter NAME | --creature ID] [--icon PATH] [--setting NAME]`
  with the usual `--port`, `--lan`, `--no-browser`; `--replay` and `--icons` are exclusive.

## Capabilities

### New Capabilities
- `icon-preview`: the `fights-web --icons` program: its controls, the live reload, the states, sizes, the zoom
  strip, the problems pane.

### Modified Capabilities
- `web-mapview`: a `kit.Map` gains `guides` (the cell grid and each figure's baseline drawn over the map) and a map
  whose `zoom` is fixed by the presenter (the wheel doesn't change it), for the zoom strip.

## Impact

- New `src/fights/web/iconlab.py` (the program and presenter), `src/fights/web/server.py` (the `--icons` mode),
  `src/fights/present/kit.py` (`Map.guides`, `Map.fixed_zoom`), `web/client/src/grid.ts` / `icons.ts` (the guides
  overlay, the fixed zoom), the rebuilt bundle in `src/fights/web/static/`.
- Reuses `fights.engine.icons` (its `(file, mtime)` cache already reloads a changed file), `map_text()`,
  `ground_layers()`, `figures_of()`, the flash look the fight screen uses.
- Docs: `docs/manual/command-line.md` (the flags), `docs/manual/settings.md` "Icons" (how to preview an icon while
  editing it), `docs/dev/web.md` (the preview's shape and pitfalls).
- No engine rule, AI or data change.
