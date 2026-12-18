# The web roadmap (v3)

Moving the game from Textual to a real web front end: real DOM and canvas in the browser, not a terminal emulated in
it. The reason: a terminal looks different on every machine and can't do layers, images or icons, and the game has
outgrown it. Every step is an OpenSpec change in `openspec/changes/`. This note keeps the order, the decisions behind
it and the rules the migration follows.

**The rule above all the others:** v3.0 looks and behaves exactly like the Textual version (the same screens, panels,
keys, glyphs, colours and words) and performs at least as well. Nothing new is designed until every screen is at
parity. Images, layers and the rest come in v3.x, on top of a front end already proven equal.

## Decisions (2026-11-03)

- **Thin client.** Python keeps every bit of screen logic: selection, the editor's state machines, undo bookkeeping,
  the AI worker, the forms generated from `FIELDS`. It moves out of Textual into **presenters**. A TypeScript client
  only draws what the presenters describe and sends back keys, clicks and typing. The screens keep asking the engine
  directly, and most of today's ~28k UI lines carry over.
- **A local server, LAN optional.** `uv run fight` starts a server on localhost and opens a browser tab. A flag lets
  other devices on the network join with a token, so the DM app and the players can sit at different laptops or
  tablets. Nothing is hosted on the internet.
- **Everything, in waves.** v3.0 covers the start menu, fights, scenarios and slots, campaigns, tournaments, the world,
  peace, the DM app and the editor. It ships when all of it is at parity.
- **The Textual UI is the reference until parity, then deleted.** It runs side by side with the web version for
  comparison, screen by screen, and is removed at the cut-over. Only one front end is ever developed further.
- **One theme** (2026-11-03): Textual's `textual-dark` with the `dark` tileset. The light theme, the `light` tileset
  and theme switching go at the cut-over; a single look makes designing the graphics far simpler.
- **Fira Code**, the font the terminal draws the game in today (SIL OFL), with its ligatures.
- **No terminal emulation.** No xterm.js and no textual-serve: the client is HTML and CSS for the panels and a canvas
  for the map.

**The course correction (2026-11-04).** Waves 2 to 7 broke the rule above: the server lays each screen out in cells
(`fights.present.layout`, a port of Textual's compositor), draws it into a character grid (`fights.present.render`)
and the client paints rows of cells, so the browser never gets a component. That is a terminal emulator. The
presenters and their component trees are right and stay. The change `web-dom-client` (after `web-editor-scenarios`,
before `v3-cutover`) sends the tree to the browser, which builds real web components from it (buttons, inputs, lists,
trees, tabs, bordered panes, the map on a canvas), styled by CSS made from the kit's style subset in cell units, in
the same theme and font, so each screen still looks and behaves like its Textual twin. It deletes the layout engine,
the renderer and the cell-parity tests. Parity is now judged by DOM tests in Chromium, the presenters' tests and a
side-by-side page signed off by eye; benchmarks are on hold until it is in. Where the sections below speak of cells
equal to Textual's, they describe the replaced client. **Done (2026-11-04, PR #131)**: protocol v2 (the tree and its
patches), the DOM client, the harness without cells, `fights.present.layout`, `fights.present.render` and the
cell-parity tests deleted; the Looks column below is reset to the new page's sign-off.

## The shape

```
engine/            unchanged: rules, sessions, chronicles, narration, AI
presenters/        Python, no Textual, no web: a screen's state, its keys -> commands, its view model
  ├─ Textual adapter   draws a presenter with today's widgets (until v3.0, so nothing breaks mid-way)
  └─ web server        Starlette + websockets: one session per tab, the component tree + patches out, events in
                          └─ TypeScript client: a web component per kit kind (real elements laid out by CSS
                             from the kit's style subset), the map on a canvas; no layout engine, no renderer
```

- **Presenters** replace the Textual "areas". Each screen has a presenter with `view()` (a tree of components:
  panels, lists, inputs, rich text, the map) and `handle(event)` (a key, a click on a component or a cell, typing, a
  resize, a timer). Like the engine, they are pure enough to test without an app: most of today's TUI tests already
  call `app.<area>.<method>()` and press keys, and they move to the presenters, faster and no longer flaky.
- **Rich `Text` stays the currency for words.** Presenters keep building `rich.text.Text`; the protocol sends it as
  spans (text, fg, bg, bold, dim, italic, underline, reverse, strike) and the client draws spans. All of today's
  styling code (roster lines, log, narration, summaries, tooltips) carries over unchanged.
- **The map is a cell grid.** `map_text()` and `draw_cell()` already compose each cell from the tileset (glyph pair,
  fg, bg, attributes) and the layers. The server sends cells and diffs per frame, and the client draws them on a
  canvas with a glyph cache. The `Viewport`, overview, levels, cursor and marks stay in Python.
- **Animation plays on the client.** `build_animation()` and `callout_specs()` already return frames and callouts from
  the events. The server sends them once with their timings, and the client plays them with `requestAnimationFrame`:
  smoother than today, with no round trip per frame.
- **The protocol** (versioned, v2 since `web-dom-client`): on connect, the whole component tree; then patches keyed by
  component id. From the client: keys under Textual's names (`enter`, `ctrl+s`, `<`), so `BINDINGS`, `KEY_GROUPS` and
  `PANELS` carry over as data; clicks by component; a field's edits; the sizes the browser measures, so
  `screen_layout()` keeps its arithmetic. Reconnecting gets the session back. The server never lays out or draws.
- **The look.** A bundled monospace font, so every machine draws the same thing. Layout in cell units (1 cell = 1ch
  × line height). Textual's theme tokens (`$primary`, `$surface`, `$panel`, ...) exported once to CSS variables.
  Borders, border titles with their panel key, focus and hover as Textual draws them.
- **The client** is TypeScript built with Vite, on a small component set that mirrors the widgets in use (counted
  2026-11-03): Static 30, Button 24, Input 22, OptionList 19, Select 19, Label 16, Checkbox/Tick 11,
  ContentSwitcher 9, Header and Footer 6, Tree 6, Collapsible 4, SelectionList/TickList 4, TextArea 3 (CodeMirror for
  the JSON tab), RichLog 3, TabbedContent 2, DataTable 1, about 24 modal screens, plus tooltips, notifications and
  the help screen. Framework: Svelte 5 proposed, decided in the spike.
- **Running it.** `uv run fight` and `uv run editor` start the server and open the browser. The built client is
  committed under `src/fights/web/static/`, so `uv sync && uv run fight` never needs Node; Node is only for working on
  the client. The command-line tools (`fights-resolve`, `fights-rating`, `fights-balance`, the DM CLI) don't change.
- **Table play.** Each tab or device is its own session. The DM app and the players' world screen already share a
  chronicle through its log file and lock; v3.0 keeps that, and the server may push "the chronicle changed" in place
  of polling.

## How we know it is at parity

A screen is **at parity** when all four hold:

1. **It looks the same.** The side-by-side page (`tests/web_side_by_side.py` writes
   `.scratch/web-dom-client/parity.html`) puts each of the manual's Textual shots next to the browser's picture of the
   same recipe at the same size in cells, and you sign each pair off. Pixels and fractions of a cell may differ; a
   pane, a word, a colour, a glyph, a key or the focus may not. No cell parity: the structure and the words are DOM
   tests in Chromium (`tests/test_web_client.py`, the `test_web_*` files).
2. **It behaves the same.** Its tests run on the presenters (the same scenarios as today's `tui_fight` and
   `tui_editor` tests, at least as many per screen), and a Playwright smoke test per screen drives keys and clicks
   through the browser.
3. **It is as fast.** It stays within the budget below on the benchmarks of wave 0.
4. **Its keys are all there.** The key audit (below) passes for its bindings.

The frozen snapshots (AI, narration, steps) don't move: the engine doesn't change.

## Performance budget

Wave 0 measures today's Textual app first (`tests/bench_ui.py`, on demand like the other benchmarks): start-up to
first paint, key to repaint for a map cursor move, a fight turn with its animation, a world move, opening the editor
and its biggest tree and forms. The web version must match or beat each one, with these targets on localhost:

- key to paint on a cursor move: one frame (≤ 16 ms) at p95;
- animations at 60 fps;
- start-up no slower than Textual's;
- the editor's tree and forms no slower than Textual's.

How: patches rather than whole views, the map diffed by cell on a canvas with a glyph cache, presenters that rebuild
only what changed, and a binary encoding only if the measurements ask for it.

## The order

Each line is an OpenSpec change unless noted. From wave 4 on, two can run at once where they share few files (two
implementers at `-n 8` at most).

| Wave | Change | What it does | Needs |
|------|--------|--------------|-------|
| 0 | `web-spike` | One read-only screen end to end: replaying a fight folder on the fight screen (server, protocol, client, canvas map, font, theme, `←` / `→` stepping). The Textual baseline benchmarks. Go or no-go on look and speed, and the framework choice. **Done (2026-11-03): provisional go, the look waits for its sign-off** (see "Wave 0: the verdict"). | - |
| 1 | `ui-presenters-core` | The presenter framework in Python (component tree, key routing with binding groups, panel keys, focus and Esc rules, timers on a clock, workers), the Textual adapter, the presenter test harness; the start menu moved onto it in Textual. **Done (2026-11-03)**: `src/fights/present/`, `ui/presenter_host.py`, `tests/present.py`, the start menu's shots unchanged (`docs/dev/presenters.md`) | spike |
| 2 | `web-shell` | The server, sessions, protocol and client shell: component set v1, theme, font, borders and titles, layout in cells, modals, notifications, help; `--web` while the migration lasts, `--lan` with a token; the key audit; the start menu at parity. **Done (2026-11-03)**: `src/fights/web/host.py`, protocol v1, `fights.present.layout` and `fights.present.render` held cell for cell to Textual by `tests/test_layout_engine.py` and `tests/test_render_parity.py`, `fight --web`, the replay on the host; the look signed off (2026-11-03); the key's p95 to measure again on the Windows machine (see "Wave 2: the numbers") | 1 |
| 3 | `web-mapview` | The canvas map: cells, viewport, overview, levels, cursor, click, drag-a-zone, hover, animation and callouts. **Done (2026-11-03)**: `fights.present.map` (the drawing, `MapState`, `describe_cell()`), `MapView` a shell over it, the kit's `Map`, protocol 1.1 (`play`, the mouse's modifiers), the replay viewer's map interactive and animated, held to Textual by `tests/test_map_parity.py`; the look signed off (2026-11-03, after the fix of punctuation keys in the browser: `<` `>` `[` `]` reached no binding); key to paint over budget on the VM, to measure again on the Windows machine (see "Wave 3: the numbers") | 2 |
| 4 | `web-fight` | The fight screen (board, actions, roster, log and strip, turn panel, auto-play, undo, the AI worker), the scenario picker, slot screen and free fight | 3 |
| 5 | `web-campaign-tournament` | Campaigns (party picker, campaign app, steps) and tournaments (bracket, match apps). Lands first of wave 5. Done 2026-11-04: on presenters, in the browser (`fight --web --tournament`, `--campaign`, the menu's) | 4 |
| 5 | `web-world` | The world screen, places and peace, trade, talk, the journal, saves and the Load screen, the DM view and the DM app; the last of wave 5: no start-menu choice left "not in the web version yet", `web-fight`'s compatibility layer (`HOOKS`, `FIGHT_STATE`) deleted. Done 2026-11-04 (wave 5b): on presenters, in the browser (`fight --web --world`, `--resume` of a chronicle, `--dm` on its own server, the menu's worlds), table play over the server; `HOOKS` / `FIGHT_STATE` left (only FightApp's dialogs hook now) | 4, `web-campaign-tournament` |
| 6 | `web-editor-records` | The editor shell (tree, folders, generated forms, the JSON tab, the checks pane, New / Copy / Delete, saving), actions, sheets, creatures, objects, step lists | 2 |
| 7a | `web-editor-maps` | Maps (painter, palette and legend panel, layer and level bars, legend dialog), tilesets; the kit and context the map side needs (`Map`'s `bindings` and `fit`, `Sized`, `scroll_to()`, `Input`'s options, an option's tooltip) | 3, 6 |
| 7b | `web-editor-scenarios` | Scenarios (placer, entries, briefing, rating), tournaments, campaigns, worlds (placer, groups, NPCs, arcs), the map picker; the `Native` slot and the hooks removed; the editor's parity row closed  **Done (2026-11-04, PRs #129 and #130)**: every map-side kind an area of the editor presenter, `Native` and the hooks gone, `EditorApp` a shell, 131 tests on the harness (`docs/dev/testing.md`'s wave 7b table), `E` in the web DM view opening `editor --web`; benchmarks, new cell parity and the side-by-side page skipped (superseded by `web-dom-client`) | 7a |
| 7c | `web-dom-client` | The course correction: protocol v2 (the component tree and its patches), a web component per kit kind built from real elements, the style subset as CSS in cell units, the harness without cells; the layout engine, the renderer and the cell-parity tests deleted. **Done (2026-11-04, PRs #131 and #132)**: the side-by-side page (`.scratch/web-dom-client/parity.html`) to sign off | 7b |
| 8 | `v3-cutover` | The web becomes the default; the screenshots and the manual come from the web client; the Textual apps, the adapter and the `textual` dependency are deleted; `docs/dev/ui.md` becomes the web's, `test_layout.py`'s rules and CLAUDE.md are updated. Tag `v3.0`. **Done (2026-12-18)**: the parity gate waived by the user (see "Wave 8: the cut-over") | all |

## Rules while it lasts

- **Features keep coming, into presenters.** A screen already on presenters takes new features there, and both front
  ends get them. A screen not yet moved takes them in Textual as today and moves with them.
- **The engine isn't touched** by the migration beyond a hook a presenter needs. Presenters import neither Textual
  nor the web server; `test_layout.py` checks it.
- **Data doesn't change.** Fight folders, chronicles and saves open in either front end, since both drive the same
  `Session`.
- **The parity table** (below) is updated by each change; a screen leaves Textual only when its row is all ticked.
  Kept as the record since the cut-over: the gate was waived by the user, 2026-12-18; the TUI deprecated since
  2026-12-01 (`tui-last`).

| Screen | Presenter | Looks (signed off) | Tests on presenters | Browser smoke | Speed |
|--------|-----------|--------------------|---------------------|---------------|-------|
| start menu | yes (wave 1) | to sign off on the DOM page (`.scratch/web-dom-client/parity.html`; the cell parity it had went with the renderer) | yes (wave 1: the harness; wave 2: the same steps through the web host) | yes (wave 2: keys and a click in Chromium) | start-up met; key to paint: see "Wave 2: the numbers" |
| fight, pickers, slots | the fight screen (wave 4 part 2, FightApp drawn from it in part 3); target list, scene tags, spawn (part 3); the map picker, placement, sides, roster, keys screen, scenario picker and slot screen (part 4) | to sign off on the DOM page (`.scratch/web-dom-client/parity.html`; the cell parity it had went with the renderer) | yes: the tests on the harness, counted per screen (fight 375 to 366 + 13 tui, map picker 10 to 10 + 1, placement 12 to 12 + 1, scenario screens 14 to 12 + 3, free fight 4 to 6 + 1; docs/dev/testing.md) | yes (a turn, and the scenario screens to the fight, in Chromium) | see "Wave 4" |
| campaign, party | the party picker, the campaign screen, a step (web-campaign-tournament) | to sign off on the DOM page (`.scratch/web-dom-client/parity.html`; the cell parity it had went with the renderer) | yes (12 to 14 + 2 tui; docs/dev/testing.md) | yes (a campaign in Chromium) | see "Wave 5" |
| tournament, match | the bracket, a match (web-campaign-tournament) | to sign off on the DOM page (`.scratch/web-dom-client/parity.html`; the cell parity it had went with the renderer) | yes (50 to 50 + 4 tui) | yes (a cup in Chromium) | see "Wave 5" |
| world, place, peace, trade, talk, journal, saves | the world screen, the journal, tend, the trade panel, the count and partner screens, talk, a place's fight, a peaceful place, the save-as name, the Load screen (web-world) | to sign off on the DOM page (`.scratch/web-dom-client/parity.html`; the cell parity it had went with the renderer) | yes (world 19 to 17 + 7 tui, place 38 to 37 + 1, saves 13 to 15 + 0; docs/dev/testing.md) | yes (a walk, two tabs, a quick-save, the Load screen in Chromium) | see "Wave 5b" |
| DM view, DM app | the DM view, the DM menu and form, the DM app on its own server (web-world) | to sign off on the DOM page (`.scratch/web-dom-client/parity.html`; the cell parity it had went with the renderer) | yes (18 to 17 + 2 tui) | yes (through the world's Chromium tests) | see "Wave 5b" |
| editor: records | actions, fighters, creatures (part 4); objects, folders, marks, Move, Export, the JSON tab in CodeMirror (part 5); the old record-half widgets deleted (part 6) | to sign off on the DOM page (`.scratch/web-dom-client/parity.html`; the cell parity it had went with the renderer) | yes (part 6): the record half's tests on the harness (`tests/editor_harness.py`), per file `tui_editor` before to moved + kept: test_editor 84 to 36 + 48, test_editor_records 36 to 29 + 7, test_editor_folders 19 to 12 + 7, test_panel_keys_editor 17 to 10 + 7, test_editor_settings 11 to 9 + 2, area 3 to 3 + 0, attitudes 2 to 1 + 1, money 1 to 1 + 0, size 2 to 2 + 0, trade 2 to 2 + 0, and 5 adapter smoke tests (docs/dev/testing.md) | yes (`tests/test_web_editor.py`, `tests/test_web_editor_code.py`: keys, clicks, a punctuation key, Export, the JSON) | see wave 6 |
| editor: maps, tilesets, scenarios, tournaments, campaigns, worlds | maps and tilesets (wave 7a: the Textual editor draws them from the presenter too) | to sign off on the DOM page (`.scratch/web-dom-client/parity.html`; the cell parity it had went with the renderer) | maps and tilesets: yes, 76 moved, per file `tui_editor` before to moved + kept: test_editor 48 to 34 + 14, test_editor_records 7 to 2 + 5, test_panel_keys_editor 7 to 3 + 4, test_editor_settings 2 to 2 + 0, test_editor_levels 21 to 18 + 3, test_editor_rules 18 to 4 + 14, test_editor_tilesets 11 to 11 + 0, test_editor_rest 3 to 2 + 1, and 4 adapter smoke tests (docs/dev/testing.md); wave 7b's 119 still `tui_editor` | yes (the painter in Chromium: keys, a punctuation key, a click, ctrl+z; 7b part 1: the placer in Chromium, a drag, a comma typed, ctrl+z) | see "Wave 7a: part 2" and "Wave 7b: part 1" |

## Risks

- **Textual's look is its compositor's** (borders, padding, scrollbars, focus and hover) → cell-unit CSS, the theme
  tokens exported, the side-by-side review; differences in a glyph's pixels are accepted, differences in cell
  layout are not.
- **The browser keeps some keys**: `ctrl+w`, `ctrl+t` and `ctrl+n` can't be caught; `F5` (quick-save) and `ctrl+l`
  (load) clash with reload and the address bar but can be caught in a tab → the key audit in wave 2 lists every
  binding, and one the browser won't give up gets a second key, documented. A desktop window (pywebview) on the same
  server stays the fallback.
- **Pulling the logic out of Textual is the bulk of the work** (`query_one`, reactives, `mount` in the area code) → one
  screen at a time, with the adapter keeping the Textual version working throughout.
- **Moving about 1,270 TUI tests** → per screen, counted before and after; `tests/tui.py` and the `tui_*` markers give
  way to the presenter harness and a `web` marker for the Playwright smoke tests.
- **Two toolchains** → Node only for client work, the built bundle committed, the client's tests (Vitest) run
  only when the client changes.
- **The LAN** → bound to localhost by default; `--lan` prints a URL with a token.
- **Python building big views** (the editor's lists, a large map at two characters per cell) → patches and
  incremental views, measured from wave 0.

## After v3.0 (ideas, not changes yet)

- Image tilesets: a tile gains an `image` (sprite) beside its glyph; glyphs stay the fallback.
- Portraits and icons: in the fight's roster sidebar, the party pane, NPC dialogue.
- Real layers: fog of war, the risk heat, the DM's overlays, threat and sight as transparent layers over the tiles.
- Day and night as tilesets: the game's clock (day, night) picks the tileset the world and its places are drawn with,
  reusing the tilesets feature, in place of a UI theme.
- Smooth motion between cells, proportional fonts in the prose panels (narration, briefings, dialogue).

## Wave 0: the verdict (2026-11-03)

`fights-web --replay DIR` (the `web-spike` change) replays a fight folder in the browser as the fight screen draws it.
Measured with `tests/bench_ui.py` on the fixture fight at 160x45 cells, 50 runs, Windows 11 and Playwright's
Chromium, in milliseconds, median / p95:

| | Textual (headless: a floor) | Web viewer |
|---|---|---|
| start-up | 123.5 / 195.9 (to the first write after ready) | 77.8 / 86.0 (navigation to the map's first paint) |
| a step | 46.7 / 64.6 (map cursor move) | 15.4 / 17.1 (key to just after the paint; 14.3 / 15.6 to the start of that frame) |
| an undo step | 158.6 / 224.2 | |
| a resize | | 20.4 / 22.0 |
| server work per step | | 4.7 / 6.3 (`handle()`), 0.05 / 0.12 (the patch's JSON) |

1. Look: **signed off** (2026-11-03) on the side-by-side page (`tests/bench_ui.py --parity --shipped` writes it); one
   note: the text in the HP and stamina bars looks a bit off against the TUI, taken up by `web-shell`.
2. Step speed: **met at one frame**: a key's answer is painted on the next frame (p95 15.6 ms to its start, 17.1 ms
   just after its paint; a 60 Hz frame is 16.7 ms and Chromium aligns input to frames).
3. Start-up: **met** (faster than Textual's).
4. Resize: **met** (p95 22 ms, bar 50).
5. No Node to run it: **met** (a fresh clone, `uv sync`, the committed bundle).

Verdict: **go** (2026-11-03). What the later waves inherit: colours resolved on the
server exactly as Textual draws them (`MONOKAI`, `dim` at 66%), borders drawn as box characters in the font, a cell of
Fira Code's advance by twice that, side colours given out as at the fight's start, one gradient per line for the
backgrounds (no seams), the map's cells cut straight from `map_text()`'s spans. Details: `docs/dev/web.md` and the
change's design.md.

## Wave 2: the numbers (2026-11-03)

`tests/bench_ui.py -n 20 --only start` in the cloud VM (Linux, 4 CPUs, headless Chromium), median / p95 in ms: the
start menu's start-up, Textual 140 / 352 (to the first write after ready) against the web 92 / 381 in Chromium
(navigation to the first paint; 4 / 13 of it the server's); `down` in the New list, Textual 54 / 62 (to its last
write) against the web 15.4 / 23.3 key to paint (13.4 / 22.0 to the start of that frame; the server's share 3.4 /
4.0). Start-up: met (no slower). Key to paint: one frame at the median, past it at p95 on that machine (the spike's
replay, measured there too, read 36 / 52 against its 15 / 17 on Windows: the VM is the slower part); to measure again
on the machine that measured wave 0 before the cut-over. The look: the side-by-side page
(`.scratch/web-shell/parity.html`, made by the change) waits for the user's sign-off.

## Wave 3: the numbers (2026-11-03)

`tests/bench_ui.py -n 20 --map` in the cloud VM (Linux, 4 CPUs, headless Chromium), median / p95 in ms, on the
fixture fight's alley (the replay at entry 3, the map focused): a cursor move, Textual 49 / 64 (to its last write)
against the web 53 / 106 key to paint (the server's handle() 14 / 30); a pan 45 / 59 against 47 / 63 (14 / 33); the
overview's toggle 44 / 125 against 40 / 61 (11 / 22). An animation's painted frames in Chromium: 83 / 100 between
two (Aida's step: one frame of MOVE_STEP, 50 ms, then the after-cells), so the frames hold their time but land on
the VM's display frames late; a `play` is 313 bytes. Key to paint: the web as fast as Textual on that machine,
past the frame's budget at p95 on both (the VM is the slower part, as in wave 2); the server's share is the host
laying out and drawing the whole screen per key. To measure again on the machine of wave 0 before the cut-over. The
look: the side-by-side page (`.scratch/web-mapview/parity.html` and its `pair-N.png`, made by the change) waits for
the user's sign-off.

## Wave 4: in (2026-11-03), part 4's look to sign off

`web-fight` part 1 is in: the kit's `Selector` and `Log` with their parity tests, focus styles, the fight's style
keys, `ctx.copy()` in every host with protocol 1.2's `copy`, and the fight's Textual-free helpers (the setup's, the
scenario screens', the words, the layout, the panel table, the roster's drawing) in `fights.present`. The fight
presenter, `FightApp` on it, the dialogs, the scenario screens, the tests moved to the harness, the fight in the
browser and its numbers are part 2.

Part 2 is in: `FightSetup`, the fight's areas as Textual-free controllers, `FightLogic` (the logic `FightApp` and
`FightPresenter` both are), `FightPresenter` on the web host (its cells equal FightApp's at 160x45, 120x40 and 100x30,
after a jab, with the map focused, the big map, the details, a destination: `tests/test_fight_parity.py`), `fight
--web` with sheets, `--resume` of a fight and a scenario whose slots are given, a Chromium smoke test (a turn, undo,
ctrl+z, `]` on the map, a click on it) and `bench_ui.py --fight`. Left for part 3: the dialogs, the map picker,
placement, the scenario picker and the slot screen on presenters, the menu's fights through a play loop, the tests
moved to the harness and counted.

The numbers (`uv run python tests/bench_ui.py -n 20 --fight`, the cloud VM, median / p95 ms; Textual headless to its
last write, the web host's handle() of the key, Chromium's key to the next paint):

| | Textual | web host | Chromium |
| --- | --- | --- | --- |
| start-up | 334 / 373 | 37 / 47 | 196 / 285 |
| `down` in the list | 86 / 103 | 18 / 26 | 31 / 56 |
| `t` | 90 / 194 | 22 / 36 | 42 / 66 |
| dry run | 57 / 72 | 21 / 31 | 31 / 50 |
| act (a jab) | 135 / 280 | 27 / 240 | 52 / 69 |
| undo | 108 / 163 | 22 / 42 | 51 / 252 |
| an AI turn (result to paint) | 170 / 383 | 24 / 48 | |

The web is faster than headless Textual on every row and its server share for a list move (18 ms median) is under
the map's (30 ms in wave 3), so no region caching yet; key to paint is past the frame's budget (16.7 ms at p95) on
both, as in waves 2 and 3 on this VM. The look: `.scratch/web-fight/parity.html` and its `pair-N.png`, signed off
(2026-11-03).

Part 3 is in: `FightApp` is a `PresenterApp` drawing `FightPresenter` through the adapter (one drawing of the fight
screen), its subclass apps on forwarded state and hooks (`FIGHT_STATE`, `fight_hooks()`); the thirteen fight shots
come out cell for cell as main's; the target list, the scene tags and the add-object screen are presenters in both
front ends, the roster in the browser. Left: the map picker, placement, the sides screen, the scenario picker and the
slot screen as presenters, the tests moved to the harness (none yet), the play loop, the browser parity page of the
new screens.

Part 4 is in: the map picker, placement, the sides screen, the roster dialog and the keys screen are presenters in
both front ends (FightApp draws them through the adapter), the scenario picker and the slot screen too (`ScenarioApp`
a `PresenterApp`, the campaign's and the world's slot screen the same presenter); the fight's tests run on the
presenter harness (`tests/fight_harness.py`; the counts per screen in docs/dev/testing.md, the adapter's few kept in
Textual); `fight --web` plays the start menu's fights, scenarios and fight folders in one tab (`PlayLoop`,
`Program.next()`) and a scenario's slot screen; a Chromium test goes from the menu through the scenario screens to the
fight and back. The look: pairs 16 to 23 of `.scratch/web-fight/parity.html` (the scenario picker, the slots,
placement, the map picker, the sides, the keys, the roster, a fight ended back at the menu), for sign-off.

The numbers again (`-n 20 --fight`, the cloud VM shared with another run, median / p95 ms):

| | Textual | web host | Chromium |
| --- | --- | --- | --- |
| start-up | 385 / 478 | 37 / 41 | 216 / 245 |
| `down` in the list | 66 / 106 | 15 / 21 | 30 / 44 |
| `t` | 57 / 147 | 19 / 31 | 33 / 67 |
| dry run | 46 / 124 | 16 / 24 | 31 / 45 |
| act (a jab) | 75 / 281 | 23 / 40 | 51 / 269 |
| undo | 67 / 157 | 24 / 157 | 50 / 63 |
| an AI turn (result to paint) | 98 / 199 | 23 / 34 | |

The host's share of a key is 15 to 24 ms at the median, under the 30 ms that would call for region caching, so none
was added; key to paint is still past a frame at p95 on this VM, for both front ends.

## Wave 5: the numbers (web-campaign-tournament, 2026-11-04)

`uv run python tests/bench_ui.py -n 10 --campaign-tournament` on this VM (4 CPUs), 160x45, median / p95 in ms:

| Row | Textual (headless, to the last write) | web host (Session) | Chromium (to the paint) |
| --- | --- | --- | --- |
| the bracket's start-up | 192 / 285 | 6.9 / 12.3 | 119 / 171 |
| `a` on the bracket | 8.8 / 12.1 | 5.5 / 7.5 | 27.6 / 29.3 |
| a round robin's start-up | 194 / 215 | 7.0 / 10.8 | 112 / 137 |
| `right` on its matchday | 36.6 / 40.8 | 5.9 / 6.9 | 28.4 / 30.3 |
| Enter on the bracket to the match | 432 / 611 (the match app's start-up) | 23.6 / 38.1 | 79.9 / 374 (to the view's paint) |
| the campaign screen's start-up | 177 / 465 | 6.8 / 8.9 | 118 / 154 |
| Enter to its slot screen | 220 / 524 | 13.7 / 21.5 | 43.3 / 47.3 |

Start-ups are faster than Textual's in the browser. The host's share of a key on the bracket is 6-7 ms at p95, well
under the 30 ms the fight's map takes; the key-to-paint rows in Chromium (28-30 ms at p95) are over the one-frame
budget by the client's two frames (keydown to the frame after the patch), as for the fight's list move. A new screen
(the match, the slot screen) is a whole view: timed to its paint at a frame's grain. No test asserts these.

## Wave 5b: the numbers (web-world, 2026-11-04)

`PLAYWRIGHT_BROWSERS_PATH=/opt/pw-browsers uv run python tests/bench_ui.py -n 10 --world` on this VM (4 CPUs),
160x45, a chronicle of Ashford (Aida Grassi, Pete Rammer), median / p95 in ms; the second pass's run, the first's in
brackets:

| Row | Textual (headless, to the last write) | web host (Session) | Chromium (to the paint) |
| --- | --- | --- | --- |
| the world screen's start-up | 362 / 789 (273 / 514) | 12.5 / 20.7 (13.2 / 21.0) | 211 / 289 (122 / 220) |
| a cursor move (`right`) | 10.8 / 14.5 (10.7 / 15.7) | 6.4 / 10.0 (19.0 / 26.2) | 21.1 / 27.9 (29.8 / 42.7) |
| a move (Enter) | 66.1 / 79.7 (49.6 / 56.1) | 13.2 / 20.7 (13.0 / 21.2) | 30.2 / 34.9 (31.1 / 31.8) |
| the trade panel (`r`) | 228 / 307 (188 / 259) | 16.2 / 25.9 (47.1 / 69.3) | 55.5 / 76.1 (71.6 / 78.9; to the view's paint) |
| `D` (the DM view) | 132 / 348 (98.0 / 180) | 10.8 / 17.3 (17.1 / 27.3) | 33.2 / 40.4 (35.0 / 50.4) |
| a peaceful place's start-up | 439 / 775 (366 / 577) | 40.6 / 47.5 (29.8 / 43.9) | not measured |
| a step in peace (`Y`) | 106 / 427 (97.7 / 106) | 27.1 / 38.6 (21.1 / 29.3) | not measured |

The second pass's fixes: the world screen's view (asked for four times a key) keeps its texts while the chronicle
holds, and draws its map once, the cursor put on it per move (`text.with_cursor()`); a dialog's backdrop blends each
colour once. The host's share of a cursor move fell from 19.0 / 26.2 to 6.4 / 10.0 and of the trade panel from
47.1 / 69.3 to 16.2 / 25.9, under 30 ms at p95. In Chromium the cursor move is 21.1 / 27.9 (a longer run of 55
moves on one page: 17.4 / 31.8 to the paint, 15.7 / 29.4 to the start of that frame): faster than before, but not
under Textual's 14.5 at p95 on this VM. What is left is the wait for the display's frame (a key's answer lands on the
next one: up to 16.7 ms on top of the host's) and the renderer drawing the whole screen again (3 ms of the host's 6);
Textual's number has no frame in it. Only the host's share can still shrink (drawing only the regions that changed);
to measure again on the machine of wave 0. The Textual rows are a busier run of this VM (the same code drew them).
No test asserts these.

## Wave 6: part 5 (web-editor-records, 2026-11-04)

The Textual editor runs on the editor presenter (`EditorApp` a `PresenterApp`, the map-side forms in `Native`
slots); objects, folders, marks, Move, Export and the dialogs are the presenter's; the JSON tab is CodeMirror in the
browser (protocol 1.3's code regions). The record half's `tui_editor` tests were not moved to the harness: they run
on the adapter (design.md's fifth pass). `tui_editor` tests per file now: test_editor 84, test_editor_records 36,
test_editor_levels 21, test_editor_world_placer 21, test_editor_folders 19, test_editor_rules 18,
test_editor_tournaments 18, test_editor_parity 17, test_panel_keys_editor 17, test_editor_settings 11,
test_editor_tilesets 11, the other 17 files 57 (330 in all); harness and web tests of the editor: 38.

`uv run python tests/bench_ui.py -n 5 --editor` on this VM, 200x50, median / p95 in ms:

| Row | Textual (headless, to the last write) | web host (Session) | Chromium (to the paint) |
| --- | --- | --- | --- |
| start-up | 2633 / 3173 | 40.1 / 46.9 | 178 / 356 |
| `down` in the tree onto the next action | 42.4 / 46.6 | 35.5 / 38.5 | 46.9 / 64.8 |
| a character typed into `name` | 67.2 / 609 | 32.8 / 43.3 | |
| `enter` on a closed section | 641 / 965 | 70.3 / 457 | |
| Pete Rammer's sheet opened | 1213 / 1367 | 37.1 / 55.5 | |
| the Form tab to the JSON tab | 477 / 799 | 27.2 / 35.4 | 48.7 / 73.9 (`n`) |

The browser is faster than the Textual editor now on every row; the Textual editor on the adapter is slower than
it was (a new record kind, a section, a tab mount Textual widgets, waiting for them on a timer), and the host's
share of a key is 27-70 ms at the median, over the 30 ms budget for a section and a typed character's p95.

## Wave 6: part 6, the numbers (web-editor-records, 2026-11-04)

The record half's tests are on the harness (105 moved, 72 kept in Textual: the map side's and five adapter smoke
tests), the old record-half widgets are gone. `PLAYWRIGHT_BROWSERS_PATH=/opt/pw-browsers uv run python
tests/bench_ui.py -n 30 --editor` on this VM (4 CPUs), 200x50, median / p95 in ms:

| Row | Textual (headless, to the last write) | web host (Session) | Chromium (to the paint) |
| --- | --- | --- | --- |
| start-up | 4385 / 4817 | 37.3 / 65.3 | 163 / 498 |
| `down` in the tree onto the next action | 53.6 / 80.8 | 20.7 / 35.5 | 29.7 / 46.4 |
| a character typed into `name` | 83.6 / 646 | 20.8 / 28.1 | 29.4 / 47.4 |
| `enter` on a closed section | 1175 / 1379 | 19.4 / 336 | 31.0 / 48.3 |
| Pete Rammer's sheet opened | 1777 / 2053 | 20.5 / 32.1 | |
| the Form tab to the JSON tab | 577 / 1223 | 20.8 / 44.5 | 49.0 / 64.6 (`n`) |

The host's share of a key is now about 20 ms at the median on every row (part 5: 27-70): a layout that starts anew
keeps the heights and the placements of the containers that didn't change (`fights.present.layout`'s `_HEIGHTS` and
`_PLACED`, keyed by `layout_key()`), and the drawing composes each node's colours once and skips what is out of
sight. The section's p95 is its first opening in a fresh session (nothing cached yet); the rest are within a frame
or two. The browser is faster than the Textual editor on every row, and within a frame's grain of the host plus
the client's two frames. No test asserts these.

## Wave 7a: part 1 (web-editor-maps, 2026-11-04)

In: the kit and context pieces of the map side (`Input`'s `max_length`, suggestions and range, an option's tooltip,
a map's owner bindings and `fit`, `Sized`, `scroll_to()`, each with its parity or harness test), the map side's model
out of Textual (`fights.present.editor.maps`, `layers`; re-exported), and maps in the browser: the map form, the
painter, the palette and legend panel, the layer and level bars, the legend dialog, New map, Copy, Delete, Export and
Apply JSON of a map, on the editor presenter (`fights.present.editor.mapform`). Its cells equal the Textual editor's
native map form (`tests/test_editor_maps_parity.py`: Night Alley at 200x50, 160x50 and 120x40, an outline's anchor,
the loft's mezzanine, the legend dialog, New map, a legend field focused). Not in yet: the tileset form, the Textual
editor drawn from the map area (it keeps its native `MapForm`), the 76 tests moved to the harness (counts unchanged:
235 `tui_editor`), `bench_ui.py --editor`'s painter rows, the shots through the presenter. The side-by-side page:
`.scratch/web-editor-maps/parity.html` (pair-1 to pair-5), to sign off.

The web host's share of the painter's keys (`.scratch/web-editor-maps/speed.py`, `Session.handle()`, 200x50, this
VM, median / p95 in ms): the cursor 26.4 / 48.9, a stroke 21.8 / 31.6, an outline's presses 23.4 / 27.2; opening
Night Alley 49.8 (once).

## Wave 7a: part 2 (web-editor-maps, 2026-11-04)

In: the tileset form on the presenter (`fights.present.editor.tileform`), the map and tileset lints and the drawing
tileset on the model, the Textual editor drawing both forms from the presenter (the `map` and `tileset` `Native`
slots and their hooks gone; `ui/editor/maps.py` keeps `FittedMap` for wave 7b's placers), the manual's key reference
and the four map-side recipes through the presenter (the fourteen editor shots equal origin/main's own, ids
normalised), the 76 map and tileset tests on the harness (counts in the parity table above and docs/dev/testing.md),
the tileset's parity (three sizes, a section open, a field, its rename dialog), `bench_ui.py --editor`'s map rows.
The editor's row stays open for wave 7b (scenarios, tournaments, campaigns, worlds, the map picker).

`bench_ui.py --editor -n 5` (fixture data, 200x50, this VM, median / p95 in ms; Textual headless to the last write,
the host a Session's handle(), Chromium key to the next paint):

| Row | Textual | host | Chromium |
| --- | --- | --- | --- |
| opening Night Alley | 1424 / 1563 | 46 / 79 | |
| the painter's cursor | 55 / 86 | 21 / 32 | 24 / 41 |
| a stroke | | 19 / 38 | 30 / 42 |
| an outline's press | 25 / 38 | 22 / 32 | 26 / 43 |
| the tile list's cursor | 97 / 131 | 22 / 34 | 22 / 33 |

The painter's cursor on the host alone (`.scratch/web-editor-maps/speed.py`, nothing else running): 16.5 / 25.4
(part 1: 26.4 / 48.9), after `render.text_cells()` kept its answers and a presenter its size-reporting ids per view.
The web is faster than Textual on every row; key to paint at p95 is not one frame (16.7 ms) in Chromium yet (41 ms on
the painter's cursor). Textual's stroke row had no sample in that run (its strokes painted `#` on `#`: fixed since, the
bench paints a glyph that changes the cell).

## Wave 7b: part 1 (web-editor-scenarios, 2026-11-04)

In: `CodeEditor`'s `soft_wrap` (a wrapping code region, protocol 1.4: the client's lines start where Textual's
soft-wrapped TextArea starts them, held in Chromium), the scenario form's model out of Textual
(`fights.present.editor.scenarios`, which the native form now calls too), and scenarios in the browser: the form,
the briefing, the placer with its keys and drags, the entries and their fields, the difficulty, the pickers, New
scenario, Copy, Delete, Export and Apply JSON (`fights.present.editor.scnform`). Its cells equal the Textual
editor's native scenario form (two forms at three sizes, seven states, the difficulty). Not in yet (part 2):
tournaments, campaigns, worlds and the map picker, the Textual editor drawn from the scenario area (`Native` and the
hooks removed), the 119 map-side `tui_editor` tests moved (counts unchanged: 191 `tui_editor`, the per-file list in
`.scratch/web-editor-scenarios/tui_editor_counts.txt`), the world form's bench row. The side-by-side page:
`.scratch/web-editor-scenarios/parity.html` (pair-1 to pair-7), to sign off.

The speed rows (`bench_ui.py --editor`'s placer and Ashford rows, the host's share): skipped, superseded by
`web-dom-client` (the user, 2026-11-04: the cell renderer is to be replaced by a DOM client).

## Wave 8: the cut-over (v3-cutover, 2026-12-18)

Done. The parity gate (every row of the parity table ticked, the DOM page signed off) was waived by the user,
2026-12-18; the TUI deprecated since 2026-12-01 (`tui-last`), so the rows left "to sign off" above stay as they were,
the record of where each screen stood. Before Textual was removed its behaviours were frozen as syrupy snapshots
(`tests/frozen.py`); the commit before the change is tagged `v2-last`.

In: `fight` and `editor` serve their programs in the browser (`--port`, `--lan`, `--no-browser`; `--web` gone), the
manual's screenshots are PNGs taken in Chromium, the Textual apps, the adapter, `src/fights/ui/`'s package and the
`textual` dependency are deleted (`rich` is declared), one dark theme (no `light` tileset), the `tui_editor` and
`tui_fight` markers gone (the core and `web`), version 3.0.0. The Textual figures in the waves above stay the speed bar.

## Open questions for the spike (closed 2026-11-03)

- The client framework: **Svelte 5** (it held up: no friction, one JS of 45 kB, 18 kB gzipped; Preact not needed).
- The built bundle: **committed** under `src/fights/web/static/`, with a test that its recorded hash matches
  `web/client/src/`.
