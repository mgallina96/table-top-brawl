"""The editor's record area (editor.py, modes "action", "sheet" and "creature"): actions, fighters and creatures.

The record forms (RecordForm: an action's, a sheet's, a creature's) edit the open record field by field (FieldRow,
editor/fields.py); the right column (SidePane) holds the matchup an action's figures are for, the lint and the
figures. Records is the area's logic: the lint, the action's balance figures and the character's strength rating
(in worker threads), New, Copy and Delete of an action, a fighter or a creature. The open record and the selection
are the app's.
"""

from __future__ import annotations

import contextlib
import copy
import json
import os
import re
import threading
from typing import TYPE_CHECKING

from rich.text import Text
from textual.containers import Horizontal, VerticalScroll
from textual.widgets import Collapsible, Label, Select, Static, Tree

from fights.engine import balance as B
from fights.engine import difficulty as DF
from fights.engine import filenames as FN
from fights.engine import rating as RT
from fights.engine import resolve as R
from fights.engine.steps import query as Q
from fights.ui.editor.dialogs import Ask, CondList, NewCreatureScreen, NewFighterScreen
from fights.ui.editor.docs import Owner, Source, _new_file_problem, get_path, numbered, set_path, sorted_actions
from fights.ui.editor.fields import FORMS, SECTIONS, FieldRow
from fights.ui.editor.steps import LIST_TITLES, StepList

if TYPE_CHECKING:
    from pathlib import Path
    from collections.abc import Callable

    from textual.app import ComposeResult

    from fights.editor import EditorApp
    from fights.ui.editor.docs import ScenarioDoc


from fights.present.editor.records import (  # re-exported: the record half's pure part moved there
    RATING_JOBS,
    NEW_ACTION,
    TOGGLE_DEFAULTS,
    NEW_AREA,
    AIM_RANGE,
    new_sheet_data,
    TIER_SLACK,
    pct,
    render_stats,
    _stats_damage,
    _stats_effects,
    _stats_peers,
    render_rating,
    render_extras,
    lint_text,
    info_text,
    Edit,
    VISIBILITY_PATHS,
    action_row_shown,
    area_shown,
    step_list_shown,
    apply_action_field,
    area_follows,
    apply_char_field,
    rating_input,
    roster_sheets,
    rating_extras,
    run_rating,
    rating_progress_text,
    RATING_BUSY,
    RATING_FIX,
    fighter_for,
    peers_of,
    run_stats,
    check_new_fighter,
    new_fighter_asks,
    add_sheet,
    fighter_copy,
    fighter_users,
    creature_users,
    drop_owner,
    creature_sources,
    creature_ids,
    check_new_creature,
    new_creature_asks,
    new_creature,
    add_creature,
    creature_copy,
    unique_id,
    new_action,
    remove_action,
    merge_char_json,
)


def start_rating_tracker() -> None:
    """Start multiprocessing's resource tracker for the rating's worker processes, on POSIX only.

    The rating's worker processes need multiprocessing's resource tracker on POSIX, and it can't start once the app
    has taken over stderr. Windows has none (ensure_running() fails there on _posixsubprocess).
    """
    if RATING_JOBS > 1 and os.name == "posix":
        from multiprocessing import resource_tracker  # noqa: PLC0415  POSIX only, and only with jobs

        resource_tracker.ensure_running()


class RecordForm(VerticalScroll):
    """A record form: the action's (id `form`), a sheet's (`form-sheet`) or a creature's (`form-creature`).

    Its fields' changes reach the record area through the app's field_changed() (every record form's FieldRow goes
    there).
    """

    def __init__(self, kind: str, *, id: str) -> None:  # noqa: A002  Textual's widget id
        """Set up the form of `kind` (action, sheet or creature)."""
        super().__init__(id=id)
        self.kind = kind

    @property
    def editor(self) -> EditorApp:
        """The editor app: the open record and its form rows."""
        return self.app

    def compose(self) -> ComposeResult:
        """A row per field, by section (an action's first sections open; a character's info line first)."""
        if self.kind == "action":
            for title, fs in SECTIONS:
                with Collapsible(
                    title=title, collapsed=title not in ("Basics", "Roll", "Area"), id=f"sec-{title.lower()}"
                ):
                    for f in fs:
                        row = FieldRow(f)
                        self.editor.rows[f.path] = row
                        yield row
                if title == "Roll":
                    for name, heading in LIST_TITLES.items():
                        with Collapsible(title=heading, collapsed=name not in ("on_hit",)):
                            lst = StepList(name)
                            self.editor.step_lists[name] = lst
                            yield lst
            return
        yield Static(id=f"info-{self.kind}", classes="info")
        for title, fs in FORMS[self.kind]:
            with Collapsible(title=title, collapsed=title == "Reasons"):
                for f in fs:
                    row = FieldRow(f, self.kind)
                    self.editor.char_rows[self.kind][f.path] = row
                    yield row


class SidePane(VerticalScroll):
    """The right column: the matchup an action's figures are for, the lint (#problems) and the figures (#stats)."""

    @property
    def editor(self) -> EditorApp:
        """The editor app: the record area builds the matchup's options."""
        return self.app

    def compose(self) -> ComposeResult:
        """The attacker and defender pickers, the lint, the figures."""
        yield from self._compose_matchup()
        yield Static(id="problems")
        yield Static(id="stats")

    def on_select_changed(self, ev: Select.Changed) -> None:
        """The attacker or the defender changed: the action's figures again."""
        if ev.select.id in ("attacker", "defender"):
            ev.stop()
            self.editor.changed(recompute=True)

    def _compose_matchup(self) -> ComposeResult:
        """The right column's attacker and defender pickers."""
        with Horizontal(classes="matchup"):
            yield Label("attacker", classes="mlabel")
            yield Select(
                self.editor.records.matchup_options(attacker=True),
                value="owner",
                allow_blank=False,
                id="attacker",
                compact=True,
                tooltip="who uses the action in the figures below",
            )
        with Horizontal(classes="matchup"):
            yield Label("defender", classes="mlabel")
            yield Select(
                self.editor.records.matchup_options(attacker=False),
                value="base:5",
                allow_blank=False,
                id="defender",
                compact=True,
                tooltip="who it is used on",
            )


class Records:
    """The record area's logic on widgets: the open action's or character's lint, figures, rating, New, Copy, Delete.

    What it does to the records is `fights.present.editor.records`'; this class puts it on the widgets.
    """

    def __init__(self, editor: EditorApp) -> None:
        """Set up the area for `editor` (the app holds the records and the selection)."""
        self.editor = editor
        self.lock = threading.Lock()  # one simulation at a time (the AI keeps per-suggestion caches in module state)
        self._timer = None  # the debounced figures or rating

    def matchup_options(self, *, attacker: bool) -> list:
        """The attacker / defender lists (EditorModel.matchup_options())."""
        return self.editor.model.matchup_options(attacker=attacker)

    def rebuild_matchups(self) -> None:
        """Rebuild the attacker / defender lists after an add, a rename or a delete.

        The attacker / defender lists name fighters and creatures: rebuild them after an add, a rename or a
        delete. A selection keeps pointing to the same character (its key may change with a creature's id); a
        deleted one falls back to every stat 5.
        """
        old = dict(self.editor.matchup_keys)
        self.editor.matchup_keys = {}
        for wid, attacker in (("#attacker", True), ("#defender", False)):
            sel = self.editor.main.query_one(wid, Select)
            keep = sel.value
            opts = self.matchup_options(attacker=attacker)
            o = old.get(keep)
            if o is not None:
                keep = o.key if o in self.editor.owners else "base:5"
            with sel.prevent(Select.Changed):
                sel.set_options(opts)
                sel.value = keep if keep in {v for _, v in opts} else "base:5"

    def show_matchup(self, *, on: bool) -> None:
        """Show (`on`) or hide the matchup pickers."""
        for m in self.editor.main.query(".matchup"):
            m.display = on

    def refresh_visibility(self) -> None:
        """Show the roll's fields only while the action rolls; the step lists follow the target and the roll."""
        a = self.editor.action or {}
        for path, row in self.editor.rows.items():
            row.display = action_row_shown(a, path)
        for sec in self.editor.main.query("#sec-area"):
            sec.display = area_shown(a)
        for name, lst in self.editor.step_lists.items():
            next(w for w in lst.ancestors if isinstance(w, Collapsible)).display = step_list_shown(a, name)
            lst.refresh_options()
            lst.refresh_margins()

    def steps_changed(self) -> None:
        """A step list changed (a step added, removed or edited): the action is unsaved, the JSON and lint follow."""
        if self.editor.action is None:
            return
        self.editor.mark_dirty()
        self.editor.show_json()
        self.editor.changed(recompute=True)

    def step_field_changed(self, row: FieldRow) -> None:
        """A field of a step block changed: the step is rewritten from its rows, the list written back."""
        block = row.block
        if not block.ready:
            return
        new = block.collect()
        if new is None or new == block.step:
            return
        block.step.clear()
        block.step.update(new)
        block.retitle()
        block.list.written()

    def action_field_changed(self, row: FieldRow) -> None:
        """An action field changed: write it into the action (unsaved), then lint and figures."""
        a = self.editor.action
        if a is None:
            return
        try:
            new = row.read()
        except ValueError:  # half-typed number
            return
        path = row.f.path
        old = row.canon(get_path(a, path)) if row.f.kind != "toggle" else None
        edit = apply_action_field(
            a, self.editor.stash, paths=self.editor.rows, path=path, kind=row.f.kind, new=new, canon_old=old
        )
        if not edit.changed:
            return
        for p in edit.rewrite:  # show what changed with it
            self.editor.rows[p].write(get_path(a, p))
        if row.f.kind == "toggle":
            self.refresh_visibility()
        self.editor.mark_dirty()
        if edit.retree and self.editor.owner:
            self.editor.tree_pane.fill_owner(self.editor.owner, a)  # re-sort, or move it to its new category
        if edit.visibility and row.f.kind != "toggle":
            self.refresh_visibility()
        self.editor.show_json()
        self.editor.changed(recompute=True)

    def char_field_changed(self, row: FieldRow) -> None:
        """A character field changed: write it into the record, then lint and rating."""
        c = self.editor.char
        if c is None or row.form != self.editor.mode:
            return
        try:
            new = row.read()
        except ValueError:
            return
        path = row.f.path
        old = row.canon(get_path(c, path))
        edit = apply_char_field(
            self.editor.owner, c, mode=self.editor.mode, path=path, kind=row.f.kind, new=new, canon_old=old
        )
        if not edit.changed:
            return
        if edit.retree:  # the matchup lists name them (by label) and key creatures by id
            self.rebuild_matchups()
        self.editor.mark_dirty()
        self.editor.show_json()
        self.editor.changed(recompute=True)
        if row.f.kind == "pack":
            self.editor.show_help(row)  # the load against the capacity

    def problems(self, o: Owner, a: dict) -> tuple[list, list]:
        """An action's lint: (errors, warnings) (EditorModel.problems())."""
        return self.editor.model.problems(o, a)

    def map_feature_tags(self) -> set | None:
        """Every feature tag of the maps the editor holds (EditorModel.map_feature_tags())."""
        return self.editor.model.map_feature_tags()

    def known_tags(self) -> set:
        """Every tag a fighter or creature carries (EditorModel.known_tags())."""
        return self.editor.model.known_tags()

    def action_changed(self, *, recompute: bool) -> None:
        """After an action edit: its lint, and with `recompute` its figures (debounced)."""
        if self.editor.action is None:
            return
        errors, warnings = self.problems(self.editor.owner, self.editor.action)
        self.editor.main.query_one("#problems", Static).update(lint_text(errors, warnings))
        if recompute:
            self.editor.gen += 1
            if self._timer is not None:
                self._timer.stop()
            self._timer = self.editor.set_timer(0.3, self.compute_stats)

    def char_problems(self, o: Owner) -> tuple[list, list]:
        """A character's lint: (errors, warnings) (EditorModel.char_problems())."""
        return self.editor.model.char_problems(o)

    def char_changed(self, *, recompute: bool) -> None:
        """After a character edit: its lint, and with `recompute` its strength rating."""
        errors, warnings = self.char_problems(self.editor.owner)
        self.editor.main.query_one("#problems", Static).update(lint_text(errors, warnings))
        self.show_info()
        if recompute:
            self.editor.gen += 1
            if self._timer is not None:
                self._timer.stop()
            self._timer = self.editor.set_timer(0.6, self.compute_rating)

    def show_info(self) -> None:
        """The line above the character form: what the stats give."""
        o = self.editor.owner
        self.editor.main.query_one(f"#info-{o.scope}", Static).update(info_text(o, self.editor.char))

    def rating_input(self) -> dict:
        """The character as a fresh sheet for the duels (a creature: one spawned instance)."""
        return rating_input(self.editor.owner, self.editor.char)

    def compute_rating(self) -> None:
        """Rate the open character in a worker (cached; the errors first)."""
        if (
            self.editor.mode not in ("sheet", "creature")
            or self.editor.char is None
            or self.editor.owner is None
            or not self.editor.is_running
            or not self.editor.screen_stack
        ):
            return None
        gen = self.editor.gen
        box = self.editor.main.query_one("#stats", Static)
        if self.char_problems(self.editor.owner)[0]:
            box.update(Text(RATING_FIX, "yellow"))
            return None
        char = self.rating_input()
        if R.fixed(char):  # nothing to play: the reason at once
            return self.show_rating(gen, RT.rate(char))
        pool = copy.deepcopy(self.editor.common_actions())
        roster = self.roster_sheets() if self.editor.owner.scope == "sheet" else None
        key = json.dumps([char, pool, roster], sort_keys=True, default=str)
        if key in self.editor.rating_cache:
            return self.show_rating(gen, self.editor.rating_cache[key])
        box.update(Text(RATING_BUSY, "dim"))
        self.editor.run_worker(lambda: self.rating_worker(gen, char, pool, key, roster), thread=True, group="rating")
        return None

    def roster_sheets(self) -> list[dict]:
        """The fighters folder's sheets as the editor holds them (unsaved edits count), those that load."""
        return roster_sheets(self.editor.model)

    def rating_worker(self, gen: int, char: dict, pool: list[dict], key: str, roster: list[dict] | None) -> None:
        """The worker of compute_rating(): the rating's duels, then a sheet's roster line or a creature's pack figure.

        The level is shown as soon as it is known; everything is dropped when the edit `gen` is stale.
        """

        def later(fn: Callable, *args: object) -> None:
            with contextlib.suppress(RuntimeError):
                self.editor.call_from_thread(fn, gen, *args)

        with self.lock:
            if gen != self.editor.gen:
                return
            r = run_rating(
                char,
                pool,
                roster,
                stop=lambda: gen != self.editor.gen or not self.editor.is_running,
                progress=lambda partial: later(self.show_rating_progress, partial),
                level=lambda r: later(self.show_rating, r),
                say=lambda r: later(self.show_rating, r),
            )
        if r is None:  # superseded by a newer edit
            return
        if "error" not in r:
            self.editor.rating_cache[key] = r
        later(self.show_rating, r)

    def show_rating_progress(self, gen: int, partial: dict) -> None:
        """Each finished rung of the rating, while it runs."""
        if gen != self.editor.gen or (box := self.editor.stats_box()) is None:
            return
        box.update(rating_progress_text(partial))

    def show_rating(self, gen: int, r: dict | None) -> None:
        """The rating, unless the edit `gen` is stale."""
        if gen != self.editor.gen or self.editor.owner is None or (box := self.editor.stats_box()) is None:
            return
        self.editor.last_rating = r
        box.update(render_rating(r, self.editor.char, self.editor.owner.scope))

    def fighter_for(self, key: str) -> dict:
        """The sheet a matchup key names: the owner, a baseline, a creature or a fighter."""
        return fighter_for(self.editor.model, key)

    def compute_stats(self) -> None:
        """Simulate the open action in the matchup in a worker."""
        if self.editor.action is None or not self.editor.is_running or not self.editor.screen_stack:
            return  # the debounce timer can fire while the app shuts down
        gen = self.editor.gen
        a = copy.deepcopy(self.editor.action)
        akey = self.editor.main.query_one("#attacker", Select).value
        dkey = self.editor.main.query_one("#defender", Select).value
        try:
            att, dfn = self.fighter_for(akey), self.fighter_for(dkey)
        except (KeyError, TypeError, ValueError) as ex:
            self.editor.main.query_one("#stats", Static).update(Text(f"can't build the matchup: {ex}", "red"))
            return
        pool = copy.deepcopy(self.editor.common_actions())
        mkey = (akey, dkey, self.editor.owner.label if akey == "owner" else "")
        self.editor.run_worker(lambda: self.stats_worker(gen, a, att, dfn, pool, mkey=mkey), thread=True, group="stats")

    def stats_worker(self, gen: int, a: dict, att: dict, dfn: dict, pool: list[dict], *, mkey: tuple) -> None:
        """The worker of compute_stats(): the action and its peers simulated, dropped when the edit `gen` is stale."""
        with self.lock:
            if gen != self.editor.gen:
                return
            got = run_stats(a, att, dfn, pool, cache=self.editor.peer_cache, mkey=mkey)
        with contextlib.suppress(RuntimeError):  # the app closed while simulating
            self.editor.call_from_thread(self.show_stats, gen, a, got["report"], got["grid"], got["peers"])

    def show_stats(self, gen: int, a: dict, rep: dict, grid: list[list[float]] | None, peer_list: list) -> None:
        """The figures, unless the edit `gen` is stale."""
        if gen != self.editor.gen or (box := self.editor.stats_box()) is None:
            return
        self.editor.last_stats = {"report": rep, "grid": grid, "peers": peer_list}
        box.update(render_stats(a, rep, grid, peer_list))

    def scenarios_naming(self, test: Callable[[ScenarioDoc, dict], bool]) -> list[str]:
        """The scenarios naming a record (EditorModel.scenarios_naming())."""
        return self.editor.model.scenarios_naming(test)

    def open_owner(self, o: Owner) -> None:
        """A new character: open it and put the tree's cursor on it."""
        self.rebuild_matchups()
        self.editor.show_dirty()
        self.editor.select_char(o)
        tree = self.editor.main.query_one(Tree)
        tree.call_after_refresh(lambda: tree.move_cursor(o.nodes.get("owner")))

    def check_new_fighter(self, v: dict) -> str | None:
        """Why a new fighter's name won't do, or None."""
        return check_new_fighter(self.editor.model, v)

    def new_fighter(self) -> None:
        """New fighter: ask its name, tier and style, then add its sheet."""

        def done(v: dict | None) -> None:
            if v:
                path = self.editor.folders.new_path("fighter")  # in the folder highlighted
                self.add_sheet(new_sheet_data(v["name"], v["tier"], v["style"]), path)

        self.editor.push_screen(NewFighterScreen(self.check_new_fighter, new_fighter_asks()), done)

    def add_sheet(self, data: dict, path: Path, like: Source | None = None) -> None:
        """A new fighter in the tree, unsaved (its file is written on ctrl+s), and open it."""
        o = add_sheet(self.editor.model, data, path, like)
        self.editor.tree_pane.add_owner_node(o)
        self.editor.folders.parent_node("fighter", o).expand()
        self.editor.groups["sheet"].expand()
        self.open_owner(o)

    def copy_fighter(self) -> None:
        """The open fighter as "<name> copy" (numbered when taken) in its own file, next to the original."""
        src = self.editor.owner if self.editor.mode == "sheet" else None
        if src is None:
            return self.editor.notify("Open a fighter to copy it", severity="warning")
        data = fighter_copy(self.editor.model, src)
        self.add_sheet(data, FN.new_path(src.source.path.parent), like=src.source)  # next to the original
        return None

    def delete_fighter(self) -> None:
        """Delete the open fighter, once confirmed (the scenarios naming it are listed)."""
        o = self.editor.owner if self.editor.mode == "sheet" else None
        if o is None:
            return self.editor.notify("Open a fighter to delete it", severity="warning")
        users = fighter_users(self.editor.model, o)
        self.editor.confirm_delete(
            f"Delete {o.label} ({o.source.rel})?" + self.editor.used_by(users, "this sheet"), lambda: self.drop_owner(o)
        )
        return None

    def drop_owner(self, o: Owner) -> None:
        """Delete a fighter or a creature: out of the tree and every list (drop_owner())."""
        if not drop_owner(self.editor.model, o):
            return
        if (node := o.nodes.get("owner")) is not None:
            node.remove()
        if self.editor.owner is o:
            self.editor.clear_panel()
        self.rebuild_matchups()
        self.editor.show_dirty()
        if self.editor.mode == "scenario":
            self.editor.scenario_form.scenario_changed(now=True)

    def creature_file_options(self) -> list:
        """The creatures folder's files (relative), the ones the editor holds first."""
        rels = {s.rel: s for s in self.creature_sources()}
        return [(rel, rel) for rel in rels]

    def creature_sources(self) -> list[Source]:
        """Every creatures file, the editor's first, then the folder's other files (creature_sources())."""
        return creature_sources(self.editor.model)

    def creature_ids(self) -> set:
        """The ids of every creature template the editor holds."""
        return creature_ids(self.editor.model)

    def check_new_creature(self, v: dict) -> str | None:
        """Why a new creature's id, name or file won't do, or None."""
        return check_new_creature(self.editor.model, v)

    def new_creature(self) -> None:
        """New creature: ask its id, name, type and file, then add it."""
        if not self.editor.creatures_root.is_dir():
            return self.editor.notify("No creatures folder (--creatures)", severity="error")
        here = (
            self.editor.new_file
            if isinstance(self.editor.new_file, Source) and self.editor.new_file.kind == "creatures"
            else (
                self.editor.owner.source
                if self.editor.owner is not None and self.editor.owner.scope == "creature"
                else None
            )
        )

        def done(v: dict | None) -> None:
            if v:
                self.add_creature(*new_creature(self.editor.model, v))

        self.editor.push_screen(
            NewCreatureScreen(self.check_new_creature, new_creature_asks(self.editor.model, here)), done
        )
        return None

    def add_creature(self, tpl: dict, src: Source, after: Owner | None = None) -> None:
        """A creature template added to its file's list (after `after`'s, else at the end), unsaved, and open it."""
        o, node_after = add_creature(self.editor.model, tpl, src, after)
        self.editor.tree_pane.add_owner_node(o, after=node_after)
        self.editor.groups["creature"].expand()
        self.open_owner(o)

    def copy_creature(self) -> None:
        """The open creature as `<id>_copy` (numbered when taken), right after it in the same file."""
        src = self.editor.owner if self.editor.mode == "creature" else None
        if src is None:
            return self.editor.notify("Open a creature to copy it", severity="warning")
        self.add_creature(creature_copy(self.editor.model, src), src.source, after=src)
        return None

    def delete_creature(self) -> None:
        """Delete the open creature, once confirmed (the scenarios naming it are listed)."""
        o = self.editor.owner if self.editor.mode == "creature" else None
        if o is None:
            return self.editor.notify("Open a creature to delete it", severity="warning")
        users = creature_users(self.editor.model, o)
        self.editor.confirm_delete(
            f"Delete the creature {o.creature.get('id')!r} ({o.label}) from {o.source.rel}?"
            + self.editor.used_by(users, "this creature"),
            lambda: self.drop_owner(o),
        )
        return None

    def unique_id(self, o: Owner, base: str) -> str:
        """`base`, or `base_2`, `base_3`... the first id the owner's actions (or the common ones) don't use."""
        return unique_id(self.editor.model, o, base)

    def insert(self, o: Owner, a: dict) -> None:
        """Add action `a` to `o`, in the tree, unsaved, and open it."""
        o.actions.append(a)
        self.shown_new(o, a)

    def shown_new(self, o: Owner, a: dict) -> None:
        """Action `a`, just added to `o`: in the tree, unsaved, and open."""
        self.editor.tree_pane.fill_owner(o, a)
        self.editor.mark_dirty(o)
        self.editor.select(o, a)

    def new_action(self) -> None:
        """A new action for the highlighted owner (in the highlighted category)."""
        o = self.editor.new_owner or self.editor.owner
        if o is None:
            return self.editor.notify("Highlight a file, creature or fighter first", severity="warning")
        self.shown_new(o, new_action(self.editor.model, o, self.editor.new_category))
        return None

    def delete_action(self) -> None:
        """Delete the open action, once confirmed."""
        if self.editor.action is None:
            return
        o, a = self.editor.owner, self.editor.action

        def done() -> None:
            nxt = remove_action(o, a)
            self.editor.mark_dirty(o)
            self.editor.action = None
            self.editor.tree_pane.fill_owner(o, nxt)
            if nxt is not None:
                self.editor.select(o, nxt)
            else:
                self.editor.main.query_one("#stats", Static).update("")
                self.editor.main.query_one("#problems", Static).update("")

        self.editor.confirm_delete(f"Delete {a.get('id')!r} from {o.label}?", done)

    def apply_action_json(self) -> None:
        """Apply the JSON tab to the open action."""
        if self.editor.action is None:
            return
        if (new := self.editor.json_object("an action")) is None:
            return
        a = self.editor.action
        a.clear()
        a.update(new)
        self.editor.mark_dirty()
        self.editor.tree_pane.fill_owner(self.editor.owner, a)
        self.editor.select(self.editor.owner, a)
        self.editor.notify("JSON applied")

    def apply_char_json(self) -> None:
        """Apply the JSON tab to the open character (its actions and status kept)."""
        if (new := self.editor.json_object("a character")) is None:
            return
        c = self.editor.char
        merge_char_json(c, new)
        self.editor.owner.label = str(c.get("name") or "?")
        self.editor.mark_dirty()
        self.editor.select_char(self.editor.owner)
        self.editor.notify("JSON applied")
