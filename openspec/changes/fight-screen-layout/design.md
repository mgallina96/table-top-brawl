## Context

- **`compose()`** today: `Header`; `#main` (Horizontal) with `#left` (1fr: `#status` DataTable, `#panes` Horizontal
  with `#targets`, `#actions`, `#pool`, `#compel` OptionLists and the details when folded, `#controls` with `#env`
  Input and `#act`/`#dry` Buttons, `#log` SelectableLog) and `#right` (`#map` MapView, `#strip`, `#stripnote`, the
  details when beside the map); `Footer`.
- **Sizes:** `WINDOWS = ((140, 40, 24, 16), (0, 0, 16, 12))`, `window_size()`, `fit_map()` sets `#right`/`#map` sizes
  and moves the details (`side_details()`: map shown, `w >= NARROW` (100), `h >= SIDE_MIN_ROWS` (30));
  `fit_window()` fits the map's `Viewport` to the pane (`view.frame`, `view.budget`, `view.pad`); `fit_log()` keeps
  `LOG_ROWS` (16) while the panes keep `PANES_MIN` (10), down to `LOG_MIN` (6).
- **The status table** (`refresh_status()`): columns "", Name, HP, Stamina, Conditions, Holding, "Range to actor @
  cell"; with more than `BIG_FIGHT` (12) fighters the actor first then `status_order()` (`v`); as tall as its rows, at
  most a third of the height.
- **Scene tags:** `#env` Input; `e` focuses it; the value is read where the scene's tags are needed and saved in
  `fight.settings`.
- **The expanded map** (`M`, `-expanded`): `#left` and the details hidden, `#right` and `#map` 1fr × 1fr, the strip.

## Goals / Non-Goals

**Goals:**
- The map gets the room; no panel is mostly empty in an ordinary fight.
- Fixed shares: a panel's size depends on the terminal, not on how many rows its content has (the roster and targets
  excepted, which shrink to their rows so the action list gets the rest).
- Everything that was reachable stays reachable (keys unchanged except `e` and the new `h`).

**Non-Goals:**
- Changing what the panes show beyond the roster's columns, the folding and the details' additions.
- The editor's layout.
- Themes, colours, tiles.

## Decisions

### 1. The tree

```
Header (sub-title: round, turn, actor, map, scenario, AI delay … as today)
#main (Horizontal)
  #side (Vertical, SIDE_SHARE of the width, clamped SIDE_MIN..SIDE_MAX columns)
    #status (DataTable: the roster; as tall as its rows, at most ROSTER_SHARE of #side's height)
    #turn (Vertical, 1fr; border title "Turn  x act  d dry")
      #targets (OptionList, as tall as its rows, at most TARGET_ROWS)
      #actions (OptionList, 1fr)
      #pool, #compel (OptionLists, display only when the highlighted action needs them, at most 6 rows each)
      #controls (Horizontal, 1 row: compact #act and #dry buttons)
    (#detailbox here when the details are folded)
  #right (Vertical, 1fr)
    #map (MapView, 1fr)
    #strip, #stripnote (only under -expanded, as today)
    #detailbox (VerticalScroll, DETAIL_SHARE of #right's height, at least DETAIL_MIN rows)
#log (SelectableLog, full width, LOG_SHARE of the height, LOG_MIN..LOG_MAX rows)
Footer
```

- **Constants:** `SIDE_SHARE` 32%, `SIDE_MIN` 36, `SIDE_MAX` 56 columns; `ROSTER_SHARE` 40%; `TARGET_ROWS` 6;
  `DETAIL_SHARE` 30%, `DETAIL_MIN` 6; `LOG_SHARE` 25%, `LOG_MIN` 6, `LOG_MAX` 16. Shares are of the space between header and
  footer, rounded to the nearest row or column: at 160×45 the sidebar is 51 columns, the log 11 rows, the map and
  details 109 columns wide, the details 10 rows and the map pane 22; at 200×55 the sidebar is 56 (its cap), the log 13,
  the details 12 and the map pane 28 rows by 144 columns.
- `#left`, `#panes`, `#env`, `fit_log()`'s panes rule and `PANES_MIN` go away; `LOG_ROWS` becomes `LOG_MAX`.

### 2. The map fills its panel

- `window_size()` and `WINDOWS` are removed. `fit_window()` sizes the window from the pane's content region: `cols` =
  content width // 2 (minus the ruler column when rulers show), `rows` = content height − `LEGEND_LINES` − 1 (the
  off-screen line) (− 1 with rulers). A smaller map is centred through `view.pad` as today.
- The pane changes size only on a resize, `m`, `M` or a fold; the window refits then (`fit_map()` on
  `fit_resized()`), around the cursor or the actor as today.
- `MIN_CELLS` (10) stays the placement screen's minimum; the pane's minimum is 8×6 cells (below that the map is hidden
  as on a narrow terminal).

### 3. Narrow and short terminals

- Under `NARROW` (100) columns or `SIDE_MIN_ROWS` (30) rows: the map starts hidden (as today), `#side` takes the whole
  width, the details are folded into `#side` under `#turn` (`DETAIL_SHARE` of its height). `m` shows `#right` with the
  map alone (the sidebar back to `SIDE_SHARE`); the details stay folded. `side_details()` keeps its rule;
  `move_details()` moves between `#side` and `#right`.
- `M` (expanded): `#side`, the details and `#log` hidden; `#right` and `#map` take everything; the strip shows (as
  today).

### 4. The roster

- Columns: "" (▶ for the actor), the map label (`label_of()`, in the side's colour), Name, HP (`hp/max` and a bar of
  `BAR_W` 6 cells, `█▌` eighths), Stamina (the same), Conditions (short names: `CONDITION_SHORT`, e.g. "pinned·bleed",
  "down", "out cold"; full names in the details), Dist (path steps to the actor, "—" for the actor, "off" without a
  cell; `[AI]` and "fixed" as today after it).
- "Holding" and "Range to actor @ cell" leave the table; the details show the actor's and the target's held objects and
  cells.
- The big-fight rules (`BIG_FIGHT`, `v`, the dead last and dimmed, the title naming the order) stay; the cap is
  `ROSTER_SHARE` of the sidebar's height.

### 5. The turn panel

- **Targets:** `#targets` keeps its options ("self / no target" included) but is as tall as its rows, up to
  `TARGET_ROWS`, then scrolls. `t` focuses it as today.
- **Blocked actions folded:** `rebuild_actions()` lists the usable actions as today and, while `show_blocked` is off
  (the default, not saved), replaces every blocked one with one disabled line "+ N blocked (h)". `h`
  (`action_toggle_blocked()`, Turn group, `show=False`) shows them as today (grouped, marked ✗, reasons in the
  details). A remembered `last_action` that is blocked is not selected (as today); the AI's pick is never blocked.
- **Act and Dry run:** compact buttons in `#controls` (one row, `min-width` 0, labels "Act x" / "Dry d"), so mouse
  users keep them; the turn panel's border title repeats the keys.
- **Pool and compel:** shown under the actions only while the highlighted action has `picks_up` or a `choose`
  compulsion (today's rule), sized to their rows, at most 6.

### 6. Scene tags

- `#env` is removed. `e` (`action_scene_tags()`, Fight group, `show=False`) opens `EnvScreen` (`HELP_GROUP` "Scene
  tags"): an Input with the current tags, Enter applies (the same parsing, logged "Scene tags: wall, blinding", saved in
  `fight.settings` as today), Esc cancels.
- `FightApp.env_text` holds the value (set from `--env` / the settings / a scenario, as today); everything that read
  `#env` reads it.
- The details pane starts with "Scene: <the map's tags and the fight's>" when there are any.

### 7. Details

- Unchanged content, plus "Holding: …" for the actor and the target and the scene line. The AI's top picks (`i`) show
  there as today.

## Risks / Trade-offs

- **Many layout tests change** (sizes at fixed terminal sizes, `#env`, the status columns). They are rewritten against
  the new constants, not loosened.
- **A bigger map window costs a little more to draw** each frame: the warehouse's whole-map redraw is about 11 ms with
  both overlays, so a window of roughly 54×22 cells stays well under that.
- **Hiding blocked actions** hides why a move isn't there; `h` and the count make it one key away.

## Open Questions

None.

## As built (worked out with the author on screen; supersedes the Decisions above where they differ)

- **The tree:** `#main` = `#side` (a `VerticalScroll` holding `Roster#status`, the whole height) and `#right` (`#map`,
  the expanded map's strip, then `#work`: `#turn` (`Selector#targets`, `#actions`, `Selector#pool`,
  `Selector#compel`; the Act / Dry run buttons kept hidden, their keys on the action list's bottom border and in the
  footer) beside `#detailbox`); `#log` across the bottom. The actions sit next to their details, under the map.
- **Sizes** (`layout()`): `SIDE_SHARE` 32% (36..56), `LOG_SHARE` 20% (6..14), `WORK_SHARE` 42% (at least 12) of what
  is left under the map, `TURN_SHARE` half the right column (36..60); a map shorter than its pane shrinks the pane;
  when less than `DETAIL_MIN_W` (34) would be left for the details, they go under the turn panel
  (`DETAIL_STACKED` 40%). Under `NARROW` columns or `MAP_MIN_ROWS` (30) rows the map starts hidden.
- **The roster** is drawn text, not a table, so the second line can use the whole width: bars with "value/max" over
  them (`meter()`), distance in steps, then creature type, side, "fixed", every condition with its timer, holds,
  compulsions and what they hold, wrapped (`pack()`); a narrow roster puts the bars under the name. Stripes on every
  other fighter, the actor's and the target's blocks on their own backgrounds (`ROSTER_BG`), `▶` and `◎`. A click on
  an opponent targets them (`roster_click()`).
- **One-line choices** (`Selector`): the target (nearest first, `t`, ←/→, a click on either half, `T` opens
  `TargetScreen` with a filter, a click on an opponent on the map), the object (`o`) and the compel target (`c`), the
  last two only while the action needs them. A new turn starts on the nearest standing opponent.
- **The legend** left the pane (`LEGEND_LINES` 0): hovering a cell shows `describe_cell()` as a tooltip; the focused
  cursor's cell is named in the pane's bottom border; `M` keeps the full legend.
- **Folding** is on for `fight.py` (`fold_blocked=True`) and off by default for library use and tests, like
  `motion` and `callouts`.
- **Scrollbars** are 1 column wide everywhere in the fight screen.
