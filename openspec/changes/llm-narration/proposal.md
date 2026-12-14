## Why

The narrator's lines are exact but plain: one template per fact, the same words every fight. A small language model
(Claude Haiku 5.5) can turn the same facts into prose with a voice, cheaply (well under a cent a line) and without
touching the rules, because the summary was built for a narrator who knows nothing of the engine. Starting on demand
(one key, one line) keeps it cheap, keeps play fast and lets us judge the prose before anything runs on every turn.

## What Changes

- **A key on the fight screen asks the narrator for a line** (`N`, "Narrate"): the model writes one short passage about
  the turns since the last narrated line (the fight's start for the first), so pressing it after several turns gives
  a recap of them. Play goes on while it writes; the line arrives in the log, in the narrator's colour, and in the
  fight folder's `narration.txt`.
- **The model only retells.** It gets each turn's summary and typed events, the fighters' names and kinds, the map's
  name and the last few narrated lines, under a fixed instruction: say what the facts say, invent no outcome, never
  end the fight, no numbers. A reply that is empty, too long or has a digit is refused and nothing is recorded.
- **The style lives in the setting.** An optional `narrator.md` in a setting's folder (free text: tone, vocabulary,
  how graphic, a sample passage or two to be imitated, never quoted) is read along the `extends` chain, the nearest
  setting's file winning; `base` ships a neutral one, `modern-city` a noir one.
- **Lines are recorded, never regenerated.** A narrated line is a bookkeeping entry in `fight.commands` (`op: "tell"`,
  its text, the entry it covers through, the model): a replay, a resume, a fork and the web replay viewer show the
  recorded text and never call the model; undoing a turn takes back the lines written after it, as it does `say`
  entries.
- **No network, no failure.** Without credentials (`ant auth login` or `ANTHROPIC_API_KEY`), offline, on an API error
  or a refusal, the key shows a notice saying why and records nothing; the fight is never blocked or changed.
- **A provider seam.** The model is reached through a narrator provider (the Anthropic one; a scripted one for tests,
  which never touch the network), with the client in an engine module that `llm-dialogue` can reuse later. The model
  is Claude Haiku 5.5 by default, `FIGHTS_NARRATOR_MODEL` names another.
- New dependency: the `anthropic` package.

## Capabilities

### New Capabilities

- `llm-narration`: the on-demand narrator: the key and its recap window, what the model is given and what it must
  not do, the reply's checks, the `tell` entry (recording, replay, undo), the setting's `narrator.md`, the provider
  and its fallbacks.

### Modified Capabilities

<!-- none: the key, the log line and the new entry are specified in llm-narration -->

## Impact

- New: `src/fights/engine/llm.py` (the client and its errors, shared later by dialogue), `src/fights/engine/narrator.py`
  (the prompt, the recap window, the checks, the providers); `data/settings/base/narrator.md`,
  `data/settings/modern-city/narrator.md`.
- Changed: `src/fights/engine/session.py` (the `tell` op as bookkeeping), `src/fights/engine/settings.py` (reading
  `narrator.md` along the chain), the fight presenter and its keys (`src/fights/present/fight/`), the narration log,
  the web replay viewer (`src/fights/web/replay.py`), `pyproject.toml` (`anthropic`).
- Docs: the manual's fight page (the key, credentials, cost), the settings page (`narrator.md`), regenerated keys
  reference; `docs/dev/narration.md` (the narrator provider and the `tell` entry).
- Unchanged: the rules, `resolve()`, the summary and its golden tests, the AI and its snapshots.
