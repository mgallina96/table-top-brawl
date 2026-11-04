"""A campaign on presenters: the party picker (`Party`), the campaign screen (`Campaign`), a step, the flow.

`fight --campaign NAME|PATH` (and the start menu's New campaign) loads the campaign (`campaign_record()`) and runs
`CampaignFlow.new()`: the party is picked, the campaign's state starts in a new folder, then the campaign screen,
which hands over the next step with the fighters picked for its slots (the slot screen, restricted to the living
party), the step's fight (a `StepFight`, ending at its outcome), then the campaign screen again. `--resume` on a
campaign's folder (`resume_campaign()`) opens the campaign screen, or the step in progress. Textual runs the flow one
app per screen (`fights.ui.fight.campaign`), the web host in one tab. The campaign's state is the engine's
`CampaignState` (src/fights/engine/campaign.py), saved in the campaign's folder. A world's place builds on the step
(`StepRun`, `StepFight`) and starts with the party picker.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, ClassVar, Protocol

from rich.text import Text

from fights.engine import campaign as C
from fights.engine import objectives as OB
from fights.engine import resolve as R
from fights.engine import tournament as T
from fights.engine.fightfiles import SETTINGS, load_settings, sheet_options
from fights.present import keys as KY
from fights.present import kit as K
from fights.present import tournament as PT
from fights.present.fight import screens as FD
from fights.present.fight import setup as FS
from fights.present.fight.screen import SIZE, FightPresenter
from fights.present.map.draw import load_tileset
from fights.present.presenter import Presenter, Program
from fights.present.scenario import Slots

if TYPE_CHECKING:
    import argparse
    from collections.abc import Callable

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
"""  # the campaign's apps' CSS (the world screen's starts with it): the layout engine's host CSS, and the slot map's
MESSAGE = {"height": "1", "color": "$warning", "padding": "0 1"}  # a screen's message line
CAMPAIGN = "campaign"  # what a step exits with to go back to the campaign screen
TITLE = "Brawl"


class StepRun(Protocol):
    """What a StepFight reports to: a campaign's step, or a world's place (ui/fight/world.py).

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
    """The step a StepFight plays: the campaign's state, the step's id and its fighters (ids) in slot order."""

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


# ---------------------------------------------------------------------------- a step


class StepFight(FightPresenter):
    """The fight screen for one step of a campaign (or a world's place): a scenario fight that ends at its outcome.

    The sub-title starts with the campaign and the step; the outcome is recorded in the campaign at once (the
    party's statuses, the presets' fates); Enter goes back to the campaign screen and K is refused; a recorded step
    can't be undone. A fight that stops with no outcome and nobody of the party able to act again is a loss. Who
    plays a party fighter is saved at once; their sides are locked.

    `HOOKS`: the step's own methods a Textual app over it may override (the world's place: `record_step()`), called
    through FightApp's hooks as FightLogic's are.
    """

    BINDINGS: ClassVar[list[KY.Binding]] = [
        *FightPresenter.BINDINGS,
        KY.Binding("enter", "campaign", "Back to the campaign", show=False, priority=True),
    ]
    OUTCOME_HINT = "Enter: back to the campaign."
    HOOKS = ("record_step", "party_fighter", "note_control")

    def __init__(
        self,
        setup: FS.FightSetup,
        size: tuple[int, int] = SIZE,
        *,
        step: StepRun,
        hooks: dict[str, Callable[..., object]] | None = None,
        owner_data: dict[str, object] | None = None,
    ) -> None:
        """The fight of `setup` as the campaign step (or the world's place) `step`."""
        self.step = step
        super().__init__(setup, size, hooks=hooks, owner_data=owner_data)

    def undo_refusal(self) -> str | None:
        """A recorded step can't be taken back (the campaign has moved on)."""
        return self.step.recorded_text if self.step.recorded() else None

    def update_subtitle(self) -> None:
        """The fight screen's sub-title, after the campaign and the step."""
        super().update_subtitle()
        self.show_sub_title(f"{self.step.title}  |  {self.sub_title}")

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

    def finish_scenario(
        self, outcome: dict, *, next_up: bool = True, again: bool = False, hint: str | None = None
    ) -> None:
        """The outcome: logged as for a scenario, then recorded in the campaign (once)."""
        super().finish_scenario(outcome, next_up=next_up, again=again, hint=hint)
        self.record_step()

    def record_step(self) -> None:
        """The step's outcome in the campaign, with the party's statuses and the presets' fates (once)."""
        if self.step.recorded():
            return
        statuses = {n: R.st(self.party_fighter(n)) for n in self.step.names}
        fates = OB.preset_fates(self.sc, dict(self.session.state.fighters))
        self.step.record_outcome(self.sc.outcome, statuses, fates)

    def ended(self) -> bool:
        """The step is over at its outcome (Enter goes back to the campaign)."""
        return bool(self.over and self.sc.outcome)

    def action_campaign(self) -> None:
        """Enter after the step's outcome: back to the campaign screen (before it, Enter does what it does)."""
        if not self.ended():
            raise KY.Skip
        self.close()
        if self.ctx is not None:
            self.ctx.exit(CAMPAIGN)

    def action_keep_going(self) -> None:
        """K: refused, a step ends at its outcome."""
        self.notify(NO_KEEP_GOING, severity="warning")

    def action_toggle_auto(self) -> None:
        """A: as in any fight, and a party fighter's new control saved in the campaign."""
        super().action_toggle_auto()
        self.note_control()

    def action_sides(self) -> None:
        """`g`: the sides screen, with the party's sides locked (their AI ticks saved in the campaign)."""
        sides = FD.Sides(
            self,
            locked=dict.fromkeys(self.step.names, self.step.side),
            locked_note=SIDES_LOCKED,
            on_ai=self.note_control,
        )
        self.open_sides(self.after_sides, sides)

    def note_control(self) -> None:
        """Each party fighter's control (the AI or the player) saved in the campaign when it changed."""
        for n in self.step.names:
            self.step.set_control(n, T.AI if n in self.auto else T.PLAYER)


# ---------------------------------------------------------------------------- the campaign screen's text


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


# ---------------------------------------------------------------------------- the campaign screen

PARTY = "party"


class Campaign(Presenter):
    """The campaign screen: the story so far, the party, the next step (or the ending).

    Enter pushes the slot screen for the next step (the living party, in party order by default, nobody twice),
    whose Enter ends the screen with (scenario path, sheet paths); `a` hands the highlighted fighter to the AI or
    takes them back (saved at once); ctrl+q quits (the state is saved): the screen ends with None.
    """

    HELP_GROUP = "Campaign"
    PANELS = (KY.Panel("story", "Story", "s"), KY.Panel(PARTY, "Party", "p"), KY.Panel("nextpane", "Next", "n"))
    BINDINGS: ClassVar[list[KY.Binding]] = [
        KY.Binding("enter", "play", "Play the next step", priority=True),
        KY.Binding("ctrl+q", "quit", "Quit", priority=True),  # second: where the app's ctrl+q showed in the footer
        KY.Binding("a", "toggle", "AI or you"),
        KY.Binding("question_mark", "keys", "Keys"),
        *KY.panel_bindings(PANELS),
    ]

    def __init__(self, state: C.CampaignState, *, tiles: str | None = None) -> None:
        """The campaign screen of `state` (`tiles`: the slot screen's map tileset)."""
        super().__init__()
        self.state = state
        self.tileset = load_tileset(tiles or "dark")
        self.highlighted[PARTY] = 0 if state.party else None
        self.focused = PARTY

    @property
    def sub_title(self) -> str:
        """The step to play, or the end."""
        if self.state.over:
            return "the end"
        return f"step {len(self.state.history) + 1}: {self.state.step(self.state.next)['scenario_name']}"

    def view(self) -> K.Root:
        """The header, the story beside the party over the next step, the message line, the footer."""
        state = self.state
        story, party, nxt = self.PANELS
        high = self.highlighted.get(PARTY)
        if state.party:
            high = min(high or 0, len(state.party) - 1)
            self.highlighted[PARTY] = high
        panes = K.Row(
            K.Pane(
                title=state.record["name"],
                key=story.key,
                body=(K.Static(story_text(state), id="storytext"),),
                id="story",
                scroll=True,
                style={"width": "1fr", "height": "1fr"},
            ),
            K.Column(
                K.Pane(
                    title=party.title,
                    key=party.key,
                    body=(
                        K.OptionList(
                            options=tuple(K.Option(n, fighter_line(state, n)) for n in state.party),
                            highlighted=high,
                            id=PARTY,
                            style={"height": "1fr"},
                        ),
                    ),
                ),
                K.Pane(
                    title=nxt.title,
                    key=nxt.key,
                    body=(K.Static(next_text(state), id="nexttext"),),
                    id="nextpane",
                    scroll=True,
                    style={"height": "1fr"},
                ),
                id="right",
                style={"width": "1fr", "height": "1fr"},
            ),
            id="campaignpanes",
            style={"height": "1fr"},
        )
        msg = K.Static(self.message, id="cmsg", style=MESSAGE)
        return K.Root(K.Header(title=TITLE, sub_title=self.sub_title), panes, msg, K.Footer())

    def highlighted_fighter(self) -> str | None:
        """The fighter highlighted in the party."""
        i = self.highlighted.get(PARTY)
        party = self.state.party
        return party[i] if i is not None and 0 <= i < len(party) else None

    def action_toggle(self) -> None:
        """`a`: the highlighted living fighter to the AI, or back to the player (saved at once)."""
        fid = self.highlighted_fighter()
        if fid is None or fid in self.state.dead:
            return
        self.state.set_control(fid, T.PLAYER if self.state.control.get(fid) == T.AI else T.AI)

    def slots(self) -> Slots:
        """The slot screen for the next step: its party slots (as many as the living party fills), the living party."""
        state = self.state
        living = state.living()
        st = state.step(state.next)
        sc = R.load_scenario(st["scenario"])
        mine = [s for s in sc["slots"] if s.get("side") == st["side"]][: len(living)]
        options = [(state.name_of(n), str(Path(state.sheet_for(n)).resolve())) for n in living]
        given = [p for _, p in options[: len(mine)]]
        return Slots(sc | {"slots": mine}, options, given, back=True, tileset=self.tileset, quit_keys=True)

    def action_play(self) -> None:
        """Enter: the slot screen for the next step (over: says so); Enter there plays it."""
        if self.state.over:
            self.say(OVER)
            return
        if self.ctx is not None:
            self.ctx.push(self.slots())

    def action_quit(self) -> None:
        """ctrl+q: the campaign screen closes (the state is saved), the run ends."""
        if self.ctx is not None:
            self.ctx.exit(None)

    def action_keys(self) -> None:
        """`?`: the keys screen."""
        if self.ctx is not None:
            self.ctx.show_keys()


# ---------------------------------------------------------------------------- the party picker


def candidates(record: dict, fighters: str | Path) -> list[dict]:
    """Who the party can be picked from: the roster, else every sheet of `fighters` and every common creature.

    Each {name, sheet, creature, many}: `many` a creature (any number of it; a sheet at most once).
    """
    roster = record["party"]["roster"]
    if roster is not None:
        return [r | {"many": bool(r["creature"])} for r in roster]
    out = [{"name": n, "sheet": p, "creature": None, "many": False} for n, p in sheet_options(fighters)]
    out += [
        {"name": t.get("name", t["id"]), "sheet": None, "creature": t["id"], "many": True}
        for t in R.common_creatures()
        if t.get("id") and not R.fixed(t)
    ]
    return out


CANDS = "cands"


def candidate_label(o: dict) -> Text:
    """A candidate's line: the name, and "creature" for one that can come more than once."""
    out = Text(o["name"], style="bold")
    return out.append("  creature", "dim") if o["creature"] else out


class Party(Presenter):
    """The party picker: who can come beside the party so far.

    Space adds the highlighted fighter (a sheet once, a creature any number of times), minus takes the last one off,
    Enter starts the campaign once the party is full (else says how many are missing): the screen ends with the
    picks. Esc quits (nothing is written): it ends with None.
    """

    HELP_GROUP = "Party"
    PANELS = (KY.Panel(CANDS, "Fighters", "f"), KY.Panel("crew", "Party", "p"))
    BINDINGS: ClassVar[list[KY.Binding]] = [
        KY.Binding("enter", "start", "Start the campaign", priority=True),
        KY.Binding("space", "add", "Add to the party"),
        KY.Binding("minus", "drop", "Take the last one off"),
        KY.Binding("escape", "back", "Quit"),
        *KY.panel_bindings(PANELS),
    ]

    def __init__(self, record: dict, options: list[dict]) -> None:
        """The party of the campaign `record` (or a world), picked from `options` (candidates())."""
        super().__init__()
        self.record = record
        self.options = options
        self.picks: list[dict] = []
        self.highlighted[CANDS] = 0 if options else None
        self.focused = CANDS

    @property
    def wanted(self) -> int:
        """How many fighters the party needs."""
        return self.record["party"]["size"]

    @property
    def sub_title(self) -> str:
        """`<campaign>: pick the party`."""
        return f"{self.record['name']}: pick the party"

    def crew_text(self) -> Text:
        """The party so far: its names (numbered as they will be), and how many are still to pick."""
        names = T.numbered([p["name"] for p in self.picks])
        text = Text(f"{len(self.picks)} of {self.wanted}\n\n", style="bold")
        for i, n in enumerate(names, 1):
            text.append(f"{i}. {n}\n")
        if self.record.get("briefing"):
            text.append(f"\n{self.record['briefing']}", "dim italic")
        return text

    def view(self) -> K.Root:
        """The header, the candidates beside the party, the message line, the footer."""
        cands, crew = self.PANELS
        panes = K.Row(
            K.Pane(
                title=cands.title,
                key=cands.key,
                body=(
                    K.OptionList(
                        options=tuple(K.Option(f"cand{i}", candidate_label(o)) for i, o in enumerate(self.options)),
                        highlighted=self.highlighted.get(CANDS),
                        id=CANDS,
                        style={"width": "1fr", "height": "1fr"},
                    ),
                ),
            ),
            K.Pane(
                title=crew.title,
                key=crew.key,
                body=(K.Static(self.crew_text(), id="crewtext"),),
                id="crew",
                scroll=True,
                style={"width": "1fr", "height": "1fr"},
            ),
            id="partypanes",
            style={"height": "1fr"},
        )
        msg = K.Static(self.message, id="partymsg", style=MESSAGE)
        return K.Root(K.Header(title=TITLE, sub_title=self.sub_title), panes, msg, K.Footer())

    def action_add(self) -> None:
        """Space: the highlighted candidate joins the party (a sheet once; the party full: says so)."""
        i = self.highlighted.get(CANDS)
        if i is None or not 0 <= i < len(self.options):
            return
        o = self.options[i]
        if len(self.picks) >= self.wanted:
            self.say(f"the party is full ({self.wanted}): minus takes the last one off")
            return
        if not o["many"] and any(p is o for p in self.picks):
            self.say(f"{o['name']} is in the party already")
            return
        self.picks.append(o)
        self.say("")

    def action_drop(self) -> None:
        """Minus: the last one picked leaves the party."""
        if self.picks:
            self.picks.pop()

    def action_start(self) -> None:
        """Enter: the campaign starts with the party, once it is full."""
        if len(self.picks) < self.wanted:
            left = self.wanted - len(self.picks)
            self.say(f"pick {left} more for the party (space adds the highlighted one)")
            return
        if self.ctx is not None:
            self.ctx.exit([{"name": p["name"], "sheet": p["sheet"], "creature": p["creature"]} for p in self.picks])

    def action_back(self) -> None:
        """Esc: quit without starting."""
        if self.ctx is not None:
            self.ctx.exit(None)


class PartyPicker(Program):
    """The party picker's program (run before a new campaign's state exists): ctrl+q and `?`, "Party picker"."""

    TITLE = TITLE
    HELP_GROUP = "Party picker"

    def __init__(self, record: dict, fighters: str | Path) -> None:
        """The party of the campaign `record`, from its roster or the sheets of `fighters` and the creatures."""
        self.party = Party(record, candidates(record, fighters))

    @classmethod
    def of(cls, party: Party) -> PartyPicker:
        """The program of a party picker built already (a flow's)."""
        program = cls.__new__(cls)
        program.party = party
        return program

    def first(self) -> Party:
        """The party picker."""
        return self.party


# ---------------------------------------------------------------------------- the set-up


def fight_setup(
    m: dict, head: list[str], args: argparse.Namespace, *, scenario_state: dict | None = None
) -> FS.FightSetup:
    """A run's fight set up as a scenario fight (what a StepFight, or the world's place, is built with).

    `m` is what the run opened ({folder, session, scenario, names, files, auto}, and for a peaceful place the `ground`
    it remembers; `dark`: a world's fight that starts at night gets the scene tag `dark`), `head` the intro's first
    lines, `scenario_state` more of the scenario's state to start from (a peaceful place's `peace`).
    """
    sc = m["scenario"]
    grid = R.load_map(sc["map_path"])
    env = ",".join(t for t in [args.env or "", R.DARK if m.get("dark") else ""] if t)  # a fight at night is dark
    chars, sides, lethal, auto, zones, env, map_path, intro, refs = FS.scenario_setup(
        m["session"], sc, m["files"], m["folder"], grid, env=env
    )
    if m.get("ground") is not None:  # the floor a peaceful place remembers, in place of the scenario's objects
        m["session"].set_ground(m["ground"])
    return FS.FightSetup(
        chars=chars,
        env=env,
        seed=args.seed,
        log_path=None if args.no_log else m["folder"] / FS.LOG_FILE,
        creature_dir=m["folder"],
        sides=sides,
        lethal=lethal,
        attitudes=FS.scenario_attitudes(sc, chars),
        auto=(auto - set(m["names"])) | m["auto"],  # the campaign says who the AI plays, not the slots
        zones=zones,
        map_path=map_path,
        intro=[*head, *intro],
        scenario=sc["path"],
        scenario_name=sc["name"],
        objectives=OB.defaults(sc),
        waves=sc["waves"],
        scenario_state={"refs": refs, **(scenario_state or {})},
        **PT.screen_options(args),
    )


def resumed_setup(folder: Path, names: list[str], control: dict[str, str], args: argparse.Namespace) -> FS.FightSetup:
    """A run's fight going on from its folder: `names` the run's fighters, `control` who the run's AI plays."""
    saved = load_settings(folder)
    grid = R.load_map(saved["map"])
    session = R.open_fight(folder, grid, saved["sheets"])
    chars = [session.join(R.load(f)) for f in saved["sheets"] if Path(f).is_file()]
    auto = (set(saved["auto"]) - set(names)) | {n for n in names if control.get(n) == T.AI}
    return FS.FightSetup(
        chars=chars,
        env=",".join(sorted(session.state.env)),
        seed=args.seed,
        log_path=None if args.no_log else folder / FS.LOG_FILE,
        creature_dir=folder,
        sides=dict(session.state.sides),
        lethal=saved["lethal"],
        attitudes=saved["attitude"],
        auto=auto,
        zones={s: r for s, w in saved["zones"].items() if (r := FS.zone_on(w, grid)) is not None},
        map_path=saved["map"],
        scenario=saved["scenario"],
        scenario_name=saved["scenario_name"],
        objectives=saved["objectives"],
        waves=saved["waves"],
        scenario_state=session.state.scenario or saved["scenario_state"] or {"round": saved["round"]},
        **PT.screen_options(args) | {"delay": saved["delay"] if args.delay is None else args.delay},
    )


def step_setup(state: C.CampaignState, picks: list[str], args: argparse.Namespace) -> tuple[FS.FightSetup, Step]:
    """The next step set up as a scenario fight in its own folder (begun in the state), `picks` in its slots."""
    m = state.open_step(picks)
    st = state.step(state.current["step"])
    head = [f"{state.record['name']}: step {len(state.history) + 1}"] + ([st["briefing"]] if st.get("briefing") else [])
    return fight_setup(m, head, args), Step(state, st["id"], m["names"])


def resumed_step_setup(state: C.CampaignState, args: argparse.Namespace) -> tuple[FS.FightSetup, Step]:
    """The step in progress going on from its fight folder (fight.settings and fight.state)."""
    names = list(state.current["fighters"])
    step = Step(state, state.current["step"], names)
    return resumed_setup(state.step_folder(), names, state.control, args), step


def unfinished(state: C.CampaignState) -> bool:
    """A step begun and not recorded whose fight folder holds a fight to go on with.

    A step begun with no fight saved yet is dropped (saved): the campaign screen comes back.
    """
    folder = state.step_folder()
    if folder is None:
        return False
    if (folder / SETTINGS).exists():
        return True
    state.current = None
    state.save()
    return False


def campaign_folder(logs: str | Path) -> Path:
    """A new campaign's folder under `logs`: `<date>_<time>_campaign`."""
    return Path(logs) / f"{dt.datetime.now().astimezone():%Y-%m-%d_%H%M%S}_campaign"


def set_auto(p: argparse.ArgumentParser, state: C.CampaignState, names: list[str]) -> None:
    """--auto NAME: each party fighter named goes to the AI (a name that isn't one: an error)."""
    for name in names:
        if (fid := state.find(name)) is None:
            p.error(f"--auto {name!r}: not the name of a party fighter")
        state.set_control(fid, T.AI)


def campaign_record(p: argparse.ArgumentParser, args: argparse.Namespace) -> dict:
    """--campaign: the file found and loaded (the errors are `p.error()`'s)."""
    path = C.find_campaign(args.campaign, args.campaigns)
    if path is None:
        p.error(f"--campaign {args.campaign!r}: no such file, nor a campaign of that name in {args.campaigns}")
    try:
        record = C.load_campaign(path, args.scenarios)
    except SystemExit as e:
        p.error(f"--campaign: {e}")
    return record


def start_campaign(
    p: argparse.ArgumentParser, args: argparse.Namespace, record: dict, picks: list[dict]
) -> C.CampaignState:
    """A new campaign's state for the party `picks`, in a new folder, `--auto` names to the AI."""
    state = C.CampaignState.start(campaign_folder(args.logs), record, picks)
    set_auto(p, state, args.auto)
    return state


def resume_campaign(p: argparse.ArgumentParser, args: argparse.Namespace) -> C.CampaignState:
    """--resume on a campaign's folder: its state, `--auto` names to the AI."""
    try:
        state = C.CampaignState.load(args.resume)
    except SystemExit as e:
        p.error(f"--resume: {e}")
    set_auto(p, state, args.auto)
    return state


# ---------------------------------------------------------------------------- the flow


def step_fight(state: C.CampaignState, picks: list[str], args: argparse.Namespace) -> StepFight:
    """The next step begun and set up as its StepFight, `picks` (fighter ids) in its slots."""
    setup, step = step_setup(state, picks, args)
    return StepFight(setup, step=step)


def resumed_step_fight(state: C.CampaignState, args: argparse.Namespace) -> StepFight:
    """The step in progress as its StepFight, going on from its fight folder."""
    setup, step = resumed_step_setup(state, args)
    return StepFight(setup, step=step)


class CampaignFlow(Program):
    """The run of a campaign: (a new one's party picker,) the campaign screen, the step it hands over, the screen again.

    `first()` is the party picker for a new campaign (`new()`: no state before its picks, and Esc writes nothing),
    else the step in progress, else the campaign screen; `next(value)` follows the screen that ended with `value`
    (the party's picks: the state started, the campaign screen; the slot screen's (scenario, sheets): the step; a
    step's "campaign": the campaign screen), None when the run is over (quit, Esc on the party picker). The party
    picker has the app-level ctrl+q and `?` ("Party picker"); the other screens have their own.
    """

    TITLE = TITLE
    BINDINGS = ()

    def __init__(
        self,
        state: C.CampaignState | None,
        args: argparse.Namespace,
        *,
        p: argparse.ArgumentParser | None = None,
        record: dict | None = None,
    ) -> None:
        """The run of `state` (None: a new campaign of `record`, its party picked first) with the fight options."""
        self.state, self.args, self.p, self.record = state, args, p, record
        self.current: Presenter | None = None

    @classmethod
    def new(cls, p: argparse.ArgumentParser, args: argparse.Namespace, record: dict) -> CampaignFlow:
        """A new campaign of `record`: the party picker first, the state started from its picks."""
        return cls(None, args, p=p, record=record)

    def show(self, presenter: Presenter | None) -> Presenter | None:
        """`presenter` is the screen now; the party picker has the app-level keys, the others their own."""
        self.current = presenter
        party = isinstance(presenter, Party)
        self.BINDINGS = Program.BINDINGS if party else ()
        self.HELP_GROUP = PartyPicker.HELP_GROUP if party else None
        return presenter

    def first(self) -> Presenter:
        """The party picker (a new campaign), the step in progress, else the campaign screen."""
        if self.state is None:
            record = self.record or {}
            return self.show(Party(record, candidates(record, self.args.fighters)))  # type: ignore[return-value]
        return self.show(self.screen())  # type: ignore[return-value]

    def screen(self) -> Presenter:
        """The step in progress (resumed), else the campaign screen (the state is started by then)."""
        if self.state is not None and unfinished(self.state):
            return resumed_step_fight(self.state, self.args)
        return Campaign(self.state, tiles=self.args.tiles)  # type: ignore[arg-type]

    def next(self, value: object) -> Presenter | None:  # noqa: PLR0911  one return per screen and its answers
        """What follows the screen that ended with `value` (see the class's docstring)."""
        cur = self.current
        if isinstance(cur, Party):
            if not value:
                return self.show(None)
            try:
                self.state = start_campaign(self.p or _Strict(), self.args, cur.record, value)  # type: ignore[arg-type]
            except SystemExit:
                if self.p is not None:
                    raise
                return self.show(None)  # no parser to say it with: the run ends
            return self.show(self.screen())
        if isinstance(cur, Campaign):
            if not value:
                return self.show(None)
            state = cur.state
            by_sheet = {str(Path(state.sheet_for(n)).resolve()): n for n in state.living()}
            _, files = value  # type: ignore[misc]
            return self.show(step_fight(state, [by_sheet[str(Path(f).resolve())] for f in files], self.args))
        if value != CAMPAIGN:
            return self.show(None)
        return self.show(self.screen())


class _Strict:
    """A parser stand-in whose error() raises (a flow started with no parser)."""

    def error(self, message: str) -> None:
        """Raise SystemExit with `message`."""
        raise SystemExit(message)
