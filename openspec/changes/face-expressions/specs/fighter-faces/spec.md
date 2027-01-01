## ADDED Requirements

### Requirement: The look of a face

A card with a face SHALL carry `look`, the first of these that holds: `shock` for one who is dead, `down` or `unconscious` and whose turn of going so took 0.4 or more of their max HP (the `share` of
their `fell`, map-3d-ragdoll; from a save without it, a `heavy` force), `limp` for any other of those and for who is asleep; `spent` at a fifth of their max HP or less, at a quarter of their max stamina or less, or `dazed`; `fierce` for the fighter
whose turn it is, unless the place is at peace; else none, the neutral face. It SHALL be read from the fight's state alone, in the replay viewer too. The browser SHALL draw that look of the face; for one the face lacks, `limp` for `shock`, `wince` for `scream`, the closed eyes
(`closed`) for `limp`, and the neutral face for the others. While a played turn is animated a card SHALL keep the look it had until the frame that first flashes it, or the
animation's end when none does. No rule, roll or AI decision SHALL change.

#### Scenario: Knocked out cold

- **WHEN** a fighter of 20 max HP is beaten unconscious by a blow of 10
- **THEN** their card's look is `shock`

#### Scenario: Bled out

- **WHEN** a fighter of 20 max HP dies of 2 bleeding damage
- **THEN** their card's look is `limp`

#### Scenario: Knocked out, then bled to death

- **WHEN** a fighter downed by a blow of half their max HP dies of bleeding some turns later
- **THEN** their look was `shock` while they lived and is `limp` once dead

#### Scenario: Dragged away

- **WHEN** a fighter knocked unconscious by a blow of half their max HP is dragged to another cell
- **THEN** their look is still `shock`

#### Scenario: Spent on their own turn

- **WHEN** it is the turn of a fighter with 4 of 20 HP, and then of one with 15 of 20 and full stamina
- **THEN** the first's look is `spent` and the second's `fierce`, and in a place at peace the second has none

#### Scenario: Not before the blow

- **WHEN** a turn whose blow knocks the target out is animated
- **THEN** in the frames before the target's card first flashes it has the look it had, and from that one `shock`

#### Scenario: A look the face lacks

- **WHEN** a face with no `looks` is drawn with `shock`, with `spent` and with `fierce`
- **THEN** the first has its eyes closed and the other two are the neutral face (client test)

### Requirement: A flinch

A card with a face SHALL carry `flinch` from a played turn in which its fighter lost HP to anything but bleeding and poison, and after which they are not dead, `down` or `unconscious`, until the next turn is played: `scream` when that loss
was 0.25 or more of their max HP or any of it was from burning, else `wince`, with the turn's number. While the turn is animated it SHALL be there from the frame that first flashes their card, or from the animation's end when none does.
An undo SHALL take it away, and the replay viewer SHALL carry it only on a step forward. The browser SHALL show that look for 900 ms when a card's `flinch` is a new one, then the card's `look`; the same one again SHALL NOT start it
anew, and a card that is there from the start of a page SHALL NOT flinch. A `look` of `limp` or `shock` SHALL end it at once.

#### Scenario: A punch

- **WHEN** on turn 3 a fighter of 20 max HP takes 2 damage from a punch and stays up
- **THEN** their card has the flinch `wince:3`, and none once turn 4 is played without hurting them

#### Scenario: A great blow, and fire

- **WHEN** a fighter of 20 max HP loses 6 HP to a hit, and another 1 HP to burning
- **THEN** both flinch with `scream`

#### Scenario: Bleeding only

- **WHEN** a fighter loses 1 HP to bleeding and nothing else
- **THEN** their card has no `flinch`

#### Scenario: Undone

- **WHEN** the turn of the punch is undone
- **THEN** no card has a `flinch`

#### Scenario: For a moment

- **WHEN** the browser gets a card with the flinch `wince:3` and the look `fierce`, and it again 500 ms later
- **THEN** the face is the wincing one for 900 ms from the first, then the fierce one (client test)

### Requirement: Looks from more pictures

`fights-portrait NAME --face PICTURE --look LOOK PICTURE` SHALL add the face's `looks`, `--look` once for each, LOOK one of the six (fighter-portraits), each from a picture like the face's in which only the face moves: the same size, head and light. The `close_up`'s points SHALL
serve for them all. The looks SHALL share the face's palette, of at most 32 colours then, and a pixel where nothing moved SHALL be the neutral's. The importer SHALL find the lips and the inside of an open mouth (`m`), its teeth in light tones and the
rest dark, with a lip under it; a chin that drops over the neck or the collar SHALL be skin; the lids of `limp` and `wince` SHALL be the picture's own, with their lash line, and the `closed` of each look SHALL be the lids of `limp`, when it is given. `close_up` MAY hold `tones`,
`skin` and `hair` as `#rrggbb`: the face's skin and its hair SHALL be brought to them, each keeping its light and shade. A `--look` without `--face`, one given twice, a name that isn't a look, or a picture of another size SHALL end with a message saying so and write nothing. `--face` without `--look`
SHALL make a face with no looks. `--preview` SHALL show each look and its parts.

#### Scenario: Two looks

- **WHEN** a fixture fighter is given `--face` and `--look limp` and `--look scream` with drawn faces that differ in the eyes and the mouth
- **THEN** the face has both looks, no more than 32 colours, and the patch of each holds no changed pixel outside the eyes, the brows and the mouth and jaw

#### Scenario: An open mouth

- **WHEN** the drawn `scream` has a dark mouth with a row of teeth between red lips
- **THEN** its `parts` has `m` where the opening is, the teeth lighter than the rest of it, and `l` under it

#### Scenario: A dropped jaw

- **WHEN** in the drawn `scream` the chin comes down two pixels over a red collar
- **THEN** those pixels are `s` in its `parts`

#### Scenario: Real lids

- **WHEN** `--look limp` is given with closed eyes drawn
- **THEN** the face's other looks have those lids in `closed`, with a dark line

#### Scenario: A tone to match

- **WHEN** `tones` has a skin and a hair darker than the picture's
- **THEN** the face's skin and hair have those tones as their middle ones, to within a small difference, and the cheek's light side is still lighter than its shaded one

#### Scenario: A look alone

- **WHEN** the command runs with `--look limp` and no `--face`, or with `--look smile`
- **THEN** it fails naming what is wrong, and writes nothing

## MODIFIED Requirements

### Requirement: Wounds drawn on the face

The browser SHALL draw a card's `wounds` on its face, placed by the face's points, over the figure only: `blunt` as bruises on a cheek, the
brow and the jaw, one black eye that swells shut, blood from the nose and a split lip; `slashing` as cuts with blood running down from them; `piercing` as holes with
one run each; `burnt` as raw, blistered and charred skin; `acid` as raw, wet skin that runs down; `poison` as paler, greener skin, dark eye sockets and lips,
and veins under the skin. Each look's wounds SHALL appear in a fixed order as its share grows and grow with it. Where they are SHALL depend
only on the fighter and the face, and be the same in each of its looks: a larger share SHALL keep every wound a smaller one shows. Blood SHALL be of the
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

#### Scenario: Another look

- **WHEN** a face with `slashing` 0.5 is drawn neutral and with `wince`
- **THEN** the cuts are on the same pixels of the cheeks and the brow in both (client test)

### Requirement: Wounds keep to the part they are on

The browser SHALL draw each wound by the part of the face (`parts`) under it. The features SHALL show through every wound: a darker pixel of a part stays darker than
a lighter one beside it under the same ink. Bruises, cuts and holes SHALL be on the face's skin and lips (bruises on a closed lid too), never on hair, glasses or cloth.
Blood that runs SHALL go round the eyes and beside the nose, SHALL stop where hair or glasses cover the skin, and past the jaw SHALL go on down the neck thinner and darker,
with a gap under the jaw; on cloth it SHALL soak in. Blood in the hair SHALL open at the brow, at the parting or the top of the hairline, and spread from there along the
locks as it grows, darkening them. Fire SHALL singe hair apart from the skin: it turns to ash colours and is eaten from its outer edge, the
only wound that takes pixels off the figure. Acid SHALL only dull and thin the hair. Poison SHALL change the skin, the neck, the eyes and the lips, and no hair. With glasses, blows to
the face SHALL crack the lens on the black eye's side. Blood that runs into an open mouth SHALL not be drawn over its inside and SHALL go on from the lower lip; from `blunt` 0.35 the mouth's inside and its teeth SHALL be bloodied. The eye that swells shut SHALL have the lid of the face's `limp` look, when it has one. In the `shock` look the whites SHALL show through the bruises, and when hair hides the other eye the black eye SHALL NOT swell shut. Bruises and burns SHALL be darker on darker skin. Acid SHALL be on the cheek that the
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

#### Scenario: Into the mouth

- **WHEN** a face in the `scream` look has a bloody nose whose run reaches the mouth
- **THEN** no run is drawn on the mouth's inside, and it goes on under it from the lip (client test)

#### Scenario: One eye left

- **WHEN** a face whose hair hides one eye is drawn with `shock` and `blunt` 0.9
- **THEN** the other eye keeps its white, and drawn with `spent` it is shut (client test)

### Requirement: The face of the dead

A dead fighter's face SHALL be drawn in the look they died with (The look of a face), or with the eyes closed (`closed`) when it has no such look, the skin and the lips nearly without colour and darker, the hair and the cloth darker in their own
colours, and the wounds they died with.

#### Scenario: Killed

- **WHEN** a fighter whose face has no looks dies of a cut
- **THEN** their skin is grey, their hair keeps its hue, the eyes are closed and the cut still shows (client test)

#### Scenario: Killed outright

- **WHEN** a fighter whose face has looks is killed by a blow of half their max HP
- **THEN** their face is the `shock` one, grey, its eyes open (client test)

### Requirement: Faces and the gore flag

With the gore flag off (settings) cards SHALL carry no `wounds` and faces SHALL be drawn clean, in their looks; the dead's SHALL still be grey.

#### Scenario: The flag off

- **WHEN** `settings.gore()` is false and a fighter with a face has lost half their HP
- **THEN** their card names the face and has no `wounds`
