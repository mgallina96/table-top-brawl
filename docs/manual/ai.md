# The AI

The AI can suggest a move for any fighter, and it can play fighters for you, one side or the whole fight.

## Suggestions

On any turn, `i` asks the AI what this fighter should do. It selects its pick in the panes (the move on the map, the
target, the action, the object to pick up, who to compel), focuses Act, and lists its four best moves in the details,
each with its move and its reasons. A toast sums up the first. Nothing is played: press `x` to play the pick, `d` to
try it, or choose something else.

![An AI suggestion in the details](images/ai-suggestion.svg)

The reasons are short: what the move does now ("bark on Zoie Ross: -2.5 played out"), what it sets up later, and
whether it was "picked among N close calls". The AI looks a few moves ahead by playing its best moves out over every
way the dice can fall, so the chances in its reasons are the rules' own, exact; what it can only guess is the reply of
the others (it plays them as it would play them), so its numbers are estimates, not promises. When a move has more
outcomes than it keeps, its reasons end "pruned 12%": that share of the unlikeliest outcomes was left out.

## Fighters the AI plays

Mark a fighter as AI-played and their turns play themselves:

- `--auto NAME` on the command line (repeatable): `--auto "Wolf 1" --auto "Wolf 2"`;
- `A` on their turn, which hands them to the AI from now on (press it again on a later turn of theirs to take them
  back);
- the AI column of the sides screen (`g`).

In a scenario, the creatures it brings are AI-played already, and your slots are yours.

An AI-played fighter is marked `AI` in the roster and underlined on the map. Before each of its turns the log says
what it picked and why. While it thinks, the screen keeps answering your keys; Act and Dry run wait.

### Speed, pause and step

The AI waits a moment before each of its turns so you can follow: 0.8 seconds unless you say otherwise.

- `+` (or `=`) makes it faster and `-` slower, through 0, 0.2, 0.4, 0.8, 1.5, 3 and 6 seconds. The title bar shows
  "AI delay 0.8 s" while anyone is AI-played. The change applies from the next AI turn.
- `--delay SECONDS` sets it at the start (0 plays as fast as the screen can).
- `p` pauses the AI and resumes it.
- `.` plays exactly one AI turn, also while paused.

With motion on, the delay starts after the turn's animation.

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

1. this fight's setting: the sides screen (`g`) or `--side NAME=SIDE`;
2. else their sheet's `side`;
3. else, for creatures, their kind: all the wolves of a fight stick together;
4. else nobody: they are on their own and everyone is their enemy.

The roster shows each fighter's side and the map colours them by it.

## Traps

A trap or a turret (a fixed creature, see [Creatures](creatures.md#traps-and-turrets)) is a hazard to the AI, not
an enemy: it never walks up to one, and a trap left standing doesn't keep it fighting. It still keeps out of the
cells a trap hits. It attacks a trap only for the danger that takes away: one that keeps hitting it or its allies
where they stand, or one that blocks the only way to the enemy (then it walks up to it and breaks it, and goes on).
The reasons call that "later: breaks the trap's threat". A trap that only grabs, trips or pins (chains that snare
and bind) is as much a danger as one that cuts, and breaking free of its grip is worth the danger it ends ("later: out
of their grip"). Hiding from a turret round a wall is no safer than standing beyond its range.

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

Set it in the sides screen (`g`), with `--lethality NAME=LEVEL`, or in the sheet's `lethality`. Death Match sets
`dead` for both of its slots.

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
