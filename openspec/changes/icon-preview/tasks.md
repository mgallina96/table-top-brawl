## 1. The program

- [ ] 1.1 `src/fights/web/iconlab.py`: `IconLabProgram` and `IconLab` (controls column, map pane, zoom strip,
      problems pane); the in-memory fight state built as a custom fight's setup, the fighter placed at the free fit
      nearest the map's middle; rebuilt on every control change
- [ ] 1.2 Controls: map, fighter or creature, icon path, size override (1 to 4), side colour (palette choice and
      `#rrggbb` field), active, AI, bleeding, lying / dead (exclusive), Hit and Crit buttons, Guides
- [ ] 1.3 The watch timer (0.25 s, `(mtime_ns, size)`), the reparse (`icons.load()` for a setting's icon,
      `icons.parse_icon()` for a path), the last good shapes kept, the problems pane and the "stale" subtitle,
      `balance.icon_errors()` of the sheet listed
- [ ] 1.4 `src/fights/web/server.py`: `--icons` exclusive with `--replay`; `--map`, `--fighter`, `--creature`,
      `--icon`; the shared `--setting`, `--port`, `--lan`, `--no-browser`; bad names exit as `fight` does
- [ ] 1.5 The Hit and Crit motions from the fight's own flash frames for a damage event, sent as `play`

## 2. Map node and client

- [ ] 2.1 `src/fights/present/kit.py`: `Map.guides` and `Map.fixed_zoom` (sent only when true, `tree.Serializer`)
- [ ] 2.2 `web/client/src/grid.ts` (and `icons.ts` for the baseline's place: `shiftOf()`): the guides overlay; the
      wheel's zoom ignored on a fixed map; rebuild the bundle (`npm run build`), commit `src/fights/web/static/`

## 3. Tests (one per scenario)

- [ ] 3.1 `tests/test_web_iconlab.py` (the web host's harness, no browser): "A dragon on the arena", "Changing the
      fighter", "Exclusive modes", "Doesn't fit", "A saved change shows", "A new baseline", "Saved by rename", "A
      broken save", "Fixed again", "A file outside the setting", "Bigger than shipped", "A typed colour", "A bad
      colour", "Inverted", "AI and bleeding", "Lying and dead", "A crit flash", "Five zooms", "Guides on"; the
      timer driven by hand, icon files in `tmp_path`, fixtures from `tests/fixtures/data/` (a fixture creature with
      an icon there if none exists)
- [ ] 3.2 `tests/test_web_mapview.py`: "Not sent when off"; `web/client/test/` (vitest): "The grid and a baseline",
      "The wheel on a fixed map"
- [ ] 3.3 `tests/select.py` RULES: `src/fights/web/iconlab.py` selects `tests/test_web_iconlab.py`

## 4. Docs

- [ ] 4.1 `docs/manual/command-line.md`: `fights-web --icons` and its flags; `docs/manual/settings.md` "Icons":
      previewing an icon while editing it (live reload, problems, guides, zoom strip)
- [ ] 4.2 `docs/dev/web.md`: the preview program (why a real state, the watch timer and saves by rename, the
      fixed zoom and guides fields); CLAUDE.md's command list gets the `fights-web --icons` line
- [ ] 4.3 ruff format and check, the touched areas' tests (`tests/select.py --run -n 8`), the client tests
