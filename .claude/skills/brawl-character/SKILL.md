---
name: "brawl-character"
description: Turn a character profile into a brawl/fight character sheet (char_name.json) — D&D-style stats with reasons, a tier, a fighting style, initiative, the character's own peculiar actions tied to who they are (on top of a common pool every fighter shares), and a starting status — ready for the separate dice resolver (src/fights/engine/resolve.py). Use this skill whenever the user wants fight stats, combat stats, a fighter sheet, brawl actions or signature moves for a character, or wants to prepare characters for a fight, scuffle or bar brawl, even if they only paste a profile and say "make them fight-ready".
---

# Brawl Character

You create one JSON sheet per character. You don't run or narrate fights: the user resolves actions with `src/fights/engine/resolve.py` (`uv run fights-resolve`, a separate program that rolls dice and keeps each fight's state, everyone's current status, in that fight's own folder, never in the sheet) and narrates with their own model. So the sheet must be valid for that script; `scripts/build_character.py` checks it.

## Workflow

1. **Read the profile** (any text; profiles from the `character-profile` skill work well). One sheet per character; handle several in one go if asked.
2. **Decide tier, stats, style** with the rubric below, writing a reason for each stat.
3. **Choose actions** (see "Actions"). Read every file in `references/common_actions/` (all `.json` files, subfolders included; each has an `actions` list) and `references/action_schema.md` before writing any action.
4. **Write a draft** to `/home/claude/<slug>_draft.json` and build:
   ```bash
   python scripts/build_character.py /home/claude/<slug>_draft.json --out-dir /mnt/user-data/outputs
   ```
   Fix every ERROR and rerun. Treat warnings seriously: a stat rebalance or a "looks strong" warning means your draft needs changing, not accepting.
5. **Deliver** the `<char_name>.json` file(s). In chat: tier, style, stats and initiative in one line, and each peculiar action in one line. Nothing else.

The user drops the file into a setting's fighters folder, `data/settings/<setting>/fighters/` (today's city: `data/settings/modern-city/fighters/`), where it loads under any file name and the command lines find it by the character's name (`uv run fight "Aida Grassi" ...`). The project names its sheets `<uuid4>.json`; `uv run fights-uuid-names` gives a dropped file such a name (and fixes any links to it). So refer to a delivered sheet by the character's name, not its file name.

When updating an existing sheet (new peculiar move, changed stats after story events), edit the file's fields into a draft and rebuild. The sheet holds no fight state, so rebuilding never touches an ongoing fight (each fight keeps its own `fight.state`).

## Stats rubric

**Tier** = stat budget, because people aren't equal in a fight:

| tier | budget | who |
|---|---|---|
| frail | 24 | elderly, ill, very small, never active |
| average | 30 | ordinary adult, no fighting background |
| fit | 33 | physical job or sport, occasional scuffles |
| trained | 36 | boxer, wrestler, bouncer, soldier, years of martial arts |
| elite | 40 | professional fighter at their peak |

Stats are integers 1–10 summing exactly to the budget (5 = average adult, 8 = trained, 10 = world-class):
STR power · AGI speed/dodging · END stamina/pain tolerance (sets HP and stamina) · TEC real fighting skill · WIT reading people, improvising, dirty tricks · NRV composure (low = gives up sooner).

Base each value on evidence: job, sport, age, build, injuries, temperament, history. No evidence means 4–6. Age and injuries cut both ways: a 70-year-old ex-boxer keeps TEC and loses END and AGI.

**Style**: `brawler`, `grappler`, `dodger`, `trickster` or `tank`. It's a label for the user's narrator and for choosing actions.

**Initiative** (who reacts first) is computed by the builder as (2×AGI + WIT) // 3. Set `initiative_adjust` (−2..2) with an `initiative_reason` only when the profile clearly justifies it: hair-trigger temper, military or security reflexes, or the opposite (hesitant, conflict-avoidant, slow to realize a fight is starting). It isn't part of the stat budget.

**willing_to_yield**: `false` only for characters who would never give up (pride, desperation, rage).

**side** and **lethality** (optional): `side` is the team the character usually fights on (any name: `"bar staff"`, `"cops"`); same side = allies for the fight screen's AI. `lethality` is how far they go when the AI plays them: `unconscious`, `down` (default, leave it out) or `dead` (only for someone who would really kill). Both can be changed for one fight.

**ai_style** (optional): how the AI plays the character, when it should differ from `style` (one of the same five: brawler, grappler, dodger, trickster, tank). The AI leans its picks towards the style (a grappler towards holds, a dodger away from risks); leave it out to play the `style`.

**pronoun** (optional, but give one): `he`, `she`, `it` or `they`, what the narrator calls them. Take it from the profile; when the profile doesn't say, ask rather than guess from the name. Put it right after `name`.

**finishers** (optional): finisher ideas for the prose narrator when this character kills someone, `[{"text": "...", "chance": percent}]`, the text a clause of how they end a victim their action has already broken, in their own way ("drags them close and finishes it with a headbutt"). Only for characters with a signature way of ending things; the narrator varies it and often invents its own. The same field fits a peculiar action that kills. An entry can name one of the setting's common finishers instead (`{"id": "last_breath"}`, `common/finishers/`), which then needn't fit the character's tags.

**tags** (optional): a list of snake_case words for what the character *is* that some actions care about, e.g. `["cop", "armored"]` or `["priest"]`. Actions ask for them with `requires.self_tags` / `target_tags` (all of them) or `self_tags_any` / `target_tags_any` (one of them). Add a tag only when an action, theirs or someone else's, uses it, and reuse the words already used by other sheets and creatures.

**size** (optional): `small`, `medium` (the default: leave it out), `large` or `huge`. It is the room they take on the map (large 2×2 cells, huge 3×3), and nobody smaller can throw, drag, push, pin or hold them. Almost every person is medium: give `small` to a child-sized character or an animal, `large` only to someone truly giant. Never put a size in `tags`. Actions can ask for sizes with `requires.self_size` / `target_size` (`{"min": "large"}`) and `target_vs_self` (`smaller`, `not_larger`, `same`, `not_smaller`, `larger`).

**traits** (optional): passive reactions the character has to what happens around them, not actions they choose: when someone dies (`"on": "died"`) or goes down without dying (`"down"`: down, out cold, or wanting to yield) within `within` cells (default 5), the character gets a condition. Each is `{"id", "name", "description", "on", "who", "within", "gives": {"cond", "turns"}, "text"}`; `who` filters whom it must happen to (`side`: `ally`, `foe` or `any`; `tags` (any of), `not_tags` (none of), `creature_type`), and `text` is the narrator's words after their name (no digits). E.g. a bodyguard who loses heart when the boss falls: `{"id": "boss_down", "name": "boss down", "description": "loses heart when the boss is killed", "on": "died", "who": {"tags": ["boss"], "side": "ally"}, "gives": {"cond": "demoralized"}}`. The conditions made for them are `bloodlust` (+3 attack, +1 defense, 3 turns) and `demoralized` (−2 attack, 3 turns). Give one only when the profile clearly has such a reflex; most people have none.

**blood** (optional): the colour of the blood they leave on the map's floor, `"#rrggbb"`; leave it out for ordinary red blood. Set it for someone whose blood isn't (an alien's green, a robot's black oil `"#0a0a0a"`). Only drawn: it changes no rule.

**gore** (optional): what they are made of, as the browser draws them with gore on: `"ichor"` (an insect's or an alien's green), `"oil"` (a machine: lumps are bolts), `"bone"` (a skeleton: chips, no blood) or `"ash"` (a shade, a burnt thing); leave it out for plain `"blood"`. Only drawn: it changes no rule.

**creature_type**: leave it out for people (`humanoid`). Set `"creature_type": "beast"` for an individual animal with a profile of its own (someone's dog); it then loses the common hand, object and speech moves, so give it its own (bite, pounce). Generic, repeatable creatures (a wolf, a pack of them) don't need a sheet: they are templates in the repo's `data/settings/base/common/creatures/` folder, spawned per fight.

## Actions

Every character can always use the common pool in `references/common_actions/` (punches, kicks, clinch work, takedowns, pins, shoves, dirty tricks, improvised objects, guarding, getting up...). The resolver owns that pool and checks whether stats, status, range and scene allow each move. **Never copy common actions into the sheet.**

The sheet holds only the character's **peculiar actions**: 1–5 moves that only this person would do, drawn from their life, job, body or temperament (a nurse's pressure-point grip, a mechanic swinging the wrench he always carries, a chef flinging hot oil, a rugby player's low tackle). Read the common pool first so each peculiar action adds something the pool doesn't, rather than renaming a common move.

- Each needs a unique snake_case `id` (not a common id) and a one-sentence `description` of how *this* character does it.
- The narrator's line shows the `description` in parentheses after the action's name, so keep it to 100 characters. When it has to be longer, add a short `narration` (100 characters or less): the narrator's line shows that instead. The lint warns about longer ones. The line shows it whether the move lands or misses, so describe the attempt ("drives a heel down at their instep"), never the result ("crushes their foot", "and they go down").
- Build them only from the step types and fields and the fixed condition list (`references/action_schema.md`), and balance them with its guide.
- Use `requires.min_stat` when a move needs real ability (a judo throw needs TEC).
- Healing and downed-target moves are allowed when they fit the person (a nurse's first aid, a medic's stabilize, a gloating bully's kick at a man on the ground): use a `heal` step and `requires.target_has: ["down"]`. Fighters who are down (HP ≤ 0) stay targetable until dead (HP below −max_hp/2). The common pool already has `help` (1d4), so a peculiar heal must add something (a better heal for more stamina, an extra effect, a stat gate such as `min_stat` TEC) rather than rename it.
- If the character always carries something usable (a cane, keys, a lighter), set `starting_holding`: the name of an object in `references/common_objects/` (every `.json` file there, subfolders included) if one fits (`"baseball bat"`), otherwise `{"name": "...", "tags": [...]}`. For a weapon or heavy tool also give `requires` (stats to handle it), `damage` and `damage_stat` as described in the Objects section of `references/action_schema.md` (a nurse's scalpel is light and sharp, a smith's hammer needs STR).
- What they carry besides (a bandage, a spare knife, a flask) goes in `starting_pack`: a list of common object names or objects, as for `starting_holding`. The pack holds 2 × STR + 2 of weight (an object's `weight`, else light 1, heavy 8, else 1 + its STR requirement, at least 2) and nothing `bulky` (a chair, a pool cue); the builder refuses more. The fighter draws from it (`draw`), puts things away (`stow`) and uses a consumable from it (`use_packed`) with common actions. Leave it out when they carry nothing.
- What they wear (a motorcycle helmet, a leather jacket, brass knuckles) goes in `starting_worn`: common equipment by name or objects tagged `equipment` with a `wear` (its `slot` head, body, hands, feet or accessory, and any of `stats`, `resistant` (damage types it halves), `mods`, `immune` (conditions and damage types), `resist`). One piece per slot, two accessories; worn pieces weigh in the pack's load with the pack. They put pieces on and off with `wear` and `take_off`. Leave it out when they wear nothing.

## Draft format

```json
{
  "name": "Marta Ferri",
  "tier": "fit",
  "style": "grappler",
  "willing_to_yield": false,
  "reasons": {"STR": "lifts boxes daily, rugby", "AGI": "heavy build", "END": "rugby conditioning",
              "TEC": "no formal training", "WIT": "impulsive", "NRV": "short temper"},
  "stats": {"STR": 8, "AGI": 5, "END": 7, "TEC": 4, "WIT": 5, "NRV": 4},
  "initiative_adjust": 1,
  "initiative_reason": "short temper: she swings before anyone else has decided to",
  "notes": "optional free text for the narrator",
  "starting_holding": null,
  "actions": [
    {"id": "rugby_tackle", "name": "rugby tackle",
     "description": "drops her shoulder low and drives through the hips like at Sunday matches",
     "category": "grapple", "target": "opponent", "range": ["apart", "striking"], "cost": 4,
     "roll": {"attack": "STR", "defense": "STR|AGI"},
     "requires": {"target_not": ["prone"]},
     "before": [{"step": "close_in"}],
     "on_hit": [{"step": "damage", "dice": "1d6", "stat": "STR"}, {"step": "clinch"},
                {"step": "condition", "cond": "prone"}],
     "on_miss": [{"step": "condition", "on": "self", "cond": "off_balance"}]}
  ]
}
```

An action is action-level fields, a `roll` (none: it just works), `requires`, and lists of effect **steps** (`before`, `always`, `on_hit`, `on_crit`, `on_miss`); the step types and their fields are in `references/action_schema.md`. A draft written the old way (`"attack"`, `"damage"`, `"on_hit": ["prone"]`, `"set_range": "clinch"`) still builds: the builder converts it.

The builder outputs the same data plus `schema_version` (2), normalized `stats`, `initiative` and `starting_status` (hp, max_hp, stamina, max_stamina, conditions, holding, low_hp_checked, `pack` when the draft has a `starting_pack` and `worn` when it has a `starting_worn`: no range, pin or hold, which the fight keeps as grapples of its own state). There is no `current_status`: the sheet is only the character's definition, and each fight keeps everyone's current status in its own folder (`fight.state`), starting from `starting_status`.
