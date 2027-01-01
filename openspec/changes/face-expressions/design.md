## Context

`fighter-faces` made the face: 56 x 56 digits with `parts`, `closed` (the modelled lids) and five points (`portraits.py`), imported by `portraitface.make()`, painted with its wounds by
`paintFace()` in `faces.ts`, chosen by nothing: `roster_cards()` names the portrait and sends `wounds`. `falls.py` keeps `fell` in the status of who lies, with the `share` of the max HP the turn took.

The look was settled with the user on mock-ups, in `prototype/`: `fights.png` (two fights told by each of the three faces), `wounds_*.png` (each look with each wound), `mouth_*.png` (the mouths as
found). The recipe to port: `looks.py.txt` (the importer's side; its paths are a scratch folder's) and `faces.ts.diff.txt` (the painter's, against today's `faces.ts`). `points.json` has each fighter's pictures
and their `close_up`. The renders are 3840 x 2160, the face about 800 pixels wide, and identical outside the face from one look to the next.

## Goals / Non-Goals

**Goals:** the state of a fighter is read off the face at 56 pixels; going down soft and hard are told apart; a wound never moves when the look changes; a fighter with no looks is as today.

**Non-Goals:** animated faces; a look per action; changing what wounds look like on a face with no looks.

## Decisions

**Looks are patches on the neutral face.** Each is a place and rows over `rows`, `parts` and `closed` (as a parts' piece has a place and rows), `.` where nothing changes. Full grids would be six times the same hair; patches are a third of it.
One palette, so the tones can't flicker; it needs 30 colours, hence 32. The neutral face keeps its keys, so a file without `looks` is valid and drawn as today.

**The presenter chooses the look, the client only its timing.** The state says all a resting look needs, so `roster_cards()` stays pure and the replay viewer gets it. The order, first that holds: dead, `down` or `unconscious`
(`shock` or `limp`); asleep (`limp`); `spent`; `fierce`; neutral. `spent` is before `fierce`: a fighter about to drop matters more than whose turn it is, which the card's background says.
The client falls back when a face lacks a look: `shock` to `limp`, `scream` to `wince`, `limp` to the modelled lids (`closed`), the others to neutral.

**Hard or soft is the turn's `share`, not `force`.** Who lay awake and then goes limp gets that turn's `share` while `force` stays the first fall's. 0.4 is `falls.HEAVY_FROM`, so the face agrees with how the body is thrown. A save without `share` falls back as
`layers.share_of()` does, and with neither to `limp`. Knocked out cold and then bled to death, they go from `shock` to `limp`: the body lets go (the death writes its own `share`).

**`share` outlives a move.** Today all but the side goes once a downed fighter is on another cell, because the 3D pose no longer holds. `force` and `at` still go, so the map draws as before (`_falls` asks for `force`); `share` alone stays, and only for who is limp.
Who goes limp on a cell that isn't the fall's gets their `share` too.

**A flinch is an event, not a state.** `flinch` is the look and the turn's number (`wince:12`), set when a turn is played, from its outcome's `Damaged` events, until the next turn. The client shows it for 900 ms when it sees a new one, then the resting look: a hit's flash is 0.1 s, too short to read a face.
Not derived in the client from HP falling: an undo or a step back would wince. Bleeding and poison don't flinch, or a bleeding fighter would every turn.

**Nothing before the blow lands.** While a turn's motion plays, the cards are already the turn's end. A face that drops limp before the fist arrives would spoil it, so a card keeps its look until the frame that first flashes it, or the motion's end when none does. HP and wounds stay as they are today.

**The importer finds the mouth's opening by what is in it:** the teeth (greyer and bluer than the skin), the dark and the tongue; the opening is the convex hull of those, since an open mouth has no dents. Thresholds on skin tones alone took the lower lip with it. Teeth get a row of their own, or at this size they vanish.

**`tones` bring the picture to a colour.** The new renders are lit pinker than the T-poses'. The skin's and the hair's medians are moved to the given ones, apart (one gamma for both washed the hair out). On dark skin the light and shade are also widened and eye shadow lightened, or a closed lid is a hole. Zoie's hair came out
lighter and greyer in the mock than today: bring it to today's.

**One eye to show a blank stare.** Hair can hide an eye (Zoie). The black eye is always on the side with no hair, so at `shock` it would hide the only eye there is: then it bruises and doesn't shut. With both eyes free, one swells and the other shows.

## Risks / Trade-offs

- [Three faces in the new framing beside nine in the old] → the same crop by eyes and chin, and `tones`; the nine follow as they are rendered.
- [A new open mouth under a split lip or a run] → the growth check (every pixel a smaller share marked stays marked) runs on each look.
- [Bigger portrait files: about 12 KB more each, sent once with the bar] → patches, and `faces` is sent only when it changes.
- [A flinch on every card frame of a motion] → its key is the turn's: the client starts it once.
- [Julia's frames cover part of the rolled-up eyes; Zoie's Fierce is near her Neutral] → known from the mock, accepted by the user.

## What changed in practice

- **The looks have a module of their own**, `portraitlooks.py`, beside `portraitface.py`, which makes the neutral face alone as before: the nine other portraits come out byte for byte the same.
- **One rule for every mouth**, in the place of the prototype's list of fighters with a shut one: with no teeth and a thin dark line it is shut and has no `m`. The dark skin's treatment (wider light and shade, eye shadow
  lightened) comes in by degrees with the skin's lightness, in the place of a flag by name; only the glasses are a hint.
- **Every look takes the neutral picture's crop, colour shift and outline**, measured once, or a pixel that didn't move would differ.
- **Hair keeps its light and shade when it is toned** and goes to the tone asked for, with no floor: it comes out darker than in the prototype, as today's.
- **The patches are bigger than thought**, about 18 KB a fighter as sent (not 12), and 22 KB in the file. Changed pixels in crumbs of fewer than four are dropped, or it would be up to 31.
- **A dead fighter's face is painted grey only once it looks `limp` or `shock`**: a killing blow's card is the dead's from the motion's start, and grey would tell before it lands.
- **A skipped turn neither sets nor clears a flinch**: it isn't a played one.
- **The replay viewer holds the looks too**: its motion sends the bar's cards with the frames, which it didn't.
- **Nothing added to the painter touches a face without looks**: the other eye's tint and the whites through the bruises are for faces with them. Their closed lids count as skin for poison and for the dead's grey, or they stood out.
