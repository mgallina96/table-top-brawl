## Context

The presenters (`fights.present`, waves 1 to 7) describe every screen as a tree of kit components (`kit.py`: `Root`,
`Row`, `Column`, `Grid`, `Pane`, `Static`, `Selector`, `Log`, `Button`, `OptionList`, `SelectionList`, `Input`,
`Select`, `Checkbox`, `Tree`, `Tabs`, `Switcher`, `Collapsible`, `CodeEditor`, `Header`, `Footer`, `Map`, `MapCells`),
each with an id, a style in a subset of Textual CSS (`STYLE_KEYS`), classes, parts (`PART_KEYS`), a tooltip, a focus
style and `report_size`. Their `handle()` takes keys, clicks, typing, sizes, timers and workers. Two hosts run them:
the Textual adapter (`ui/presenter_host.py`), which builds Textual widgets from the tree, and the web host
(`web/host.py`), which today lays the tree out in cells (`present/layout.py`), draws it into a character grid
(`present/render.py`), cuts the grid into regions of rows and sends those rows to a Svelte client that paints them as
lines of spans (`Region.svelte`, `text.ts`), the map on a canvas (`grid.ts`), the JSON tab in CodeMirror over its
region (`code.ts`). The client knows nothing of components; a click is a cell the host hit-tests against its layout.

That is the terminal emulation the roadmap ruled out. The tree is already the right interface: this change sends it to
the browser and lets the DOM build, lay out and draw it.

Constraints kept: the thin client (every bit of screen logic stays in the presenters), keys routed by
`fights.present.keys` (bindings, panel keys, focus, Esc), the one theme (`textual-dark`, `theme.json` and
`web/client/src/theme.css`), Fira Code, the committed bundle (no Node to run), the Textual adapter untouched until the
cut-over, the engine untouched.

## Goals / Non-Goals

**Goals:**

- The browser receives the component tree and renders each component as real HTML elements, styled by CSS made from
  the style subset, in the theme's colours and Fira Code, so each screen looks and behaves like its Textual twin.
- The browser's own behaviour where it is the same as Textual's or better: typing and the caret in fields, scrolling
  and scrollbars, hover, text selection and copy, tooltips; clicks by component.
- The server stops laying out and drawing: `layout.py`, `render.py`, the region cutting and the cell-parity tests go.
- Every screen of every program works in the browser after the change (the start menu, the replay viewer, fights and
  their pickers, scenarios and slots, campaigns, tournaments, the world and its places, the DM app, the editor).

**Non-Goals:**

- Cell-for-cell equality with Textual. The look is judged by eye on a side-by-side page; the structure and the words
  by DOM tests.
- Benchmarks, speed budgets or timing tests (the user, 2026-11-04). The design avoids obvious costs (patches by
  subtree, the map's cell diffs, Svelte's fine-grained updates); measuring is for later, on demand.
- New features, images, layers, a light theme, proportional fonts (v3.x, after the cut-over).
- Changing a presenter's view or logic, except the pick preview's size (D7).
- Deleting Textual (that is `v3-cutover`).

## Decisions

### D1. Protocol v2: the tree, patched by id

`view` carries the top screen's tree, and the screens beneath when the top one is modal (a dialog is drawn over the
screen it was pushed on, as now): per node `k` (its kind), `id`, `style`, `classes`, `parts`, `focus_style`,
`tooltip`, its own fields (a button's `label` and `variant`, a list's `options` and `highlighted`, a field's `value`,
`placeholder`, `type`, `max_length`, `suggestions`, `valid_range`, a tree's nodes and cursor, a map's cells, ...) and
`c`, its children. Rich `Text` goes as lines of spans `[text, {fg, bg, b, i, u, s, d, r}]` with named colours resolved
through `MONOKAI` on the server as today (`spans.py`), `dim` and `reverse` left to the client (D4). A node without an
id gets one from its parent's and its place (`parent/2`), so every node has a key. Besides the tree: `focus` (the
focused id), `toasts`, the message line, `scroll` requests (D6) and the `play`, `copy`, `exit` and `error` messages
as now.

After an event the host serialises the new tree and diffs it against the last one sent: a node whose own fields
changed is sent as `set` (its id and the changed fields), a node whose children changed in number, kind or id order
is sent whole as `replace`, an unchanged node not at all. A new screen (push, pop) or a reconnect is a whole `view`.

*Why not send the whole tree each time and let Svelte diff:* the editor's tree and forms are thousands of nodes; a
subtree patch keeps a key press to a few hundred bytes. *Why not JSON Patch:* the id-keyed form lets the client find
the node without walking paths, and matches how the kit already finds components (`kit.find(root, id)`).

The client keeps the tree as Svelte 5 `$state` keyed by id; a patch mutates the node in place, so only the elements
reading the changed fields update.

### D2. A Svelte component per kit kind

`web/client/src/kit/`: `Node.svelte` dispatches on `k` to `Container` (Root, Row, Column, Grid), `Pane`, `Static`
(and `Selector`), `Log`, `Button`, `OptionList` (and `SelectionList`), `Input`, `Select`, `Checkbox`, `Tree`, `Tabs`,
`Switcher`, `Collapsible`, `CodeEditor`, `Header`, `Footer`, `Map`. Each is made of ordinary elements (`<button>`,
`<input>`, `<ul>`/`<li>`, `<div>`s, `<canvas>`) with the class names of its Textual widget (`option-list--option`,
`-highlight`, `tree--cursor`, ...) so `kit.css` can mirror Textual's default CSS for `textual-dark` rule by rule: the
same backgrounds, colours, focus and hover looks, borders, padding, the tab underline, the tree's guides and arrows,
a checkbox's `▐X▌`, a select's `▼`. Textual draws some of these as characters (a tree's guides, a checkbox's button, a
select's arrow, the footer's key labels): the client draws the same characters, in the font, inside the elements.

### D3. The style subset as CSS (`style.ts`)

One cell is `var(--cell)` wide (Fira Code's `1ch`) and `var(--line)` high, as today. `style.ts` turns a component's
style into inline CSS:

- `width` / `height` N → N cells or lines; `fr` → `flex: N 1 0` in the parent's direction (a `Grid`'s columns →
  `grid-template-columns` in `fr`); `%` → `%`; `auto` → `auto` (fit content); `min-*` / `max-*` the same way.
- `margin` / `padding` (1, 2 or 4 values) in cells and lines; Textual's margins between siblings collapse to the
  larger, so the client applies the larger of two touching vertical margins (a `gap` cannot express it per pair).
- `layout: horizontal | vertical | grid`, `Row` and `Column` → `flex-direction`; `grid-size`, `grid-gutter` →
  `grid-template-*`, `gap`.
- `dock: top | bottom | left | right` → the docked child placed at that edge, the rest laid out in what is left
  (the container becomes a CSS grid with named areas when it has docked children).
- `align` (horizontal, vertical) → `justify-content` / `align-items` of the container; `content-align` and
  `text-align` → the text's alignment; `display: none` → not rendered.
- `border` / `border-top` with Textual's kinds (`round`, `solid`, `tall`, `heavy`, `double`, `blank`, `none`) and
  a colour: a border takes one cell on each side as Textual's does, its line drawn at the middle of that cell
  (`round` with rounded corners, `tall` and `heavy` thicker), so a bordered box has the same outer size in cells.
  A pane's title (with its panel key) and subtitle sit in the top and bottom edge, a cell in from the corner, on the
  border's background, as Textual's border titles.
- `color`, `background`, `background-tint` → theme variables (`$primary` → `var(--primary)`) and `color-mix()` for
  alpha and tints; `text-style` → weight, style, decoration; `text-wrap: nowrap` and `text-overflow` → `white-space`
  and `text-overflow`; `scrollbar-size-vertical` and `scrollbar-gutter` → the scrollbar's width in cells and
  `scrollbar-gutter`.
- `focus_style` → applied while the component (or, for a pane, anything inside it) has the server's focus;
  `parts` → the part's element (`placeholder`, a select's `label` / `arrow` / `overlay` / `current`, a checkbox's
  `button` / `label`, a collapsible's `contents`).

An unknown key can't happen (`check_style()` refuses it on the server); `style.ts` has a branch for each of
`STYLE_KEYS` and a Vitest case for each.

### D4. Colours: the client composes what the renderer composed

The renderer resolved `dim`, `reverse`, `auto` colours, tints and a dialog's backdrop by knowing each cell's
background. The DOM knows it too: each element that sets a background also sets `--bg` to it, inherited below, so a
dim span is `color-mix(in srgb, <fg> 66%, var(--bg))`, a reverse span swaps its colours against `--bg`, `auto` picks
the theme's light or dark text by the background's luminance as Textual's contrast rule does (resolved in
`style.ts` from `theme.json`'s values, since CSS can't read a variable's luminance), and a modal's backdrop is a layer
of `$background` at 60% over the screens beneath. Spans of a map stay resolved on the server (the canvas paints RGB).

### D5. Focus, keys and typing

The server owns the focus (`presenter.focused`). The client marks the focused element (`.-focus`) and its ancestors
(`.-focus-within`, for a pane's focus border), and gives the DOM focus to it when it is an `<input>` or a code
editor, else to the page. `keydown` goes as today (`key` under Textual's names, printable characters as `text`;
`input.ts`'s names, `KEPT` and `GUARDED` unchanged) with these exceptions while a field has the DOM focus: printable
characters, Backspace, Delete, `left`, `right`, `home`, `end`, the selection keys and the clipboard keys are the
field's own (the browser edits the value); every other key (Enter, Esc, Tab, `up`, `down`, `ctrl+*` bindings, function
keys) goes to the server as a key. An edit sends `input` (the field's id, the version it edited, the new value and the
caret), and the host sets the value as `Session.edit()` does today (`Changed` to the presenter, `max_length`,
`type: integer` and `valid_range` applied as Textual's `Input` applies them); a value from the presenter raises the
version and replaces the field's, an `input` of an older version is dropped (the code editor's rule, protocol 1.3).
A field's suggestion is shown as Textual's suggester shows it (the rest of the word dimmed after the caret, `right` at
the end accepts it), from the component's `suggestions`.

*Why typing is local:* a round trip per character made the field lag and forced the server to own the caret; the
`<input>` gives the platform's editing (selection, IME, paste, undo) for free, and the presenter still sees every
value.

### D6. The mouse, scrolling and selection

- A click on a component sends `click` with its id (and the option's index for a list, a tree node's id for a tree,
  a tab's id for tabs); the host calls `behave.click()` as today. A footer key is a `key`. A press and release on
  different components is not a click (Textual's rule, kept by the client).
- Hover is CSS (`:hover` with Textual's hover colours). Tooltips are the client's: after Textual's delay (0.5 s)
  under the mouse, at most 40 cells wide, on `$panel`, from the component's or the option's `tooltip`.
- Scrolling is the element's: the wheel and the scrollbars scroll natively (a list's highlight doesn't move, as in
  Textual). The client scrolls a list to keep its highlighted option in view and the focused element into view, as
  Textual does; `ctx.scroll_to(id, top)` sends `scroll`, and the client calls `scrollIntoView()` (start when `top`,
  nearest otherwise).
- On a map, the client sends where the mouse is on the map's text (`map`: the map's id, the action, the column and
  row in characters from the text's corner, the button, the modifiers; a wheel turn too, since a map's wheel pans its
  window instead of scrolling); the host turns the position into a map cell as `MapView.cell_at()` does today (the
  offset of padding and rulers, two characters a cell, `overview_cell()`), so the presenters get the map events they
  get now. The map's hover tooltip stays the presenter's (`describe_cell()`), sent in the map node.
- Text in a static or a log can be selected with the mouse and copied with the browser's own copy. `ctrl+c` goes to
  the server only when the page has no selection (the fight log's copy binding keeps working).

### D7. Sizes from the browser

The client sends the window's size in cells on connect and on resize (`resize`, as today), and a `ResizeObserver` on
every node with `report_size`, every option list, tree and log (their page: the shown height in lines) and every map
(its window in cells) sends `sizes` `{id: [w, h]}` in cells when they change, batched per frame. The host gives each
change to the presenter as `Sized` (the existing event) and keeps the page per id for `pageup` / `pagedown`. The pick
preview (`fights.present.fight.screens`, the one presenter that laid a view out itself to size its preview) asks for
its pane's size with `report_size` instead. Until a size arrives, a presenter draws with its defaults, as on the
first frame in Textual.

### D8. Dialogs, toasts, the keys screen

A modal screen is rendered over the screens beneath it, under its backdrop, with its `Root`'s `align` placing the
dialog. Toasts come in the view (text, severity, id); the server keeps their timeouts as now (`TOAST_TIMEOUT`); the
client draws Textual's toast rack (bottom right, a severity colour bar, `$panel`). The header, footer and keys screen
are components like any other.

### D9. What goes, what stays

Go: `fights.present.layout`, `fights.present.render`, the host's `draw()`, `regions()`, `lines()`, `hit()`,
`follow_highlights()`, the grid diffs and `under_canvas()` / `under_code()`; `spans.cells()` for anything but maps;
the client's `Region.svelte`, `text.ts`'s line painting and its cell hit-testing; `tests/parity.py` and the cell-parity
tests; the `exact` class's per-glyph cell placement (a span keeps ligatures and contextual alternates off where the
class `exact` is set, which is all the roster's bars need).

Stay: `spans.py`'s colour resolution, `grid.ts` (the canvas and its glyph cache), `player.ts` (`play`), `code.ts`
(CodeMirror, now mounted in the `CodeEditor` component: no region offsets, wrapping by CSS width), `clipboard.ts`,
`input.ts`'s key names, `timing.ts`'s hooks (kept for later measuring, not asserted), the server, sessions, LAN token
and watch code.

A few names the Textual side reads move to `fights.present.style`: `PANE_STYLE`, `PANE_FOCUS_BORDER`,
`SCROLLBAR_SIZE`, `as_text()`, `TOAST_TIMEOUT`.

### D10. The harness without cells

`tests/present.py` keeps its context and clock and drops the layout: `click(id, option)` and `click_node(id, node)`,
`map_mouse(id, action, x, y, **mods)` in map cells, `report(id, w, h)` (a `Sized` as the browser would send it),
`page` from `report()` or a default of 10. `rect()`, `click_at()`, `mouse_down/up/move()` at screen cells and
`look()` go; the tests that used them (about sixty uses in thirteen files, among them `tests/fight_harness.py`, `editor_harness.py`,
`map_fixture.py` and the `test_kit_*`, `test_web_*` files) are rewritten on ids, map cells and the presenters' state,
keeping their names. The fight screen's tests that read where things are (`screen_layout()`) keep reading
`screen_layout()`.

### D11. How the look is judged

- DOM tests in Chromium (`web` marker, Playwright, `tests/web_browser.py`): per screen, the elements a player would
  name are there with their words (each pane's title with its key, the focused pane's border colour, the highlighted
  option, a field's value, the footer's keys), read from the DOM; and the behaviour through real key presses and
  clicks.
- A side-by-side page, `.scratch/web-dom-client/parity.html`: for each of the manual's screenshot recipes
  (`docs/manual/screenshots.py`, the Textual SVG as committed) the browser's PNG of the same recipe at the same size
  in cells, on the same fixtures and seed, beside it. The user signs it off; differences of pixels or of a fraction of
  a cell are accepted, a missing or moved pane, a different word, colour, glyph or key is not.
- The presenters' tests are unchanged (the behaviour is theirs).

### D12. Order of work

One change, one implementer; it may land in parts (a PR each), every part leaving `fight --web` and `editor --web`
working: (1) protocol v2 and the client's kit for every kind, every program served through it, the cell path deleted
from the host; (2) the harness and the tests off cells, `layout.py`, `render.py` and the parity tests deleted; (3)
the DOM tests per screen, the side-by-side page, the docs, the roadmap and `v3-cutover`'s artifacts.

## Risks / Trade-offs

- [Flexbox is not Textual's arrangement: an `fr` with a minimum, an `auto` height in a scroll pane or a dock can come
  out a cell or two off] → `style.ts` follows Textual's rules where CSS differs (margins collapsing, `fr` minimums as
  `min-*`, docks as grid areas), and the side-by-side page shows what is left; the sign-off decides.
- [A field edited in the browser while the presenter changes it] → versions, as the code editor's; an older edit is
  dropped, and the field shows the presenter's value.
- [Selection and copy were the server's in the fight log] → native selection; `ctrl+c` to the server only without a
  selection; the log's copy test rewritten on the DOM.
- [Losing the cell-parity tests leaves the Textual adapter's look unguarded] → the adapter is untouched and the
  manual's Textual shots still regenerate equal; it is deleted at the cut-over anyway.
- [Big rewrite of the client] → the kit is generic: once the twenty-odd components render, every screen does; the
  per-screen DOM tests find the gaps.

## Migration Plan

Protocol v2 replaces v1 in one step (the bundle and the server ship together; a stale tab reloads on the version
mismatch). Nothing on disk changes. `v3-cutover`'s gate reads the new parity table (DOM tests and the signed-off
side-by-side page in place of cell parity).

## Open Questions

None blocking. Left to the implementer, recorded in this file's "What changed in practice": the exact CSS for each
border kind, the toast rack's geometry, and any presenter style that needs a CSS special case.

## What changed in practice

Decisions taken while implementing, each the option closest to the design above.

- **Two PRs, not three (D12).** Parts 1 and 2 landed together: once the host sent trees, every test that read
  regions failed, and the cell-parity files drove the renderer through the host, so a part 1 alone would have left
  the tree red. The first PR holds protocol v2, the client, the harness without cells, the deletions and the
  per-screen DOM tests (`tests/test_web_client.py`); the second the side-by-side page, the roadmap, `v3-cutover`'s
  artifacts and the manual's lines. Each leaves `fight --web` and `editor --web` working.
- **Colours are worked out in the client, as concrete colours (D4).** `colour.ts` composes over the opaque
  background beneath every element (its ink) from the client's copy of the theme's variables (`theme.json`, written
  by `fights.web.theme` beside `theme.css`), so a tint, an alpha, `auto` and a dim span come out as Textual's
  arithmetic does, truncation included; CSS gets hex values, not `var()` and `color-mix()`. The one translucent
  colour is a dialog's backdrop. `theme.css` now carries every colour variable, for `kit.css`'s hover rules.
- **Textual's default CSS is a table in `style.ts`** (`DEFAULTS`, `PARTS`), the one the layout engine held, and the
  pseudo-class rules are `rulesOf()` (the renderer's `effective_rules()`).
- **The border kinds in CSS** (`border.ts`): `round`, `solid`, `heavy`, `double` a line through the middle of the edge
  cells (rounded when all four are round); `tall` an eighth-line at the top and bottom, a quarter-cell bar on each
  side with the widget's background stopping three quarters into the side cells; `thick`, `outer`, `hkey`, `vkey`
  the part of the cell their block characters fill. A title starts two cells in (the corner, one line, then
  " Title (k) "), as Textual's `render_row()` places it.
- **The toast rack**: bottom right, two cells in (the rack's scrollbar) and a line up, 60 cells or half the window,
  a half-cell severity bar, `$panel-lighten-1`, a line between toasts.
- **Hover**: CSS for options and footer keys; a button's hover is its component's (mouse enter and leave), since its
  edges' colours change and they are drawn by its border pieces.
- **A tick box is `[x]` / `[ ]`** (the editor's `Tick`, as the renderer drew it), not Textual's `▐X▌` (D2 named the
  latter; the app never shows it).
- **Arrangement where CSS differs from Textual** (D3): an `auto` height holding a fraction fills what its parent
  leaves (`grows()`); a fraction, or no size, across a flex parent stretches even in a centred container (Textual
  centres the group, CSS each child: a stretched child keeps its width); touching margins collapse in both layouts.
- **The log's selection** (D6): native, and a selection in a selectable log is reported to the server (`select`,
  a TextSelected) so the fight's ctrl+c still copies it and says "Copied" (web-fight's "The log's selection"); any
  other selection is the browser's to copy.
- **Keys before the focus arrives**: keys typed between a server's focus move into a field and the patch that brings
  it go as `text`; the server types them and raises the field's version (`field_edit()` without a version), so the
  field shows them. Browser tests wait for the field's `<input>` to hold the focus before typing.
- **Sizes are measured from the box's fractional size** less its scrollbar: `clientHeight` is whole pixels and a
  twelve-line map pane came out eleven.
- **A Rich text's own style** (a `Text(..., style=...)`) is put under each span (`spans.text_lines()`): Rich's
  `Text.render()` leaves it out, and a dim or coloured Static lost its look.
- **The footer's keys and the header's titles are worked out on the server** (`tree.footer_bindings()`,
  `header_titles()`), as the renderer did; the client draws them.
- **The pick preview** (D7) guesses its size before one is reported from the dialog's arithmetic (95% by 90% less
  its border, the list and the pane), then takes the reported one (`MapPick.preview_size()`).
- **The harness** (D10): `look()` stays (it is the watched files, not a drawing). The Textual-shaped test views
  (`tests/fight_harness.py`) read a pane's size from its style's cells and the shares its siblings' cells leave
  (`styled_size()`), never from a layout; a few harness tests that read Textual's regions (positions, a scroll
  offset, a list filling its pane) were cut to what the presenter decides (the structure, the shown panes); the
  log-scroll parity tests went with the client taking scrolling over.
- **Scenario wording against the presenters** (the tests follow the presenters, the behaviour being theirs):
  "A warning toast": Resume with nothing saved says so on the home's message line, not in a toast, so the toast
  tested is New tournament's "not in the web version yet" warning. "One field changed": the New list's move also
  changes the details' text the presenter writes for the option, so the patch is the list's `set` of `hl` and the
  details' text, nothing else. "A page down": Textual's tree pages its height less one line (`behave`'s rule, held
  to Textual by `tests/test_presenters.py`), so a 12-line tree moves 11 nodes. "A side suggested": the fixture
  scenario's sides (`players`), not heroes and thugs. "A zone dragged on the placer": the existing Chromium test of
  the placer drags (4, 1) to (6, 3).
- **The side-by-side tool** is `tests/web_side_by_side.py` (tracked, a tool with no test), writing
  `.scratch/web-dom-client/parity.html` and a PNG per recipe: it runs each recipe as the manual's tool does and, at
  the shot, hands the presenters on the app's screens to a web `Session`, so both pictures are the same state.
- **Removed beside the listed files**: `test_the_editors_rows` (a benchmark row), the layout cache's test
  (`test_the_layout_is_kept_while_nothing_moves`), the renderer's tests in `test_kit_*.py`, `tests/test_map_parity.py` whole (its
  Textual half was the parity's reference only). `tests/menu_runs.py` keeps the saved-runs helpers `parity.py` had.
- In passing: `fights.editor` no longer re-exports `FittedMap` (nothing imports it from there); the class stays, the
  specs and `docs/dev/scenarios.md` name it.
