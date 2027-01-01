# The fight screen

![The fight screen in Dogs in the Alley](images/fight.png)

From the top:

- **The title bar** shows the scenario, the round and the first objective with a count ("Round 4 · 0 of 1 out"),
  and the toggles that are on: the AI's delay while someone is AI-played, an overlay, "with
  positions", "motion off", the motion speed when it isn't ×1 ("motion ×2", [Motion and callouts](map.md#motion-and-callouts)).
- **The fighters' bar** ("Fighters (f)", across the top) has a small card for every fighter.
- **The turn panel** ("Action (a)", left) and **the details** ("Details (d)", under it) are where you choose and read
  about this turn's move.
- **The map pane** (the rest, titled with the map's name and "(m)") shows the room.
- **The log** ("Log (l)", across the bottom) records everything.
- **The footer** shows the keys of every turn: `x` Act, `X` Dry run, `i` AI suggest, `m` Map, ctrl+k More, `?` Keys,
  ctrl+q Quit. Every other key works too; `?` lists them all, finds one and runs it ([below](#from-the-keyboard)).

## A peaceful place

In a world's [peaceful place](worlds.md#peaceful-places) the screen opens **in peace**: the sub-title says "In
peace", the fighters' bar shows the party first with no initiative, and the turn panel is about the highlighted party
fighter. Its action list holds only what peace offers (picking things up, a container's lock and contents, a kit,
patching up), played at once with
`x`; Enter on the map walks the highlighted fighter to any cell a way leads to, or highlights the party fighter who
stands there. The footer adds `P` Pick a fight (the whole action list: an attack played from it is the opening blow),
`L` Leave (a party fighter on an exit cell), `y` Talk and `B` Trade (the
[trade panel](objects.md#value-and-trade) with a companion or a non-hostile someone next to the fighter); `n`
highlights the next party fighter. When a fight breaks
out the screen is an ordinary fight on the same map until things calm down, then in peace again.

At night ([Night](worlds.md#night)) some of the place's people may be gone home, and a sleeper lies on their cell,
dimmed as the prone are, their label's second letter a "z" ("Lz"); `y` next to them wakes them before their greeting,
and a fight that breaks out wakes every sleeper prone and dazed for a turn. A fight that starts at night shows the
scene tag `dark` with the others (`G`).

![A peaceful place: the Lantern in peace](images/peace.png)

## From the keyboard

Every key belongs to one of three layers, and does the same whatever panel has the focus:

- **a lowercase letter** acts or goes to a panel: `x` acts, `t` steps the target, `l` goes to the log;
- **a capital** edits something, opens a dialog or a rarer feature: `F` adds and removes fighters, `N` is the narrator;
- **ctrl** changes the view, copies, undoes or quits: ctrl+arrows pan the map, ctrl+plus zooms it.

Only `z`, `q` and `v` depend on the panel you are in, and a text field takes every letter you type in it (Esc leaves it).

**The panels.** `a` goes to the actions, `m` to the map, `l` to the log, `f` to the fighters, `d` to the details and `s` to
the [story](#the-narration-panel). The key is at the end of the panel's title, "Log (l)", and pressing it only ever takes you
there: it shows the panel when it is hidden, and pressed again it changes nothing. The panel you are in has a lit border,
and its title also says which of these it answers, "Log (l · z q)":

- `z` gives it all the room between the header and the footer, and gives the room back. Another panel's key and a move
  played (`x`) give it back too;
- `q` hides it, and its neighbours take its room; its key brings it back. The actions can't be hidden. A hidden log goes on
  recording and stays hidden in your next fights; the other panels are back in the next one;
- `v` switches its view: the blocked actions, the fighters' order, the story's hidden passages, the map in
  [3D or tactical](map.md#the-3d-view-and-the-tactical-view).

`g` turns on the [grab mode](map.md#dragging-the-fallen) of the 3D map, from any panel: drag the bodies about with the mouse. While
a body is in your hand `f` turns it over instead of going to the fighters. While the mode is on, Esc turns it off before it does anything else.

Esc takes you back to the actions from any other panel (giving the room back, if it had it all) and from the one-line
choices, which keep `t`, `o`, `c` and `h`, shown in the line. On the map it keeps its own meaning (drop the destination,
"Stay"). A click on the log selects text and leaves the focus where it was.

**ctrl+k** opens a short list of what is rarely changed, each with its key and what it is now: the overlays, the rulers, the
big map's log strip, motion, the positions in the copied summary, the speed of the AI and of the motion. Press the key;
only the speeds leave the list open, for one more step. Typed fast it works too: ctrl+k `r` is the rulers.

**`?`** lists every key. Type to filter the list, by words ("undo", "zoom") or by a key, and press Enter: the list closes
and the highlighted key is pressed for you. Esc closes it, and changes nothing. [Keys](keys.md) has the same list.

## The fighters' bar

One narrow card per fighter, in initiative order:

- their face, when their [portrait](settings.md#portraits) has one (the other cards are narrower);
- the map label (the first two letters of the name, `G1`, `G2` when names clash) in the side's colour, and `AI` when the
  AI plays them;
- two bars: HP on top, turning from green to red as they get hurt, and stamina in blue under it;
- an icon for each thing that affects them: a condition, wounds, a hold, a compulsion, something in their hands. A
  number on an icon is how many of it they have (two bleeding cuts). Three icons fit; "+2" says there are two more.

The card of the fighter whose turn it is, and the current target's, each have their own background colour and a line on
top. The down are dimmed, and the dead are struck through.

A face shows what its fighter has been through: bruises, a black eye and a bloody nose from fists and clubs, cuts from blades,
holes from bullets and points, burns that eat the hair, acid, the veins and the pallor of poison, in their own
blood. The marks grow with the HP each kind of damage took, the oldest heal first, and no two fighters have them in quite the
same places. The dead are grey, with their eyes closed. With [gore](settings.md#gore) off the faces stay clean.

Some faces also change with the fight (those [made with looks](command-line.md#the-looks-of-a-face)):

- fierce, on their own turn (not in a place at peace);
- spent, at a fifth of their HP or a quarter of their stamina, or less, or when dazed;
- eyes rolled up and mouth open, for who was felled by a great blow, one of two fifths of their HP or more;
- limp, eyes closed, for who went down or died of less, and who is asleep;
- a wince, for a moment, when a turn hurts them, and a scream when it took a quarter of their HP or burnt them. Bleeding
  and poison alone make nobody wince.

While a turn plays on the map a face waits for the blow to land. The other faces stay calm, and close their eyes when
their fighter goes down.

Hover a card for everything about that fighter: the full name, HP and stamina in numbers, the creature type (when not a
person), the side, the level they stand on (on a map with [levels](maps.md#levels): "the mezzanine"), "fixed" for a
trap, every condition with the turns it has left (`prone (1)`, `bleeding ×2 (2, 3)`), a hold or a compulsion, what they
hold, what they carry with its load against their capacity ("pack: bandage ×2, kitchen knife · 3/10",
[Inventory](objects.md#inventory)), what they wear ("wearing: motorcycle helmet, leather jacket",
[Equipment](objects.md#equipment)) and their traits.

A click on an opponent's card makes them the target. The bar keeps the initiative order the fight started with, however
many fight, and the dead go to its end. With more than 12, `v` (the fighters focused) can order it by distance instead (the fighter whose turn
it is first, then the nearest) or by side, and back to initiative. When the cards don't fit, the mouse wheel scrolls the
bar sideways, and each turn brings the card of the fighter whose turn it is into view.

## The map pane

The map, two characters per cell, with the fighters as their labels in their side's colour. The fighter whose turn it
is is drawn reversed, AI-played ones underlined; the down and the out cold are dimmed, and the dead lie where they
fell, struck through in grey. A fighter's label greys as they lose HP; a held, burning, bleeding or poisoned
fighter's cell gets a coloured background (the first of those that applies).

- The border title is the map's name (and the level shown, on a map with levels: "Mezzanine Bar · the mezzanine")
  and its key, "(m)";
  the bottom border names the cell under the cursor and the destination you picked ("go to 5,3").
- Hovering a cell shows what is there: the feature and what it does ("a table (climb 2)", "the fireplace (blocks) —
  shoved: 1d6 damage"), who stands there, a body, objects.
- The line under the map counts the fighters outside the window, by direction and side colour ("← 2 ■").

Big maps scroll; [The map in play](map.md) explains moving around, the levels and the big map. Under 100 columns or
30 rows the map pane starts hidden: `m` shows it.

## The turn panel

- **The target line**: "Target ◂ Guard dog 2 · 1 ▸ 1/6 (t)": the target, their distance, which of the choices it
  is. `t` steps, ← and → step while the line is focused, a click on its left or right half steps back or forward, `T`
  opens a list to type into.
- **The action list**: usable actions by category (strike, grapple, movement, defense, dirty, improvised, recovery),
  each with its stamina cost in brackets, a `★` for the fighter's own (personal) actions. Blocked ones fold into
  "+ N blocked (v)"; `v` lists them too, marked `✗`.
- **The object line** and **the compel line** appear under the actions only while the highlighted action needs them.
  For **draw from the pack** and **use from the pack** the line says "Item" and lists the fighter's pack: `o` steps
  through it, and what the action can't take (a draw whose swap wouldn't fit, something with no use) is dimmed.
  For **try the lock** and **put it in** it says "Container" and lists the containers in reach ("till (locked)");
  for **take from it** it says "Take" and lists what each open container in reach holds ("till: 80 dollars").
- **The hits line** appears for a blow that doesn't say where it goes (a jab, a kick, a stab): "Hits ◂ anywhere ▸ (h)".
  `h` opens a list of places to filter, or to write your own ("the left side of the jaw"); ← and → step through them
  while the line is focused. The narrator's line then says it ("jab aimed at the jaw against Zoie Ross") and the prose
  (`N`) and the autopsies follow it, hit or miss; a hit tears [the clothes](map.md#torn-clothes) there. It changes no roll and no damage, holds for every blow of an action of
  several hits, and goes back to "anywhere" (the narrator chooses) every turn. Which actions have it: their `hit_spot`
  ([Actions](actions.md#who-what-and-when)).
- **The blows' lines** appear for an action of several hits that may spread them (the flurry): "Blow 2 ◂ Zoie Ross ▸"
  and one more per hit, listing whom the blow may go to, the target first (its default). `y` steps the second blow's,
  a click on a line steps it, and a click on a fighter on the map sends the next blow you haven't set to them
  ([Actions](actions.md#several-hits)).

### Aiming an area

When the highlighted action is an area action ([Actions](actions.md#area-actions)), the map aims it instead of
picking a destination: the cells it may be aimed at are shaded, Enter or a click on one sets the aim ("aim at 5,5"
under the map), Esc clears it. The area's cells are tinted orange, a foe it would catch red and an ally or a trap it
would catch yellow, and the details list everyone caught with their chance to be hit ("Zoie Ross (foe): 55% to be
hit"). A burst's details also give its precision chance at the aim and how far it may land off it ("precision
40%, spread 5": [Actions](actions.md#area-actions)). An aim the rules refuse says why ("too far to aim", "nobody in
the area") and Act does nothing. A sweep (an
`around`) needs no aim: its area shows as soon as it is highlighted. To move before an area action, pick the
destination with another action highlighted first. The AI's pick (`i`) sets the aim it chose.

An area of several hits that may spread them (the Mortar's barrage) takes one aim per shell: the first pick aims the
first shell and the map keeps aiming, each pick the next shell's cell, until every shell has one. Act sends the shells
you didn't aim onto the first aim; Esc clears them all.

### Aiming a jump

A jump ([Actions](actions.md#the-jump)) is aimed the same way: with it highlighted, the cells it can land on from where
it leaves (the destination of a move before it, else where the fighter stands) are shaded, Enter or a click sets the
landing cell, and the details give the two chances for it ("a jump of 3: distance 40%, precision 90%"). An aim the
rules refuse says why ("too far", "too far to jump", "a wall in the way") and Act does nothing. A move after the jump
(`W`) starts from the landing cell, with the speed the jump left.

The open air a drop can reach is shaded too ([jumping down](actions.md#the-jump)). With the cursor on it the details
say what the fall costs instead of the two chances: "drop: falls one level, 1d6, prone unless AGI against 8".

In a course (a scenario with a `finish` objective, [Scenarios](scenarios.md#courses)) the sub-title counts the runners
home ("Round 4 · Finished 1/3"); a runner who ends their own turn on the finish line leaves the map and the turn order.

## The details

What the highlighted action is and does: its name, category, cost and whether it is common or the fighter's own; "Usable
now" or why it is blocked; its range, attack and defense ("Attack: STR 5 +0 to-hit -1 conditions"), damage, what it
does on a hit and on a crit (a worn piece that changes a roll is named on its line: "Attack: TEC 5 +1 to-hit +0
conditions, brass knuckles +1"), what it needs in words ("Needs: defender: prone; defender not: pinned"). With a destination
set it starts with "Moves to X,Y" and what the way there may do ("through the chairs: AGI 6 or prone"). After `i` it
lists the AI's four best moves with their reasons.

## The log

`l` focuses the log, and PgUp / PgDn scroll it; Esc goes back to the actions. `z` gives it all the room, where it stays
while the AI plays and holds its place when you scroll up. `q` hides it and gives its rows to the map; `l` shows it again.
A hidden log stays hidden in your next fights too, and goes on recording.

Every turn starts with a header (`--- Turn 10: Aida Grassi's turn ---`). Then:

- AI lines (dimmed): what the AI picked for an AI-played fighter and why;
- the `[ACT]` line: what happened, in short ("Guard dog 3 tries: bark on Zoie Ross; it fails.");
- the rolls, each with its die and terms: "attack 7 (d10 2 + STR 5) vs defense 8 (d10 3 + AGI 5)", then the result
  on its own line, "margin -1 -> miss" (or "margin 2 -> hit, damage 3"), and any checks the same way ("nerve check:
  6 (d10 3 + NRV 5 - 2 rattled) vs 7 -> FAILED"). [Rules](rules.md#rolls) lists the terms;
- the narrator line, in brackets and its own colour: the turn in plain words, with no numbers, for you to turn into
  prose. `Y` copies it.

Dry runs are tagged `DRY RUN`. Everything in the log is also written to the fight's log file, `log.txt` in its folder in `<saves>/`, next to `fight.state` (everyone's status and the ground, as the fight stands) and `fight.commands` (every turn and change, with its dice: what resumes and replays the fight)
(the narrator lines alone go to `narration.txt` beside it: [Playing a fight](playing.md#the-narrators-lines)). `log.txt` only
grows: taking a turn back (`u`) adds a line, "# Undone: back to the start of turn 12 (Aida Grassi's turn)", and removes nothing
([Taking a turn back](playing.md#taking-a-turn-back)). ctrl+c copies
what you selected with the mouse.

Big events also pop up as toasts: the end of the fight, someone fleeing or joining, the AI pausing, the fight stalling.

## Small windows

The layout adapts to the window's size in cells (the page's font, at the browser's zoom). Under 100 columns or 30 rows the map starts hidden (`m` shows it), and the
turn panel and the details sit side by side in its place. Any panel can have the whole screen: its key, then `z`.

## The narration panel

The narrator's prose ([Playing a fight](playing.md#the-narrator-in-prose-n)) has a panel of its own beside the fight,
never in the log. It opens by itself on each passage that arrives, without taking the keys away from the fight.

- `s` opens it and moves to it, so the arrows, PgUp and PgDn scroll it; `q` closes it, `z` gives it the whole screen and
  back, and Esc leaves it open and goes back to the fight. On a screen too narrow for both it takes the whole screen while you are in it, and a passage
  that arrives is only announced.
- Each passage says which turns it tells ("Turn 4", "Turns 2-5", "After turn 5" for an aftermath or an autopsy alone), the
  model that wrote it and, dimmed, the finisher, aftermath or autopsy it was asked for. They are in the story's order.
- An autopsy is in a red box with the name of whose body it is. The latest one of each fighter is also in the roster
  screen (`F`), under their summary.
- **Ask about it** at the bottom of an autopsy is for what it left vague, unclear or out ("what do the hands look like?"). Type the
  question and press Enter; Esc asks nothing. The answer goes under the autopsy, and in the roster screen. Ask as many as
  you like: the narrator remembers its answers, there and in the next passages. It answers about the body as it was at
  that autopsy; for how it looks now, ask for a new one (`N`). Writing the passage again starts it with no answers.
- A passage you had written again, or whose turns you took back, is hidden; the panel's bottom edge says how many are.
  `v` shows them, dimmed and in their place, and hides them again.
- **Hide** beside a passage's title hides it by hand, and **Restore** (on a hidden one, after `v`) brings it back; Tab
  reaches the buttons, Enter presses them. The narrator forgets a hidden passage, so the next ones don't go on from it,
  but its turns still count as told: `N` doesn't tell them again. To keep the older of two versions, hide the new one
  and restore the old one. A restored passage whose turns you took back is only there to be read. The choice is saved
  with the fight; `narration.txt` isn't changed by it.
