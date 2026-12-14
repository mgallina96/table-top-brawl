## 1. The client and the provider

- [ ] 1.1 `uv add anthropic`; `src/fights/engine/llm.py`: the client (credentials from the environment), the model
      (`FIGHTS_NARRATOR_MODEL`, default `claude-haiku-5-5`), one call taking a cached system prompt and a user message
      (effort `low`, `max_tokens` 1024), the SDK's typed errors and the refusal / `max_tokens` stop reasons turned into
      reasons (no credentials, offline, rate limit, status error, refusal, cut off); no network at import
- [ ] 1.2 `src/fights/engine/narrator.py`: `Provider`, `Reply` (text or reason), `AnthropicProvider` over `llm.py`,
      `ScriptedProvider` (answers in order, records the requests, can answer a reason); the fixed system prompt;
      `check(text)` (strip, empty, over 900 characters, a digit, the word "turn")
- [ ] 1.3 `conftest.py`: a guard that fails a test constructing `AnthropicProvider`; the fight harness gives a
      `ScriptedProvider`
- [ ] 1.4 Tests (`tests/test_llm_narration.py`): "A line with a number", "A refusal", "No credentials", "The model's
      name" (the provider reads the variable; no request is sent: the client is stubbed)

## 2. The window and the request

- [ ] 2.1 `narrator.window(entries)`: the `act` / `upkeep` entries after the last `tell`'s `through`, the last 12 in
      detail and a count of the older ones; `through`
- [ ] 2.2 `narrator.request(...)`: the style, the fighters (name, kind, pronoun when the sheet has one), the map's name,
      the last three `tell` texts, each turn's summary (re-derived from the recorded entry as `web/replay.py` does;
      share the helper) and events JSON with ids replaced by names
- [ ] 2.3 `settings.narrator_style()`: the nearest `narrator.md` along the active chain, else ""
- [ ] 2.4 Tests: "A recap of several turns", "Nothing new", "A long fight", "The request's contents", "A child's style
      wins", "Inherited", "None" (fixture settings under `tests/fixtures/data/`)

## 3. The `tell` entry

- [ ] 3.1 `session.py`: the `tell` op (`text`, `through`, `model`) in `BOOKKEEPING` and `OPS` (a no-op on the state);
      `Session.tell(...)`; undo takes it back with the bookkeeping after the undone entry
- [ ] 3.2 `NarrationLog` writes a `tell` text under its round; the presenter shows recorded `tell` entries when a
      fight is resumed
- [ ] 3.3 The web replay viewer shows a `tell` entry's text at its place
- [ ] 3.4 Tests: "Resume shows the line", "The replay viewer", "Undo takes it back", "Replay is unchanged"

## 4. The key

- [ ] 4.1 `src/fights/present/fight/keys.py`: `l` "Narrate" in the turn group; the presenter's action: the window
      snapshot, the request built on the screen thread, the provider called in `in_worker("narrate", ...)`, one
      request at a time, the notices ("The narrator is still writing", "Nothing new to narrate", the dropped line, the
      provider's reason); a reply whose `through` is past the log's end is dropped
- [ ] 4.2 The narrator's colour in the log (and the decision on the big map's log strip, recorded in the design's Open
      Questions); the provider from the fight's context (`ctx.narrator`)
- [ ] 4.3 Tests (harness, not an app): "A line after one exchange", "A second press while it writes", "Turns played
      while it writes", "A reply after its turns were undone", "No credentials" (the fight goes on)

## 5. Content and docs

- [ ] 5.1 `data/settings/base/narrator.md` (neutral: plain, physical, unsentimental, injuries as the facts give them,
      never reuse an opening, a short sample passage marked as a sample) and `data/settings/modern-city/narrator.md`
      (noir, the city's bars and streets); content, so no test pins it
- [ ] 5.2 The manual: the fight page (the key, what it sends and to whom, credentials, the cost in plain words), the
      settings page (`narrator.md`); rerun `docs/manual/generate.py` (keys reference) and any screenshot that shows
      the keys list
- [ ] 5.3 `docs/dev/narration.md`: the narrator provider, the `tell` entry, the window; `docs/dev/architecture.md`'s
      module map: `llm.py`, `narrator.py`
- [ ] 5.4 `tests/select.py`'s `RULES`: the new modules map to `tests/test_llm_narration.py`

## 6. A look at the prose (manual, not a gate)

- [ ] 6.1 With real credentials, narrate a few fights on the shipped data (a ghoul's disembowel hit and crit, a neck
      snap the target survives, an acid splash with a spill, a three-turn recap) and note in the PR whether the model
      added any outcome the facts don't have; adjust the system prompt if it did
