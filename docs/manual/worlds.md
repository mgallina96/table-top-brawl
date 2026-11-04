# Worlds

A world is a place to walk, like a tabletop campaign with a map on the table: a region, the city in it, the streets of
the city, and places in them where a fight can break out. The party moves across the map as one token, the clock moves
as it goes, and you choose where to go in. One playthrough of a world is a **chronicle**: it keeps only what happened
(where the party is, the time, who is hurt, which places are done), and reads the world afresh every time it opens,
so the author can go on editing the world while a chronicle of it is under way.

Worlds are JSON files in a setting's `worlds/` folder (`data/settings/modern-city/worlds/`). One ships: **Harbor
County**, a river county with its harbor city, where dogs keep a back alley and wolves come into the park.

## Playing one

The start menu's **New** → **New world** lists the worlds of the worlds folder (or `--worlds DIR`), beside a summary of
the highlighted one: its briefing, the party, how many maps and places it has, and its start map. One with a problem is
dimmed with its first error and can't start. Enter starts it, as `--world` does.

```bash
uv run fight --world "Harbor County"
uv run fight --world "harbor county" --auto "Aida Grassi"
```

First comes the party screen, as for a [campaign](campaigns.md#picking-the-party); then the world screen.

A world plays in the browser too (`uv run fight --web --world NAME`, `--web --resume` of a chronicle's folder, or New
world and Resume in the web start menu): the same screens, keys and saves, cell for cell. The save keys (`F5`, `F9`,
`ctrl+s`, `ctrl+l`) work there as in the terminal: the page keeps the browser from reloading, saving the page or
moving to the address bar ([The start menu in the browser](command-line.md#the-start-menu-in-the-browser)).

### The world screen

![Harbor County's world screen](images/world-screen.svg)

- **The map** (`m`): the party's map, the party drawn as `@@`. Cells the party hasn't seen yet are blank. The cells
  the party reaches this turn are shaded; the arrows move the cursor and Enter moves the party there.
- **The info pane**: the map's name and the party's cell, the clock ("Day 3, night"), the party's pace, whether
  the short rest is ready, and the **purse**: the money the living party carries, in the hand and in the packs
  ("Purse: 42 dollars"); each fighter's own money shows on their line with what they carry.
- **The party** (`p`): each fighter with HP of max, wounds, what they hold and carry, and who plays them; the dead are
  struck through. `a` hands the highlighted fighter to the AI or takes them back.
- **Ways in**: the entries and road ends of this map the party has seen; `>` marks the one the party stands in.
- **The log** (`l`): the briefing, every move, every way in and out, each rest, encounter and place's result in a
  line of words and, after a load, what the world no longer had.

The keys: Enter moves, `e` enters the entry the party stands in (or takes the road whose end it stands in), `x` leaves by the exit the party stands on, `w` waits,
`s` sleeps, `t` tends the party, `r` trades (the highlighted fighter with a companion: the
[trade panel](objects.md#value-and-trade), free between companions; it takes no time), `u` takes back the last command, `j` opens the
[journal](#stories-arcs), `D` toggles the **DM view**, and ctrl+q quits (everything is saved as it happens).

### Moving and the clock

A move turn takes the party up to its **pace**: the average of the living party's base speeds (a sheet's `speed`, else
2 + AGI ÷ 3), rounded half up. The fast help the slow. Each step costs the cell's `cost` (a river may cost 3, hills 2),
and walls block. However far the party goes, one move turn adds the map's `turn` to the clock: 14 half-days on a region
where a turn is a week, 1 in a city.

The clock counts half-days: it starts on the morning of day 1, and every other half-day is a night. Entering and
leaving take no time, and neither does a fight.

A map whose turn is one half-day (a city) is a **short-turn** map; a map whose turn is longer (a region's week) is a
**long-turn** map: its turns include the nights, so they include the party's sleep (see below).

### Night

On a short-turn map the night changes how the party plays:

- **Less sight.** A move made at night (the clock at night when it starts) sees only the map's `night_sight` around
  its way, and so does arriving on the map at night: by default half its `sight`, rounded down, at least 1. A lit
  city can set `night_sight` as high as its `sight`. A long-turn map has no night of its own (a turn of a week keeps
  the half of the day it started in) and always sees its `sight`.
- **The narrator says when it changes**: "Night falls." after a move or a wait that goes from the day into the night,
  "Day breaks." after one that goes from the night into the day. A sleep keeps its own words.
- **Shops shut.** A shop trades by day unless its `hours` say `night` or `always`: at night the trade panel refuses
  ("Vince has shut up shop for the night.") and a dialogue's answer that opens it is greyed out with the same words.
  The shopkeeper still talks.
- **People go home or sleep.** In a peaceful place entered at night, a preset (or an NPC) whose `night` is `absent`
  isn't there (gone home: nothing is remembered against them, and they are back by day); one whose `night` is
  `asleep` lies on their cell, prone, drawn with a "z" ("Lz"), and doesn't trade. Talking to a sleeper wakes them
  ("The barman wakes up.") and the talk goes on as usual (undo puts them back to sleep). A fight that starts in the
  place wakes every sleeper: they start it prone and dazed for a turn ("The barman wakes with a start."). That is
  the edge of a party that comes at night.
- **Fights in the dark.** A fight that starts at night (a place entered at night, an encounter in the camp, a group
  met on a short-turn map at night) has the scene tag `dark`. No rule reads it yet, but an action can ask for it
  (`requires.env_tag: "dark"`), so a night-only move works only in such a fight. A long turn's encounter is never
  dark.
- **Groups notice less.** At night on a short-turn map a roaming group notices the party only within half its sight
  (rounded down, at least 1), and the player sees a token only within the party's night sight.

The clock doesn't move inside a place: a visit is all night or all day, as the party found it.

### Resting

Nothing heals between fights in a world: only resting does, and actions and consumables for wounds.

- **Wait** (`w`): the party stays where it is for one turn of the map. On a short-turn map, the first wait after a
  full sleep is the **short rest**: every living fighter gets half their max HP back (never above it); the next waits
  only pass time, until the party sleeps again.
- **Sleep** (`s`), anywhere on a short-turn map: every living fighter gets their HP and stamina back in full, loses
  their conditions (but `wounded`), gets every action charge back and can be patched up again; the short rest is
  ready, and the clock goes to the next morning, whichever half the party lay down in. Knockdowns (wounds) don't heal
  in a night: only mending does.
- **Long turns**: on a long-turn map every move and every wait includes the nights' sleep, after the turn's encounter
  if any. `s` is refused there ("a long turn sleeps already").
- **Tend** (`t`): the highlighted fighter plays a recovery action on themselves or another living fighter of the party,
  outside a fight: patching up (`patch_up`: a WIT check, once per patient between two sleeps), a consumable from their
  hand or pack (a first aid kit, a bandage), or one of their own actions that has `charges`. An action with no limit
  (a heal with no charges) is never offered; nor is anything that isn't `recovery`. Tending takes no time and draws no
  encounter.

### The risk of the road

An overworld map can carry a **risk** layer: a digit per cell, `0` safe to `9`, ten times the digit in percent
(painted in the map editor). Sleeping rolls the camp cell's chance; on a long-turn map, every move and wait rolls the
average chance of the cells the party stood on during it (each cell entered, not the one it started from). Walking a
city by day rolls nothing: choose where to camp, and which way to go.

On a hit, the cell's **encounter table** picks what comes: the table of the area painted on the cell, else the map's
default table, its entries weighted, those with `when: night` only at night (a sleep's encounter is at night; a long
turn's at the half the clock showed when it began). The encounter is a scenario fight with the whole living party,
each fighter placed at random in the scenario's party zone, awake and as hurt as they were. The fight ends at its
outcome:

- **won**: the party sleeps the night it was about to (or the long turn's nights);
- **lost or fled**: a rough night: the clock moves on, but nothing heals and the short rest stays as it was;
- **nobody left**: the chronicle is over.

A quit in the middle of an encounter keeps the rest it owes: resuming reopens the fight, and winning it sleeps the
night.

### Roaming groups

Some trouble can be seen coming. A map's **groups** walk it as tokens (two letters in red, "WW" for the wolves), each
inside its own **home** zone, which it never leaves. The player sees a token only while it is within the party's sight
(its night sight at night; the cursor on it names its group in the info pane); a group out only by night (`when`) is
nowhere to be seen by day, and a beaten one is gone. On a long-turn map the half of the day never changes while the
party is there (a turn is a week), so a group's `when` there decides whole visits: the check warns about it.

- **They move when you do.** After every move, wait or sleep on their map, each token moves once: towards the party
  when it sees it (the cheapest way, as far as its pace allows, stopping at the edge of its home), else a few cells at
  random inside its home. Entering, leaving, taking a road or tending moves nobody, and tokens on a map the party isn't
  on stay where they were.
- **Touching one starts its fight.** A move stops on the first cell of its way next to a token ("The party runs into
  the wolves."), and a token that ends its move next to the party catches it ("The wolves catch up with the party.";
  at the camp: "The wolves close in on the camp in the dark."). The fight is the group's scenario, played as an
  encounter: the whole living party in its party zone. A command that meets a group rolls no other encounter.
- **After it.** A win beats that token: "The wolves won't trouble the road for a while." It comes back on its home
  after the group's `respawn` days (never without one). Any other result with someone alive puts the party back where
  the command began ("The party falls back."), and that token leaves it alone for the party's next command there. A
  sleep or a long turn the group interrupted owes its rest as for any encounter.

Harbor County's wolves, two tokens in the woods of the county, are out day and night (the county's turn is a week).

### Ways in and out

An **entry** is a zone of the map. Standing in it, `e` goes down into the map it leads to (a city from the region, a
district from the city), arriving at the entry's arrival cell, or into a **place**. On a map below the start, standing
on a cell tagged `exit` (a road out of town), `x` goes back up to the map above, at the entry that led down.

A **road** links two maps side by side, such as two cities on the same coast: walking out of one city's east gate
leads into the next city's west gate without going up to the county. Standing in either end's zone, `e` takes the road
to the other end. Most roads are a seam between neighbouring maps and take no time; a long road (a week along the
cliffs) is a long turn of its own: it may meet an encounter on the way, and the party sleeps the nights. Either way the
party arrives at the far end. A road doesn't change the way up: `x` from a city reached by a road still goes up to the
map that city lies in. In Harbor County the coast road leaves Harbor City by its east edge and comes into Gull Cove
from the west.

### Places

A place is a [scenario](scenarios.md) fight. Entering it opens the slot screen with the living party; the fight is played
as a scenario fight that ends at its outcome (no `K`), and Enter goes back to the map, the party where it went in. A
place is **done** after a win (unless it says `once: false`): entering it again only says its done text.

Nothing heals between places. Each fighter comes back as the fight left them: their HP, their knockdowns and wounds,
the object they hold and their pack; their stamina is full and their conditions are gone. The dead are gone for good.
With no one alive the chronicle is over: "No one is left to go on."

### Peaceful places

A place with `peace` is somewhere you walk into, not a fight: a bar, a camp, a shop. `e` takes the whole living party
in (no slot screen) and the fight screen opens on the place's scenario **in peace**: everyone where the scenario puts
them, no initiative, no turns. The sub-title says "In peace".

- **Walking.** The highlighted party fighter is the one the turn panel is about; Enter (or a click) on another party
  fighter on the map highlights them, `Y` goes to the next one. Enter on a free cell walks the highlighted fighter
  there, any distance, as long as a way leads there: no turn, no roll, as often as you like. The people of the place
  stay where they are.
- **What peace offers.** The action list holds only picking things up, trying the lock of, looting and putting
  into a container in reach ([Containers](objects.md#containers-and-locks)), and the limited recovery actions the
  world map's tending offers (a kit, patching up, helping someone up): `x` plays one at once, outside any turn.
- **Talking.** `y` talks to the one next to the highlighted fighter who has something to say (the target, when there
  are several): their greeting and your answers. An answer closes the talk, takes the party out of the place, or
  starts a fight with the one you were talking to.
- **Trading.** `T` opens the [trade panel](objects.md#value-and-trade) with someone next to the highlighted fighter:
  a companion (free), or someone up, humanoid and not hostile (not holding a grudge, not provoked, not aggressive),
  who buys and sells at the objects' values with the money they carry (the target, else a list when there are
  several). A settled trade rolls nothing and starts nothing. The AI never trades.
- **Picking a fight.** `F` shows the highlighted fighter's whole action list. An attack on someone of the place, played
  from it with `x`, starts the fight: initiative is rolled for everyone, the attack lands first (the opening blow) and
  the round then starts from the top. Walking into a place's trigger zone (behind the counter) starts it too, and the
  place says why.
- **The fight** is an ordinary fight on the same map, everyone where they stood, but the scenario's objectives don't
  count. It **calms down** when nobody of the place who still wants to fight is up (a passive barman hiding behind the
  counter doesn't keep a brawl going; the bouncer does until he is down): the screen is back in peace, everything as
  the fight left it, and a party fighter who ran out comes back in by the door. It is **lost** when nobody of the
  party is up: the visit ends as a lost place, and Enter goes back to the map.
- **Leaving.** In peace, with a party fighter on an exit cell (the door), `L` takes the whole party back to the map,
  where it went in, as after any place (downed fighters are carried). `L` does nothing while a fight is on.
- **Undo.** In peace `u` takes back the last walk, pick-up, try at a lock, loot, tending, talk or trade. It never takes back a fight that has
  begun; inside the fight it works as in any fight, back to the fight's first turn.

A peaceful place is never done: go back as often as you like. It remembers a few things between visits: who died
there (never there again), who ran away (gone for good), who the party attacked and who survived (they hold a grudge:
the next visit starts in a fight at once, "The bouncer remembers the party"), and what lies on its floor (a bottle
dropped by the door is there next time, in place of the scenario's objects; a till emptied stays empty, a lock
opened stays open), and what its people carry (what you bought from the barman is gone from his shelf, the money you
paid is in his pocket). Where people stood and how hurt they were
is not remembered: they are back on their cells, fresh.

The chronicle tells a visit in a few lines: "The party walks into the Lantern.", "Aida Grassi talks to the barman.",
"Aida Grassi gets the till open.", "Aida Grassi takes some dollars from the till.",
"Aida Grassi buys painkillers from the barman.", "Aida Grassi sells a kitchen knife to the barman.",
"A fight breaks out in the Lantern.", "Things calm down in the Lantern.", "The party leaves the Lantern." Walking about
leaves no line (a trade between companions on the map says "Aida Grassi gives two bandages to Zoie Ross."; the
amount paid is never told). Harbor County's **The Lantern**, a dive bar in the harbor city, is one: a passive barman
with things to say and hip flasks, moonshine and painkillers to sell, a regular, a defensive bouncer by the door, staff only behind the bar, and a locked till at the end of
the bar, in reach from the gap in the counter. Dogs in the Alley has a locked locker in its corner.

### People, dialogue and shops

A world's **people** (`npcs`) are persistent: the barman is there every time the party comes in, until the night they
kill him, and then he is never anywhere again. Each lives in a place, standing in for one of its scenario's presets
(on its cell and side; the scenario played on its own keeps its plain preset) or on a cell of its own, named by the
NPC's name. What becomes of them is remembered for the whole world, not the place: dead, gone (fled), holding a
grudge (the next visit opens in a fight, "Dez remembers the party"), or joined the party; and what they carry.

- **Dialogue.** `y` next to someone with a dialogue opens it on the talk screen: their line, and your answers. An
  answer you can't know of yet is not shown (it needs a world flag); one you can't afford or whose objects you don't
  carry is greyed out with the reason ("you don't have the money", "he doesn't have it"). An answer can set a world
  flag, give or take objects and money, open the trade panel (`trade`), have them join the party (`join`, refused
  when the party is six: "the party is full"), start a fight, tell you where a place is (its door's cells are seen
  on the map), or start one of the world's [stories](#stories-arcs) (`start_arc`, greyed out once you know about it:
  "you already know about it"); then it goes on to another line or ends the talk. Each answer is one line of the chronicle ("Aida
  Grassi talks to Vince.", "Aida Grassi hears where to find the back alley.", "Dez joins the party.").
- **Shops.** A shopkeeper sells at its `markup` (the value times it, rounded up: painkillers worth 8 cost 12 at 1.5)
  and buys at its `discount` (rounded down). The trade panel shows those prices; what you pay is worked out once,
  on what changed hands when you press Enter, so moving something across and back costs nothing. A shop's `daily`
  stock is back up to its count on every new day, the rest is sold for good, and its money is back to its base.
- **Haggling.** In a shop's trade panel, `h` haggles: a WIT roll (d10 + WIT) against the shop's `haggle_dc`. Making
  it halves the gap between its prices and the value for the rest of the visit; missing it changes nothing. A shop
  haggles once a visit, whoever asks ("he won't haggle again today").
- **Undo** takes back a talk with what it did (a flag, a rumour heard, an object given), but not one that made
  someone join or started a fight ("words can't be taken back now"); a haggle taken back and tried again rolls the
  same.

Harbor County's Lantern has two: **Vince** the barman (a shop with three hip flasks every day and two painkillers,
open by day; ask him whether he has seen anything odd, or whether there is any work going; at night he sleeps behind
the bar) and **Dez** the bouncer. The regular goes home at night.

### Stories (arcs)

A world can tell several stories at once, like a tabletop campaign the DM keeps adding to. Each story (an **arc**) is
an ordinary [campaign](campaigns.md) file, still playable on its own; the world says where each of its steps happens.

- **Starting.** An arc starts when a talk's answer starts it (the default), with the chronicle, when a world flag is
  set, or when the party walks into a given place (its first step there is played at once). The chronicle says so: "A
  new story begins: Night Shift."
- **A step replaces its place.** While a step of an arc is waiting at a place, going in there plays the step's fight
  instead of the place's own: the slot screen, then a straight fight with the step's briefing, even at a peaceful
  place, and even at a place that is done. Once the step is played the place is itself again (a step's win doesn't
  make the place done). The step's result, flags, joins and way on are the campaign's: the next step waits at its own
  place, or the story is over ("Night Shift is over." and the ending's text).
- **Deadlines.** A step may wait only so many days. Once that time has passed on the clock and the party hasn't gone
  in, the step is late: the story takes its `late` way on, or ends ("Too late."), and the chronicle says what was
  missed ("Too late: Across the park to the north gate..."). A fight in progress is never late, and taking back the
  wait that made it late brings the step back.
- **Flags.** An arc's flags are its own: Night Shift's `boss_spared` is the world's `night_shift.boss_spared`, which a
  dialogue can test by that name. Inside the arc, `world.heard_about_alley` reads a world flag.

**The journal** (`j`) lists the stories started: each one's name, the story so far (each step with its place, how it
went and its text), then the next step's briefing, the place to go and, with a deadline, the night it is due; or its
ending, once over. On the map an entry leading to a step that is waiting is marked `!!` (and named in the ways in);
the DM view adds the arcs' and the steps' ids.

![The journal on Harbor County's world screen](images/journal.svg)

Harbor County has one: **Night Shift**, the shipped campaign, its alley at the back alley, its park at the park and
its mezzanine at the warehouse on Ninth. Vince starts it ("Any work going?"); once the alley is cleared, the park
waits two days, and a party that dawdles finds the wolves have had their fill.

### The DM view

`D` shows everything: every cell of the map, every entry with its id, where it leads and whether its place is done,
every road end labelled with the road's id and the map it leads to ("coast_road → cove"), every group token (dim when
the player wouldn't see it) with its home zone shaded and, under Groups, each token's id, cell and state ("wolves
17,8  active", "asleep by day", "beaten until day 12", "sated"),
the risk as a heat (no colour for `0`, warmer for higher digits) with the cursor cell's area and chance in the info
pane ("risk at 9,4: the docks, 50%"), the world flags set and what became of each NPC ("Vince: at home", "Dez:
hostile"), and "DM view" in the title. The commands are the same, and three keys of its own run the world as its
DM ([Running a world as its DM](dm.md)): `M` the DM menu (give, take, heal, move the party, flags, NPCs, encounters,
results, stories, hidden notes), `R` the overlay (none, the risk heat, the danger of each place and table for the party
as it is) and `E` the editor on the world, read again when it is saved. While a DM app (`uv run fight --dm <folder>`)
is open on the chronicle, `D` is refused ("the DM is at the table") and the title says "DM present".

### Resuming and undo

Every change is one line of the chronicle's log (`chronicle.commands` in its folder, `data/logs/<date>_<time>_chronicle/`)
and the state after it (`chronicle.state`); a command that rolls keeps its dice and what came of them. `u` takes back
the last move, wait, sleep, tending, trade, enter, road or leave (never a DM's change: "the DM did that"); a place's result can't be taken back (nor a peaceful place's
calm or leaving), nor going into a place once its fight has begun, nor a command that met an encounter or a group
(undoing a move among the groups puts their tokens back too). The start menu's Resume lists chronicles with the world's
name and where and when the party is ("Ashford Town, day 3, night"), and `uv run fight --resume <folder>` goes back to
the world screen, or into the place in progress.

A chronicle belongs to the setting it was started in, and resumes in it whatever the default setting is.

### Saving and loading

Undo takes back a step or two; a save keeps a whole moment of the chronicle, to come back to later. The keys work on
the world screen, in a peaceful place and in the middle of a place's fight:

| Key | What it does |
|---|---|
| `F5` | quick-save: the one quick-save slot, overwritten each time ("Quick-saved.") |
| `F9` | quick-load: back to the quick-save ("no quick-save yet" without one) |
| `ctrl+s` | save as: asks for a name and keeps the save until you delete it ("Saved: docks."); two saves may share a name |
| `ctrl+l` | the Load screen |

The chronicle also **autosaves** every morning: when a move, a wait, a sleep, a long turn or a road brings the clock to
a new day's day half, that day is saved once the command is done (one autosave however many days a long turn
crossed; after an ambush in the night, once the fight is over). The last ten days are kept.

**Loading rewinds** the chronicle to the save: everything since is gone, but not lost: the chronicle as it stood is
first kept as the **before loading** save, so a wrong load is undone by loading that one (load it twice and you swap
back and forth). A save made in a place or in a fight opens there again, at the turn it was saved. Undo after a load
takes back the steps before the save, as it would have then.

The **Load screen** lists the before-loading save, the quick-save, the autosaves (newest day first) and the named saves
(newest first), each with its day and half ("day 7, by night"), where the party was (the place, or the map), the
party ("Aida Grassi 20/28, Zoie Ross dead") and when it was made. Enter asks "Load ...? Progress since will be in the
backup." and loads on `y`; `d` deletes a named save (the others can't be deleted); Esc goes back. On the start menu's
Resume list, `l` on a chronicle opens its Load screen, and the save picked opens the chronicle there.

Saves live in the chronicle's own folder (`saves/`): deleting the chronicle's folder deletes them too. Saving and
loading are said on the screen only; the narrator never mentions them. While a DM app is open on the chronicle, the
players can still save but not load ("the DM is at the table: ask them to load"); the DM loads from their own screen
(not while the party is in a place), and the players' world screen follows with "The DM loaded a save."

### When the world changes

A chronicle never copies the world: each time it opens, it checks itself against the world as it is now. When the
party's map is gone, the party goes back to the start; when its cell became a wall, it moves to the nearest cell to
stand on; when the place in progress is gone, its fight is dropped; a missing sheet keeps that fighter out of the
slots. What a peaceful place remembers is dropped with the place, forgets someone its scenario no longer has (and
what they carried), and
forgets its floor when the scenario moved to another map. The tokens of a group removed from the world are gone
("groups: wolves is gone"), a group added to a map the party has seen gets its tokens, and a token whose cell is no
longer in its home or to stand on moves to the nearest free cell of its home. A story the world no longer has is
dropped ("arcs: night_shift is gone: its story is dropped"); one whose next step, campaign or place is gone is
**stalled** ("arcs: night_shift: step 'park' no longer exists: stalled"): nothing of it waits anywhere and it is never
late, the journal says so, and the first load that finds it whole again takes it up, its deadline counted afresh from
then. A story that begins with the chronicle and was added since begins at the next load. Each fix is written to the
log as the DM's, and the world screen says what was fixed. A world with errors
doesn't open at all, and the chronicle is left as it was.

## Making one

A world file names its maps and places by ids:

```json
{
  "name": "Ashford",
  "briefing": "A market town in the hills.",
  "party": {"size": 2},
  "start": {"map": "region", "at": [4, 6]},
  "maps": [
    {"id": "region", "map": "Ashford Region", "turn": 14, "sight": 2,
     "entries": [{"id": "to_town", "name": "To town", "zone": [10, 3, 12, 5], "to": {"map": "town"}, "arrive": [1, 8]}]},
    {"id": "town", "map": "Ashford Town", "turn": 1,
     "entries": [{"id": "bar_door", "name": "The Anchor", "zone": [3, 2, 3, 2], "to": {"place": "anchor"}}]}
  ],
  "places": [{"id": "anchor", "name": "The Anchor", "scenario": "Bar Brawl",
              "win_text": "The rat is gone.", "done_text": "The bar is quiet now."}]
}
```

A road is a world-level list beside the maps and places:

```json
"roads": [{"id": "coast_road", "name": "Coast road",
           "ends": [{"map": "harbor", "zone": [19, 4, 19, 6], "arrive": [18, 5]},
                    {"map": "cove", "zone": [0, 2, 0, 4], "arrive": [1, 3]}]}]
```

Each end is a zone to stand in on its map and the cell where the party lands coming from the other end. `turn` (the
half-days the crossing takes, default 0), `risk` (a digit, default 0) and `encounters` (a table, default the
destination map's) make a long road.

A map's roaming groups are its `groups`:

```json
"groups": [{"id": "wolves", "name": "the wolves", "scenario": "Wolves in the Park", "home": [17, 8, 18, 9],
            "count": 2, "when": "night", "respawn": 7}]
```

The scenario is found like an encounter table's and needs a party zone. `count` tokens (`wolves`, `wolves_2`) start
at `at`, else on the home's first free cells; `pace` (default 2) is how far one goes in a map turn, `sight` (default
the map's) how far it sees the party, `chase: false` makes a group that only wanders, `when` keeps it out only by day
or only by night (on a short-turn map: on a long-turn one the half never changes). A home as large as the road it
guards makes a group hard to slip past; a small one is easy to walk around.

A world's people are its `npcs`:

```json
"npcs": [{"id": "vince", "name": "Vince", "creature": "man", "pronoun": "he", "attitude": "passive",
          "home": {"place": "the_lantern", "preset": "barman"},
          "shop": {"markup": 1.5, "discount": 0.5, "money": 40,
                   "stock": [{"object": "hip flask", "count": 3, "daily": true}, {"object": "painkillers", "count": 2}]},
          "dialogue": {"start": "start", "nodes": [
            {"id": "start", "line": "What'll it be?", "choices": [
              {"text": "What's for sale?", "effects": [{"effect": "trade"}]},
              {"text": "Seen anything odd?", "needs": {"not_flags": ["heard_about_alley"]},
               "effects": [{"effect": "set_flag", "flag": "heard_about_alley"},
                           {"effect": "reveal_place", "place": "back_alley"}], "go": "rumor"},
              {"text": "Nothing."}]},
            {"id": "rumor", "line": "Dogs, off the chain in the back alley.", "choices": [{"text": "Thanks."}]}]}}]
```

A world's stories are its `arcs`:

```json
"arcs": [{"id": "night_shift", "campaign": "Night Shift", "start": "talk",
          "places": {"alley": "back_alley", "park": "the_park", "mezzanine": "the_warehouse"}}]
```

`campaign` is found like `--campaign`; `places` maps every step of the campaign to a place of the world; `start` is
`"talk"` (the default: only a dialogue's `{"effect": "start_arc", "arc": "night_shift"}` starts it), `"begin"`,
`{"flag": "heard_about_alley"}` or `{"enter": "back_alley"}`. A step's `deadline` and the `late` way on are written in
the campaign file ([Campaigns](campaigns.md#deadlines)).

- **Overworld maps** are ordinary [map files](maps.md), drawn in the map editor. On them only `blocks` and `cost` count;
  cell effects, objects and cover don't, and a map with levels is refused. A cell tagged `exit` is a way back up.
- **The maps are a tree** under the start map: every other map is reached by exactly one entry, and no entry leads back
  up to the start map or above. Each place is reached by exactly one entry. Roads aren't entries and add no way up:
  they link maps across the tree without changing it.
- **Ids** are what a chronicle keeps: renaming a map file or a scenario never breaks one; renaming an id does, and the
  load check says so.
- **Risk and encounters** live in the overworld map file (`risk`, `areas`, `encounters`: see
  [Maps](maps.md#overworld-layers-risk-and-encounters)); an encounter's scenario needs a `party_zone`
  ([Scenarios](scenarios.md#the-party-zone)). Harbor County's city has risky back streets and a park side whose wolves
  come only at night; its county is riskier in the woods and the hills.

### The checks

The editor and the loader refuse a world with: an id used twice; an entry leading to a map or place that doesn't
exist; maps that aren't a tree; a map file that isn't found, has errors or has levels; an entry zone off its map or
with no cell to stand on; an `arrive` or a start that isn't a cell to stand on; a place whose scenario isn't found, has
errors, or has slots off the party's side; a roster smaller than the party; a cell with risk and no encounter table;
an encounter whose scenario isn't found, has errors, has no slot, or has no party zone or one with fewer than six free
cells (a party can be six); an area glyph with no legend entry; a peaceful place whose scenario's map has no exit
("tavern: a peaceful place needs an exit to leave by"); a road with an end on a map that doesn't exist, both ends
on one map, an end's zone off its map, with no cell to stand on or over an entry or another road's end ("roads:
coast_road: end 1 overlaps entry bar_door on harbor"), an `arrive` that isn't a cell to stand on, or a long risky road
with no table (its own or both ends' maps'); a group whose scenario isn't found, has errors or has no party zone
for six, whose home is off its map or has no cell to stand on ("maps: county: group wolves: home has no cell to stand
on"), whose `at` is outside its home, or with more tokens than its home has cells. They warn about a group's home over
an entry's zone ("maps: county: group wolves: home overlaps entry to_town"), a map below the start with no exit
(the party couldn't leave it), two entries whose zones overlap, an area painted on no cell, and, on a short-turn map,
a table with risk on its cells and nothing for the night, and about `once` or `done_text` on a peaceful place (it is
never done). A map's `night_sight` above its `sight` is refused ("maps: city: night_sight 3 is above sight 2"); one on
a long-turn map is warned about ("maps: county: night_sight is unused on a long-turn map"), and so is a group's `when`
there. For the people they refuse two NPCs with one id ("npcs: duplicate id 'vince'"), a sheet or creature
that isn't found, a home in a place the world doesn't have ("npcs: vince: home: unknown place 'cellar'"), a preset its
scenario doesn't have or that another NPC stands in for already, an own cell that can't be stood on, a dialogue whose
start or a `go` names no node ("npcs: vince: dialogue: choice 'Seen anything odd?' goes to unknown node 'rumor'"), a
node id used twice, an effect's object or place that doesn't exist, and a shop's stock naming an unknown object
("npcs: vince: shop: unknown object 'laser gun'"); and they warn about a flag tested but never set or set but never
tested. For the stories they refuse an arc whose campaign isn't found or has errors, a step with no place ("arcs:
night_shift: step 'mezzanine' has no place"), a `places` key that is no step, a place or a start place the world
doesn't have, an arc id another id of the world has, and a `start_arc` naming no arc of the world; and they warn
about two arcs with steps at one place ("arcs: the_lantern hosts steps of night_shift and dock_war") and a world flag
with a dot (only an arc's flags have one).

### In the editor

The editor's **Worlds** section edits a world in a form: its name, briefing, party size and roster, its start, its
maps one at a time (id, a map file picked from the maps, `turn`, `sight`, `night_sight`) and, under the map shown's
fields, the **world placer**: the map drawn with its entries, road ends and group homes numbered, a list beside it,
and the details of what is selected under them. A location is made in one gesture: `p` on the placer, mark its zone
(Enter on two corners, or a drag), pick a scenario, and the place and the entry into it exist, linked; `m` makes a map
below the same way (pick a map file), `r` a road to another of the world's maps, `g` a roaming group, `s` puts the
start on the cursor. Enter or a click selects what lies on a cell, and its fields show under the list (an entry with
its place's id, name, scenario, side, texts, `once` and `peace`; a road with its `turn`, `risk`, encounter table and
both ends; a group with its home, `at`, `count`, `pace`, `sight`, `respawn`, `when` and `chase`). `z` marks the
selected zone again, Delete takes it off the map (a place or a map whose entry is deleted stays in the world, listed
as **unplaced**, and `z` puts it back on any map), `>` and `<` go down and up the tree of maps. Renaming a place or a
map renames it wherever the world names it. Then its people one at a time (id, name, sheet or creature, home,
attitude, pronoun, where they are at night, and a shop: markup, discount, money, haggle dc, the stock as one line,
`painkillers x2; hip flask x3 daily`, and its hours). A dialogue is written in the JSON tab; the form shows its
outline (each node, its line's first words, its answers and where they go). Its stories come last, one at a time: an
id, a campaign picked from the campaigns, how it starts (talk, begin, a flag or entering a place, with the flag's name
or the place's id) and a row per step of the campaign with the place it happens at. Every cell and zone typed has a
**pick** button beside it that opens the map in a picker: Enter (or a click) picks a cell, a zone takes two corners
or a mouse drag, Esc cancels. Saving runs the checks; an error blocks the save. See [The editor](editor.md#worlds).

### Fields

<!-- generated: world-fields -->

| Field | What it does |
| --- | --- |
| `name` | The world's name (the world screen's title; --world finds it by name too). |
| `briefing` | What the world is about, shown on the start menu and the party screen. |
| `party` | The party the player brings, as a campaign's: `size` and an optional `roster`. |
| `party.size` | How many fighters the player picks at the start, 1 to 6. |
| `party.roster` | The fighters to choose from (each a `sheet` or a `creature`); without one, any sheet of the fighters folder or common creature. It needs at least `size` entries. |
| `start` | Where a chronicle starts: `{"map": a map id, "at": [x, y]}`, a cell to stand on. |
| `start.map` | The start map's id: the root of the tree of maps. |
| `start.at` | The party's first cell on the start map. |
| `maps` | The overworld maps: each map other than the start map is reached by exactly one entry, so they form a tree under the start map. |
| `maps.id` | The map's id (snake_case): unique among the maps, entries and places. A chronicle stores it. |
| `maps.map` | The map file, by file name, name or path (like --map). An overworld map has no levels; its cells' `blocks` and `cost` count, their effects, objects and cover don't. |
| `maps.turn` | How many half-days one move turn takes on this map: 14 for a region where a turn is a week, 1 for a city. |
| `maps.sight` | How far the party sees on this map, in cells (default 2): the cells within it are seen. |
| `maps.night_sight` | How far the party sees at night on a half-day map (`turn` 1), from 1 to `sight` (default: half the sight, rounded down, at least 1). A move made at night, and an arrival at night, see only that far. A long-turn map has no night of its own and always uses `sight`. |
| `maps.entries` | The zones of the map that lead down to a child map or into a place. |
| `maps.groups` | The roaming groups of the map: visible trouble that walks a home zone as tokens; touching one starts its scenario's fight, as an encounter. |
| `groups.id` | The group's id (snake_case): unique among the maps, entries, places, roads and groups. Its tokens are `<id>`, `<id>_2`, ... |
| `groups.name` | The group's name, as the world screen and the chronicle say it ("the wolves"). |
| `groups.scenario` | The group's fight, by file name, name or path, found like an encounter table's scenario: it needs a slot and a `party_zone` six fighters fit in. |
| `groups.home` | The zone the group's tokens never leave, `[x1, y1, x2, y2]`: a token chasing the party stops at its edge. |
| `groups.at` | The first token's start cell, in the home (default: the home's first free cells, row by row). |
| `groups.count` | How many tokens the group has (default 1); each is beaten and comes back on its own. |
| `groups.pace` | How far a token goes in one map turn, in the map's step costs (default 2). |
| `groups.sight` | How far a token sees the party, in cells (default: the map's `sight`). |
| `groups.chase` | Whether a token that sees the party walks towards it (default true); otherwise it only wanders. |
| `groups.when` | `day` or `night`: the only half of the day the group is out (default: always). |
| `groups.respawn` | Days before a beaten token comes back on its home (default: never). |
| `entries.id` | The entry's id (snake_case): unique among the maps, entries and places. |
| `entries.name` | The entry's name, as the world screen shows it. |
| `entries.zone` | The cells of the entry, `[x1, y1, x2, y2]`: the party enters from any of them. |
| `entries.to` | Where it leads: `{"map": a map id}` (down to a child map) or `{"place": a place id}`. |
| `entries.arrive` | For a map: the party's cell on arrival (default: the child map's first exit cell, else its first cell to stand on). |
| `places` | The places: each a scenario fight, entered from exactly one entry. |
| `places.id` | The place's id (snake_case): unique among the maps, entries and places. |
| `places.name` | The place's name (the history keeps it as it was). |
| `places.scenario` | The place's scenario, by file name, name or path (like --scenario). Every slot of it must be on the party's side. |
| `places.side` | The party's side in the scenario (default: the side of its first slot). |
| `places.briefing` | What the fight screen says before the place's fight. |
| `places.win_text` | What the history says when the party wins (default: the outcome's own text). |
| `places.lose_text` | What the history says when the party loses (default: the outcome's own text). |
| `places.once` | Done after a win (default true): entering it again is refused. False: it can be played again. |
| `places.done_text` | What entering a done place says (default: nothing more happens here). |
| `places.peace` | The place opens in peace (default false): no initiative, the party walks, talks, picks things up and tends itself until someone starts a fight on the same map; the fight calms down back to peace, and the party leaves by an exit cell. A peaceful place is never done (`once` and `done_text` mean nothing) and remembers its dead, its gone, who holds a grudge and what lies on its floor. |
| `roads` | Roads between two maps that need not be parent and child (two neighbouring cities): each is taken both ways, from either end's zone to the other end's `arrive`. Roads are not entries: the maps stay a tree, and leaving a map reached by a road goes up to its tree parent. |
| `roads.id` | The road's id (snake_case): unique among the maps, entries, places and roads. |
| `roads.name` | The road's name, as the world screen shows it. |
| `roads.ends` | The road's two ends, each `{map, zone, arrive}`, on two different maps. |
| `roads.turn` | How many half-days the crossing takes (default 0: a seam between neighbour maps). Above 1, the crossing is a long turn: it rolls for an encounter against `risk` and sleeps the nights. |
| `roads.risk` | The chance of an encounter on a long crossing, a digit 0 to 9 (ten times it in percent; default 0). |
| `roads.encounters` | The long crossing's encounter table, as a map's (default: the destination map's own table). |
| `ends.map` | The map id this end is on. |
| `ends.zone` | The cells of this end, `[x1, y1, x2, y2]`: the party takes the road from any of them. It may not overlap an entry or another road end on the same map. |
| `ends.arrive` | Where the party lands on this end's map when it comes from the other end, a cell to stand on. |
| `npcs` | The world's people: each lives in a place, in place of one of its scenario's presets or on a cell of its own, until they die, flee, hold a grudge or join the party. What becomes of them is remembered world-wide. |
| `npcs.id` | The NPC's id (snake_case, unique among the world's NPCs). A chronicle stores it. |
| `npcs.name` | The NPC's name, as the fight screen and the history say it. |
| `npcs.sheet` | The NPC's sheet (a path, like a roster's); give a sheet or a `creature`. |
| `npcs.creature` | A common creature's id the NPC is made from (named by `name`); give a creature or a `sheet`. |
| `npcs.home` | Where the NPC lives: `{"place", "preset"}` (standing in for that preset of the place's scenario, which plays on its own with its plain preset) or `{"place", "at", "side"}` (a cell and a side of its own). |
| `npcs.pronoun` | How the words say the NPC: he, she, it or they (default they). |
| `npcs.attitude` | How the AI plays the NPC (default: the preset's, else the sheet's); aggressive once it holds a grudge. |
| `npcs.dialogue` | What the NPC says when talked to in peace: `{start, nodes}`, a tree of lines and choices. |
| `npcs.shop` | What the NPC sells and buys: prices, money and stock (none: not a shopkeeper). |
| `npcs.night` | Where the NPC is when its place opens in peace at night: `present` (the default), `absent` (gone home: not there, nothing remembered against them) or `asleep` (there, prone; talking wakes them, a fight wakes them prone and dazed). |
| `home.place` | The place the NPC lives in. |
| `home.preset` | The preset of the place's scenario the NPC stands in for (its cell, side and slot). |
| `home.at` | The NPC's own cell in the place, `[x, y]` (with `side`, and no `preset`). |
| `home.side` | The NPC's side on its own cell. |
| `dialogue.start` | The node a talk starts at. |
| `dialogue.nodes` | The dialogue's nodes, each `{id, line, choices}`. |
| `nodes.id` | The node's id (snake_case, unique in the dialogue). |
| `nodes.line` | What the NPC says (at most 400 characters are shown). |
| `nodes.choices` | The player's answers (at most six are shown); none: one that ends the talk. |
| `choices.text` | What the player says. |
| `choices.needs` | What the choice needs: `flags` and `not_flags` (else it is hidden), `items` (`[{object, count}]`) and `money` (else it is greyed out with the reason). |
| `choices.effects` | What the choice does, in order, all or none: `set_flag {flag}`, `give {object, count}`, `take {object, count}` or `take {money}`, `trade`, `join`, `start_fight`, `reveal_place {place}`, `start_arc {arc}`, `end`. |
| `choices.go` | The node the talk goes on to (absent: the talk ends after the effects). |
| `needs.flags` | World flags that must all be set for the choice to show (an arc's flag by its full name, `night_shift.boss_spared`). |
| `needs.not_flags` | World flags none of which may be set for the choice to show (arc flags by their full name). |
| `needs.items` | Objects the talking fighter must carry, `[{object, count}]` (else greyed out). |
| `needs.money` | Money the talking fighter must carry (else greyed out). |
| `effects.effect` | The effect's kind: set_flag, give, take, trade, join, start_fight, reveal_place, start_arc or end. |
| `effects.flag` | set_flag: the world flag set (snake_case; only an arc's flags have a dot). |
| `effects.arc` | start_arc: the arc of the world the choice starts (greyed out once it has started: you already know about it). |
| `effects.object` | give, take: the object (by name) that changes hands. |
| `effects.count` | give, take: how many (default 1). |
| `effects.money` | take: the money the fighter pays the NPC. |
| `effects.place` | reveal_place: the place whose entries the party now knows (their cells seen on the map). |
| `shop.markup` | The shop sells at value times this, rounded up (at least 1, default 1.5). |
| `shop.discount` | The shop buys at value times this, rounded down (0 to 1, default 0.5). |
| `shop.money` | The shop's money: what it starts with, and what it is back to every new day. |
| `shop.stock` | What the shop sells: `[{object, count, daily}]`; a `daily` entry is filled back up to its count every new day, the others are sold for good. |
| `shop.haggle_dc` | What a haggle (d10 + WIT, once a visit) must reach to halve the gap to the value (default 8). |
| `shop.hours` | When the shop trades: `day` (the default), `night` or `always`. A closed shop refuses to trade (its keeper still talks). |
| `stock.object` | The object sold (by name, from the setting's objects). |
| `stock.count` | How many the shop has (at least 1). |
| `stock.daily` | Refilled to `count` every new day (default false: sold is gone for good). |
| `arcs` | The world's stories: each a campaign file (unchanged, still playable on its own) whose steps happen at the world's places. Several can run at once; a pending step replaces its place's own fight. |

<!-- end generated -->
