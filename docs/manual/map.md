# The map in play

## Moving

Every turn can start with a free move: up to the fighter's speed in cells (most people 3 or 4), in any of the 8
directions, before the action. It costs no stamina and rolls nothing.

1. Press `m` to focus the map (its border turns yellow). The cells this fighter can reach are shaded.
2. Move the cursor with the arrow keys: it jumps to the next shaded cell in that direction.
3. Press Enter to set the destination, or click a shaded cell. Esc goes back to standing still.

The destination shows as `[]`, the way there as a row of `∙`, and the bottom border says "go to X,Y". The action list
is rebuilt as if the fighter stood there: a jab becomes usable once you are next to someone, a throw becomes blocked
when you can't see the target. Act and Dry run move first, then act.

![A destination picked on the map](images/move-preview.png)

What limits a move:

- **Terrain.** Some cells cost more than one step: the trash bags are "slow 2", a table is "climb 2" (you can cross it
  but not stop on it). Walls block. Hover a cell, or look at the cursor's line, to see its cost.
- **Enemies.** A fighter who starts next to an enemy who can act moves only one cell, and a move that comes next to an
  enemy stops there. You can walk past allies and the fallen, not through standing enemies.
- **Being held.** Someone clinched, pinned, prone or down can't move at all. Get up or break free first. The
  exception: a clinch with someone who is down or out cold doesn't hold you, so you can walk away (and the clinch
  ends).
- **Conditions.** Slowed halves the speed, hastened adds half again (a sprint), and rooted (a stamp on the foot) stops
  every move of your own for a turn: no free move, no dash or back-off, no tackle from two cells, no slipping away,
  no move after the action, no fleeing. You can still act where you stand, and others can still shove, drag or throw
  you.

### Big fighters

A large fighter (a cyclops, the devil) takes a 2×2 square of cells, a huge one 3×3; small and medium ones take one
cell. The map draws them as a block in their side's colour with their label in the top-left cell, and a click on any
of their cells makes them the target. Their cell (in the details, the files, `fights-resolve`) is the top-left one.

- **Room.** Every cell of the square must be free and walkable to stand, move or be put there, so a 2×2 creature
  can't pass a gap one cell wide: the shaded cells of its move are the top-left cells it can reach, and the cursor
  (and the destination once set) lights the whole square where it would land. The placement
  screen shows the square under the cursor, green where it fits and red where it doesn't, and Enter on a red one says
  why ("cell 8,3 blocks (the wall)").
- **Distance** is from the nearest cells: four people can stand round a cyclops, each next to a different part of it,
  and all of them strike it and flank it. Its zone of control holds the cells next to any cell of it.
- **Terrain.** A trap goes off when any cell of the square steps on it, once; soft ground under any corner softens a
  fall; large and huge fighters never take stairs.

Some cells do something when you walk in or stand on them (broken glass, a puddle, burning oil, the chairs); the details say what
the way to your destination may do: "through the chairs: AGI 6 or prone". A cell's effect happens as you step on it:
one that would put you down ends the move there, and before the action the whole turn ("on the chairs: AGI 6 or
prone, ending the turn there"), so a trip on the way in costs you the action.

### Moving after the action

Most actions leave room for a second move after them: throw the bottle, then make for the door; pick something up,
then walk on; shove, then follow. With the action highlighted, press `W`: the map shades the cells you may ask for
(what your first move left of your speed), the cursor starts where you make the action from, Enter or a click sets
it, Esc clears it. The details say "Then moves to X,Y", and the map marks the way with a green `∙`.

- **Stay in reach.** If an enemy next to you can still act after your action, you may only step to a cell that is
  still next to them (circling them, say). Getting away takes back off. Knock them down and you're free to go.
- **Caught at the start.** Starting next to an able enemy you move one cell in the whole turn, before or after.
- **The action decides.** Whether the way is open is judged after the roll: a missed shove leaves the target on the
  cell you wanted, a grab that lands holds you in a clinch. The details warn in yellow ("only if the action clears the
  way (now: ...)"), and when the move is dropped the log says why ("no move after: ...").
- **Not every action.** A dash, a back-off, a drag, a tackle or another action that steps in, and an action that slips
  out of reach carry the whole move themselves: `W` says so.

![A second destination after a jab](images/then-preview.png)

### Movement actions

**Close the distance** (`close_in`) is a dash: the whole turn spent moving, up to twice the speed. **Back off**
(`back_off`) gets away from the enemies next to you on a roll, up to your speed. While one of them is highlighted the
map shades its own reach.

Actions that slip out of reach or throw someone let you choose where with `w`: the cursor picks among the cells the
action allows, Enter sets it, Esc goes back to the engine's own pick.

### Previews

While an action is highlighted the map shows what it would do:

- a line from you to the target for an attack from 2 or more cells away (a throw, a shot, a taunt);
- arrows on the cells a push would drive the target over (shove);
- the way a drag would go.

## Looking around

A big map doesn't fit the pane: you see a window on it that follows the cursor. From any panel, without
leaving it:

- ctrl+arrows pan by 4 cells;
- ctrl+home recentres on the fighter whose turn it is.

With the map focused:

- PgUp and PgDn pan by a window;
- `[` and `]` centre the previous and the next fighter in initiative order.

Panning, zooming and the cursor answer at once, whatever the fight is doing: you can look around while a turn plays (it
plays on) or while the AI thinks. So do the other ctrl keys of the map and the keys that change what is on screen: the panels'
keys, `z`, `q` and, on the map, `v`. Any other key, the cursor's arrows too, still finishes the animation first.

The window centres on the fighter whose turn it is at the start of each of your turns, and of AI turns too while it is
following. Panning or jumping stops it following AI turns; ctrl+home turns it back on. While the actor is outside the window
the pane says so.

While it follows, a turn is shown whole: before the action plays, the window moves, and zooms out if it must, to hold both the
fighter and their target, and it goes along with whoever moves. The next turn starts from your own zoom again. When nobody is out of
view, or the whole map shows, nothing moves.

### Levels

A map with [levels](maps.md#levels) (a mezzanine over a bar, a balcony) is drawn one level at a time, the one the
fighter whose turn it is stands on while the map follows the turn; the pane's title names it. From any panel,
ctrl+`,` shows the level on the left and ctrl+`.` the one on the right, in the order the editor's level bar draws them (the ground
first; on a map without levels they say so, and at either end they say which way has no level); with the map focused, `[`
and `]` go to the level of the fighter they show. The cursor, the keys and the mouse stay on the level shown,
and the ruler counts its rows (in 3D the mouse reaches the levels below too). The other levels aren't hidden:

- through open air (the railing gap) you see the level below, dimmed: its floor, fighters, bodies and objects;
- cells with floor above them have a faint ceiling shade, so you can tell where the mezzanine runs overhead;
- a fighter on a level above is marked `↑` on the cell under them, in their side's colour;
- the line under the map counts the fighters on other levels: "2 above ■ ■", "1 below ■".

A fighter's tooltip in the fighters' bar names their level, and the turn panel says when a target is on another level ("· on the bar floor").
A fall shows on the level it starts from: the faller goes onto the open air, "falls" is called out there, and their
landing flashes on the level below.

![The mezzanine of the Mezzanine Bar, the bar floor seen through the railing gap](images/levels.png)

In 3D the levels stand one over the other: see [below](#levels-in-3d).

### The big map

`z` with the map focused (`m`, then `z`) hides everything but the map, so you see as much of it as the screen holds. Pick a
destination there and Enter takes you back to the normal layout with it set; Esc goes back and stays put; `z` goes back
without changing anything, and so does another panel's key. `x` and `X` still act.

Along the bottom of the big map runs a strip of the latest narrator lines, handy while the AI plays: ctrl+k `l` switches it
between the narrator's lines and the whole log, ctrl+k `s` between 4 lines, 8 lines and hidden. Scroll it up with the mouse to read back; it
holds its place and counts the new lines ("↓ 2 new") until you scroll down again.

![The big map and its log strip](images/big-map.png)

### Zoom

ctrl+plus and ctrl+minus zoom the map (the numpad's too, on any keyboard layout; the browser's own
page zoom is left alone), from the whole map to about two cells from top to bottom, where a fighter in 3D is over half
as tall as the map's panel. Each press in takes you a fifth closer to the map than you are, and each
press out undoes one, so a step feels the same near or far. Zoomed in, the cells are drawn bigger and the window holds fewer of them;
zoomed out, more of the map fits. The wheel does nothing over a map. The line under the map says the zoom
when it isn't 100%. ctrl+0 zooms to fit: the whole map (the level shown) in the pane, as big as it can be, and kept
fitted when the window is resized ("zoom fit" under the map); ctrl+0 again goes back to the zoom and the place you had, and ctrl+plus
steps in from the fit. Each map keeps its zoom and its place until you close it. Hold the middle button (the wheel) and drag to pan: the map follows the mouse
while the button is held, and settles on the nearest cell when you let go.

## Overlays

ctrl+k `o` cycles the map through: no overlay, **threat**, **sight**, threat and sight.

- **Threat** tints every cell an enemy who can act could attack next turn: where they can move and the ring around it,
  and what they can shoot at. Darker where two or more enemies reach.
- **Sight** dims every cell the fighter whose turn it is can't see. Fighters there are still drawn, dimmed.

![The threat overlay on the bar](images/threat-overlay.png)

### Sides (in the browser)

In the browser the map tells the fight's story: blood, acid and soot soil the fighters' labels, shade darkens them,
fog and flames drift over them, and a green side on acid or a red one in blood can be hard to make out, as it would be
in a real brawl. ctrl+i shows every living fighter's side anyway, above all of that: each label again in its side's
colour, clean, with a dark outline and a soft glow, and each fighter drawn as an icon outlined in it. ctrl+i again hides
them; the map's bottom border says "sides" while they are on. The bodies on the floor get none.

The sides also show by themselves while you pick a target for a fighter you play (not one the AI plays): an attack or
another action aimed at someone highlighted, an area being aimed, or the target list (`T`) open. Once the pick is
over the map goes back to what ctrl+i says. The replay viewer (`fights-web --replay`) has ctrl+i too.

Whatever ctrl+i says, what you are choosing stays on top of the fog and the flames: the cursor, the destination, the
aimed area and the move and target lines. The fighter whose turn it is has their highlight drawn over the blood, acid
and puddles under them and their label or icon drawn clean of dirt, but they are shaded with the rest of the world: in the dark
they are hard to see, as anyone. While you pick for them the sides show, and the highlighted fighter with them.

ctrl+k `r` shows coordinate rulers along the top and left edges (when the pane has room), so you can read a cell's x and y:
useful with `--place` and `--zone`.

Lights are part of the map: a fireplace or a lamp brightens the cells it sees, fading with distance. They are only
drawn; they change no rule.

## The 3D view and the tactical view

Fights open with the map in 3D in the browser. `v` with the map focused shows the tactical view (the flat map, seen from straight
above), and `v` again the 3D view. The browser remembers it: the choice is written to `data/settings.json` (`"map_3d"`,
[Settings](settings.md#map_3d)), so the next fight opens the way you left it.

The switch is a short camera move, under half a second. Toward the tactical view the camera rises and turns to look
straight down while its view narrows, so the level flattens into the map: the walls and the furniture sink into the
floor, the fighters' cards fold down onto their cells, the 3D view's own marks (the ring at the feet, the effects,
the callouts, the labels) fade out, and what lies outside the flat map's window fades to the page's background. Its
last frame is the tactical view, cell for cell, and the flat map takes over from it. Toward the 3D view the same move
runs backwards from the tactical view as it was. `v` again mid-way turns the move back from where it is; any other key
or a click ends it at once on the view it was going to, and a turn that arrives meanwhile plays on that
view. Without WebGL2 there is no move (there is no 3D view to move from).

The 3D view is the same map, seen from the south at a slant, the camera on the window the flat map would show: walls, counters, tables, crates and
pillars stand up from the floor, each as tall as its tile says ([Maps](maps.md#tiles-and-tilesets)); a blocking cell
whose tile says nothing stands as a wall when it blocks sight and as a low block when it doesn't. A wall close to you,
with open floor beyond it, is cut low so it doesn't hide what stands behind it. Fighters stand up as cards facing you:
their portrait, in its own colours, for one whose sheet names a `portrait` ([Settings](settings.md#portraits)), else
their icon or a person's shape in their side's colour. A card with no portrait has its label printed on the chest in the
side's colour, on a small dark plate, like a jersey's number; a portrait has
none (ctrl+i, below, names everyone); a fighter down, or a body, lies flat on their cell, the label lying with the card. The cards
are part of the world: the shade and the fog darken them, and with gore on ([Settings](settings.md#gore)) they get
dirty as the flat map's labels do, with blood (or the fighter's own oil, ichor, bone or ash), char, acid and poison,
the label included. A fighter whose portrait has a body in parts (made with a second picture of them, see
[Portraits from a picture](command-line.md#portraits-from-a-picture)) goes limp when they die: killed on their feet
they are thrown the way the blow sends them, about a cell for a heavy one, and stop at a wall or the edge of a hole;
killed on the ground they are jolted where they lie. The body stays as it fell, with its dirt; a skirt or a long coat
swings and folds with it. Wherever it lies, it still counts on the cell they died on, and a click on it is a click on
that cell, unless a living fighter is under the mouse too (you can [drag it about](#dragging-the-fallen), too). A fighter knocked down alive
goes limp too, thrown the same way, but only to look at: they are still on their own cell, and are drawn there again when they
are moved or get up. Hurt again they stay as they fell, and a blow that kills them throws them on from there.
On a map with floors, one who goes over an open edge and ends up lying goes limp at the edge, turns as they drop, and lands on the
floor below as they fell. Nothing else takes a body down a floor: one thrown near a hole stops at its edge.
About half the falls turn over on the way and end face down, by chance; only a fighter whose portrait has a back can.
You can tell who is down from who is dead by how they move. One out cold, or down for good, twitches every few seconds: a limb,
the head, a shoulder, the whole back; one who lies awake stirs slowly instead. A dead one twitches for a few seconds after the kill,
weaker and weaker, then lies still for good. The harder the blow that put them there, the stronger the twitches, and the longer a
dead one's last ones go on. A joint doesn't go back quite where it was, so the pose changes as time passes. This too is only to look
at: it changes nothing in the fight, and a page loaded again starts the living over from the pose they fell in.
The others lie flat as they are, and never move. A body keeps the dirt it
died with, and the fighter whose turn it is keeps theirs (unlike the flat map).
A thin white ring on the floor around the feet of the fighter whose turn it is shows in every light and through the
fog. Everything else is the flat map's: the floor's marks and puddles, the paths, the cursor and the
destination, the light and the shadows (a lamp lights the side of a wall that faces it), and the fog, drifting at
three heights.

The walls get dirty too, and only in 3D: the flat map can't show a wall's face. With gore on, the drops of a spray that
the floor stops at a wall splash on the wall's side facing them, at about chest height (lower the farther they flew),
and the bigger ones run down a tall wall; a heavy kill's lumps that hit a wall splat on it. They take the fighter's own
blood (or oil, ichor, bone or ash) and age by the rounds as the floor's blood does. Whatever the gore setting, a fire
on the floor beside a wall soots its foot (higher near where the fire started), dried acid pits it, a live acid
puddle films it, and a fighter shoved or slid into a wall leaves a pale scrape where they hit it (kept with the fight:
an undo takes it back). With gore on, the top of a sandbag or a crate that blood reached is stained as the flat map
stains its glyph.

In 3D the blood on the floor and the walls is one stain on square pixels: thin at the edges, where the floor shows through, dark
where it is deep. New blood joins the old, and so does what a torn body bleeds. The tactical view keeps its characters.

![Blood and char on the Dive Bar's north wall in 3D](images/map-3d-stains.png)

The mouse works as on the tactical view: a click on a fighter's card, a wall or the floor is a click on that
cell. Hold the middle button and drag: the spot you grabbed stays under the mouse. Panning, zooming (ctrl+plus, ctrl+minus, ctrl+0) and following
the fighter whose turn it is move the camera, which glides there; the rest of the map stays in the scene around it.
The camera can go past the map's edges, so a fighter by a wall can be in the middle of the view (ctrl+home, `[`, `]`), and a
zoom keeps the spot you panned to. A small map in a fight that opens in 3D is zoomed to fit; `v` later keeps the zoom you
have. The keys are the flat map's. Who is on which side is yours on demand: ctrl+i draws every fighter flat in their side's
colour (a portrait keeps its own colours, inside a border of the side's), with a ring of that colour at their feet and their label over their head (a fighter down keeps theirs over
the lying card, a body has none). The rings and the labels over the heads show only then, and by themselves while you
pick a target on your own turn.

A turn plays in 3D, at the flat map's pace: the fighters' cards slide from cell to cell with a small hop (a push or a
throw slides with none), a striker's card lunges at the cell it hits, a card on a flashed cell takes the flash's
colour, and a fighter knocked down goes limp (see above) or tips over onto the floor toward the side they fall to (getting up turns them back).
The floor flashes with the hits and shows the moves' paths. The effects stand up, in the flat map's blocky mosaic
look and colours: flames rise from the burning cells as tongues of fire leaning the way the fire spreads, with
embers over them and a glow on the floor (a burning tile's flames too); with gore on, blood, bone chips and lumps fly
off the struck fighter and land where their stains appear (a drop that hits a wall ends on the wall's splash), and a
squeeze's crack shows over the held fighter; dust puffs up from a fighter shoved into a wall, with stone chips;
acid arcs from the spitter's mouth and splats on the floor, and a burn fizzes up from its cell; a thrown thing flies
at chest height along its line with a short trail. The callouts ("miss", "crit!") float over their cell. Any key but
a look around ends the animation at once, as on the flat map; the flat map's own effects are as they always were.

The 3D view needs WebGL2 with a real graphics card. Without one (an old browser, a software renderer, `?gpu=0` in the
page's address) the tactical view shows instead, with "3D needs WebGL2" over it.

![The Dive Bar in 3D](images/map-3d.png)

### Dragging the fallen

`g` turns the grab mode on, whatever panel you are in, and "grab" shows on the map's border. In it the pointer is a hand over
a body that went limp in 3D (see above):

- **drag** it with the left button: it follows by the part you took it by, with its weight, over the floor;
- **hold Shift** and it is lifted off the floor and hangs from your hand; let Shift go and it is lowered again;
- **press `f`** with a body in the hand and it turns over: its back to you, or its front again. Only a fighter whose portrait
  has a back does (see [fights-portrait](command-line.md)); dragged hard along the floor, across itself, such a body may also roll over by itself;
- **let the button go** while you move and the body is thrown.

A body stops at walls, at the edge of a hole and at stairs, lies on or slides off tables and counters, and passes through the fighters.
A part that came off is dragged by itself. A body can be taken once it lies still, on the level shown; the living can't, nor
can the ones that only lie flat. The middle button still pans, and a turn can play while you hold one.

It is only for show: nothing in the fight changes. A dragged body still counts on the cell it died on, and with the mode off a click on it, wherever it lies,
is a click on that cell. Where you left it lasts until the page is loaded again or the death is undone. In the mode a left
click does nothing else on the map. `g` again or Esc leaves it, and so does the tactical view, where it doesn't work.

### Torn clothes

In the 3D view a fight shows on what the fighters wear, if their portrait was made with [layers](command-line.md#portraits-from-a-picture):

- **a cut** leaves one or two long slits, **a stab** a small hole, and a hard one a smaller hole on the other side; **a blow** splits
  a seam here and there; **fire** and **acid** eat ragged holes, the acid's running down. The more the damage, the larger the hole.
- Through a hole shows what is under it: a dress shows the tights, and a hard hit goes through those too. A blow
  [aimed](fight-screen.md#the-turn-panel) at a part of the body lands there; the others land where chance has it, one in seven on the head.
- With gore on, a hit marks what is round it as well: blood, char, acid, a bruised face. With it off only the tears show.

![Two fighters in 3D after a few hard hits: a cut hoodie, a torn dress over tights, a shoe on the floor](images/map-3d-torn.png)

It is battle damage and no more than that: the innermost layer never tears, and nothing loses more than two fifths of its front or of its back.
The same tears are on the card, on the body as it falls, and on both its sides when you turn it over.

**Shoes** don't tear, they come off: a hit may knock one off, the more likely the harder it is, and far more likely on that foot or shin.
It flies, bounces and lies by the cell where it happened. Those of the dead also work loose as you
[drag the body about](#dragging-the-fallen), sooner if you pull it by the shoe; load the page again and such a one is back on the foot. A foot without
its shoe is hit like the rest of the body, and what is on it tears.

Tears stay when a fighter is healed, go with them into the next fight of a campaign or a world and through a whole tournament, and are gone after a night's
sleep. They are only for show: no roll and no rule looks at them, a shoe on the floor can't be picked up, and the tactical view shows none of it.
[Two settings](settings.md#tearing-and-shoes_slip) say how much clothes tear and how easily shoes come off.

### Levels in 3D

On a map with [levels](#levels) the 3D view is a building. The level shown and every one below it are drawn, each a
storey (1.6 cells) under the next, the ones below a little darker. A floor has a thickness, its open air is a real
hole, a wall under it reaches up to it, and stairs are steps. What is above the level shown is cut away.

- **Someone on a level above** is a ghost: their card, half transparent, at their height, with a thin line down to the
  spot they stand over. The mouse goes through a ghost, to the floor behind it.
- **Someone below, under open air**, is seen through the hole. Where the floor's edge or a wall hides them, their shape
  shows through it in their side's colour. Under solid floor they don't show; the line under the map counts them.
- ctrl+`,` and ctrl+`.` move the building past the camera in a quarter of a second, and the window stays where it was. A click on
  the way ends the move first.
- A fighter who falls drops from the one floor to the other: on their feet if they land so, limp from the edge on if they
  end up lying (when their portrait has a body in parts). One on the stairs climbs, and a bottle thrown over the
  railing flies down to where it lands.
- **The mouse** reaches every level you see: a click through the hole on a fighter, a table or the floor below is a
  click on that cell, and the level shown stays the same.

Switching to the tactical view ends on the level shown.

![The Mezzanine Bar in 3D: the bar floor under the mezzanine, through the gap](images/map-3d-levels.png)

## Marks on the ground

A fight leaves its traces on the floor, and they stay until the fight ends. They pile up: a second wound on a
cell bleeds over the first, and no mark ever replaces or wipes another:

- a bleeding fighter leaves drips along the cells they walk, and blood where they stand when they bleed;
- a critical hit, or a hit that takes a quarter of the target's health or more, sprays blood on the cell behind them,
  away from the attacker (on their own cell when a wall or the bar is there);
- a death leaves a pool under the body;
- a firebomb (or any action that sets people on fire) scorches the cells it bursts on, and a bottle that misses
  scorches the cell it lands on;
- a burning fighter singes the cells they walk and the cell they burn on.

A mark tints the cell's floor (dark red for blood, unless the fighter's sheet gives their blood a colour of its own,
`blood`: green for a monster, blue for a machine's oil; soot black for a scorch) and, on bare floor, shows a faint glyph
(`, ` `░ ` for blood, `∴ ` at the middle of a burst, `: ` `. ` for scorch). A cell shows its newest mark; a fighter,
a body, an object, a path or the cursor is drawn over it, and a bleeding or burning fighter keeps their marker. A wall,
a table or the bar never gets a mark, nor does water or lava (a tile with a `liquid`,
[Maps](maps.md#tiles-and-tilesets)). In the browser, a fresh mark landing on a liquid dissolves instead: blood clouds
the water in its own colour and fades in seven seconds, a fire's soot rises off it as steam, and blood sizzles on lava with a puff of
steam; a mark there from before shows nothing. A shallow puddle or an oil spill (a tile with `wet`) is drawn in the
browser as a still film over its floor, the floor's dots showing through, one puddle with a ragged edge however many
cells it covers; oil is darker, with faint rainbow bands. A stain on it stays, under the film: in water blood blooms,
spreading paler and softer over three seconds, kept inside the puddle; on oil it won't mix and pulls into separate
darker drops; the part of a stain off the puddle is drawn as on any floor, and a stain there from before shows its
settled look at once. Marks are only drawn: they change no rule, and undo takes them back with the
turn. A tileset can draw them fainter or not at all ([Maps](maps.md#tiles-and-tilesets)).

Every mark on a cell is drawn, the newest on top, and blood ages: a fresh mark dries to dark red in
seven seconds, then darkens a little more every round, to a brown-black twelve rounds later, which it keeps (it never
fades away). Oil, ichor, ash and bone, scorch and soot don't age.

### Gore

With `"gore": true` in `data/settings.json` ([Settings](settings.md#gore)), the browser draws a fight's harder
traces too. The view stays a fixed view from above: what moves is short and stays on a cell or two, and what lasts is
a mark on the floor.

- **Lumps:** a kill that goes a quarter of the victim's health or more past the point of death throws three to eight
  lumps (clots or splats) away from the blow, and the spray reaches farther the further past death it goes.
- **Far past death:** with `"gore_overkill": true` too ([Settings](settings.md#gore_overkill)), a devastating kill goes
  on growing where the others stop: up to some thirty-five lumps, landing farther off, and nearly three times the
  drops. It still has a limit, at about five times the victim's health past the point of death for the lumps, and
  nearer two for the spray.
- **Parts lost:** with both settings on, in the 3D view, a cut or a blunt blow that goes the victim's whole health past
  the point of death takes a part off a fighter whose portrait has a body in parts: a blade a head, an arm, a leg or a
  piece of one, or it cuts them in two at the waist; a blunt blow only limbs. From two and a half times their health,
  several. The further past death, the farther the parts are thrown, up to twice their health. The stumps spurt and
  leave pools for about three seconds. Who loses a whole leg in a skirt or a long coat loses it from the knee. A part
  still belongs to the body: a click on it is a click on the cell they died on. A stab, a fire or bleeding to death takes
  nothing off, and the map keeps no mark of it.
- **The blow's shape:** a slashing hit's blood flies off in two curved swooshes of drops; a stab's critical hit
  spurts three times, a short way ahead.
- **Against a wall:** a spray's drops pile up along the wall's edge instead of being cut off.
- **Dragged and crawling:** a dragged body, or a fighter crawling while down, leaves a smear.
- **Bodies you drag about** in the 3D view ([Dragging the fallen](#dragging-the-fallen)) smear their blood:
  - what is bloody leaves a trail that thins, breaks into streaks and stops after some four cells; the raw end of a lost part goes on
    for longer;
  - a pool it is pulled through is wiped, down to a thin stain, and pushed about: it soaks the body, and is used up in the end;
  - lifted, it drips, slower and slower; let fall or thrown, it leaves a print where it lands, bigger the harder it does;
  - it marks the tops of tables and counters too, and the sides of what it hits, where the blood runs down.

  The tactical view shows the same trails and wiped pools on the same cells (the sides of walls are the 3D view's alone). They
  stay until the page is loaded again; undo a death and that body's are gone, and what it wiped is back.
- **Tracked blood:** walking through a pool splashes drops out of it and leaves shapeless blots on the next four cells,
  fainter each step.
- **A hard fall** leaves a splat; **a broken object** leaves matte bits (an object's `debris` colour, else
  grey-green glass); **a squeeze** cracks white for a moment, and a knockdown, a landing or a shove into a wall puffs up
  dust.
- **A struggle** on a bleeding fighter pushes the blood under them outward.
- **Someone who dies burning** leaves a black-brown char instead of a pool, its embers dying out.
- **Soiled labels:** a fighter's label shows the damage they have taken, by its kind, more of each the more of their
  health it cost (a look is at its fullest at half their health): blows, cuts, punctures and bleeding stain it in
  blood, fire chars it black-brown with dull embers, acid tints it the acid's yellow-green with pale pits, poison
  leaves livid purple blotches with sickly green veins. The blood is in the look of what they are made of: their own
  `blood` colour (dark red by default), ichor green with darker clots, a machine's oil dark and glossy, bones as pale
  chips, ash as grey smudges. Healing cleans some of it off at random, as much as the health it gives back; a night's
  sleep leaves them clean, and the dirt goes with them into the next fight of a campaign or a world (a tournament cleans everyone between rounds) as
  their health does. A fighter hurt by something with no kind (paying for a move with their own health, an object
  that hurts) gets no dirt from it, and the dead keep the dirt they died with. A fighter drawn as an icon is soiled
  the same way over the icon's shape. In the 3D view the stains are on the card's own mosaic: they soak into what is
  under them, with runs and drops, leave most of the face and the whole of the label clear;
  [two settings](settings.md#gore_most_covered-and-gore_spare_face) say how much they cover.
- **Stained cover:** a spray (or lumps) that lands on a partial cover (sandbags, a crate: a cell with `cover`), or
  points at it, stains the cover's glyph in the blood's colour and look, more with every spray (one light, three or
  more in full), darkening with the rounds as blood on the floor does. A wall with no `cover` only gets the drops
  along its edge.
- **Heat and cold:** blood by a fire dries black in a second or two; on a cold tile (snow, ice:
  [Maps](maps.md#tiles-and-tilesets)) it stays bright.
- **By the water:** a body's pool next to water keeps feeding clouds of blood into it for as long as it lies there.
- **What they are made of:** a fighter's `gore` ([Characters](characters.md)) draws ichor green, a machine's oil in
  its colour with bolts for lumps, bones as chips with no blood, ash as grey heaps.

## Fog

A map or a scenario can have fog ([Maps](maps.md#a-map-file), [Scenarios](scenarios.md#the-fields)): a pale veil
over the whole map, thicker in some places than others, that drifts slowly while the map shows. Thick patches show
`░░` on bare floor; a fighter's label keeps most of its colour so you can still read it, and the cursor and the
destination stay clear on top. Fog is only drawn: it hides nobody, and it changes no rule and no line of sight.

The marks are drawn as shapes (drops, sprays, pools, charred bursts that flash as they
land), made of characters as the creature figures are: shade and quadrant blocks where the stain is thick, braille dots
on its soft edges and faint parts, each in the stain's colour, the same characters at every zoom. The fighters stand
over them: no stain or glow shows through a fighter's cells (a body lies among the stains as before), and only the
flames and the fog pass over a fighter. The fog drifts smoothly over the map, thinner round the fighters. A fiery area (a dragon's breath, a lobbed
firebomb) bursts into flames there, drawn in characters too over a faint soft glow: they start where the attack comes from (the dragon's mouth, the bottle's landing)
and run out over the cells it caught, in the attack's direction, then die down and leave a scorch the shape of the
area, darkest near where it started. The flames never cross a wall the area stopped at. The turn waits for them (a
little under a second; a key cuts it short).

The way you plan is drawn as a line there, over everything on the map: from the fighter through each step, with a dot
on every step and a ring on the destination, in the colours of the path's `∙` (pale for the move, green for the
move after the action). A throw's or a shot's line is one straight amber line from where you throw to the target (or
to where something blocks it). A shove's arrow stays an arrow.

Fighters on the ground lie on their side there: a prone, downed or unconscious fighter, a sleeper, and a body have
their label turned a quarter. A fighter knocked down falls away from whoever put them down (to the left when the
attacker stands to their right, and the other way round); one who drops or falls on their own, or who was already
down when the fight was opened, lies to the right. When a fighter goes down while the map shows, their label tips
over (after the blow lands); when they get back up, it turns upright again. Big fighters turn the label on their
first cell.

A fighter whose sheet names an `icon` (the shipped dragon, drake, cyclops and siege mech) is drawn there as that
picture over their whole footprint instead of a label and `▒` blocks, made of block and braille characters and
standing on the bottom row's baseline like a letter ([Settings](settings.md#icons)). It looks as their label would:
in their side's colour, faded as they get hurt, dimmed when they're down, grey when dead, underlined when the computer
plays them; on their turn the whole footprint is reversed, and a hit's flash or a bleeding fighter's background
covers all of it. They walk with the turn's motion, and lie down and get up as the labels do: the whole picture turns on its
side. A fighter standing on a dead one's picture is drawn over it.

![Blood, scorch and fog after a short fight](images/ground-marks.png)

## Motion and callouts

With motion on (the default), each turn is animated on the map before the next one: the mover walks their path, a
thrown bottle flies, a hit flashes red (brighter for a critical) and fades back, along with the target's lines in the
fighter list, a pushed fighter slides. A turn plays
in order: the move before the action, the action and its effects (with a short pause to read them), then a move after
it. Any key or click finishes the animation at once and then
does what it does, but for the ones that only look around the map (the ctrl keys, `[`, `]`) or change what is on
screen (a panel's key, `z`, `q`, the map's `v`): the turn plays on, on the level you turn to as well. ctrl+k `m` turns motion off and on; `--motion off` starts with it off. Dry runs are never animated.

Motion keeps fixed speeds: a fighter walks a cell in a twentieth of a second, however far they go, so a long dash
takes longer than a step (a 24-cell run is over a second), and a long throw flies longer than a short one. The turn
goes on only once its animation has finished; in the browser, once the page has shown every frame of it. The
**motion speed** makes every animation faster or slower at once (the walk, the flight, the flash, the pauses, the
flames): `}` steps it up and `{` down through ×0.5, ×0.75, ×1, ×1.5, ×2 and ×3, from the next turn. Each change is
written in the log ("Motion speed: ×1.5") and the title bar shows it while it isn't ×1 ("motion ×1.5").
`--motion-speed X` starts at X (any positive number: `--motion-speed 2` is twice as fast), and the fight's folder
keeps it, so `--resume` goes on at the same speed (`--motion-speed` given with `--resume` wins).

Callouts are short labels after each turn: the action's name next to the actor, and what happened over the target
("hit", "miss", "crit!", "down!", "out cold", "dead", a condition, "trap!"). They are the action's own moment: when
the fighter moves on after the action, the callouts show with them still in place, go, and only then do they move.
`--callouts off` turns them off.

## Tiles

The map is drawn with a tileset: `dark` (the default) or `ascii`, the map's own characters, for a look without
box-drawing characters. `--tiles ascii` picks it, `--tiles PATH` a tileset file of your own. Water ripples with foam along its banks and lava's
crust drifts over its glow, with a bubble here and there; a cell with something on it keeps its plain look.
[Maps](maps.md#tiles-and-tilesets) explains tilesets for creators.
