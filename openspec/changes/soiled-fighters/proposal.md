## Why

A fighter's label and icon get stained in the browser once their HP drops below half (gore-effects: "Bloodied labels
in the browser"): one stain, in their gore material, its amount from the HP share alone. A fighter burnt by a dragon
looks the same as one cut by a knife, a fighter who started a fight hurt looks cut, and the stain says nothing about
the fight they had. The user wants the look to come from the damage actually taken and its type: blows, cuts and
punctures dirty them in blood (their own material), fire chars them, acid tints them with acid, and healing cleans
some of it off at random, in proportion to what it restores.

## What Changes

- **A fighter's soil**: an optional status key `soil`, `{look: amount}`, the HP of damage taken per look: `blood` (from
  `blunt`, `slashing`, `piercing` and `bleed` parts, drawn in the fighter's gore material as now), `burnt` (`fire`),
  `acid` (`acid`), `poison` (`poison`). Every typed `Damaged` part adds to it, capped at max HP per look; untyped costs
  (`self_damage`, an object's `hurt`) add nothing.
- **Healing cleans**: every HP restored (`restore_hp()`: the `heal` step, a consumable, waking back up) takes one point
  of soil off a look picked at random, weighted by how much each look has; the pick is seeded from the fight (the
  fighter, the state's soil, the amount), never the dice, so no seeded fight draws differently. A rest or a
  tournament's recovery cleans in proportion to the HP it gives back; a full heal leaves them clean.
- **Carried like HP**: `soil` is in the status, so it goes with the fighter through a campaign, a tournament and a
  world, and is saved, replayed and undone with the fight.
- **On the wire**: a `living` entry's 4th element (the HP share) becomes the soil: `{look: share}`, each look's amount
  over max HP rounded to 0.05, only the looks above 0; `lying` entries carry it too.
- **Drawn by look** (replacing the HP-share stain): each look its own blotches over the label's glyphs or the icon's
  shape, seeded by the fighter and the look, more of them the higher its share, layered burnt, poison, acid, blood:
  blood as today in the fighter's material; burnt as charred black-brown patches with dull ember flecks; acid as a
  sickly yellow-green tint with pale pitting (the acid puddles' ink); poison as livid purple-green blotches. A dead
  fighter keeps the soil they died with (no more full stain on death).
- **BREAKING (look)**: a fighter hurt by something untyped, or who starts a fight hurt with no soil, is drawn clean.

## Capabilities

### New Capabilities
- `fighter-soil`: the soil a fighter carries: what adds to it, what cleans it, where it goes.

### Modified Capabilities
- `gore-effects`: "Bloodied labels in the browser" draws the soil by look instead of the HP share.

## Impact

- Engine: `resolve.py` (`hurt()` and the damage-over-time ticks add; `restore_hp()` cleans), `rest.py` and
  `tournament.recover()` (clean in proportion), `state.copy_status()` (the nested key), the steps golden's
  `LATER_KEYS`.
- Web: `present/map/layers.py` (the living and lying entries; `hp_share()` and `HP_STEP` go or change role),
  `web/client/src/bloodied.ts` (the looks), the bundle.
- Docs: `docs/manual/` (the page that describes bloodied labels), `docs/dev/web.md`, `docs/dev/engine.md`.
- Depends on `acid-splash` (the `acid` type) being merged first.
