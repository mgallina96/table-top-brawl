## Why

The game should feel dark-fantasy, even in a modern setting, and the web map's blood is mild: a spray on a heavy hit
or a crit, a pool under the dead, drips from the bleeding. The user wants a grittier, gorier look they can switch on
and off from the global `data/settings.json`. Seventeen effects were agreed on, one by one, in a prototype
(`prototype/gore-preview.html`, also published as https://claude.ai/artifact/KpmAhsnXNRmnkLrgfdwb4Y).

Five rules came out of the prototype review:

- **Off is today:** with the flag off, every fight looks exactly as it does now, blood included.
- **The camera stays put:** it is a fixed view from above. Nothing shakes, greys or vignettes the whole picture, and
  nothing changes the view because of one fighter's state.
- **Motion stays small:** what moves is short and stays on a cell or two. What lasts is a mark on the floor.
- **Fits any creature:** no shoe prints, and no anatomy that only a human has.
- **Readable with many fighters:** nothing like a chalk outline that would clutter a crowded map.

## What Changes

- **The flag:** `data/settings.json` takes `"gore": true|false`. A missing key means false. The shipped file turns it
  on. It is a viewer preference, read by the server and sent to the web client with each map. The Textual map, the
  rules and the AI ignore it.
- **New marks, made with the flag on or off:** `marks.stain()` gains new kinds. They are kept in `fight.state` and
  replayed like today's marks, so replays, undo and forks match whatever the flag:
  - `lumps`: a kill at least 25% of max HP past zero;
  - `smear`: a dragged body, or a fighter crawling while down;
  - `track`: the cells walked after stepping in a pool;
  - `splash`: stepping into a pool;
  - `splat`: a fall that hurts;
  - `debris`: a broken object;
  - `charred`: dying while burning;
  - `smudge`: a squeeze on a bleeding, held fighter.

  Existing marks gain fields: a `spray` gets `cut` (`slash` or `stab`) and `over` (the overkill share), and a blood
  mark gets the fighter's `gore` material. The Textual map draws none of the new kinds.
- **Brief effects:** a turn's motion carries gore bursts the client plays with the frames: `crack` on a squeeze,
  `dust` on a knockdown, a landing, or a push or slide into a wall.
- **The web client draws the effects only with the flag on:**
  - overkill lumps (a random mix of clots and splats, about 3 to 8, give or take);
  - a bone-crack flash on squeezes;
  - impact dust;
  - smears;
  - tracked blood (shapeless blots, any creature);
  - spray piling along a wall's edge instead of being cut off;
  - matte debris;
  - stains on a hurt fighter's label below half HP;
  - cast-off swooshes for slashing hits;
  - a small arterial fountain for piercing crits;
  - a fall splat;
  - longer sprays the further past zero a kill goes;
  - drops splashed out of a pool;
  - blood that blackens fast by fire and stays bright on cold ground;
  - a charred patch instead of a pool for someone who died burning;
  - struggle smudges that push the blood under a held fighter outward;
  - a dead fighter's pool that touches water feeding clouds into it for as long as it lies there;
  - each creature's material.
- **What a creature is made of:** sheets and creature templates take `gore`, one of `blood` (the default), `ichor`,
  `oil`, `bone` or `ash`. Marks carry it, and the client draws each material's look. The machines get `oil`, and the
  shipped creatures it fits get theirs.
- **Cold ground:** a tile may set `"cold": true` (snow, ice). The map sends its cold cells like its liquid and flame
  cells.

## Capabilities

### New Capabilities

- `gore-effects`: the `gore` flag and how it reaches the client, the gore bursts of a motion, and how the web client
  draws each effect with the flag on (and nothing new with it off).

### Modified Capabilities

- `map-effects`:
  - the mark record gains the new kinds and fields, and `smudge` stacks instead of replacing;
  - new sources leave the new marks;
  - sheets and creatures gain the `gore` material.
- `settings`: `data/settings.json` gains the `gore` key.

## Impact

- **Engine:**
  - `src/fights/engine/marks.py`: the new kinds, fields and sources, and `bursts()` for a motion's gore bursts;
  - `src/fights/engine/settings.py`: reading `gore`;
  - `src/fights/engine/schema.py`, `vocab.py`: the `gore` material and the tile's `cold`;
  - `src/fights/engine/balance.py`: linting the new fields.
- **Presenters and host:**
  - `src/fights/present/map/layers.py`: the ground tuple's extra fields, the living fighters' HP share, the cold
    cells and the `gore` flag;
  - `src/fights/present/fight/logic.py` and `src/fights/web/replay.py`: the bursts with the motion, as fire areas go
    today;
  - `src/fights/web/tree.py`, `src/fights/present/kit.py`: the new `Map` fields.
- **Client:**
  - `web/client/src/ground.ts`: the new shapes, the materials, heat and cold, the wall edge, the smudges, the overkill
    scaling;
  - new modules for the bursts, the label stains and the water clouds' sources;
  - `protocol.ts`; the committed bundle.
- **Data:**
  - `data/settings.json`;
  - `gore` on the shipped creatures it fits;
  - the fixtures under `tests/fixtures/data/`.
- **Docs:**
  - `docs/manual/settings.md`, `map.md`, `characters.md`, `creatures.md`, `maps.md` (the tile's `cold`), and the
    generated references;
  - `docs/dev/web.md`.
