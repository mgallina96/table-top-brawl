# llm-narration Specification

## Purpose
On demand, a language model retells a fight's turns as prose, from the engine's facts alone. The player chooses when, and
can pick the turns, the finishers, an aftermath and an autopsy; passages are recorded with the fight and read in the
narration panel, and nothing the model writes changes the fight.
## Requirements
### Requirement: Narrate on demand

The fight screen SHALL have a key, `N` ("Narrate"), that opens the chooser ("Picking the turn"), whose Narrate button, focused as it opens, SHALL ask the
narrator provider for one passage, by default about the turns of the recap window, off the screen (the fight goes on while it writes). When the passage arrives and passes the
checks, it SHALL be recorded as a `tell` entry and shown in the narration panel, never in the log or the big map's strip. Pressing Narrate
while a request is running SHALL only show the notice "The narrator is still writing".

#### Scenario: A line after one exchange

- **WHEN** A jabs B and the player presses `N` and Enter, the scripted provider answering "A snaps a jab into B's face."
- **THEN** the narration panel opens on "A snaps a jab into B's face." under "Turn 1" with the focus left where it was,
  the log has none of it, and `fight.commands` ends with a `tell` entry of that text

#### Scenario: A second press while it writes

- **WHEN** the player presses `N` and Enter twice before the first request is done
- **THEN** one request is made and the notice "The narrator is still writing" is shown

### Requirement: The recap window

The window SHALL be the `act` and `upkeep` entries after the last `tell` entry's `through` (the fight's start when
there is none), at most the last 60; older ones SHALL be given to the model only as "earlier exchanges that
went untold". Every turn of the window SHALL be given by its summary; only the last 12 SHALL also carry their
events. A `tell` entry SHALL record `through`, the number of the last entry its window covers. An empty window SHALL
be a retry of the last `tell` when there is one: the turns it covered asked again, its own text left out of the story
so far, and the new line SHALL replace its text in place (same `through`, the command log rewritten, narration.txt
changed), the old one being shelved (see "The narration panel"). A retry whose
line was taken back meanwhile SHALL be dropped with a notice. With no `tell` at all, an empty window SHALL show the
notice "Nothing new to narrate" and make no request. Each finisher asked for SHALL be noted with its passage,
in the `tell` entry's `notes` and in the panel: "Finisher asked: A kills B with jab, the idea "..."", or "no idea: the narrator
invents it".

A fighter edited by hand (an `edited` entry) SHALL start the story afresh: the turns played before the last one, and
the passages told of them, are given to the model neither as turns nor as the story so far.

#### Scenario: A fresh start after an edit

- **WHEN** a turn is told, another is played, a fighter is edited by hand, a third turn is played and the player presses `N` and Enter
- **THEN** the request carries the third turn only, how the fighters stand after the edit, and no earlier passage

#### Scenario: A recap of several turns

- **WHEN** three turns are played after a `tell` and the player presses `N` and Enter
- **THEN** the request carries those three turns' summaries and events, and the new `tell` entry's `through` is the
  third turn's entry number

#### Scenario: Turns played while it writes

- **WHEN** the player presses `N` and Enter, a turn is played before the reply arrives, and the player presses `N` and Enter again after
  it
- **THEN** the first `tell` covers through the turn before the press, and the second request carries only the turn
  played meanwhile

#### Scenario: Nothing new

- **WHEN** the player presses `N` and Enter before anything was played or told
- **THEN** the notice "Nothing new to narrate" is shown and no request is made

#### Scenario: A retry

- **WHEN** the player presses `N` and Enter right after a line was recorded
- **THEN** the same turns are asked again without that line in the story so far, and the new line replaces it in the
  command log and narration.txt, the old one being shelved

#### Scenario: The finisher noted

- **WHEN** a passage arrives whose request asked for a finisher
- **THEN** the passage notes who kills whom with what, and the idea given or that none was

#### Scenario: A long fight

- **WHEN** fifteen turns are played and the player presses `N` and Enter
- **THEN** the request carries all fifteen turns' summaries, the last twelve with their events and the first three
  without, and says nothing of earlier exchanges

#### Scenario: A very long silence

- **WHEN** more turns than the window holds are played without a line and the player presses `N` and Enter
- **THEN** the request carries the latest ones and says that earlier exchanges went untold

### Requirement: What the narrator is given

A request SHALL carry: the fixed system prompt (retell only what the facts say; never add a hit, a fall, an injury,
a death or an ending, while how it looks (the wounds, the bodies, the decisive moments) is told in full; no numbers
and no game words; one to four sentences for one exchange, a paragraph of about eight for a few, up to two or three paragraphs for
many, where every decisive moment (a death, someone going down, out cold, pinned or giving up, a perfectly placed
blow) is kept and told in full and the rest is grouped as the fight around them; a finisher has a full paragraph
of its own, as long as its pace asks, on top of those lengths; a death stays with the one dying, told as it was dealt
(below), by the one or two reactions that say the most and never by a list of all a dying body can do; the
style's samples are never quoted), the setting's style (`narrator.md`), the fighters (name, kind,
pronoun when known, and who they are: a creature's description and notes, said once for all the spawn of one
creature; a person's tier and style, notes, `initiative_reason` and stat `reasons` in words), sent with the style and
the place as a second cached system block since they stay the same through a fight, the map's name and `description` (optional text of the map), the names of the map's
features and of the objects on the ground within four cells of a fighter (before the window or now; unrevealed traps
shown as floor), the last three recorded `tell` texts (given as the story so far, to go on from), how each fighter
stands before the window's first turn (dead, else how hurt and their conditions, in words), and for each turn of the window its summary
and its events with ids replaced by names. The summaries SHALL be derived from the recorded entries; nothing new SHALL
be stored per turn.

#### Scenario: Who they are

- **WHEN** a person has a tier, a style, notes, an initiative reason and stat reasons
- **THEN** the request's context carries them in words, and the message does not

#### Scenario: A pack

- **WHEN** two ghouls of one template and a person are in the fight
- **THEN** the ghouls share one entry with the description said once, and the person has their own

#### Scenario: The place

- **WHEN** the map has a description, a shelf next to the fighters and a freezer far from them
- **THEN** the request carries the description and the shelf, and not the freezer

#### Scenario: Where things stand

- **WHEN** B was knocked down and is bleeding before the window's first turn, and A is unhurt
- **THEN** the request says "A is unhurt" and that B is down, on the ground and bleeding, before the exchanges

#### Scenario: The request's contents

- **WHEN** the player presses `N` and Enter after a `tell` "Opening line." and a turn where A knocks B down
- **THEN** the scripted provider's request has the style text, A and B by name, "Opening line." among the last lines,
  the turn's summary, and a knockdown event naming B (no fighter id)

### Requirement: Where the blows are aimed

What the player said of where a blow is aimed SHALL reach the narrator with the turn's summary, and with an autopsy's
list of what the body took; the fixed prompt SHALL ask for a landing blow to land there and nowhere else.

#### Scenario: A blow aimed

- **WHEN** A lands a jab aimed at the jaw on B, then the turn and an autopsy of B are asked
- **THEN** both the exchange and the autopsy's list have "aimed at the jaw"

### Requirement: The reply's checks

A reply SHALL be stripped of surrounding whitespace. A reply that is empty, a refusal or a reply cut off by the
token limit SHALL record nothing and show
the notice "The narrator's line didn't fit and was dropped", the reason going to the program's log.

#### Scenario: A line with a number

- **WHEN** the scripted provider answers "She is 178 cm of bad news."
- **THEN** it is recorded: the prompt keeps the game's numbers out, nothing refuses a number

#### Scenario: A refusal

- **WHEN** the provider reports a refusal
- **THEN** nothing is recorded and the notice is shown

### Requirement: Recorded, never regenerated

A `tell` entry (`op`, `text`, `through`, `model`) SHALL be a bookkeeping entry: it SHALL change no state and no
marks. Resuming a fight, replaying it (the web replay viewer included) and forking it SHALL show the recorded text and
SHALL NOT call a provider. The line SHALL also be written to the fight folder's `narration.txt` under its round.
Undoing a turn SHALL take back the `tell` entries about it, shelving them. A reply whose `through` is past the log's end
when it arrives (its turns were undone meanwhile) SHALL be dropped with a notice.

#### Scenario: Undo keeps an older turn's line

- **WHEN** two turns are played, the first is told alone with `N`, and the player undoes the second
- **THEN** the line stays in the command log, narration.txt and the panel, and the second turn's own line goes

#### Scenario: Resume shows the line

- **WHEN** a fight with a `tell` entry is closed and resumed
- **THEN** the narration panel shows the recorded line and no provider is asked

#### Scenario: The replay viewer

- **WHEN** the web replay viewer plays a fight folder with a `tell` entry
- **THEN** the line appears at its place in the replay's log

#### Scenario: Undo takes it back

- **WHEN** a turn is played, `N` and Enter record a line, and the player undoes
- **THEN** both the turn and the `tell` entry are gone (the line shelved), and the next press narrates from the previous `tell`

#### Scenario: A reply after its turns were undone

- **WHEN** the player presses `N` and Enter and undoes the turn before the reply arrives
- **THEN** the reply is dropped with a notice and nothing is recorded

#### Scenario: Replay is unchanged

- **WHEN** a fight's state is rebuilt from its `fight.commands` with and without its `tell` entries
- **THEN** the two states are equal

### Requirement: The setting's style

A setting MAY hold a `narrator.md` (free text). The style SHALL be the nearest `narrator.md` along the active
setting's `extends` chain (its own, else its parent's, and so on), or empty when none has one.

#### Scenario: A child's style wins

- **WHEN** the active setting and its parent both have a `narrator.md`
- **THEN** the request carries the child's text only

#### Scenario: Inherited

- **WHEN** only the parent has a `narrator.md`
- **THEN** the request carries the parent's text

#### Scenario: None

- **WHEN** no setting in the chain has one
- **THEN** the request carries no style and is still made

### Requirement: Finishers

Each death in the window that an `act` entry's actor caused SHALL be made a finisher with the setting's chance: the
request names it (killer, victim, action) and the fixed prompt has the model tell it in this order: the action
lands and leaves the victim broken but alive, the killer does one more act that fits them and the action, and the
victim dies of it; it adds no exchange and changes no outcome. A death
with no killer (an `upkeep`: bleeding out, burning) SHALL never be one. The chance SHALL be `finisher_chance` (a
percent, 0 to 100) of the nearest `setting.json` along the active chain that names one, else 40, read on every press.
The roll is made when the request is built and is not recorded; the passage is.
A finisher left to that chance that ends the fight (when the next turn begins, no enemy of the killer's can act, fixtures aside)
SHALL have an autopsy without being asked; with several, the last one only.

#### Scenario: The finisher that ends the fight

- **WHEN** A kills B with C, another enemy, still standing, then kills C, both made finishers
- **THEN** only C's has the autopsy, on a retry too; an ally of A's left standing changes nothing, and
  a kill not made a finisher has none

#### Scenario: A finisher

- **WHEN** A kills B with a jab and the chance is 100
- **THEN** the request names A killing B with the jab as a finisher

#### Scenario: The chance

- **WHEN** the roll falls under the chance
- **THEN** the death is a finisher; over it, or at a chance of 0, it is not and the prompt says nothing of finishers

#### Scenario: No killer

- **WHEN** B dies bleeding out during an upkeep
- **THEN** the death is no finisher, whatever the chance

#### Scenario: The setting's finisher chance

- **WHEN** no setting of the chain names `finisher_chance`, then the parent names 10, then the child names 100
- **THEN** the chance is 40, then 10, then 100, each read without a restart; a value outside 0 to 100 is a malformed
  `setting.json`

### Requirement: How a death is told

Every death in the window, a finisher or not, SHALL be dealt a treatment, named in the request, always about the one
who dies: a way in (their body, senses, intent, understanding, voice, or something of theirs), how they meet it (fight,
bargain, disbelieve, rage, stay stubborn, or be caught), a pace (sudden, drawn out, cut off) and an ending on them (a
last act, a last perception, the body settling, a gesture left unfinished). It SHALL fit who dies (a beast and a machine
have a smaller choice each) and how: no voice when the blow is aimed at, or the finisher's idea names, the head, the face
or the throat; nothing that takes time when the blow itself is the end. The fixed prompt SHALL have the facts, the
wound and a finisher's idea win over it.

The treatment SHALL be drawn among the ones least worn by the last deaths told, in this fight and in the other fights of
the saves, the recent ones and those of the same fighter counting more. Each `tell` entry SHALL keep the treatments it
was told with (`deaths`), which the narrator panel doesn't show; a line rewritten or taken back counts, so a retry is
dealt another. A log without them, or that can't be read, SHALL count for nothing.

#### Scenario: Always the victim's

- **WHEN** A kills B, with a finisher or without
- **THEN** the request says how to tell B's death: what of B to follow, how B meets it, the pace and what of B it ends on

#### Scenario: A ruined throat

- **WHEN** the finisher's idea is to stamp on the neck
- **THEN** B's death is never told by their voice

#### Scenario: No time

- **WHEN** the blow itself is the end
- **THEN** the death is never drawn out, and B neither fights nor bargains

#### Scenario: A rat and a machine

- **WHEN** a rat dies, and a machine
- **THEN** neither bargains, speaks nor understands

#### Scenario: Across fights

- **WHEN** a death was told in another fight of the saves, and the same fighter dies in this one
- **THEN** none of the parts dealt then is dealt again

#### Scenario: A retry

- **WHEN** a passage with a death is written again
- **THEN** its death is dealt another treatment, and the entry keeps the new one

### Requirement: Picking the turn

`N` SHALL open a panel that lists what can be told: the turns of the recap window, or the last passage again when no turn
is new, then no turn, and every played turn, newest first, with its number in the log and its narrator
line, filtered by what is typed; the first is
highlighted and the Narrate button has the focus, so Enter alone tells it. A form beside the list SHALL give what goes with the one
highlighted: the finisher of each kill in its turns, an aftermath, an autopsy. Only the panel's Narrate button SHALL
make the request: a click or Enter on the list picks what to tell, and there or in a field Enter moves the focus to the
button. Esc SHALL make no request. No turn needs
an aftermath or an autopsy; it SHALL say how many turns stay untold, its `tell` entry SHALL carry `still` and never
move the recap window, and it SHALL always be a new passage. What was picked SHALL be in the `tell` entry: a retry asks for the same again, and the panel starts from it when that passage is picked to be written again. A turn picked SHALL be asked alone, with how things stood before and after it and, as the story so far, only
the passages that end before it. Its `tell` entry SHALL carry `first`, the number of the turn's entry: such a line
doesn't move the recap window, but the recap window SHALL leave its turn out, giving it, when it falls between others, only as
already told. A turn that has a passage of its own SHALL be marked in the list, and picking it SHALL replace that
passage as a retry does.

#### Scenario: One turn alone

- **WHEN** three turns are played and the player presses `N` and picks the second, then `N` and Enter, then `N` and the second
  again, each time with Narrate
- **THEN** the first request carries that turn alone; the second the other two, and between them the second as already
  told; the third that turn again, without the later passage, and its line is replaced

#### Scenario: Only the button asks

- **WHEN** the player presses `N`, clicks a turn, presses Enter on the list and in the filter, then presses Narrate
- **THEN** nothing is asked and the panel stays open, the focus on Narrate, until the button is pressed; the request
  then carries the turn clicked

### Requirement: Finisher ideas

The narrator SHALL take finisher ideas from the `finishers` of an action, a sheet or a creature template: ideas
`{text, chance}` (text non-empty without digits; chance a percent above 0, at most 100, 25 when absent). A creature's SHALL be copied to every sheet spawned
from it. For a finisher, the killing action's ideas, the killer's and the common ones the killer fits SHALL be pooled and one roll SHALL pick one by
their chances, scaled down when they add up to more than 80 so that at least 20 percent is always left for none.
A picked idea SHALL be named in the request as a starting point to vary and never copy; with none, the model invents
the finisher. `N` SHALL let the player choose each kill's finisher instead of that chance, which it opens on (none, invented, a line the
player writes, or one of its ideas). A written line SHALL be used as a picked idea is and saved nowhere but the
passage's note; the field SHALL offer the last one again while the fight is open.
#### Scenario: Choosing the finisher

- **WHEN** the player presses `N` after a kill whose killer has an idea, and picks that idea
- **THEN** the request makes that death a finisher with that idea, whatever the chance, and so does the retry; picking "No
  finisher" asks none, Esc makes no request, and with no kill there is no finisher to pick

#### Scenario: Writing a finisher

- **WHEN** the player presses `N` after a kill, picks "Write your own" and types a line
- **THEN** the request names that line as the finisher's idea and no sheet or action changes; an empty line is asked for
  before anything is sent, and the next time the field holds the last line

#### Scenario: An idea by its chance

- **WHEN** two ideas of 50 each are pooled
- **THEN** a roll under 40 picks the first, under 80 the second, and the rest picks none

#### Scenario: The killer's and the action's ideas

- **WHEN** B, whose sheet has an idea, kills A with an action that has another
- **THEN** each can be the one the request names, as an idea to vary and never copy, and a roll past both names none

#### Scenario: A creature's ideas

- **WHEN** a creature template has finisher ideas
- **THEN** every sheet spawned from it has them

#### Scenario: A bad idea

- **WHEN** an idea has no text, a digit in it, or a chance of 0
- **THEN** the file is malformed

### Requirement: Aftermath

The panel SHALL offer, when someone is dead and someone else can act, an aftermath: one of those who can act (the body's
killer first), one of the dead, and a line saying what is done, which is required. The request SHALL ask for it in a full
paragraph of its own after the exchanges, the finishers and the deaths, and before the autopsy, which is then of the same
body. It SHALL be the story's alone: no status, position or dice change, wherever the two are on the map, and the fixed
prompt lets bystanders react but nobody living be hurt or put out of the fight. For an older turn picked, the dead and
those who can act SHALL be the ones just after it. The `tell` entry SHALL record who, to whom and what; every later
aftermath on that body SHALL be given what was done to it before, since the last edit by hand. There is no limit to
them, and a death needs no finisher to have one. It starts unticked, with the last line typed in the field, and the
passage SHALL note it.

#### Scenario: An aftermath

- **WHEN** the player presses `N` after a kill, ticks the aftermath, types "feeds on the belly" and ticks the autopsy
- **THEN** the request tells the kill, then the killer feeding on the body, then the body's autopsy, and the fight's state
  is as it was; with the line empty nothing is asked

#### Scenario: One after the other

- **WHEN** two aftermaths are asked with no turn, then `N` and Enter are pressed, then an autopsy of the body is asked
- **THEN** the second is given what the first did, each is a passage of its own, `N` and Enter write the second again as it was
  asked, and the autopsy lists both after the wounds

#### Scenario: Nobody dead

- **WHEN** the panel opens with nobody dead, and no turn is picked with nothing ticked
- **THEN** it offers no aftermath, and says what to tick instead of asking

#### Scenario: An older turn's dead

- **WHEN** C is jabbed, then B is killed, and the first turn is picked
- **THEN** there is nobody to pick for an aftermath; for the second turn there is B, with the killer to act

#### Scenario: A body set up by hand

- **WHEN** a fighter is edited to be dead and no turn is played after it
- **THEN** an aftermath on them can be asked, knowing nothing told before the edit

### Requirement: Autopsy

The panel SHALL offer an autopsy of anyone in the fight, dead or alive, the dead first, or of the aftermath's body when
there is one. It is unticked for a passage not told yet and noted with the passage. The request SHALL then ask, after everything else, for a
last paragraph on how the body and each injury look, in plain words without medical terms, the longest and most detailed
of the passage, telling no action; it SHALL give how they are, the summary and the kinds of harm of every turn that hurt
them in the fight, turns told before included (since the last edit by hand), what the aftermaths told so far did to
them, and what is in the body when their `gore` isn't blood. The `tell` entry SHALL carry the fighter's id as `autopsy`.
The request SHALL ask for the injuries part by part along the body, not in the order of the blows, and, when the fighter
is dead, for the cause of death at the end. It SHALL ask for the body as it is at that moment of the fight, every wound
fresh, never as found later, and SHALL call it a close look: the word "autopsy" is the player's, never the model's.

#### Scenario: As of now

- **WHEN** an autopsy of B, dead, is asked, then one of A, alive
- **THEN** both requests ask how they look right now, moments after the last thing that happened, and neither they nor the
  fixed prompt say "autopsy"

#### Scenario: An autopsy

- **WHEN** B, hurt in a turn already told, is killed, and the player presses `N`, ticks the autopsy and picks a finisher
- **THEN** the request asks for the autopsy of B after the finisher, with both turns that hurt B, and the passage notes it;
  the next `N` starts unticked on anything but that passage again

#### Scenario: An autopsy alone

- **WHEN** A kills B and the player presses `N`, picks no turn and B's autopsy, then presses `N` and Enter
- **THEN** the first request has no exchange and B's autopsy, and the second tells the kill

#### Scenario: The cause of death

- **WHEN** an autopsy of B, dead, is asked, then one of A, alive
- **THEN** both requests ask for the injuries part by part, and only B's asks for the cause of death

#### Scenario: The mark

- **WHEN** the reply has the line "[close look: B]" before its last paragraph
- **THEN** the line is taken out of the passage, and what follows it is kept as B's autopsy in the `tell` entry's
  `autopsies`; with no such line the last paragraph is, unless it is all there is of a passage asked to tell more

#### Scenario: The latest autopsy

- **WHEN** two passages have an autopsy of B and the player opens the roster (`F`) on B
- **THEN** B's summary ends with the later one and the turns it is about; a fighter with none shows nothing

#### Scenario: An autopsy of something not flesh

- **WHEN** the victim's sheet has `gore: oil`
- **THEN** the request says there is oil in B, not blood

### Requirement: Questions about an autopsy

Every autopsy in sight in the narration panel SHALL have an Ask button, unless its turns were taken back. It SHALL open a
panel with the autopsy, what was already asked about it and a field; Enter or Ask SHALL send the question to the narrator,
one request at a time as for a passage, and Esc SHALL ask nothing. The request SHALL give the body as the autopsy knew it
(how they were then, what they took, what was done to them before), the passage, the earlier answers and the question, and
ask for the answer alone: no new injury, nothing against the facts or what was told. The question and the answer SHALL be
kept in the passage's log entry as `questions`, shown under the autopsy in the panel and in the roster, and given to the
narrator with the passage from then on. They SHALL NOT be in `narration.txt`.

#### Scenario: A question

- **WHEN** the player presses Ask on B's autopsy and asks "And the hands?"
- **THEN** the request has B's wounds, the autopsy and the question, and the answer is under the autopsy, in B's summary in
  the roster, in the next passage's story so far, and there after a resume

#### Scenario: Another question

- **WHEN** a second question is asked about the same autopsy
- **THEN** the request has the first one with its answer, and both stay under the autopsy

#### Scenario: Nothing asked

- **WHEN** the player presses Ask with an empty field, then Esc, or the request fails
- **THEN** nothing is recorded; after a failure the field still has the question

#### Scenario: The body as it was then

- **WHEN** an aftermath is told on the body after its autopsy, then a question is asked about that autopsy
- **THEN** the request doesn't have that aftermath

#### Scenario: Its turns taken back

- **WHEN** the turn is undone while the narrator is answering
- **THEN** the answer is kept with the shelved passage, which has no Ask button

#### Scenario: Written again

- **WHEN** a passage whose autopsy has an answer is written again
- **THEN** the new version has no answers and the old one keeps its own

### Requirement: The narration panel

The fight screen SHALL have a panel for the passages, beside the fight, at most 88 columns wide and leaving the fight at
least 100. `s` SHALL open and focus it, `q` close it when it has the focus, and `z` give it the whole screen and back
(`keyboard`); Esc SHALL leave it open. A passage that arrives
SHALL open it at that passage, the focus staying where it was. Without the room for both, it SHALL take the whole screen
while it has the focus and be hidden otherwise, an arriving passage being a notice. Each passage SHALL be shown under the
turn or the range of turns it is about, with its model, in the order of the story; an autopsy SHALL be in a box of its own
with whose it is. A passage rewritten, or whose turns are taken back, SHALL be kept in the log as a `shelved` entry,
which changes no state, is hidden and outlives later undos and a resume. Each passage SHALL have a button that hides it,
or restores a hidden one, kept in the log. A hidden passage SHALL never be given to the narrator, its turns still counting
as told; a restored one SHALL be given again, unless its turns were taken back. The panel SHALL say how many are hidden,
and `v` on the panel SHALL show them dimmed, with why, or hide them again.

#### Scenario: The panel toggles

- **WHEN** the player presses `s`, Esc, `s` and `q`
- **THEN** the panel opens focused, stays open with the actions focused, is focused again, and closes

#### Scenario: A narrow screen

- **WHEN** a passage arrives on a screen 110 columns wide and the player presses `s`
- **THEN** a notice says it is there, then the panel has the whole screen, a turn that starts leaves it there, and Esc
  gives the panes back

#### Scenario: Kept through undos

- **WHEN** a passage on two turns is told, both turns are undone one after the other, and the fight is resumed
- **THEN** the passage is there once, shelved as taken back, with its turns' numbers, and the next window ignores it

#### Scenario: Hidden by hand

- **WHEN** the player presses Hide on a passage, plays a turn and presses `N` and Enter, then `s`, `v` and Restore on the hidden one
- **THEN** it leaves the panel, the request has the new turn only and not the hidden passage, and it is back as it was,
  after a resume too

#### Scenario: The older version restored

- **WHEN** a passage is written again, the new version is hidden and the old one restored, and a turn is narrated
- **THEN** the panel shows the old version, and the request's story so far has it and not the new one

#### Scenario: A restored passage's turns taken back

- **WHEN** the old version of a passage is restored and its turn is undone
- **THEN** it is hidden again, as taken back

#### Scenario: An autopsy stands out

- **WHEN** a passage ends with an autopsy of B
- **THEN** the panel shows it in a box titled "Autopsy: B"

### Requirement: Common finishers

A setting's `common/finishers/` SHALL hold finisher ideas in JSON files with a `finishers` list, each entry an idea
(`text`, `chance`) with an `id` and optionally `tags`, `tags_any` and `tags_not`, merged along the setting's chain by
id and hidden as the other common pools are. An entry SHALL fit a killer whose sheet has every tag of `tags`, at least
one entry of `tags_any` (a tag, or a group of tags that must all be there) and none of `tags_not`; with none of the
three it SHALL fit anyone. The files SHALL be read on every press; a malformed one SHALL be said in a notice, with no
request made. A setting without the folder SHALL have none.

An entry of an action's, a sheet's or a creature's `finishers` MAY name a common finisher by `id` instead of a `text`
(exactly one of the two): the killer SHALL then have it whatever its tags, with the entry's `chance` when it has one,
and each common finisher SHALL be in a pool once. An id no common finisher has SHALL be left out of the pool, and be a
lint warning.

#### Scenario: A common finisher by its id

- **WHEN** a killer with no tags has `finishers: [{"id": "pack", "chance": 70}]`, and `pack` is for ghouls at 10
- **THEN** it is in their pool, at 70; a ghoul with the same entry has it once, at 70

#### Scenario: An unknown id

- **WHEN** a sheet, a creature or an action names a common finisher the setting doesn't have
- **THEN** the lint warns, and the narrator goes on without it

#### Scenario: A finisher's tags

- **WHEN** a finisher has `tags_any: ["soldier", ["ghoul", "pack_leader"]]`
- **THEN** a soldier and a ghoul pack leader may take it, a plain ghoul and someone with no tags may not

#### Scenario: Common finishers

- **WHEN** a ghoul with an idea of its own kills, and the setting has a generic finisher, one for ghouls and one for soldiers
- **THEN** its pool is its own idea, the generic one and the ghouls'; a child setting's entry replaces its parent's with
  the same id, and a hidden one is out

#### Scenario: A malformed common finisher

- **WHEN** a finishers file has an entry with no id, an unknown key or an empty text, and the player presses `N` and Enter after a kill
- **THEN** a notice names the file and the reason, no request is made and the fight goes on

### Requirement: The narrator provider

The model SHALL be reached through a provider: the Anthropic one (model `claude-sonnet-5-6`, or the one
`FIGHTS_NARRATOR_MODEL` names; low effort) and a scripted one for tests. The Anthropic provider SHALL use the game's
own credentials when it has them: `FIGHTS_ANTHROPIC_API_KEY`, else `FIGHTS_ANTHROPIC_PROFILE` (an `ant auth login`
profile), else the key in the key file (`FIGHTS_ANTHROPIC_KEY_FILE`, by default `anthropic-api-key` in the per-user
data folder, outside the checkout), passed so that no other credential on the machine is read; with none, the environment's
(`ANTHROPIC_API_KEY`, `ANTHROPIC_PROFILE`, the active `ant` profile). Without credentials, offline, or on an API
error, the key SHALL show a notice with the reason (no credentials: naming the key file's path, `FIGHTS_ANTHROPIC_API_KEY`,
`FIGHTS_ANTHROPIC_PROFILE`, `ant auth login` and `ANTHROPIC_API_KEY`) and record nothing; the fight SHALL NOT be
blocked or changed. When the reason is missing or refused credentials, the fight SHALL first prompt for an API key in
a masked field, naming the key file: a key given SHALL be saved there (readable by its owner only) and the same request
sent again; the prompt closed SHALL show the notice. Tests SHALL NOT construct the Anthropic provider.

#### Scenario: No credentials

- **WHEN** the provider reports missing credentials
- **THEN** the notice names the key file's path, `FIGHTS_ANTHROPIC_API_KEY`, `ant auth login` and ANTHROPIC_API_KEY, nothing is recorded,
  and the next action can be played at once

#### Scenario: The key asked for

- **WHEN** the provider reports missing credentials for a passage or an autopsy's question, and the player pastes a key in
  the prompt and presses Enter
- **THEN** the key is saved to the key file, the request is sent again and its line recorded; an empty field says so
  and saves nothing; Esc closes the prompt with the notice, nothing saved or recorded

#### Scenario: The game's own credentials

- **WHEN** `FIGHTS_ANTHROPIC_API_KEY` is set and so is `ANTHROPIC_API_KEY`
- **THEN** the SDK's client is given the game's key and never reads `ANTHROPIC_API_KEY`; with only
  `FIGHTS_ANTHROPIC_PROFILE` set, it is given that profile; with neither, the key file's key if it holds one; with
  none, no credential argument

#### Scenario: The settings' model

- **WHEN** `data/settings.json` has `"narrator_model": "claude-haiku-5-5"` and no environment variable names one
- **THEN** that model is asked, read at every request; with no such key, or one that isn't text, `claude-sonnet-5-6` is

#### Scenario: Picking the model

- **WHEN** the player presses `N` and picks another model in its list
- **THEN** that model writes the passage, and the next ones of the fight, `N` and Enter included, and no file changes

#### Scenario: The model's name

- **WHEN** `FIGHTS_NARRATOR_MODEL` is set to another model
- **THEN** the Anthropic provider asks that model and the `tell` entry records it

