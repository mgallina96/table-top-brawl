# trade Specification

## Purpose
TBD - created by archiving change trade. Update Purpose after archive.
## Requirements
### Requirement: Trade partners

A party fighter who is up and humanoid SHALL be able to trade, never in a fight. In peace their partners SHALL be the
fighters present who are up, humanoid and at striking or clinch distance, and who are either party fighters or
non-hostile: not among the place's `hostile` presets and with an attitude other than `aggressive` (the fight's
override, else the sheet's). On the world map their partners SHALL be the other living party fighters, wherever they
stand. The AI SHALL never trade.

#### Scenario: The barman serves

- **WHEN** in peace Aida Grassi stands next to the passive barman
- **THEN** the barman is among her trade partners

#### Scenario: Not with the angry ones

- **WHEN** in peace the bouncer is one of the place's `hostile` presets, or the regular's attitude is aggressive
- **THEN** neither is among Aida's trade partners, even next to her

#### Scenario: Not with a dog

- **WHEN** in peace a passive dog (a beast) stands next to Aida
- **THEN** the dog is not among her trade partners

#### Scenario: Too far

- **WHEN** the barman is three cells away from Aida
- **THEN** he is not among her trade partners

#### Scenario: Companions on the road

- **WHEN** on the world map the party is Aida Grassi and Zoie Ross
- **THEN** Zoie is Aida's trade partner, and no NPC is

### Requirement: The trade panel

Trading SHALL open a panel with the two inventories side by side: each side's held object and pack items, each with
its price, and each side's money as an amount. Moving an item SHALL put it into the other side's pack; moving part of
a stack SHALL ask how many. Between party fighters money SHALL move like any stack; with anyone else it SHALL be shown
but move only as payment. Worn equipment SHALL not be listed. The panel SHALL work on copies: closing it with Enter
settles the exchange, Escape SHALL put everything back and change nothing.

#### Scenario: Two bandages for Zoie

- **WHEN** Aida has three bandages in a stack and moves two of them to Zoie Ross, then closes the panel with Enter
- **THEN** Aida has one bandage, Zoie has two, and no money moved

#### Scenario: Changed her mind

- **WHEN** Aida moves painkillers from the barman to her side, then closes the panel with Escape
- **THEN** both inventories and both purses are as before, and nothing is written

### Requirement: Prices

Between party fighters every move SHALL be free. With anyone else, an item taken from them SHALL cost the taker its
price, paid to them, and an item given to them SHALL be paid its price by them; an item's price SHALL be its `value`
(0 when it has none) times the count moved. A payer pays from their own money only (pack, then hand). An item SHALL be
greyed out and refuse to move when its payer can't afford its price after what the session has already moved, or when
it wouldn't fit the receiver's pack (capacity, counting what has already moved; a bulky object never fits); the panel
SHALL say why. An item with no `value` on the side of someone who isn't a party fighter SHALL be greyed out as "not
for sale": it can be given to them, never taken from them.

#### Scenario: Buying painkillers

- **WHEN** Aida, carrying 20 dollars, takes the barman's painkillers (value 8)
- **THEN** after settling Aida has the painkillers and 12 dollars, and the barman 8 dollars more

#### Scenario: Selling a knife

- **WHEN** the barman carries 30 dollars and Aida gives him her kitchen knife (value 6)
- **THEN** after settling the barman has the knife and 24 dollars, and Aida 6 dollars more

#### Scenario: Too dear

- **WHEN** Aida carries 5 dollars and the barman's painkillers cost 8
- **THEN** the painkillers are greyed out, the panel says Aida can't afford them, and they don't move

#### Scenario: He can't pay

- **WHEN** the barman carries 3 dollars and Aida offers her kitchen knife (value 6)
- **THEN** the knife is greyed out on her side and doesn't move

#### Scenario: No room

- **WHEN** Aida's pack is full and the barman offers a bottle of moonshine
- **THEN** the moonshine is greyed out with the pack's load, and doesn't move

#### Scenario: Worthless

- **WHEN** Aida gives the barman a small stone with no `value`
- **THEN** it moves and the barman pays nothing

#### Scenario: Not for sale

- **WHEN** the barman's pack holds a hip flask with no `value`
- **THEN** it is greyed out as "not for sale" on his side and doesn't move

### Requirement: Settling a trade

Closing the panel with something moved SHALL apply the net exchange at once: items and money moved, stacks merged
into the receivers' packs. A panel closed with nothing moved SHALL change and write nothing.

#### Scenario: Bought and put back

- **WHEN** Aida takes the barman's painkillers and moves them back before closing with Enter
- **THEN** nothing changed and nothing is written

### Requirement: Shop prices in the panel

Trading with a shopkeeper SHALL show each of the shop's items at its selling price and each of the fighter's items at
the shop's buying price (as haggled, for the visit). With anyone who isn't a shopkeeper, prices SHALL be `value` as
`trade` sets them.

#### Scenario: Price tags

- **WHEN** Aida Grassi trades with Vince (markup 1.5, discount 0.5) and both have painkillers (value 5)
- **THEN** Vince's are listed at 8 and Aida's at 2

### Requirement: Settling on the net exchange

At Enter, the payment SHALL be computed once, on the net exchange: for each object (the same record but for
`count`), the count that ended on the other side; a net from the shopkeeper SHALL cost the fighter that count times
the selling price, a net to the shopkeeper SHALL pay them that count times the buying price, all summed into one
transfer of money. While the panel is open, greying out SHALL use the running net, so an item moved and moved back
costs nothing and never counts against what the fighter can afford.

#### Scenario: Changed her mind

- **WHEN** Aida (12 dollars) moves Vince's painkillers to her side, back to his, and to her side again, then confirms
- **THEN** she paid 8 once and has 4 dollars

#### Scenario: Back and forth is free

- **WHEN** Aida carries 8 dollars, moves Vince's painkillers to her side and back, then a hip flask (price 5) to her
  side
- **THEN** the hip flask isn't greyed out, and at Enter she pays 5

