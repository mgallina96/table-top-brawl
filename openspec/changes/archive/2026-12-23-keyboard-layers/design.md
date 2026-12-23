## Context

- `FK.KEY_GROUPS` (`present/fight/keys.py`) is the fight screen's key table: the router, the footer, the keys screen and
  the manual's reference are all made from it. Peace adds `PEACE_ROWS`, the world screen has its own.
- A focused map takes its keys first (`MAP_BINDINGS`, shared by the fight, the editor's maps and the replay viewer).
- What shows is the page's own (`screen.ts`): it answers the tree's `switches` ({key: action}) at once, with no message.
  It knows two maximised things (`big` map, `full` log), a `wide` map, and two hidden ones (map, log).
- The page never receives ctrl+n, ctrl+t or ctrl+w, and a text field keeps every printable key.

## Goals / Non-Goals

**Goals**

- One sentence says where a key is, and it is true whatever has the focus.
- Going to a panel is idempotent.
- What isn't pressed often needs no memory: `ctrl+k` and `?` show it.

**Non-Goals**

- Keys the player can remap; vim-like modes; counts; longer sequences than `ctrl+k` and one key.
- The editor's keys, and the menus' and dialogs' own.
- Aliases for the old letters: most of them mean something else now.

## Decisions

### 1. The layer says how a key is used, the letter what it is

Lowercase: act, or go to a panel. Shift: edits, dialogs, rarer features. Ctrl: the view. *Instead of* shift as "the other
form of the same letter", which is half true today and can't be guessed. Three pairs still help (`x` / `X`, `t` / `T`,
`w` / `W`), and `f` / `F` is the panel and its editing.

### 2. A panel's key is idempotent; its modes have keys of their own

Pressing a panel's key again changed the panel, which punished the player who had forgotten where the focus was. So the
key means "take me there" and nothing else, and `z`, `q` and `v` act on the focused panel. They do depend on the focus.
Two things make that bearable: the focused panel's title shows which of them it answers, and each is undone by one key.
*Considered:* cycling only from a second press within a moment: the outcome would depend on timing.

### 3. A maximised panel gives way

Going to another panel shrinks the maximised one. Before, the big log lay over the big map and came back to it. Without
that stack there is one maximised panel at most, one field in `screen.ts`, and one answer to "what does `l` do now". The
big map keeps its log strip, which is now only read and scrolled: it was a panel only because `N` had to go somewhere.

### 4. `z` and `q` work on every panel

`screen.ts` holds `full: Role | null` and a set of hidden roles instead of `big`, `full`, `wide` and `log`. `layout.ts`
gives a hidden pane's room to its neighbour: the log's and the fighters' rows to the panes between, the details' to the
turn panel, the map's to both. The actions can't be hidden: Esc and every hidden panel's focus go there. The story is
the host's (it opens beside the fight or over it), so its `z` and `q` reach the action the host has. Only the log's
hiding is remembered between fights, as today.

### 5. The view keys belong to the screen, not to the focused map

Ctrl keys pan, zoom and change level from any panel, so there is no reason to focus the map to look at it. They go to the
map node's `free_keys`, which the page already answers without the focus. The focused map keeps what needs its cursor:
the arrows, PgUp and PgDn, Enter, Esc, `[` and `]`. `h j k l` go: they were the cause of the first problem. The editor, the
placement screen and the replay viewer have few letters to share with their map, so they keep `MAP_BINDINGS`; the fight gets a list of its own.

ctrl+PgUp and ctrl+PgDn looked natural for the levels, but Chrome is believed to keep them for its tabs. ctrl+n was
asked for the names and can't reach the page. ctrl+s is "Save as" in a chronicle's places.

### 6. One chord, that shows itself

`ctrl+k` is a dialog of the host's: a list of the keys it takes. A binding of the list is an ordinary `Binding` whose key
is written `ctrl+k o`: the reference, the audit and the keys screen read it with no code of their own, and it can never
match a single key. Keys are handled in order, so `ctrl+k` `o` typed fast works before the list has been drawn. The
steps (the two speeds) leave it open, as one rarely wants a single step.

### 7. `?` presses the key

Enter on a row closes the screen and asks the page to press that row's key, as if it had been typed: the page's own
switches, the host's actions and the disabled ones all behave as they do from the keyboard, and there is no second path
to a command. A row for the focused map's keys focuses the map first. A filter takes the letters, so `q` no longer
closes the screen.

### 8. `N` opens ready to go

The narrator had a quick key and a chooser. The chooser already starts on what the quick key would tell, so opening it
with the focus on its Narrate button makes `N` Enter the quick way. "Only the button asks" stays true.

### 9. Peace and the world

In peace `F` and `T` meant one thing and in a fight another, and the new `F` (add or remove fighters) works in both. So
pick a fight is `P` and trade `B` (barter), on the world map too, where it was `r`. `Y` copies the summary, so the next
party fighter is `n`. `L` still leaves a place. On the world screen `a` becomes `A`, and the overlay goes under `ctrl+k`.
Its other letters (`e`, `w`, `s`, `t`, `j`...) name actions the fight doesn't have.

### 10. The specs' letters

About forty requirements name a key only in passing. Putting each in this change's delta would bury what changes, so
those letters are edited in `openspec/specs/` by a task, and `keyboard`'s table is what they are checked against.

## Risks / Trade-offs

- **Everyone's fingers.** Some old letters now do something else: `d` is the details, not a dry run; `s` the story, not
  a copy; `f` the panel. None of the lowercase ones plays a turn that didn't before. `N`, `S` and `F` now open a dialog,
  and Esc closes it.
- **Browser shortcuts.** ctrl+i, ctrl+k, ctrl+0, ctrl+`,`, ctrl+`.` and ctrl+home should all reach the page, but this
  hasn't been tried. A browser test presses each one first; one that doesn't arrive goes under `ctrl+k`. Firefox may
  differ from Chromium, which is what the tests drive.
- **Many tests press letters.** They change by the table, in one commit with it.
- **A long manual pass.** The key reference is generated; the prose isn't.

## Open Questions

None.

## What changed in practice

- **Every ctrl key of the table arrives; none moved.** Tried on Windows in a visible Chromium with real key messages
  sent to its window (not the test driver's): ctrl+arrows, plus, minus, `0`, `,`, `.`, home, `i`, `k`, `z` and `c` each
  reached the page and did nothing of the browser's. ctrl+PgDn (kept) and ctrl+t (a new tab) were pressed too, to see
  that the trial can tell. The `web` test only checks that the page gets each key and stops its default: a driver's keys skip the
  browser's own shortcuts. Firefox wasn't tried.
- **`N` and Enter retry.** Decision 8 says the chooser already starts on what the quick key told. With nothing new it
  started on "No turn", which asks nothing. The last passage again now comes first there, so `N` and Enter do what the
  quick key did. An aftermath or an autopsy for a passage of its own then needs "No turn" picked: up and down go through the list from
  the Narrate button.
- **A finisher by chance is a choice of the chooser**, the one a kill starts on: the chooser used to skip the setting's
  chance, which with one key left would never have been rolled.
- **`web-map-3d`: no `view_key` field.** The node carries the switch among its `view_keys` (`v`: `view_3d`), as any key of
  the focused map; the page knows the action, not the letter.
- **Typed fast.** The page answers the panels' keys by itself, so an `f` right after ctrl+k would have moved the focus
  behind the list. The tree names the keys that open a dialog (`opens`), and the page sends every key on until the answer to such
  a key is in (its message carries a number, `n`).
- **`?` runs a row through a `press` message**: the page presses the keys one by one, each after the answer to the
  one before, the map's key first for a row of the focused map's.
- **`z` and `q` in the story** are the host's (decision 4), and the host no longer hands them back there (`keeps_switch()`).
- **ctrl+i with the map hidden does nothing**, as the other view keys.
- **`=` is no longer a second key for "AI faster"**: the list has `+` alone.
- **The danger overlay from ctrl+k** starts its ratings itself: no event of the world screen follows a key of the list.
