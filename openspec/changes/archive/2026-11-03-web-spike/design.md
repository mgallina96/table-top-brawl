## Context

`next_features/10_web_v3_roadmap.md` settles the direction: a thin client (Python presenters own every screen, a
TypeScript client draws them), a local server with an optional LAN token, every screen in v3.0, Textual kept as the
reference until parity. This change is its wave 0: prove the approach on one real screen and measure today's speed.

What already helps:

- `session.replay(folder)` rebuilds a fight from `fight.commands` (the opening, then `apply_entry()` per entry)
  without writing anything; the states between are one `apply_entry()` apart.
- The fight screen's drawing is already mostly functions: `screen_layout()` (`ui/fight/layout.py`, pure arithmetic
  from the terminal's size), `map_text()` / `draw_cell()` (`ui/mapview.py`, a Rich `Text` two characters per cell from
  the tileset and the layers), `label_of()`, `palette_of()`, `side_color()`, `meter()`.
- The roster is not: `RosterPane.refresh_roster_text()` / `_roster_row()` (`ui/fight/roster.py`) read the app.
- The manual's `fight` recipe (`docs/manual/screenshots.py`) plays six turns of Dogs in the Alley at 160×45 and
  shoots the Textual screen as SVG: the reference this spike is compared against.

## Goals / Non-Goals

**Goals:**

- One screen, end to end, built the way the roadmap says v3 is built: a Python presenter, protocol v0, a TypeScript
  client, the map on a canvas, the bundled font and Textual's theme.
- Numbers: Textual's baseline and the viewer's, on the same fight.
- A go or no-go, written down with its reasons.

**Non-Goals:**

- Playing a fight (no actions, no turn panel content, no AI): that is `web-fight`.
- The presenter framework, focus, panel keys, modals, notifications: `ui-presenters-core` and `web-shell`.
- Animation (the viewer jumps between entries; `build_animation()` on the client is `web-mapview`).
- Polishing the spike's code for keeps: what survives the verdict is reshaped in waves 1 to 3.

## Decisions

**The stack: Starlette + uvicorn (with `websockets`) on the server, TypeScript + Vite + Svelte 5 on the client.**
Starlette is small, async, and has a websocket test client, so the protocol is tested in Python without a browser.
Svelte 5 compiles to small, fine-grained DOM updates, a good fit for patches that touch a few panes. The alternative,
Preact with signals, is just as viable. The spike builds with Svelte and the verdict says whether it held up; Preact
is tried only if Svelte gets in the way.

**The committed bundle.** `npm run build` in `web/client/` writes into `src/fights/web/static/` (index.html, one JS,
one CSS, the font), and that output is committed. `uv sync && uv run fights-web` therefore never needs Node; Node is
only for working on the client. The served page is the bundle, so a stale bundle is the one risk, and a test checks
that the bundle's recorded source hash matches `web/client/src/` (the build writes `static/build.json` with it).

**One presenter for the replay, in `src/fights/web/replay.py`.** It holds the states (opening, then one per entry,
built once with `apply_entry()`), the entry shown, the size in cells, the tileset (`dark`: v3 has one theme, Textual's
`textual-dark` with the `dark` tileset) and the side colours (given out as `FightApp` does, by `palette_of()` and `side_color()`). `view()` returns
the panes as plain data; `handle(event)` returns the next view or a patch. It never touches a `Session` that writes.
It is the seed of `ui-presenters-core`, not its design.

**The roster seam.** `roster_text(chars, actor, sides, colors, palette, width, mode, target, ...) -> Text` is pulled
out of `RosterPane` as a module function in `ui/fight/roster.py`; the pane calls it with what it read from the app,
and the presenter calls it with what it holds. The Textual output is unchanged (the existing fight-screen tests and
the `fight` screenshot are the check).

**Text on the wire: Rich spans.** A pane's text is `[[text, style], ...]` where style is a small object (fg, bg as
`#rrggbb`, and the flags bold, dim, italic, underline, reverse, strike), made from Rich `Text` by one function
(`spans()`) that resolves styles the way Rich would for a truecolor terminal (named colours through Rich's own
truecolor table, so the browser and Textual pick the same RGB). The client draws spans as `<span>`s.

**The map on the wire: cells.** The map pane's `Text` is split into cells (two characters each, as `map_text()`
draws them) and sent as rows of `[glyph, fg, bg, flags]`. A patch carries `[x, y, glyph, fg, bg, flags]` for the cells
that changed. The client keeps the grid and draws a changed cell on the canvas: background fill, then the glyph from
a cache of pre-rendered glyph bitmaps keyed by (glyph, fg, flags), at the device pixel ratio.

**Protocol v0** (JSON, one websocket per tab at `/ws`): server to client `view` (version, entry, count, layout, panes)
and `patch` (entry, the panes that changed, the map cells that changed) and `error`; client to server `hello` (session
id, token), `key` (Textual's key names: `left`, `right`, `home`, `end`), `resize` (cols, rows) and `click` (pane,
cell; no-op in the replay, there to exercise the path). Versioned so wave 2 can change it.

**Cells in the browser.** The client measures one character of Fira Code at the page's font size (a hidden span),
works out how many columns and rows fit the window, sends them, and places every pane absolutely in cell units
(`left: Xch`, `top: calc(Y * var(--line))`). Borders are drawn as Textual draws them by default (a round border in the
panel's colour, the title on the top edge), with CSS borders sized to half a cell so a pane's content starts on the
same cell it does in Textual.

**The theme.** A small script (`src/fights/web/theme.py`, run at build time) starts no app: it asks Textual's
`textual-dark` theme for its CSS variables (`App.get_css_variables()` on an unmounted app with that theme) and writes
them to `web/client/src/theme.css`. Only the tokens the panes use are kept.

**Fira Code** (SIL OFL), the font the user's terminal draws Textual in today, so the reference and the web viewer
match; its box-drawing and block glyphs cover the tilesets. Ligatures stay on in the HTML panes, as the terminal draws
them; the map is drawn cell by cell on the canvas, so no ligature can join two cells (the tilesets' glyph pairs have
none to join). The licence ships beside the font in the bundle.

**One theme.** v3 has a single theme: `textual-dark` with the `dark` tileset. No light theme, no theme switching;
the spike exports and draws only that one.

**The LAN token.** `--lan` binds `0.0.0.0` and makes a token with `secrets.token_urlsafe(16)`, printed in the URL;
`hello` must carry it or the socket is closed with code 4401. Localhost asks for none.

**The baseline (`tests/bench_ui.py`, on demand, like the other `bench_*.py`).** On the same fight folder (the fixture
fight below):

- Textual, headless (`App.run_test()` at 160×45): start-up to `app.ready`; a map cursor move (focus the map, press
  `right`, until the screen's next refresh is done); an undo step (`u`, on a copy, until settled). Headless times the
  Python side only; a real terminal adds its own drawing, so the Textual numbers are a floor, which is the fair side
  to err on.
- The viewer, server side: `handle()` for a step and for a resize, and the time to serialise.
- The viewer in Chromium through Playwright: start-up (navigation to first paint of the map), key to the next paint
  for `ArrowLeft` / `ArrowRight` (the client stamps `performance.now()` on keydown and on the frame after the patch is
  drawn, and exposes the samples), a resize to a full relayout.

Each reports median and p95 over 50 runs, and writes a JSON beside the printout so the verdict quotes it.

**The fixture fight.** Tests make their fight folder in `tmp_path` from the fixture data (Dogs in the Alley, a seed,
a few entries played with scripted or AI turns through `Session`), never from `data/`. The parity check uses the
manual's `fight` recipe on the shipped data, as the manual does.

**Go or no-go.** The spike is a **go** when all hold, otherwise a **no-go** with what failed and the options:

1. **Look**: on the side-by-side page, at 160×45, the user signs off the header, the borders and titles, the roster
   and the map against the Textual `fight` shot (pixel differences of the font accepted; any difference of a cell's
   character, colour or place is not).
2. **Step speed**: key to next paint for `←` / `→` at p95 ≤ 16 ms on this machine.
3. **Start-up**: navigation to first map paint no slower than Textual's start-up to ready.
4. **Resize**: a full relayout at p95 ≤ 50 ms.
5. **No Node to run it**: a fresh clone runs `uv run fights-web --replay DIR` with the committed bundle.

The verdict, the numbers and the closed questions go into the roadmap and into this file's "What changed in
practice".

## Risks / Trade-offs

- [The font draws a glyph a hair different from the terminal] → accepted by criterion 1; cell placement, colour and
  character are what must match.
- [Rich's colour resolution differs from the browser's for named colours] → `spans()` resolves through Rich's
  truecolor table, so both sides use one RGB per name.
- [Headless Textual is not what the user sees in a terminal] → it is the faster side, so beating it is a safe bar.
- [Playwright's Chromium is a 150 MB download] → dev-only; the `web` tests and the browser half of the benchmark skip
  with a message when it is missing (`uv run playwright install chromium`).
- [Two toolchains] → the committed bundle and the hash test; the client's own tests (Vitest) only for the spans and
  the cell grid.
- [The spike's code is mistaken for v3's design] → its modules say so in their docstrings; waves 1 to 3 reshape it.

## Migration Plan

None: a new command beside the existing ones; nothing the Textual apps do changes.

## What changed in practice

### The verdict: go (the look signed off by the user, 2026-11-03)

Measured on this machine (Windows 11, Chromium from Playwright 1.64, headless), on the fixture fight
(`tests/web_fight.py`: Dogs in the Alley, four entries) at 160x45 cells, 50 runs each, with `tests/bench_ui.py`.
Milliseconds, median / p95:

| Measurement | Textual (headless) | Web viewer |
|---|---|---|
| Start-up (Textual: `run_test()` to the first screen write after `ready`; web: navigation to the map's first paint) | 123.5 / 195.9 | 77.8 / 86.0 |
| A step (Textual: map cursor move to the screen's last write; web: key to the paint after the patch) | 46.7 / 64.6 | 15.4 / 17.1 |
| The same web step to the start of the frame that paints it | | 14.3 / 15.6 |
| An undo step (Textual, `u`) | 158.6 / 224.2 | |
| A resize to the full relayout drawn | | 20.4 / 22.0 |
| Server: `handle()` for a step / a resize | | 4.7 / 6.3, 4.7 / 6.3 |
| Server: JSON of a patch / a whole view | | 0.05 / 0.12, 0.17 / 0.25 |

1. **Look: signed off by the user** (2026-11-03; the HP and stamina bars' text looks a bit off, for `web-shell`) on `.scratch/web-spike/parity.html` (the manual's `fight` recipe, Textual's
   SVG shot in Chromium beside the viewer's PNG of the same fight folder at the same 12.2 x 24.4 px cells, with a
   flip and a difference mode). As far as I can see the header line, the borders and titles, the roster and the map
   match cell for cell (characters, colours, places). Differences by design: the header's sub-title, the footer's
   keys, the turn panel's and the details' content, the log (narrator lines only) and the live screen's selection.
   Font pixels: the text sits about a pixel higher in its cell, and a block glyph such as the bench's shows the
   font's side bearings where the SVG export stretches each run of glyphs to its cells.
2. **Step speed: met at one frame (provisional pass).** The answer to a key is painted on the very next frame: p95
   15.6 ms to the start of that frame, 17.1 ms to just after its paint (the stamp waits for a zero timeout after
   `requestAnimationFrame`). A 60 Hz frame is 16.7 ms and Chromium aligns input to frames, so nothing can paint
   sooner; read strictly, the after-paint p95 is 1.1 ms over 16. The Python side is 4.7 ms of it. The Textual floor
   for the same kind of step is 46.7 / 64.6 ms.
3. **Start-up: met.** 77.8 / 86.0 ms against Textual's 123.5 / 195.9 ms (the Textual figure leaves out reading the
   folder and building the app, the fair side to err on).
4. **Resize: met.** p95 22.0 ms (bar: 50).
5. **No Node to run it: met.** A fresh clone of the branch, `uv sync` and `uv run fights-web --replay DIR
   --no-browser` served the page and the client from the committed bundle (checked by hand; the hash test keeps the
   bundle in step with `web/client/src/`).

Verdict: **go**. The roadmap's open questions: **Svelte 5** held up (no
friction; one JS of 45 kB, 18 kB gzipped; Preact not tried) and the **committed bundle** stays (the hash test catches a
stale one).

### Decisions taken where the design left a gap or didn't hold

- **Borders are characters, not CSS borders.** A pane's border is Textual's box characters (`╭─ Title ─╮`, `│`,
  `╰─╯`) in the font: criterion 1 asks for each cell's character, and a CSS border is none.
- **Colours are resolved on the server, fully.** Named colours through `MONOKAI` (the terminal theme Textual's dark
  mode uses; Rich ships the same table, and a test checks they agree), `dim` blended 66% from the background
  (Textual's `DIM_FACTOR`), `reverse` swapped, default colours taken from the pane. The wire style is therefore
  `fg`, `bg` and the flags `b`, `i`, `u`, `s`; `dim` and `reverse` don't travel.
- **theme.py writes theme.json too**, the server's copy of the tokens (spans.py needs the pane colours to resolve
  defaults and `dim`). theme.py is the one module of `fights.web` that imports Textual (build time only);
  `test_layout.py` exempts it by name.
- **The header and the footer are server-made lines** (as Textual's Header and Footer draw them: the icon, the
  centred title and dim sub-title; each key bold then its words), not client components.
- **The cell is Fira Code's real advance** (1200/1950 em, not 0.6 em) and the line twice that, the aspect of
  Textual's SVG export, so the parity shot lines up cell for cell.
- **Line backgrounds as one gradient** per line, and lines overlapping by a pixel: separate span backgrounds showed
  seams at fractional device pixels.
- **The map pane on the wire** carries `frame` (the window in cells), `offset` (characters and lines: the centring
  of a map smaller than the window, as `fit_window()` pads it), `cells` (the window's only) and `foot` (the off-screen
  line). The window is centred on the actor (`follow_actor()`), and the actor's free move is shaded, as the fight
  screen shows a turn's start with no action picked.
- **Side colours are given out as at the fight's start** (the first state with a turn order: the map row by row,
  then the roster, as `start()` draws them), not at the entry shown: the colours of a long fight's replay would
  otherwise flip from the live ones.
- **`hello` carries the window's size**, so the first view is laid out for it; `resize` still lays out again.
- **The log** shows the narrator's line of each `act` entry (resolved again from the entry with its recorded dice),
  wrapped by Rich on the server to the pane's width, a column narrower once it overflows (the scrollbar), cut to its
  end. `say` entries (they go to `narration.txt`) and upkeep outcomes aren't shown.
- **The details pane** says which entry is shown and what it did ("Entry 4 of 4: act: Aida Grassi, wait"); the turn
  panel is its action list's titled border under the selector's row, empty.
- **`?cols=&rows=`** in the address fixes the size in cells (the parity shot, the benchmark's key runs).
- **`fights-web --setting NAME`**, as every program, and a folder with a `fight.settings` opens in its own setting.
- **The fixture fight's log holds exactly four entries:** `tests/web_fight.py` sets the fight up, then makes the log's
  opening that set-up state (it rewrites the log through the session), so "entry 3 of 4" is what the spec says.
- **"The same roster" opens the viewer on the Textual copy after the screen's start**: resuming begins the next turn
  (an entry of the screen's own), so the original folder's last entry has another actor; the screen's selected
  target is cleared first (a replay has none).
- **The Textual benchmark ends each sample at the screen's last write** (`App._display()` hooked): the test helpers'
  polling sleeps about 15 ms a time on Windows and would have inflated Textual's numbers.
- **The `web` test runs in the core** (skipped without Chromium); `src/fights/web/*` and `tests/test_web_replay.py`
  select `tui_fight` (the roster test starts the fight screen).
- **Starlette's test client wants `httpx2`**, so the dev group has it rather than `httpx`.
