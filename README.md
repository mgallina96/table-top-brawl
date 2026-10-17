# resolve.py

Python 3.14+, dependencies managed with `uv` (`uv sync`). Works on `<char_name>.json` sheets made by the
`brawl-character` skill.

Keep the `common_actions/` folder next to `resolve.py` (or pass `--common PATH` before the command, a folder or a single
file). Every character can use that pool plus the peculiar actions in their own sheet; if a sheet action has a common
id, the sheet's version wins for that character. Edit the pool to add or change moves for everyone, and copy the folder
into the skill's `references/` so new sheets don't duplicate it.

To design actions, `uv run python editor.py` opens a form over every action (common pool, creatures, fighter sheets)
with help on each field, live validation and balance figures (hit and crit chance, damage per use and per stamina,
conditions, compared with the common actions of the same category); ctrl+s saves and copies common files into the skill.
`uv run python balance.py [--attacker 5|SHEET] [--defender 5|SHEET] [--category strike]` prints the same figures for the
whole common pool. Selecting a fighter or creature in the editor's tree edits its sheet (stats, tier, initiative,
starting object...) and rates how strong it is: duels against reference opponents with every stat at 1-10, giving the
stat level it fights at. `uv run python rating.py fighters/x.json --creature wolf` does the same from the command line.

AI suggestions: in `fight.py` press `i` and the AI picks an action and a target for the fighter whose turn it is (with
its reasons in the details); you still confirm with Act or Dry run. It knows who is on which side (a sheet's `side`, or
`g` / `--side NAME=SIDE` for one fight; creatures of one kind stick together, everyone else fights everyone) and how far
each fighter goes (`lethality`: unconscious, down, the default, or dead; `g` / `--lethality NAME=LEVEL`).
The AI can also play fighters for you: mark them with `--auto NAME`, `A` on their turn or the AI column in `g`, and
their turns play themselves (the AI's reason is logged before each move); `p` pauses and resumes, `.` plays one turn, `--delay SECONDS` sets the pause before an AI turn (0.8 by default) and `+` / `-` change it during the fight.

Resuming a fight: each fight has a folder `logs/<date>_<time>/` (next to its log) with the spawned creatures' sheets and
`fight.settings` (who is in the fight, sides, lethality, scene tags).
`uv run python fight.py --resume logs/<date>_<time>` goes on with it: same fighters and settings, the log continues in
the same file; initiative is rolled again.

Fighters and creatures may carry `tags` (`["cop", "armored"]`, `["undead"]`), and an action can ask for them:
`requires.self_tags` / `target_tags` need all the listed tags on the attacker / defender, `self_tags_any` /
`target_tags_any` need one entry, an entry being a tag or a list of tags that must all be there (
`[["undead", "large"], "boss"]`), and `self_tags_not` / `target_tags_not` rule out anyone carrying one of the listed
tags (`["undead"]`).

`common_actions/`, `common_objects/` and `common_creatures/` are folders, organized however you like: every `.json` file
in them or in their subfolders is loaded (names don't matter; hidden files and folders are skipped), in path order. Each
file is an object with an `actions`, `objects` or `creatures` list respectively, plus optional notes in keys starting
with `_` (like `_doc`). The same action id, object name or creature id in two places is an error that names both files.

```bash
uv run python resolve.py range marta_ferri.json dario.json striking      # set starting distance (default: apart)
uv run python resolve.py options marta_ferri.json dario.json --env wall  # what Marta can do now, and why not the rest
uv run python resolve.py act marta_ferri.json rugby_tackle dario.json     # resolve, save both in the fight's state, print outcome JSON
uv run python resolve.py act dario.json pick_up --object '{"name":"beer bottle","tags":["light","swingable","throwable","breakable"]}'   # a new scene object
uv run python resolve.py act dario.json pick_up --object stone            # grab one from the ground pool (see below)
uv run python resolve.py pool                                             # objects lying on the ground
uv run python resolve.py initiative marta_ferri.json dario.json          # d10 + initiative each, prints turn order
uv run python resolve.py status marta_ferri.json dario.json
uv run python resolve.py reset marta_ferri.json dario.json                # back to starting_status, ground emptied
```

The sheets are only definitions: the CLI never writes them. Every status (hp, conditions, position, ...) and the
ground live in the fight's state, `logs/cli/fight.state` next to `resolve.py`; `--fight DIR` before the command
uses another fight's folder. `fight.py` keeps each fight's state in its own `logs/<date>_<time>/` folder, so a new
fight always starts fresh and `--resume` goes on where it stopped.

Objects are `{"name", "tags", "requires": {"STR": 7, "TEC": 5}, "damage": "1d12", "damage_stat": "STR|TEC"}` (everything
after `tags` optional). `requires` is a hard gate for picking the object up (all stats must be met). `damage` is its
swung dice (thrown: one die step lower); without it, damage comes from the highest requirement (<=1 1d4, <=3 1d6, <=5
1d8, more 1d10), and without requirements from the `light`/`heavy` tags. `damage_stat` adds (stat-4)//2, `"STR|TEC"`
meaning the better one. STR >= 5 or `heavy` objects daze on margin >= 3; `sharp` or `"bleeds": true` makes the target
bleed (a bullet or arrow can bleed without being "sharp"; a sling doesn't). A `ranged` object (give it an explicit
`damage`) is used with the common `shoot` action: TEC vs AGI, cost 1, any distance, ammo unlimited. `range_mod` (
`{"striking": -2, "clinch": -5}`) is the weapon's to-hit modifier per distance: none for a pistol, a heavy clinch
penalty for a bow.

Common objects: `common_objects/` (next to `resolve.py`, or `--common-objects PATH`) holds ready-made object
definitions (stones, bottles, chairs, pipes, knives, katana, greatsword, pistol, bow...).
`uv run python resolve.py objects` lists them and `uv run python resolve.py spawn "baseball bat" -n 2` puts instances on
the ground (the pool below); in `fight.py` press `n`. Edit or add files there to add or tune objects for every scene.

Object pool: anything a character drops (knocked down, falls prone, disarmed, or throws) lands in a shared pool saved in
the fight's state (`fight.state`, see above). Anyone can grab it later with a
pick-up action and `--object NAME` (first match, case-insensitive; equal items like two "stone"s can coexist). Held
objects are never in the pool; broken ones are gone; `reset` empties it. There is no distance tracking.

`act` options: `--env wall,blinding` (scene features this action may need), `--seed N`, `--dry-run` (no save),
`--force` (skip legality checks).
Exit code 1 + `{"error", "reason"}` when the action isn't allowed; files are untouched.

One `act` = the attacker's turn: guard/brace cleared and +1 stamina at the start; timers and bleeding at the end.

Outcome JSON: `source` (common/character), `beat` (one factual sentence for the narrator), `result` (
hit/miss/crit/auto), rolls, `margin`, `damage`,
`target_conditions`, `actor_conditions`, `flags`, `nerve_check`, `actor_state`, `target_state` (with `hp_band` /
`stamina_band`).
Flags to act on: `<name>:down`, `<name>:dead`, `<name>:back_up`, `<name>:wants_to_yield`, `<name>:submission_locked`,
`knockdown`. Ending the fight is up to you.

Down and dead: HP can go negative. At HP <= 0 a character is **down** (condition `down`, counts as prone, can't act,
defense -10 so hits land easily) but can still be targeted. Each knockdown adds a permanent `wounded` stack (-1 attack
and defense per stack, `knockdowns` in the status). Below -(max_hp/2) the character is **dead**: not targetable, can't
act, can't be healed. Actions with `"heal": "1d4"` restore HP; the common `help` (requires `target_has: ["down"]`) uses
it, and a downed character healed above 0 gets back up but keeps the wounds.

Import use: `from resolve import load, save, why_not, resolve` to drive it from your own loop.

Tests: `uv run pytest` (pytest is a dev dependency).
