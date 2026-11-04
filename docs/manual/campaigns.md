# Campaigns

A campaign takes one crew through a string of [scenarios](scenarios.md): the alley, then the park, then maybe the bar.
Whatever happens in one fight goes on into the next. The party carries its wounds and what it picked up, whoever dies
stays dead, and where the story goes next depends on whether you won and on what you did (let the alpha wolf go, or
not). A campaign can branch and end in more than one way.

Campaigns are JSON files in `data/settings/modern-city/campaigns/`. One ships: **Night Shift**, a party of two through Dogs in the Alley,
Wolves in the Park and, if the alpha wolf gets away, Up on the Mezzanine.

## Playing one

A campaign plays in the browser too (`uv run fight --web --campaign NAME`, or New campaign in the web start menu):
the same party picker, campaign screen and steps, in one tab.

The start menu's **New** → **New campaign** lists the campaigns of `data/settings/modern-city/campaigns/` (or `--campaigns DIR`), with a
summary of the highlighted one beside the list: its briefing, how big the party is and who it can be picked from, and
how many steps and endings it has. One with a problem is dimmed with its first error and can't start. Enter starts the
highlighted one, as `--campaign` does; Esc goes back to the menu.

On the command line:

```bash
uv run fight --campaign "Night Shift"
uv run fight --campaign "night shift" --auto "Aida Grassi"
```

(the campaign's `name`, any case, or its file: the files have uuid names; `--campaigns DIR` looks in another folder).
`--auto NAME` starts a fighter of the party on the AI.

### Picking the party

First comes the **party screen**: the fighters you can bring on the left (the campaign's roster, or else every sheet of
the fighters folder and every common creature), the party so far on the right. Space adds the highlighted fighter (a
fighter once, a creature as many times as you like: "Wolf", "Wolf 2"), minus takes the last one off, and Enter starts
the campaign once the party has as many fighters as the campaign asks for. Esc quits without starting anything.

### The campaign screen

![Night Shift's campaign screen after its first step](images/campaign-screen.svg)

The campaign screen has three panes:

- **the story** (`s`): the campaign's briefing, then each step played so far, with its scenario, whether you won or
  lost it, and what the story says about it;
- **the party** (`p`): every fighter of the party with the HP they go into the next step with (of their max), their
  wounds, who plays them (**you** or the **AI**), and what they hold and carry; a fighter who died is struck through;
- **next** (`n`): the next step's scenario and briefing, or, once the campaign is over, how it ended.

| Key | What it does |
| --- | --- |
| Enter | Pick who goes, then play the next step |
| `a` | The highlighted fighter to the AI, or back to you (saved at once) |
| ctrl+q | Quit (the campaign is saved: resume it later) |
| `?` | Keys |

Enter opens the **slot screen** for the next step (the same as a scenario's, see
[Playing a fight](playing.md)), restricted to the living party: each of the scenario's slots on the party's side is
filled in party order to begin with, and you can swap anyone in or out (nobody twice). With more fighters than slots,
whoever isn't picked sits the step out and goes on as they are; with fewer, the last slots stay empty. Enter on the slot
screen starts the step; Esc goes back to the campaign screen.

A step is a normal scenario fight on the fight screen, with the step's sides. It ends at its outcome: there is no `K`
to keep going, and once the outcome is in, `u` can't take it back. Enter after the outcome goes back to the campaign
screen. If the fight stops with no outcome because nobody of the party can act any more, the step is lost.

### What carries over

After each step, every fighter of the party who played it and is still alive goes into the next with:

- half their max HP back on top of what they ended with (at least 1, never above the max);
- one knockdown healed (a fighter who still has some keeps their wound);
- full stamina, no conditions;
- what they hold, what they carry in their pack and what they wear, as the step ended: anything picked up or put on
  is kept, a consumable keeps the uses it has left. What lies on the ground stays behind.

A fighter who **dies** is out of the campaign for good: struck through on the campaign screen and never offered for a
slot again. A fighter who **fled** is alive and carries on. When nobody of the party is left alive, the campaign ends
there: "No one is left to go on."

Some steps bring a new fighter into the party when they end (an ally who joins): they come fresh, played by you.

### Resuming

A campaign lives in its own folder of `data/logs/`, `<date>_<time>_campaign/`, with `campaign.json` (the party, their
statuses, the flags, the story so far, the next step) and a fight folder for every step played. The start menu's
**Resume** lists it as a campaign, with its name and its next step's scenario ("next: Wolves in the Park") or how it
ended. On the command line:

```bash
uv run fight --resume data/logs/2026-11-01_201500_campaign
```

goes back to the campaign screen, or straight back into the step you quit in the middle of, as you left it. A campaign
that reached its end shows how it ended, and nothing more can be played.

## Making one

A campaign file names the party, the steps and the endings. A **step** is a scenario fight; when it ends, the step
sets its **flags**, the fighters who **join** come in, and its **next** list says where the campaign goes: another step
or an **ending**.

### Flags and branching

A step's `sets` lists flags with when they are set: on a win (`"win"`), on a loss (`"lose"`), whatever happened
(`"always"`), or on what became of one of the scenario's presets, by its `id`: `{"alive": "alpha"}`, `{"dead":
"alpha"}`, `{"fled": "alpha"}` (a preset who is down or out cold counts as alive). Flags only accumulate: once set, a
flag stays set for the rest of the campaign.

A step's `next` is a list of options, tried in order; the first one that matches is taken. An option matches when its
`result` (`"win"` or `"lose"`; without one, either) is the step's result, every flag of its `flags` is set and none of
its `not_flags` is. Its `go` names the next step or an ending. The party wins a step when the scenario's outcome is a win
for the party's side (or another side lost what it had to protect); anything else is a loss.

Night Shift's park step, from the shipped file: the alpha wolf is the preset `alpha` of Wolves in the Park. If the party
holds out with the alpha still alive, the alpha gets away and the night goes on into the bar; a win with the alpha dead
ends it there; a loss ends it too.

```json
{
  "id": "park",
  "scenario": "Wolves in the Park",
  "briefing": "Across the park to the north gate. Something big is moving by the pond.",
  "sets": [{"flag": "alpha_alive", "when": {"alive": "alpha"}}],
  "win_text": "The wardens' lights come through the trees and the pack melts away.",
  "lose_text": "The pack drives you out of the park.",
  "next": [
    {"result": "win", "flags": ["alpha_alive"], "go": "mezzanine"},
    {"result": "win", "go": "dawn"},
    {"go": "mauled"}
  ]
}
```

Play it with `uv run fight --campaign "Night Shift"`.

### Deadlines

A step may have a `deadline`: whole days. It counts only when the campaign is a [world's story](worlds.md#stories-arcs):
there, a step waiting that long without the party going in is late, and the story takes the first `next` option with
`"result": "late"` whose flags hold, else ends at the built-in ending `too_late` (a loss, "Too late."). Played on its
own, a campaign ignores both: a `late` option is never taken. The shipped Night Shift gives the park two days:

```json
"deadline": 2,
"next": [
  {"result": "win", "flags": ["alpha_alive"], "go": "mezzanine"},
  {"result": "win", "go": "dawn"},
  {"result": "late", "go": "too_late_park"},
  {"go": "mauled"}
]
```

In a world, a step's flags are the arc's own (`night_shift.alpha_alive` in the world), and a `next` option can read a
world flag as `world.heard_about_alley`.

### The fields

<!-- generated: campaign-fields -->

| Field | What it does |
| --- | --- |
| `name` | The campaign's name (the campaign screen's title; --campaign finds it by name too). |
| `briefing` | What the campaign is about, shown on the start menu and above the story. |
| `party` | The party the player brings: `size` and an optional `roster`. |
| `party.size` | How many fighters the player picks at the start, 1 to 6. |
| `party.roster` | The fighters to choose from (each a `sheet` or a `creature`); without one, any sheet of the fighters folder or common creature. It needs at least `size` entries. |
| `start` | The id of the first step. |
| `steps` | The steps, each a scenario fight; the order in the file doesn't matter, `start` and `next` do. |
| `steps.id` | The step's id (snake_case): unique among the steps and the endings. |
| `steps.scenario` | The step's scenario, by file name, name or path (like --scenario). Every slot of it must be on the party's side. |
| `steps.side` | The party's side in the scenario (default: the side of its first slot). |
| `steps.briefing` | What the campaign screen says before the step. |
| `steps.win_text` | What the story says when the party wins the step (default: the outcome's own text). |
| `steps.lose_text` | What the story says when the party loses the step (default: the outcome's own text). |
| `steps.sets` | Flags the step sets at its end: `{"flag": name, "when": ...}`, `when` being "win", "lose", "always", or a preset's fate `{"alive" \| "dead" \| "fled": preset id}` (down and out cold count as alive). Flags only accumulate. |
| `steps.joins` | Fighters who join the party at the step's end: `{"sheet": ...}` or `{"creature": ...}`, with `when` "win" (the default), "lose", "always" or `{"flag": name}`. They join fresh, played by you. |
| `steps.next` | Where the campaign goes after the step, tried in order: `{"result": "win" \| "lose" \| "late", "flags": [...], "not_flags": [...], "go": id}`; the first whose result (absent: win or lose) matches, whose flags are all set and whose not_flags none, goes to its step or ending. Every step needs an option without flags for a win and one for a loss. A `late` option is taken only in a world, when the step missed its `deadline`; played on its own, a campaign never takes one. |
| `steps.deadline` | Whole days (at least 1) the step waits once it is pending in a world's arc: past them it is late (its `late` option, else the built-in ending `too_late`). Played on its own, a campaign ignores it. |
| `endings` | How the campaign can end: `{"id", "result": "win" \| "lose", "text"}`. A party with nobody left alive ends at the built-in `party_lost`. |
| `endings.id` | The ending's id (snake_case): unique among the steps and the endings. |
| `endings.result` | `win` or `lose`: how the campaign screen says it ended. |
| `endings.text` | What the campaign screen says at the end. |

<!-- end generated -->

A step's scenario must have every one of its slots on the party's side (the presets and the waves are the other
sides), and its preset ids are what `sets` can name. The briefings and texts are free text.

### In the editor

![The editor's campaign form on Night Shift](images/editor-campaign.svg)

The editor's **Campaigns** section lists the campaigns of `data/settings/modern-city/campaigns/` (or `--campaigns DIR`); see
[The editor](editor.md#campaigns). The form edits the name, the briefing, the party's size and roster (fighters and
creatures added, removed, moved up and down; no roster means anyone can come) and the start step. The steps are edited
one at a time: pick one in the step list, add, remove or move it. Each has its id, its scenario (picked from the
scenarios folder), its side, its briefing and texts, and three lists of rows: the flags it sets (a flag and a when,
typed as `win`, `lose`, `always` or `alive: alpha`), who joins (picked from the fighters and creatures, with a when:
`win`, `lose`, `always` or `flag: name`) and its ways on (a result, the flags, the flags not set, and where it goes,
picked from the steps and endings; `↑` tries one earlier; a result can be `late`). A step's `deadline` is a whole
number of days, blank for none. The endings are rows of an id, a result and a text. Changing
a step's id changes the start and every way on that went to it.

### The checks

Saving checks the campaign, and so does the start menu before it lets you start one. These stop it:

- an id two steps or endings share, a `start` or a `go` that names no step or ending;
- a step's scenario that can't be found or has errors of its own, has no slot on the party's side, or has a slot on
  another side;
- a `sets` rule naming a preset the scenario doesn't have ("steps: park: unknown preset 'alpha'");
- a step with no way on for a win, or none for a loss, that needs no flag ("steps: alley: nothing to go to after a
  loss"): every step needs an option without `flags` or `not_flags` for each result, so the campaign can always go on;
- a roster smaller than the party, a roster or `joins` fighter or creature that can't be found.

These are only warnings: a step or an ending nothing goes to, a flag that some option tests but no step sets
("flag 'boss_spared' is tested but never set"), a step with a deadline and no `late` option ("steps: park: late goes
to the built-in too_late") and a `late` option on a step with no deadline ("steps: park: a late option without a
deadline is never taken").
