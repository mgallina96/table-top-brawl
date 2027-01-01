# Characters

A character is a JSON sheet in `data/settings/modern-city/fighters/`, one file per character: who they are, their stats with a reason for each,
and the moves that are theirs alone. Its file has a uuid name (`9b2c4e1a-....json`); the character's `name` is what the
screens show and what the command lines take (`uv run fight "Pete Rammer" "Aida Grassi"`). A sheet is only a definition. Fights never write it: each fight keeps its own
record of everyone's HP and conditions in its folder, so the same character can be fresh in one fight and down in
another.

## Three ways to make one

- **The `brawl-character` skill** (in `.claude/skills/brawl-character/`) turns a character profile, any text about
  who they are, into a sheet: tier, stats with reasons, style, initiative, a few peculiar actions tied to their story.
  Ask Claude for "a fight sheet for this character" and paste the profile. The skill checks the sheet with its own
  builder script before handing it over. It delivers `<name>.json`: drop it into `data/settings/modern-city/fighters/`, where it loads as it
  is (and by its name on the command line); `uv run fights-uuid-names` then gives it a uuid name like the others.
- **The editor** (`uv run editor`): highlight Fighters and press New (ctrl+n), give a name, a tier and a
  style, and the editor makes the sheet: every stat at the tier's average, initiative, HP and stamina as the builder
  computes them, no own actions yet. Then edit it in the form, with help on every field, checks as you type and their
  strength rating; add their moves under them in the tree. Copy duplicates a fighter ("<name> copy", a file of its own),
  Delete removes the sheet on the next save. [The editor](editor.md) explains it.
- **By hand**, following the fields below (any file name in `data/settings/modern-city/fighters/` loads). `uv run pytest tests/test_data.py` checks every sheet in `data/settings/modern-city/fighters/`.

## What a sheet holds

An excerpt of Pete Rammer's sheet:

```json
{
  "name": "Pete Rammer",
  "tier": "fit",
  "style": "tank",
  "stats": {"STR": 9, "AGI": 3, "END": 5, "TEC": 4, "WIT": 5, "NRV": 7},
  "reasons": {"STR": "203 cm, 110 kg, decades hauling a welding rig and wrestling farm equipment", "...": "..."},
  "initiative": 2,
  "initiative_reason": "slow to speak and slow to act: he watches and waits before committing",
  "tags": ["male"],
  "actions": [
    {"id": "welders_grip", "name": "welder's grip", "category": "grapple", "target": "opponent",
     "range": ["clinch"], "cost": 2, "attack": "STR", "defense": "STR|TEC", "damage": "1d4", "damage_stat": "STR",
     "on_hit": ["off_balance"],
     "description": "clamps a scarred hand around a wrist or forearm and squeezes like he's holding a part steady"}
  ],
  "starting_status": {"hp": 28, "max_hp": 28, "stamina": 15, "max_stamina": 15, "conditions": {}, "holding": null,
                      "low_hp_checked": false}
}
```

### Tiers and stats

The **tier** is the stat budget: the six stats add up to it, because people aren't equal in a fight.

| Tier | Stat sum | Who |
| --- | --- | --- |
| frail | 24 | elderly, ill, very small, never active |
| average | 30 | an ordinary adult with no fighting background |
| fit | 33 | a physical job or a sport, the odd scuffle |
| trained | 36 | boxers, wrestlers, bouncers, soldiers, years of martial arts |
| elite | 40 | a professional fighter at their peak |

Stats are 1 to 10 (5 is average, 8 trained, 10 world class); what each one does is in
[How the rules work](rules.md#stats). Give each a reason from the character's life: job, sport, age, build, injuries,
temperament.

The **style** (brawler, grappler, dodger, trickster, tank) is a note for you and the narrator; the rules don't read it.

### Starting status

HP is 18 + 2 × END and stamina 10 + END; `starting_status` records them, and what the character holds when a fight
starts (`holding`: an object from `data/settings/base/common/objects/`, or one of their own, or `null`). `pack` is what they carry
but don't hold: a list of objects (a bandage, a spare knife), at most 2 × STR + 2 of weight and nothing bulky, which
the sheet's checks say ([Inventory](objects.md#inventory)); without it they carry nothing. `worn` is the equipment
they have on (a helmet, a leather jacket): one piece per slot and two accessories, weighing in the pack's load with
the pack ([Equipment](objects.md#equipment)); without it they wear nothing. Every fight starts each fighter from
here.

### Their own actions

`actions` lists the moves that are this character's alone, on top of the common pool every fighter shares. Keep them
few (the builder suggests five at most) and tied to who they are: a welder's grip, a nurse's pressure-point jab. An
action with the id of a common one replaces it for this character. [Actions](actions.md) explains how to write one.

### Optional fields

- `pronoun`: `he`, `she`, `it` or `they`, what the narrator calls them, in the prose of `N`
  ([Playing](playing.md#the-narrator-in-prose-n)). Without it the narrator uses their name and falls back on "they".
- `finishers`: finisher ideas for the prose narrator when they kill, pooled with the killing action's
  ([Actions](actions.md#who-what-and-when)); a creature template's go to every one spawned from it.
- `side`: the team they start every fight on; `lethality`: how far the AI takes them ([The AI](ai.md#lethality));
  `attitude`: how the AI plays them, aggressive (the default), defensive, passive, avoiding or follow
  ([The AI](ai.md#attitudes)).
- `ai_style`: how the AI plays them when it should differ from `style` (one of the same five;
  [The AI](ai.md#styles)).
- `size`: `small`, `medium` (the default: leave it out), `large` or `huge`. It is the room they take on the map:
  small and medium one cell, large a 2×2 square, huge 3×3 ([The map](map.md#big-fighters)). Nobody can throw, drag,
  push, pin or hold someone bigger than themselves, and actions can ask for a size
  ([Actions](actions.md#size)); size changes no roll. Older sheets that said `small`, `medium` or `large` in `tags`
  are read with that as their size.
- `tags`: free words actions can ask for (`male`, `cop`, `armored`).
- `speed`: cells per free move, when not 2 + AGI / 3.
- `creature_type`: `humanoid` (the default), `beast` or `construct`; beasts don't get the hand, object and speech moves.
- `willing_to_yield`: `false` for someone who never gives up.
- `fixed`: a fixture that never moves (see [Creatures](creatures.md#traps-and-turrets)).
- `blood`: the colour of the blood they leave on the floor, `#rrggbb` (green for a monster, `#1a4fd0` for a robot's
  oil); left out, the tileset's dark red ([The map](map.md#marks-on-the-ground)). Only drawn.
- `gore`: what they are made of, as the browser draws them with gore on: `blood` (left out), `ichor`, `oil`, `bone` or
  `ash` ([The map](map.md#gore)). Only drawn.
- `icon`: the name of an icon of the setting (`icons/<name>.svg`, [Settings](settings.md#icons)): they are drawn as
  it over their whole footprint, in their side's colour, with no label
  ([The map](map.md#marks-on-the-ground)). Any size can have one. Only drawn.
- `portrait`: the name of a portrait of the setting (`portraits/<name>.json`, [Settings](settings.md#portraits)): their
  card in the [3D view](map.md#the-3d-view-and-the-tactical-view) is that picture, in its own colours, rather than
  their icon or the person's shape. The flat map doesn't show it. If it has a face, that is on their card in the
  [fighters' bar](fight-screen.md#the-fighters-bar). [`fights-portrait`](command-line.md#portraits-from-a-picture)
  makes one from a picture and fills the field in. Only drawn.
- `traits`: reactions that fire by themselves when someone dies or goes down near them, giving them a condition
  (a bodyguard who loses heart when the boss is killed): [Creatures](creatures.md#traits) has the fields.
- `notes`: anything for the narrator: what they look like, how they carry themselves, how they act when it turns
  ugly. The prose narrator (`N`) gets it with the tier, the style, `initiative_reason` and the stat `reasons`, so
  write them as you'd brief a writer; numbers in them are fine, the narrator turns them into words.

The full list, with the editor's help for each field, is at the end of this page.

## How strong are they?

The **strength rating** says how hard a character fights, as a level on the same scale as the stats: a character
rated 6.5 fights about as well as someone with every stat at 6.5. It is measured by playing duels, with the AI on both
sides, against reference fighters with every stat at the same value, and finding the level they win half their duels
at.

The editor shows it on the right of a sheet or creature: the level and its range, how they do against each reference,
how they win and lose, and what they use most. Under the level come three more lines:

- **Never usable against the reference opponent**: the character's own actions whose defender requirements a plain
  medium humanoid with no tags can never meet (a tag, a creature type, a size, a size against yours), each with what
  it asks for, and their share of the own actions. The duels never see those moves, so the level leaves them out.
- **Roster** (a sheet): how many of the other sheets of the fighters folder it beats ("beats 7 of 12, 61% of
  duels"), 20 duels against each, both sides with their own actions; the level doesn't change.
- **Pack** (a creature): how many copies of it fight like one level-5 person, in groups of 1 to 6 against one
  reference fighter ("3", or "more than 6").

![The strength panel](images/editor-strength.png)

From the command line:

```bash
uv run fights-rating "Pete Rammer"
uv run fights-rating data/settings/modern-city/fighters/*.json --creature wolf --report    # one line per sheet, with tier and stat sum
uv run fights-rating --level 5 -n 30                             # a reference fighter, 30 duels a rung
uv run fights-rating "Aida Grassi" --roster data/settings/modern-city/fighters           # and how many of the roster she beats
uv run fights-rating --creature wolf --pack                         # and how many wolves make one person
uv run fights-rating "Aida Grassi" --match-tags                     # and the level against opponents with the tags her moves ask for
uv run fights-rating "Aida Grassi" --map Alley --env blinding       # duels on a map, in a scene
```

`-n` sets the duels per rung (more is slower and steadier), `-j` the duels played at once. `--match-tags` walks the
ladder a second time against reference fighters carrying every tag the character's own actions ask a defender for
(never one an action of theirs excludes), and prints that level next to the plain one. `--map` and `--env` play every
duel on that map and with those scene tags (throwing dirt needs `blinding`); without them the arena and no tags, the
numbers as they always were. A party's level and a scenario's difficulty are in [Scenarios](scenarios.md#how-hard-is-it). The rating is a relative
measure between sheets played by the same simple AI, not a prediction of how a person would play them. A character
whose rating is far from their tier ("plays stronger than that by 14") may need their stats or actions looked at.

## Field reference

Generated from the editor's sheet form by `uv run python docs/manual/generate.py`.

<!-- generated: sheet-fields -->

### Identity

| Field | Kind | What it does |
| --- | --- | --- |
| `name` | text | The fighter's name. Names are identities in a fight (distance, pins, holds, compulsions), so two fighters in the same fight can't share one. |
| `pronoun` | one of: he, she, it, they | What the narrator calls them: he, she, it or they. Empty: the narrator uses their name, and 'they' when it must. |
| `tier` | one of: frail, average, fit, trained, elite | The builder's stat budget: frail 24, average 30, fit 33, trained 36, elite 40 (the stats should sum to it). Compare with the strength rating on the right. |
| `style` | one of: brawler, grappler, dodger, trickster, tank | How they fight (brawler, grappler, dodger, trickster, tank): the builder's budget, a note for the narrator, and how the AI plays them unless AI style says otherwise. |
| `creature_type` | one of: humanoid, beast, construct | humanoid (default), beast or construct. Beasts lose the common hand, object and speech moves. |
| `size` | one of: small, medium (the default), large, huge | small, medium (the default: no key), large (2x2 cells on the map) or huge (3x3). Nobody can throw, drag, push, pin or hold someone bigger than themselves; size changes no roll. |
| willing to yield (`willing_to_yield`) | yes / no (default yes) | Unticked: never wants out, whatever the nerve check says (the low-HP check can't make them yield). |
| `fixed` | yes / no (default no) | Ticked: a fixture (a trap, a turret). Only its own actions (no common pool), never moves and is never moved, can't be grappled or compelled, no zone of control, no flanking, no nerve; it doesn't keep a fight going and isn't rated. Needs at least one own action. |
| `tags` | comma-separated words | Free snake_case words actions can ask for (requires.self_tags, target_tags, ..._tags_any): undead, armored, cop, ... Comma separated. |
| `side` | text | The team they start a fight on (any name: bar, cops, ...). Same side = allies for the AI; empty = on their own. The fight screen can change it for one fight. |
| `lethality` | one of: unconscious, down, dead | How far this fighter goes when the AI plays them: unconscious = stops once the enemy can't act, down = stops once they're down (the default), dead = keeps going on the downed. The fight screen can change it for one fight. |
| `attitude` | one of: aggressive, defensive, passive, avoiding, follow | How the AI plays them: aggressive = goes after the enemy (the default), defensive = holds its ground and hits back only at someone in reach or who attacked them, passive = never attacks (covers up, steps away, gives up when cornered and hit), avoiding = never attacks and heads for the exit, follow = never attacks and stays next to the nearest aggressive or defensive ally (avoiding without one). The fight screen can change it for one fight. |
| AI style (`ai_style`) | one of: brawler, grappler, dodger, trickster, tank | How the AI plays them, when it should differ from the style: brawler (more damage, less care), grappler (holds and pins), dodger (defense, careful), trickster (conditions, compulsions), tank (defense, spends stamina freely). Blank = play the style; an unknown style plays neutral. Strength ratings ignore it. |
| `blood` | text | The colour of the blood they leave on the ground, '#rrggbb' (green for a monster, '#1a4fd0' for a robot's oil). Like a tileset's marks blood, the colour a stain shifts toward: blank = the tileset's (#6a0d0d, dark red). Only drawn: it changes no rule. |
| `gore` | one of: blood, ichor, oil, bone, ash | What they are made of, as the browser draws them with gore on (data/settings.json): blood (the default: no key), ichor (green, with green clots), oil (a machine's: its blood colour, bolts for lumps), bone (no liquid: chips and a heap of bones), ash (grey drops and a grey heap). Only drawn: it changes no rule. |
| `icon` | one of the setting's icons (its `icons/` folder) | The icon the browser draws them as on the map: an icon of the setting (icons/<name>.svg), over their whole footprint as block and braille characters in their label's look (side colour, reversed on their turn, flashing when hit), with no label. Blank = their label. Only drawn: it changes no rule. |
| `portrait` | one of the setting's portraits (its `portraits/` folder) | The picture on their card in the 3D view: a portrait of the setting (portraits/<name>.json, made from a render by `fights-portrait`), in its own colours, before their icon. The flat map ignores it. Blank = their icon, or a person's shape in their side's colour. Only drawn: it changes no rule. |
| `resistant` | any of: blunt, slashing, piercing, fire, poison, bleed, acid | Damage types halved, rounded down and at least 1; more than one source doesn't halve twice. |
| `immune` | any of the conditions | Damage types that do nothing and conditions that are never applied; immunity to a damage type also stops the condition that deals it (fire: burning). |
| `traits` | JSON (a list of records, or one record) | Passive reactions to the fight, as a JSON list: each {id, name, description, on (died or down), who (side: ally, foe or any; tags; not_tags; creature_type), within (cells, default 5), gives {cond, turns}, text}. When someone `who` matches dies or goes down within reach, the bearer gets the condition (refreshed, never stacked). |
| `split` | JSON (a list of records, or one record) | What they become when they go down or die, as a JSON record: {into: a list of pieces, each {creature (a creature template's id), count (1 to 9, default 1)}, text (the narrator's words after their name, no digits)}. They leave the fight and the pieces take their place, on their side, inside their footprint (the largest first): the pieces must fit in it. Empty: they just fall. |
| `finishers` | JSON (a list of records, or one record) | Optional finisher ideas for the prose narrator (l) when this kills: [{"text": "tears the throat out with its teeth", "chance": 30}]. The chance is the percent the idea is given (absent: 25); the action's and the killer's ideas are pooled, and there is always a chance none is given and the narrator invents one. The narrator varies an idea, never copies it. No digits. An entry can name one of the setting's common finishers instead of a text, whatever its tags: {"id": "last_breath"}, with a chance of its own or that finisher's. |
| `notes` | text | Free notes for the narrator. |

### Stats

| Field | Kind | What it does |
| --- | --- | --- |
| `stats.STR` | number | Strength: attack and damage of most blows and grapples (damage_stat adds (STR - 4) // 2), holding and escaping holds, heavy objects. |
| `stats.AGI` | number | Agility: the usual defense against strikes and grabs, kicks, getting away; twice in the initiative formula. |
| `stats.END` | number | Endurance: HP (18 + 2 x END) and stamina (10 + END), defense against body shots, staying conscious in a choke, catching breath. |
| `stats.TEC` | number | Technique: trained strikes (jab, cross), throws, chokes and locks, disarming, shooting. |
| `stats.WIT` | number | Wits: in the initiative formula; mind games (compel actions are gated on WIT 7). |
| `stats.NRV` | number | Nerve: defense against taunts and fear, the nerve check below 30% HP (wanting to yield), shaking off compulsions. |

### Reasons

| Field | Kind | What it does |
| --- | --- | --- |
| `reasons.STR` | text | Why their STR is what it is (the builder asks for one per stat). |
| `reasons.AGI` | text | Why their AGI is what it is (the builder asks for one per stat). |
| `reasons.END` | text | Why their END is what it is (the builder asks for one per stat). |
| `reasons.TEC` | text | Why their TEC is what it is (the builder asks for one per stat). |
| `reasons.WIT` | text | Why their WIT is what it is (the builder asks for one per stat). |
| `reasons.NRV` | text | Why their NRV is what it is (the builder asks for one per stat). |

### Initiative

| Field | Kind | What it does |
| --- | --- | --- |
| `initiative` | number | Added to a d10 for the turn order. The builder sets (2 x AGI + WIT) // 3, adjusted by -2..+2 with a reason; empty = the formula. |
| initiative reason (`initiative_reason`) | text | Why the initiative differs from the formula. |

### Movement

| Field | Kind | What it does |
| --- | --- | --- |
| `speed` | number | Cells covered in a free move before the action (a dash covers twice as many). Empty = 2 + AGI // 3 (AGI 3-5: 3, 6-8: 4, 9-11: 5), shown above the form. |

### Equipment

| Field | Kind | What it does |
| --- | --- | --- |
| starting with (`starting_status.holding`) | an object | An object in hand when the fight starts (from <setting>/common/objects/), or nothing. A personal object written by the builder is kept as is. |
| `starting_status.pack` | object names | What they carry but don't hold when the fight starts: common objects by name, comma separated (bandage, pocket knife); a personal object already there is kept by its name. The pack holds 2 x STR + 2 of weight (a light object 1, a heavy one 8, else 1 + its STR requirement, at least 2); nothing bulky. Empty: nothing. |
| `starting_status.worn` | object names | The equipment they wear when the fight starts: common objects tagged equipment by name, comma separated (motorcycle helmet, leather jacket); a personal piece already there is kept by its name. One piece per slot (head, body, hands, feet), two accessories; worn pieces weigh in the pack's load. Empty: nothing. |

<!-- end generated -->
