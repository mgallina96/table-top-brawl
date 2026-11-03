## 0. The gate and before starting

- [ ] 0.1 The gate: read the parity table in `next_features/10_web_v3_roadmap.md`; every row (start menu; fight,
  pickers, slots; campaign, party; tournament, match; world, place, peace, trade, talk, journal, saves; DM view, DM
  app; editor) has all of Presenter, Looks (signed off), Tests on presenters, Browser smoke and Speed ticked, and each
  side-by-side page has the user's sign-off date. If any is missing, stop here and report which; nothing below starts
- [ ] 0.2 Check that every earlier wave is merged and archived (`openspec list` shows none of `web-shell`,
  `web-mapview`, `web-fight`, `web-campaign-tournament`, `web-world`, `web-editor-records`, `web-editor-maps`,
  `web-editor-scenarios`)
- [ ] 0.3 Read `docs/dev/web.md`, `docs/dev/presenters.md`, `docs/dev/ui.md`, `docs/dev/testing.md`,
  `src/fights/web/host.py`, `src/fights/ui/presenter_host.py`, `tests/present.py`, `docs/manual/screenshots.py`; list
  the adapter's tests (`uv run pytest --collect-only -q -m "tui_fight or tui_editor"`), each with "delete" (it proves
  what only Textual drew) or "move" (to the harness or a `web` test), into `docs/dev/testing.md`
- [ ] 0.4 List every import of `textual` and `fights.ui` in `src/`, `tests/` and `docs/`
  (`grep -rn "textual\|fights\.ui" --include=*.py src tests docs`), the work list for section 4
- [ ] 0.5 Tag the parent of the branch `v2-last` (the last commit with the Textual front end), pushed with the PR

## 1. Freeze Textual (commit 1, Textual still installed)

- [ ] 1.1 The snapshot format in one helper (`tests/frozen.py`): a cell grid as text rows plus per-row style runs, a
  layout as `id: x,y w×h` lines, a behaviour trace as one state per input; the readers of Textual's screen and regions
  kept behind `FIGHTS_FREEZE_FROM=textual`
- [ ] 1.2 Rewrite every parity test to compare with the `snapshot` fixture: `tests/test_layout_engine.py`,
  `test_render_parity.py`, `test_map_parity.py`, `test_fight_parity.py`, `test_campaign_tournament_parity.py`,
  `test_world_parity.py`, `test_editor_parity.py`, `test_editor_maps_parity.py`, and the behaviour parity tests in
  `tests/test_presenters.py` and the waves' files
- [ ] 1.3 Record: `FIGHTS_FREEZE_FROM=textual uv run pytest <those files> --snapshot-update` (not under `-n`), then a
  plain `uv run pytest <those files>`: it must pass with no code change; commit the snapshots alone
- [ ] 1.4 Tests, one per scenario (`web-app` Textual's look and behaviour frozen): a colour changed by mistake, refrozen
  on purpose, a behaviour drifts (each by a temporary change in a test of the helper, not the renderer)

## 2. The web by default (commit 2)

- [ ] 2.1 `fights.fight.main()` and `fights.editor.main()` serve the program the arguments name on the web host, with
  `--port` (free by default), `--lan`, `--no-browser`; print the address; end with the program's status, 130 on
  ctrl+c; a closed tab waits for its session's expiry; the setup errors on stderr before anything is served
- [ ] 2.2 `--web` removed from both parsers; the `--web` code paths become the only paths
- [ ] 2.3 `launch()` on the web host: the editor as a detached child that opens its own tab; the message line in the
  DM view
- [ ] 2.4 Tests, one per scenario: the start menu on a port, quit ends the process, the editor on a free port, an old
  command line (`tests/test_web_app.py`); `web-shell`'s the home in a tab, every choice is here, a chronicle's saves
  from the menu; `web-fight`'s two sheets in a tab, a scenario's slots first, a tournament on the command line, a world
  on the command line, two sheets and a wolf in the browser, a fight then the menu in the browser; `web-campaign-
  tournament`'s a cup in a tab, from the bracket to a match and back, a campaign in a tab, an unknown cup, a cup from
  the menu, a campaign to resume, Esc on the party picker; `web-world`'s Ashford in a tab, into the bar and back, New
  world from the menu, back to the menu, the DM's own address, a closed tab is a closed terminal, back at the table,
  two tabs on one chronicle, the DM in a terminal the players in a browser, the DM loads under the players' tab, nothing changed
  nothing read, another writer's entry, no console to open, a place added from the browser; `web-editor`'s the first
  action in a tab, quitting with nothing unsaved, a world opened from the command line; `dm-tools`' two terminals, no
  peeking, the DM left, a player move under the DM's eyes, the DM in a browser; `ui-presenters`' the web doesn't wait
  (the existing tests of these files updated to the new command lines, the rest added)

## 3. The screenshots from the browser (commit 3)

- [ ] 3.1 `docs/manual/screenshots.py`: each recipe served on the web host in a thread, Chromium at the recipe's
  cells, the waits on the client's paints, the steps through the session (`set_value()`, `focus()`, `scroll_to()`),
  `page.screenshot()` to `docs/manual/images/<name>.png`; `--only`, `--list`, `--out` kept
- [ ] 3.2 Rerun every shot (`uv run python docs/manual/screenshots.py`); delete `docs/manual/images/*.svg`; every
  page's image links to `.png`
- [ ] 3.3 Tests, one per scenario (`tests/test_manual.py`, `web`): regenerating one shot, same code same picture (two
  runs of the cheap recipe into `tmp_path`), the size in cells, every image is used, no old screenshots, a broken recipe is caught, images
  untouched by tests

## 4. Delete Textual's code (commit 4)

- [ ] 4.1 Move every name still imported from `src/fights/ui/`, `fights.fight` or `fights.editor` (other than `main`
  and `parser`) to its home in `fights.present` or `fights.web`, and update every importer in `src/`, `tests/`,
  `docs/manual/` and `src/fights/dmcli.py`
- [ ] 4.2 Delete `src/fights/ui/` whole; the Textual classes, screens and CSS of `src/fights/fight.py` and
  `src/fights/editor.py`; `FightPresenter.HOOKS`, `StepFight.HOOKS`, `FIGHT_STATE` and the forwarding;
  `fights.engine.settings`' `fights.ui.mapview` and `fights.editor` rows
- [ ] 4.3 Delete `tests/tui.py`, `tests/test_tui.py`, `tests/panel_check.py`, `tests/stress.sh`, the adapter's tests
  marked "delete" in 0.3, and move those marked "move"; the Textual half of `tests/bench_ui.py`
- [ ] 4.4 `docs/manual/generate.py` reads the bindings from the presenters (`fights.present.keys.Binding`,
  `BINDINGS`, `KEY_GROUPS`, `PANELS`); `uv run python docs/manual/generate.py`: `keys.md` differs only by the command
  palette's row; `tests/test_manual.py`'s binding reader likewise
- [ ] 4.5 `tests/test_panel_keys.py`, `test_panel_keys_editor.py`, `test_panel_keys_fight.py` over the presenters:
  every `Presenter` subclass listed or tabled, Esc then the key on the harness; the ctrl+q check over every
  `Program`'s first presenter
- [ ] 4.6 Tests, one per scenario: `web-mapview`'s a fresh interpreter draws a map, one home for the map's names, and
  its three cell scenarios; `web-fight`'s a turn in a fresh interpreter, the entry point only, the fight screen at
  three sizes, the sides screen with a select open, the slot screen; `web-campaign-tournament`'s a match in a fresh
  interpreter, the helpers' one home, the bracket at three sizes, a bracket wider than its pane, the dead struck
  through; `web-world`'s a move in a fresh interpreter, the drawing helpers' one home, its three cell scenarios;
  `web-editor`'s the haymaker cell for cell, the JSON on the grid, Night Alley cell for cell, the scenario beside or
  above; `web-shell`'s the home at three sizes, the Resume list focused and overflowing, a modal over the list, a
  toast; `ui-presenters`' a presenter that imports Textual, Textual through the back door, a pane's title, a map on the
  web host, a screen's result, progress before the result, a file written in the harness, from one session to another,
  a tab gone and back, beside then above, the placer scrolled to the top, and the behaviour
  scenarios (thirty options one disabled, ticking a fighter, picking a lethality, the selector's halves, a log
  scrolled up holds its place, forty nodes two closed, letters in a number, a suggestion taken, two characters at
  most, out of range, a row's tooltip, the world map's arrows, Enter in a field, only digits, the DM view's keys only
  in the DM view); `test-suite`'s a new pane without a key, a key that is already taken, a new screen, a plain q
  quits, a new app; `fight-screen`'s a short footer, hidden keys still work, map keys while the map is focused,
  every key listed, closing changes nothing, over the roster (the existing tests on the harness, updated); `web-mapview`'s
  one cell moved (kept)

## 5. The dependency, the markers, the theme (commit 5)

- [ ] 5.1 `uv add "rich>=15.0.0"`, then `uv remove textual`; `uv sync`; `pyproject.toml`'s `version = "3.0.0"`
- [ ] 5.2 `pyproject.toml`'s markers: `tui_editor` and `tui_fight` removed, `web` reworded ("drives a program in
  Chromium through Playwright; skipped when its Chromium isn't installed"); `tests/conftest.py`: the `App.run_test()`
  guard replaced by the `chromium` fixture's `web` guard
- [ ] 5.3 `tests/select.py` and `tests/test_select.py`: the core `not web and not slow`, the `web` rules, the UI groups
  gone; `.github/workflows/tests.yml`: `uv run playwright install --with-deps chromium` after the install step in both
  jobs
- [ ] 5.4 `tests/test_layout.py`: no `textual` or `fights.ui` import in `src/`, `tests/`, `docs/` (lazy and
  `TYPE_CHECKING` ones too), no `src/fights/ui/`, the `fights.present` rule with `fights.fight` and `fights.editor`
  banned; the rules about the areas (`ui/editor/` and `ui/fight/` not importing each other), `Tick` and the theme tool
  removed
- [ ] 5.5 The one theme: delete `src/fights/web/theme.py`; `theme.json` and `web/client/src/theme.css` lose the
  "generated" header; the test that they agree; `tilesets.TILESETS = ("dark", "ascii")`; delete the shipped `light`
  (`data/settings/base/tiles/1ff25f5b-332c-4f91-b57f-6dfd22a86070.json`); `--tiles` defaults to `dark` in every
  parser; the roster's backgrounds without the light branch; the editor's tileset form's "can't be deleted" line
- [ ] 5.6 Tests, one per scenario: an import left behind, the lock file, every program without Textual
  (`tests/test_layout.py`); the two theme files agree, no palette, the light tileset is gone; dark by default, light is
  no longer shipped, the frozen drawing (kept); a new editor test without the marker, the core, an old marker; a
  data-only change, an editor form change, a new module, an engine change, the client (`tests/test_select.py`); every group has one, a
  browser test without the marker (`web-app`); a docs-only pull request, a pull request without a label, after the
  merge, a night with changes, a quiet night (`tests/test_select.py`'s workflow checks); the engine without Textual,
  defaults under data, nothing left at the root (`tests/test_layout.py`)

## 6. Docs (commit 6)

- [ ] 6.1 CLAUDE.md: "What this is" (a web front end), the layout (no `src/fights/ui/`; `fights.present` and
  `fights.web`), the commands (`uv run fight` opens the browser; `--no-browser`, `--port`, `--lan`), "Rules that bite"
  (the `tui_*` markers, `tests/tui.py` and `ManualTimers` out; the `web` marker and the frozen Textual snapshots with
  their one refreeze command in; the import rules as `tests/test_layout.py` now checks them)
- [ ] 6.2 `openspec/config.yaml`: the context's layout and the house rules (no "shared Textual code goes in
  src/fights/ui/", no `tui_editor`/`tui_fight`; the `web` marker; screenshots are PNGs from the browser)
- [ ] 6.3 `docs/dev/ui.md` rewritten as the web's screens: presenters per screen, the host, why the server draws every
  cell, the frozen references and when to refreeze, what bit in the cut-over; `docs/dev/architecture.md` (the module
  map and import rules), `docs/dev/testing.md` (tiers, the `web` marker, the frozen snapshots, the adapter tests
  deleted or moved, the smoke test per screen group), `docs/dev/web.md` (the Textual figures kept as the bar, no
  `--web`), `docs/dev/presenters.md` (no adapter)
- [ ] 6.4 The manual: `docs/manual/README.md` and `getting-started.md` (the browser opens), `command-line.md` (`fight`
  and `editor`'s `--port`, `--lan`, `--no-browser`; `--web` gone; `--tiles` default `dark`), `map.md` and `maps.md`
  (no light tileset, no theme), `fight-screen.md` and `editor.md` (no command palette); every shot already rerun in
  3.2; `uv run python docs/manual/generate.py`
- [ ] 6.5 The roadmap: wave 8 done with the date; the parity table kept as the record

## 7. Check and tag

- [ ] 7.1 `uv run ruff format . && uv run ruff check --fix .`, then `uv run python tests/select.py --run` (it selects
  the `web` tests: Chromium installed locally), `uv run pytest -q tests/test_docs.py tests/test_manual.py`
- [ ] 7.2 A fresh clone: `uv sync --locked && uv run fight --no-browser --port 8766` serves the start menu with no
  Node and no Textual
- [ ] 7.3 After the merge: tag the merge commit `v3.0` on `main` and push the tag; archive the change
  (`/opsx:archive v3-cutover`)
