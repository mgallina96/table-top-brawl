## Context

`world-and-chronicle` plays a place as a scenario fight in its own folder of the chronicle (`place<N>_<id>`, a
`Session` with `fight.state` and `fight.commands`), through `ui/fight/campaign.py`'s `fight_app()` / `resumed_app()`
and the `PlaceStep` it reports to. The fight ends at its outcome and the chronicle records a `place_result`: the party
settled (`world.settle()`), a history line, the place done after a win when `once` holds. `rest-and-risk` added
encounters as places in progress (`current` with `kind: encounter`) and words for entries (`world.TOLD`, `told()`,
`narration()`) instead of events. `ai-stances` gave every fighter an attitude (set per fight in `fight.settings`) and
`provoked_by` in each status.

Three decisions taken with the user (2026-11-02): peace mode is the fight screen in a peace state, not a new screen;
only meaningful actions are chronicle entries; NPCs remember lightly (attacked and survived: hostile; fled: gone; dead:
dead).

## Goals / Non-Goals

**Goals:**

- A place that opens in peace, where the party walks, talks, picks things up and tends itself, until someone starts a
  fight on the same map; the fight calms down back to peace; the party leaves by an exit.
- The chronicle tells the visit in a few meaningful entries; free walking leaves no chronicle entry but survives a
  resume.
- The place remembers its dead, its gone and its hostile, and what lies on its floor.

**Non-Goals:**

- Dialogue trees, shops, persistent named NPCs across places: `npcs-and-shops`. A `greeting` here is one line and a
  few choices with three fixed outcomes.
- NPCs moving or acting in peace (idle wandering, a barman walking to the till).
- Money, containers, frisking: `money-and-loot`.
- Peace in campaigns, tournaments or encounters: only a world's place can be peaceful.
- Remembering NPC positions or HP between visits.

## Decisions

**`peace` is a field of the place, not of the scenario.** The same scenario stays a straight fight when a campaign, an
encounter table or `--scenario` plays it; the world decides that this bar is somewhere you walk into. What only makes
sense in peace still lives in the scenario, where the presets are: a preset's `greeting` and the scenario's
`triggers`. Outside peace they are ignored (and the scenario lint says nothing about them being unused).
*Alternative:* a scenario flag. Rejected: a bar brawl scenario would have to be copied to be played both ways.

**The peace state is a state of the fight, saved with it.** The place's fight state records `peace` (in the state's
`scenario` record, which already survives save, resume and replay), and the fight screen reads it: no turn order, no
"next turn", the turn panel in peace. Starting the fight clears it and rolls initiative; the calm sets it again. A
resume of the place's folder reopens it in whichever state it was.

**Walking in peace is a free placement.** A peace move is the `Session`'s existing `place` op: no turn, no cost, no
roll, any party fighter, as often as the player likes. The destination must be reachable (the grid's path, any
distance) and free. The fight folder's log keeps it, so a resume puts everyone back and a replay of the folder still
holds; the chronicle gets nothing. *Alternative:* chronicle entries per step. Rejected by the user: the log and the
narrator would fill with "Aida walks".

**What is offered in peace.** Per party fighter: move; talk (a preset with a `greeting` at striking or clinch
distance, not dead, not down); pick up (the existing pick-up on their cell or next to it, through the rules, outside a
turn); tend (the limited recovery actions the world map's `use` offers, played through the rules on the place's
state: same `world.limited()` rule, charges spent, no turn). Actions are played through `R.resolve()` with the place's
dice, but no `end_turn` and no upkeep: in peace there is no turn to end.

**Picking a fight is deliberate.** `F` on a party fighter opens their full action list (what a turn would offer).
Playing an opponent action from it starts the fight: initiative is rolled for everyone present (the fight screen's
own roll), the attack resolves first as the opening blow (outside the initiative order: the round then starts from
the top), `provoked_by` records it as always, and defensive fighters answer. *Alternative:* the attack just rolls
initiative and waits for the attacker's turn. Rejected: a punch thrown at the bar should land before anyone reacts.

**A greeting.** A preset's `greeting` is `{text, choices?}`; a choice is `{text, then}` with `then` one of `end`
(close the talk, the default when there are no choices), `leave` (the party leaves the place) or `fight` (the
greeted preset starts a fight: initiative rolled, the preset counts as aggressive for this fight, no opening blow).
Talking is a chronicle entry (`talk`, with the preset id and the choice index), so the narrator can say who talked to
whom.

**Triggers.** A scenario's `triggers` is a list of zones `[x1, y1, x2, y2(, z)]`, optionally `{zone, text}`: a party
fighter's peace move that ends inside one starts the fight (no opening blow) and the narrator says its `text` if any.

**When the fight calms down.** A peaceful place's fight ignores the scenario's objectives (they are written for a
straight fight) and has two endings, checked after every turn: **lost** when no party fighter is up (down, out cold,
fled or dead); **calm** when no fighter of another side who is up and present has an attitude that fights (aggressive
or defensive). The passive barman hiding behind the counter doesn't keep a brawl going; the bouncer does until he is
down. The `ai-attitudes` rules decide who answered; this rule only reads them.

**The chronicle's new entries.** All carry the place id and are written by the fight screen through the place's
`PlaceStep` (one writer at a time, as `place_result` is today):

| op | written when | carries |
|---|---|---|
| `enter` (existing) | the party walks in | as today, `fighters` the whole living party (no slot screen in peace) |
| `talk` | a talk ends | `fighter`, `preset`, `choice` |
| `take` | a pick-up in peace | `fighter`, `object` (its name) |
| `brawl` | a fight starts | `by` (the fighter or preset who started it), `how` (`attack`, `greeting`, `trigger`) |
| `calm` | the fight calms down | `facts` (the place's facts after it), the history line |
| `leave_place` | the party leaves | `statuses` (the party's, settled), `facts` |
| `place_result` (existing) | the fight is lost | as today, plus `facts` |

`apply()` of `calm` and `leave_place` copies the facts in; `leave_place` settles the party and clears `current` like a
won `place_result`, but never marks the place done. A peaceful place's `once` is ignored (the lint warns).

**The place's facts.** The chronicle state gets `places`: `{place id: {dead: [preset ids], gone: [preset ids], hostile:
[preset ids], ground: [objects with cells] | null}}`, written at every `calm`, `leave_place` and lost `place_result`
from the fight's state: a preset dead is dead; a preset who fled is gone; a preset alive whose `provoked_by` holds a
party fighter is hostile (once hostile, always hostile); `ground` is the place's ground pool as it is. On the next
visit the place's fight is set up from the scenario, then: dead and gone presets are not placed; hostile presets get
the attitude `aggressive`; the ground is replaced by the saved `ground` when there is one. A visit with a hostile
preset present starts in a fight at once (initiative rolled on arrival, a `brawl` entry with `how: "grudge"`).
Positions and HP of NPCs are not remembered: they stand on their preset cells, fresh. *Alternative:* keep the whole
fight state between visits. Rejected: an edited scenario (a new preset, a moved table) would never show up, and the
DM-run world must stay editable.

**Leaving.** `L` is legal in peace when a party fighter stands on an exit cell of the place's map; the whole party
leaves (downed fighters carried). The party stands where it entered from, as after any place.

**Undo.** In peace, the fight screen's undo takes back the last entry of the place's folder (a peace move, a pick-up,
a tend); when that entry wrote a chronicle entry (`take`, `talk`), the chronicle's last entry is taken back too
(nothing else writes to the chronicle during a visit). A `brawl` can't be undone from peace ("the fight has begun"),
but inside the fight the fight screen's undo works as it does today, back to the first turn. On the world screen,
`calm`, `leave_place` and lost `place_result` can't be undone ("the place is recorded: it can't be taken back");
`talk` and `take` are never the chronicle's last entry by the time the world screen is back.

**Narration.** `world.TOLD` gains: arriving ("The party walks into {place}."), talking ("{fighter} talks to
{preset}."), taking ("{fighter} picks up {object}."), a fight breaking out ("A fight breaks out in {place}."), a grudge
("{preset} remembers the party: a fight breaks out at once."), the calm ("Things calm down in {place}.") and leaving
("The party leaves {place}."). A greeting's own text is the NPC's voice, shown in the talk and the log, not narrated.

**Where the code goes.** `src/fights/engine/peace.py`, free of Textual: `offered()` (what a party fighter may do in
peace), `trigger_at()`, `calm()` / `lost()` (the two endings), `facts()` (a fight state to place facts), `setup()`
(applying facts to a fresh place). `world.py` gets the ops, `places` in the state, the load check of facts, the words.
The fight screen gets the peace state (turn panel, `F`, `L`, the talk screen) in `ui/fight/`; `campaign.py` gets a
peaceful place's app beside `PlaceStep`.

## Risks / Trade-offs

- [An edited scenario after facts were saved] → facts name preset ids: a removed preset is ignored, a new one is placed
  fresh; a saved `ground` replaces the scenario's objects for that place for good (the load check drops `ground` when
  the place's scenario changed map). The DM can clear a place's facts later with `dm-tools`.
- [Calm with an avoiding fighter still on the map] → avoiding fighters don't fight, so the place calms while they are
  still running for the exit; they are present and not gone. If they reach the exit in the fight they are gone.
- [A party fighter flees during the fight] → they are out of the place but still in the party; at the calm they are
  back with the party (the visit is one party), placed on the exit cell they fled from.
- [Free placement is a teleport across the room] → it only allows reachable free cells; in peace distance doesn't
  matter because nobody is acting.
- [The opening blow is strong] → it is one action, and the defender's side gets the whole first round; the AI's
  attitude rules already make a defensive bouncer answer.

## Migration Plan

Additive: a place without `peace` plays exactly as today; chronicles without `places` load with none. No data
migration.

## Open Questions

None left from the proposal: the three were decided (the fight screen's peace state; only meaningful entries; light
memory).

## What changed in practice

- **The hooks, matched to the code.** The peace state is `ScenarioState.peace` (the scenario record of
  `fight.state`). The fight screen is `PeaceApp` in `ui/fight/peace.py` (a `StepApp`, beside the world's `PlaceApp`,
  which stays for straight places and encounters); `place_app()` / `resumed_place_app()` pick it for a place in
  progress with `peace`, and `fight_app()` takes the extra scenario state and the remembered ground. `FightApp` got
  four small hooks a peaceful place overrides (`listed_actions()`, `actions_hint()`, `move_reach()`,
  `map_picked()`); everything else of peace lives in `PeaceApp`.
- **No turn order in peace, but an actor.** The panels, the roster and the map are built around "the actor", so in
  peace `order` holds the present fighters (party first) and `turn` points at the highlighted party fighter; no
  initiative is rolled, nothing of it is written to the state, and `turn_no` is kept at least 1 for the panels and
  given back when a fight starts. Picking the highlighted fighter: Enter on them on the map, or `Y`.
- **Keys.** `F`, `L`, `y` and `Y` are `PeaceApp`'s own bindings, shown only in peace (`check_action()`); outside it
  `F` still focuses the fighters and `L` still pans the focused map. Putting them in the fight screen's `KEY_GROUPS`
  would have bound `F` twice on every fight screen (the panel-key checks refuse it). The keys screen and the
  manual's key reference list them as "A peaceful place"; the talk is `TalkScreen`.
- **A peace action is a whole `Session.act()`.** `R.resolve()` always ends with the actor's end of turn (there is no
  switch), so a pick-up or a kit in peace runs it: in practice nothing ticks in peace. No other fighter gets an upkeep.
- **The brawl's `by` is `fighter` / `preset`.** An entry's `by` already says who gave the command (the player or the
  DM), so a `brawl` names who started it in `fighter` (and `who`, their name) or `preset`, with `how`; a trigger's
  `brawl` carries the trigger's `text`. `talk` and `take` carry `who` too, and every visit entry the place's `name`:
  `told()` reads entries only, with no world and no names. They also carry `fight_seq`, the fight log's entry they go
  with, which the fight screen's undo reads.
- **A grudge's `brawl` is written by the app at its start**, not by the loop before it, so a quit before the fight
  is saved leaves only the `enter`, which the loop takes back as for any place.
- **Undo in peace** cuts the fight log back to the last `place` or `act` after the peace state began (a pick-up's
  narrator `say` goes with its `act`), or to a talk's `say`; it never crosses a `brawl`. Talks undo too, though the
  spec names only moves, pick-ups and tends.
- **The fight in a peaceful place** ignores the waves as well as the objectives (they are written for a straight
  fight). A party fighter who fled is back in by the place's exit at the calm, on the free cell nearest it (the cell
  they fled from isn't kept once they are off the map).
- **A place's `places` facts also keep its `map`** (the scenario's map path when they were written), which the load
  check compares with the scenario's map now to drop a stale ground.
- **Talking needs a preset `id`**: the place remembers and the chronicle names presets by id. A greeting on a preset
  without one is still legal, but nobody can talk to them.
- **Tests.** The scenarios whose flow lives in `PeaceApp` (moving, the kit, the punch, the trigger, the calm, thrown
  out, leaving, talking, undo, resume, the grudge, a scenario played on its own) are tested on the screen in
  `tests/test_peace_screens.py`; the lint, the chronicle, the facts and the words in `tests/test_peace.py`; the
  editor in `tests/test_editor_peace.py`. The shared tavern (`tests/tavern.py`) is written into each test's tmp_path
  rather than added to the fixtures, so no existing listing of the fixtures moves. `test_a_fresh_chronicle` now
  expects the state's new `places`.
- **The editor**: the place form's `peace` tick; a preset's greeting and an answers line (`Two beers.; Or what? >
  fight`, like the encounter tables' line of text); the placer's `x` marks a trigger zone and `X` clears them (a
  trigger's text is written in the JSON tab).
- **Content**: Harbor County's **The Lantern** (the Dive Bar map, entered from the harbor city's cell 9,1): a
  passive barman and a regular with greetings, a defensive bouncer, the floor behind the bar a trigger zone.
