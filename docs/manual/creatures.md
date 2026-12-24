# Creatures

Wolves, guard dogs, rats, a bear, ghouls and their alpha, a cyclops, a drake, a dragon, a devil, a succubus, an android, a siege mech, a war colossus, a thug, an ordinary man and woman, a man and a woman of the resistance, a vixen, a hooker, a shinobi and a kunoichi, and traps that strike: creatures are templates in
`data/settings/base/common/creatures/`, and each one you bring into a fight becomes a fighter of its own, numbered from 1 ("Wolf 1",
"Wolf 2"...; a lone one is "Wolf 1" too). `uv run fights-resolve creatures` lists them with their stats and actions.

## Bringing them in

- On the command line: `--creature ID`, once per creature.

  ```bash
  uv run fight "Luz Avalos" --creature wolf --creature wolf --creature wolf_alpha
  ```

- During a fight: `F`, then Enter on a creature's row: a new one joins by an exit.
- In a scenario: a preset `{"creature": "guard_dog", "at": [29, 4]}` ([Scenarios](scenarios.md)).

Each spawned creature gets a sheet of its own in the fight's folder, so it can be resumed, rated and brought back like
anyone else. Creatures of one kind are on the same side (one pack) unless the template or the fight says otherwise.

## A template

From `data/settings/base/common/creatures/creatures.json`, the wolf, shortened:

```json
{
  "id": "wolf",
  "name": "Wolf",
  "creature_type": "beast",
  "description": "a lean grey wolf, all teeth and patience, circling for an opening",
  "stats": {"STR": 5, "AGI": 7, "END": 5, "TEC": 3, "WIT": 4, "NRV": 5},
  "actions": [
    {"id": "bite", "name": "bite", "category": "strike", "target": "opponent", "range": ["striking", "clinch"],
     "cost": 2, "attack": "AGI", "defense": "AGI", "damage": "1d6", "damage_stat": "STR",
     "on_hit": [{"cond": "bleeding", "min_margin": 3}],
     "description": "darts in and snaps at whatever is closest: a hand, a calf, a forearm"}
  ]
}
```

A template needs an `id` (what `--creature` uses), a `name` and the six `stats`; everything else is optional. HP is
18 + 2 × END and stamina 10 + END unless `hp` and `stamina` say otherwise.

The **size** (`size`: `small`, `medium` when left out, `large` or `huge`) is the room it takes on the map: large is a
2×2 square, huge 3×3 ([The map](map.md#big-fighters)), and nobody smaller can throw, drag, push, pin or hold it.
Every spawned instance has its template's size.

A template's `icon` (an icon of the setting, [Settings](settings.md#icons)) goes onto every instance: in the
browser they are drawn as that picture over their footprint, with no label ([The map](map.md#marks-on-the-ground)).
The shipped dragon, drake, cyclops, siege mech and war colossus have one.

A template's `gore` (`blood`, `ichor`, `oil`, `bone` or `ash`; [The map](map.md#gore)) goes onto every instance too:
the shipped machines and traps are `oil`, the ghouls `ichor`.

A template's `attitude` (aggressive, defensive, passive, avoiding or follow; [The AI](ai.md#attitudes)) is how the AI
plays every instance spawned from it; a scenario or the sides screen can change it for one fight. The shipped rats and the swarm bot are small, the cyclops, the
devil and the drake large, the dragon, the siege mech and the war colossus huge; a big one is spawned only where its whole square is free ("no room for a large creature"). Older
templates that said `small`, `medium` or `large` in `tags` are read with that as their size.

The **creature type** decides which common actions it gets: a `beast` has no hand, object or speech moves (no
punches, no picking up, no taunts), so give it actions of its own (bites, lunges, a snarl). A `construct` gets the
common moves open to every type. A creature's own action can't reuse the id of a common action it already has, and
needs a description.

Every `.json` file in `data/settings/base/common/creatures/` (subfolders too) is read, each with a `creatures` list; the shipped ones are
split into `creatures.json` (wolves, dogs, rats; the **plague rat**'s dirty bite poisons), `monsters.json` (the ghoul, whose **acid splash** spits a cone of burning bile that leaves a puddle on the floor ([Spills](maps.md#spills)), as the alpha's and the omega's does, every ghoul being immune to acid, the **ghoul alpha**, the pack leader: tougher and heavier-handed, hard to hurt with blows, with no thought of yielding, a rending sweep that claws everyone crowding it and a grave shriek that sends someone backing away or running, the **ghoul ravager**, an old ghoul fed lean that goes through a crowd: as tough as the alpha and far quicker, hard to hurt with blows and immune to bleeding and to being rattled, with a butcher's frenzy of four claw slashes it can spread over four people in reach, a reaping whirl that opens everyone round it, a pounce that knocks people down, a grave howl that rattles everyone within three cells and, for fun, a disembowel that costs 10 stamina: a hit only knocks down and opens a wound, but a crit deals 5d12 and kills an ordinary person outright more often than not (the AI saves it for one tough fighter in reach, the frenzy being for crowds) (bare hands barely scratch it: bring weapons), the cyclops, the **drake**, a small dragon whose bite draws blood and whose fire breath
sweeps a cone three cells deep, setting everyone it hits alight, then leaves it winded and unable to breathe fire again
until it recovers, the **dragon**, a huge ancient beast (3×3) that won't yield, with a bleeding bite, a claw rake that knocks people off balance, a stomp only the huge can do, a tail sweep that knocks down and scatters everyone around it, a dreadful roar that sends people backing away or running, and a dragonfire cone five cells deep that sets everyone in it alight and leaves it winded, the **devil**, a horned brute with hellfire claws that set people alight, a goring charge up close and an infernal dread that sends people backing away or running, and the **succubus**, quick talons, a beckon that draws someone in from a distance and an enthrall that turns her victim on someone of her choosing until a solid hit snaps them out of it), `machines.json` (the android, the swarm bot and the **siege mech**, a huge construct (3×3) that won't yield, with a piston fist, a crusher claw that grabs and roots, a stomp only the huge can do, a chaingun burst along a line eight cells long, a rocket salvo that bursts anywhere within ten cells, setting people alight, and leaves it winded until it recovers, and a steam vent that scalds and pushes back everyone round its legs, and the **war colossus**, the siege mech's far heavier cousin (3×3), built to take on an army: hard to hurt with blades, blows, bullets or fire, never knocked down, set alight or thrown off balance, with a hammer fist, a quake stomp that throws down and back everyone within two cells, twin autocannons firing six shots it may spread over several people, a chaingun sweeping a cone twelve cells deep, a missile storm of two bursts anywhere within forty-five cells, each aimed where it likes, a furnace vent that burns everyone at its feet, and a fire control that steadies its aim), `people.json` (generic human enemies: the **thug**, a
heavy bruiser with a sucker punch who looms over people to rattle them, and the **vixen**, quick and dirty, raking
nails and sweet talk that throws you off balance, and the **hooker**, who fights with her wits: low blows, calling
people out, a sweet promise that freezes them for a turn and a pickpocket's disarm, and two ninja who fight best with
their tools (the ninja objects in `objects.json`, picked up like any other): the **shinobi** throws shuriken, cuts
with any blade and blinds with a smoke bomb, and bare-handed has a knife-hand chop and a shadow step that slips away
at speed; the **kunoichi** slows and poisons people with a blowgun's needle, stabs with a pair of kunai and chokes someone
out from a clinch with a garrote wire, and bare-handed has a pressure point that winds and a flying scissors
takedown; all five use the common actions a person can, too; and two ordinary people, the **man** and the
**woman**, no fighters, tagged `civilian`, for bystanders and for someone to rescue or protect, with an untrained
wild swing and a wild slap; both are `passive`, so the AI never has them attack: give a preset `"attitude": "follow"`
for a hostage to lead out; and the **resistance man** and **resistance woman**, tagged `resistance`, people who fight
the machines: he has a steel-wrapped fist and rips out a machine's wiring, she stamps knees and shorts a machine out
with a live lead, those two moves only against anything tagged `machine`; each carries a bandage, and a scenario gives
them a weapon with `holding`) and `traps.json`. A setting can add its own: Modern City's
`data/settings/modern-city/common/creatures/soldiers.json` has three soldiers, tagged `soldier`, with 20 HP each and
their weapon in the pack (a scenario hands it to them with `holding`): the **rifleman** fires the rifle with the common
**shoot** and has a bayonet thrust up close, the **sniper** adds an **aimed shot** with the scoped sniper rifle (only at
a distance, not while off balance) that can daze, and the **mortar** lobs a **mortar round** with the mortar tube, a
burst anywhere it can see within forty cells that goes off in a flash of fire (in the browser: flames, a
glow and a scorch) and, on a good hit, sets people alight and knocks them down.
Its `superhumans.json` has two men who look like anybody, fight bare-handed and usually kill an ordinary person with
one blow; on no one's side, they each lean one way. The **drifter** leans hero: enormously strong, halving blows, blades
and bullets, with a full swing, a freight train of a charge, a one-hand slam, a thunderclap that dazes everyone near
him, a ground burst (the floor explodes under his feet, throwing everyone within three cells and leaving him untouched),
and a pulled punch that puts someone to sleep instead of killing them; he stops holding back (`bloodlust`) when
someone on his side falls nearby. The **gentleman** leans villain: quicker and more precise but easier to hurt, with two
fingers through the breastbone, a dash that cuts as he goes by, a round of introductions that touches everyone beside
him, a turn of the jaw in a clinch and a quiet word that can root someone to the spot; he is out to kill (`dead`).

In the editor, highlight Creatures (or one of its files) and press New: give an id (snake_case, what `--creature`
uses, not taken), a name, a creature type and a file of the folder, or a new file name (created on save). The template
starts with every stat at 5 and no actions; edit it in the form and add its moves under it in the tree. Copy makes
`<id>_copy` next to it, Delete removes it from its file on the next save (and names the scenarios that bring it in).
[The editor](editor.md#new-copy-and-delete) has the details.

## Traits

A **trait** is a reaction, not a move: nobody chooses it, it fires by itself. A template's (or a sheet's) `traits` is
a list of them, each:

```json
{"id": "leader_falls", "name": "leader falls", "description": "The pack loses heart when its leader falls nearby.",
 "on": "died", "who": {"side": "ally", "tags": ["pack_leader"]}, "within": 5,
 "gives": {"cond": "demoralized"}, "text": "loses heart"}
```

- `on`: `died` (someone dies) or `down` (someone goes down without dying: down, out cold, or wanting to yield; who
  goes down and dies in one turn counts as `died` only).
- `who`: whom it must happen to, every key given must hold: `side` `ally`, `foe` or `any` (the default, as the bearer
  sees the sides, the fight's own first), `tags` (at least one of them), `not_tags` (none of them), `creature_type`.
  The bearer never counts.
- `within`: the cells from the bearer to where it happened (where they lay, for the dead), 1 to 30, default 5. Walls
  don't stop it: the pack hears it.
- `gives`: the condition the bearer gets (`turns`: how long, else the condition's own); one they already have gets its
  timer back, never twice the bonus. Immunities and worn gear count as for any condition.
- `text`: the narrator's words after the bearer's name ("howls, mad with bloodlust"), no digits; left out, the
  condition's own ("loses heart").

At the end of every turn, played or skipped, every fighter who can act (not down, not out cold) goes through the
turn's deaths and downs, in the order they joined the fight, and each trait fires at most once for each of them. The
log says it ("Ghoul 2 loses heart as Ghoul Alpha 1 falls"). A trait rolls no dice: a fight without traits plays
exactly as before. Hovering a fighter's card lists their traits by name, and the details list the target's with
their descriptions.

The shipped ghouls (`monsters.json`) are a pack: every one is tagged `ghoul`, the alpha and the omega `pack_leader`
too, and every one has two traits: **leader falls** (an allied pack leader dies within five cells: `demoralized`,
−2 to attack for three turns) and **bloodlust** (anyone who isn't a ghoul dies within five cells: `bloodlust`, +3 to
attack and +1 to defense for three turns, a stronger `bolstered`).

## Splitting

A creature can **split**: when it goes down or dies, whichever comes first, it leaves the fight and pieces take its
place. A template's (or a sheet's) `split`:

```json
{"into": [{"creature": "great_blob"}, {"creature": "blob", "count": 5}],
 "text": "bursts with a wet roar, and its pieces crawl apart"}
```

- `into`: the pieces, at least one: each a creature template of the setting (`creature`) and how many (`count`, 1 to
  9, default 1).
- `text`: the narrator's words after its name, no digits; left out, the line counts the pieces ("Great Blob 1 tears
  apart into four Blobs").

The pieces stand **only inside the parent's footprint**: the largest first (ties in the order listed), each on the
first square of the footprint, in reading order, that no earlier piece took. So they must fit: a huge creature (3 x 3)
holds one large piece and five medium or small ones, or nine of one cell; a large one four of one cell; a medium or
small one a single piece. The editor and `fights-balance --lint` refuse pieces that don't fit, a piece naming no
creature template, and a chain that loops back on itself.

Each piece is fresh from its own template (its full HP and stamina, its own initiative roll and place in the order)
and fights on the parent's side, with its lethality, attitude, goal and AI. The parent's grapples end with it. A
split parent is neither fled nor finished: a `defeat` or `last_side` objective waits for the pieces too, `escape`
doesn't count it, and `protect` counts it as down. Undo takes the whole split back. Someone knocked out cold doesn't
split: only going down or dying does.

The shipped blobs (`monsters.json`, side `blobs`, all tagged `blob` and immune to acid) are a chain: the **colossal
blob** (huge) splits into a **great blob** and five **blobs**, a great blob into four blobs, a blob into one
**blobling**, which doesn't split. One colossal blob can end as nine bloblings, so each piece alone is weak: the
threat is the crowd. They engulf (a clinch with acid), dissolve whoever they hold (a hold that burns every turn), lash
out with pseudopods, and the big ones spray acid that pools on the floor and slump down on everyone around them.

A creature can also do one last thing as it dies: an action with `"trigger": "death"`
([Death actions](actions.md#death-actions)). The shipped **blobling** bursts into acid that pools where it fell, and
the **siege mech** explodes, burning those it catches worst.

## Traps and turrets

A creature with `fixed: true` is a fixture: it takes turns and attacks, but never moves and can't be moved, grabbed,
pinned or compelled. It uses only its own actions, has no zone of control, doesn't flank, never loses its nerve, and
isn't rated. It doesn't keep a fight going: once only one person is left, the fight is over, traps or not.

Five come with the project in `traps.json`: the **blade trap** (a pendulum that sweeps the cell beside it), the
**crossbow turret** (a bolt at any distance it can see), the **spring ram** (slams whoever stands in front of it two
cells back, knocking them off balance, or flat on a perfect hit), the **grasping chains** (they snare whoever is
beside them into a clinch, haul them to the ground, pin them, then crush whoever stays pinned a little more each turn; breaking free gets
out) and the **fog machine**
(blasts fog in the face of whoever stands beside it, blinding them for a moment). Death Match puts two blade traps by
its central pit, Club Nocturne Duel two fog machines in its fog banks. A fixed
creature with nobody in reach skips its turn.

The AI treats a fixture as part of the ground, not as an enemy to beat: its fighters walk around traps and keep out
of the cells they hit, and go after each other. They hit a trap only when it is worth it: when it keeps hitting
them or their allies and they can't simply step away, or when it blocks the only way to the enemy.

For hazards that are part of the room rather than fighters (spikes, a pressure plate), use the map's cell effects
instead ([Maps](maps.md#cells-that-do-things)).

## Field reference

Generated from the editor's creature form by `uv run python docs/manual/generate.py`.

<!-- generated: creature-fields -->

### Identity

| Field | Kind | What it does |
| --- | --- | --- |
| `id` | snake_case id | Unique snake_case id: what --creature and the roster's spawn use. |
| `name` | text | The name each spawned instance gets, numbered from 1 (Wolf 1, Wolf 2, ...). |
| `creature_type` | one of: humanoid, beast, construct | humanoid (default), beast or construct. Beasts lose the common hand, object and speech moves. |
| `size` | one of: small, medium (the default), large, huge | small, medium (the default: no key), large (2x2 cells on the map) or huge (3x3). Nobody can throw, drag, push, pin or hold someone bigger than themselves; size changes no roll. |
| `description` | text | What it is, for the narrator. |
| `blood` | text | The colour of the blood they leave on the ground, '#rrggbb' (green for a monster, '#1a4fd0' for a robot's oil). Like a tileset's marks blood, the colour a stain shifts toward: blank = the tileset's (#6a0d0d, dark red). Only drawn: it changes no rule. |
| `gore` | one of: blood, ichor, oil, bone, ash | What they are made of, as the browser draws them with gore on (data/settings.json): blood (the default: no key), ichor (green, with green clots), oil (a machine's: its blood colour, bolts for lumps), bone (no liquid: chips and a heap of bones), ash (grey drops and a grey heap). Only drawn: it changes no rule. |
| `icon` | one of the setting's icons (its `icons/` folder) | The icon the browser draws them as on the map: an icon of the setting (icons/<name>.svg), over their whole footprint as block and braille characters in their label's look (side colour, reversed on their turn, flashing when hit), with no label. Blank = their label. Only drawn: it changes no rule. |
| `resistant` | any of: blunt, slashing, piercing, fire, poison, bleed, acid | Damage types halved, rounded down and at least 1; more than one source doesn't halve twice. |
| `immune` | any of the conditions | Damage types that do nothing and conditions that are never applied; immunity to a damage type also stops the condition that deals it (fire: burning). |
| `traits` | JSON (a list of records, or one record) | Passive reactions to the fight, as a JSON list: each {id, name, description, on (died or down), who (side: ally, foe or any; tags; not_tags; creature_type), within (cells, default 5), gives {cond, turns}, text}. When someone `who` matches dies or goes down within reach, the bearer gets the condition (refreshed, never stacked). |
| `split` | JSON (a list of records, or one record) | What they become when they go down or die, as a JSON record: {into: a list of pieces, each {creature (a creature template's id), count (1 to 9, default 1)}, text (the narrator's words after their name, no digits)}. They leave the fight and the pieces take their place, on their side, inside their footprint (the largest first): the pieces must fit in it. Empty: they just fall. |
| `finishers` | JSON (a list of records, or one record) | Optional finisher ideas for the prose narrator (l) when this kills: [{"text": "tears the throat out with its teeth", "chance": 30}]. The chance is the percent the idea is given (absent: 25); the action's and the killer's ideas are pooled, and there is always a chance none is given and the narrator invents one. The narrator varies an idea, never copies it. No digits. An entry can name one of the setting's common finishers instead of a text, whatever its tags: {"id": "last_breath"}, with a chance of its own or that finisher's. |
| willing to yield (`willing_to_yield`) | yes / no (default yes) | Unticked: never wants out (a pack animal that fights to the end). |
| `fixed` | yes / no (default no) | Ticked: a fixture (a trap, a turret). Only its own actions (no common pool), never moves and is never moved, can't be grappled or compelled, no zone of control, no flanking, no nerve; it doesn't keep a fight going and isn't rated. Needs at least one own action. |
| `tags` | comma-separated words | Free snake_case words actions can ask for (requires.self_tags, target_tags, ..._tags_any); every spawned instance carries them: undead, pack, large, ... Comma separated. |
| `pack` | object names | What every spawned instance carries: common objects by name, comma separated (money, bandage); a personal object already there (money with its own count) is kept by its name. Empty: nothing. |
| `side` | text | The team every spawned instance starts on. Empty = the instances of this creature stick together (one pack) and are against everyone else. |
| `lethality` | one of: unconscious, down, dead | How far this fighter goes when the AI plays them: unconscious = stops once the enemy can't act, down = stops once they're down (the default), dead = keeps going on the downed. The fight screen can change it for one fight. |
| `attitude` | one of: aggressive, defensive, passive, avoiding, follow | How the AI plays them: aggressive = goes after the enemy (the default), defensive = holds its ground and hits back only at someone in reach or who attacked them, passive = never attacks (covers up, steps away, gives up when cornered and hit), avoiding = never attacks and heads for the exit, follow = never attacks and stays next to the nearest aggressive or defensive ally (avoiding without one). The fight screen can change it for one fight. |
| `notes` | text | Free notes. |

### Stats

| Field | Kind | What it does |
| --- | --- | --- |
| `stats.STR` | number | Strength: attack and damage of most blows and grapples (damage_stat adds (STR - 4) // 2), holding and escaping holds, heavy objects. |
| `stats.AGI` | number | Agility: the usual defense against strikes and grabs, kicks, getting away; twice in the initiative formula. |
| `stats.END` | number | Endurance: HP (18 + 2 x END) and stamina (10 + END), defense against body shots, staying conscious in a choke, catching breath. |
| `stats.TEC` | number | Technique: trained strikes (jab, cross), throws, chokes and locks, disarming, shooting. |
| `stats.WIT` | number | Wits: in the initiative formula; mind games (compel actions are gated on WIT 7). |
| `stats.NRV` | number | Nerve: defense against taunts and fear, the nerve check below 30% HP (wanting to yield), shaking off compulsions. |

### Overrides

| Field | Kind | What it does |
| --- | --- | --- |
| `hp` | number | Max HP; empty = 18 + 2 x END, like the character builder. |
| `stamina` | number | Max stamina; empty = 10 + END. |
| `initiative` | number | Turn-order bonus; empty = (2 x AGI + WIT) // 3. |
| `speed` | number | Cells covered in a free move before the action (a dash covers twice as many). Empty = 2 + AGI // 3 (AGI 3-5: 3, 6-8: 4, 9-11: 5), shown above the form. |

<!-- end generated -->
