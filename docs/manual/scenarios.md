# Scenarios

A scenario is a fight set up in a file: a map, the opponents already standing on it (**presets**), objects lying
around, **slots** for the player's fighters, **objectives** that decide how it ends and **waves** of reinforcements.
Scenarios are JSON files in `data/settings/modern-city/scenarios/`; the fight screen's scenario picker (the start menu's New scenario)
lists them by name, and you play one with

```bash
uv run fight --scenario "Wolves in the Park"
```

(the scenario's `name`, any case, or its file; the files themselves have uuid names).

In the picker, `s` focuses the scenarios and `b` the briefing; on the slot screen the slots are the one panel. Esc
leaves a choice before it goes back. Panel keys are plain letters written on the pane's border.

## A worked example: Wolves in the Park

The scenario, in full (its file is a uuid in `data/settings/modern-city/scenarios/`; the map link below is written with a readable file
name for the example, where the shipped file names the park's uuid file):

```json
{
  "name": "Wolves in the Park",
  "briefing": "A pack came down from the hills and found the pond. The alpha has seen you at the north gate.",
  "map": "park.json",
  "tags": [],
  "fighters": [
    {"creature": "wolf_alpha", "at": [15, 18], "side": "pack"},
    {"creature": "wolf", "at": [14, 19], "side": "pack"},
    {"creature": "wolf", "at": [16, 19], "side": "pack"},
    {"creature": "wolf", "at": [15, 20], "side": "pack"}
  ],
  "objects": [
    {"name": "baseball bat", "at": [16, 4]}
  ],
  "slots": [
    {"label": "Lead", "side": "players", "zone": [16, 1, 21, 3]},
    {"label": "Second", "side": "players", "zone": [16, 1, 21, 3]},
    {"label": "Third", "side": "players", "zone": [16, 1, 21, 3]}
  ],
  "objectives": [
    {"type": "survive", "side": "players", "rounds": 8, "text": "they held out until the wardens came"},
    {"type": "last_side", "side": "pack", "text": "the park is theirs"}
  ],
  "waves": [
    {"when": {"entered": [2, 14, 15, 22], "side": "players"},
     "message": "Two more wolves lope in through the east gate.",
     "fighters": [{"creature": "wolf", "at": [38, 11], "side": "pack"}, {"creature": "wolf", "at": [38, 12], "side": "pack"}]}
  ]
}
```

Four wolves wait by the pond; the bat lies by a bench near the gate. Three players start in the zone by the north
gate. They win if one of them can still fight when round 9 begins; the pack wins if it is the last side standing. When a
player heads down towards the pond (the zone 2,14 to 15,22), two more wolves come in through the east gate.

### Making it in the editor

1. `uv run editor`, highlight the **Scenarios** group and press ctrl+n (or New). Give the name ("Wolves in
   the Park") and pick the map (City Park). The new scenario is empty and unsaved.
2. Write the briefing in the form. Scene tags go in the tags field, comma separated.
3. In the placer (the map under the form), move the cursor with the arrow keys and:
   - `f` adds a preset on the cursor's cell: pick a creature (`wolf_alpha`, then `wolf` three times) or a sheet from
     `data/settings/modern-city/fighters/`;
   - `o` adds an object (the baseball bat);
   - `s` adds a slot (Lead, Second, Third);
   - select an entry in the list beside the map, and Enter moves it to the cursor; Delete removes it.
4. Give each entry its fields in the form under the list: the side (`pack`, `players`), the slot's label, the
   lethality, a preset's attitude, and whether the AI plays it (on by default for presets, off for slots). A preset's `id` is what
   objectives call it by (`alpha`, to make "defeat the alpha" an objective).
5. Select a slot and press `z`, then Enter on two opposite corners (16,1 and 21,3): every slot of its side starts in
   that rectangle (a preset's too, which then starts anywhere in it). `c` clears a slot's cell and zone.
6. Press `+ objective` under the list: a new objective shows in the list ("Objective 1: ..."). Set its type
   (`survive`), its side (`players`, or pick a side the scenario has) and its fields (8 rounds), and the text the
   outcome is told with. Add the pack's `last_side` the same way. The arrows move the selected objective up or down
   (the first one met wins); `x` removes it. With none, the list says every side wins by being the last one standing.
7. Press `w` on the placer (or `+ wave`): a wave at round 1 appears. Set its trigger (`entered`, then `z` and two
   corners for the zone 2,14 to 15,22, and the side `players`), write its message, and with the wave selected press `f`
   on 38,11 and 38,12 to add its two wolves. Its fighters show in the list ("Wave 1: Wolf 4 (pack, AI) 38,11") and on
   the placer while the wave is selected; select one to give it a side or a zone (`z`), or `c` to bring it in by an
   exit.
   To send a preset or a wave's fighter somewhere, select it and press `a`, then Enter on two opposite corners: that
   is its [goal](#goals) (drawn on the placer while it is selected, and said in its fields); `A` clears it.
8. ctrl+s saves it, in a new uuid file of `data/settings/modern-city/scenarios/`. The right panel's checks must show no errors first.

![The scenario placer on Dogs in the Alley](images/scenario-placer.svg)

Every edit is one undo step: ctrl+z and ctrl+y. Changing an objective's type drops the fields the new type doesn't
take (ctrl+z brings them back).

## The fields

- `name` (required), `briefing` (shown in the picker and logged at the start) and `tags` (scene tags).
- `fog` (optional): the scenario's own fog over its map, `{"density": 0.6, "color": "#9aa4ac"}` as a map writes it
  ([Maps](maps.md#a-map-file)), or `false` for none even when the map has fog (a clear night in a foggy alley).
  Without it the fight has the map's fog. The editor's scenario form picks "as the map", "fog" (with its density and
  colour) or "no fog".
- `map` (required): a map's file, found in `data/settings/modern-city/maps/`, then in `data/` and the project folder (so `"alley.json"`
  is `data/settings/modern-city/maps/alley.json`). The shipped and editor-made maps have uuid file names, so the link is one
  (`"c9bd7732-....json"`); a link you write by hand may name any file, readable or not. The editor's map field picks
  maps by name and writes the file for you.
- `fighters`: the presets. Each has a `sheet` (a path such as `fighters/pete_rammer.json`, found next to the scenario,
  then in `data/` and the project folder, so that one is `data/settings/modern-city/fighters/pete_rammer.json`; shipped and editor-made
  sheets are uuid files, `fighters/<uuid>.json`, which the editor writes when you pick a fighter by name) or a `creature` (an id
  from `data/settings/base/common/creatures/`), either an `at` cell (for a large or huge one, the top-left cell of its square: the checks
  look at every cell of it) or a `zone` `[x1, y1, x2, y2]`, and optionally a `count` (see
  [A count of creatures](#a-count-of-creatures)), a `side`, `lethality`, `attitude` (how the AI plays them: aggressive,
  defensive, passive, avoiding or follow, [The AI](ai.md#attitudes)), `auto` (whether the AI plays them; default
  yes), an `id` that objectives can refer to, a `goal` zone the AI walks them to and holds (see [Goals](#goals)), a
  `greeting` (see [Greetings and triggers](#greetings-and-triggers)), and what it starts with (see
  [A fighter's loadout](#a-fighters-loadout)).
- `objects`: a common object's `name` and an `at` cell.
- `slots`: the player's fighters. A `label`, optionally a `side`, `lethality`, `auto` (default no), and either an
  `at` cell or a `zone` `[x1, y1, x2, y2]` (two opposite corners, both included). A slot with neither goes through
  the placement screen. All the slots of one side share one zone.

### A fighter's loadout

A preset or a wave fighter can say what it holds, carries and wears in this scenario. Each of the three replaces that
part of what its sheet or creature starts with, and one left out keeps that part:

- `holding`: one object record, in hand (`null` is refused: leave it out for the fighter's own).
- `pack`: a list of object records (equal stacks merge), so a barman can stand behind the bar with drinks and money to
  sell ([Value and trade](objects.md#value-and-trade)). `"pack": []` means they carry nothing.
- `worn`: a list of object records tagged equipment.

```json
{"creature": "woman", "count": 6, "zone": [9, 19, 10, 21], "side": "raiders",
 "holding": {"name": "kitchen knife", "tags": ["sharp", "swingable"], "damage": "1d6", "damage_stat": "STR|TEC", "value": 6}}
```

Every fighter a `count` makes gets its own copy, and a wave's fighters arrive with theirs each time the wave comes. The
checks look at a loadout as at a sheet's starting one, counting the entry's `pack` and `worn` or, where it has none, its
sheet's or creature's: nothing bulky in the pack, no more than 2 x STR + 2 of load, a pack only on a humanoid, equipment
only in `worn` and one piece a slot. A preset's pack also gets a warning for an object with no `value` ("barman: hip
flask has no value: it is not for sale"); a wave fighter's doesn't. A problem shared by a `count`'s clones is said once.

The editor's form has a field for each, by common object: see [the editor](editor.md#scenarios).

### A count of creatures

A preset or a wave fighter that is a `creature` takes a `count`: that many of it, written as one entry and named as the
fight will name them (Woman 1 to Woman 6, the next woman being Woman 7).

```json
{"creature": "woman", "count": 6, "zone": [9, 19, 10, 21], "side": "raiders", "lethality": "dead"}
```

A preset with a `count` above 1 needs a `zone`, since several can't stand on one cell; a sheet is one person and takes
no `count` above 1, nor does a preset with an `id` (objectives name one fighter). A preset's zone is only where it starts: each one
takes the free cell nearest the zone's centre once every entry with an `at` has its cell, a big one a square all inside
the zone. Unlike a slot's zone it needs no `side`, and joiners and reinforcements of its side don't arrive there. A wave
that comes more than once brings the whole count every time.

In the editor, select a creature preset or wave fighter and type in its `count` field (empty or 1: one); the entry list
says "Guard dog ×6". `z` marks a preset's zone on the placer, as it does a slot's, and the placer shades it; Enter won't
move a preset with a count onto one cell, so mark another zone instead.

On a map with [levels](maps.md#levels), a cell above the ground level has a third number, its level (`"at": [7, 4,
1]`: 7,4 on level 1), and a zone a fifth (`"zone": [1, 1, 3, 3, 1]`); that goes for presets, objects, slots, wave
fighters, `reach` zones and `entered` triggers. Without it a cell or a zone is on the ground level, so a scenario on a
map without levels reads as before. A level the map doesn't have is an error in the checks.

## The party zone

`party_zone` (`[x1, y1, x2, y2]`, a 5th number for a level) is where a world's random encounter puts the party: every
living fighter on a free cell of it, picked at random, awake. A scenario used as an encounter needs one, with at least
six free cells (a party can be six); its slots then only say which side the party is on, and the slot screen isn't
shown. Played any other way (from the menu, a campaign, a world's place) the scenario ignores it. The difficulty
rating places the party in it too, as an encounter would. The checks refuse a party zone off the map or with no cell to
stand on. In the editor, `y` on the placer marks it (Enter on two corners), `Y` clears it.

## Greetings and triggers

Three fields only a world's [peaceful place](worlds.md#peaceful-places) reads; played any other way (from the menu, a
campaign, an encounter) the scenario ignores them and plays as a straight fight.

- A preset's `greeting` is what they say when a party fighter talks to them: `{"text": ..., "choices": [...]}`, each
  choice `{"text": ..., "then": ...}` with `then` one of `end` (the talk closes; the default), `leave` (the party
  leaves the place) or `fight` (a fight starts, the one talked to fighting it whatever their attitude). Without
  choices the talk just ends. Talking needs the preset to be up and next to the fighter, and an `id` for the place to
  remember them by.
- `triggers` is a list of zones (`[x1, y1, x2, y2]`, a 5th number for a level), or `{"zone": [...], "text": "..."}`: a
  party fighter who walks into one in peace starts the fight, and the place says the text ("That's staff only.").
- A preset's `night` is where they are when the place opens at night ([Night](worlds.md#night)): `present` (the
  default), `absent` (gone home: not placed, and nothing is remembered against them) or `asleep` (on their cell,
  prone, not trading; a word wakes them, a fight wakes them prone and dazed for a turn).

```json
"fighters": [
  {"id": "barman", "creature": "man", "at": [12, 4], "side": "bar", "attitude": "passive",
   "greeting": {"text": "What'll it be?", "choices": [{"text": "Two beers.", "then": "end"},
                                                       {"text": "Nothing. We're leaving.", "then": "leave"}]}}
],
"triggers": [{"zone": [9, 4, 16, 9], "text": "Behind the bar is staff only."}]
```

The checks refuse a preset's `night` other than those three ("presets: barman: night must be present, absent or
asleep"), a greeting with no text, a choice with no text or another `then`, and a trigger zone off the map,
with no cell to stand on, or over one of the party's slots (the party would start a fight as it walks in). In the
editor a preset has a greeting field and an answers line (`Two beers.; Or what? > fight`: `;` between answers, `>
leave` or `> fight` after one) and an "at night" select, and `x` on the placer marks a trigger zone (Enter on two
corners), `X` clears them; a trigger's text is written in the JSON tab.

A world's fight that starts at night gets the scene tag `dark` on top of the scenario's `tags`
([Night](worlds.md#night)): an action with `requires.env_tag: "dark"` works only there.

## Objectives

Each objective has a `type`, the `side` it is for (a `finish` may leave it out), an optional `text` (how the outcome is told: "Players win: they
held out until the wardens came") and the fields its type needs. They are checked after every turn and at the start of
every round; the first one met, in the order listed, ends the fight.

| Type | The side... | Fields |
| --- | --- | --- |
| `last_side` | wins when everyone still able to fight is on it | |
| `defeat` | wins when every one of `who` (preset ids), or every enemy, is out of the fight or fled | `who` (optional) |
| `survive` | wins when round `rounds` + 1 begins with one of them still able to fight | `rounds` |
| `escape` | wins when `count` of them have run for it (default: all of them) | `count` (optional) |
| `reach` | wins when one of them ends a turn inside `zone` | `zone` |
| `take` | wins when one of them ends a turn holding the object named `object` | `object` |
| `protect` | **loses** when one of `who` is out of the fight | `who` |
| `finish` | its runners race to `zone`: wins when `count` of them (default: every runner still running) have finished, loses when nobody did | `zone`, `count` (optional) |

A scenario with no objectives ends like a free fight: the last side standing wins. After the outcome, `K` keeps
playing with no more objectives.

## Courses

A `finish` objective makes a course: a route to a finish line over gaps, traps and obstacles, run alone, as a race or
with someone in the way.

- **The runners** are the fighters of its `side` who aren't traps (presets, slots and wave fighters alike); with no
  `side`, everyone in the fight who isn't a trap races ("first across wins": `"count": 1`).
- **Finishing.** A runner who ends their *own* turn inside `zone`, able to act, finishes: the round is recorded, they
  leave the map and take no more turns. Being shoved into the zone on someone else's turn doesn't count; they finish if
  they end their next turn there. Taking the turn back puts them back on the map.
- **The outcome** lists the finish order with each runner's round ("Players win: they made it: Aida Grassi in round 4,
  Zoie Ross in round 6"). With a `count`, it is met as soon as that many have finished; else when every runner has
  finished or can't run any more (down, out cold, fled, dead): a win when one made it, a loss ("nobody made it") when
  none did. Without a side, the winning side is the first finisher's.
- **Mixed with a fight.** A runner who finished is not beaten: `last_side` and `survive` count them as standing,
  `defeat` and `protect` as safe, `escape` not as fled. So runners can race for the line while guards try to stop them,
  each side with its own objective, the first met in the list ending the fight.
- **One runner is enough.** A scenario with a `finish` objective needs only one fighter who isn't a trap; a lone
  runner's every turn is a new round, so the round they finish in is their score.
- The sub-title shows how many runners have finished: "Finished 1/3".
- The runners' AI heads for the line (their goal, below) and jumps where it pays ([the jump](actions.md#the-jump)).

The shipped **Rooftop Run** (one to four runners, nobody in the way) and **Rooftop Chase** (the same with two guards
out to stop them) are on **Rooftops**: the street on the ground level, the roofs of a block on level 1 with gaps of
open air one to four cells wide between them, fire escapes from the street to the roofs, air conditioning units and
crates to jump or climb over, loose tiles and broken skylights.

**The Gauntlet** (one to four runners) is the hard one, on a map of its own: the course on level 1, west to east, and
the pits on the ground level below it.

- **Push plates:** a walkway one or two cells wide with a dog-leg and open air on both sides, and spring plates that
  throw you two cells sideways into the air unless you pass an AGI check (7; the hidden ones 9). Jump the ones you
  see, or chance them.
- **Spiked pits:** a floor cut by trenches one to three cells wide, spikes at the bottom.
- **Pillars:** one-cell pillar tops in a zigzag, gaps of one and two cells between them.
- **The finish stretch:** a gap of two that lands on spring plates throwing you back into it, then the line.

Each section has a walled pit room of its own under it, its floor strewn with rubble (slow going). A fall drops you
into that section's pit, and its only stair comes up on the platform that ends the section: you lose the section,
not the course, and you can't run along the bottom past the next one. A runner who can't make the jumps drops into
the pit on purpose ([jumping down](actions.md#the-jump)) and climbs out at the end, paying in damage and rounds;
the AI does the same when going down is the shorter way to the line.

## Waves

A wave brings `fighters` (like presets, with an `at` cell, a `zone`, or neither to come in by an exit, and a `side`,
`lethality`, `attitude`, [`goal`](#goals), `auto` and [`count`](#a-count-of-creatures) of their own) once, when
its `when` holds:

- `{"round": 4}`: at the start of round 4;
- `{"entered": [x1, y1, x2, y2], "side": "players"}`: when one of that side ends a turn in the zone;
- `{"down": "players", "count": 2}`: when that many of the side can no longer fight.

Its `message` is logged as a narrator line when it arrives, so it has no digits ("A fourth dog slips out of the back
door.").

A wave can come again: `"times": 10, "every": 2` brings the same fighters ten times in all, the first when `when`
holds and then at the start of every second round after that ("every two rounds a new thug arrives, ten times"). Its
fighters are creatures (a sheet is one person, who comes in once), each arrival spawning new ones, and every arrival
says the same message. In the editor, a wave's `times` and `every` fields set them.

## Goals

Without one, the AI goes after the enemies: a fighter with nobody near walks up to the nearest one, and one who can
shoot stays where it is and fires. A `goal` sends a fighter somewhere: a zone written like `zone`
(`[x1, y1, x2, y2]`, a fifth number for a level), on a preset or a wave's fighter.

```json
{"creature": "rifleman", "count": 8, "zone": [3, 2, 4, 21], "side": "west", "goal": [43, 2, 47, 21]}
```

- A fighter with no `goal` of its own takes its side's first `reach` or `finish` objective's zone, if the scenario has
  one (so a side told to reach a place heads for it), else, unless it is a trap, the zone of a `finish` with no side.
  Slots, which have no `goal`, take it the same way.
- A gap the fighter can jump counts as a way across: its length, plus ten steps for each failed try a success takes on
  average, for a jump at least 30% likely. A runner jumps the narrow gaps and goes round the wide ones.
- A drop into open air counts as a way down: twelve steps a level fallen (twice that onto spikes), so a runner who
  can't jump a section drops into its pit when walking out of it is the shorter way.
- On the way, every step a move gains towards the zone counts for a little, on any move: a step forward and a shot in
  the same turn beats the shot from where they stand, but a clearly better blow (finishing someone off) still wins.
  With nobody near, or only enemies they can shoot at from afar, they march on the goal instead of the nearest enemy.
- Once there, they hold it: a move out of the zone costs more than any step forward is worth, so they stay and fight
  from there; with nobody near, they wait in it.
- Attitudes come first: an aggressive or defensive fighter heads for its goal (a defensive one even though nobody has
  attacked it yet); a passive, avoiding or follow one ignores it and plays its attitude.
- The fight keeps everyone's goal in its settings, so a resumed fight keeps them; a wave's fighters bring theirs in
  when they arrive. The goal never changes what the rules allow, only what the AI picks.

The shipped **Battlefield** sends the west platoons, and every platoon that comes up after them, across the river:
their goal is the colossus's trench and the field behind it (43,2 to 47,21).

## A rescue

A hostage who follows their rescuer out: the `woman` on the players' side, playing `follow`, and an objective that
the players lose if she is out of the fight and win once they are out the door.

```json
"fighters": [
  {"creature": "thug", "at": [12, 4], "side": "gang"},
  {"creature": "woman", "at": [14, 5], "side": "players", "attitude": "follow", "id": "hostage"}
],
"objectives": [
  {"type": "protect", "side": "players", "who": ["hostage"]},
  {"type": "escape", "side": "players"}
]
```

The AI keeps her next to the nearest aggressive or defensive player and runs for it when they do; with nobody left to
follow she heads for the door on her own. The thug leaves her alone while a player is still standing.

## How hard is it?

The editor's scenario panel and `fights-rating` answer the questions a DM asks before a fight, all from fights the
AI plays on every side (a relative measure: a person plays differently).

- **The scenario's level**: the level at which a party of reference fighters (every stat at that level), one per
  slot of the party's side, wins it half the time. "Level 6 for 3" means three level-6 people win it half the time.
  The party's side is the side of the first slot, unless you name another.
- **Its difficulty for a party**: the scenario played out 48 times with your party in the party side's slots (in
  order: a smaller party leaves the last slots empty, a bigger one leaves its last members out; the other sides' slots
  stay empty), with initiative, rounds, waves, objectives, traps, lethality and attitudes as in the fight screen. A
  fight with no outcome by the end of round 40 is a draw. It reports the **score** (wins plus half the draws), the
  deaths per run, how often someone of the party went down, knockdowns, HP left, rounds, and a line per fighter of
  every side: how often they went down, died, were out cold or fled, their HP left, damage dealt and taken, and the
  moves they used. A wave's fighter that came only in some runs says in how many.
- **A party's level**: the level of a party of reference fighters of the same size that it ties with on the arena
  ("level 7.5 for 3"). A party of one is its strength rating.

The **band** is the first that matches, with S the score, D the party's deaths per run and Dn the share of runs in
which someone of the party went down:

| Band | When |
|---|---|
| deadly | S below 50%, or D at least 0.5 |
| hard | S below 80%, or D at least 0.1, or Dn at least 50% |
| easy | S below 95%, or Dn at least 10% |
| trivial | otherwise |

With few runs the score is rough: the band range ("hard (deadly to easy)") is what the score's uncertainty allows.
A **quick** comparison sets the party's level against the scenario's for the same number of fighters, without
playing it: two levels or more above is trivial, half a level to two easy, down to one below hard, else deadly. It is
an estimate; the playout is the real answer.

```bash
uv run fights-rating --scenario "Wolves in the Park"                                    # its level, for its 3 slots
uv run fights-rating --scenario "Wolves in the Park" --size 2                           # ... for 2
uv run fights-rating --party "Aida Grassi" --party "Zoie Ross" --scenario "Dogs in the Alley"   # its difficulty for them
uv run fights-rating --party "Aida Grassi" --party creature:wolf                        # the party's level
uv run fights-rating --party "Aida Grassi" --party "Zoie Ross" --scenario "Dogs in the Alley" --quick
uv run fights-rating --party-status data/logs/my_campaign --scenario "Dogs in the Alley"        # the party as it is
```

`--party` takes a sheet's name or file, or `creature:ID`; `--party-status` takes a campaign's folder and rates its
living party with the HP, knockdowns and conditions they carry (the dead are left out). `--side` names the party's
side, `-n` the runs (48 for a difficulty, 16 a rung for a level), `-j` the runs played at once. The editor's panel
shows the scenario's level a moment after your last change, and its difficulty for the fighters you type in the
form's **rate for** field ([The editor](editor.md#scenarios)).

## Checks

The editor checks a scenario as you build it, and the fight screen refuses to start one with errors (the picker dims
it). Errors: an unknown creature, object or sheet, a cell off the map or on a wall (for a big fighter, any cell of its
square: "Cyclops 1: cell 4,4 blocks (the wall)"), two entries on one cell, a zone
too small for its slots, a preset's zone off the map or with no room left for one placed in it ("Woman 7: zone 9,19 to
10,21 has no room left", found by placing them as the fight will, so a big fighter stranded by the one before it counts), two zones for one side, two presets with one name, fewer than two fighters who aren't traps (one is enough
with a `finish` objective), a `finish` without a `zone`,
an objective or wave that names something that isn't there, a `goal` off the map or with no cell to stand on, an
unknown `attitude` (naming the five), a digit in a wave's message, a `times` without an
`every` (or the other way round), a sheet in a wave that comes more than once. Warnings: no slots, an
objective for a side with nobody able to fight, a large or huge preset whose square can walk to nobody from where it
starts (a room whose only door is one cell wide), and the map's own warnings. A big wave fighter whose cell is taken
arrives on the nearest cell where its whole square is free.

Five shipped scenarios are worth reading: **Dogs in the Alley** (escape or defeat, a fourth dog in round 4),
**Wolves in the Park** (above), **Death Match** (two slots at opposite gates, blade traps, lethality dead),
**Dragon's Lair** (a party of four against a huge dragon on its hoard, two drakes once you are in the cave, and a
tunnel too narrow for the dragon to follow) and **Foundry Floor** (the same party against a huge siege mech in its
assembly bay, two security androids once you are on the floor, and a service corridor the mech can't enter). **Battlefield** is an all-AI battle of one machine against an army, on the map of that name: a huge war colossus alone on the east bank, and on the west two platoons of ten soldiers (eight riflemen, a sniper, a mortar) in the trench and the rear trench. A wave with `times` 6 and `every` 5 brings another platoon on rounds 6, 11, 16, 21, 26 and 31. The west wins by bringing the colossus down (`defeat`), the colossus by clearing the field (`last_side`), so the reinforcements only count while some of the army still holds out. The river has no bridge or ford: whoever crosses wades.
