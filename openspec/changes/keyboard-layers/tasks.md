Start when `map-3d-levels` is merged. Read `design.md` and `specs/keyboard/spec.md` first (its table is the reference), then
`src/fights/present/fight/keys.py`, `present/keys.py`, `present/map/state.py`, `web/client/src/screen.ts`, `layout.ts` and `input.ts`,
and `docs/dev/web.md` "Who answers a key of the fight screen".

## 1. Do the ctrl keys arrive

- [ ] 1.1 `input.ts`: names for ctrl+`,` and ctrl+`.` (`ctrl+comma`, `ctrl+full_stop`), ctrl+0 from the digit row and the
      numpad; the new ctrl keys in `GUARDED` and in the audit of `tests/test_web_shell.py`; tests in `input.test.ts`
- [ ] 1.2 A `web` test, "Every ctrl key arrives": each pressed in Chromium reaches the page. One that doesn't goes under
      ctrl+k: change the spec's table and say so in `design.md`

## 2. The table

- [ ] 2.1 `present/fight/keys.py`: `KEY_GROUPS` and `FIGHT_PANELS` as in the spec (General, Turn, Panels, AI, Map, Fight,
      More), the story among the panels, the log's row `log` alone
- [ ] 2.2 `present/map/state.py`: the fight's own map keys (arrows, PgUp, PgDn, Enter, Esc, `[`, `]`) for the fight
      and peace; `MAP_BINDINGS` untouched for the placement screen, the editor and the replay viewer; the ctrl keys as `map.<action>` in
      `free_keys`
- [ ] 2.3 The actions: `v` by the focused panel, `z` and `q` for the story, `N` opening the chooser with its Narrate button
      focused, the quick `narrate` binding gone; "+ N blocked (v)" and the other words on screen that name a key
- [ ] 2.4 Peace (`P`, `B`, `y`, `n`, `L`; the doubled rows for `F` and `T` gone) and the world screen (`B`, `A`, no `R`)
- [ ] 2.5 `web/replay.py`: ctrl+i for the sides
- [ ] 2.6 Tests on the harness: "The same on the map", "A letter bound by the map" (`tests/panel_check.py`), "Old letters", "A dry run",
      "By the focus", and every scenario of "The keys of peace and of the world"; the existing tests' keys by the table

## 3. Panels in the page

- [ ] 3.1 `screen.ts`: one maximised role and a set of hidden ones; panel keys idempotent; `z`, `q`, Esc, acting, the focus moved by
      the server; `hide_log` written as today
- [ ] 3.2 `layout.ts`: any pane maximised, the fighters, the details, the map and the log hidden in any mix; `wide` gone; the strip
      never focused
- [ ] 3.3 The titles: the focused panel's `z`, `q` and `v` added in the page, at once
- [ ] 3.4 Tests: `screen.test.ts` and `layout.test.ts` for every scenario of "A panel's key goes to the panel", "Maximise", "Hide a
      panel"; browser tests for "The log hidden and shown", "The map's view", "Panning from the actions", "Up a level from the
      log" and the changed scenarios of `web-client`, `web-map-3d` and `side-overlay`

## 4. ctrl+k and `?`

- [ ] 4.1 `present/keys.py`: a binding whose key is `ctrl+k <key>`: shown as `^k o`, never matched by a single key, read by the
      reference and by the audit
- [ ] 4.2 The list's presenter, from the screen's bindings of that kind, each with its value now; the steps leave it open; used by the
      fight and the world's DM view
- [ ] 4.3 `KeysPresenter`: the filter, the highlighted row, Enter; the host's message that has the page press a key, the map
      focused first for its rows
- [ ] 4.4 Tests: every scenario of "The ctrl+k list" and "The keys screen finds and runs" ("Typed fast" and "A key of the page's" in the
      browser)

## 5. Specs, docs

- [ ] 5.1 The letters named in passing in `openspec/specs/` for the fight, peace and world screens, by the table (this change's own
      MODIFIED requirements aside): `fight-screen`, `llm-narration`, `peace-mode`, `web-map-3d`, `web-fight`, `web-world`, `web-client`,
      `web-campaign-tournament`, `ui-presenters`, `campaigns` (only where it is a fight's key), `chronicles`, `dm-tools`, `world-encounters`,
      `user-docs`, `test-suite`, `scenarios`
- [ ] 5.2 `docs/manual/`: `playing.md`, `fight-screen.md`, `map.md`, `ai.md`, `worlds.md`, `dm.md` and every other page that names one of
      these keys; the three layers explained once, in `fight-screen.md`; `generate.py`
- [ ] 5.3 The screenshots that show a panel's title, the footer or the keys screen
- [ ] 5.4 `docs/dev/ui.md` "Panel keys" (why ctrl is now used, why a panel's key is idempotent) and `docs/dev/web.md` "Who answers a key"
- [ ] 5.5 `uv run python tests/select.py --run`, the vitest suite, ruff
