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
