# Tournaments

A tournament puts a cast of fighters (or of crews) through a series of matches. Each round is played on a
[scenario](scenarios.md) (its map, objects, traps, objectives and waves), the same one for every match of that round.
There are five formats. Two are made of matches between two entrants:

- a **knockout**: the entrants meet two at a time, the losers are out, the winners go on until one is left. Before
  each round the entrants still in are paired at random, and who takes which side of the scenario is random too;
- a **round robin**: everyone meets everyone once, over **matchdays**. A win is a point and a **table** ranks the
  entrants; the top of the table wins, or the top 2, 4 or 8 go on to a knockout **playoff**.

In the other three everyone stays in to the end, every round pays **points**, and the table decides
(see [Points tournaments](#points-tournaments)):

- a **free for all**: everyone in one fight each round, each on their own side (or team against team against team). The
  later you fall, the more points you get;
- an **agility** tournament: each runs a course alone, and the fewest turns get the most points;
- a **mixed** tournament: every round has its own type: duels, a free for all, agility, or **random teams**, drawn for
  that round alone.

The entrants are single fighters (**participants**) or **teams** of fighters who fight together: a team match is one
fight with both teams in the scenario.

Tournaments are JSON files in `data/settings/modern-city/tournaments/`. Among those that ship: the Back Alley Cup (a knockout of sixteen, from the
court to the death pit, whose final is a [high-risk round](#high-risk-rounds)), the Roster Round Robin (six of the roster over five matchdays, then a playoff of four), the
Crew Clash (four crews of two in a knockout), and one or two of each points format: Last One Standing (six in a free for all on four maps),
the Crew War (four crews of two all at once), the Rooftop Dash (six runners on two courses) and the All-Rounder (a
mixed one with a round of each type).

## Playing one

The start menu's **New** → **New tournament** lists the tournaments of `data/settings/modern-city/tournaments/` (or `--tournaments DIR`), a summary
of the highlighted one beside the list: its format, the entrants and who the AI plays at the start, the rounds with
their scenarios, recovery and the playoff. One with a problem is dimmed with its first error and can't start. Enter
starts the highlighted one, as `--tournament` does; Esc goes back to the menu. When you quit the bracket, the menu
comes back with the tournament at the top of its list.

On the command line:

```bash
uv run fight --tournament "Back Alley Cup"
uv run fight --tournament "back alley cup" --seed 3 --auto "Aida Grassi"
uv run fight --tournament "Roster Round Robin"
uv run fight --tournament "Crew Clash"
```

(the tournament's `name`, any case, or its file: the files have uuid names; `--tournaments DIR` looks in another
folder). `--seed N` draws other pairs than the file's seed; `--auto NAME` starts a fighter (a participant, or a team's
member) on the AI.

### The bracket screen

![The bracket screen of the Back Alley Cup after its first match](images/bracket.png)

For a knockout, the bracket shows each round so far as a column of matches: the two entrants, a tick by the winner and
how they won (the scenario's objective, the referee's call, or a walkover). The next match is highlighted; the rounds
still to draw are named. A high-risk round says so after its name: "Final · high risk". Beside it, **Still in** lists every fighter left, with the HP they go into their next match
with and who plays them: **you** or the **AI**. In a team tournament each fighter is listed with their team: "Night
Shift · Aida Grassi".

![The Roster Round Robin's table after its first matchday](images/bracket-round-robin.png)

For a round robin, the bracket shows the **table** (rank, entrant, matches played, won, lost, points) beside the
current matchday's matches and the entrant on a **bye** that matchday (with an odd number of entrants one of them sits
out each matchday, each of them once). `←` and `→` step through the matchdays: the ones played with their results,
the ones to come with their pairs and bye. With a playoff, a line under the table marks the last place that goes through;
the playoff's rounds follow as knockout columns ("seeded by the table" until the matchdays are over).

![The All-Rounder's table after its first two rounds, over its third](images/bracket-points.png)

For a points tournament, the bracket shows the **table** (rank, entrant, the points of each round, the total) and
under it one round, titled with its type ("Round 2 of 4 · Free for all"). `←` and `→` go to the other rounds: one played lists
its entrants in order of place with their points (a run with its turns, or "didn't finish"), one to come only its
scenario. Random teams are listed with their members once they are drawn.

| Key | What it does |
| --- | --- |
| Enter | Play the next match |
| ↑ / ↓ | Pick a fighter in the list |
| `a` | Hand the picked fighter to the AI, or take them back |
| `A` | Everyone to the AI (or, when they all are already, everyone back to you) |
| `p` | Pause auto-play, or resume it |
| `←` / `→` | A round robin's matchday, a points tournament's round, before or after |
| ctrl+q | Quit; the tournament is saved, `--resume` goes on with it |
| `b`, `s` | Focus the bracket, the list of fighters still in (their titles show the key) |
| `?` | The keys |

A tournament starts with **auto-play paused**: nothing plays by itself until you press `p`. Paused or not carries
over from the bracket into each match and back, for the whole tournament (`p` switches it on the bracket and in a
match alike). With auto-play on, when every fighter of the next match is played by the AI, the bracket counts down
five seconds and the match starts by itself; any key but Enter pauses auto-play, and Enter starts the match now. A tournament where
everyone is on the AI plays itself to its winner once you press `p`.

### A match

Each match opens on the fight screen as a scenario fight of that round's scenario, the two entrants' fighters in its
slots: a participant in their side's slot, a team's fighters in their side's slots in member order. The sub-title
starts with the round and the match ("Semifinal · Match 1 of 2", "Matchday 2 of 5 · Match 1 of 3"), and the log opens
naming the two entrants ("Night Shift vs Old Hands"). Everything works as in any fight, with three differences:

- the match ends at its outcome: the log says who won and **Enter: back to the bracket**. `K` (keep going) is refused:
  "A tournament match ends at its outcome". The side whose objective is met wins the match for its entrant;
- a match always has a winner. When nobody on either side can act again (all dead, or all down for good), or the
  tournament's round limit comes without an outcome, the **referee** calls it: the side with the larger share of its
  HP left (the mean over a team's fighters, a dead one lowest) wins, and a coin decides a tie;
- the sides are the match's: the sides screen (`S`) refuses to move a fighter to another side ("sides are set by the
  match"). Lethality and who the AI plays stay yours to change.

A match of a high-risk round adds " · high risk" to its sub-title, and plays one more round after its outcome (see
[High-risk rounds](#high-risk-rounds)).

**Who plays whom is never locked.** In a match, `A` hands the fighter whose turn it is to the AI or takes them back,
and the sides screen does it for anyone; on the bracket screen, `a` and `A` do it between matches, fighter by fighter
(a team can have one member on you and the others on the AI). Every change is kept at once and holds for the next
matches, and after a quit. A match where everyone is on the AI goes back to the bracket by itself after its outcome,
unless you took one of them over during it or auto-play is paused: then it waits for Enter.

### Points tournaments

Every round is played by everyone who can still fight, and pays by place on a **ladder**: the last gets 0, and going up
1, 2, 3, 5, 8, 13, 21 and so on, each the sum of the two before. The top of the table after the last round wins. Level
on points, whoever placed first in more rounds is ahead, then a coin drawn once decides.

**A free for all** is one match with everyone in it, each on a side of their own (drawn at random among the scenario's). The
first one downed is last and gets 0; the last one standing wins the round. Who counts as downed is whoever can't act: knocked
down, out cold, dead, or gone. Get back on your feet and you are in it again, and it is your last fall that counts. A
**team** is out when its last member falls. Two who fall in the same turn, and those still standing at the round limit,
are placed by the larger share of their HP left, then by a coin. In four alone, where Zoie falls first, then Pete, then
Lola:

| | Place | Points |
| --- | --- | --- |
| Aida | 1st | 3 |
| Lola | 2nd | 2 |
| Pete | 3rd | 1 |
| Zoie | 4th | 0 |

**An agility round** is one run each, alone on the course, in an order drawn at random. What counts is how many turns the
runner takes to cross the finish line. Equal runs share the better place: with two on 6 turns, one on 8 and one on 9, the
points are 3, 3, 1 and 0. Who goes down on the way, or is still out there at the round limit (40 rounds when the
tournament has none), didn't finish and gets 0.

**Duels** and **random teams** are the other two types of round of a mixed tournament. They only have winners and
losers, so the winners share the round's **pot**: everything the ladder would have paid to as many fighters.

| Fighters | The ladder | The pot | Each duel's winner | Two random teams: each winner | Teams of two: 1st, 2nd |
| --- | --- | --- | --- | --- | --- |
| 4 | 0, 1, 2, 3 | 6 | 3 | 3 | 3, 0 |
| 6 | ... 5, 8 | 19 | 6 | 6 | 6, 3 |
| 8 | ... 13, 21 | 53 | 13 | 13 | 13, 8 (3rd: 4) |

- in a **duel** round everyone is paired at random; with an odd number one sits out with a **bye** and no points, not the same
  one twice before everyone has had theirs. Each winner gets an equal part of the pot, each loser nothing;
- in a **random teams** round the fighters are dealt into teams of the round's `team_size` (one short here and there when
  someone is dead), which fight all at once as in a free for all. The teams split the pot by their places (the last
  team gets nothing), and every member of a team gets the same, the fallen ones included. The teams are forgotten after
  the round.

Recovery, high-risk rounds, who plays whom and resuming are as in a round robin. Whoever can't fight any more isn't in
the later rounds and gets no more points, but keeps those they have: a dead fighter can still win the tournament. A
round with fewer than two who can fight is skipped.

### Between rounds: recovery

Whatever the recovery, everyone goes into the next round **clean**: no blood, burns or bruises left on them. Their
**clothes stay torn**, and the tears add up to the end of the tournament.

With **`full_recovery`** on, every match starts everyone fresh: full HP and stamina, no condition, whatever happened
before, a death included.

Without it (the default), when a round or matchday ends, the losers of a knockout round leave, and every fighter still
in (in a round robin everyone, the entrant on a bye too):

- gets back half their max HP on top of what they ended with, so how badly they went down counts (−5 of 30 comes
  back as 10), at least 1 and never above the max; and all their stamina;
- loses every condition (down, bleeding, a compulsion, stances), any hold and whatever they were holding;
- except **knockdowns**, which are wounds that heal one a round: each recovery takes one off the knockdowns a fighter
  brought into the round and keeps every one they took in it. Knocked down twice in a match, they play the next one
  with two knockdowns, then one, then none (if they don't go down again; out cold isn't a knockdown). While they
  carry any, they stay `wounded`.

**The dead forfeit.** Without full recovery a dead fighter never plays again; with it, neither does one killed in a
high-risk round. A team fields its living members (on its
side's first slots) and plays on short-handed; an entrant with nobody left to field loses each of their remaining
matches as a **walkover**, without a fight ("the other side can't field anyone"). A knockout winner who won by an
objective while dead forfeits the next round the same way.

The character files are never changed: a tournament keeps its fighters' state in its own folder.

### High-risk rounds

A round (or matchday, or playoff round) written `{"scenario": "...", "high_risk": N}`, with N from 1 to 10, is
**high risk**: a blood round, where each fighter gets N **extra turns** after the outcome. `"high_risk": true` (how
older files say it) is the same as 1, and 0 or `false` is a normal round. In each of its matches:

- every fighter starts on lethality **dead**, whatever their sheet or the scenario's slot says: the AI keeps hitting a
  downed enemy instead of leaving them be. The sides screen still changes it fighter by fighter during the match;
- the match's intro says how many: "each fighter has two more turns after the outcome";
- when the outcome comes (an objective met, or the referee's call at the round limit), the winner is decided, then the
  match plays N **extra rounds**, one after the other. At the start of each the log says how many are left, this one
  included ("High risk: two more turns each before the match ends.", then "High risk: one more turn each before the
  match ends."), and every fighter gets one more turn, in turn order from the next one up to the one whose turn
  brought the outcome (the same order in every extra round). A downed or out-cold fighter skips theirs as usual,
  bleeding and timers included (bleeding can kill there). No objective is checked and no wave comes in. When the last
  extra round is over, the log says "The extra round is over." (or "The extra rounds are over.") and **Enter** goes
  back to the bracket; the fighters' state is kept as that round left it. If only one fighter is left alive, the
  match ends at once, without the rounds still to play;
- quitting during the extra rounds is safe: the tournament resumes in the same extra round, with the same fighters
  still to play and the same rounds left;
- a match the referee calls because nobody can act any more ends at once, with no extra round.

There is no new rule for dying: a fighter dies when their HP drops below minus half their max, so a hit on a downed
enemy in the extra turn can finish them, and a miss is just a miss. A fighter killed in a high-risk round **stays
dead for the rest of the tournament, even with `full_recovery`**: their team plays short, or the entrant forfeits by
walkover. In normal rounds full recovery still brings everyone back.

### The table and the playoff

In a round robin each win is a point, a walkover included. Entrants level on points are ordered by their wins in the
matches among themselves, then, once every matchday is played, by a coin drawn once and kept (the table doesn't move
on a reload); while matchdays remain, by name. Without a playoff, the top of the table wins the tournament.

With a `playoff` of 2, 4 or 8, the top of the table goes into a knockout seeded by the table: seed 1 meets the last
seed, seed 2 the one before (for 4: 1 v 4 and 2 v 3; for 8: 1 v 8, 4 v 5, 2 v 7, 3 v 6, so 1 and 2 can only meet in
the final), the better seed on the scenario's first side. The winners meet in the next round, with no new draw; the
final's winner wins the tournament.

### Saving and resuming

A tournament lives in its own folder, `<saves>/<date>_<time>_tournament/`: its state (with a round robin's whole
schedule, its byes and its table's coin), and one fight folder per match played (`stage1_match2/`, an ordinary fight
folder; a walkover has none). It is saved when a match starts, when its outcome comes, between rounds and whenever you
change who plays a fighter.

```bash
uv run fight --resume <saves>/<date>_<time>_tournament
```

goes back to the bracket, or straight into the match that was being played (so does picking it in the start
menu), with the same fighter up.

Inside a match, `u` takes the last turn back, as in any fight (a high-risk match's extra round comes back with it),
until the match's result is recorded; then it says "The match is recorded: it can't be taken back". Who the AI plays is
kept as you set it.

## Writing one

A knockout of participants:

```json
{
  "name": "Back Alley Cup",
  "seed": 7,
  "participants": [
    {"sheet": "fighters/aida_grassi.json"},
    {"sheet": "fighters/zoie_ross.json", "auto": true},
    {"sheet": "fighters/pete_rammer.json", "auto": true},
    {"creature": "wolf", "auto": true}
  ],
  "rounds": ["Alley Court Duel", {"scenario": "The Bridge", "high_risk": 1}]
}
```

A round robin of teams with a playoff of two:

```json
{
  "name": "Crew Cup",
  "format": "round_robin",
  "teams": [
    {"name": "Night Shift", "members": [{"sheet": "fighters/aida_grassi.json"}, {"sheet": "fighters/zoie_ross.json"}]},
    {"name": "The Pack", "members": [{"creature": "wolf", "auto": true}, {"creature": "wolf", "auto": true}]},
    {"name": "Regulars", "members": [{"sheet": "fighters/pete_rammer.json"}, {"sheet": "fighters/luz_avalos.json"}]}
  ],
  "rounds": ["Alley Court Crews", "Park Square Crews", "Alley Court Crews"],
  "playoff": 2,
  "playoff_rounds": ["Park Square Crews"]
}
```

A `sheet` is a file path, like a scenario's presets: the examples name readable files, but the shipped sheets and
the ones the editor makes have uuid names (`fighters/9b2c4e1a-....json`), and the editor writes that path when you
add a fighter by name. A round names its scenario by `name` (as above), by file name without `.json` (a uuid for
the shipped ones, which is what the editor writes) or by path. A round written as an object, `{"scenario": "The
Bridge", "high_risk": 1}`, is a [high-risk round](#high-risk-rounds) with that many extra turns per fighter; a plain
string is a normal one.

A mixed tournament, whose every round has a `type`:

```json
{
  "name": "Bit of Everything",
  "format": "mixed",
  "full_recovery": true,
  "round_limit": 20,
  "participants": [
    {"sheet": "fighters/aida_grassi.json"},
    {"sheet": "fighters/zoie_ross.json", "auto": true},
    {"sheet": "fighters/pete_rammer.json", "auto": true},
    {"sheet": "fighters/luz_avalos.json", "auto": true}
  ],
  "rounds": [
    {"scenario": "Alley Court Duel", "type": "duel"},
    {"scenario": "Iron Gym Free-for-All", "type": "free_for_all", "high_risk": 1},
    {"scenario": "Rooftop Run", "type": "agility"},
    {"scenario": "Park Square Crews", "type": "random_teams", "team_size": 2}
  ]
}
```

A free for all and an agility tournament list their rounds as a knockout does, with no `type`: `"rounds": ["Rooftop Run",
"The Gauntlet"]`.

Keys starting with `_` are notes. The fields:

<!-- generated: tournament-fields -->

| Field | What it does |
| --- | --- |
| `name` | The tournament's name (the bracket screen's title; --tournament finds it by name too). |
| `seed` | The draws' seed: the same seed and the same results give the same pairs and slots. Without one, a random seed is picked when the tournament starts and kept in its state. |
| `round_limit` | Scenario rounds per match: a match with no outcome when the next round would begin is decided by the referee (the larger share of max HP left, then a coin). Without one, a match goes on until its outcome. |
| `format` | `knockout` (the default: pairs drawn each round, the loser leaves), `round_robin` (everyone meets everyone once over the matchdays; a win is a point; the table decides, or its top goes to a playoff), or one in which everyone stays in and a points table decides: `free_for_all` (everyone in one fight each round, the last to fall scoring most), `agility` (each alone on a course, the fewest turns scoring most) or `mixed` (each round its own `type`). |
| `full_recovery` | true: every match starts everyone fresh, a death included (but one in a high-risk round). false (the default): half max HP back between rounds, knockdowns healing one a round, and the dead forfeit. |
| `participants` | The fighters, one entrant each (or give `teams`): a knockout has 2, 4, 8, 16 or 32 entrants, a round robin 3 to 16, a free for all or a mixed tournament 2 to 16, an agility one 2 to 32. |
| `participants.sheet` | A fighter sheet, as a path under data/: `fighters/<file>.json` (like a scenario's presets). |
| `participants.creature` | A common creature's id (`wolf`). Two with the same name are numbered: Wolf, Wolf 2. |
| `participants.auto` | true: the AI plays them when the tournament starts (default false). Never locked: A, the sides screen and the bracket screen change it. |
| `teams` | The crews, one entrant each (instead of `participants`): every team the same size, at least 2. A team match is one fight with both teams in the scenario's slots, a free for all one with every team. An agility or a mixed tournament takes participants only. |
| `teams.name` | The team's name (the bracket and the logs): unique, and not a fighter's name. |
| `teams.members` | The team's fighters, each like a participant (`sheet` or `creature`, and `auto`), in the order they take their side's slots. |
| `rounds` | One scenario per round, the first round first, by file name, name or path: a knockout has log2 of its entrants (2: 1 round, 4: 2, 8: 3, ...), a round robin one per matchday (the entrants less one when even, as many as the entrants when odd), a points format from 1 to 20. Each must have its slots on two sides, a team's size on each (a free for all: on as many sides as entrants or more; a course: a `finish` objective). An entry may be `{"scenario": ..., "high_risk": N}`: a high-risk round, where everyone fights to the death and each fighter has N more turns after the outcome (N from 1 to 10; `true` is 1, 0 a normal round); a death there sticks, full recovery or not (never on a course). In a `mixed` tournament every entry is such an object with a `type`: `duel` (pairs drawn), `free_for_all`, `agility` or `random_teams` (teams drawn for that round alone, with `team_size` fighters each). |
| `playoff` | A round robin only: 2, 4 or 8 of the table's top go into a knockout seeded by the table (1 v 4, 2 v 3), whose final's winner wins the tournament. Without one, the table's top wins. |
| `playoff_rounds` | One scenario per playoff round (log2 of the playoff: 2: 1, 4: 2, 8: 3), each a string or `{"scenario": ..., "high_risk": N}` like a round. |

<!-- end generated -->

How many entrants and rounds:

- a **knockout** has 2, 4, 8, 16 or 32 entrants and one round per knockout round (4 entrants: 2 rounds, 8: 3);
- a **round robin** has 3 to 16 entrants and one round per matchday: one less than the entrants when they are even, as
  many as the entrants when odd (5 entrants: 5 matchdays, each with a bye);
- a **free for all** has 2 to 16 participants or teams, an **agility** tournament 2 to 32 participants, a **mixed** one 2
  to 16 participants, and each has from 1 to 20 rounds, as many as you like. A round of random teams needs a `team_size` that
  splits all the participants into at least two teams;
- a **playoff** is at most the number of entrants and has its own `playoff_rounds`: 2: one round, 4: two, 8: three.

Teams all have the same number of members, at least 2; team names are unique and differ from every fighter's name.
Two fighters with the same name (two wolves, the same sheet twice, in one team or in two) are numbered: Wolf, Wolf 2.

### Which scenarios can be a round

In a knockout, a round robin and a mixed tournament's duels a match is one entrant against another, so a round's scenario must:

- have its slots on **exactly two different sides**, with as many slots on each side as a team has members (one for
  participants). A scenario where the players fill slots on one side, like Dogs in the Alley, can't make a match; a
  duel can't hold teams of two: the Crew scenarios (`alley_court_crews`, `park_square_crews`) have two slots a side;
- have every objective (or, without objectives, the default "last side standing" ones) for one of those two sides;
- let **each side win**: an objective of its own, or a `protect` the other side can fail;
- have every preset and wave fighter on one of the two sides, or fixed (a trap). A third side would stand in the way
  of "last side standing" for ever: Death Match's ghoul wave rules it out, its copy without waves is fine.

For a **free for all** or **random teams**, the scenario needs at least as many slot sides as there are entrants (or
teams), with at least a team's size of slots on each. It may have more: the sides in use are drawn at random and the
others stay empty, so the four maps with twelve slots (Park Square, Iron Gym, Rec Court and Rooftop Free-for-All) take
anyone from two to twelve. Its objectives are none, or "last side standing" for every side, and a preset or a wave can only
bring in something fixed, such as a trap.

For an **agility** round it needs a slot and a [`finish` objective](scenarios.md) for the side of its first slot (or for
no side): Rooftop Run, Rooftop Chase and The Gauntlet. The runner takes the first slot and the others stay empty. Guards
on another side are fine; someone who would be a runner too isn't. A course is never high risk.

The checks say which rule a scenario breaks ("needs exactly two slots on two different sides", "needs 2 slots on each
of two sides"); a tournament naming a scenario that breaks one doesn't load.

### In the editor

![The editor's tournament form on the Back Alley Cup](images/editor-tournament.png)

`uv run editor` has a **Tournaments** section (`--tournaments DIR`, default `data/settings/modern-city/tournaments/`): highlight it and press
ctrl+n (New) for a new one, or open one to edit it. Copy and Delete work as for the other records.

The form edits the name, the seed and the round limit, then:

- **format**: knockout, round robin, free for all, agility or mixed. Changing it keeps the entrants and the rounds'
  scenarios, and drops what the new format doesn't take (a playoff, the rounds' types; teams, after asking).
  **Full recovery**: ticked, every match starts everyone fresh;
- **entrants**: participants or teams. Switching with entrants in the list asks first, then drops them;
- **Participants**: `+ participant` adds a fighter (from `data/settings/modern-city/fighters/`) or a creature (a fighter already in is
  dimmed: each enters once; a creature any number of times); `remove`, `↑` and `↓`
  remove or move the selected one; `AI / you` says whether the AI plays them when the tournament starts (the
  column after the number). Hover a row to see its sheet file, or its creature id;
- **Teams**: `+ team` adds a team (its name asked), `rename` renames the selected one; `+ member` adds a fighter or a
  creature to the selected team; `remove`, `↑` and `↓` work on the selected team or member, `AI / you` on a member.
  The line above says how many rounds the entrants need ("4 participants: 2 rounds", "5 participants: 5 matchdays");
- **Rounds** (or **Matchdays**): one row per round. Press a row to pick its scenario: the scenarios that can be a
  round for the team size come first, the others are dimmed with the reason they can't, and can't be picked. Going
  from four participants to eight offers a third round to fill; `x` removes a round. **extra turns** (0 to 10)
  makes the round a [high-risk round](#high-risk-rounds) with that many extra turns per fighter (saved as
  `{"scenario": ..., "high_risk": N}`; 0, the plain scenario again; a round written `true` shows 1). A value that
  isn't a whole number from 0 to 10 is marked and not saved; picking another scenario keeps the number;
- a points format takes any number of rounds: **+ round** adds one (up to 20), `x` removes one. In a mixed tournament each row also has the
  round's **type**, and random teams their **team size**. The scenarios offered are those that fit the type; changing the type
  keeps the scenario, and the checks say when it no longer fits;
- **playoff** (a round robin's): none, 2, 4 or 8, then one row per playoff round, picked the same way, with the same
  field.

![The editor's tournament form on the All-Rounder, a mixed tournament](images/editor-tournament-mixed.png)

The checks run on ctrl+s, and an error (six participants in a knockout, a round missing, teams of different sizes, a
scenario that can't be a round) blocks the save, as for the other records.
