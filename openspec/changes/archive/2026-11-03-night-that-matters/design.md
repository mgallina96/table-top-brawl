## Context

The clock (`world.py`: `night(clock)`, odd = night) exists since `world-and-chronicle`; night only filters encounter
entries (`rest-and-risk`, `when: day|night`; a sleep's encounter counts as night). Sight is one number per overworld
map (`sight`, default 2) used by `seen_around()` on arrival and along a move's path. Peaceful places
(`peace-mode`) open their scenario in a peace state; presets have attitudes and greetings. Scene tags are a fight's
`env` (the scenario's `tags` plus `--env`); actions read them only through `requires.env_tag`. Shops arrive with
`npcs-and-shops` (an NPC record's `shop`).

## Goals / Non-Goals

**Goals:** night changes what the party sees on the road, who is there in a place and whether a shop trades, and
gives a party that comes at night a small edge; all of it from data, with the narrator telling it.

**Non-Goals:** a combat rule for darkness (to-hit, sight in a fight); NPC schedules beyond day and night; light
sources; stealth checks or detection rolls; night on long-turn maps.

## Decisions

**Which half counts.** A move is made in the half it starts in: the clock before the move decides its sight. An
arrival on a map (entering, leaving) uses the clock as it is (they don't move it). A place's night is the clock when
the party enters; the clock doesn't move inside a place, so a visit is all night or all day.

**`night_sight`**: an optional whole number on an overworld map, at least 1 and at most `sight`; default
`max(1, sight // 2)`. Only half-day maps use it: on a long-turn map a turn is days long and its clock keeps its
parity, so "night" there would freeze the party's sight for a whole week. *Alternative:* a fixed 1 at night.
Rejected: a map author may want a lit city (night sight equal to sight).

**Shop hours**: `hours` on a shop, `day` (default), `night` or `always`. Closed means only that the trade panel
refuses (with the shop's line) and a dialogue's `trade` effect is greyed with the same reason; the shopkeeper is there
and talks, restocking is unchanged. *Alternative:* the shopkeeper absent at night. That is what the preset's `night`
does; the two compose (a shopkeeper `asleep` at night is closed anyway, since sleepers don't trade).

**People at night**: `night` on a preset (and on an NPC record): `present`, `absent`, `asleep`.
- `absent`: not placed when the place opens at night. Not a fate: nothing goes into the place's facts or the NPC's,
  and the next day they're back.
- `asleep`: placed as usual and prone; they don't act in peace (nobody does), can't be traded with, and talking to them
  wakes them (an entry `wake`, "<name> wakes up.", then the greeting as usual). A fight starting in the place (any
  trigger) wakes every sleeper: they lose nothing but start it prone and with `dazed` for one turn. That is the
  stealth edge, made from existing conditions; no new rule.
- Who is asleep is part of the peace state saved with the place's fight, so a resume keeps it; it is not a place fact
  (the next night they sleep again whatever happened).

**Dark fights**: the scene tag `dark` is added to a fight's tags when it starts at night: a straight place entered at
night, a peaceful place's brawl at night (the tag joins the running state's `env` when the fight starts), and an
encounter during sleep. A long turn's encounter is never dark (no night on long-turn maps). Nothing reads `dark` yet
besides `requires.env_tag`; it is listed among the known scene tags so the scenario lint and the editor accept it.
*Alternative:* a to-hit penalty in the dark. Rejected for now: a new combat rule moves the AI snapshots and the
ratings; the tag lets content opt in later.

**Narration**: `move` and `wait` entries that cross from day into night tell "Night falls." after their own line,
and from night into day "Day breaks." (a sleep already tells "till morning"). A closed shop: "<name> has shut up shop
for the night." (on the panel's refusal and in the dialogue's greyed reason); waking: "<name> wakes up." in peace,
"<name> wakes with a start." when a fight wakes them. No digits, never "turn".

**Roaming groups**: `roaming-encounters` is written in parallel. If it is merged before this change is built, a
group's notice range is halved at night (rounded down, at least 1) on half-day maps; otherwise the task is skipped and
recorded.

### Decided without the user

The user asked for: shops closed at night, shorter sight, a stealth edge. Everything else above was decided here as
the closest fit to the existing design: the half that counts is the one a move starts in; `night_sight` defaults to
half; only half-day maps have night sight; "closed" refuses trading only; `absent`/`asleep` presets with waking on
talk or on a fight; sleepers start a fight prone and dazed for a turn as the stealth edge; the `dark` tag with no
combat rule; nightfall and daybreak lines; roaming notice halved if that change lands first.

## Risks / Trade-offs

- [Sleepers prone and dazed make night brawls lopsided] → only presets the author marks `asleep`; defensive NPCs
  still fight back once awake.
- [A `dark` tag nothing reads] → cheap now, and content can gate night-only actions on it; a real darkness rule can
  come later with its snapshot refreeze.
- [Night sight halving on a map with sight 1] → the floor is 1: nothing changes there.

## Migration Plan

All fields are optional with today's behaviour as default (no `night_sight` → half on half-day maps: the only change
players see without new data is shorter sight at night, which is the point). Shops default to `day`, so Vince closes at
night once both changes are in.

## What changed in practice

Decided while implementing (autonomous run: the option closest to the design, recorded here).

- **The hooks, matched to the merged code.** Sight is `world.sight_now(map, clock)` (the map's `night_sight` at night
  on a half-day map, else `sight`), read by `_apply_move()` before it moves the clock, by `_apply_enter()` and
  `_apply_road()` with the clock as the party lands, and by `opening()`. A `leave` still sees nothing new (it never
  did: the cells around the way down were seen on the way in). `load_world()` fills `night_sight` with its default
  (`night_sight_default()`: half, at least 1, never above `sight`, so a map with sight 0 stays 0).
- **Nightfall and daybreak are a fact of the entry**: `Chronicle.plan_half()` writes `half: night | day` on a short-turn
  `move` or `wait` that crosses (an entry doesn't know its map's turn, and `told()` reads entries only); the words
  follow the op's own line and come before a group met. Existing tests that logged a crossing changed for it
  (`test_worlds.test_a_move_is_logged`, `test_roam.test_a_world_without_groups`, `test_rest.test_the_rest_of_the_narration`).
- **Who sleeps is a status key, not the peace state.** `peace.at_night()` marks an asleep preset's entry `asleep` (in
  memory, like `holding`), and `R.preset_status()` starts them prone with the optional status key `asleep` (absent:
  awake, as `provoked_by`). It lives in the fight state, so it is saved and resumed with the place's fight and needs no
  migration. A wake is `peace.woken()` applied through the fight's `trade` op (statuses replaced at once) and a
  chronicle `wake` entry (`how`: `talk` or `fight`, in `PEACE_OPS` and `UNDOABLE`), so peace's undo takes a wake by a
  word back with the existing machinery. A fight wakes sleepers right after its `brawl` entry (and after a grudge's).
- **The words** say a preset as the chronicle says presets: "The barman wakes up." / "The barman wakes with a start."
  (an NPC by its name, "Vince wakes up."). The spec's "Barman wakes up." was updated to that.
- **The sleeper's look**: the label's second character becomes a "z" ("Lz" for Luz Avalos), dimmed as the prone are.
- **`dark` is set when the place or the encounter opens**, not when a peaceful place's brawl starts: the clock never
  moves inside a place, so a visit entered at night is dark throughout and nothing in peace reads the tag. `current`
  carries `night` (set by `apply()` of the `enter`, or by `_begin_encounter()` when the encounter's `when` is night and
  it isn't a long turn's: a sleep's, a long road's never, a group met at night on a half-day map); `open_place()` /
  `open_encounter()` return `dark`, and `fight_app()` adds `vocab.DARK` to the env. `vocab.SCENE_TAGS` lists the known
  scene tags; no lint refuses an unknown `env_tag` (none did), so "known" is the constant and the editor's help.
- **Shop hours**: `npcs.shop_closed(npc, clock)` gives the line ("... for the night." / "... for the day."); the
  dialogue's `Sides.closed` greys a `trade` effect with it, `PeaceApp.open_trade()` refuses with a notification. A
  sleeper is dropped from the trade partners; talking to one wakes them first (with or without a greeting's choice
  taken afterwards).
- **NPC records**: `night` on the record, else the preset's it stands in for (`npcs.entry()` copies it).
- **Roaming groups (the optional task, done)**: `roam.turn(dark=)` halves a token's notice range (`roam.notice()`) for
  a command at night on a half-day map (a sleep counts as night). The player's view of tokens (`visible_tokens()`)
  uses the party's sight now, so at night only within `night_sight`; spec'd as the night spec's "Roaming groups at
  night". Two roaming tests moved with it (`test_asleep_by_day`: one wolf visible, not two; `test_close_in_on_the_camp`:
  the wolf's sight 6, halved to 3 at the camp, keeps the test's close-in).
- **Harbor County's night wolves** (the user's quirk): the county's turn is fourteen half-days, which keeps the
  clock's half, so `when: night` there meant "only if the party comes onto the county at night". Closest to this
  design's "long-turn maps have no night of their own": the data drops `when` (the wolves are out whenever the party
  is on the county), and the world lint warns about any group's `when` on a long-turn map (worlds spec, "A group's time
  on a long-turn map"). Long-turn groups still honour `when` as written (no rule change to roaming-encounters).
- **Content**: Harbor City's `night_sight` is 3 (a lit city; sight 4); the Lantern's regular is `absent` and its barman
  (Vince) `asleep` at night; Vince's shop keeps the default `day`.
- **The editor**: the world form's map row has "night sight"; the NPC section an "at night" select and the shop's
  "hours" select; the scenario editor's preset fields an "at night" select.
- **Screenshots**: none moved (the recipes play by day; the world screen's rerun was identical).
- **Arc steps (after the rebase on `arcs`)**: the night rules (who is absent or asleep) don't apply to an arc's step
  played at a place: the step is its own scenario, so the place's people aren't in that fight.
