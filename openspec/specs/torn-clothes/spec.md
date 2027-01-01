# torn-clothes Specification

## Purpose
What hits leave on the clothes of a fighter whose portrait has layers: the rips the rules write, the tears and the shoes the 3D view draws from them, how long they last and the settings. Only for show: no rule reads them.
## Requirements
### Requirement: Hits leave rips

Every `Damaged` part a fighter takes (after immunity and halving) of the types `slashing`, `piercing`, `blunt`, `fire` or `acid` SHALL be written in their status as a rip, in the list `rips`: its type, the HP it took, a seed, the part of the body,
the side (front or back) and the cell they stood on. `bleed`, `poison` and untyped costs SHALL leave none. Damage whose cause isn't a hit SHALL add its HP to the last rip of its type if there is one, and so SHALL any damage once there are 40 rips. The seed SHALL be made of the fighter's id, how many
rips they have and the damage, never of the fight's dice. A status without `rips` SHALL read as whole clothes. Rips SHALL change no rule, no roll and no AI decision.

#### Scenario: A cut and a burn

- **WHEN** a fighter takes a hit of 5 slashing damage, then 3 and 2 HP from burning
- **THEN** they have two rips, one of 5 slashing and one of 5 fire

#### Scenario: What leaves none

- **WHEN** a fighter loses HP to bleeding, to poison and to a `self_damage` step
- **THEN** they have no rip

#### Scenario: Resistant

- **WHEN** a fighter resistant to fire takes a hit rolled as 6 fire damage
- **THEN** their rip has 3 HP

#### Scenario: Same dice

- **WHEN** a seeded fight is played with rips being kept
- **THEN** it draws the dice it drew before this change, and played twice it leaves the same rips

#### Scenario: A long fight

- **WHEN** a fighter takes 60 hits of 1 slashing damage
- **THEN** they have 40 rips, whose HP come to 60

### Requirement: Where a hit tears

A hit aimed with one of `vocab.SPOTS` SHALL be on the part of the body it names, on the back for "the back" and "the back of the head" and else on the front: "the ribs" the torso, "the jaw" the head, "the shin" a lower leg, and so on, the left or the right by the seed where the body has two. Any
other hit SHALL be by its seed on the head (15%), the torso, an arm or a leg, from the shoulder to the hand and from the hip to the foot, 65% of them on the front.

#### Scenario: Aimed

- **WHEN** a fighter is punched with the aim "the jaw", and another cut with the aim "the back"
- **THEN** the first's rip is on the head's front, and the second's on the torso's back

#### Scenario: In their own words

- **WHEN** the aim is "right where it hurts"
- **THEN** the part is by the seed, as with no aim

#### Scenario: All over

- **WHEN** 2000 hits with no aim are taken
- **THEN** 12% to 18% are on the head, and there are some on each hand, each shin and each foot

### Requirement: How long tears last

Rips SHALL be saved in `fight.state`, replayed and undone with the fight, and carried with the status wherever HP is carried, without their cell. Healing SHALL leave them as they are. In a tournament they SHALL add up from match to match to its end, in every format, with full recovery too. A night's rest (`rest.slept()`) SHALL take them all off.

#### Scenario: Healed

- **WHEN** a fighter with two rips is healed in full
- **THEN** they still have both

#### Scenario: A night's sleep

- **WHEN** a world's rest gives them their HP back
- **THEN** their status has no `rips`

#### Scenario: Undo

- **WHEN** a hit that tears is undone
- **THEN** the rips, and the picture of the card, are what they were before it

#### Scenario: Into the next fight

- **WHEN** a campaign carries a fighter with a rip into its next fight
- **THEN** they have the same rip there, with no cell

#### Scenario: Through a tournament

- **WHEN** a fighter of a tournament leaves round 1 with one rip and takes another in round 2
- **THEN** they start round 3 with both, with no cell, and with no soil

#### Scenario: Full recovery

- **WHEN** in a tournament with full recovery a fighter ends a match dead, with two rips
- **THEN** their next match starts them at full HP with no condition and the same two rips

### Requirement: What a rip tears

In the 3D view, a fighter whose portrait has layers (fighter-portraits) SHALL have their clothes torn by their rips, in their order. A rip SHALL tear pixels of the garments at its place, in number its HP times 34 times `tearing` times its type's share (slashing 1, piercing 0.4, blunt 0.3, fire 1.5, acid 1.25), of the
outermost garment still whole there, and with the middle 40% of them the next one. By type:
- **slashing:** one or two long slits;
- **piercing:** a small hole, and from 5 HP a smaller one on the other side;
- **blunt:** small splits;
- **fire and acid:** ragged holes, acid's running down.

No garment SHALL lose more than 40% of what it covers on either side, however many the rips and whatever the settings, and the innermost layer SHALL never tear. More HP in a rip or a higher `tearing` SHALL only add to the pixels it tore. A portrait with no layers SHALL be drawn as before.

#### Scenario: A slit and a hole

- **WHEN** a fighter in one garment takes 6 slashing damage, and another 6 piercing
- **THEN** the first's tear, where it lies wholly on the body, is at least three times longer than wide (one that runs off the body's edge is cut short there), and the second's has fewer pixels, with a smaller hole on the other side

#### Scenario: Never undressed

- **WHEN** a fighter with three layers has 40 rips of 12 HP of all types and `tearing` is 3
- **THEN** each of the two outer garments has lost at most 40% of each side, and the innermost nothing

#### Scenario: It only grows

- **WHEN** a burn's rip goes from 3 HP to 5
- **THEN** every pixel torn before still is, and there are more

#### Scenario: No layers

- **WHEN** a fighter whose portrait has no layers takes 10 slashing damage
- **THEN** their card and their body are drawn as they were before tears came

### Requirement: What shows through

Where a garment is torn the next one that covers the place and isn't torn there SHALL show, and at the last the innermost layer. A hole in a garment that hangs (a skirt, a coat) SHALL show what is behind it as the body lies, the legs included, and the garment's dark inside where nothing is. The
pixels of a garment beside its hole SHALL be darker, or lighter on dark cloth, in the palette's colours. With the gore flag on a rip SHALL leave its mark on what is round it, the skin and the face included: blood in the fighter's own material, char, acid, a bruise; with it off none. The soil
(Soiled cards in 3D) SHALL lie over all of it.

#### Scenario: Through a dress

- **WHEN** a fighter in a dress over tights over underwear has a small rip on a thigh, and another a large one
- **THEN** the first shows the tights through the dress, and the second shows the skin in the middle of the tights

#### Scenario: White on white

- **WHEN** a white dress is torn over white tights
- **THEN** the hole has an edge of a darker colour of the palette

#### Scenario: A punch in the face

- **WHEN** a fighter takes 4 blunt damage on the head, the gore flag on, and another with it off
- **THEN** the first's face has blood and darker pixels, and the second's is the clean one

### Requirement: The same tears everywhere

The standing card, the lying one, the fall and the dragged body SHALL show the same tears, each on its place of the cloth, the front's on the front and the back's on the back. A tear SHALL stay on its place as the body falls, is dragged or turned over. The card's border, rim, height and click
SHALL be those of the whole clothes. The flat map and the tactical view SHALL show none.

#### Scenario: Card and body

- **WHEN** a fighter with a slit across the front of the torso is killed
- **THEN** the slit is on the front of the torso of the card, of each pose of the fall and of the body at rest

#### Scenario: On the back

- **WHEN** a rip is on the back and the body is turned over
- **THEN** the tear shows on the back, and was not on the front

#### Scenario: In a replay

- **WHEN** the same fight is watched in the replay viewer
- **THEN** each card has the tears it had in the fight

### Requirement: Shoes come off

A portrait's shoes (fighter-portraits) SHALL never tear. Each SHALL come off by itself:
- **By a hit,** with a chance by the rip's seed: 1.2% for each HP, 6% for one on that foot or shin, times `shoes_slip`, divided by how firmly the shoe sits. The same rips SHALL always take off the same shoes.
- **In the hand** (map-3d-drag), a dead fighter's: loosened bit by bit by each hard jerk of that foot, and faster when the body is held by the shoe and dragged.

While a shoe is on, a rip on it SHALL mark the shoe alone. Once off, the foot SHALL be drawn as the next layer has it, front and back, on the card and on the body, and later rips SHALL tear what is on it as anywhere else. What a rip left on a shoe SHALL go with the shoe.

#### Scenario: Under the shoe

- **WHEN** a fighter in shoes over tights takes a cut on the foot, and the shoe stays on
- **THEN** no pixel of the tights on that foot is torn

#### Scenario: After it is off

- **WHEN** the shoe has come off and they take another cut on that foot
- **THEN** the tights are torn there, and the skin shows

#### Scenario: Dragged by the foot

- **WHEN** a body with a `fit` of 1 is dragged by a shoe at 3 cells a second
- **THEN** that shoe comes off within 2 s

#### Scenario: At rest

- **WHEN** a body lies still, or is held up with a still hand, for 10 s
- **THEN** its shoes stay on

#### Scenario: Never

- **WHEN** `shoes_slip` is 0
- **THEN** no hit and no drag takes a shoe off

### Requirement: A loose shoe

A shoe that comes off while the client watches SHALL fly from the foot, bounce, and lie still within 3 s, on the floor or on what stands under it, never inside a standing cell, as it was on the foot, marks included, but without the foot: what an open shoe's picture shows of the foot or the stocking in it SHALL NOT go with it. One taken off by a hit SHALL lie in or beside the cell the rip names, in a place by its seed, also when the
page is loaded again; a rip with no cell SHALL leave none. One shaken off in the hand SHALL last as long as the body's place does (Where a moved body is), and then be on the foot again. A loose shoe SHALL take the light and the fog of where it lies. It SHALL be no object of the fight, SHALL NOT be taken by the hand, and a click on it SHALL be a
click on its cell.

#### Scenario: An open shoe

- **WHEN** a pump or a sandal comes off
- **THEN** the shoe alone flies and lies there, with none of the foot's skin or stocking above it

#### Scenario: Knocked off alive

- **WHEN** a hit takes a living fighter's shoe off and the page is then loaded again
- **THEN** the shoe lies at the same place, and the fighter's card has that foot without it

#### Scenario: Undone

- **WHEN** that hit is undone
- **THEN** the shoe is on the foot again and none lies on the floor

#### Scenario: Another day

- **WHEN** a fighter who lost a shoe is carried into the next fight
- **THEN** their foot is still without it, and no shoe lies on the new map

### Requirement: The settings

`tearing` (2) and `shoes_slip` (1) SHALL be numbers from 0 to 3 in the data root's `settings.json`, beside `gore`; no file, no key or any other value: 2 and 1. The map's fields SHALL carry them to the client, in the fight and in the replay viewer (a field missing there: the same defaults). They SHALL change
nothing but the 3D view's pictures and loose shoes: the rips are written whatever they are.

#### Scenario: Off

- **WHEN** `settings.json` holds `"tearing": 0` and a fighter with layers takes 8 slashing damage
- **THEN** their clothes are whole, and their status has the rip

#### Scenario: Changed later

- **WHEN** `tearing` is then set to 2 and the fight is opened again
- **THEN** the clothes are torn by that rip

#### Scenario: Not a number of these

- **WHEN** `tearing` is left out, or is 5, `"2"` or `true`
- **THEN** it reads as 2

