## Context

Every turn's outcome is typed events; `narration.py` turns them into a `summary` (plain sentences, no digits, never
"turn": written for a narrator who knows nothing of the engine), a `beat` and the log's narration line. Actions now
carry words for the attempt (`narration`, `description`) and, optionally, for the landing (`narration_hit`,
`narration_crit`). A fight is a `Session`: `fight.state` plus the `fight.commands` log, whose bookkeeping entries
(`say`, `turn`) change nothing a replay computes. Presenters run slow work off the screen through `in_worker(name,
job, done)`, which both hosts provide. Settings are folders chained by `extends`; per-setting files such as
`lighting.json` are already read along the chain (`settings.lighting()`). The Textual front end is frozen; this
change is built on the presenters, so the web gets it and the TUI gets it for free until `v3-cutover` deletes it.

## Goals / Non-Goals

**Goals:** a key that asks Claude Haiku 5.5 for one passage about the turns since the last one; the model retelling
facts, never adding outcomes; the style per setting; recorded lines that replays never regenerate; graceful failure;
tests that never reach the network; a client module `llm-dialogue` can reuse.

**Non-Goals:** narration on every turn or at the fight's end (later, behind a setting, once the prose is judged);
LLM dialogue (`llm-dialogue`); narrating the world, peace mode or campaigns outside fights; a style per scenario,
world or fighter (the setting's file only); local models (the provider seam allows one later); streaming the text
into the log as it is written.

## Decisions

**The key is `l` ("Narrate"), in the fight screen's turn group.** `N` (the log) and `n` (add object) are taken; `l`
reads as "a line". Pressing it while a request is running does nothing but a notice ("The narrator is still
writing"). *Alternative:* a button only: the key is the program's way, and the keys reference lists it.

**The recap window is the turns since the last `tell`.** When `l` is pressed the presenter snapshots the window:
the `act` and `upkeep` entries after the last `tell` entry (the fight's start when there is none), at most the last
`RECAP_MAX` (60) of them (older ones are said to the model as "earlier exchanges that went untold"). Each is given by
its summary; only the last `DETAIL_MAX` (12) carry their events too, which keeps a big fight's round (one entry per
fighter: 17 to 20 in the grocery store) whole at a few thousand tokens. The prompt lets a crowd's recap group the
minor exchanges and keep every decisive one.
An empty window (nothing happened since) gives the notice "Nothing new to narrate" and no request. The `tell` entry
records `through`, the number of the last entry it covers, so the next window starts after it even though the line
itself is appended later (play goes on while the model writes). *Alternative:* the current round: rounds don't match
what the player just watched when the AI plays several turns.

**What the model is given.** A fixed system prompt (in `narrator.py`, the same for every setting, cached): it is the
narrator of a dice-driven brawl; it retells only what the facts say; it never adds a hit, a fall, an injury, a death
or an ending the facts don't have; the fight's end is never its to decide; no numbers, no game words ("turn", "HP",
"roll", "dice"), no lists or headings; one to three sentences for one exchange, at most a short paragraph (about
five sentences) for a recap; the voice samples in the style are never quoted. Then the setting's `narrator.md`, then
the request: the fighters (name, kind or creature, pronoun when the sheet has one), the map's name, the last
`CONTEXT_LINES` (3) recorded `tell` texts (so it doesn't repeat itself), and for each turn of the window its summary
and its events as JSON (`Outcome.to_json()` events, ids replaced by names). The summaries are re-derived from the
recorded entries the way the replay viewer does (`replay._outcome()`), so nothing new is stored per turn.
*Why events as well as summaries:* the summary is prose already; the events are the exact facts (who is bleeding,
who holds whom) the model must not contradict.

**The reply's checks.** The text is stripped; empty, over `LINE_MAX` (900 characters), containing a digit, or
containing "turn" as a word is refused: a notice ("The narrator's line didn't fit and was dropped"), a warning in the
program's log with the reason, nothing recorded. A refusal (`stop_reason: "refusal"`) or a reply cut off
(`max_tokens`) is treated the same way. *Why refuse instead of fixing:* a fixed-up line is no longer the model's,
and a retry doubles the cost of a rare case; the key can be pressed again.

**The `tell` entry.** `{"op": "tell", "text", "through", "model"}` appended to `fight.commands`, in `BOOKKEEPING`
(it changes no marks, no state). Replay applies it as a no-op on the state; the presenter shows it in the log in the
narrator's colour and `NarrationLog` adds it to `narration.txt` under its round. Undo already takes back the
bookkeeping entries after the undone one; a `tell` written after the undone turn goes with it (its words described
it), and the next window starts after the previous remaining `tell`. A fork copies it like any entry. The web replay
viewer shows a `tell` entry's text at its place. *Alternative:* a side file (`narration.json`): it would drift from
the log on undo and fork.

**The style file: `narrator.md`, nearest setting wins.** `settings.narrator_style()` returns the text of the nearest
`narrator.md` along the active setting's chain (the setting's own, else its parent's, ...), or "" when none has
one. Nearest-wins rather than concatenation: a child's tone usually replaces its parent's (noir over neutral), and
the rules every narrator follows are in the fixed system prompt, not in the files. `base` ships a neutral style
(plain, physical, unsentimental, the injuries told as the facts give them); `modern-city` a noir one. The editor
doesn't edit it (any text editor does); the manual's settings page documents it. *Alternative:* a key in
`setting.json`: a JSON string is a poor place for a paragraph and samples.

**The provider seam.** `narrator.py` defines `Provider` (`write(request) -> Reply`, where `Reply` is the text or a
reason it failed) with `AnthropicProvider` and, for tests, `ScriptedProvider` (returns the texts it was given, in
order, and records the requests). `llm.py` holds the client: `anthropic.Anthropic()` (credentials from the
environment: `ANTHROPIC_API_KEY` or an `ant auth login` profile), the model (`FIGHTS_NARRATOR_MODEL`, default
`claude-haiku-5-5`), `output_config.effort` `low` (a retelling needs no deliberation; it keeps the wait near a
second), `max_tokens` 1024, the system prompt with `cache_control`, and the SDK's typed errors turned into reasons
(no credentials: "no API key: run `ant auth login` or set ANTHROPIC_API_KEY"; connection error: "offline";
rate limit; any other status error with its message). The presenter gets its provider from the fight's context
(`ctx.narrator`, the Anthropic one unless a test or a flag gives another) and calls it in `in_worker("narrate", ...)`.
`conftest.py` installs a guard that fails a test constructing the Anthropic provider. *Why a seam:* the tests need
it, `llm-dialogue` reuses the client, and a local model could be a third provider.

**No sampling knobs.** Haiku 5.5 rejects non-default `temperature` and `top_p`; variety comes from the context (the
last lines given back) and the style's instruction not to repeat itself.

## Risks / Trade-offs

- [The model adds an outcome the facts don't have (a kill on a neck snap the target survived)] → the system prompt's
  rule, the events given as facts, the actions' words for the attempt (fixed on main) and their words for the landing;
  a manual check on the comparison fights before the change is archived (tasks).
- [Same-y prose over a long fight] → the last lines given back; the style's "never reuse an opening"; on demand, not
  every turn.
- [Violence softened] → the style says how graphic; the setting decides. Refusals are expected to be rare for a
  brawl; they fall back to a notice.
- [Cost] → on demand only, a small model, a cached system prompt; a recap is one request.
- [The request leaves the machine] → the fight's names and facts are sent to Anthropic only when the key is pressed;
  the manual says so.
- [A late reply after an undo] → the worker's result carries the window's `through`; a reply whose `through` is past
  the log's end (the turns were undone meanwhile) is dropped with a notice.

## Migration Plan

None: an old fight folder has no `tell` entries and reads as before; a folder with them opened by an older build
fails on the unknown op (acceptable: builds only move forward).

## Open Questions

- The narrator line's colour and whether it is shown in the big map's log strip. *Decided:* `TELL_STYLE`, italic
  `#ffc27a` (a lighter shade of the summary's orange), and shown in the strip in both its modes (it counts as a
  narrator's line, `NARRATOR_STYLES`).
- Whether the prose keeps outcomes straight (task 6.1) needs a look with real credentials; not done by the
  implementing session.

## What changed in practice

- **Finishers** (2026-12-15): a death an `act` caused is, with the setting's `finisher_chance` (percent, default
  40, `setting.json`, read on every press), named in the request as a finisher; the fixed prompt lets the model carry
  that killing blow through past the kill. The roll happens when the request is built (`random.random`, injectable)
  and isn't recorded: the passage is, so replays and undo never roll again.
- **Aftermath on demand** (2026-12-15, reshaped 2026-12-16): what is done to a body (a ghoul feeding) is something a fighter
  does in the story alone, asked for in `L`'s panel any number of times, finisher or not. Real actions on bodies were
  designed and dropped: the dead stay out of the game. What was done is in the `tell` entry, because the model sees only
  the last passages and an autopsy asked later must still show it. It needs its line: without one it says nothing.
- **Action, finisher, death** (2026-12-15): told after the death, a finisher was rage on a corpse. The action now
  leaves the victim broken but alive, the finisher is done to them living, and it is what kills them.
- **Room for the finisher** (2026-12-15): it shared its exchange's one to four sentences and came out hurried. It now
  has a paragraph of its own (six to ten sentences) on top of the other lengths; MAX_TOKENS is 4096 for it.
- **No seeded images** (2026-12-15): deaths kept ending on the eyes going to the ceiling or the lights and on help
  that isn't coming, and a ghoul smelled like "a cellar nobody opened": all three were examples in the prompts (the
  fixed one's "the last things they see", the style's "eyes looking for help that isn't coming", "a dying light" and
  its sample). The examples are gone; a death's last moment comes from the profile, the action and the place, and the
  fixed prompt names those stock images as banned.
- **The last finisher gets an autopsy** (2026-12-16): with `l`, a rolled finisher after which no enemy of the killer's can
  act has an autopsy; `L` still starts unticked. It is a guess about the prose only: the
  program still never ends a fight, and the model isn't told it is over.
- **Autopsy on demand** (2026-12-16): a tick in `L`'s panel, for a last paragraph on the body alone, the most
  detailed of the passage. It isn't part of a finisher (a plain death has one too), so it is the request's own
  `autopsies`, with every wound of the fight. The fixed prompt lifts the style's limits on detail for it.
  It describes how the wounds look in plain words, not their anatomy: technical terms read as a report. MAX_TOKENS is
  8192 for it.
- **The model isn't told "autopsy"** (2026-12-18): the word made it write as a coroner hours later (dried blood, a cold
  body). It is asked for a "close look", as of now, with every wound fresh. The player still reads "Autopsy".
- **Questions about an autopsy** (2026-12-18): an answer is kept beside the autopsy, never merged into its text, so what
  was told stays as it was and a retry drops only its own answers. The narrator is given the answers with the passage:
  a detail settled by one holds in the passages after it.
- **Picking the turn (`L`)** (2026-12-16): `L`'s panel lists the turns, so one from before can be told by itself.
  Its `tell` has a `first` and is a side note: the next `l` still covers the untold turns around it, and gives it as
  already told so the order of things holds. The list is read from the entries, never replayed, so it opens at once.
- **Choosing the finisher (`L`)** (2026-12-15): for testing, `L` asks each kill's finisher and
  passes them as `request(choices=...)`, skipping the rolls.
- **Numbers aren't refused** (2026-12-15): the digit check was meant for the game's numbers, but a profile's
  "178 cm" is the story's. The prompt keeps the game's numbers out (what the dice or rules count) and allows the
  story's; a slip is fixed by a retry (`l` again), not a drop. Only an empty reply is refused.
- **Who they are** (2026-12-15): the model knew only names, kinds and pronouns. It now gets a profile per
  fighter (`narrator.fighter()`): a person's tier and style, notes, `initiative_reason` and stat `reasons` (labelled
  in words), a creature's description and notes, one entry for every spawn of a template (`grouped()`). With the
  style and the place it is the request's `context()`, a second cached system block; the rest is `message()`. Tags
  are left out: so far they only say what the pronoun says.
- **Sonnet, not Haiku** (2026-12-15): Haiku 5.5 never carried out a finisher idea like "splits the target in
  half" and kept its invented finishers mild, whatever the prompt said; Sonnet 5.5 did it at once and writes better
  paragraphs. The default is `claude-sonnet-5-5` (about a cent a passage, a few seconds), MAX_TOKENS 2048 for a
  crowd's recap; `FIGHTS_NARRATOR_MODEL` still picks Haiku. An invented finisher is now a distinct act on the body
  (feeding, stamping, a throat opened), not the killing blow going on.
- **The place and the wording** (2026-12-15): the model invented a new place on each retry (sand, sawdust, a
  bar) from the name "Arena" alone; it now gets the map's `description` and the features and objects within `NEAR`
  (4) cells of the fighters, and is told to keep to the place. It also copied the moves' descriptions: the summaries
  are now facts, not wording. A finisher idea keeps what it does to the body; only how it's told varies.
- **Finisher ideas** (2026-12-15): actions, sheets and creatures may carry `finishers` ({text, chance}); the killing
  action's and the killer's are pooled, scaled to leave at least `FREE_MIN` (20%) for none, and one is picked by a
  second roll. The model is told to keep its gist and vary it; with none it invents one.

- **The provider is the fight's `narrator` attribute, not `ctx.narrator`.** The presenter context has no narrator
  slot and the Textual host runs the same `FightLogic`: `FightLogic.narrator` (None: `narrator.default_provider()`,
  Claude, made at the first `l`) is set by whoever builds the fight; the fight harness sets a `ScriptedProvider`.
- **The conftest guard** fails a test that calls `narrator.default_provider()` or `llm.sdk_client()` (the real SDK
  client) rather than any construction of `AnthropicProvider`, so the provider itself is tested over a stub client
  (`llm.Client(make=...)`), as task 1.4 asks.
- **Undo keeps the lines of turns that stay.** The screen writes a `tell` after the next turn's `begin` entry, so
  rewinding to that entry would also take back a line about the turn before it (which stays). `Session.undo_turn()`
  writes such a `tell` (its `through` still in the log) again after the rewind; `Undone.says()` doesn't list it, so
  narration.txt keeps it. A `tell` covering the undone turn goes, as designed.
- **The style is in the user message**, before the fighters, so the system prompt (the fixed rules) is the same for
  every setting and is what is cached.
- **A notice on the press** ("The narrator is writing") besides the ones the spec names; the drop reasons go to
  Python's `logging` (the program's log), not the fight log.
- **"turn" isn't refused** (2026-12-14): it was, as the bare word, but "she tries to turn around" is prose; the
  fixed prompt keeps the game's sense out ("this turn", "on her turn"), and only a digit is refused.
- **Resume** writes every recorded line into the log pane at the start, after the scenario's intro.
- The SDK (anthropic 2.20) carries its own HTTP layer, `httpx2`; a test building an SDK error uses it.
- **A panel of its own** (2026-12-17): passages mixed with the rolls made both hard to read, on lines as wide as the
  screen. They are read from the command log, beside the fight (`V`), in the story's order. Rewritten and taken back ones
  are kept as `shelved` entries rather than flagged `tell`s, so nothing that reads `tell`s has to skip them.
- **Hiding by hand** (2026-12-17): a `hidden` key on the entry, not a `tell` turned into a `shelved`: the turns stay told,
  so `l` goes on from them instead of telling them again, and restoring needs no place to put the line back in.
- **The model in `data/settings.json`** (2026-12-17): the environment variable stays, as an override for one run. The
  choice in `L` lasts for the fight and writes no file: it is for trying models.
- **Autopsies by a mark** (2026-12-17): the panel and the roster need to know where one starts, and "the last paragraph"
  fails as soon as the model breaks it in two.
