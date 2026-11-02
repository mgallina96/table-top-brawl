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

from fights.engine import difficulty as DF
from fights.engine import resolve as R
from fights.ui.editor import records as ER

if TYPE_CHECKING:
    from rich.text import Text

    from fights.editor import EditorApp
    from fights.ui.editor.docs import ScenarioDoc
    from fights.ui.editor.scenarios import ScenarioForm

DELAY = 0.6  # seconds after the last edit
LISTS = ("fighters", "objects", "slots", "objectives", "waves", "tags")
SHOWN_FIGHTERS = 12  # lines per fighter the panel shows at most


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
        """The sheets the "Rate for" field names (the editor's, unsaved edits too), and the names that match none."""
        names = [n.strip() for n in self.party_text().split(",") if n.strip()]
        sheets = {}
        for o in self.editor.sheet_owners():
            data = o.source.data
            if isinstance(data, dict) and isinstance(data.get("name"), str) and R.schema.load_error(data) is None:
                sheets.setdefault(data["name"].lower(), (o, data))
        party, missing = [], []
        for n in names:
            hit = sheets.get(n.lower())
            if hit is None:
                missing.append(n)
                continue
            o, data = hit
            sheet = {k: copy.deepcopy(v) for k, v in data.items() if k not in ("current_status", "_path")}
            sheet["_id"] = R.file_slug(data["name"])
            party.append(sheet)
        return party, missing

    def loaded(self, doc: ScenarioDoc) -> tuple[dict, dict] | None:
        """The open scenario as R.load_scenario() makes it, and its map's grid (None without one)."""
        grid = self.form.placer().grid
        if grid is None:
            return None
        data = {k: copy.deepcopy(v) for k, v in doc.data.items() if not str(k).startswith("_")}
        for key in LISTS:
            data.setdefault(key, [])
        for e in [*data["fighters"], *data["slots"], *data["objects"]]:
            if e.get("at") is not None:
                e["at"] = list(R.to_cell(e["at"], grid))
            if e.get("zone") is not None:
                e["zone"] = list(R.zone_to_cells(e["zone"], grid))
        folder = doc.source.path.parent
        for f in [*data["fighters"], *(f for w in data["waves"] for f in w.get("fighters", []))]:
            f.setdefault("auto", True)
            if f.get("sheet"):
                found = R.resolve_scenario_path(
                    f["sheet"], folder, self.form.scenario_sheet_bases(), search=self.editor.fighters_root
                )
                if found:
                    f["sheet"] = str(found)
        for s in data["slots"]:
            s.setdefault("auto", False)
        data["map_path"], data["path"] = None, str(doc.source.path)
        return data, grid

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
        """The worker of compute(): the difficulty for the party (first, batch by batch), then the level, rung by
        rung; dropped when a newer edit (`gen`) came.
        """  # noqa: D205  two lines

        def stop() -> bool:
            return gen != self.gen or not self.editor.is_running

        out: dict = {"error": error, "party": [c["name"] for c in party]}
        with self.editor.records.lock:
            if stop():
                return
            try:
                if party:

                    def batch(p: dict) -> None:
                        self.post(gen, out | {"difficulty": p})

                    d = DF.difficulty(sc, party, grid=grid, stop=stop, jobs=ER.RATING_JOBS, progress=batch)
                    if d is None:
                        return
                    out["difficulty"] = d
                    self.post(gen, out)

                def rung(p: dict) -> None:
                    self.post(gen, out | {"level_progress": p["rungs"]})

                level = DF.scenario_level(sc, grid=grid, stop=stop, jobs=ER.RATING_JOBS, progress=rung)
            except Exception as ex:  # noqa: BLE001  safety net: a scenario the engine can't play
                level = {"error": f"{type(ex).__name__}: {ex}"}
        if level is None:
            return
        out["level"] = level
        if "error" not in level:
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
        """The panel's difficulty section, after the scenario's summary."""
        s = self.shown
        t.append("\n\nDifficulty", "bold").append("  (the AI plays every side: a relative measure)\n", "dim")
        if s.get("error"):
            t.append(f"{s['error']}\n", "bold red")
        lv = s.get("level")
        if lv is not None and "error" in lv:
            t.append(f"Level: {lv['error']}\n", "yellow")
        elif lv is not None:
            t.append("Level ", "bold").append(f"{lv['level']}", "bold cyan").append(f" for {lv['size']}")
            t.append(f"  ({lv['low']}-{lv['high']})\n", "dim")
            t.append("  " + ", ".join(f"{k} {v:.0%}" for k, v in sorted(lv["rungs"].items())) + "\n", "dim")
        elif s.get("level_progress"):
            done = ", ".join(f"level {k}: {v:.0%}" for k, v in sorted(s["level_progress"].items()))
            t.append(f"Level: playing the ladder... {done}\n", "dim")
        elif s.get("note"):
            t.append(f"{s['note']}\n", "dim")
        if (d := s.get("difficulty")) is not None:
            render_difficulty(t, d, s.get("party", []))


def render_difficulty(t: Text, d: dict, party: list[str]) -> None:
    """A difficulty for the panel: the band, the numbers and a line per fighter."""
    if "error" in d:
        t.append(f"Rate for: {d['error']}\n", "yellow")
        return
    t.append(f"\nFor {', '.join(party)}  ", "bold").append(DF.band_text(d), "bold cyan")
    t.append(f"  ({d['runs']} runs)\n", "dim")
    t.append(
        f"  score {d['score']:.0%} (won {d['won']:.0%}, drawn {d['drawn']:.0%}), deaths {d['deaths']:.2f} a run, "
        f"someone down in {d['down_share']:.0%}\n  knockdowns {d['knockdowns']:.1f}, HP left {d['hp_left']:.0%}, "
        f"~{d['rounds']:.0f} rounds\n"
    )
    for n in d["notes"]:
        t.append(f"  {n}\n", "dim")
    for f in d["fighters"][:SHOWN_FIGHTERS]:
        part = "" if f["runs"] == d["runs"] else f", in {f['runs']} of {d['runs']}"
        t.append(f"  {f['name'][:20]:<21}", "bold" if f["party"] else "")
        t.append(f"down {f['down']:.0%} dead {f['dead']:.0%} HP {f['hp_left']:.0%} deals {f['dealt']:.0f}{part}\n")
