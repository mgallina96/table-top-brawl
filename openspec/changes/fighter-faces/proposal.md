## Why

The fighters' bar shows who is hurt as a number of pixels in a bar. The fighters with a portrait have a face worth showing, and a face
that bruises, bleeds and burns as the fight goes on says how it is going at a glance. The portraits can't be enlarged for it: a face in
one is about 10 x 12 pixels. The T-pose renders they were made from have every face, straight on and 180 to 340 pixels wide.

## What Changes

- **A face on the card** of every fighter whose portrait has one, at the left of the label and the bars, 56 x 56 pixels shown one to one.
  The bar stays 5 rows tall; such a card is wider. Cards of fighters with no face don't change. Faces show in fights of any size.
- **A mosaic, as the cards on the map are:** few flat tones, hard steps, a black rim. Unlike the map's portraits it has eyes and a mouth,
  the render's own: at this size they read as a face.
- **The face gathers wounds** where they belong on that face, always in the same places for the same fighter, more and larger as they are
  hurt, fewer as they are healed. **Each part of the face takes them its own way:** blood runs round the eyes and the nose, drips off the jaw and goes
  on, darker, down the neck; hair soaks it up, hides wounds under it, singes and burns away; glasses crack. Blunt hits bruise, blacken an eye and bloody the nose and lip; blades cut; points pierce. Fire chars,
  acid eats, poison pales the skin and darkens its veins. The dead are grey, their eyes closed
  under lids with a shape of their own.
- **Nothing new in the rules or the saves:** the wounds are worked out from the `soil` and the `rips` the status already has.
- **The gore flag governs it:** with it off, faces stay clean (the dead are still grey).
- **`fights-portrait NAME --face PICTURE`** adds the face to a portrait, with five points and the face's outline in the hints (`close_up`), without
  importing the body again.
- The twelve shipped portraits get their faces (content).

Left out: a face with no head (a beheaded fighter's card shows the dead face), faces anywhere but the bar, expressions.

## Capabilities

### New Capabilities

- `fighter-faces`: the face on a card, its wounds, how they follow the damage and its kind, the importer's `--face`.

### Modified Capabilities

- `fighter-portraits`: a portrait file may have a `face`; the map's node never carries it.
- `fight-screen`: the fighters' bar's cards with a face.

## Impact

- Engine: `portraits.py` (the `face` key), a small reader of wounds from the status beside `soil.py` and `rips.py`.
- Presenters: `kit.py` (`FighterCard`, `FighterBar`), `present/fight/roster.py`; the replay viewer through `roster_cards()`.
- Web: `web/tree.py`; the client's `kit/FighterBar.svelte`, `kit.css`, `protocol.ts` and a new `faces.ts`; the bundle.
- Importer: `portraiter.py`, a new module beside `portraitmaker.py`; `schemas/generate.py`.
- Content: the twelve files of `data/settings/modern-city/portraits/`, from `image_sets/` (not in the repo: that step runs on the
  machine that has it).
- No rule, roll, AI decision or saved fight changes.
