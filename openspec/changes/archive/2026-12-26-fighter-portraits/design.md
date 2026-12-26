## Context

A 3D card's picture is drawn by `cardCanvas()` (`web/client/src/map3d/cards.ts`): an icon's shapes or the built-in
PERSON, in one ink. Icons reach the client as data in the map node (`layers.ground_layers()` -> `kit.Map` ->
`web/tree.py`). `docs/dev/web.md` already notes that nothing assumes a one-colour picture.

The look was settled by a prototype, kept in `prototype/` (`tune.py.txt`, `tune2.py.txt` and `face.py.txt`, named so the lint skips them; `look.png` and
`look_heads.png` are its output, "soft" being the approved column). It is the reference for the importer's steps and
numbers, not code to move as it is: it holds dead ends (the drawn eyes and mouth of `tune2.stamp()`, octants) that the
user rejected.

## Goals / Non-Goals

**Goals:** the approved look, from one command per fighter; a file small enough to commit and send; one place for the
per-fighter hints, so a portrait can be made again.

**Non-Goals:** the ragdoll, its parts and joints; an importer screen; portraits on the flat map; pictures with a busy
background.

## Decisions

- **A `portrait` field, apart from `icon`.** An icon also replaces the label on the flat map, where a cell is too small
  for a portrait, and tints with the side. In 3D the portrait wins over the icon; the flat map ignores it.
- **The file is indexed pixels, not a PNG.** `portraits/<name>.json`: `width`, `height` (96), `palette` (hex colours,
  at most 16), `rows` (a string a row, a hex digit a pixel, `.` for nothing) and `source` (the hints it was made
  with). It is read with the standard library, diffs, validates and goes in the map node as it is (about 4 kB). A PNG
  would need a decoder in the engine or another route to the client.
- **96 px, every pixel free.** 48 px loses the face; 120 px gains little and doesn't scale evenly. At two canvas pixels
  each, 96 rows fill the 192 px a person's card has today. The two-colours-a-character rule of the octant glyphs looked
  almost the same and is dropped. The canvas grows by a margin of two mosaic pixels a side, for the rim.
- **The importer's steps** (numbers from the prototype):
  1. Cut out by colour: the backdrop is the border's median colour, what is connected to the border within 14 is out,
     and so are large flat holes of exactly that colour (between an arm and the waist).
  2. Strip the lens fringe: the outer pixels' colour is taken from inside the figure. The renders have blue and
     orange-red edges that otherwise become patches.
  3. Skin and cloth apart, in OKLab: skin goes on one ramp whose hue comes from the face, cloth stays near neutral,
     darks lose their tint and are lifted a little so that black clothes show on a dark floor.
  4. Reduce to 96 rows, trying offsets of the pixel grid and keeping the one with the most contrast in the face.
  5. The face: each pixel is face or hair, never a mix; the face is only soft skin tones from the render's own shading
     (gain 0.8, at most 0.11 of lightness under the middle tone). **No eye, brow or mouth is ever drawn**: painted
     features read as a cartoon smile and were rejected.
  6. A palette of 16 by k-means in OKLab, the face weighted 7, from a fixed seed.
- **Hints, stored in the file.** The face's rough box and the outlines of the pale cloth can't be found from colour
  alone (her midriff and white top are nearly the same in the render). They are given as a JSON file, in fractions of
  the figure's box, and kept in `source`; importing the same fighter again without `--hints` uses them. Without any
  hints the skin step is skipped and the face is taken as the top seventh's largest skin area.
- **Dependencies stay out of the game.** Pillow, NumPy and SciPy are the extra `portraits`; `portraiter.py` imports
  them inside `main()` and names the extra when they are missing. The engine only reads the JSON.
- **The T-pose waits.** The importer takes the posed picture alone. `map-3d-ragdoll` adds the parts and joints to the
  same file, optional, using the same palette; nothing here would read them.
- **The renders aren't committed** (1 to 2 MB each); the portrait is.

## Risks / Trade-offs

- [Tuned on one fighter] -> the numbers are constants at the top of the importer; `--preview` shows the result before
  anything is written. Darker skin and coloured clothes are to be looked at with the second fighter.
- [The chest label's plate covers part of the outfit] -> removed from portraits (below): the picture names the fighter.
- [The side's colour no longer fills the card] -> the side overlay shows it, as decided for
  `map-3d-cards`.
- [A light floor or a bright light washes the picture] -> the black rim stays, as on every card.

## What changed in practice

- **Two files for the importer.** `portraiter.py` is the command and `portraitmaker.py` the picture work, which imports
  the extra's packages at its top; `main()` imports it, so they still load only when the importer runs.
- **Lengths follow the figure's height.** The prototype's were pixels of one render. A figure is worked on 938 px tall,
  what the prototype's half size gave, and the cut's lengths scale with it, so a smaller picture goes the same way.
- **The fringe is stripped at the figure's outermost pixels too** (the prototype left those on its box's edge).
- **A portrait has no label.** On the chest the plate hid her waist; a smaller tag at the feet, tried next, hid a foot
  and was too small to read. A portrait is recognisable by itself. The other cards are as they were.
- **The side overlay borders a portrait instead of filling it.** Filled with the side's colour it lost what makes the
  fighter recognisable; the border, the ring and the name tag show the side.
- **A JSON Schema for the file,** `schemas/portrait.json`: every shipped JSON file must have one.
- **Exactly 96 rows:** a grid offset that would spread the figure over 97 is passed over.
- `icons.py`'s search along the chain moved to `settings.find_named()` and `names_in()`, shared with the portraits.
- A darker skin than the tuned one (OKLab lightness under 0.5) isn't found as a face yet: the figure is then drawn with no
  face step. To be looked at with the second fighter, as the risks say.
