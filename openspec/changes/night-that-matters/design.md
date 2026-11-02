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
