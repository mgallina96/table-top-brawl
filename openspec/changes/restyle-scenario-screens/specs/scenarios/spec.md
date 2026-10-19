## MODIFIED Requirements

### Requirement: The scenario picker and the slot screen

`fight.py` with no sheets, no `--creature` and no `--resume` SHALL open a scenario picker when the scenarios folder has
a usable scenario (else exit with "need at least two characters"). After a pick, or with `--scenario` and fewer sheets
than slots, a slot screen SHALL ask for a sheet per slot from the fighters folder, refuse a name already in the scene,
start the fight once every slot is filled, and write nothing when quit. Both screens SHALL share the fight screen's
frame: a header (`Brawl` and the screen's purpose), rounded titled panes whose border lights when focused, and a footer
with the screen's keys.

The picker SHALL show a `Scenarios` pane filling the height of the screen, two lines per scenario (the name, then the
presets' sides and the slot count), broken files dimmed and refused; a map pane titled with the map's name and size,
drawing the map with the fight screen's tiles when it fits (else its overview), the presets as fight markers and the
slots' cells and zones lit in their side's colour; and a `Briefing` pane with the briefing, the objectives by side, the
waves (when, and what arrives), who is in the scene (name, side, AI or player) and the slots.

The slot screen SHALL show a `Slots` pane with, for each slot, its label, side and place above its sheet select; the
map pane with the focused slot's cell or zone lit and the presets and chosen sheets shown; and a `Fighter` pane with
the sheet chosen in the focused slot (name, tier, style, stats, HP and stamina, initiative, speed, the number of own
actions), or "(choose a sheet)". Enter SHALL start the fight once every slot is filled, and otherwise say "fill every
slot first".

#### Scenario: Picking and filling

- **WHEN** `fight.py` runs with no arguments, the user picks "Wolves in the Park" and fills its three slots
- **THEN** the fight starts on the park with the pack and the three chosen fighters

#### Scenario: A name already there

- **WHEN** a slot is filled with the sheet of a fighter a preset already brings
- **THEN** the slot screen says "<name> is already in the scene" and keeps the slot empty

#### Scenario: Quitting

- **WHEN** the user presses ctrl+q on the slot screen
- **THEN** no fight folder, log or state file is written

#### Scenario: What the picker shows

- **WHEN** "Wolves in the Park" is highlighted in the picker
- **THEN** the map pane is titled "City Park  40×24" and lights the slots' zone (16,1 to 21,3), and the Briefing pane
  shows the briefing, the scenario's objectives with their sides, the wave that brings two more wolves when the players
  enter 2,14 to 15,22, the four wolves of side pack (AI), and the slots Lead, Second and Third

#### Scenario: The list fills its pane

- **WHEN** the picker opens with three scenarios in a 45-row terminal
- **THEN** the `Scenarios` pane's border runs the full height of the screen above the footer

#### Scenario: Who was picked

- **WHEN** the Lead slot is focused and holds Aida Grassi
- **THEN** the `Fighter` pane shows her name, tier, style and her six stats (STR 4, AGI 5, END 6, TEC 3, WIT 7, NRV 5)

#### Scenario: Start too soon

- **WHEN** Enter is pressed on the slot screen with a slot still empty
- **THEN** the fight doesn't start and the screen says "fill every slot first"

#### Scenario: A small terminal

- **WHEN** the picker opens at 80×24
- **THEN** the list, the map (in its overview drawing if needed) and the Briefing pane all show, the Briefing pane
  scrolling if it is longer than its space

## ADDED Requirements

### Requirement: The keys screen underlines only its headings

The keys screen (`?`) SHALL show each group's heading bold and underlined, and the key rows under it SHALL carry no
underline.

#### Scenario: Keys on the fight screen

- **WHEN** `?` is pressed on the fight screen
- **THEN** "General", "Turn" and the other headings are underlined, and rows such as "x  Act" are not
