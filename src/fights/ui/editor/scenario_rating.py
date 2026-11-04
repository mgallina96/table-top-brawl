"""The scenario form's difficulty panel (editor/scenarios.py): its level, and its difficulty for a party.

The level, and the difficulty for the fighters typed in the form's "Rate for" field (difficulty.py), come from a
worker thread after the edits settle.

The scenario rated is the one the editor holds (unsaved edits count) on the map the editor holds; preset sheets and
creatures are read as the fight would read them. Results are cached by the scenario's content, its map and the
party; a newer edit stops the runs under way (`gen`).
"""

from __future__ import annotations

import contextlib
import copy
import json
from typing import TYPE_CHECKING

from fights.present.editor import scenarios as SC
from fights.present.editor.scenarios import DELAY, LISTS, SHOWN_FIGHTERS, render_difficulty  # re-exported
from fights.ui.editor import records as ER

if TYPE_CHECKING:
    from rich.text import Text

    from fights.editor import EditorApp
    from fights.ui.editor.docs import ScenarioDoc
    from fights.ui.editor.scenarios import ScenarioForm


class ScenarioRating:
    """The difficulty panel's state and worker for one scenario form.

    `auto` False (the tests, but the panel's own) never starts a rating. `shown` is what the panel draws: {level,
    level_progress, difficulty, party, error, note}.
    """

    auto = True

    def __init__(self, form: ScenarioForm) -> None:
        """The panel of `form`: nothing rated yet."""
        self.form = form
        self.gen = 0
        self.cache: dict[str, dict] = {}
        self.timer = None
        self.shown: dict = {}

    @property
    def editor(self) -> EditorApp:
        """The editor app."""
        return self.form.editor

    def schedule(self) -> None:
        """An edit: what is shown is stale; rate again DELAY seconds after the last one."""
        self.gen += 1
        if self.timer is not None:
            self.timer.stop()
            self.timer = None
        if self.auto:
            self.timer = self.editor.set_timer(DELAY, self.compute)

    def party_text(self) -> str:
        """The "Rate for" field's text."""
        try:
            return self.editor.main.query_one("#scn-ratefor").value
        except Exception:  # noqa: BLE001  the form is going away
            return ""

    def party(self) -> tuple[list[dict], list[str]]:
        """The sheets the "Rate for" field names, and the names that match none (the model's)."""
        return SC.party(self.editor.model, self.party_text())

    def loaded(self, doc: ScenarioDoc) -> tuple[dict, dict] | None:
        """The open scenario as the fight loads it, and its map's grid (the model's)."""
        return SC.loaded(self.editor.model, doc, self.form.placer().grid)

    def compute(self) -> None:
        """Rate the open scenario in a worker (cached; the errors and an unknown name first)."""
        self.timer = None
        ed = self.editor
        if ed.mode != "scenario" or ed.scenario is None or not ed.is_running or not ed.screen_stack:
            return None
        gen, doc = self.gen, ed.scenario
        if self.form.scenario_problems(doc)[0]:
            return self.show(gen, {"note": "fix the errors first"})
        party, missing = self.party()
        got = self.loaded(doc)
        if got is None:
            return self.show(gen, {"note": "no map"})
        sc, grid = got
        error = f"Rate for: no fighter named {', '.join(missing)}" if missing else None
        party = [] if missing else party
        mdoc = self.form.scenario_map(doc)
        key = json.dumps([sc, party, mdoc.data if mdoc is not None else None], sort_keys=True, default=str)
        if key in self.cache:
            return self.show(gen, self.cache[key] | {"error": error})
        self.show(gen, {"error": error, "party": [c["name"] for c in party], "note": "rating..."})
        ed.run_worker(lambda: self.worker(gen, sc, grid, party, key, error), thread=True, group="scenario-rating")
        return None

    def worker(self, gen: int, sc: dict, grid: dict, party: list[dict], key: str, error: str | None) -> None:  # noqa: PLR0917  one worker's inputs
        """The worker of compute(): the model's rate(), dropped when a newer edit (`gen`) came."""

        def stop() -> bool:
            return gen != self.gen or not self.editor.is_running

        with self.editor.records.lock:
            if stop():
                return
            out = SC.rate(sc, grid, party, error, stop=stop, post=lambda s: self.post(gen, s), jobs=ER.RATING_JOBS)
        if out is None:
            return
        if "error" not in out["level"]:
            self.cache[key] = out
        self.post(gen, out)

    def post(self, gen: int, shown: dict) -> None:
        """From the worker: show `shown` on the app's thread."""
        with contextlib.suppress(RuntimeError):
            self.editor.call_from_thread(self.show, gen, dict(shown))

    def show(self, gen: int, shown: dict) -> None:
        """What the panel shows, unless the edit `gen` is stale; the summary redrawn with it."""
        if gen != self.gen:
            return
        self.shown = shown
        self.form.show_scenario_summary()

    def render(self, t: Text) -> None:
        """The panel's difficulty section, after the scenario's summary (the model's rating_text())."""
        SC.rating_text(t, self.shown)
