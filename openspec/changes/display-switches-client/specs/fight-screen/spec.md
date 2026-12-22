## ADDED Requirements

### Requirement: Switching what is shown never waits

`m`, `M`, `N`, `3`, `S`, `<`, `>`, `[`, `]`, the panels' focus keys and Esc back to the actions SHALL show their effect on the
next display frame, whatever the server is doing, the AI thinking included, and SHALL leave a running animation playing.

#### Scenario: While the AI thinks

- **WHEN** an AI turn is being worked out and the user presses `M`, `>` and `3`
- **THEN** the map is big, shows the next level and changes view, each at once

#### Scenario: During a turn

- **WHEN** a turn's animation plays and the user presses `N` until the log hides
- **THEN** the map takes its rows and the animation goes on

## MODIFIED Requirements

### Requirement: The log can be hidden

`N` SHALL go round the log's states: it focuses the log pane; on the focused log it shows the log on the whole screen;
there it hides the log, whose rows go to the map, the actions focused; and with the log hidden it shows it again,
focused. Whether the log is hidden SHALL be told to the host, which keeps it in the data root's `settings.json` (`hide_log`), and SHALL hold for the next
fights. A hidden log SHALL go on recording. From the big map's strip, `N` on the whole-screen log SHALL go back to the
big map and hide nothing.

#### Scenario: Hidden and shown

- **WHEN** the fight screen is shown at 120×35 and `N` is pressed three times, then once more
- **THEN** after the third the log is gone, the map's window has 7 rows more and `hide_log` is true; after the fourth the
  log is back with the focus, the window is as it was and `hide_log` is false

#### Scenario: Esc hides nothing

- **WHEN** the log is on the whole screen and Esc is pressed
- **THEN** the panes are back with the log in its own

### Requirement: One level on the map at a time

On a map with levels, the fight screen's map SHALL draw one level at a time: while it follows the turn, the level of
the fighter whose turn it is; the browser holds which one shows; `<` SHALL show the previous level and `>` the next one, in the order the levels are laid
out from left to right (the ground level first, as the editor's level bar draws them), so `<` goes to
the level on the left and `>` to the one on the right (on a map without levels they SHALL do nothing and say so), and
`[` / `]` (previous / next fighter) SHALL switch to that fighter's level. At the first or the last level the key SHALL
say which way has no level ("No level below the bar floor", "No level above the mezzanine"). The map's title SHALL name
the level shown; the ruler SHALL count rows within the level; the window, the cursor, the keyboard and mouse SHALL only
reach cells of the level shown.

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

### Requirement: Motion never gets in the way

Any key or click during an animation SHALL finish it at once (the real state drawn) and SHALL then do what it does
normally, but for those that only move the view (a pan, a page, a zoom, a fit, a recentre, the previous or next fighter, a middle-button
drag) or only switch what is shown ("Switching what is shown never waits"), which SHALL leave it playing; a new turn SHALL finish any running animation first; the auto-play delay SHALL start only once the turn's
animation has finished.

#### Scenario: Skipping

- **WHEN** the user presses `x` while the previous turn's animation is playing
- **THEN** the map shows the real state and the action is acted

#### Scenario: Looking around

- **WHEN** the user presses `shift+right` while an AI turn's animation is playing
- **THEN** the window pans and the animation plays to its end

#### Scenario: The AI waits for the motion

- **WHEN** an AI turn's animation takes 0.4 s and the delay is 0.8 s
- **THEN** the next AI turn is played no earlier than 1.2 s after the first was resolved
