# Keys

Every key of the fight screen and the editor, as the apps define them. In the fight screen `?` shows the same list
(opened over another screen, that screen's keys come first); Esc, `?` or `q` close it.

`^` means ctrl (`^q` is ctrl+q), `⏎` is Enter and `esc` is Esc. The fight screen's footer shows only the keys of every
turn; the others work all the same. Keys under "on the focused map" work once the map has the focus (`m`).

![The keys screen](images/keys.png)

This reference is generated from the apps by `uv run python docs/manual/generate.py`; don't edit it by hand.

<!-- generated: keys -->

## The fight screen

### General

| Keys | What they do |
| --- | --- |
| `?` | Keys |
| `^c` | Copy the selected log text |
| `^q` | Quit |

### Turn

| Keys | What they do |
| --- | --- |
| `x` | Act |
| `d` | Dry run |
| `w` | Slip away to |
| `W` | Then move to |
| `r` | Range |
| `h` | Show or hide blocked actions |
| `u` `^z` | Take the last turn back |
| `l` | The narrator (Claude) tells the turns since its last line, in prose |
| `L` | Pick the turns (or none), each kill's finisher, an aftermath on a body, an autopsy, the model |

### Panes

| Keys | What they do |
| --- | --- |
| `t` | Next target (nearest first) |
| `T` | Choose the target from a list |
| `a` | Actions |
| `o` | Next object on the ground |
| `c` | Next compel target |
| `C` | For a punch or a kick: the jaw, the ribs, or your own words; the narrator follows it |
| `y` | Next target of the second blow (a spread action) |
| `F` | Fighters |
| `D` | Details |
| `N` | The log; N again: on the whole screen; N again: back |
| `G` | Its rows go to the map; remembered for the next fights |
| `V` | The narrator's passages; V again: closed |
| `X` | In the narration: show or hide the hidden passages (rewritten, taken back, hidden by you) |
| `esc` | Back to the actions |

### AI

| Keys | What they do |
| --- | --- |
| `i` | AI suggest |
| `A` | AI plays them |
| `p` | Pause AI |
| `.` | Step AI |
| `+` `=` | AI faster |
| `-` | AI slower |

### Map

| Keys | What they do |
| --- | --- |
| `m` | Map |
| `M` | Big map |
| `0` | The whole map in the pane (the browser only); 0 again: 100% |
| `^+` | The map's cells bigger (the browser only) |
| `^-` | The map's cells smaller (the browser only) |
| `v` | Order fighters |
| `O` | Overlays: threat, sight |
| `S` | Every fighter's side, above everything |
| `3` | The map in 3D or seen from above (the tactical view; the browser only; remembered) |
| `R` | Rulers |
| `b` | Big map's log strip: 4, 8 lines, hidden |
| `B` | Big map's log strip: narrator's lines or the whole log |
| `Z` | Animate turns on the map (any key finishes one) |
| `}` | Motion faster |
| `{` | Motion slower |
| | *on the focused map:* |
| `←` `→` `↑` `↓` `h` `l` `k` `j` | Move the cursor (overview: move the window) |
| `shift+←` `shift+→` `shift+↑` `shift+↓` `H` `L` `K` `J` | Pan the window |
| `pgup` | Page up |
| `pgdn` | Page down |
| `⏎` | Go there |
| `esc` | Stay |
| `c` | Recentre |
| `[` | Previous fighter |
| `]` | Next fighter |
| `<` | Previous level (the tab on the left) |
| `>` | Next level (the tab on the right) |
| `z` | Overview |

### Fight

| Keys | What they do |
| --- | --- |
| `f` | Add or remove fighters |
| `g` | Sides |
| `e` | Scene tags |
| `E` | Set anyone's HP, conditions, grip, object or cell by hand (to test a situation) |
| `n` | Add object |
| `s` | Copy summary |
| `P` | s also copies where everyone is, in words, before the summaries |
| `K` | After a scenario's outcome: play on, with no more objectives |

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
| `r` | Trade |
| `u` | Undo |
| `a` | AI or you |
| `j` | Journal |
| `D` | DM view |
| `M` | DM menu |
| `R` | Overlay |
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
| `R` | Overlay |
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
| `L` | In peace, a party fighter on an exit: the party leaves the place |
| `T` | In peace: trade with a companion or a non-hostile someone next to you |
| `T` | Choose the target from a list (in a fight) |
| `y` | In peace: talk to the one next to the fighter with something to say |
| `F` | In peace: the whole action list; an attack starts the fight |
| `F` | Fighters (in a fight) |
| `⏎` | Back to the map |
| `f5` | Quick-save |
| `f9` | Quick-load |
| `^s` | Save as (a name) |
| `^l` | Load a save |
| `Y` | Next party fighter |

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
| `←` `→` `↑` `↓` `h` `l` `k` `j` | Move the cursor (overview: move the window) |
| `shift+←` `shift+→` `shift+↑` `shift+↓` `H` `L` `K` `J` | Pan the window |
| `pgup` | Page up |
| `pgdn` | Page down |
| `c` | Recentre |
| `[` | Previous fighter |
| `]` | Next fighter |
| `<` | Previous level (the tab on the left) |
| `>` | Next level (the tab on the right) |
| `z` | Overview |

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
| `v` | Overview |
| `←` `→` `↑` `↓` `h` `l` `k` `j` | Move the cursor (overview: move the window) |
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
| `v` | Overview |
| `←` `→` `↑` `↓` `h` `l` `k` `j` | Move the cursor (overview: move the window) |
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
