## ADDED Requirements

### Requirement: Every panel of the fight screen has a focus key

The fight screen SHALL let the user focus every panel from the keyboard and SHALL write the key at the end of the
panel's border title in parentheses. A panel is a focusable widget that is more than one control. The keys SHALL be:
`a` the action list ("Action (a)"), `m` the map, `F` the fighters (`Fighters (F)`; in a big fight `Fighters (F) · by
distance (v)`), `D` the details (`Details (D)`) and `N` the log (`Log (N)`); with the map big (`M`) `N` SHALL focus the
log strip, which carries the same title on a top border. The one-line choices SHALL keep `t`, `o` and `c`, shown in the
line. A focused fighters, details or log pane SHALL have the same lit border as the focused map. The log SHALL stay
unfocused by a click, so selecting its text with the mouse does not take the focus from the turn panel. A key whose
pane is hidden (the big map hides the fighters, the details and the log; a narrow terminal hides some) SHALL not move
the focus and SHALL say so in a toast.

#### Scenario: Focus the fighters

- **WHEN** the action list has the focus and the user presses `F`
- **THEN** the pane titled "Fighters (F)" has the focus and its border is lit

#### Scenario: The log has a key

- **WHEN** the user presses `N`
- **THEN** the log has the focus, and PgUp scrolls it

#### Scenario: A click does not focus the log

- **WHEN** the user drags the mouse across three log lines while the action list has the focus
- **THEN** the lines are selected and the action list still has the focus

#### Scenario: The strip under the big map

- **WHEN** the map is big (`M`), the strip is showing and the user presses `N`
- **THEN** the log strip has the focus and its top border reads "Log (N)"

#### Scenario: A hidden pane

- **WHEN** the map is big and the user presses `D`
- **THEN** the focus does not move and a toast says the details aren't shown now

### Requirement: Esc returns to the action list

The fight screen SHALL return the focus to the action list on Esc while the fighters, the details, the log or a
one-line choice (target, object, compel target) has the focus. Esc SHALL keep its own meaning on the map ("Stay"), the
log strip (back to the map) and the dialogs, and SHALL do nothing else on the action list.

#### Scenario: Back from the details

- **WHEN** the details have the focus (`D`) and the user presses Esc
- **THEN** the action list has the focus

#### Scenario: The map keeps Esc

- **WHEN** the map has the focus with a destination picked and the user presses Esc
- **THEN** the destination is dropped and the map keeps the focus

### Requirement: Panel keys on the fight's other screens

Every screen of the fight program with two or more panels SHALL give each a key, shown at the end of its border title,
and no key SHALL be bound twice on a screen or collide with a binding of the screen, the app or a widget on it. A
panel keys SHALL be plain letters, active whenever no text field has the focus. On a screen with a text field, Esc in the
field SHALL first leave it (the focus goes to the screen's first panel) and only the next Esc SHALL close the screen. The keys SHALL be: scenario picker `s` Scenarios, `b` Briefing; new-fight picker `f` Fighters, `c`
Creatures, `s` Fighter; tournament picker `t` Tournaments, `s` Summary; start menu lists `m` the list, `d` Details;
bracket screen `b` Bracket, `s` Still in; roster dialog `l` Roster, `d` Summary. A screen with one panel (the
slot screen's slots, the placement screen's map, the map picker, the target, scene-tag, add-object, sides and keys
dialogs) SHALL need none.

#### Scenario: The scenario picker

- **WHEN** the scenario picker is open and the user presses `b`
- **THEN** the pane titled "Briefing (b)" has the focus

#### Scenario: The bracket

- **WHEN** the bracket screen is open with its fighter list focused and the user presses `b`
- **THEN** the pane titled with the tournament's name and "(b)" has the focus

#### Scenario: The roster dialog while typing

- **WHEN** the roster dialog's path field holds "data/fi" and has the focus, and the user presses Esc, then `d`
- **THEN** after Esc the dialog is still open with the roster list focused and the path unchanged, and after `d` the
  summary pane has the focus; a further Esc closes the dialog

#### Scenario: Typing in the path field

- **WHEN** the path field has the focus and the user types "data/d"
- **THEN** the field holds "data/d" and the summary pane did not take the focus

#### Scenario: A new screen without keys

- **WHEN** a screen with two focusable panels and no key for one of them is added
- **THEN** the panel-key test fails naming the screen and the panel

### Requirement: Quit is ctrl+q on every screen

Every app of the fight program SHALL quit with `ctrl+q` (the fight screen and a tournament match, the start menu, the
scenario screens, the bracket screen), a priority binding shown in the footer as `^q` "Quit", and no screen or app
SHALL bind a plain `q` to quit. `q` SHALL stay free (the keys screen still closes on it). Quitting SHALL do what it did:
a fight is saved after every turn, a bracket is saved, a tournament match goes back to its bracket.

#### Scenario: The start menu

- **WHEN** the start menu is open and the user presses `q`
- **THEN** nothing happens; `ctrl+q` quits, and the footer reads `^q Quit`

#### Scenario: The bracket

- **WHEN** the bracket screen is open and the user presses `ctrl+q`
- **THEN** the tournament is saved and the program ends, and `--resume` goes on with it

## MODIFIED Requirements

### Requirement: The keys screen

The fight screen SHALL open, on `?`, a keys screen listing every key of the fight screen in groups, in this order:
General (`?`, `ctrl+c`, `ctrl+q`, and `ctrl+p` for the command palette), Turn (`x`, `d`, `w`, `r`, `h`, `u` and
`ctrl+z`), Panes (`t`, `T`, `a`, `o`, `c`, `F`, `D`, `N` and `Esc`), AI (`i`, `A`, `p`, `.`, `+` and `=`, `-`), Map (`m`,
`M`, `v`, `O`, `R`, `b`, `B`, `Z`, then the keys of the focused map: arrows and `h j k l`, `H J K L` and shift+arrows,
PgUp and PgDn, Enter, Esc, `c`, `[` and `]`, `<` and `>`, `z`) and Fight (`f`, `g`, `e`, `n`, `s`, `P`, `K`), one row
per description with every key bound to it. Opened over a modal screen, it SHALL list that screen's keys first. Esc, `?`
or `q` SHALL close it, and opening or closing it SHALL change nothing in the fight (selection, destination, turn,
auto-play timers).

#### Scenario: Every key listed

- **WHEN** the user presses `?` on the fight screen
- **THEN** the keys screen shows the groups General, Turn, Panes, AI, Map and Fight in that order, with `w` under
  Turn, `u ctrl+z` on one row under Turn, `F` under Panes, `+ =` on one row under AI and `shift+←` under Map

#### Scenario: Closing changes nothing

- **WHEN** jab and target B are selected, the destination is 4,4, and the user presses `?` and then Esc
- **THEN** jab, B and 4,4 are still selected and no turn was played

#### Scenario: Over the roster

- **WHEN** the roster screen is open and the user presses `?`
- **THEN** the keys screen lists the roster's keys (Esc close, `r` and `ctrl+r` toggle reset) before the General group

### Requirement: The map pane's title

The map pane SHALL show the map's name and its focus key, in parentheses, in its border title.

#### Scenario: Named

- **WHEN** a fight on the warehouse starts
- **THEN** the map pane's border title is "Warehouse (m)"

#### Scenario: On a level

- **WHEN** the fight is on a map with levels and the mezzanine is shown
- **THEN** the title is "Two Level Loft · the mezzanine (m)"

### Requirement: One level on the map at a time

On a map with levels, the fight screen's map SHALL draw one level at a time: while it follows the turn, the level of
the fighter whose turn it is; `<` SHALL show the previous level and `>` the next one, in the order the levels are laid
out from left to right (the ground level first, as the overview and the editor's level bar draw them), so `<` goes to
the level on the left and `>` to the one on the right (on a map without levels they SHALL do nothing and say so), and
`[` / `]` (previous / next fighter) SHALL switch to that fighter's level. At the first or the last level the key SHALL
say which way has no level ("No level below the bar floor", "No level above the mezzanine"). The map's title SHALL name
the level shown; the ruler SHALL count rows within the level; the window, the cursor, the keyboard and mouse SHALL only
reach cells of the level shown; the legend SHALL list the features of that level only.

#### Scenario: Following the turn

- **WHEN** a fighter on the mezzanine starts their turn
- **THEN** the map shows the mezzanine and its title names it

#### Scenario: Looking left

- **WHEN** the mezzanine (the right-hand level) is shown and the player presses `<`
- **THEN** the map shows the ground level, and clicking a cell picks that ground-level cell

#### Scenario: Looking right

- **WHEN** the ground level is shown and the player presses `>`
- **THEN** the map shows the mezzanine

#### Scenario: The end of the levels

- **WHEN** the mezzanine, the last level, is shown and the player presses `>`
- **THEN** the map doesn't change and the screen says "No level above the mezzanine"

#### Scenario: A single-level map

- **WHEN** the player presses `<` on a map without levels
- **THEN** the map doesn't change and the screen says the map has one level

### Requirement: Placement on levels

The placement screen SHALL show one level at a time with `<` / `>` to change it (`<` the level on the left, `>` the one
on the right, as on the fight map); a zone's two corners SHALL be on the same level (a corner on another level SHALL
be refused, saying why). Auto-placement SHALL put a fighter in their slot's or zone's level, and on the ground level
when neither says. The overview SHALL show the levels side by side, each named, and picking a cell there SHALL show its
level.

#### Scenario: A zone across levels

- **WHEN** the player marks a zone corner on the ground level and the other on the mezzanine
- **THEN** the second corner is refused with "a zone stays on one level"

#### Scenario: A slot upstairs

- **WHEN** a scenario's slot zone is on the mezzanine and the fighter is auto-placed
- **THEN** they stand on the mezzanine

### Requirement: Playing a tournament

`fight.py --tournament NAME|PATH` SHALL open the tournament's bracket screen (a file, else a tournament under
`--tournaments DIR`, default `data/tournaments/`, by file stem or name, any case), with `--seed N` overriding the
file's seed and `--auto NAME` (repeatable, a participant's or a team member's name) starting fighters on the AI. For a
knockout, and for a round robin's playoff, the bracket screen SHALL show every round so far as a column of matches
(the two entrants, the winner marked, how the match was won, a walkover said as such), the next match highlighted,
and every round, matchday or playoff round that is high risk SHALL have " · high risk" after its title.
For a round robin's matchdays it SHALL show the table (rank, entrant, played, won, lost, points; with a playoff, a
line under the last entrant that goes through) beside one matchday: the current one's matches (the next one
highlighted) and its bye; left and right SHALL step to the matchdays before (their results) and after (their pairs
and bye as the schedule fixed them). Beside it SHALL be each fighter still in with their HP and who controls them (you or the AI), prefixed with
their team in a team tournament. Enter SHALL play the next match, `a` SHALL hand the selected fighter to the AI or take
them back, `A` SHALL do it for everyone (all to the AI, else all back to the player), `p` SHALL pause or resume
auto-play, and `ctrl+q` SHALL quit, the state saved. `--resume` with a tournament folder SHALL open its bracket, or its
unfinished match.

#### Scenario: Start

- **WHEN** the player runs `uv run fight --tournament back_alley_cup`
- **THEN** the bracket screen shows round 1's drawn matches with the first one highlighted

#### Scenario: After a match

- **WHEN** a match's outcome comes and the player presses Enter
- **THEN** the bracket screen is back, with that match's winner marked and the next match highlighted

#### Scenario: A round robin's table

- **WHEN** the player starts a round robin of four and plays matchday 1's first match
- **THEN** the bracket screen shows the table with the winner on one point at the top, and matchday 1's second match
  highlighted

#### Scenario: Teams in the list

- **WHEN** a team tournament's bracket screen opens
- **THEN** the fighters' list shows each fighter as "<team> · <fighter>" with their HP and who controls them

#### Scenario: A high-risk final on the bracket

- **WHEN** a knockout whose final is high risk reaches its final
- **THEN** the bracket's last column is titled "Final · high risk"

### Requirement: The start menu

`fight.py` with no sheets, no `--creature`, no `--resume`, no `--scenario` and no `--tournament` SHALL open a start
menu in the fight screen's frame (the header `TTBrawl`, rounded titled panes lit when focused, the footer). It SHALL
open on its home: the title "TTBrawl" in ASCII art above two buttons, New and Resume (New focused; Enter or a click
presses the focused one, left and right move between them, `n` and `r` press them). New SHALL open a list of "New
fight", "New scenario" and "New tournament"; Resume a list of every run that can be resumed, or, with none, say
"nothing to resume yet" and stay on the home. Beside either list a pane SHALL describe the highlighted entry; Enter
SHALL open or start the highlighted entry and Esc go back to the home. `ctrl+q` SHALL quit (a plain `q` does not), and `?` SHALL list
the keys. Any of those command-line arguments SHALL skip the menu and behave as before.

#### Scenario: Bare fight

- **WHEN** the player runs `uv run fight` with no arguments
- **THEN** the start menu opens on its home: the TTBrawl title over the New and Resume buttons, New focused

#### Scenario: New

- **WHEN** the player presses Enter on New
- **THEN** a list of "New fight", "New scenario" and "New tournament" opens, and Esc goes back to the home

#### Scenario: Nothing to resume

- **WHEN** the logs folder holds no fight or tournament and the player presses `r`
- **THEN** the home says "nothing to resume yet" and stays

#### Scenario: The command line skips it

- **WHEN** the player runs `uv run fight --scenario dogs_in_the_alley`
- **THEN** the slot screen opens as before, with no start menu
