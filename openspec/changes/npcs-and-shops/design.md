## Context

`peace-mode` (merged) made places where the party walks and talks: a scenario preset can have a `greeting` (one text,
choices that end, leave or fight), and a peaceful place remembers its presets' fates per place (`places`: `dead`,
`gone`, `hostile`, `ground`). `money-and-loot` (pending) adds the setting's currency, the stackable `money` object and
containers. `trade` (pending) adds an object's `value`, the trade panel (copies, Enter settles, Escape restores), the
place's remembered `packs`, and a preset's own `pack`. This change turns the presets that matter into world people,
gives them dialogue with typed effects, and makes shops out of the trade panel.

The user decided: NPCs are a new world record; world flags now; restock per stock entry (`daily` or finite) with the
money refilled daily; a shop's markup and discount, settled only on the net exchange at confirmation, with haggling as
a WIT check once per visit per shop.

## Goals / Non-Goals

**Goals:** persistent people with a home and world-wide fates; dialogue trees with conditions and typed effects; the
provider interface an LLM can fill later; shops with prices, stock and restocking; haggling; editor support;
Harbor County's barman and bouncer as NPCs.

**Non-Goals:** an LLM provider; NPCs moving between places on their own (a `home` is fixed; a DM moves them later with
`dm-tools`); schedules by day and night; reputation beyond the hostile fact; arc flags and `start_arc` (`arcs`);
NPCs on overworld maps (they live in places).

## Decisions

**An NPC replaces a preset, or stands on its own.** `home` is `{place, preset}` (the NPC takes that preset's cell,
side and slot in the place's scenario, which stays playable on its own with the plain preset) or `{place, at, side}`
(an NPC added to the place). *Why:* scenarios are setting content, NPCs are world content; a scenario never names a
world's NPC. *Alternative:* a preset field `npc: id` in the scenario (rejected: couples a scenario to one world).

**What an NPC is when placed.** Its `sheet` or `creature` (the creature's template, named by the NPC's `name`), its
`attitude` (else the sheet's), and, when it has a `dialogue`, the talk opens it; a replaced preset's `greeting` is
not used. Its status starts fresh; its held object and pack are its facts' (`npcs.<id>.carry`) when it has any, else
its shop's stock and money (a shopkeeper), else the replaced preset's own `pack` (from `trade`), else the sheet's.

**World-wide fates supersede the place's.** The chronicle state gets `npcs`: `{id: {fate?, carry?, shop?}}`, `fate`
one of `dead`, `gone`, `hostile`, `joined`. At the same moments a peaceful place writes its facts (`calm`,
`leave_place`, a lost `place_result`), the NPCs present get theirs: dead → `dead`, fled → `gone`, alive with a party
fighter in `provoked_by` → `hostile` (sticky, as a preset's), and `carry` (held object and pack). A place's own
`dead`/`gone`/`hostile`/`packs` never list an NPC. A dead or gone NPC is placed nowhere; a hostile one is aggressive
and, present, opens the visit in a fight (`how: grudge`, as a preset's). *Why world-wide:* an NPC may later appear in
an arc, a dialogue or at a DM's hand anywhere; one record per person.

**World flags.** The chronicle state gets `flags` (a list, in the order set; only accumulating, as a campaign's).
Flags are snake_case; `arcs` later writes `arc.flag`. The world lint warns about a flag tested but never set and set
but never tested.

**Dialogue as a tree.** `dialogue: {start, nodes: [{id, line, choices: [{text, needs?, effects?, go?}]}]}`; `go` is a
node id, or absent: the talk ends after the effects. `needs`: `flags`, `not_flags` (hide the choice when unmet: the
player doesn't see what they can't know), `items` (`[{object, count}]`, the talking fighter carries them) and `money`
(at least that much): these grey the choice out with the reason ("you don't have the money"). *Why grey items and
money:* the player knows their pack; hiding would read as a missing choice.

**Effects, in list order, all-or-nothing.** `set_flag {flag}`; `give {object, count}` (from the NPC's carry to the
fighter's pack; the effect fails if the NPC hasn't it or the pack has no room); `take {object | money, count}` (from
the fighter to the NPC); `trade` (ends the talk and opens the trade panel with the NPC); `join` (the NPC leaves its
home, `fate: joined`, and joins the party at its end, played by the player, with its status and carry; refused when
the party already has six living fighters, the campaign limit); `start_fight` (as a greeting's `fight`: the NPC aggressive for
it, no opening blow); `reveal_place {place}` (the cells of every entry zone leading to that place become seen);
`end`. If any effect would fail, none applies and the choice is greyed with that reason. `trade`, `start_fight` and
`join` end the talk.

**The provider interface.** `Provider.reply(ctx) -> Reply`, where `ctx` holds: the NPC (id, name, attitude, fate,
what it carries and its shop's prices), the place and the clock (day or night), the world flags, the talking fighter
(name, money, items) and the party (names), the talk so far (lines and choices taken), and the authored node when
there is one; `Reply` is `{line, choices}` with choices shaped as the tree's. `dialogue.validate(reply, ctx)` checks
everything a tree's lint checks plus the state: effect kinds from the allowed list, objects that exist in the
setting's library, `give` only of what the NPC carries, places that exist, at most six choices, at least one that
ends or goes on, a line of at most 400 characters; an invalid reply is replaced by "…" with a single "end" choice and
a warning in the log. `AuthoredProvider` serves the tree. *Why validate even the authored tree at play:* the same path
serves an LLM later; the tree's lint catches most problems earlier.

**Talk entries record outcomes.** A `talk` entry names the fighter, the NPC (or preset), the node, the line shown,
the choice's text and the effects applied, with their results (objects and counts moved, flags set, cells revealed).
Replaying applies the recorded outcome and never asks a provider. Undo takes a talk back (its effects reversed) unless
it joined someone or started a fight ("words can't be taken back now").

**Shops.** `shop: {markup (>= 1, default 1.5), discount (0 to 1, default 0.5), money, stock: [{object, count,
daily?}], haggle_dc (default 8)}`. Selling price `ceil(value × markup)`, buying price `floor(value × discount)`
(a value of 0 stays 0). Stock and money live in the NPC's carry. **Restock is lazy:** the chronicle keeps
`npcs.<id>.shop.day` (the day of the last restock, from the clock); when the party enters the NPC's home place on a
later day, each `daily` entry is filled back up to its count (never above, never removing anything the shop bought)
and the money set back to the base `money` (up or down: the till is emptied to the bank overnight); finite entries are
never refilled. *Why lazy:* the same result as a nightly refill, with no event on the clock and no work for places
nobody visits. *Alternative:* restock as the clock passes midnight (rejected: needs every shop in the world touched on
every sleep).

**Net settlement.** The trade panel still moves copies; for a shop it shows each item's price in its direction. At
Enter, for each object (same record but for `count`), the net count is taken; a net from the shop costs the fighter
`net × selling price`, a net to the shop pays them `net × buying price`, and the payments of all objects are summed
into one money transfer. Greying out uses the running net, so an item moved and moved back is free and never counts
against what the fighter can afford. Between party fighters and with non-shop NPCs (symmetric `value`) the result is
the same as `trade`'s today. *Why:* the user's "changing your mind mid-transaction costs nothing".

**Haggling.** In a shop's trade panel, `h` haggles: the talking fighter rolls `haggle` (d10 + WIT) against the shop's
`haggle_dc`. Meeting it halves the gap for the rest of the visit: markup `1 + (m − 1) / 2`, discount
`d + (1 − d) / 2`. Missing it changes nothing. Either way the shop won't haggle again this visit (one try per visit per
shop, for the whole party). The roll is a chronicle entry `haggle` written at once (planned with the seed's dice for
its entry number, like `rest-and-risk`'s rolls, so undo and redo get the same roll). *Alternative:* a miss raises the
prices (rejected for now: a punishment on a choice the player can't undo isn't fun; noted as an open idea).

**Editor.** The world form gets an NPCs list: id, name, sheet or creature, home (place, then preset or cell and side),
attitude, a shop block (markup, discount, money, haggle dc, stock as one line: `painkillers x2; hip flask x3 daily`).
The dialogue is edited in the JSON tab; the form shows a read-only outline (each node, its line's first words, its
choices and where they go) and the lint's messages live. *Why not a tree widget:* a full tree editor is a project of
its own; the outline makes the JSON readable.

**Content.** Harbor County's `npcs`: `vince` the barman (home: the_lantern, preset `barman`; a `man`; passive; a shop:
markup 1.5, discount 0.5, money 40, stock: hip flask ×3 daily, painkillers ×2 finite) with a dialogue: "What'll it
be?" → "What's for sale?" (`trade`), "Seen anything odd?" (shown until `heard_about_alley`: Vince talks about dogs in
the back alley; `set_flag heard_about_alley`, `reveal_place back_alley`), "Nothing." (end); `dez` the bouncer (home:
the_lantern, preset `bouncer`; a `thug`; defensive) with a one-node dialogue keeping today's greeting lines. The
regular stays a plain preset with her greeting.

## Risks / Trade-offs

- [Two memories, per place and per NPC] → a preset replaced by an NPC is never written in the place's facts; the load
  check drops place facts naming a preset now replaced by an NPC.
- [Effects that fail at play time] → all-or-nothing with the reason shown; the lint catches what it can statically.
- [A shop's money emptied to base each day] → a shop that bought a lot loses that money overnight; simple and keeps
  shops from hoarding; noted.
- [Join and party size] → refused at 6 (the campaign party limit), greyed with the reason.
- [An NPC replaced preset on a straight (non-peaceful) place] → NPCs appear in any place, peaceful or not; a straight
  place's fight writes their fates too (dead, gone).

## Migration Plan

Nothing to migrate: a chronicle without `flags` or `npcs` loads with none; a world without `npcs` plays as today.

## Open Questions

- Should a missed haggle ever raise prices (a margin of 5 or more)? Left out for now.
- Should NPCs have day and night homes (the barman home at night)? Later, with schedules.

## What changed in practice

Decided while implementing (autonomous run: the option closest to the design, recorded here).

- **The hooks, matched to merged code.** Trade's `Deal` gained a shop mode (`Deal(a, b, prices)`, side 1 the shop):
  moves carry no payment, `payment()` is the net exchange at the shop's prices (by object name, as trade's
  `exchange()` counts it), `problem()` checks the running net, `statuses()` pays it once. Without `prices` a deal is
  exactly trade's (per-move payment), so companions and non-shop NPCs are unchanged. Prices are `npcs.Prices`
  (Fractions, so 10 × 1.1 is 11, not 12). The place's `packs` and `R.preset_status()` still serve plain presets; an
  NPC's entry is built by `npcs.setup()` with its carry as the entry's `pack`/`holding` (the same path).
- **Effect shape**: each effect is `{"effect": kind, ...args}` (as a step is `{"step": ...}`); `take` is
  `{object, count}` or `{money}`.
- **A `pronoun` field on an NPC** (he, she, it, they; default they): the spec's messages say "he doesn't have it"
  and "he won't haggle again today", and nothing else knew an NPC's pronoun.
- **Validation's `give`**: "only of what the NPC carries" would turn the authored "He has none left" into silence, so
  validation accepts a `give` of what the NPC carries *or stocks*; the count is play()'s check (greyed, "he doesn't
  have it"). A katana neither carried nor stocked fails validation (the lying provider).
- **The talk screen is the peace-mode `TalkScreen`, grown** (greyed choices with their reason, `disabled`), not a new
  screen; the outline lives in the world form's NPC section (`ui/editor/npcs.py`, `NpcSection`), under the shop
  block, rather than literally beside the JSON tab; the lint's messages are the problems pane's, live as before.
- **An NPC's fighter id** is its sheet's stem when the names agree, else `<place folder>/<slug of its name>.json`
  (`npcs.sheet_file()`), so a joined NPC's id is what the chronicle's `fighter_id()` gives it; its id in the scenario's
  `refs` is the NPC id (a place's own facts never list it: `NP.without()`).
- **Entries**: `talk` with an NPC carries `npc`, `whom`, `node`, `line`, `choice` (the text) and `effects` (results:
  `{effect: give, object, count}`, `{effect: take, money}`, `{effect: reveal_place, place, name, seen: [{map,
  cells}]}`, `{effect: join, npc, fighter}`); a greeting's talk keeps peace-mode's fields. `haggle` carries `fighter`,
  `who`, `npc`, `whom`, `roll`, `total`, `dc` and **`met_dc`** (not `met`: roaming-encounters made an entry's `met`
  mean an encounter, which undo refuses). The visit's haggles are `current.haggled` ({npc: met}).
- **`npcs` facts** are written by `calm`, `leave_place` and `place_result` (an `npcs` field), and a straight place's
  `PlaceApp.record_step()` writes them too. A shop's `shop.day` is set when the party enters; the restock happens in
  `apply()` of that `enter` (lazy, as designed).
- **Haggle in the fight log**: the chronicle entry, then the narrator's `say` (its `fight_seq`), so peace's undo takes
  both back; a talk that moved objects writes the fight's `trade` op first (its `fight_seq`).
- **Fixtures**: the test library's painkillers are worth 5 and it gained a hip flask worth 3 (the spec's prices).
- **Content**: Vince and Dez are creatures (`man`, `thug`) as the presets were; Dez's one node keeps the preset's
  two lines ("Understood." ends, "Or what?" starts a fight).
