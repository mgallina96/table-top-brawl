# icon-preview Specification

## Purpose
TBD - created by archiving change icon-preview. Update Purpose after archive.
## Requirements
### Requirement: The icon preview program
`fights-web --icons` SHALL serve the icon preview to the browser through the web host: a controls column and the
chosen map with one fighter placed so their footprint sits at the free floor cell nearest the map's middle, drawn by
`map_text(floor_flag=True)` and `ground_layers()` as a fight draws it. It SHALL take `--map NAME`, `--fighter NAME`
or `--creature ID`, `--icon PATH` and the shared `--setting`, `--port`, `--lan` and `--no-browser`; `--replay` and
`--icons` SHALL be exclusive. The preview SHALL never write a file.

#### Scenario: A dragon on the arena
- **WHEN** the preview is opened with `--map Arena --creature dragon`
- **THEN** the map node holds a `figures` entry for the dragon with its size and icon, its `icons` hold the dragon's
  shapes and its footprint cells carry the FIGURE flag

#### Scenario: Changing the fighter
- **WHEN** the creature control is changed from the dragon to the cyclops
- **THEN** the next patch's map holds the cyclops's figure and icon and no dragon

#### Scenario: Exclusive modes
- **WHEN** `fights-web --icons --replay DIR` is run
- **THEN** it exits with a usage error

#### Scenario: Doesn't fit
- **WHEN** a fighter's footprint fits nowhere on the chosen map
- **THEN** the problems pane says it doesn't fit on that map and the program keeps running

### Requirement: Live reload of the icon file
The preview SHALL check the icon file every 0.25 s and, when its modification time or size changes, read it again
and send the new shapes and baseline in the next patch, without a page reload. A file missing for a moment SHALL be
retried on the next check, the last good shapes kept.

#### Scenario: A saved change shows
- **WHEN** the icon file is rewritten with a different `body` shape and the watch timer fires
- **THEN** the patch carries the map's new `icons` entry with the new shape

#### Scenario: A new baseline
- **WHEN** the file's `data-baseline` changes from 100 to 90
- **THEN** the patch carries the map's `baselines` entry as 90

#### Scenario: Saved by rename
- **WHEN** the file is missing at one check and back with new content at the next
- **THEN** the first check changes nothing and the second sends the new shapes

### Requirement: Problems shown live
When the icon file can't be read as an icon, the preview SHALL show the loader's message (`IconError`, naming the
file and the element) in a problems pane, keep drawing the last good shapes and mark the map pane "stale"; the next
good read SHALL clear the problems and the mark. A sheet with no icon SHALL be a problem, the map showing the label.

#### Scenario: A broken save
- **WHEN** the file is saved with a shape that has no class
- **THEN** the problems pane holds the loader's message, the map's `icons` are unchanged and its subtitle says stale

#### Scenario: Fixed again
- **WHEN** the file is then saved valid
- **THEN** the problems pane is empty and the new shapes are sent

### Requirement: Any icon file and any size
The preview SHALL take an SVG path (`--icon PATH` or the path field) that replaces the fighter's icon, read with
`icons.parse_icon()` and watched like a setting's icon, and a footprint size override from 1 to 4 cells that sets the
fighter's footprint and their figure's size together.

#### Scenario: A file outside the setting
- **WHEN** `--icon` names an SVG in a temporary folder
- **THEN** the figure's icon holds that file's shapes

#### Scenario: Bigger than shipped
- **WHEN** the size override is 4 for a size-2 creature
- **THEN** the figure's size is 4 and 16 cells carry the FIGURE flag

### Requirement: Side colour and states
The preview SHALL give the fighter a side colour chosen from the tileset palette's side colours or typed as
`#rrggbb` (an invalid value marks the field invalid and keeps the last colour), and SHALL draw the states through the
fight's own inputs: active (the fighter is the actor, reversed), AI underline (the fighter in `auto`), bleeding,
lying (down, turned) and dead (a body on the fallen layer), lying and dead exclusive. Hit and Crit buttons SHALL play
the fight's flash for that hit as a motion.

#### Scenario: A typed colour
- **WHEN** the colour field is `#20c0a0`
- **THEN** the figure's colour and the footprint cells' ink are `#20c0a0`

#### Scenario: A bad colour
- **WHEN** the colour field is `#20c0`
- **THEN** the field is invalid and the figure keeps the colour it had

#### Scenario: Inverted
- **WHEN** active is ticked
- **THEN** every footprint cell has the reversed look the actor's label cell has

#### Scenario: AI and bleeding
- **WHEN** AI and bleeding are ticked
- **THEN** the footprint's bottom row is underlined and the footprint cells have the bleeding background

#### Scenario: Lying and dead
- **WHEN** lying is ticked and then dead
- **THEN** first the figure's key is in `lying`, then the figure is a body and lying is unticked

#### Scenario: A crit flash
- **WHEN** Crit is pressed
- **THEN** a `play` is sent whose frames carry the crit flash on the footprint cells

### Requirement: The main map fitted
The main map SHALL open fitted to its pane: the whole map (or as much as fits) at the biggest zoom between 0.5 and 3
that fits the pane, until ctrl+plus or ctrl+minus steps it from there.

#### Scenario: A small map fills the pane
- **WHEN** the preview opens on the Arena in a 160 x 45 screen
- **THEN** the main map's zoom is over 1 and the whole Arena is in its window

### Requirement: The zoom strip
The preview SHALL show, under the main map, the footprint and one cell round it at the zooms 0.75, 1, 1.5, 2 and 3,
each its own map node with a fixed zoom, holding the same figure and icon as the main map.

#### Scenario: Five zooms
- **WHEN** the preview shows a fighter
- **THEN** the view holds five strip maps with zooms 0.75, 1, 1.5, 2 and 3, each with the fighter's figure

### Requirement: Guides
A Guides toggle SHALL set `guides` on the preview's maps, drawing the cell grid and each figure's baseline over them.

#### Scenario: Guides on
- **WHEN** Guides is ticked
- **THEN** every preview map node carries `guides` true

