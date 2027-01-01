## Why

The faces on the fighters' bar gather wounds but never change: a fighter who screams, one who is spent and one knocked cold have the same open
eyes, and the closed eyes of the dead are lids modelled over them. The user has rendered each fighter's head close up in seven expressions. At the bar's size
they read at a glance, and they tell a fighter who bled out from one who was felled by a blow.

## What Changes

- **A face has looks:** beside the neutral one, `limp`, `shock`, `wince`, `spent`, `scream` and `fierce`. All of one fighter's share a palette, and where nothing moved,
  their pixels.
- **The look follows the fight.** At rest: `shock` for who went down in a turn that took 40% of their max HP or more, `limp` for who went down any other way (bled out, choked out, a small last
  hit), `spent` at low HP, with no stamina or dazed, `fierce` on their own turn. For a moment when hurt: `wince`, or `scream` for a great blow or fire.
- **Wounds stay where they are** from one look to another. A black eye that swells shut takes the limp look's lid. Blood goes into an open mouth and on from the lower lip; teeth are
  bloodied; the blank eye of `shock` still shows through the bruises.
- **The mouth's inside** is a part of its own in the file.
- **How hard they went down is kept** when a living fighter is moved to another cell (today it is dropped, so a dragged one would change face).
- **`fights-portrait NAME --face PICTURE --look NAME PICTURE ...`** makes them. The hints' `close_up` may give `tones`, the skin's and the hair's colour to bring the picture to, so that
  one light in the renders suits faces made in another.
- **Content:** Irina Prikhodko, Julia Hartman and Zoie Ross. The other nine keep today's face, with its modelled lids, until their renders come: each is then an import, no code.

Left out: looks by what an action is (a taunt, a laugh), a look for fear, faces anywhere but the bar.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `fighter-faces`: which look a card shows and when, how wounds are drawn on it, the importer's `--look` and `tones`.
- `fighter-portraits`: a face's `looks`, the mouth's part, 32 colours.
- `map-3d-ragdoll`: the `share` of who went down for good stays when they are moved.

## Impact

- Engine: `portraits.py` (`looks`), `falls.py` (`share` kept). No rule, roll or AI decision changes; fights saved before open as they are.
- Presenters: `kit.py` (`FighterCard.look`, `.flinch`), `present/fight/roster.py`, the fight's turn and its motion frames; the replay viewer.
- Web: `web/tree.py`; the client's `faces.ts`, `kit/Face.svelte`, `protocol.ts`; the bundle.
- Importer: `portraiter.py`, `portraitface.py`, `portraitmaker.py` (`close_up`); `schemas/generate.py`.
- Content: three files of `data/settings/modern-city/portraits/`, from `image_sets/` (not in the repo: that step runs on the machine that has it).
