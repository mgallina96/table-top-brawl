# Keys

Every key of the fight screen and the editor, as the apps define them. In the fight screen `?` shows the same list
(opened over another screen, that screen's keys come first); Esc, `?` or `q` close it.

`^` means ctrl (`^q` is ctrl+q), `⏎` is Enter and `esc` is Esc. The fight screen's footer shows only the keys of every
turn; the others work all the same. Keys under "on the focused map" work once the map has the focus (`m`).

![The keys screen](images/keys.svg)

This reference is generated from the apps by `uv run python docs/manual/generate.py`; don't edit it by hand.

<!-- generated: keys -->

## The fight screen

### General

| Keys | What they do |
| --- | --- |
| `?` | Keys |
| `^c` | Copy the selected log text |
| `^q` | Quit |
| `^p` | Command palette |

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

### Panes

| Keys | What they do |
| --- | --- |
| `t` | Next target (nearest first) |
| `T` | Choose the target from a list |
| `a` | Actions |
| `o` | Next object on the ground |
| `c` | Next compel target |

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
| `v` | Order fighters |
| `O` | Overlays: threat, sight |
| `R` | Rulers |
| `b` | Big map's log strip: 4, 8 lines, hidden |
| `B` | Big map's log strip: narrator's lines or the whole log |
| `Z` | Animate turns on the map (any key finishes one) |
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
| `<` | Level up |
| `>` | Level down |
| `z` | Overview |

### Fight

| Keys | What they do |
| --- | --- |
| `f` | Add or remove fighters |
| `g` | Sides |
| `e` | Scene tags |
| `n` | Add object |
| `s` | Copy summary |
| `P` | s also copies where everyone is, in words, before the summaries |
| `K` | After a scenario's outcome: play on, with no more objectives |

## The fight's other screens

### Start menu

| Keys | What they do |
| --- | --- |
| `q` `^q` | Quit |
| `?` | Keys |

### Home

| Keys | What they do |
| --- | --- |
| `n` | New |
| `r` | Resume |
| `←` | Previous button |
| `→` | Next button |

### New and Resume

| Keys | What they do |
| --- | --- |
| `⏎` | Open or start |
| `esc` | Back |

### New fight

| Keys | What they do |
| --- | --- |
| `⏎` | Start the fight |
| `space` | Tick or untick the sheet |
| `+` | One more creature |
| `-` | One fewer creature |
| `esc` | Back |

### New tournament

| Keys | What they do |
| --- | --- |
| `⏎` | Start the tournament |
| `esc` | Back |

### Placing

| Keys | What they do |
| --- | --- |
| `a` `esc` | Auto-place the rest |
| `u` | Undo |
| `z` | Zone for the side |

### Add object

| Keys | What they do |
| --- | --- |
| `esc` | Close |

### Choices in the turn panel (target, object, compel target)

| Keys | What they do |
| --- | --- |
| `←` | Previous choice |
| `→` | Next choice |

### Choose target

| Keys | What they do |
| --- | --- |
| `esc` | Cancel |

### Scene tags

| Keys | What they do |
| --- | --- |
| `esc` | Cancel |

### Roster

| Keys | What they do |
| --- | --- |
| `esc` | Close |
| `r` `^r` | Toggle reset |

### Sides

| Keys | What they do |
| --- | --- |
| `esc` | Close |

### Map pick

| Keys | What they do |
| --- | --- |
| `esc` | Take the default map |

### Scenario pick

| Keys | What they do |
| --- | --- |
| `⏎` | Fill the highlighted scenario's slots |
| `esc` | Quit |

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
| `a` | AI or you |
| `A` | Everyone to the AI, or back |
| `p` | Pause or resume auto-play |
| `←` | Matchday before |
| `→` | Matchday after |
| `q` `^q` | Quit |
| `?` | Keys |

## The editor

### Everywhere

| Keys | What they do |
| --- | --- |
| `^s` | Save |
| `^n` | New |
| `^e` | Export |
| `^q` | Quit |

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
| `←` `→` `↑` `↓` `h` `l` `k` `j` | Move the cursor (overview: move the window) |
| `shift+←` `shift+→` `shift+↑` `shift+↓` `H` `L` `K` `J` | Pan the window |
| `pgup` | Page up |
| `pgdn` | Page down |
| `c` | Recentre |
| `[` | Previous fighter |
| `]` | Next fighter |
| `<` | Level up |
| `>` | Level down |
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
| `c` | Clear slot |
| `del` | Remove |
| `v` | Overview |
| `←` `→` `↑` `↓` `h` `l` `k` `j` | Move the cursor (overview: move the window) |
| `shift+←` `shift+→` `shift+↑` `shift+↓` `H` `L` `K` `J` | Pan the window |
| `pgup` | Page up |
| `pgdn` | Page down |
| `[` | Previous fighter |
| `]` | Next fighter |
| `<` | Level up |
| `>` | Level down |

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
