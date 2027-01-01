# fighter-faces Specification

## Purpose
The close-up face of a fighter with a portrait on the fighters' bar: how it is made from a picture, and how it gathers wounds by what
caused them, each kept to the part of the face it is on.
## Requirements
### Requirement: A face on the fighters' bar

The fighters' bar SHALL show, at the left of their card, the face of every fighter whose portrait has a `face` (fighter-portraits), in a
fight of any number of fighters, in the replay viewer too. It SHALL be 56 by 56 CSS pixels, one for each of the face's, with hard edges, and with a
black rim one pixel wide round the figure. A card's `face` SHALL name the portrait and the bar's node SHALL carry `faces`, each named face once (as in the file).
A fighter with no portrait, one without a face, or one that can't be loaded SHALL have a card without one. A click on the face and
the tooltip over it SHALL be the card's.

#### Scenario: Two fighters with one portrait

- **WHEN** two fighters in the bar name the same portrait with a face
- **THEN** both cards name it and `faces` holds it once

#### Scenario: A big fight

- **WHEN** 20 fighters are in the fight and two have faces
- **THEN** those two cards show theirs, in every order of the bar

#### Scenario: A portrait with no face

- **WHEN** a fighter's portrait has no `face`, and another's file is invalid
- **THEN** neither card names a face and the bar is drawn

#### Scenario: A click on a face

- **WHEN** the user clicks the face on an opponent's card
- **THEN** that opponent is the target

### Requirement: Wounds by what caused them

A card with a face SHALL carry `wounds`: by look, its HP over the fighter's max HP, rounded to 0.05, those above 0. `burnt`, `acid` and `poison` SHALL be
the soil's (fighter-soil). The soil's `blood` SHALL be divided among `blunt`, `slashing` and `piercing` by the fighter's `rips` of those types: given to
the newest hits first, each up to its HP, until the blood runs out; blood left over SHALL be shared among the three in proportion to what they were given, and
be all `blunt` when there is no such hit. While the soil's blood is at the fighter's max HP every hit SHALL count, each look at most the max HP. This SHALL
read the status only: no rule, roll, AI decision or saved state SHALL change.

#### Scenario: Fists and a knife

- **WHEN** a fighter of 20 max HP with no soil takes 4 blunt damage and then 6 slashing
- **THEN** their wounds are `{"blunt": 0.2, "slashing": 0.3}`

#### Scenario: Healed, the oldest first

- **WHEN** that fighter is then healed 4 HP
- **THEN** their wounds are `{"slashing": 0.3}`

#### Scenario: Bleeding

- **WHEN** a fighter of 20 max HP has `soil` `{"blood": 8}` and one rip, slashing, of 6 HP
- **THEN** their wounds are `{"slashing": 0.4}`

#### Scenario: Blood with no hit known

- **WHEN** a fighter of 20 max HP has `soil` `{"blood": 5}` and no rips
- **THEN** their wounds are `{"blunt": 0.25}`

#### Scenario: A last great blow

- **WHEN** a fighter of 20 max HP with 8 HP of slashing rips takes 30 blunt damage
- **THEN** their wounds are `{"blunt": 1.0, "slashing": 0.4}`

#### Scenario: Between matches

- **WHEN** a tournament's recovery leaves a fighter with rips and no soil
- **THEN** their card has no `wounds`

### Requirement: Wounds drawn on the face

The browser SHALL draw a card's `wounds` on its face, placed by the face's points, over the figure only: `blunt` as bruises on a cheek, the
brow and the jaw, one black eye that swells shut, blood from the nose and a split lip; `slashing` as cuts with blood running down from them; `piercing` as holes with
one run each; `burnt` as raw, blistered and charred skin; `acid` as raw, wet skin that runs down; `poison` as paler, greener skin, dark eye sockets and lips,
and veins under the skin. Each look's wounds SHALL appear in a fixed order as its share grows and grow with it. Where they are SHALL depend
only on the fighter and the face: a larger share SHALL keep every wound a smaller one shows. Blood SHALL be of the
fighter's own material and colour (gore-effects). The drawing SHALL be in flat tones and SHALL NOT move.

#### Scenario: The same wounds, larger

- **WHEN** a face is drawn with `slashing` 0.3 and then with 0.6
- **THEN** every pixel the first changed is changed in the second too, and the second changes more; so at every step of 0.05 for `blunt`, `piercing` and `acid` (client test)

#### Scenario: Told apart

- **WHEN** the same face is drawn with `blunt` 0.5, with `slashing` 0.5 and with `piercing` 0.5
- **THEN** the three pictures differ, and only the first changes the skin round an eye to a bruise's ink (client test)

#### Scenario: Two fighters, one face

- **WHEN** two fighters with the same portrait have the same wounds
- **THEN** their small irregularities differ, and each one's are the same when drawn again (client test)

#### Scenario: Blue blood

- **WHEN** a fighter whose blood is `#1a4fd0` has `slashing` 0.5
- **THEN** the cuts on their face are blue and none is red (client test)

#### Scenario: Off the figure

- **WHEN** a face is drawn with every look at 1
- **THEN** no pixel that is `.` in the face is painted but the rim's (client test)

### Requirement: Wounds keep to the part they are on

The browser SHALL draw each wound by the part of the face (`parts`) under it. The features SHALL show through every wound: a darker pixel of a part stays darker than
a lighter one beside it under the same ink. Bruises, cuts and holes SHALL be on the face's skin and lips (bruises on a closed lid too), never on hair, glasses or cloth.
Blood that runs SHALL go round the eyes and beside the nose, SHALL stop where hair or glasses cover the skin, and past the jaw SHALL go on down the neck thinner and darker,
with a gap under the jaw; on cloth it SHALL soak in. Blood in the hair SHALL open at the brow, at the parting or the top of the hairline, and spread from there along the
locks as it grows, darkening them. Fire SHALL singe hair apart from the skin: it turns to ash colours and is eaten from its outer edge, the
only wound that takes pixels off the figure. Acid SHALL only dull and thin the hair. Poison SHALL change the skin, the neck, the eyes and the lips, and no hair. With glasses, blows to
the face SHALL crack the lens on the black eye's side. Bruises and burns SHALL be darker on darker skin. Acid SHALL be on the cheek that the
hair leaves freer.

#### Scenario: A fringe

- **WHEN** a face whose hair covers the brow is drawn with `slashing`, `piercing` and `blunt` at 0.5
- **THEN** no hair pixel changes (client test)

#### Scenario: Off the jaw

- **WHEN** a run of blood reaches the jaw
- **THEN** there is a pixel without blood under it, and the blood on the neck is darker than that on the face (client test)

#### Scenario: Round the eye

- **WHEN** a cut over an open eye bleeds down
- **THEN** no pixel of the eye has blood on it (client test)

#### Scenario: Poisoned

- **WHEN** a face is drawn with `poison` 1
- **THEN** its skin, neck and lips change and no hair, glasses or cloth pixel does (client test)

#### Scenario: Blood in the hair

- **WHEN** a face is drawn with `slashing` or `blunt` 1
- **THEN** the hair pixels changed are one patch that touches the brow, and larger than at 0.8 (client test)

#### Scenario: Hair on fire

- **WHEN** a face is drawn with `burnt` 0.8
- **THEN** some hair pixels at the figure's edge are gone, no skin pixel is, and the rim follows the new edge (client test)

#### Scenario: Features under the char

- **WHEN** two skin pixels side by side, one clearly darker, are both charred
- **THEN** the darker is still the darker (client test)

### Requirement: The face of the dead

A dead fighter's face SHALL be drawn with the eyes closed (`closed`), the skin and the lips nearly without colour and darker, the hair and the cloth darker in their own
colours, and the wounds they died with.

#### Scenario: Killed

- **WHEN** a fighter with a face dies of a cut
- **THEN** their skin is grey, their hair keeps its hue, the eyes are closed and the cut still shows (client test)

### Requirement: Faces and the gore flag

With the gore flag off (settings) cards SHALL carry no `wounds` and faces SHALL be drawn clean; the dead's SHALL still be grey with closed eyes.

#### Scenario: The flag off

- **WHEN** `settings.gore()` is false and a fighter with a face has lost half their HP
- **THEN** their card names the face and has no `wounds`

### Requirement: A face from a picture

`fights-portrait NAME --face PICTURE` SHALL add a `face` to the fighter's portrait, from a picture of them facing the camera on a plain backdrop, with or
without the full-body `PICTURE`; without it every other part of the portrait SHALL stay as it is, and a fighter with no portrait SHALL be an error. The hints' `close_up` SHALL
give `points` (`left_eye`, `right_eye`, `nose`, `mouth` and `chin`), the face's `outline`, both as fractions of the figure's box in that picture, and maybe `glasses` (true: dark frames); they are kept in `source` and used
again when no `--hints` are given. Hints given without the full-body picture SHALL change only `close_up`. The face SHALL have at most 24 colours, all the picture's own, the backdrop as `.`, and no fringe of the lens; the same picture
and points SHALL give the same face. The importer SHALL work out `parts` from the outline and the picture's colours, and `closed` by
shaping each lid: rounded by light and shade, in the skin's own tones, a crease over it and a lash line that hangs in the middle, with the slant and the width of that eye when open. No tone of the skin SHALL be one of the hair's or of the lips'. The lens's fringe SHALL be undone by what the eyes, the nose and the mouth show. An import of the body without `--face` SHALL keep the face the portrait has. `--preview FILE` SHALL write the face enlarged, its parts in flat colours with the points marked, and its eyes closed, and
change no file. Missing or misplaced points (outside the figure's box, or the chin not under the eyes), or a picture with no figure, SHALL end with a message saying so and write nothing.

#### Scenario: A face added

- **WHEN** a fixture fighter with a portrait is given `--face` with a drawn face and its `close_up`
- **THEN** the file has a `face` of 56 x 56 with at most 24 colours and the five points, and its rows, palette and parts are unchanged

#### Scenario: The parts

- **WHEN** the drawn face has a fringe over the brow, red lips, a neck and a collar
- **THEN** `parts` has each where it was drawn, and the fringe is `h` inside the outline

#### Scenario: The fringe at the eyes

- **WHEN** red and blue are off green by more at the eyes than at the head's edge
- **THEN** they are put back by what they are off at the eyes

#### Scenario: The lips' red

- **WHEN** a face with red lips is drawn
- **THEN** no pixel of its skin has a tone of the lips

#### Scenario: Closed eyes

- **WHEN** the drawn face has dark open eyes
- **THEN** `closed` changes only pixels round the eyes, over each has at least three skin tones and one dark line lower in the middle than at its ends, and no hair pixel

#### Scenario: A slanted eye

- **WHEN** the drawn face's eyes have their outer corners higher than the inner
- **THEN** so have the lash lines of `closed`

#### Scenario: Flat tones

- **WHEN** the drawn face has a smooth gradient over the cheek
- **THEN** the cheek is a few areas of one colour each, and no pixel inside differs from all its neighbours

#### Scenario: The fringe undone

- **WHEN** the picture's red and blue channels are shifted by two pixels against the green
- **THEN** the face has no blue or saturated orange along the hair

#### Scenario: The body imported again

- **WHEN** the body's picture is imported again without `--face`
- **THEN** the face is unchanged

#### Scenario: No points

- **WHEN** `--face` is given and neither the hints nor the portrait's `source` have `close_up`
- **THEN** the command fails naming `close_up`, and writes nothing

#### Scenario: Only a preview of the face

- **WHEN** the command runs with `--face` and `--preview out.png`
- **THEN** the PNG is written and neither the portrait nor the sheet changes

