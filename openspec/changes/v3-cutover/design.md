## Context

Wave 8 of `next_features/10_web_v3_roadmap.md`. What the earlier waves leave behind:

- Every screen on presenters in `src/fights/present/` (the start menu, the fight and its screens, the scenario picker
  and slot screen, the bracket and matches, the party picker and campaign screen, the world, places, peace, trade,
  talk, the journal, saves, the DM view and DM app, the editor whole), drawn in the browser by the web host
  (`src/fights/web/host.py`, protocol v1.x, the layout engine `fights.present.layout`, the renderer
  `fights.present.render`) and in the terminal by the Textual adapter (`src/fights/ui/presenter_host.py`:
  `PresenterApp`, `PresenterScreen`, `run_flow()`).
- The Textual apps as shells over the presenters: `FightApp`, `ScenarioApp` (`src/fights/fight.py`), `EditorApp`
  (`src/fights/editor.py`), `StartApp`, `TournamentApp`, `MatchApp`, `PartyApp`, `CampaignApp`, `StepApp`, `WorldApp`,
  `DMApp`, `PlaceApp`, `PeaceApp` (`src/fights/ui/fight/`), keeping the attributes the tests and the recipes read;
  `FightPresenter.HOOKS` and `FIGHT_STATE` for the Textual subclasses still overriding; re-export modules in
  `src/fights/ui/` for every moved name.
- The parity tests: the layout engine's rectangles against the regions Textual gives the adapter's widgets, and the
  renderer's cells against Textual's compositor, per screen and size (`tests/test_layout_engine.py`,
  `test_render_parity.py`, `test_map_parity.py`, `test_fight_parity.py`, `test_campaign_tournament_parity.py`,
  `test_world_parity.py`, `test_editor_parity.py`, `test_editor_maps_parity.py`); the behaviour parity tests (the
  kit's behaviours against Textual's widgets, in `tests/test_presenters.py` and the waves' files). All of them start
  Textual.
- The adapter's tests (`tui_fight`, `tui_editor`: what only Textual draws, a few per wave), `tests/tui.py` (`start`,
  `press`, `until`, `settled`, `ManualTimers`, the editor's tree helpers), `tests/test_tui.py`, `tests/panel_check.py`,
  `tests/stress.sh`, the conftest guard that wraps `App.run_test()`.
- `docs/manual/screenshots.py`: 38 recipes run through Textual's `run_test()` and `export_screenshot()` into
  `docs/manual/images/*.svg`, their steps calling the presenters through the adapter.
  `docs/manual/generate.py` and `tests/test_manual.py` read `textual.binding.Binding` and `textual.app.App`.
- `src/fights/web/theme.py`, the build-time tool that asks Textual for `textual-dark`'s variables and writes
  `src/fights/web/theme.json` and `web/client/src/theme.css`. `spans.py` resolves colours as Textual does with Rich's
  `MONOKAI` and `dim` at 66%: Rich only.
- The light theme: `FightApp.pick_tiles()` and `EditorApp.pick_tiles()` choose `light` or `dark` by
  `current_theme.dark` and follow `theme_changed_signal`; the roster's backgrounds read `current_theme.dark`;
  `tilesets.TILESETS = ("dark", "light", "ascii")`; the shipped `light` tileset is
  `data/settings/base/tiles/1ff25f5b-332c-4f91-b57f-6dfd22a86070.json`. The web host has always drawn `dark` only.
- `pyproject.toml`: `textual>=8.2.8` in the dependencies, Rich only through it; the markers `tui_editor`, `tui_fight`,
  `web`, `slow`. `tests/select.py`'s core is `not tui_editor and not tui_fight and not slow`. CI installs no Chromium,
  so the `web` tests skip there.

## Goals / Non-Goals

**Goals:**

- The browser the only front end, started by the same commands as before.
- Nothing of Textual left: no dependency, no import, no module, no test, no doc rule.
- What Textual proved about the look and the behaviour kept as tests that run without it.
- The manual's pictures from the front end players use.
- `v3.0` tagged on a main whose touched areas' tests pass.

**Non-Goals:**

- Anything new on a screen: v3.x (images, layers, portraits, day and night tilesets) starts after the tag.
- A desktop window (pywebview): the roadmap's fallback for keys the browser keeps; the key audit of `web-shell` gave
  every such binding a second key, so it isn't needed for `v3.0` (an open question below).
- A terminal front end kept under a flag.
- The command-line tools (`fights-resolve`, `fights-rating`, `fights-balance`, `fights-world`, `fights-web --replay`):
  unchanged.

## Decisions

**The gate is a task, not a check.** Task 0.1 reads the parity table: every row (seven, once wave 7b merged the
editor's two) with "yes" in all of Presenter, Looks (signed off), Tests on presenters, Browser smoke and Speed, and the
sign-off date of the side-by-side page (`.scratch/web-dom-client/parity.html`, the DOM client's
picture of each manual shot beside Textual's). If one is missing the change stops there and says which. No test encodes the
table: it is the user's sign-off, not a property of the code.

**Freeze Textual's behaviours before deleting it.** Since `web-dom-client` there is no layout engine or renderer to
hold to Textual: the browser lays the screens out and draws them, their look is the signed-off side-by-side page and
their structure the DOM tests. What is left of the parity tests is the behaviours' (the kit's behaviours against
Textual's widgets, `tests/test_presenters.py` and the waves' files). Freezing keeps their worth at no cost per run
and turns them into tripwires like the AI's snapshots. So the first commit (with Textual still installed) rewrites
each behaviour parity test to compare against a syrupy snapshot (`snapshot` fixture, one `.ambr` file per test file
in `tests/__snapshots__/`) and records it from **Textual's** side, behind an environment switch
(`FIGHTS_FREEZE_FROM=textual`), run with `uv run pytest <those files> --snapshot-update`; then a plain run, where the
behaviours are compared with the snapshots, must pass with no change to the code. A behaviour trace is the state
after each input (highlight, selection, value, cursor, scroll, open nodes, active tab).

**`fight` and `editor` serve their programs.** `fights.fight.main()` and `fights.editor.main()` keep their parsers
(every flag, the setting, the folders, `--tiles`, `--open`, ...) and add `--port`, `--lan` and `--no-browser` as
`fights-web` has them (a free port by default; `--lan` binds every interface and prints the address with a token).
They build the program the parsed arguments name (the start menu, a fight, a scenario, a tournament, a campaign, a
world, the DM app, the editor) as the `--web` paths of waves 2 to 7 did, print the address, open the browser unless
`--no-browser`, and serve until the program ends (the host's `exit`), then stop the server and exit with the program's
status (0 after ctrl+q; what the terminal version exits with for a setup error). Ctrl+c in the terminal stops the
server and exits 130. A closed tab doesn't end the program: the session waits for a reconnect (an hour, the host's idle
expiry), and then the process ends as after ctrl+q. `--web` is removed from both parsers, so an old command line fails
with argparse's "unrecognized arguments: --web" (an open question below).

**What `fights.fight` and `fights.editor` keep.** The entry points stay `fights.fight:main` and `fights.editor:main`
(`pyproject.toml` unchanged there). Each module keeps its parser and `main()`; every other name moves to (or already
lives in) `fights.present` and `fights.web`, and the importers are updated: the tests, the recipes, `generate.py`, the
DM CLI. The `F.` and `E.` aliases in the tests become the modules that now hold the names
(`fights.present.fight`, `fights.present.editor`, `fights.present.map`, ...). No re-export module is kept: the waves'
re-exports existed for the Textual side and the tests; both change in this commit.

**`src/fights/ui/` goes whole.** After wave 7b (`web-editor-scenarios`, which removed the kit's `Native` slot and the
editor's hooks) it holds the adapter, the Textual widgets the adapter draws with (`MapView`, `FittedMap`, `Tick`,
`TickList`, `StripLog`, `Selector`, the editor's and the fight's widgets), and re-exports. Deleting the package is the
clearest statement of the cut-over, and `tests/test_layout.py` keeps it gone. `fights.engine.settings`' table of module
locations to retarget loses its `fights.ui.mapview` and `fights.editor` rows (their paths live in `fights.present` now,
or are read from `paths`).

**Rich stays, declared.** The presenters build `rich.text.Text`, `spans.py` resolves colours with
`rich.terminal_theme.MONOKAI`, and `rich.style`, `rich.segment`, `rich.markup` are used. Rich arrives today only
through Textual, so `uv add rich` comes before `uv remove textual`, with the version `uv.lock` already has (15.0.0).
`markdown-it-py`, `pygments`, `platformdirs`, `mdit-py-plugins` leave with Textual (nothing in `src/` imports them).

**One theme, kept as sources.** `theme.json` (the server's tokens) and `web/client/src/theme.css` (the client's) stop
being generated: `theme.py` is deleted, both files lose the "generated" header for "the one theme, frozen from
Textual's `textual-dark` at v3.0", and a test checks that every token of `theme.json` is in `theme.css` with the same
value. `tilesets.TILESETS` becomes `("dark", "ascii")`; the shipped `light` tileset file is deleted (the fixture
`tests/fixtures/data/tiles/light.json` stays: test-owned, the second coloured tileset the cross-tileset lint and the
"add to every tileset" tests need). `--tiles` defaults to `dark` in every program; `--tiles light` on shipped data
then fails as an unknown tileset does (`load_tileset()`'s SystemExit naming the file). The roster's background
choice by `dark` keeps only the dark branch. The editor's tileset form keeps "can't be deleted" for `dark` and `ascii`.

**The manual's screenshots through the browser.** `docs/manual/screenshots.py` keeps its recipes (name, program and
arguments, size in cells, steps) and their names; it runs each program on the web host in a thread (as the `web`
tests' `served` fixtures do), opens Playwright's Chromium at the viewport that gives the recipe's cells (the client's
measured cell size times the size, with `deviceScaleFactor` 1), waits for the client's first paint and after each
step for the paint that answers it (`window.__fights`, as the smoke tests do), never on a timed pause, and writes
`docs/manual/images/<name>.png` with `page.screenshot()`. The steps that called the presenter through the adapter
call it through the host's session (the same calls: `set_value()`, `focus()`, `scroll_to()`). PNG because it is what
the browser draws (the renderer that could have drawn an SVG is gone with `web-dom-client`).
Determinism: the bundled Fira Code, a fixed seed, motion and callouts off, the same Chromium build (`uv.lock` pins
Playwright) give the same bytes on one machine; across machines antialiasing may differ, which a reader can't see and
a test doesn't check. `tests/test_manual.py`'s recipe test runs one cheap recipe into `tmp_path` and checks a
non-empty PNG of the right size; it carries `web`.

**The keys reference without Textual.** `generate.py` reads every program's bindings from the presenters
(`fights.present.keys.Binding`, the presenters' `BINDINGS`, `KEY_GROUPS`, `PANELS`) instead of Textual's `App` and
`Binding`; the generated `keys.md` must come out the same but for the command palette's row (ctrl+p), which goes.

**The tests.** The adapter's tests (every test still marked `tui_fight` or `tui_editor` after wave 7b, listed in task
0.3 from `uv run pytest --collect-only -q -m "tui_fight or tui_editor"`) are deleted: each proves something only the
Textual side drew. One that proves something the browser does too is moved to the harness or the `web` smoke tests
instead, named in `docs/dev/testing.md`. The markers `tui_editor` and `tui_fight` leave `pyproject.toml`; with
`--strict-markers` a leftover fails collection. The conftest guard that wrapped `App.run_test()` becomes a guard on
the `chromium` fixture: a test using it without `web` fails naming the marker. `tests/select.py`'s core becomes
`not web and not slow`, and `web` is added for paths under `src/fights/web/`, `src/fights/present/`, `web/client/`,
`docs/manual/screenshots.py`, `tests/present.py`, `tests/conftest.py`, `tests/fixtures/`, a `tests/test_web_*` file,
`pyproject.toml` and `uv.lock`. CI installs Chromium (`uv run playwright install --with-deps chromium`) so the `web`
tests run in the selection and the nightly suite instead of skipping.

**The checks that were about Textual classes.** `test_panel_keys*.py`'s class check ("every `Screen`, `ModalScreen`
or `App` has a `PANELS` table or a reason") becomes "every `Presenter` subclass of `fights.present`"; the ctrl+q check
runs over every `Program`'s presenters (no plain `q` bound to quit, ctrl+q in every top-level presenter's bindings and
footer). The keys found by reading Textual's bindings at run time are read from the presenters' `BINDINGS`.

**`tests/bench_ui.py` keeps the web.** Its Textual half (headless apps, the floor) is deleted; the web rows stay, and
the Textual figures recorded by each wave in `docs/dev/web.md` stay there as the bar they were measured against.

**`E` in the DM view.** The web host's `launch()` started the editor in a console of its own where the system gives
one, else answered that it couldn't. With the editor a web program it needs no console: `launch()` starts
`python -m fights.editor` with the arguments as a detached child, which serves the editor on a free port and opens its
own tab with the browser of the machine the server runs on; `launch()` answers that it didn't wait, and the message
line says "the editor opens in a new tab: the world is read again once saved". The protocol grows nothing (sending the
tab the editor's address would be a new message, against the parity rule until after the tag). The world is read again on the file's change, as before. A DM
at another device under `--lan` gets the tab on the server's machine (an open question below).

**One PR, ordered commits.** The CLAUDE.md workflow is one implementer, one pass, one PR; the commits are ordered so
each is green on its own and the freeze is reviewable alone: (1) the freeze, Textual still installed; (2) the programs
served by default, `--web` removed; (3) the screenshots from the browser; (4) Textual's code, apps and tests deleted,
the importers updated; (5) the dependency, the markers, select, CI, the light theme; (6) the docs, CLAUDE.md, the
house rules, the version. The tag goes on `main` after the merge.

## Risks / Trade-offs

- [The freeze records a Textual bug as the truth] → the waves' sign-offs already accepted those behaviours; a later
  fix refreezes the file in one command.
- [A behaviour test that passed against live Textual fails against its own snapshot because the freeze run differs
  from the reference run] → the freeze is followed by a plain run before commit; a difference stops the change at
  task 1.
- [PNG screenshots differ by a pixel between machines] → only the author's machine writes them; no test compares the
  bytes; the manual's reader sees the same picture.
- [The browser keeps a key the audit missed] → the key audit still runs on every change; a desktop window remains the
  fallback, not built.
- [Old command lines with `--web` break] → one line in the manual's command-line page; a personal project.
- [A test file reached a Textual widget through `fights.ui` and gets missed] → `tests/test_layout.py` fails on any
  `fights.ui` or `textual` import in `src/`, `tests/` and `docs/`, and collection fails without Textual installed.

## Migration Plan

Data: none. Fight folders, chronicles, saves, tournaments' and campaigns' folders open as before: both front ends
always drove the same `Session`. A saved `fight.settings` doesn't record the tileset. A creator's own `light`-named
tileset in a setting's `tiles/` folder still loads by name or path. Users: `uv run fight` now opens a browser tab;
`--no-browser` prints the address only. Rollback: the tag `v2-last` on the merge's parent (task 0.5) is the last
commit with the Textual front end.

## Open Questions

Written into the spec as defaults, for the user to confirm:

- What replaces the behaviour parity tests: syrupy snapshots frozen from Textual before deletion (written); or
  dropping the comparisons and keeping only the browser smoke tests and the harness; or keeping Textual and the adapter as a
  dev-only dependency until v3.1 so the parity tests stay live. The third changes the spec substantially (the adapter
  and the `tui_*` tests stay, `textual` moves to the dev group).
- The screenshots: PNG from Chromium (written; the renderer that could have drawn an SVG is gone).
- A terminal escape hatch: deleted outright (written); or the Textual apps kept for one release behind `--tui`, which
  keeps the adapter, the dependency and the two-front-ends cost.
- A desktop window: not shipped (written); or `--window` through pywebview as an optional extra (`uv sync --extra
  window`), for the keys a browser keeps and a window of its own.
- `--web`: removed, an old command line fails (written); accepted and ignored for a release; or accepted with a
  warning on stderr.
- The light theme's tileset: the shipped `light` file deleted (written, the roadmap's "goes at the cut-over"); or kept
  as an ordinary tileset reached by `--tiles light`.
- `E` in the DM view under `--lan`: the editor's tab opens on the server's machine (written); or the editor is served
  by the same server as a second program and the DM's tab is sent its address (a protocol addition, against the
  parity rule until after the tag).
- One PR of ordered commits (written); or a series (freeze; defaults; screenshots; deletion; docs and tag), each its
  own PR.

## What changed in practice

Implemented 2026-12-18, about 180 commits after the artifacts were written. The decisions taken on the way:

- **The gate (0.1) was waived by the user** (2026-12-18): the TUI is deprecated since 2026-12-01 (`tui-last`). The
  parity page wasn't regenerated; the roadmap's parity table records the waiver. Step 1 (the freeze) was still done
  first, committed alone, and `v2-last` tags the branch's parent (49a95ce2).
- **The freeze** holds a few more traces than the spec lists (the key names a typed character gets, the code
  editor's MONOKAI colours, the soft-wrap starts, the world kit's behaviours), and the thirty-options trace ends on an
  extra `up` (from the first option it wraps to the last): the ui-presenters scenario says so now.
  `tests/test_world_adapter.py` became `tests/test_world_frozen.py` (its frozen tests only); `tests/frozen.py`'s
  `check()` lost its Textual reader once the snapshots were recorded.
- **The server's end**: `serve()` ends when every session's program has ended (with a short grace for the last
  message to reach the tab), or when its sessions expired with no tab; ctrl+c exits 130 for every `serve()` user. The
  editor `launch()`ed from a running program is a detached child with its own tab, the DM view's message line says
  so. The start menu's `only_menu` / `refuse` hooks stay (the command line's single programs use them).
- **What stays in `fights.fight` and `fights.editor`**: the parsers and `main()`, plus the helpers the command line
  and the tests share (`apply_setting`, `_apply_paths`, `run_web`, `FOLDER_OPTIONS`, `FIGHTERS_PATH`, `LOG_DIR`; the
  editor's `web_model`, `run_web` and its path constants). The settings table keeps their rows; a per-folder option
  now imports its module (`importlib.import_module`) instead of reading `sys.modules`, which no longer holds the
  module when `fights.fight` runs as `__main__`.
- **Test seams for programs that used to run a Textual app**: `tests/fight_harness.py`'s `served_fights()` replaces
  `fights.web.server.serve_fight` (the command line's fights are recorded, scenario slots answered on the harness);
  `tests/loop_scripts.py`'s `served()` replaces `serve()` and runs the program on one harness, each screen driven by
  the next script (`flow_scripted()` and `world_scripted()` are its aliases). `tests/widget_kinds.py` names the
  widget kinds the old tests asserted (`Input`, `MapView`, `Selector`, `Tick`, ...) by name only.
- **`tests/panel_check.py` was rewritten, not deleted** (task 4.3 said delete): the test-suite spec still requires the
  panel checks, now over the kit's components on the harness.
- **Deleted tests** that proved only what Textual drew or how the adapter forwarded: `tests/tui.py`, `test_tui.py`,
  `stress.sh`, `test_editor_adapter.py`, `test_fight_adapter.py`, `web_side_by_side.py`, `test_ticks.py`,
  `test_editor_tree.py`, the re-export ("old names still work") tests, the log-selection tests of `test_summary.py`
  (Textual's mouse selection), the "Not here yet" tests, `test_the_same_pictures` (SVGs redrawn through Textual),
  `test_the_keys_screen_has_the_fight_screens_groups` (FightApp's rows); the scenario tests that went through the
  Textual menu run on `served()`.
- **The keys reference** (`docs/manual/keys.md`) is generated from the presenters: besides the command palette's row
  it gained the dialogs' `?` and Enter rows and the tables of screens the Textual reader never reached (Edit a
  fighter, Narrate, Trade, How many), and the peaceful place's rows are in the presenter's order.
- **`FightLogic.streams`** stays: the harness runs without the AI turn stream as the reference path
  (`test_ai_stream.py`'s `test_without_the_stream`).
- **The palette**: `Program.PALETTE` and the footer's `palette` field are gone, so the client draws no `^p palette`
  (the client's `Footer.svelte` still reads an absent field as none); the host's own `ctrl+p` binding (`APP_KEYS`) is gone too, so ctrl+p does nothing.
- **Hooks only the Textual host read** are gone: `INLINE_STYLES`, the editor's `host` parameter,
  `FightPresenter.markup_titles`, `EditorModel.theme_tiles` (the editor draws `dark` unless `--tiles` says otherwise).
- **The theme**: `src/fights/web/theme.py` is deleted; `theme.json` and `theme.css` are kept by hand and a test holds
  them equal. The roster's light backgrounds and `dark_theme()` are gone with the light tileset.
- **`tests/select.py`**: the core plus `web`; an unmatched `src/` path adds `web` (the safe default), the engine and
  the screenless command lines (`*cli.py`) add nothing, and the test files with a browser test outside `test_web_*`
  have their own rows. The guard is `conftest.check_web_marker()`, run before the `chromium` fixture launches anything.
- **The screenshots** are PNGs from Chromium (`docs/manual/screenshots.py` drives each recipe on the harness, then
  serves it); `scenario-difficulty`'s Figures pane can't scroll in the client, so its Difficulty block is cut off in
  the shot (a client fix for later).
- The test fixture's `tests/fixtures/data/tiles/light.json` stays, as a creator's own tileset beside the shipped
  `dark` and `ascii` (the editor's tileset tests use it); `fight` and `serve()` stopped by ctrl+c return 130 in the
  saves tests too.
- The intermediate commits aren't each green: the suite passes at the branch's head.
