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
sign-off date of each side-by-side page. If one is missing the change stops there and says which. No test encodes the
table: it is the user's sign-off, not a property of the code.

**Freeze Textual before deleting it.** Two ways to keep the parity tests' worth once Textual is gone: freeze what
Textual drew and compare against the freeze, or drop the comparison and keep only the browser smoke tests and the
harness. Freezing keeps every cell, colour and rectangle the waves proved, at no cost per run, and turns the parity
tests into tripwires like the AI's snapshots. So the first commit (with Textual still installed) rewrites each parity
test to compare against a syrupy snapshot (`snapshot` fixture, one `.ambr` file per test file in
`tests/__snapshots__/`) and records the snapshot from **Textual's** side: each test's reader of Textual's screen is
kept for that one run, behind an environment switch (`FIGHTS_FREEZE_FROM=textual`), run with
`uv run pytest <the parity files> --snapshot-update`; then a plain run, where the layout engine, the renderer and the
behaviours are compared with the snapshots, must pass with no change to the code. That commit is the record of what
Textual drew; the switch and the readers are deleted with Textual.

- A cell grid is serialised readably: one line per row of text, then per row the runs of style (`fg bg flags × n`,
  flags from `bius`: bold, italic, underline, strike, plus reverse where the wave's test compared it), so a diff names
  the row and the run. A layout is `id: x,y w×h` per line. A behaviour trace is the state after each input (highlight,
  selection, value, cursor, scroll, open nodes, active tab).
- Afterwards an intended change to a screen's look is one command (`uv run pytest <that file> --snapshot-update`),
  no justification, as the house rules say of the AI's snapshots. An unintended one fails naming the cell.
- The keys screen's "Command palette" row, left out of the comparison by `web-fight`, stays out (the palette is gone).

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
the browser draws; an SVG from the renderer's grid would be the server's idea of the screen, not the client's.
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

- [The freeze records a Textual bug as the truth] → the waves' sign-offs already accepted those pictures; a later fix
  refreezes the shot in one command.
- [A renderer test that passed against live Textual fails against its own snapshot because the freeze run differs
  from the reference run (the switch reads Textual's screen differently)] → the freeze is followed by a plain run
  before commit; a difference stops the change at task 1.
- [Snapshots are big: about 80 screens of up to 200×50 cells] → the readable format compresses runs; git stores them
  once; a refreeze diff is per row.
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

- What replaces the parity tests: syrupy snapshots frozen from Textual before deletion (written); or dropping the
  comparisons and keeping only the browser smoke tests and the harness; or keeping Textual and the adapter as a
  dev-only dependency until v3.1 so the parity tests stay live. The third changes the spec substantially (the adapter
  and the `tui_*` tests stay, `textual` moves to the dev group).
- The screenshots: PNG from Chromium (written); SVG drawn from the renderer's cells without a browser (deterministic,
  text-diffable, the same format as today, but not what the client draws); or both.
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
