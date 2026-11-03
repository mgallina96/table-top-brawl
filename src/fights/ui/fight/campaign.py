"""A campaign on the fight screen: the party picker, the campaign screen, a step's fight and the loop between them.

The party picker is `PartyApp`, the campaign screen `CampaignApp`, a step's fight `StepApp`. `fight.py --campaign
NAME|PATH` (and the start menu's New campaign) calls `run_campaign()`: the party is picked, the campaign's state starts
in a new folder, then `play()` runs the campaign screen, which hands over the next step with the fighters picked for
its slots (the slot screen, restricted to the living party), the step runs as a `StepApp`
(the fight screen on the step's scenario, ending at its outcome), then the campaign screen again, one app at a time.
`--resume` on a campaign's folder calls `resume_campaign()`: the campaign screen, or the step in progress. The
campaign's state is the engine's `CampaignState` (src/fights/engine/campaign.py), saved in the campaign's folder.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, ClassVar, Protocol

from rich.text import Text
from textual.actions import SkipAction
from textual.app import App, ComposeResult
from textual.binding import Binding, BindingType
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import Screen
from textual.widgets import Footer, Header, OptionList, Static
from textual.widgets.option_list import Option

from fights import fight as F
from fights.engine import campaign as C
from fights.engine import objectives as OB
from fights.engine import resolve as R
from fights.engine import tournament as T
from fights.ui.fight import tournament as FT
from fights.ui.panels import Panel, PanelKeys, panel_bindings, title_with_key

if TYPE_CHECKING:
    import argparse

    from textual.widgets import Checkbox, Input

NO_KEEP_GOING = "A campaign's step ends at its outcome"
SIDES_LOCKED = "sides are set by the step"
OVER = "The campaign is over: ctrl+q goes back"
PARTY_OUT = "the party is out of the fight"  # a step's loss when its fight stops with no outcome and no one to act
RESULT_WORDS = {"win": "won", "lose": "lost"}
CAMPAIGN_CSS = """
.pane { border: round $secondary; padding: 0 1; }
.pane:focus, .pane:focus-within { border: round $warning; }
.mappane { width: 1fr; height: 1fr; border: round $primary; padding: 0 1; content-align: center middle; }
* { scrollbar-size-vertical: 1; }
"""


class StepRun(Protocol):
    """What a StepApp reports to: a campaign's step, or a world's place (ui/fight/world.py).

    `names` (the run's fighters in the fight, ids in slot order), `side` (theirs), `title` (the run and the fight,
    before the fight screen's sub-title), `recorded_text` (why undo is refused once recorded).
    """

    names: list[str]

    @property
    def side(self) -> str:
        """The party's side in the fight."""
        ...

    @property
    def title(self) -> str:
        """The run's name and the fight's, for the sub-title."""
        ...

    @property
    def recorded_text(self) -> str:
        """Undo's refusal once the outcome is recorded."""
        ...

    def name_of(self, fid: str) -> str:
        """The run's name of fighter `fid`."""
        ...

    def recorded(self) -> bool:
        """The outcome is in the run already."""
        ...

    def record_outcome(self, outcome: dict, statuses: dict[str, dict], fates: dict[str, str]) -> None:
        """The fight's outcome, the party's statuses and the presets' fates into the run (once)."""
        ...

    def set_control(self, fid: str, who: str) -> object:
        """Fighter `fid` played by `who` ("ai" or "player") from now on, saved in the run."""
        ...


@dataclass
class Step:
    """The step a StepApp plays: the campaign's state, the step's id and its fighters (ids) in slot order."""

    state: C.CampaignState
    sid: str
    names: list[str]
    recorded_text: str = "The step is recorded: it can't be taken back"

    @property
    def record(self) -> dict:
        """The step as the campaign file says (load_campaign()'s)."""
        return self.state.step(self.sid)

    @property
    def side(self) -> str:
        """The party's side in the step."""
        return self.record["side"]

    @property
    def title(self) -> str:
        """The campaign and the step's scenario."""
        return f"{self.state.record['name']} · {self.record['scenario_name']}"

    def name_of(self, fid: str) -> str:
        """The campaign's name of fighter `fid`."""
        return self.state.name_of(fid)

    def recorded(self) -> bool:
        """Its outcome is in the campaign already (it is no longer the step in progress)."""
        cur = self.state.current
        return cur is None or cur["step"] != self.sid

    def record_outcome(self, outcome: dict, statuses: dict[str, dict], fates: dict[str, str]) -> None:
        """The step's outcome in the campaign."""
        self.state.record_step(outcome, statuses, fates)

    def set_control(self, fid: str, who: str) -> object:
        """A party fighter's control, saved in the campaign."""
        return self.state.set_control(fid, who)


class StepSidesScreen(F.SidesScreen):
    """The sides screen in a step: a party fighter's side can't change; the AI toggles go to the campaign at once."""

    def on_input_changed(self, ev: Input.Changed) -> None:
        """A party fighter's side typed: refused (the step decides it); anyone else's goes to the sides screen."""
        side = self.app.step.side if ev.input.name in self.app.step.names else None
        if side is not None and ev.value.strip() != side:
            ev.prevent_default()
            ev.input.value = side
            self.app.notify(SIDES_LOCKED, severity="warning")

    def on_checkbox_changed(self, ev: Checkbox.Changed) -> None:
        """The AI checkbox toggled: kept for this fight and, for a party fighter, saved in the campaign."""
        ev.prevent_default()
        if ev.value:
            self.app.auto.add(ev.checkbox.name)
        else:
            self.app.auto.discard(ev.checkbox.name)
        self.app.note_control()


class StepApp(F.FightApp):
    """The fight screen for one step of a campaign: a scenario fight that ends at its outcome.

    The sub-title starts with the campaign and the step; the outcome is recorded in the campaign at once (the
    party's statuses, the presets' fates); Enter goes back to the campaign screen and K is refused; a recorded step
    can't be undone. A fight that stops with no outcome and nobody of the party able to act again is a loss.
    """

    BINDINGS: ClassVar[list[BindingType]] = [
        *F.FightApp.BINDINGS,
        Binding("enter", "campaign", "Back to the campaign", show=False, priority=True),
    ]
    OUTCOME_HINT = "Enter: back to the campaign."

    def __init__(self, *args: object, step: StepRun, **kw: object) -> None:
        """The fight of FightApp(*args, **kw) as the campaign step (or the world's place) `step`."""
        super().__init__(*args, **kw)
        self.step = step

    def undo_refusal(self) -> str | None:
        """A recorded step can't be taken back (the campaign has moved on)."""
        return self.step.recorded_text if self.step.recorded() else None

    def update_subtitle(self) -> None:
        """The fight screen's sub-title, after the campaign and the step."""
        super().update_subtitle()
        self.sub_title = f"{self.step.title}  |  {self.sub_title}"

    def party_fighter(self, fid: str) -> dict:
        """A party fighter (by id): in the fight, else (fled) their status as the fight state keeps it."""
        found = next((c for c in self.chars if R.fid(c) == fid), None)
        if found is not None:
            return found
        status = dict(self.session.state.fighters.get(fid) or {"hp": 0, "max_hp": 1})
        return R.Fighter.stub({"_id": fid, "name": self.step.name_of(fid)}, status)

    def finish(self) -> None:
        """The fight stops: with no outcome and nobody of the party able to act again, the step is lost."""
        if self.sc.outcome is None and T.stalled(self.party_fighter(n) for n in self.step.names):
            side = self.step.side
            self.finish_scenario({"side": side, "result": "lose", "type": "last_side", "text": PARTY_OUT})
            return
        super().finish()

    def finish_scenario(self, outcome: dict, *, next_up: bool = True, again: bool = False) -> None:
        """The outcome: logged as for a scenario, then recorded in the campaign (once)."""
        super().finish_scenario(outcome, next_up=next_up, again=again)
        self.record_step()

    def record_step(self) -> None:
        """The step's outcome in the campaign, with the party's statuses and the presets' fates (once)."""
        if self.step.recorded():
            return
        statuses = {n: R.st(self.party_fighter(n)) for n in self.step.names}
        fates = OB.preset_fates(self.sc, dict(self.session.state.fighters))
        self.step.record_outcome(self.sc.outcome, statuses, fates)

    def action_campaign(self) -> None:
        """Enter after the step's outcome: back to the campaign screen (before it, Enter does what it does)."""
        if not (self.over and self.sc.outcome) or len(self.screen_stack) > 1:  # a dialog's own Enter
            raise SkipAction
        self.exit("campaign")

    def action_keep_going(self) -> None:
        """K: refused, a step ends at its outcome."""
        self.notify(NO_KEEP_GOING, severity="warning")

    def action_toggle_auto(self) -> None:
        """A: as in any fight, and a party fighter's new control saved in the campaign."""
        super().action_toggle_auto()
        self.note_control()

    def action_sides(self) -> None:
        """`g`: the sides screen, with the party's sides locked."""
        self.push_screen(StepSidesScreen(), lambda _: self.after_sides())

    def note_control(self) -> None:
        """Each party fighter's control (the AI or the player) saved in the campaign when it changed."""
        for n in self.step.names:
            self.step.set_control(n, T.AI if n in self.auto else T.PLAYER)


# ---------------------------------------------------------------------------- the campaign screen


def fighter_line(state: C.CampaignState, fid: str) -> Text:
    """A party fighter on the campaign screen: name, HP of max, wounds, who plays them; the dead struck through."""
    name = state.name_of(fid)
    if fid in state.dead:
        return Text(f"{name[:28]:<28} ", style="strike dim").append("dead", "dim")
    s = state.fresh(fid)
    text = Text(f"{name[:28]:<28} ")
    text.append(f"HP {s['hp']}/{s['max_hp']}".ljust(11), "dim")
    wounds = s.get("knockdowns", 0)
    text.append((f"{wounds} wound{'s' if wounds != 1 else ''}" if wounds else "").ljust(10), "yellow")
    who = "AI" if state.control.get(fid) == T.AI else "you"
    text.append(who, "magenta" if who == "AI" else "bold")
    try:  # the sheet's stats and size weigh the pack (pack_label()'s capacity)
        sheet = R.load(state.sheet_for(fid)) | {"_id": fid, "name": name}
    except OSError, ValueError, KeyError, SystemExit:
        sheet = {"_id": fid, "name": name, "stats": dict.fromkeys(R.STATS, 0)}
    stub = R.Fighter.stub(sheet, s)
    gear = [f"holding {R.held_label(s['holding'])}" if s.get("holding") else "", R.pack_label(stub) or ""]
    if gear := [g for g in gear if g]:
        text.append("\n    " + " · ".join(gear), "dim")
    return text


def story_text(state: C.CampaignState) -> Text:
    """The story so far: the campaign's briefing, then each step played with its scenario, result and text."""
    out = Text()
    if state.record.get("briefing"):
        out.append(state.record["briefing"] + "\n\n", "italic")
    if not state.history:
        out.append("No steps played yet.", "dim")
    for i, h in enumerate(state.history, 1):
        out.append(f"{i}. {h['scenario']}", "bold")
        out.append(f"  {RESULT_WORDS.get(h['result'], h['result'])}\n", "green" if h["result"] == "win" else "red")
        if h.get("text"):
            out.append(f"   {h['text']}\n")
    return out


def next_text(state: C.CampaignState) -> Text:
    """The next step's scenario and briefing, or the ending's result and text once over."""
    if state.over:
        end = state.ending_record(state.ending)
        won = end["result"] == "win"
        out = Text("The end: " + ("a win" if won else "a loss"), style="bold green" if won else "bold red")
        return out.append(f"\n\n{end['text']}", "").append(f"\n\n{OVER}", "dim")
    st = state.step(state.next)
    out = Text(f"Next: {st['scenario_name']}", style="bold")
    if st.get("briefing"):
        out.append(f"\n\n{st['briefing']}")
    n = len(state.party_slots())
    out.append(f"\n\n{n} slot{'' if n == 1 else 's'} for the party. Enter picks who goes and plays it.", "dim")
    return out


class CampaignApp(PanelKeys, App):
    """The campaign screen: the story so far, the party, the next step (or the ending).

    Enter opens the slot screen for the next step (the living party, in party order by default, nobody twice), whose
    Enter ends the app with (scenario path, sheet paths); `a` hands the highlighted fighter to the AI or takes them
    back (saved at once); ctrl+q quits (the state is saved). run() returns the slot screen's pick, or None when quit.
    """

    HELP_GROUP = "Campaign"
    PANELS = (Panel("story", "Story", "s"), Panel("party", "Party", "p"), Panel("nextpane", "Next", "n"))
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("enter", "play", "Play the next step", priority=True),
        Binding("a", "toggle", "AI or you"),
        Binding("ctrl+q", "quit", "Quit", priority=True),
        Binding("question_mark", "keys", "Keys"),
        *panel_bindings(PANELS),
    ]
    CSS = (
        CAMPAIGN_CSS
        + """
    #campaignpanes { height: 1fr; }
    #story { width: 1fr; height: 1fr; }
    #right { width: 1fr; height: 1fr; }
    #party { height: 1fr; }
    #nextpane { height: 1fr; }
    #cmsg { height: 1; color: $warning; padding: 0 1; }
    """
    )

    def __init__(self, state: C.CampaignState, *, tiles: str | None = None) -> None:
        """The campaign screen of `state` (`tiles`: the slot screen's map tileset)."""
        super().__init__()
        self.state = state
        self.tileset = F.load_tileset(tiles or "dark")
        self.message = ""
        self.ready = False  # True once the screen is up (for tests; the app never reads it)

    def compose(self) -> ComposeResult:
        """The header, the story beside the party over the next step, the message line, the footer."""
        yield Header()
        with Horizontal(id="campaignpanes"):
            with VerticalScroll(id="story", classes="pane"):
                yield Static(id="storytext")
            with Vertical(id="right"):
                yield OptionList(id="party", classes="pane")
                with VerticalScroll(id="nextpane", classes="pane"):
                    yield Static(id="nexttext")
        yield Static("", id="cmsg")
        yield Footer()

    def on_mount(self) -> None:
        """The titles, everything drawn, the party focused."""
        self.title = "Brawl"
        for pid in ("story", "party", "nextpane"):
            panel = next(p for p in self.PANELS if p.id == pid)
            self.query_one(f"#{pid}").border_title = title_with_key(panel)
        self.query_one("#story").border_title = title_with_key(self.PANELS[0], title=self.state.record["name"])
        self.draw()
        self.query_one("#party").focus()
        self.ready = True

    def draw(self) -> None:
        """The story, the party, the next step and the sub-title, from the state."""
        self.query_one("#storytext", Static).update(story_text(self.state))
        party = self.query_one("#party", OptionList)
        keep = party.highlighted
        party.clear_options()
        party.add_options([Option(fighter_line(self.state, n), id=n) for n in self.state.party])
        if party.option_count:
            party.highlighted = min(keep or 0, party.option_count - 1)
        self.query_one("#nexttext", Static).update(next_text(self.state))
        if self.state.over:
            self.sub_title = "the end"
        else:
            self.sub_title = f"step {len(self.state.history) + 1}: {self.state.step(self.state.next)['scenario_name']}"

    def say(self, text: str) -> None:
        """A line under the panes."""
        self.message = text
        self.query_one("#cmsg", Static).update(text)

    def selected(self) -> str | None:
        """The fighter highlighted in the party."""
        party = self.query_one("#party", OptionList)
        if party.highlighted is None:
            return None
        return party.get_option_at_index(party.highlighted).id

    def action_toggle(self) -> None:
        """`a`: the highlighted living fighter to the AI, or back to the player (saved at once)."""
        fid = self.selected()
        if len(self.screen_stack) > 1 or fid is None or fid in self.state.dead:
            return
        self.state.set_control(fid, T.PLAYER if self.state.control.get(fid) == T.AI else T.AI)
        self.draw()

    def slot_screen(self) -> F.SlotScreen:
        """The slot screen for the next step: its party slots (as many as the living party fills), the living party."""
        state = self.state
        living = state.living()
        st = state.step(state.next)
        sc = R.load_scenario(st["scenario"])
        mine = [s for s in sc["slots"] if s.get("side") == st["side"]][: len(living)]
        options = [(state.name_of(n), str(Path(state.sheet_for(n)).resolve())) for n in living]
        given = [p for _, p in options[: len(mine)]]
        return F.SlotScreen(sc | {"slots": mine}, options, given, back=True)

    def action_play(self) -> None:
        """Enter: the slot screen for the next step (over: says so); Enter there plays it."""
        if len(self.screen_stack) > 1:
            raise SkipAction  # the slot screen's (or the keys screen's) own Enter
        if self.state.over:
            self.say(OVER)
            return
        self.push_screen(self.slot_screen())

    def action_keys(self) -> None:
        """`?`: the keys screen."""
        if isinstance(self.screen, F.KeysScreen):
            raise SkipAction
        groups = [(self.HELP_GROUP, F.binding_rows(self, self.BINDINGS))]
        if getattr(self.screen, "HELP_GROUP", None) and self.screen is not self.screen_stack[0]:
            groups.insert(0, (self.screen.HELP_GROUP, F.binding_rows(self, type(self.screen).BINDINGS)))
        self.push_screen(F.KeysScreen(groups))


# ---------------------------------------------------------------------------- the party picker


def candidates(record: dict, fighters: str | Path) -> list[dict]:
    """Who the party can be picked from: the roster, else every sheet of `fighters` and every common creature.

    Each {name, sheet, creature, many}: `many` a creature (any number of it; a sheet at most once).
    """
    roster = record["party"]["roster"]
    if roster is not None:
        return [r | {"many": bool(r["creature"])} for r in roster]
    out = [{"name": n, "sheet": p, "creature": None, "many": False} for n, p in F.sheet_options(fighters)]
    out += [
        {"name": t.get("name", t["id"]), "sheet": None, "creature": t["id"], "many": True}
        for t in R.common_creatures()
        if t.get("id") and not R.fixed(t)
    ]
    return out


class PartyScreen(PanelKeys, Screen):
    """The party picker: who can come beside the party so far.

    Space adds the highlighted fighter (a sheet once, a creature any number of times), minus takes the last one off,
    Enter starts the campaign once the party is full (else says how many are missing): the app exits with the picks.
    Esc quits (nothing is written).
    """

    HELP_GROUP = "Party"
    PANELS = (Panel("cands", "Fighters", "f"), Panel("crew", "Party", "p"))
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("enter", "start", "Start the campaign", priority=True),
        Binding("space", "add", "Add to the party"),
        Binding("minus", "drop", "Take the last one off"),
        Binding("escape", "back", "Quit"),
        *panel_bindings(PANELS),
    ]
    CSS = """
    #partypanes { height: 1fr; }
    #cands { width: 1fr; height: 1fr; }
    #crew { width: 1fr; height: 1fr; }
    #partymsg { height: 1; color: $warning; padding: 0 1; }
    """

    def __init__(self, record: dict, options: list[dict]) -> None:
        """The party of the campaign `record`, picked from `options` (candidates())."""
        super().__init__()
        self.record = record
        self.options = options
        self.picks: list[dict] = []
        self.message = ""
        self.sub_title = f"{record['name']}: pick the party"

    @property
    def wanted(self) -> int:
        """How many fighters the party needs."""
        return self.record["party"]["size"]

    def compose(self) -> ComposeResult:
        """The header, the candidates beside the party, the message line, the footer."""
        yield Header()
        with Horizontal(id="partypanes"):
            ol = OptionList(*(self.label(o) for o in self.options), id="cands", classes="pane")
            ol.border_title = title_with_key(self.PANELS[0])
            yield ol
            with VerticalScroll(id="crew", classes="pane") as pane:
                pane.border_title = title_with_key(self.PANELS[1])
                yield Static(id="crewtext")
        yield Static("", id="partymsg")
        yield Footer()

    def label(self, o: dict) -> Text:
        """A candidate's line: the name, and "creature" for one that can come more than once."""
        out = Text(o["name"], style="bold")
        return out.append("  creature", "dim") if o["creature"] else out

    def on_mount(self) -> None:
        """The candidates focused, the party drawn."""
        self.query_one("#cands").focus()
        self.draw()
        self.app.ready = True

    def draw(self) -> None:
        """The party so far: its names (numbered as they will be), and how many are still to pick."""
        names = T.numbered([p["name"] for p in self.picks])
        text = Text(f"{len(self.picks)} of {self.wanted}\n\n", style="bold")
        for i, n in enumerate(names, 1):
            text.append(f"{i}. {n}\n")
        if self.record.get("briefing"):
            text.append(f"\n{self.record['briefing']}", "dim italic")
        self.query_one("#crewtext", Static).update(text)

    def say(self, text: str) -> None:
        """A line under the panes."""
        self.message = text
        self.query_one("#partymsg", Static).update(text)

    def action_add(self) -> None:
        """Space: the highlighted candidate joins the party (a sheet once; the party full: says so)."""
        ol = self.query_one("#cands", OptionList)
        if ol.highlighted is None:
            return
        o = self.options[ol.highlighted]
        if len(self.picks) >= self.wanted:
            self.say(f"the party is full ({self.wanted}): minus takes the last one off")
            return
        if not o["many"] and any(p is o for p in self.picks):
            self.say(f"{o['name']} is in the party already")
            return
        self.picks.append(o)
        self.say("")
        self.draw()

    def action_drop(self) -> None:
        """Minus: the last one picked leaves the party."""
        if self.picks:
            self.picks.pop()
            self.draw()

    def action_start(self) -> None:
        """Enter: the campaign starts with the party, once it is full."""
        if len(self.picks) < self.wanted:
            left = self.wanted - len(self.picks)
            self.say(f"pick {left} more for the party (space adds the highlighted one)")
            return
        self.app.exit([{"name": p["name"], "sheet": p["sheet"], "creature": p["creature"]} for p in self.picks])

    def action_back(self) -> None:
        """Esc: quit without starting."""
        self.app.exit(None)


class PartyApp(App):
    """The party picker, run before a new campaign's state exists; run() returns the picks, or None when quit."""

    HELP_GROUP = "Party picker"
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("ctrl+q", "quit", "Quit", priority=True),
        Binding("question_mark", "keys", "Keys"),
    ]
    CSS = CAMPAIGN_CSS

    def __init__(self, record: dict, fighters: str | Path) -> None:
        """The party of the campaign `record`, from its roster or the sheets of `fighters` and the creatures."""
        super().__init__()
        self.record = record
        self.options = candidates(record, fighters)
        self.ready = False  # True once the screen is up (for tests; the app never reads it)

    def on_mount(self) -> None:
        """The title, then the party screen."""
        self.title = "Brawl"
        self.push_screen(PartyScreen(self.record, self.options))

    def action_keys(self) -> None:
        """`?`: the keys screen, the party screen's keys first."""
        if isinstance(self.screen, F.KeysScreen):
            raise SkipAction
        groups = [(self.HELP_GROUP, F.binding_rows(self, self.BINDINGS))]
        if getattr(self.screen, "HELP_GROUP", None):
            groups.insert(0, (self.screen.HELP_GROUP, F.binding_rows(self, type(self.screen).BINDINGS)))
        self.push_screen(F.KeysScreen(groups))


# ---------------------------------------------------------------------------- the loop


def step_app(state: C.CampaignState, picks: list[str], args: argparse.Namespace) -> StepApp:
    """The next step set up as a scenario fight in its own folder (begun in the state), `picks` in its slots."""
    m = state.open_step(picks)
    st = state.step(state.current["step"])
    head = [f"{state.record['name']}: step {len(state.history) + 1}"] + ([st["briefing"]] if st.get("briefing") else [])
    return fight_app(m, Step(state, st["id"], m["names"]), head, args)


def fight_app(
    m: dict,
    step: StepRun,
    head: list[str],
    args: argparse.Namespace,
    *,
    cls: type[StepApp] = StepApp,
    scenario_state: dict | None = None,
) -> StepApp:
    """A run's fight set up as a scenario fight, as a `cls` (StepApp or a subclass).

    `m` is what the run opened ({folder, session, scenario, names, files, auto}, and for a peaceful place the `ground`
    it remembers; `dark`: a world's fight that starts at night gets the scene tag `dark`), `step` what it reports to,
    `head` the intro's first lines, `scenario_state` more of the scenario's state to start from (a peaceful place's
    `peace`).
    """
    sc = m["scenario"]
    grid = R.load_map(sc["map_path"])
    env = ",".join(t for t in [args.env or "", R.DARK if m.get("dark") else ""] if t)  # a fight at night is dark
    chars, sides, lethal, auto, zones, env, map_path, intro, refs = F.scenario_setup(
        m["session"], sc, m["files"], m["folder"], grid, env=env
    )
    if m.get("ground") is not None:  # the floor a peaceful place remembers, in place of the scenario's objects
        m["session"].set_ground(m["ground"])
    return cls(
        chars,
        env,
        args.seed,
        None if args.no_log else m["folder"] / F.LOG_FILE,
        m["folder"],
        sides=sides,
        lethal=lethal,
        attitudes=F.scenario_attitudes(sc, chars),
        auto=(auto - set(m["names"])) | m["auto"],  # the campaign says who the AI plays, not the slots
        zones=zones,
        map_path=map_path,
        intro=[*head, *intro],
        scenario=sc["path"],
        scenario_name=sc["name"],
        objectives=OB.defaults(sc),
        waves=sc["waves"],
        scenario_state={"refs": refs, **(scenario_state or {})},
        step=step,
        **FT.screen_options(args),
    )


def resumed_step_app(state: C.CampaignState, args: argparse.Namespace) -> StepApp:
    """The step in progress going on from its fight folder (fight.settings and fight.state)."""
    names = list(state.current["fighters"])
    return resumed_app(state.step_folder(), Step(state, state.current["step"], names), state.control, args)


def resumed_app(
    folder: Path, step: StepRun, control: dict[str, str], args: argparse.Namespace, *, cls: type[StepApp] = StepApp
) -> StepApp:
    """A run's fight going on from its folder: `step` what it reports to, `control` who the run's AI plays."""
    saved = F.load_settings(folder)
    grid = R.load_map(saved["map"])
    session = R.open_fight(folder, grid, saved["sheets"])
    chars = [session.join(R.load(f)) for f in saved["sheets"] if Path(f).is_file()]
    names = step.names
    auto = (set(saved["auto"]) - set(names)) | {n for n in names if control.get(n) == T.AI}
    return cls(
        chars,
        ",".join(sorted(session.state.env)),
        args.seed,
        None if args.no_log else folder / F.LOG_FILE,
        folder,
        sides=dict(session.state.sides),
        lethal=saved["lethal"],
        attitudes=saved["attitude"],
        auto=auto,
        zones={s: r for s, w in saved["zones"].items() if (r := F.zone_on(w, grid)) is not None},
        map_path=saved["map"],
        scenario=saved["scenario"],
        scenario_name=saved["scenario_name"],
        objectives=saved["objectives"],
        waves=saved["waves"],
        scenario_state=session.state.scenario or saved["scenario_state"] or {"round": saved["round"]},
        step=step,
        **FT.screen_options(args) | {"delay": saved["delay"] if args.delay is None else args.delay},
    )


def unfinished(state: C.CampaignState) -> bool:
    """A step begun and not recorded whose fight folder holds a fight to go on with.

    A step begun with no fight saved yet is dropped (saved): the campaign screen comes back.
    """
    folder = state.step_folder()
    if folder is None:
        return False
    if (folder / F.SETTINGS).exists():
        return True
    state.current = None
    state.save()
    return False


def play(state: C.CampaignState, args: argparse.Namespace) -> int:
    """The loop: the campaign screen, then the step it hands over, then the campaign screen again, until quit."""
    while True:
        if unfinished(state):
            app = resumed_step_app(state, args)
        else:
            picked = CampaignApp(state, tiles=args.tiles).run()
            if not picked:
                return 0
            by_sheet = {str(Path(state.sheet_for(n)).resolve()): n for n in state.living()}
            app = step_app(state, [by_sheet[str(Path(p).resolve())] for p in picked[1]], args)
        if app.run() != "campaign":
            return 0


def campaign_folder(logs: str | Path) -> Path:
    """A new campaign's folder under `logs`: `<date>_<time>_campaign`."""
    return Path(logs) / f"{dt.datetime.now().astimezone():%Y-%m-%d_%H%M%S}_campaign"


def set_auto(p: argparse.ArgumentParser, state: C.CampaignState, names: list[str]) -> None:
    """--auto NAME: each party fighter named goes to the AI (a name that isn't one: an error)."""
    for name in names:
        if (fid := state.find(name)) is None:
            p.error(f"--auto {name!r}: not the name of a party fighter")
        state.set_control(fid, T.AI)


def run_campaign(p: argparse.ArgumentParser, args: argparse.Namespace) -> int:
    """main() with --campaign: the file found and loaded, the party picked, the state started, then play()."""
    path = C.find_campaign(args.campaign, args.campaigns)
    if path is None:
        p.error(f"--campaign {args.campaign!r}: no such file, nor a campaign of that name in {args.campaigns}")
    try:
        record = C.load_campaign(path, args.scenarios)
    except SystemExit as e:
        p.error(f"--campaign: {e}")
    picks = PartyApp(record, args.fighters).run()
    if not picks:
        return 0
    state = C.CampaignState.start(campaign_folder(args.logs), record, picks)
    set_auto(p, state, args.auto)
    return play(state, args)


def resume_campaign(p: argparse.ArgumentParser, args: argparse.Namespace) -> int:
    """main() with --resume on a campaign's folder: its campaign screen, or its step in progress."""
    try:
        state = C.CampaignState.load(args.resume)
    except SystemExit as e:
        p.error(f"--resume: {e}")
    set_auto(p, state, args.auto)
    return play(state, args)
