## Why

The new `man` and `woman` creatures are meant for bystanders and for someone to rescue or protect, but the AI plays
every fighter it controls the same way: it walks up to the nearest enemy and hits them. A frightened bystander, a
hostage who should follow their rescuer out, or a shopkeeper who only fights back can't be played today, so
rescue and protect scenarios need a human to play their civilians by hand.

## What Changes

- A per-fighter **attitude** for the AI, one of `aggressive` (the default: today's play, unchanged), `defensive`,
  `passive`, `avoiding` and `follow`. It is called attitude, not stance, because "stances" already means cover up
  and brace in the rules.
  - `defensive`: holds its ground; attacks only an enemy within reach or one who has attacked it this fight, and
    walks only towards those who attacked it.
  - `passive`: never attacks. Covers up when an enemy is within reach, else steps away; a hit while cornered or
    pinned makes it want to yield, so it backs off and runs at the first chance.
  - `avoiding`: never attacks; keeps away from enemies, heads for the nearest exit and runs for it there.
  - `follow`: never attacks; stays next to its leader (the nearest fighter on its side who isn't passive, avoiding
    or following) and goes out with them; with no leader on the map it plays as avoiding.
- Set where lethality is set: the sheet's or creature template's `attitude`, a scenario preset's and wave fighter's
  `attitude`, the sides screen (`g`) and `uv run fight --attitude NAME=ATTITUDE`; saved in the fight's settings.
- Each fighter's status remembers who attacked them this fight (`provoked_by`), so a defensive fighter knows whom to
  answer.
- The AI goes after a fighter who never attacks (passive, avoiding, follow) only once no enemy who fights back is
  left, and its playouts play every fighter at their own attitude.
- The shipped `man` and `woman` get `attitude: passive`.
- The editor's creature, sheet and scenario forms get the field; the manual's AI, creatures, scenarios and fight-screen
  pages describe it.

## Capabilities

### New Capabilities

- `ai-attitudes`: the attitudes, what each one lets the AI do, where an attitude comes from, the leader of a
  follower, and `provoked_by`.

### Modified Capabilities

- `fight-ai`: harmless foes (passive, avoiding, follow) are focused last; playouts respect each fighter's attitude.
- `fight-screen`: the sides screen and `--attitude` set an attitude per fight, saved in `fight.settings`.
- `scenarios`: presets and wave fighters take an `attitude`.
- `creatures`: templates take an `attitude`; the man and the woman are passive.
- `editor`: the creature, sheet and scenario preset forms edit `attitude`.

## Impact

- `src/fights/engine/ai.py` (move filtering, intents, focus, playouts), `src/fights/engine/resolve.py` (the
  `provoked_by` status key), `src/fights/engine/schema.py` and `vocab.py` (the field and its values),
  `src/fights/engine/balance.py` (lint of the field).
- `src/fights/fight.py` (sides screen column, `--attitude`, settings, scenario setup), `src/fights/ui/editor/`
  (fields and scenario presets).
- `data/common/creatures/people.json` (man and woman passive).
- Docs: `docs/manual/ai.md`, `creatures.md`, `scenarios.md`, `fight-screen.md`, `command-line.md`; `docs/dev/ai.md`.
- The frozen AI snapshots stay as they are: every fixture plays aggressive.
