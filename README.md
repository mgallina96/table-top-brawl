# resolve.py

Standalone, stdlib only (Python 3.10+). Works on `<char_name>.json` sheets made by the `brawl-character` skill.

Keep `common_actions.json` next to `resolve.py` (or pass `--common PATH` before the command). Every character can use that pool plus the peculiar actions in their own sheet; if a sheet action has a common id, the sheet's version wins for that character. Edit the pool to add or change moves for everyone, and copy it into the skill's `references/` so new sheets don't duplicate it.

```bash
python resolve.py range marta_ferri.json dario.json striking      # set starting distance (default: apart)
python resolve.py options marta_ferri.json dario.json --env wall  # what Marta can do now, and why not the rest
python resolve.py act marta_ferri.json rugby_tackle dario.json     # resolve, update both files, print outcome JSON
python resolve.py act dario.json pick_up --object '{"name":"beer bottle","tags":["light","swingable","throwable","breakable"]}'
python resolve.py initiative marta_ferri.json dario.json          # d10 + initiative each, prints turn order
python resolve.py status marta_ferri.json dario.json
python resolve.py reset marta_ferri.json dario.json                # back to starting_status
```

`act` options: `--env wall,blinding` (scene features this action may need), `--seed N`, `--dry-run` (no save), `--force` (skip legality checks).
Exit code 1 + `{"error", "reason"}` when the action isn't allowed; files are untouched.

One `act` = the attacker's turn: guard/brace cleared and +1 stamina at the start; timers and bleeding at the end.

Outcome JSON: `source` (common/character), `beat` (one factual sentence for the narrator), `result` (hit/miss/crit/auto), rolls, `margin`, `damage`,
`target_conditions`, `actor_conditions`, `flags`, `nerve_check`, `actor_state`, `target_state` (with `hp_band` / `stamina_band`).
Flags to act on: `<name>:down`, `<name>:wants_to_yield`, `<name>:submission_locked`, `knockdown`. Ending the fight is up to you.

Import use: `from resolve import load, save, why_not, resolve` to drive it from your own loop.
