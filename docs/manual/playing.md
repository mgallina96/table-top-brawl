# Playing a fight

This page follows a fight from start to end. [The fight screen](fight-screen.md) explains each part of the screen,
and [Keys](keys.md) lists every key.

## The start menu

`uv run fight` with nothing else (no sheets, `--creature`, `--resume`, `--scenario`, `--tournament` or `--campaign`) opens the
**start menu**, in the fight screen's frame: the header, rounded panes with a title, and the footer with the keys (`?`
lists them all).

![The start menu](images/start-menu.png)

It opens on its home: the **TTBrawl** title over two buttons, **New** and **Resume** (the focused one is lit; Enter presses it,
the arrow keys move between them, `n` and `r` press them from anywhere on the home).

- **New** lists **New fight**, **New scenario**, **New tournament**, **New campaign** (see
  [Campaigns](campaigns.md)) and **New world** (see [Worlds](worlds.md)).
- **Resume** lists every fight, tournament, campaign and chronicle saved in the saves root, `<saves>/` (or `--logs DIR`) that can be resumed,
  newest first: its name (the scenario's, tournament's or campaign's, else the fighters'), whether it is a fight, a
  scenario, a tournament or a campaign, when it started and how far it got (the round; a tournament's next match, or
  its winner; a campaign's next step, or how it ended; a chronicle's map and day). A folder that
  can't be read is marked "unusable", and Enter on it says why. With nothing saved yet, Resume says so.
- Beside either list, the **Details** pane says what the highlighted entry is: who is in a saved fight, on which map,
  how far it got.

![The start menu's Resume list](images/start-resume.png)

Enter opens the highlighted entry: a saved one goes on exactly as `--resume` on its folder would. Esc goes back to the
home; ctrl+q quits. When a fight, a scenario, a tournament or a campaign started from the menu ends or is quit, the menu comes back, its list
read again (the fight you just left is at the top). Something that can't start (a fight nobody is left in, a setting gone)
says why on the menu's last line.

The command-line options are shortcuts: they skip the menu, and the program ends with the fight. The options the menu
doesn't set (`--tiles`, `--delay`, `--motion`, `--motion-speed`, `--callouts`, `--seed`, `--auto`, `--env`, the folders) apply to
whatever it starts.

## Starting a scenario

The start menu's **New** → **New scenario** opens the **scenario picker** (when `data/settings/modern-city/scenarios/` has no usable scenario, the
menu says so, with the real loading error). It has the same frame.

- The **Scenarios** pane on the left lists the scenarios in `data/settings/modern-city/scenarios/`, two lines each: the name, then the
  sides already there and the number of slots (`pack · 3 slots`). A scenario that has a problem is dimmed and marked
  "unusable"; Enter on it says why instead of starting.
- The **map** pane, titled with the map's name and size, draws the highlighted scenario's map with the fight's tiles
  and markers: the fighters already there on their cells, and the slots' cells and zones lit in their side's colour.
  The whole map always shows, scaled to the pane.
- The **Briefing** pane under it gives the briefing, the goals of each side, the waves (when they come and what they
  bring), who is in the scene (by side, AI or player) and the slots. It scrolls when it is longer than its space.

Enter on a scenario opens the **slot screen**, in the same frame:

- the **Slots** pane: per slot, its label, side and where it starts (a cell or a zone), with a list of sheets under
  it (the sheets in `data/settings/modern-city/fighters/`, or `--fighters DIR`; Space or a click opens the list);
- the map, with the focused slot's cell or zone lit and the fighters already chosen for slots with a cell;
- the **Fighter** pane: the sheet chosen in the focused slot (name, tier and style, the six stats, HP and stamina,
  initiative and speed, what they hold, how many actions of their own).

A fighter who is already in the scene can't fill a second slot. Enter begins the fight once every slot is filled
(else it says "fill every slot first"); Esc goes back to the picker, and Esc on the picker back to the menu.

![The slot screen](images/slot-screen.png)

With `--scenario NAME` you skip the picker; sheets given on the command line fill the slots in order, and the slot
screen asks only for the ones left:

```bash
uv run fight --scenario "Wolves in the Park" "Aida Grassi"
```

A scenario sets the map, the cells and the creatures itself, so `--map`, `--place`, `--zone`, `--creature` and
`--resume` can't be given with it. `--side`, `--lethality`, `--attitude`, `--auto` and `--env` still apply on top of it.

The log opens with the scenario's name and briefing. The bar at the top (the sub-title) shows the round and how far
the first objective with a count has got, for example "Round 2 · 0 of 1 out".

## Starting a free fight

The start menu's **New** → **New fight** lists the sheets of `data/settings/modern-city/fighters/` (or `--fighters DIR`) under **Fighters**, the
common creatures under **Creatures**, and the highlighted sheet under **Fighter**. Space ticks a sheet (a fighter can
be ticked once: a second sheet with the same name is refused), `+` adds one of the highlighted creature and `-` takes
one away. Enter starts the fight once two or more fighters are chosen (else it says "pick at least two fighters"):
the map picker, the placement and the fight follow as below. Esc goes back to the menu.

Or give the sheets (and creatures) on the command line, by the fighters' names or by their files:

```bash
uv run fight "Aida Grassi" "Zoie Ross" "Pete Rammer"
```

You need at least two fighters, with different names. A new fight always starts everyone fresh: full HP, full
stamina, no conditions, nothing on the ground, whatever happened to them in other fights.

### The map picker

When `data/settings/modern-city/maps/` holds two or more maps and you didn't give `--map`, the map picker comes first. It lists each map with
its size (and its file, unless that is a uuid name), and previews the highlighted one: the whole map as the fight's 2D view draws it, the cells you can stand on, its exits, scene tags
and features. Enter starts on the highlighted map; Esc takes the default arena. A broken map file is listed as
unusable with the reason.

![The map picker](images/map-picker.png)

### Placement

Fighters without a cell are placed on the **placement screen**, one at a time, in initiative order:

- the arrow keys (or `h j k l`) move the cursor; Enter or a click puts the current fighter there;
- `a` (or Esc) places everyone left automatically, each side on its own half of the map;
- `u` undoes the last placement;
- `z` marks a zone for the current fighter's side: Enter on one corner, Enter on the opposite corner, and every
  unplaced fighter of that side is placed inside it, from its centre out;
- on a map with [levels](maps.md#levels) the screen shows one level at a time (its name in the title): `<` shows the
  level on the left and `>` the one on the right (the ground is the leftmost). A zone stays on one level: a second corner on another level is refused. Placed automatically, a
  fighter goes to their side's zone, else to the ground level.

![The placement screen](images/placement.png)

You can also place from the command line: `--place NAME=X,Y` puts a fighter on a cell, `--zone SIDE=X1,Y1,X2,Y2`
gives a side a rectangle to start in (two opposite corners, both included), and `--auto-place` skips the screen.
Cells count from 0,0 at the top-left corner, x to the right and y downward. Without `--map`, cells given with
`--place` or `--zone` are the default arena's.

```bash
uv run fight "Aida Grassi" "Pete Rammer" --map "The Bar" --place "Aida Grassi=3,5" --auto-place
```

## Turns

Everyone rolls initiative (d10 plus their initiative) and the log shows each roll ("Aida Grassi: 10 (d10 4 + 6)")
and the order, highest first. Turns go round
that order; one pass is a round.

On your fighter's turn:

1. **Target.** The line at the top of the turn panel says who you are aiming at, nearest first: `t` steps through
   them, `T` opens a list you can filter by typing, and a click on someone on the map or in the fighters' bar targets them.
   The last choice is "self / no target", for actions on yourself.
2. **Move (optional).** Every turn can start with a free move of up to your speed in cells. Press `m` to focus the map,
   move the cursor over the shaded cells and press Enter; the actions are then judged as if you stood there. Esc goes
   back to standing still. [The map in play](map.md) has the details.
3. **Action.** Pick one in the action list. Usable ones come first, by category; the blocked ones fold into one line,
   "+ N blocked (v)", and `v` shows them with the reason each is blocked. The details pane says what the highlighted
   action rolls, what it does and what it needs.
4. **Extra choices.** An action that picks something up shows a line with the objects in reach (`o` steps through
   them), and a compulsion that names a target shows who to send them after (`c`). An action that slips out of reach
   or throws someone lets you choose where with `w` and the map.
5. **Move after (optional).** `W` picks a cell to move to after the action, within what is left of your speed. An
   enemy next to you who can still act keeps you in reach. See [Moving after the action](map.md#moving-after-the-action).
6. **Dry run or act.** `X` plays the turn on a copy and logs what would have happened, tagged DRY RUN, changing
   nothing. `x` plays it for real: the dice are rolled, the result is logged, and the next fighter is up.

Not sure? `i` asks the AI: it selects its pick (move, target and action) and lists its four best moves in the
details, with reasons. Nothing is played until you press `x`. See [The AI](ai.md).

Each fighter remembers the action and target they used last, so a fighter who jabbed Dario last turn starts this
turn on jab and Dario.

A fighter who is down, out cold, or compelled with nothing they are allowed to do loses their turn: the log says so,
and their bleeding and conditions still tick.

### Taking a turn back

`u` (or `ctrl+z`) takes the last turn that was played back, and again for the one before it, down to the fight's first
turn. The fight is as it stood when that turn began: the same fighter is up, in the same round and turn number, with
everyone where they stood and as hurt as they were, the same objects on the ground, and a scenario's waves and
objectives as they were (a wave that had arrived hasn't, and arrives again when its round comes). A fight that had
ended is open again. The turn panel, the fighters' bar and the map show that turn's start, with no destination chosen.

- What isn't taken back: who the AI plays (`A`), the delay, lethality and the zones, and the dice. A turn you play
  again rolls new dice, so it may come out differently. Who joined or left through `F` after the turn began, the
  sides and the scene tags changed after it began go back with it; initiative, the placement and the start of a
  scenario are not turns and stay.
- `u` says "Nothing to undo" at the first turn, and refuses while the AI is thinking.
- With a fighter on the AI, taking a turn back pauses auto-play (otherwise the AI would play the same turn again before
  you could take the fighter over): `p` resumes it, `.` plays one turn.
- In a tournament, `u` works inside a match until its result is recorded; after that the match can't be taken back.
- The log pane and `log.txt` keep everything that was written and add a line, "# Undone: back to the start of turn 12
  (Aida Grassi's turn)"; the big map's strip drops the narrator lines of the turns taken back, and `Y` has nothing
  to copy until the next turn is played. `narration.txt` loses exactly those narrator lines (see below), so the narrator
  never reads a turn that didn't happen.

### Objects on the ground

Whatever a fighter drops (knocked down, disarmed, thrown) lies on the ground where it fell, and the map shows it. To
pick something up, move next to it (or onto it) and use **grab an object**: the object line lists what is in reach,
dimming what this fighter isn't strong or skilled enough to lift. `O` adds a fresh object from `data/settings/base/common/objects/` to
the ground (on a cell you type, or next to the fighter whose turn it is). [Objects](objects.md) explains damage, throws
and ranged weapons.

### Who is in the fight

`F` opens the roster screen. Enter on a fighter makes them leave (only someone standing, not clinched, and not when it
would leave fewer than two in the fight). Enter on a sheet brings it in: they roll initiative and are placed by an
exit. Enter on a creature spawns a new one ("Wolf 1", "Wolf 2"...). `r` toggles whether a joiner comes back fresh or
as they left. Beside the list, a fighter's summary ends with their latest autopsy, when the narrator wrote one.

`S` opens the sides screen: each fighter's side (the same name means allies; empty means on their own), their
lethality (how far the AI goes with them), their attitude (how the AI plays them: aggressive, defensive, passive,
avoiding or follow, [The AI](ai.md#attitudes)) and whether the AI plays them. These hold for this fight only and are
saved with it. On the command line: `--side NAME=SIDE`, `--lethality NAME=LEVEL`, `--attitude NAME=ATTITUDE`,
`--auto NAME`; an attitude that isn't one of the five stops with a usage error naming them.

`G` edits the scene tags, words that some actions need (`blinding` for a flash of light, `wall` for a wall slam in a
place with no wall on the map). `--env wall,blinding` sets them at the start.

### Editing a fighter

`E` (shift+e) opens a form that sets anyone's state by hand, to test a situation without playing up to it. Pick the
fighter on the left (it opens on the target), then set their HP, stamina, knockdowns, cell, what they hold (any common object), the
grip they are in with a fighter next to them (a clinch, pinned, pinning) and their conditions (Space ticks one; it lasts its
usual time). Enter in a field, or **Apply**, makes the change and keeps the form open for the next fighter; Esc closes
it, leaving out what wasn't applied. The buttons under the HP apply a state at once: Fresh, Hurt, Badly hurt, Barely standing, Down, One
hit from death (down, and any damage kills), Dead. Fresh also fills the stamina and clears the knockdowns and conditions.

What goes together follows by itself: at 0 HP they are down, wounded and drop what they hold; the dead let go of
everyone and leave their pack on the ground; someone brought back to life stands where they died, or as near as there
is room. Immunities aren't asked. The turn starts over from the new state: whoever can't act any more is skipped, the
fight ends if too few are left, and a fight that had ended goes on if an edit brings someone back (a scenario's
outcome stays until `K`). Auto-play is paused (`p` resumes). `u` after the next turn goes back to just after the edit; `u`
again goes back before it. The prose narrator starts afresh after an edit: it isn't given the turns and passages from before.
Not in a peaceful place.

## How a fight ends

A fight is over when one fighter or nobody is left alive, or nobody left can act or will wake up. The log and a
toast say who is left, and Act and Dry run stop working. Traps and other fixed creatures don't count: a fight with
one person and a blade trap left is over.

On the way there:

- **Down.** At 0 HP or below a fighter goes down: they can't act and anyone hits them easily, but they are still
  there and a friend can **help them up**. Far enough below 0 they are dead. See [How the rules work](rules.md#down-and-dead).
- **Yielding.** Badly hurt fighters may lose their nerve and want out: for a few turns they can only break free, back
  off or run for it.
- **Fleeing.** A fighter on or next to an exit, with nobody within reach, can **run for it**; if it works they leave the
  fight (and can be brought back in with `F`).

A scenario ends on its objectives instead: the first one met, in the order the scenario lists them, gives the outcome
("Players win: ..."). `K` keeps playing after that, with no more objectives checked. `F` brings someone in after
the end, and the fight goes on.

## The narrator's lines

Every turn ends with a narrator line in its own colour: the turn in plain words, with no numbers. `Y` copies the last
turn's line (and those of any skipped turns after it) to the clipboard; with positions on (ctrl+k `p`), it copies where everyone is,
in words, first. ctrl+c copies the text you selected in the log with the mouse; it never quits.

The narrator lines are also kept on their own in the fight's folder, in `narration.txt`, to write the scene from:
one `Round N` line per round, then that round's lines joined into one paragraph, in turn order. It leaves out the turns
that do nothing (a fighter who does nothing without moving, a trap with nothing in reach); a fighter who moves and
then does nothing keeps only the move. Bleeding, holds, waking up and waves arriving stay. A round is written when it
ends, and the round in progress when the fight ends or you quit; a round where nothing happened writes nothing, not
even its heading. A resumed fight goes on in the same file (a round you quit halfway through gets its heading again).
A turn you take back with `u` takes its narrator lines off the end of the file (the other lines are not touched, and
a round left empty loses its heading); the turns played in its place are written under `Round N` again.

## The narrator in prose (`N`)

`N` and then Enter ask a language model (Claude Sonnet, by Anthropic) to tell the turns since its last passage as prose: one to four
sentences after one exchange, a paragraph when several turns went by (a recap), two or three in a crowd, where every death and fall is told
and the minor exchanges are grouped as the fight around them.
Play goes on while it writes, usually a few seconds; the passage arrives in the log in the narrator's colour, in
italics, shows in the big map's strip, and goes into `narration.txt` under its round. Pressing `N` again before it
arrives only says "The narrator is still writing". Asked again (`N`, Enter) when nothing was played since its last passage, it makes a
**retry**: the narrator writes the same turns again, and the new passage replaces the old one in the fight's record,
`narration.txt` and the strip (the log pane keeps both, under "# The narrator rewrote its last passage:"). Retry as
often as you like; each one rolls the finisher again, unless you picked it (below). When a passage comes with a finisher, the log notes it first:
`# Finisher asked: A kills B with jab, the idea "..."` (or "no idea: the narrator invents it").

**Choosing what is told.** `N` opens a panel: what to tell on the left, what goes with it on the right.
Only the **Narrate** button asks for the passage. It has the focus as the panel opens, so Enter tells the first of the
list at once; a click on a turn just picks it, and Enter in the list or in a field
goes to the button (Enter again presses it). Up and down go through the list from the button too. Tab goes through the panel; Esc closes it and nothing is asked. On the
left:

- everything since the last passage, or, when nothing is new, the last passage again with what you had picked for it: the
  first of the list;
- no turn: an aftermath or an autopsy alone, as things are now. The turns not told yet stay for the next passage;
- each turn of the fight, newest first, with its number in the log. It is told by itself, as things stood then. The next
  passage on the turns since still tells the turns around it and skips that one. A turn marked "told" has its passage written again in place.

The field above filters the list ("turn 12", a name). In `narration.txt` a passage goes under the round you asked it in.

**Finisher.** Shown for each kill in those turns: by the setting's chance (as it opens), no finisher, one the narrator
invents, one you write, or one of the ideas of the action and the killer. What you write is for this passage only: it is never
saved on the sheet or the action, but the field offers it again until the fight is closed.

**How a death is told.** Every death stays with the one who dies, but not always from the same side: the game deals what
of them the narrator follows (their body, their senses, what they were trying to do, their voice...), how they meet it,
how fast it goes and what of them it ends on. It fits the wound and who they are, and keeps away from the deaths told
lately, in your other fights too, the more so for the same fighter. Written again, a passage has its deaths dealt anew.

**Aftermath.** Shown when someone is dead: something done to a body, for the story alone. Pick who does it (the killer
comes first), to which of the dead, and write what happens ("feeds on what's left"). It gets a paragraph of its own after
the rest. Nothing changes in the fight: nobody heals, moves or is frightened by it on the map, however far apart the two
are. Ask for as many as you like, one a passage: the narrator remembers what was already done to a body. You don't need
a finisher for one.

**How hard a kill was.** The narrator is told, in words, how far past death a blow took someone and by what kind of harm,
and fits the injuries to it: far more than it took to kill, the body torn open or broken apart, little of it left whole.
A finisher stays a finisher, and the harder the kill the more devastating it is. Without one, a blow that goes past the
point of death by the victim's whole health or more is told as the end itself, in a full paragraph. An autopsy shows it
too. It works the same whatever the gore settings.

**Autopsy.** One long last paragraph that shows how every injury of the whole fight looks at that moment, still fresh,
in plain words, and what was done to the body since. It goes along the body part by part, whatever the order of the blows, and ends on the cause of
death when they are dead. With an aftermath it is of the same body; else pick anyone, the dead first, the living too. The narrator
adds it by itself to a finisher left to chance that ends the fight, the one that leaves the killer no enemy able to act.
If something in it is vague or missing, **Ask about it** under it puts a question to the narrator
([The narration panel](fight-screen.md#the-narration-panel)).

**Model.** Under the form: the one that writes this passage and the next ones until the fight is closed. It
starts on the one of the settings ([below](#the-narrator-in-prose-n)).

`N` and Enter with nothing new played write the last passage again with the same finisher, aftermath and autopsy you
picked for it. The old one is hidden, not lost: `v` in the narration panel shows it, so you can compare two models,
and restores it if you liked it better ([The narration panel](fight-screen.md#the-narration-panel)).

**Setting up a situation (`E`).** To see how the narrator tells something in particular, don't play up to it: press
`E` (shift+e), change the fighters, then play the one turn and press `N` ([Editing a
fighter](#editing-a-fighter)). `u` takes the turn back to just after the edit, so the same situation can be played
again with another action.

The model only retells: it is given each turn's narrator line and its facts, the fighters' names and kinds and who they are (a person's
`notes`, tier and style, the reasons for their stats and their quickness; a creature's description, said once for a
whole pack), the map's
name and description ([Maps](maps.md)), the features and objects around the fighters (the shelf, the freezer, a
bottle on the floor), how everyone stands when those turns begin (hurt, on the ground, bleeding, pinned), its own last three passages
(the story so far, to go on from without repeating it) and the setting's style
([Settings](settings.md#narratormd)), and it is told never to add a hit, a fall, an injury or an ending, nor to end
the fight. The one thing it may add is a finisher: now and then (the setting's `finisher_chance`,
[Settings](settings.md#narratormd)) the action leaves the victim broken and the killer ends them with one more act,
told in a paragraph of its own. A passage that comes back empty is dropped ("The narrator's line didn't fit
and was dropped"), and nothing is recorded; press `N` again for another try.

- **What it sends, and to whom.** Only when you press Narrate or ask something about an autopsy: the fighters' names and the facts of the turns, to
  Anthropic's API. Nothing is sent otherwise.
- **Credentials.** The narrator uses the Claude API, billed to a Claude Console account (platform.claude.com), not
  a Claude Pro or Max subscription. Give the game its own credential, so nothing else on the machine (Claude Code,
  a work account) uses it or lends it one:
  - the key file: an API key from the Console, alone in a file named `anthropic-api-key` in the game's user data
    folder (`%APPDATA%\fights\anthropic-api-key` on Windows, `~/Library/Application Support/fights/` on macOS,
    `~/.local/share/fights/` on Linux; `FIGHTS_ANTHROPIC_KEY_FILE` names another file). It is outside the checkout,
    so no commit carries it. You don't have to make it: the first time the narrator finds no key (or its key is
    refused), Narrate or an autopsy's Ask opens a prompt for one; paste the key, Enter saves it there and asks again,
    Esc closes the prompt with nothing saved. Or
  - `FIGHTS_ANTHROPIC_API_KEY`: an API key from the Console, for one terminal; or
  - `FIGHTS_ANTHROPIC_PROFILE`: the name of a profile made with `ant auth login --profile NAME` (a browser sign-in,
    no key to keep). Keep it a named profile and don't make it the active one: Claude Code also reads the active
    `ant` profile.

  When either variable is set the game reads no other credential (the key wins if both are); else the key file's key.
  With none of them, it falls back to
  `ANTHROPIC_API_KEY` or the active `ant` profile, like any program using the API; avoid setting `ANTHROPIC_API_KEY`
  for your whole account, since Claude Code would use it too. In PowerShell, for one terminal:
  `$env:FIGHTS_ANTHROPIC_API_KEY = "sk-ant-..."; uv run fight`. Offline, when the API fails, or when the key prompt is
  closed, the narrator says why and the fight goes on untouched.
- **The model.** `"narrator_model"` in `data/settings.json` ([Settings](settings.md#narrator_model)), or another one picked
  in the panel (`N`) for this fight. It ships as `claude-sonnet-5-6`: `claude-haiku-5-5` is about twenty times cheaper and faster, but
  softens grim finishers; `claude-opus-5-6` is about twice the price and `claude-fable-5-2` four times.
- **The cost.** A passage is one request: about a cent with Sonnet, so a long fight costs well under a dollar.

A passage is written once and kept in the fight's log (`fight.commands`): resuming, replaying (`uv run fights-web
--replay DIR`) or forking the fight shows it again and never asks the model. Taking a turn back with `u` takes back
the passages that told it (hidden in the panel, where `v` shows them; the narrator forgets them); a passage still being written when its turns are taken back is dropped.

## Saving and resuming

Everything is saved after every turn. Every fight has a folder in `<saves>/`, named after when it started
(`<saves>/<date>_<time>/`). The folder holds the fight's log (`log.txt`, everything the log pane shows), the
narration log (`narration.txt`, see above), everyone's status, the ground, the spawned creatures' sheets and the
fight's settings (who is in it, sides, lethality, AI players, scene tags, the map, the zones) and its state
(the turn order, whose turn it is, the round, the scenario's progress). `--no-log` writes neither log file; `--logs DIR` puts the fights' folders in `DIR` instead.
Character sheets in `data/settings/modern-city/fighters/` are never written by a fight.

To go on with a fight, pick it in the start menu's **Resume** list, or give its folder:

```bash
uv run fight --resume <saves>/<date>_<time>
```

Everyone comes back where they stood and as hurt as they were, with the same map and settings, in the same round;
both logs go on in the same files. The turn order and whose turn it is are saved too, so the same fighter is up and
nothing is rolled again (a fight saved before the order was kept rolls initiative once more, as does `--reset`). A fight from before the logs moved into the folder
has its log beside it, as `<saves>/<date>_<time>.txt`: resuming it moves that file into the folder as `log.txt`
and goes on there. If the folder already has a `log.txt`, the old file is left where it is and the log says so. Options given with `--resume` win over the saved ones (`--side`,
`--lethality`, `--attitude`, `--env`, `--delay`, `--map`, `--zone`), `--auto` adds to the AI players, and sheet files given join
the fight (by name or file). A sheet that has moved since is looked for in the fight's folder, then by file name in
`data/settings/modern-city/fighters/` (or `--fighters DIR`), so fights saved before the sheets moved to `data/settings/modern-city/fighters/` still resume.
A fight remembers each fighter by their sheet file, not their name: renaming a fighter in the editor keeps their HP,
cell and side in every saved fight. Fights saved before that (which remembered names) still resume: their names are
matched to the sheets once, and the next save remembers files. A saved fighter whose sheet file is gone is reported
("no sheet for ... (deleted?)") and kept in the fight's state.

To start the same fight over, with everyone fresh and the ground empty:

```bash
uv run fight --resume <saves>/<date>_<time> --reset
```

A fight that is already over opens at its end, as you left it: the narrator goes on with its aftermath (`N`), `u`
takes the last turn back, `E` edits a fighter, and `F` brings someone in and the fight goes on.

## Your saves on another machine

Everything you play (fights, tournaments, campaigns, chronicles and their save slots) goes in the **saves root**, a
folder of its own outside the game's folder, so playing never changes the game's files and a fresh copy of the game
loses nothing. It is `%APPDATA%\fights\saves` on Windows (the user data folder elsewhere); the `FIGHTS_SAVES`
environment variable picks another one, and `--logs DIR` another one for one run. `<saves>/` in this manual is that
folder; `uv run fights-saves where` prints it.

The saves root can be a git repository of its own, with a private remote (a repository you make on GitHub, for
example): then `fight` keeps it in step by itself.

- When it starts, it commits whatever was left uncommitted (a fight the command line played, a session that was
  killed), takes in what another machine pushed and pushes what it lacks. The console says *up to date*, or that these
  saves stay on this machine (no git repository, or no remote).
- When it ends (ctrl+q in the tab, or ctrl+c), it commits the session (`Play session <date> <start>–<end> on <machine>`) and pushes.
  A push can take a few seconds; ctrl+c skips it, and the next session's start pushes instead.
- Offline, or with no remote, it says so on the console and you play on: the next close pushes everything.
- Different fights played on two machines without syncing in between are put together by themselves. The *same* fight
  (or campaign, or chronicle) played on both is never merged. The start menu's message line names it; play goes on with this machine's saves, and its commits stay here. Reconcile once by
  hand (`git -C <saves> pull`, or `pull --rebase`), then run `uv run fights-saves sync`.

What is never committed: the chronicle's lock and the DM's presence file, saves being written, the chronicles'
autosaves (git's history plays their part) and the command line's scratch fight (`cli/`). Files are stored byte for
byte. A save names the game's sheets and maps by where they are in the game (`$DATA/...`), so both machines should run
the same version of the game. Saves from before (with whole paths in them) still load: a path that isn't there is found
again under this game's `data/` and by its file name.

Setting it up, once:

```bash
uv run fights-saves init --remote https://github.com/<you>/<saves-repo>.git   # this machine: a repo, pushed
uv run fights-saves migrate                                                    # the fights still in data/logs/
uv run fights-saves clone https://github.com/<you>/<saves-repo>.git           # another machine (an empty root)
```

Until you migrate, the start menu reminds you: *Your saves are still in data/logs: run fights-saves migrate*. A saves
root without git, or inside the game's folder, is simply never synced. Only `fight` syncs (its fights, runs and
chronicles; `--dm` is the DM's own server and doesn't): the editor, `fights-resolve` and `fights-world` write as
before, and the next `fight` commits it.
