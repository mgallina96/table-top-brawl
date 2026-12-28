# Keys

Every key of the fight screen and the editor, as the apps define them. In the fight screen `?` shows the same list
(opened over another screen, that screen's keys come first); type there to find a key, Enter does
what it does, and Esc (or `?` with nothing typed) closes the list.

`^` means ctrl (`^q` is ctrl+q), `⏎` is Enter and `esc` is Esc. The fight screen's footer shows only the keys of every
turn; the others work all the same. Keys under "on the focused map" work once the map has the focus (`m`).

![The keys screen](images/keys.png)

This reference is generated from the apps by `uv run python docs/manual/generate.py`; don't edit it by hand.

<!-- generated: keys -->

## The fight screen

### General

| Keys | What they do |
| --- | --- |
| `^k` | A list of the rarer settings, each on one more key |
| `?` | This list: type to find a key, Enter does what it does |
| `^c` | Copy the selected log text |
| `^q` | Quit |

### Turn

| Keys | What they do |
| --- | --- |
| `x` | Act |
| `X` | Dry run |
| `t` | Next target (nearest first) |
| `T` | Choose the target from a list |
| `h` | Where it hits, for a punch or a kick: the jaw, the ribs, or your own words |
| `o` | Next object on the ground |
| `c` | Next compel target |
| `y` | Next target of the second blow (a spread action) |
| `r` | Range |
| `w` | Slip away to |
| `W` | Then move to |
| `u` `^z` | Take the last turn back |

### Panels

| Keys | What they do |
| --- | --- |
| `a` | Actions |
| `m` | Map |
| `l` | Log |
| `f` | Fighters |
| `d` | Details |
| `s` | Story: the narrator's passages |
| `z` | Maximise the focused panel; z again: back in its place |
| `q` | Hide the focused panel (its key shows it again) |
| `v` | Switch its view: blocked actions, fighters' order, hidden passages, 3D map |
| `esc` | Back to the actions |

### AI

| Keys | What they do |
| --- | --- |
| `i` | AI suggest |
| `A` | AI plays them |
| `p` | Pause AI |
| `.` | Step AI |

### Map

| Keys | What they do |
| --- | --- |
| `^←` `^→` `^↑` `^↓` | Pan the map |
| `^+` | Zoom in: the map's cells bigger |
| `^-` | Zoom out: smaller |
| `^0` | Zoom to fit: the whole map; again: as it was |
| `^,` | Previous level (the tab on the left) |
| `^.` | Next level (the tab on the right) |
| `^home` | Recentre on whose turn it is |
| `^i` | Names and sides above everything |
| `g` | Grab the bodies of the 3D view: drag one, Shift lifts it |
| | *on the focused map:* |
| `←` `→` `↑` `↓` | Move the cursor |
| `pgup` | Page up |
| `pgdn` | Page down |
| `⏎` | Go there |
| `esc` | Stay |
| `[` | Previous fighter |
| `]` | Next fighter |

### Fight

| Keys | What they do |
| --- | --- |
| `F` | Add or remove fighters |
| `S` | Sides |
| `E` | Edit a fighter by hand: HP, conditions, grip, object or cell (to test a situation) |
| `O` | Add object |
| `G` | Scene tags |
| `N` | Narrate: the narrator (Claude) tells the turns since its last passage; pick others, a finisher, an aftermath, an autopsy or the model first |
| `Y` | Copy summary |
| `K` | Keep going after a scenario's outcome, with no more objectives |

### More

| Keys | What they do |
| --- | --- |
| `^k` `o` | Overlays: threat, sight |
| `^k` `r` | Rulers |
| `^k` `s` | Big map's log strip: its height |
| `^k` `l` | Big map's log strip: its lines |
| `^k` `m` | Motion: turns animated on the map |
| `^k` `p` | Positions with the summary copied (Y) |
| `^k` `+` | AI faster |
| `^k` `-` | AI slower |
| `^k` `}` | Motion faster |
| `^k` `{` | Motion slower |

## The fight's other screens

### Start menu

| Keys | What they do |
| --- | --- |
| `^q` | Quit |
| `?` | Keys |

### Home

| Keys | What they do |
| --- | --- |
| `n` | New |
| `r` | Resume |
| `s` | Setting |
| `←` | Previous button |
| `→` | Next button |

### Settings

| Keys | What they do |
| --- | --- |
| `⏎` | Use this setting |
| `esc` | Back |
| `l` | Focus Settings |

### New and Resume

| Keys | What they do |
| --- | --- |
| `⏎` | Open or start |
| `l` | A chronicle's saves |
| `esc` | Back |
| `m` | Focus New |
| `d` | Focus Details |

### New fight

| Keys | What they do |
| --- | --- |
| `⏎` | Start the fight |
| `space` | Tick or untick the sheet |
| `+` | One more creature |
| `-` | One fewer creature |
| `esc` | Back |
| `f` | Focus Fighters |
| `c` | Focus Creatures |
| `s` | Focus Fighter |

### New tournament

| Keys | What they do |
| --- | --- |
| `⏎` | Start the tournament |
| `esc` | Back |
| `t` | Focus Tournaments |
| `s` | Focus Summary |

### New campaign

| Keys | What they do |
| --- | --- |
| `⏎` | Start the campaign |
| `esc` | Back |
| `c` | Focus Campaigns |
| `s` | Focus Summary |

### New world

| Keys | What they do |
| --- | --- |
| `⏎` | Start the world |
| `esc` | Back |
| `w` | Focus Worlds |
| `s` | Focus Summary |

### Placing

| Keys | What they do |
| --- | --- |
| `a` `esc` | Auto-place the rest |
| `u` | Undo |
| `z` | Zone for the side |
| `?` | Keys |

### Add object

| Keys | What they do |
| --- | --- |
| `esc` | Close |
| `?` | Keys |

### Choices in the turn panel (target, object, compel target)

| Keys | What they do |
| --- | --- |
| `←` | Previous choice |
| `→` | Next choice |

### Choose target

| Keys | What they do |
| --- | --- |
| `esc` | Cancel |
| `↑` | Previous target |
| `↓` | Next target |
| `⏎` | Pick it |

### Choose where it hits

| Keys | What they do |
| --- | --- |
| `esc` | Cancel |
| `↑` | Previous place |
| `↓` | Next place |
| `⏎` | Pick it |

### Scene tags

| Keys | What they do |
| --- | --- |
| `esc` | Cancel |
| `⏎` | Apply |

### Roster

| Keys | What they do |
| --- | --- |
| `esc` | Leave the path field; then close |
| `r` `^r` | Toggle reset |
| `⏎` | Join the path |
| `l` | Focus Roster |
| `d` | Focus Summary |
| `?` | Keys |

### Edit a fighter

| Keys | What they do |
| --- | --- |
| `esc` | Close |
| `?` | Keys |

### Sides

| Keys | What they do |
| --- | --- |
| `esc` | Close |
| `?` | Keys |

### Narrate

| Keys | What they do |
| --- | --- |
| `esc` | Close |
| `↑` `↓` | What to tell |
| `?` | Keys |

### Ask about an autopsy

| Keys | What they do |
| --- | --- |
| `esc` | Close |
| `?` | Keys |

### API key

| Keys | What they do |
| --- | --- |
| `esc` | Close |
| `?` | Keys |

### Map pick

| Keys | What they do |
| --- | --- |
| `esc` | Take the default map |
| `?` | Keys |

### Scenario pick

| Keys | What they do |
| --- | --- |
| `⏎` | Fill the highlighted scenario's slots |
| `esc` | Quit |
| `s` | Focus Scenarios |
| `b` | Focus Briefing |

### Slots

| Keys | What they do |
| --- | --- |
| `⏎` | Start the fight |
| `esc` | Back to the scenarios (or quit) |

### Scenario screens

| Keys | What they do |
| --- | --- |
| `^q` | Quit |
| `?` | Keys |

### Bracket

| Keys | What they do |
| --- | --- |
| `⏎` | Play the next match |
| `^q` | Quit |
| `a` | AI or you |
| `A` | Everyone to the AI, or back |
| `p` | Pause or resume auto-play |
| `←` | Matchday before |
| `→` | Matchday after |
| `?` | Keys |
| `b` | Focus Bracket |
| `s` | Focus Still in |

### Party

| Keys | What they do |
| --- | --- |
| `⏎` | Start the campaign |
| `space` | Add to the party |
| `-` | Take the last one off |
| `esc` | Quit |
| `f` | Focus Fighters |
| `p` | Focus Party |

### Party picker

| Keys | What they do |
| --- | --- |
| `^q` | Quit |
| `?` | Keys |

### Campaign

| Keys | What they do |
| --- | --- |
| `⏎` | Play the next step |
| `^q` | Quit |
| `a` | AI or you |
| `?` | Keys |
| `s` | Focus Story |
| `p` | Focus Party |
| `n` | Focus Next |

### World

| Keys | What they do |
| --- | --- |
| `^q` | Quit |
| `⏎` | Move there |
| `e` | Enter |
| `x` | Leave |
| `w` | Wait |
| `s` | Sleep |
| `t` | Tend |
| `B` | Trade |
| `u` | Undo |
| `A` | AI or you |
| `j` | Journal |
| `D` | DM view |
| `M` | DM menu |
| `^k` | A list of the rarer settings: the DM view's overlay |
| `^k` `o` | Overlay |
| `E` | Edit the world |
| `f5` | Quick-save |
| `f9` | Quick-load |
| `^s` | Save as (a name) |
| `^l` | Load a save |
| `?` | Keys |
| `m` | Focus Map |
| `p` | Focus Party |
| `l` | Focus Log |

### Tend

| Keys | What they do |
| --- | --- |
| `esc` | Back |

### Journal

| Keys | What they do |
| --- | --- |
| `esc` `j` | Close |

### DM

| Keys | What they do |
| --- | --- |
| `M` | DM menu |
| `^k` | A list of the rarer settings: the DM view's overlay |
| `^k` `o` | Overlay |
| `E` | Edit the world |
| `j` | Journal |
| `f5` | Quick-save |
| `f9` | Quick-load |
| `^s` | Save as (a name) |
| `^l` | Load a save |
| `^q` | Quit |
| `?` | Keys |
| `m` | Focus Map |
| `p` | Focus Party |
| `l` | Focus Log |

### DM menu

| Keys | What they do |
| --- | --- |
| `esc` | Close |

### DM command

| Keys | What they do |
| --- | --- |
| `esc` | Back |

### A peaceful place

| Keys | What they do |
| --- | --- |
| `^q` | Quit |
| `y` | In peace: talk to the one next to the fighter with something to say |
| `⏎` | Back to the map |
| `f5` | Quick-save |
| `f9` | Quick-load |
| `^s` | Save as (a name) |
| `^l` | Load a save |
| `P` | In peace: the whole action list; an attack starts the fight |
| `L` | In peace, a party fighter on an exit: the party leaves the place |
| `B` | In peace: trade with a companion or a non-hostile someone next to you |
| `n` | Next party fighter |

### Talk

| Keys | What they do |
| --- | --- |
| `esc` | Say nothing |

### Trade with

| Keys | What they do |
| --- | --- |
| `esc` | Back |

### Trade

| Keys | What they do |
| --- | --- |
| `⏎` | Done: settle the trade |
| `esc` | Put everything back |
| `→` | Move to the right |
| `←` | Move to the left |
| `space` | Move the item across |
| `h` | Haggle (a shopkeeper, once a visit) |
| `a` | Focus Left |
| `b` | Focus Right |

### How many

| Keys | What they do |
| --- | --- |
| `esc` | Move nothing |

### Load

| Keys | What they do |
| --- | --- |
| `⏎` | Load it |
| `d` | Delete a named save |
| `esc` | Back |

### Save as

| Keys | What they do |
| --- | --- |
| `esc` | Save nothing |

### Question

| Keys | What they do |
| --- | --- |
| `y` | Yes |
| `n` `esc` | No |

## The editor

### Everywhere

| Keys | What they do |
| --- | --- |
| `^q` | Quit |
| `^s` | Save |
| `^n` `alt+n` | New |
| `^e` | Export |
| `^b` | hide or show the records' tree |
| `esc` | Leave the field |
| `t` | Focus Records |
| `F` | Focus Form |
| `n` | Focus JSON |
| `i` | Focus Figures |
| `M` | Focus Map |
| `g` | Focus Glyphs |
| `e` | Focus Entries |
| `d` | Focus Entry |
| `b` | Focus Briefing |
| `p` | Focus People |
| `T` | Focus Tiles |
| `R` | Focus Rules |

### The tree

| Keys | What they do |
| --- | --- |
| `m` | mark or unmark the highlighted fighter, map, scenario, tournament or tileset (Move moves the marked ones) |
| `esc` | clear every mark |

### The map painter

| Keys | What they do |
| --- | --- |
| `space` `⏎` | Paint |
| `esc` | Drop anchor |
| `r` | Fill |
| `o` | Outline |
| `-` | Line |
| `e` | Pick glyph |
| `z` | The whole map |
| `0` | Risk 0 |
| `1` | Risk 1 |
| `2` | Risk 2 |
| `3` | Risk 3 |
| `4` | Risk 4 |
| `5` | Risk 5 |
| `6` | Risk 6 |
| `7` | Risk 7 |
| `8` | Risk 8 |
| `9` | Risk 9 |
| `←` `→` `↑` `↓` `h` `l` `k` `j` | Move the cursor |
| `shift+←` `shift+→` `shift+↑` `shift+↓` `H` `L` `K` `J` | Pan the window |
| `pgup` | Page up |
| `pgdn` | Page down |
| `c` | Recentre |
| `[` | Previous fighter |
| `]` | Next fighter |
| `<` | Previous level (the tab on the left) |
| `>` | Next level (the tab on the right) |

### The map form

| Keys | What they do |
| --- | --- |
| `^z` | Undo |
| `^y` | Redo |

### The scenario placer

| Keys | What they do |
| --- | --- |
| `f` | Add fighter |
| `s` | Add slot |
| `o` | Add object |
| `w` | Add wave |
| `⏎` | Move here |
| `esc` | Cancel zone |
| `z` | Zone |
| `a` | Goal |
| `A` | Clear goal |
| `y` | Party zone |
| `Y` | Clear party zone |
| `x` | Trigger zone |
| `X` | Clear trigger zones |
| `c` | Clear slot |
| `del` | Remove |
| `v` | The whole map |
| `←` `→` `↑` `↓` `h` `l` `k` `j` | Move the cursor |
| `shift+←` `shift+→` `shift+↑` `shift+↓` `H` `L` `K` `J` | Pan the window |
| `pgup` | Page up |
| `pgdn` | Page down |
| `[` | Previous fighter |
| `]` | Next fighter |
| `<` | Previous level (the tab on the left) |
| `>` | Next level (the tab on the right) |

### The world placer

| Keys | What they do |
| --- | --- |
| `p` | Place |
| `m` | Map below |
| `r` | Road |
| `g` | Group |
| `s` | Start here |
| `z` | Re-mark zone |
| `del` | Remove |
| `<` | Map above |
| `>` | Map below the entry |
| `⏎` | Select |
| `esc` | Cancel marking |
| `v` | The whole map |
| `←` `→` `↑` `↓` `h` `l` `k` `j` | Move the cursor |
| `shift+←` `shift+→` `shift+↑` `shift+↓` `H` `L` `K` `J` | Pan the window |
| `pgup` | Page up |
| `pgdn` | Page down |
| `c` | Recentre |
| `[` | Previous fighter |
| `]` | Next fighter |

### The map picker (the world form's pick buttons)

| Keys | What they do |
| --- | --- |
| `⏎` | Pick |
| `esc` | Cancel |
| `z` | The whole map |

### The scenario form

| Keys | What they do |
| --- | --- |
| `^z` | Undo |
| `^y` | Redo |

### The tileset form

| Keys | What they do |
| --- | --- |
| `^z` | Undo |
| `^y` | Redo |

### Dialogs

| Keys | What they do |
| --- | --- |
| `esc` | Cancel |

<!-- end generated -->
