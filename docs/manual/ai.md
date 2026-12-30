# The AI

The AI can suggest a move for any fighter, and it can play fighters for you, one side or the whole fight.

## Suggestions

On any turn, `i` asks the AI what this fighter should do. It selects its pick in the panes (the move on the map, the
target, the action, the object to pick up, who to compel), focuses Act, and lists its four best moves in the details,
each with its move and its reasons. A toast sums up the first. Nothing is played: press `x` to play the pick, `X` to
try it, or choose something else.

![An AI suggestion in the details](images/ai-suggestion.png)

The reasons are short: what the move does now ("bark on Zoie Ross: -2.5 played out"), what it sets up later, and
whether it was "picked among N close calls". The chances behind its first guess are the rules' own, exact; then it
looks a few moves ahead by playing its best moves out on the dice, so its numbers are estimates, not promises.

## Fighters the AI plays

Mark a fighter as AI-played and their turns play themselves:

- `--auto NAME` on the command line (repeatable): `--auto "Wolf 1" --auto "Wolf 2"`;
- `A` on their turn, which hands them to the AI from now on (press it again on a later turn of theirs to take them
  back);
- the AI column of the sides screen (`S`).

In a scenario, the creatures it brings are AI-played already, and your slots are yours.

An AI-played fighter is marked `AI` in the fighters' bar and underlined on the map. Before each of its turns the log says
what it picked and why. While it thinks, the screen keeps answering your keys; Act and Dry run wait.

The AI also works ahead while auto-play runs: it picks the next fighters' moves
while the current turn is shown and animated, so in a fight the AI plays alone a turn rarely waits for its pick.
That changes nothing about the fight itself: with the same seed it plays exactly as it would without working ahead.
Pausing, taking a turn back or changing a fighter's settings throws that work away, and nothing waits for it.

### Speed, pause and step

The AI waits a moment before each of its turns so you can follow: 0.8 seconds unless you say otherwise.

- ctrl+k `+` makes it faster and ctrl+k `-` slower (the list stays open, for more than one step), through 0, 0.2, 0.4, 0.8, 1.5, 3 and 6 seconds. The title bar shows
  "AI delay 0.8 s" while anyone is AI-played. The change applies from the next AI turn.
- The delay counts from the start of the AI's turn, and the time the AI takes to pick counts toward it: a turn plays
  once its pick is in and the delay has passed, so a pick slower than the delay plays as soon as it lands.
- In the 3D view a turn that knocks someone down lasts until the body lies still, and a moment more; the delay comes after it. Any key skips
  the wait.
- `--delay SECONDS` sets it at the start (0 plays as fast as the screen can).
- `p` pauses the AI and resumes it.
- `.` plays exactly one AI turn, also while paused.

With motion on, the delay starts after the turn's animation (the next turn begins when it ends).

### When the AI stops by itself

Auto-play pauses, with a line in the log and a toast saying why, when:

- everyone still able to act is AI-played and on the same side (nobody left to fight);
- the AI's pick is blocked, or it sees no legal move;
- 30 rounds have gone by with only AI turns, so a fight that has stopped going anywhere can't run forever.

Press `p` to let it go on, or `.` to step.

A fight where nobody does anything stalls: after a while the log says "The fight has stalled (2 rounds): idle moves
cost more", and the AI starts preferring moves that get things going. Words count as doing nothing: a taunt or a
"call them out" that only rattles or dares the enemy stalls the fight like covering up, and so does a turret's bolt
or a trap's grip, or a blow on a trap: only a fighter hurting a fighter, or closing in, gets it going again. A
fighter who keeps making the same move in the same spot also tries the next best move it had not looked at closely,
so a loop of taunts gives way to a blow.

## Sides

Fighters on the same side are allies: the AI goes after their enemies, not after them, and flanks with them; the
zone-of-control and flanking rules follow sides too. A fighter's side comes from:

1. this fight's setting: the sides screen (`S`) or `--side NAME=SIDE`;
2. else their sheet's `side`;
3. else, for creatures, their kind: all the wolves of a fight stick together;
4. else nobody: they are on their own and everyone is their enemy.

The fighters' bar and the map colour each fighter by their side, and hovering a fighter's card names it.

## Traps

A trap or a turret (a fixed creature, see [Creatures](creatures.md#traps-and-turrets)) is a hazard to the AI, not
an enemy: it never walks up to one, and a trap left standing doesn't keep it fighting. It still keeps out of the
cells a trap hits. It attacks a trap only for the danger that takes away: one that keeps hitting it or its allies
where they stand, or one that blocks the only way to the enemy (then it walks up to it and breaks it, and goes on).
The reasons call that "later: breaks the trap's threat". A trap that only grabs, trips or pins (chains that snare
and bind) is as much a danger as one that cuts, and breaking free of its grip is worth the danger it ends ("later: out
of their grip"). Hiding from a turret round a wall is no safer than standing beyond its range.

## Death actions

A fighter with a death action (a mech that explodes, a blobling that bursts: see
[Actions](actions.md#death-actions)) is priced for its blast as well as its blows:

- a move expected to kill it is worth what the blast does to everyone it would catch, the AI's own fighter where the
  move leaves them: harm to their foes a gain, to themselves and their allies a cost ("sets off explode"). So the AI
  finishes a mech from outside its blast when it can, is glad to blow it up among its enemies, and doesn't mind a
  small burst;
- standing inside the blast of a fighter about to die costs that blast's harm, times how likely the fighter is to die
  before the AI's fighter acts again: nothing for a healthy one, all of it for one down and bleeding out ("later: out
  of the blast of Siege mech"). An ally's blast hurts as much as a foe's.

It looks one blast deep: a blast that kills a second mech is left to its look-ahead.

## The room

The AI reads the map's hazards (see [Maps](maps.md#legend-entries)) from what a fighter can know: a hidden trap counts only once it
has gone off. It keeps its own fighter off cells that hurt to enter or to stand on ("terrain"), and it uses the room
against the enemy:

- a shove, a drag or a throw is worth what the cells it puts the enemy on do to them: shoved down a stairwell,
  through a window, onto a glass table ("terrain: shoved into the open stairwell"), times the chance to land it;
- it chooses where a throw lands and where a drag ends when one of the cells is worse for the enemy than the others
  (on plain floor it leaves that to the rules);
- it stays away from standing with its back to a hazard an enemy next to it could shove it into ("later: terrain:
  could be shoved into a tall window").

On a map with levels (see [Maps](maps.md#levels)) it plays the high ground: a fighter who can't reach the enemy this
turn and holds something to throw or shoot (a bottle, a sling), or finds one lying on its way, looks for a **perch**,
a cell on a higher level that sees the enemy within throw range. When the nearest perch is about as close as the
enemy (at most three steps farther), it heads there instead of walking straight at them ("later: up to the
mezzanine to throw at Bo"), to throw down from above (+1 to hit). A fighter with nothing to throw doesn't climb for
it.

Shoving someone who is already as far gone as its lethality allows is no gain, and an ally is never shoved into
anything on purpose.

## Lethality

How far the AI goes against an enemy who is losing, per fighter:

| Lethality | The AI stops attacking someone once they are... |
| --- | --- |
| `unconscious` | unable to act (out cold or down) |
| `down` | down (the default) |
| `dead` | dead: it keeps going on the downed |

Set it in the sides screen (`S`), with `--lethality NAME=LEVEL`, or in the sheet's `lethality`. Death Match sets
`dead` for both of its slots.

## Attitudes

How the AI plays a fighter, beyond who their enemies are: whether they fight at all. Not every fighter in a scene is
a fighter: a bystander, a hostage who should follow their rescuer out, a shopkeeper who only hits back.

| Attitude | The AI... |
| --- | --- |
| `aggressive` | goes after the enemy (the default: every fighter plays this way unless told otherwise) |
| `defensive` | holds its ground: attacks only an enemy within reach or one who has attacked it this fight, and walks only towards those who attacked it |
| `passive` | never attacks: covers up when an enemy is within reach, else steps away. Hit while cornered or pinned, they want to give up at once (no nerve roll), back off and run at the first chance |
| `avoiding` | never attacks: keeps away from enemies, heads for the nearest exit and runs for it there (on a map with no exit, the safest cell) |
| `follow` | never attacks: stays next to its leader and goes out with them; with no leader on the map, it plays as avoiding |

A follower's **leader** is the nearest fighter on the map on their side who is aggressive or defensive. When the leader runs for it, the follower runs for it too from the same door.

**Harmless foes come last.** The AI turns to an enemy who never attacks (passive, avoiding, follow) only once no enemy
who fights back is left; lethality still decides what happens then. A thug ignores the bystander and goes for the
brawler, and only after the brawler is down does the bystander have reason to worry. Put the bystanders on the
attackers' side if they should be left alone for good.

Each fighter remembers who attacked them this fight (hit or miss; a trap is no grudge, nor is someone getting away
from them), which is what a defensive fighter answers.

Set it in the sides screen (`S`, the column after lethality), with `--attitude NAME=ATTITUDE`, in a scenario's preset
or wave fighter (`attitude`), or in the sheet's or creature template's `attitude`. The shipped `man` and `woman` are
passive. An attitude only shapes the AI's picks (its turns, suggestions and its playouts, where everyone plays at
their own attitude), never what the rules allow a fighter you play yourself; the one rule it touches is a passive
**sheet**'s giving up when cornered and hit. Strength ratings play everyone aggressive.

## Styles

The AI plays a fighter after their fighting style: the sheet's `style`, or `ai_style` when the AI should play them
differently from how they were built. The style leans the AI's picks; the situation still decides.

| Style | Leans towards |
| --- | --- |
| `brawler` | damage, and cares less about what a miss costs |
| `grappler` | clinches, pins and holds |
| `dodger` | defense and getting out of trouble, careful about risks |
| `trickster` | conditions and compulsions (dazed, rattled, goaded) |
| `tank` | defense, and spends stamina freely |

A sheet with no style, or one the AI doesn't know, plays neutral. The suggestion says which style it played as
("grab and clinch on Dario as a grappler: ..."). Strength ratings ignore the style: a rating measures the sheet.

## Same seed, same fight

`--seed N` fixes the dice and the AI's choices: the same fight played twice with the same seed and every fighter
AI-played gives the same log. The AI has its own random numbers, separate from the dice.

```bash
uv run fight --scenario "Dogs in the Alley" "Aida Grassi" "Zoie Ross" --seed 7 --auto "Aida Grassi" --auto "Zoie Ross" --delay 0.4
```
