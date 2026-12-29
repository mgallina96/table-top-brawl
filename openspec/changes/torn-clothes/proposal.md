## Why

Fights leave blood and burns on a fighter, but their clothes come out whole. The user exports each fighter in layers, from fully dressed to underwear, so that hits can tear what they wear. The look and the
amounts were settled on a moving prototype (`prototype/turnover.html`: open it in a browser).

## What Changes

- **Layers in the portrait:** `fights-portrait` takes the same pictures with fewer clothes on (`--layer`), as many as the fighter has, and keeps for each garment what it covers.
- **Hits tear clothes** in the 3D view, on the standing card and on the body, front and back: a blade leaves long slits, a stab a small hole (a strong one comes out of the other side), a fist scuffs and small splits, fire and acid
  ragged holes. Through a hole the next layer shows; the middle of a hit goes through that one too.
- **It is battle damage, not undressing:** a garment loses at most 40% of a side, and the innermost layer never tears.
- **Where a blow was aimed is where it tears** ("where it hits"), the face included; otherwise it is by chance.
- **Shoes slip off:** they don't tear, but a hit can knock one off, and a dead fighter's work loose when the body is swung or dragged by the foot. The shoe flies off and stays on the floor; from then on the foot of what is under it can tear.
- **Healing doesn't mend;** a night's rest does.
- **Two settings:** `tearing` (how much a point of damage tears, 2) and `shoes_slip` (how easily shoes come off, 1), both from 0 (never) to 3.
- It only shows: no rule, no roll and no AI decision reads any of it. A portrait with no layers is as today.

Not in this change: armour or clothes with an effect on the fight, clothes as items, tears on the flat map, the narrator's words for them, picking a loose shoe up.

## Capabilities

### New Capabilities
- `torn-clothes`: what a fighter's hits did to their clothes, how it is kept, how it is drawn, the shoes.

### Modified Capabilities
- `fighter-portraits`: a portrait's layers, its shoes and up to 62 colours; the importer makes them.

## Impact

- Engine: new `engine/rips.py`, one call beside each `SOIL.soil()` in `resolve.py`; `rest.py`, `state.py`, `settings.py`, `portraits.py`; the importer.
- Presenters: `present/map/layers.py` (the entries of `living` and `lying`), `present/kit.py`.
- Client: new `map3d/tears.ts` and `map3d/shoes.ts`; `bodies.ts`, `cards.ts`, `dragpicture.ts`, `hand.ts`, `scene.ts`, the bundle.
- The manual's `command-line.md`, `map.md`, `settings.md`; `docs/dev/web.md`, `docs/dev/engine.md`.
- Built on `real-backs`: merge and archive that one first, its deltas come before these.
