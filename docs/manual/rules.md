# How the rules work

Everything is decided by ten-sided dice and six stats. This page explains what happens on a turn and what the words in
the fighters' bar and the log mean. The details pane shows the numbers for the action you have highlighted.

## Stats

| Stat | What it is for |
| --- | --- |
| STR | strength: the attack and damage of most blows and grapples, lifting heavy objects |
| AGI | agility: speed and dodging; the usual defense against strikes; movement speed |
| END | endurance: HP and stamina, taking body blows, resisting chokes |
| TEC | technique: real fighting skill, clean punches, throws, locks |
| WIT | wits: reading people, feints, dirty tricks, mind games; initiative |
| NRV | nerve: keeping your head when hurt, resisting taunts, fear and compulsions |

Stats run from 1 to 10 for people (5 is an average adult, 8 trained, 10 world class). From them:

- **HP** is 18 + 2 × END, **stamina** 10 + END (sheets and creatures may set their own);
- **initiative** is (2 × AGI + WIT) / 3, rounded down, unless the sheet says otherwise;
- **speed**, the cells of a free move, is 2 + AGI / 3, rounded down (3 for AGI 3-5, 4 for 6-8, 5 for 9-11). Slowed,
  hastened and rooted change it while they last (see [Conditions](#conditions)).

## A turn

A turn is one action, with a free move before it and another after it if you like (the two together within your
speed):

1. Your stances from last turn end (see [Stances](#stances)) and you get 1 stamina back (not while winded). Standing
   in a spill (a ghoul's acid) burns you now, before anything else (see [Spills](maps.md#spills)).
2. You move, if you picked a destination. A cell does what it does the moment you walk into it (broken glass makes
   you bleed, a chair may trip you). If it puts you on the ground, pins you or knocks you out, you stop there and your
   turn ends: the action is not taken, and you don't pay for it.
3. You pay the action's stamina cost, hit or miss. With 0 stamina left you are at -2 to attack and defense.
4. The action is resolved.
5. You move again, if you picked a second destination and the action left the way open (see
   [Moving](map.md#moving)).
6. Whoever was shoved onto a cell gets what it does, the cell you end on does what it does, then bleeding hurts and
   your conditions tick down by one turn.

**Zone of control after acting.** Next to an enemy who can still act after your action (hit or miss), you may only
step to a cell that is still next to them: leaving their reach takes **back off**. Knock them down and you are free.
If you started your turn next to an able enemy, you move one cell in the whole turn: before the action or after it.

**Catch breath** gets stamina back (more with a high END), but leaves you off balance if anyone is close.

## Rolls

An attack is opposed: d10 + your attack stat + the action's to-hit + your modifiers, against d10 + the defender's
defense stat + their modifiers. Which stats depends on the action: a jab is TEC against AGI, a body shot STR against
END. "STR|AGI" means the better of the two.

- **margin** = your total − theirs. Above 0 is a **hit**; a tie goes to the defender.
- A margin of 5 or more is a **crit**: +2 damage and the action's crit effects.
- Some actions are automatic: they always work and never crit (covering up, catching breath, helping someone up).

The log shows each total with how it was made, the die first and then every term by name, and the result on the
next line:

```
   attack 9 (d10 5 + TEC 5 + 1 to hit - 2 dazed) vs defense 7 (d10 2 + AGI 5)
   margin 2 -> hit, damage 3
```

The stat reads name first ("AGI 5"), every other term number first: "+ 1 to hit", "- 2 dazed" (each condition by
name), "- 1 knocked down x1", "- 2 out of stamina" (beside "- 1 winded" when you are winded too), "+ 1 flanked by NAME", "+ 1 charge", "- 1 range", "+ 1 from above",
"- 2 cornered", "- 3 escape penalty", "+ 3 guarding", and a worn piece by its name ("+ 1 brass knuckles"). A term
of 0 isn't shown. Worn gear's stat bonuses are already in the stat ("AGI 4" in a kevlar vest). Checks read the same
way:
"nerve check: 6 (d10 3 + NRV 5 - 2 rattled) vs 7 -> FAILED".

**Cover**: a defender next to a table, a bench or a bar counter (whatever the map gives `cover`) adds it to their
defense, +1 for low cover and +2 for high, against an action from 2 or more cells away whose line flies over it ("+ 1
behind a table"). Not in melee, not against a dash or a tackle, and not when the cover is next to the attacker too.

**In the dark**: on a dark map, a throw or a shot from 2 or more cells away at someone on an unlit cell gives them +2
on the defense ("+ 2 in the dark"). A cell is lit when the map's lights reaching it add up to at least a tenth of a
light's full brightness: a light reaches 3.5 times its `light` in cells, fading with distance; walls stop it, cover
dims it, fighters don't block it. The browser draws the light from the same model ([Maps](maps.md#darkness)).

**High ground**: on a map with levels, a throw or a shot at someone on a lower level gets +1 to attack ("+ 1 from
above"), one at someone on a higher level -1 ("- 1 from below"). Cover counts across levels too: a railing next to
someone on the mezzanine covers them from a bottle thrown up from the floor below.

**Several hits**: an action with `hits` (a flurry, a barrage) rolls each hit on its own, one after another: its
own attack and defense, margin and damage, so one blow may land and the next be parried. Its cost is paid once. A hit
whose target is dead, gone or out of reach by then (pushed away by the blow before) is lost and rolls nothing; one
on someone down still lands ([Actions](actions.md#several-hits)).

**Precision**: a burst aimed at a cell (a thrown bottle, a mortar shell) first checks where it lands: d10 + the
attack stat + the action's and the weapon's `precision` against a DC that grows with the distance, the same rule a
jump's precision check uses; a miss lands it on a random cell near the aim, farther off the farther the shot
([Actions](actions.md#area-actions)). The log reads "aimed 30,10, precision 7 vs 13, lands 27,7".

**Flanking**: +1 to attack when an ally of yours who can act stands on the far side of the defender (opposite you, or
one cell either way around them). **Charging**: a tackle or a lunge gets +1 attack and +1 damage after a run of 2 or
more cells in a straight line that ends next to the defender.

## Damage

On a hit the action's dice are rolled (1d4 to 1d12), plus (damage stat − 4) / 2, rounded down (+1 at 6-7, +2 at 8-9,
−1 at 2-3), plus 2 on a crit; at least 1. A held weapon brings its own dice ([Objects](objects.md)).

HP can go below 0 (see [Down and dead](#down-and-dead)).

### Damage types

Damage has a type: `blunt`, `slashing`, `piercing`, `fire`, `poison`, `bleed` or `acid`. A hit that names none is
`piercing` with a ranged weapon in hand, `slashing` with a sharp or bleeding one (or when the action makes them
bleed), else `blunt`; a hold, a cell and a fall are `blunt` unless they say otherwise. Bleeding deals `bleed`, burning
`fire` and poison `poison`; a ghoul's spit and the puddle it leaves deal `acid`, which isn't physical (soft ground
doesn't take it off). What an action costs you (`self_damage`) and a drink's `hurt` have no type and nothing stops
them.

A source can deal **several parts** of different types: a flaming sword's slashing and its fire. The stat bonus, the
crit and the charge go on the first part; the others are their plain dice. Every die is rolled whoever is hit.

- **Soft ground** under someone thrown or knocked down comes off first, and off the physical parts only (blunt,
  slashing, piercing), in order.
- **Immunity** makes a type's damage 0 ("the fire does nothing to Bruno"). A hit stopped altogether does no damage.
- **Resistance** halves a type's total, rounded down, at least 1 ("Bruno takes only part of the puncture"). It doesn't
  stack: a vest over a resistant hide still halves once. Immunity wins over resistance.
- **Damage over time** is a point at a time, which can't be halved: to someone resistant, an instance costs its HP
  only on turns when its remaining timer is even; to someone immune, nothing. Timers tick as usual.

Sheets, creatures and worn pieces name their defenses in `resistant` and `immune`; a `resist_<type>` condition grants
the resistance for a few turns.

Immunity to a condition means it is never given, whatever the source: a hit, a held weapon, a drink, a hold, a cell, a
fire spreading, a choke ("Bruno cannot be dazed"). Immunity to a damage type also stops the condition that deals it
(`fire` stops burning, `poison` poisoned, `bleed` bleeding); a wet fighter immune to fire stays wet. Resistance
doesn't stop a condition. Down, wounded, pinned and compelled can't be made immune.

## Conditions

| Condition | Attack | Defense | Lasts | |
| --- | --- | --- | --- | --- |
| dazed | −2 | −2 | 2 turns | a blow to the head |
| winded | −1 | | 2 turns | no stamina back at the start of the turn |
| off_balance | | −2 | 1 turn | |
| blinded | −3 | −2 | 2 turns | |
| rattled | −1 | | 2 turns | also −2 on nerve checks |
| cornered | | −2 | until removed | only against defenses that use AGI |
| prone | −1 | −2 | until they get up | on the ground: can't move, few actions |
| bleeding | | | 5 turns each | 1 HP per instance at the end of each own turn |
| burning | | | 4 turns each | 1 HP per instance at the end of each own turn; can be put out, spreads in a clinch, and `wet` cancels it |
| poisoned | | | 5 turns each | bleeding under its own name: 1 HP per instance, nothing else |
| wet | | | 3 turns | soaked: cancels `burning`, and slippery |
| pinned | | −3 | until released | only actions that work while pinned |
| down | | −10 | until healed | can't act (see below) |
| unconscious | | −10 | a few turns | out cold, can't act |
| wounded | −1 per knockdown | −1 per knockdown | for good | the scar of each time they went down |
| compelled | | | the action says | must use a given kind of action |
| guarding, bracing | | | one attack | stances |
| bolstered | +2 | +1 | 2 turns | egged on by the pack |
| bloodlust | +3 | +1 | 3 turns | a stronger bolstered: seized by a kill nearby ([traits](creatures.md#traits)) |
| demoralized | −2 | | 3 turns | lost heart: the leader fell ([traits](creatures.md#traits)) |
| slowed | | | 2 turns | speed ×0.5: a leg kick |
| rooted | | | 1 turn | speed ×0: can't move of their own accord, can still act and be shoved: a stamp on the foot |
| hastened | | | 2 turns | speed ×1.5: a sprint |
| resist_blunt, resist_slashing, resist_piercing, resist_fire, resist_poison, resist_bleed, resist_acid | | | 3 turns | resistant to that damage type |

Modifiers add up, and speed factors multiply: slowed and hastened together are ×0.75. Speed is rounded half up and
never drops below 1, except when rooted. "Lasts" counts the owner's own turns; the number in brackets in a fighter's tooltip is
what is left. An action can give a condition only on a good enough roll ("dazed, margin ≥ 2") or for longer than
usual. Bleeding, burning and poison stack: each cut, flame or dose runs on its own timer. Worn gear can stop a
condition outright (a gas mask against poison) or give a check against it (a motorcycle helmet against a daze: d10 +
END against 8), whatever gives it ([Equipment](objects.md#equipment)).

**Fire and water.** Getting wet puts out every flame on you, and catching fire while wet only dries you off. A
burning fighter can **stop, drop and roll** (cost 2 stamina, no roll: every flame goes out and you end up on the
ground; not while someone has hold of you), and a friend next to them can **beat out the flames** (cost 2, no roll,
no price). At the end of the turn of a burning fighter, everyone in a clinch with them rolls d10 + AGI against 9 and
catches fire on a miss. A wet fighter is slippery: −1 to defend against being put on the ground or pushed, +1 against
being grabbed, and −1 on the AGI checks of cells and falls. A **torch** (on a good hit), a **molotov** (thrown with
**throw a firebomb**) and a lit **brazier** set people alight; a **water bucket** and the map's ponds and puddles soak
them; a **poisoned dagger** poisons on a good hit.

**Leg kick** (a low kick, AGI against AGI) slows on a hit; **stamp on the foot** (in the clinch, a dirty move) roots the
other to the spot on a hit by 2 or more; **sprint** hastens you for two turns, to cover ground fast.

## Stances

**Cover up** (guarding) gives +3 defense against the next strike, improvised or dirty attack; **set feet and brace**
(bracing) +3 against the next grapple or movement attack (a tackle, a shove). Either is used up by that attack, or
ends at the start of your next turn.

## Distance

Between two fighters the distance is one of three:

- **apart**: two or more cells away. Throws, shots, taunts, a tackle from two cells.
- **striking**: next to each other. Punches, kicks, grabs.
- **clinch**: next to each other and holding on. Knees, headbutts, throws, pins, chokes.

A big fighter (large: 2×2 cells, huge: 3×3) is as far as its nearest cell: next to any of its cells is next to it
([Big fighters](map.md#big-fighters)). Nobody throws, drags, pushes, pins or holds someone bigger than themselves
([Size](actions.md#size)); size changes no roll.

Each action lists the distances it works at. An attack from two or more cells away needs to see the target: walls,
crowds and hedges block the view.

Some actions move people: **tackle** closes in from two cells away, **shove** pushes the target a cell straight back
(into a wall, they are cornered), **throw to the ground** puts them down next to you, **drag along** hauls a clinched
opponent with you, **back off** gets out of reach.

## Grappling

**Grab and clinch** starts a clinch. Clinched fighters can't move, and only the clinch actions work between them. To
get out: **break free**, or anything that puts distance between you.

- **Pin down** works on a prone opponent in the clinch: pinned, they are at −3 defense and few actions work for them
  besides breaking free.
- **Submissions** (choke hold, arm bar) need you to pin them first. Each hit adds to the hold; after enough hits it
  **locks** ("locked in a hold they can't escape"): breaking free gets harder, and every turn the hold takes stamina,
  HP or both. A choke can make them pass out. The hold ends when the pin is released, when either of you goes down or
  out cold, or when they get away.
- **Getting up** in a clinch is a scramble against everyone holding you; outside a clinch, **get back up** just works.
- **Pull them off** frees someone else from a hold.

A fighter who goes down or out cold lets go of everyone and the clinch ends. That happens once: while they stay down
or out, you can **grab** them again and keep hold. From there you can pin them (so they can't just get up when they
come round), choke or lock them once they're pinned, hit them with the clinch blows, drag them along, or finish them
with a neck snap. Moves that need a standing target (a knee, a throw) still don't work on them. Someone already down
or out cold doesn't pass out or give in to a hold: it just keeps them locked.

You're free to walk away from a clinch with someone who can't act: moving off ends the clinch and the pin. Once they
can act again, the clinch holds you both as usual.

## Compulsion

Some dirty moves get into the target's head: **taunt** rattles them, **call them out** makes them come at you, **scare them off** makes them back away or run. A compelled fighter may only use the kind of action they were compelled to, against the
target they were sent after. If nothing of that kind is possible, they either act freely or lose the turn, as the
compulsion says. Each turn after the first they may shake it off with a roll (usually NRV), and some compulsions break
when they take a hard hit.

**Wanting to yield.** When a hit leaves someone at 30% of their HP or less, they roll d10 + NRV against 7 (9 the next
times). If they fail, they lose their nerve and want out: for three turns they may only break free, back off or run for
it, unless they steady themselves with another roll. Some fighters never yield (their sheet says so), and some holds
force the same check when they lock.

**Running for it** works only from an exit (on it or next to it), with nobody within reach. If it works, the fighter
leaves the fight.

## Down and dead

At 0 HP or below a fighter goes **down**: they drop what they hold, can't act, and are at −10 defense, so anyone hits
them, but they are still there. Each time someone goes down they get a permanent **wounded** stack: −1 to attack and
defense for the rest of the fight.

Below minus half their max HP (−15 for someone with 30 HP) they are **dead**: off the map (the body stays drawn where
they fell), untargetable, beyond help.

**Help them up** heals a downed ally 1d4 from next to them. Healed above 0, they are back on their feet, wounds and
all. A consumable in hand does more: **use what's in hand** on yourself, **use it on them** on someone next to you
(down or out cold too), a bandage for bleeding, painkillers for HP, smelling salts to wake someone
([Objects](objects.md#consumables)).

**Wounds** (knockdowns, and the `wounded` that comes with them) don't heal by themselves, not even in a night's sleep:
**patch them up** (`patch_up`: cost 2, from next to them, a WIT check against 8) or a first aid kit takes one off,
once per person between two full sleeps ("already patched up today").

**Unconscious** (choked out, knocked out by a huge blow) is like down with HP above 0: they wake by themselves after a
few turns, dazed, or sooner when hit hard or shaken awake.

## The map's own rules

Cells can cost more to walk into, be crossable but not stoppable (a table, a bar counter), block sight, and do
things: broken glass makes you bleed, a puddle may put you down and soaks you, burning oil sets you alight, a
fireplace burns whoever is shoved against it, a
hidden plate springs once. A big fighter feels a cell's effect when any of its cells is on it, once. [The map in play](map.md#moving) shows how to read them.
