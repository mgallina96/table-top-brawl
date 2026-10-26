# Tournaments

A tournament is a knockout: a cast of fighters meet two at a time until one is left. Each round is played on a
[scenario](scenarios.md) (its map, objects, traps, objectives and waves), the same one for every match of that round.
Before each round the fighters still in are paired at random, and who takes which of the scenario's two slots is
random too. The losers are out; the winners rest a little and go on to the next round.

Tournaments are JSON files in `data/tournaments/`. The one that ships, the Back Alley Cup, puts four of the roster in
the pit (Death Match without its waves), then the last two on the spiked bridge.

## Playing one

```bash
uv run fight --tournament back_alley_cup
uv run fight --tournament back_alley_cup --seed 3 --auto "Aida Grassi"
```

(the name is the file's name without `.json`, or the tournament's `name`; `--tournaments DIR` looks in another
folder). `--seed N` draws other pairs than the file's seed; `--auto NAME` starts a participant on the AI.

### The bracket screen

![The bracket screen of the Back Alley Cup after its first match](images/bracket.svg)

The bracket shows each round so far as a column of matches: the two fighters, a tick by the winner and how they won
(the scenario's objective, or the referee's call). The next match is highlighted. Beside it, **Still in** lists every
fighter left, with the HP they go into their next match with and who plays them: **you** or the **AI**.

| Key | What it does |
| --- | --- |
| Enter | Play the next match |
| ↑ / ↓ | Pick a fighter in the list |
| `a` | Hand the picked fighter to the AI, or take them back |
| `A` | Everyone to the AI (or, when they all are already, everyone back to you) |
| `p` | Pause auto-play, or resume it |
| `q` | Quit; the tournament is saved, `--resume` goes on with it |
| `?` | The keys |

A tournament starts with **auto-play paused**: nothing plays by itself until you press `p`. Paused or not carries
over from the bracket into each match and back, for the whole tournament (`p` switches it on the bracket and in a
match alike). With auto-play on, when both fighters of the next match are played by the AI, the match starts by itself
after the AI delay (`--delay`); any key but Enter pauses auto-play, and Enter starts the match now. A tournament where
everyone is on the AI plays itself to its winner once you press `p`.

### A match

Each match opens on the fight screen as a scenario fight of that round's scenario, the two fighters in its slots. The
sub-title starts with the round and the match: "Semifinal · Match 1 of 2". Everything works as in any fight, with
three differences:

- the match ends at its outcome: the log says who won and **Enter: back to the bracket**. `K` (keep going) is refused:
  "A tournament match ends at its outcome";
- a match always has a winner. When nobody on either side can act again (both dead, or both down for good), or the
  tournament's round limit comes without an outcome, the **referee** calls it: the fighter with the larger share of
  their HP left wins, and a coin decides a tie;
- the sides are the match's: the sides screen (`g`) refuses to move a fighter to another side ("sides are set by the
  match"). Lethality and who the AI plays stay yours to change.

**Who plays whom is never locked.** In a match, `A` hands the fighter whose turn it is to the AI or takes them back,
and the sides screen does it for anyone; on the bracket screen, `a` and `A` do it between matches. Every change is
kept at once and holds for the next matches, and after a quit. A match between two AI fighters goes back to the
bracket by itself after its outcome, unless you took one of them over during it or auto-play is paused: then it waits
for Enter.

### Between rounds

The losers leave. Each winner gets back half their max HP (counted from 0 if they ended below it, never above the
max), all their stamina, and loses every condition (down, wounded, bleeding, a compulsion, stances), their knockdowns,
any hold and whatever they were holding. Then the next round is drawn among the winners. The character files are
never changed: a tournament keeps its fighters' state in its own folder.

### Saving and resuming

A tournament lives in its own folder, `data/logs/<date>_<time>_tournament/`: its state, and one fight folder per
match (`stage1_match2/`, an ordinary fight folder). It is saved when a match starts, when its outcome comes, between
rounds and whenever you change who plays a fighter.

```bash
uv run fight --resume data/logs/<date>_<time>_tournament
```

goes back to the bracket, or straight into the match that was being played.

## Writing one

The Back Alley Cup, `data/tournaments/back_alley_cup.json`:

```json
{
  "name": "Back Alley Cup",
  "seed": 7,
  "participants": [
    {"sheet": "fighters/aida_grassi.json"},
    {"sheet": "fighters/zoie_ross.json", "auto": true},
    {"sheet": "fighters/pete_rammer.json", "auto": true},
    {"sheet": "fighters/lola_corredor.json", "auto": true}
  ],
  "rounds": ["death_match_copy", "the_bridge"]
}
```

Keys starting with `_` are notes. The fields:

<!-- generated: tournament-fields -->

| Field | What it does |
| --- | --- |
| `name` | The tournament's name (the bracket screen's title; --tournament finds it by name too). |
| `seed` | The draws' seed: the same seed and the same results give the same pairs and slots. Without one, a random seed is picked when the tournament starts and kept in its state. |
| `round_limit` | Scenario rounds per match: a match with no outcome when the next round would begin is decided by the referee (the larger share of max HP left, then a coin). Without one, a match goes on until its outcome. |
| `participants` | The fighters: 2, 4, 8, 16 or 32 entries, each a sheet or a creature. |
| `participants.sheet` | A fighter sheet, as a path: `fighters/aida_grassi.json` (like a scenario's presets). |
| `participants.creature` | A common creature's id (`wolf`). Two with the same name are numbered: Wolf, Wolf 2. |
| `participants.auto` | true: the AI plays them when the tournament starts (default false). Never locked: A, the sides screen and the bracket screen change it. |
| `rounds` | One scenario per knockout round, the first round first (2 participants: 1 round, 4: 2, 8: 3, ...), by file name, name or path. Each must have two slots on two different sides. |

<!-- end generated -->

Two fighters with the same name (two wolves, the same sheet twice) are numbered: Wolf, Wolf 2.

### Which scenarios can be a round

A match is one fighter against one other, so a round's scenario must:

- have exactly **two slots, on two different sides** (a scenario where the players fill slots on one side, like Dogs
  in the Alley, can't make a match);
- have every objective (or, without objectives, the default "last side standing" ones) for one of those two sides;
- let **each side win**: an objective of its own, or a `protect` the other side can fail;
- have every preset and wave fighter on one of the two sides, or fixed (a trap). A third side would stand in the way
  of "last side standing" for ever: Death Match's ghoul wave rules it out, its copy without waves is fine.

The checks say which rule a scenario breaks; a tournament naming a scenario that breaks one doesn't load.

### In the editor

![The editor's tournament form on the Back Alley Cup](images/editor-tournament.svg)

`uv run editor` has a **Tournaments** section (`--tournaments DIR`, default `data/tournaments/`): highlight it and press
ctrl+n (New) for a new one, or open one to edit it. Copy and Delete work as for the other records.

The form edits the name, the seed and the round limit, then:

- **Participants**: `+ participant` adds a fighter (from `data/fighters/`) or a creature; `remove`, `↑` and `↓`
  remove or move the selected one; `AI / you` says whether the AI plays them when the tournament starts. The line
  above says how many rounds the participants need ("4 participants: 2 rounds").
- **Rounds**: one row per round. Press a row to pick its scenario: the scenarios that can be a round come first, the
  others are dimmed with the reason they can't, and can't be picked. Going from four participants to eight offers a
  third round to fill; `x` removes a round.

The checks run on ctrl+s, and an error (six participants, a round missing, a scenario that can't be a round) blocks
the save, as for the other records.
