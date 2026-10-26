"""A tournament on the fight screen: the bracket (TournamentApp), a match (MatchApp) and the loop between them.

`fight.py --tournament NAME|PATH` (and `--resume` on a tournament's folder) calls `run_tournament()`: the bracket app
runs, returns the next match to play, the match runs as a `MatchApp` (the fight screen on the round's scenario with
the two participants in its slots), then the bracket runs again, one app at a time. Auto-play's pause is one switch
for the whole run: on at the start, carried from the bracket into each match and back. The tournament's state is the
engine's `TournamentState` (src/fights/engine/tournament.py), saved in the tournament's folder.
"""

from __future__ import annotations

import datetime as dt
import json
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, ClassVar

from rich.text import Text
from textual import events
from textual.actions import SkipAction
from textual.app import App, ComposeResult
from textual.binding import Binding, BindingType
from textual.containers import Horizontal, VerticalScroll
from textual.widgets import Footer, Header, OptionList, Static
from textual.widgets.option_list import Option

from fights import fight as F
from fights.engine import objectives as OB
from fights.engine import resolve as R
from fights.engine import tournament as T

if TYPE_CHECKING:
    import argparse

    from textual.widgets import Checkbox, Input

MIN_TIMER = 0.01  # seconds: Textual's timers refuse 0 (an AI delay of 0 still waits this long)
RETURN_FACTOR = 3  # an unattended match goes back to the bracket this many AI delays after its outcome
SIDES_LOCKED = "sides are set by the match"
NO_KEEP_GOING = "A tournament match ends at its outcome"
PAUSED_NOTE = "Auto-play is paused: p resumes, . plays one turn"
HOW_WON = {  # how a match was won (the objective's type, or the referee), in the bracket's words
    "last_side": "last one standing",
    "defeat": "beat every foe",
    "survive": "held out",
    "escape": "got away",
    "reach": "got there",
    "take": "took the prize",
    "protect": "the other side lost its charge",
    "tiebreak": "the referee's call",
}


@dataclass
class Match:
    """The match a MatchApp plays: the tournament's state, the stage and match (from 0) and the two participants."""

    state: T.TournamentState
    stage: int
    index: int
    names: list[str]
    sides: dict[str, str]

    def title(self) -> str:
        """The stage and the match in words: "Semifinal · Match 1 of 2"."""
        count = len(self.state.stages[self.stage]["matches"])
        return f"{self.state.stage_label(self.stage)} · Match {self.index + 1} of {count}"


class MatchSidesScreen(F.SidesScreen):
    """The sides screen in a match: the AI toggles go to the tournament at once; a participant's side can't change."""

    def on_input_changed(self, ev: Input.Changed) -> None:
        """A participant's side typed: refused (the slots decide it); anyone else's goes to the sides screen."""
        side = self.app.match.sides.get(ev.input.name)
        if side is not None and ev.value.strip() != side:
            ev.prevent_default()
            ev.input.value = side
            self.app.notify(SIDES_LOCKED, severity="warning")

    def on_checkbox_changed(self, ev: Checkbox.Changed) -> None:
        """The AI checkbox toggled: kept for this fight and, for a participant, saved in the tournament at once."""
        ev.prevent_default()
        if ev.value:
            self.app.auto.add(ev.checkbox.name)
        else:
            self.app.auto.discard(ev.checkbox.name)
        self.app.note_control()


class MatchApp(F.FightApp):
    """The fight screen for one tournament match: a scenario fight that ends at its outcome.

    The sub-title starts with the stage and the match; the outcome (or the referee's call when the match can't end,
    or reaches the tournament's round limit) is recorded in the tournament at once; Enter goes back to the bracket and
    K is refused; an unattended match (auto-play not paused) goes back by itself. Who plays a participant stays free
    (A, the sides screen) and every change is saved in the tournament; their sides are locked. It starts with
    auto-play paused when `paused` (the tournament's switch); `auto_paused` at its end is the switch the bracket gets.
    """

    BINDINGS: ClassVar[list[BindingType]] = [
        *F.FightApp.BINDINGS,
        Binding("enter", "bracket", "Back to the bracket", show=False, priority=True),
    ]
    OUTCOME_HINT = "Enter: back to the bracket."

    def __init__(self, *args: object, match: Match, paused: bool = False, **kw: object) -> None:
        """The fight of FightApp(*args, **kw) as the tournament match `match`, auto-play paused when `paused`."""
        super().__init__(*args, **kw)
        self.match = match
        self.taken = False  # the player took a participant back from the AI during the match
        self.auto_paused = paused
        if paused and self.auto:
            self.pending_log.append(PAUSED_NOTE)

    def update_subtitle(self) -> None:
        """The fight screen's sub-title, after the stage and the match."""
        super().update_subtitle()
        self.sub_title = f"{self.match.title()}  |  {self.sub_title}"

    def participant(self, name: str) -> dict:
        """A participant as a fighter: in the fight, else (fled) their status as the fight state keeps it."""
        found = next((c for c in self.chars if c["name"] == name), None)
        if found is not None:
            return found
        return {
            "name": name,
            "current_status": dict((R.FIGHT or {}).get("status", {}).get(name) or {"hp": 0, "max_hp": 1}),
        }

    def scenario_tick(
        self, ended_turn: dict | None = None, *, round_started: bool = False, next_up: bool = True
    ) -> bool:
        """The scenario's waves and objectives, then the referee when the match can't end or reached its limit."""
        if super().scenario_tick(ended_turn, round_started=round_started, next_up=next_up):
            return True
        if self.over or self.sc.outcome:
            return False
        limit = self.match.state.record.get("round_limit")
        if (round_started and limit and self.round_no > limit) or T.stalled(self.chars):
            self.referee(next_up=next_up)
            return True
        return False

    def finish(self) -> None:
        """Nobody left to fight on with and no outcome: the referee calls it (a match always has a winner)."""
        if self.sc.outcome is None:
            self.referee()
        else:
            super().finish()

    def referee(self, *, next_up: bool = True) -> None:
        """The tiebreak decides the match: the larger share of max HP left, then the tournament's coin."""
        a, b = (self.participant(n) for n in self.match.names)
        w = T.tiebreak(a, b, self.match.state.rng())
        self.finish_scenario(T.referee_outcome(self.match.sides[w["name"]]), next_up=next_up)

    def finish_scenario(self, outcome: dict, *, next_up: bool = True, again: bool = False) -> None:
        """The outcome: logged as for a scenario, recorded in the tournament, and back by itself when unattended."""
        super().finish_scenario(outcome, next_up=next_up, again=again)
        m = self.match
        if m.state.match(m.stage, m.index)["winner"] is None:
            winner = T.winner_of(outcome, m.sides) or m.names[0]
            statuses = {n: self.participant(n)["current_status"] for n in m.names}
            m.state.record_result(m.stage, m.index, winner, outcome, statuses)
        if self.unattended():
            self.set_timer(max(self.delay * RETURN_FACTOR, MIN_TIMER), self.back_unattended)

    def unattended(self) -> bool:
        """Both participants are on the AI, nobody took either back during the match and auto-play isn't paused."""
        return not self.taken and not self.auto_paused and all(n in self.auto for n in self.match.names)

    def back_unattended(self) -> None:
        """Back to the bracket after an unattended match's outcome (unless the player took over since)."""
        if self.unattended():
            self.exit("bracket")

    def action_bracket(self) -> None:
        """Enter after the outcome: back to the bracket (before it, Enter does what it does in the fight)."""
        if not (self.over and self.sc.outcome):
            raise SkipAction
        self.exit("bracket")

    def action_keep_going(self) -> None:
        """K: refused, a tournament match ends at its outcome."""
        self.notify(NO_KEEP_GOING, severity="warning")

    def action_pause_auto(self) -> None:
        """`p`: as in any fight; resumed after an unattended match's outcome, back to the bracket by itself."""
        super().action_pause_auto()
        if self.over and self.sc.outcome and self.unattended():
            self.set_timer(max(self.delay * RETURN_FACTOR, MIN_TIMER), self.back_unattended)

    def action_toggle_auto(self) -> None:
        """A: as in any fight, and a participant's new control saved in the tournament."""
        super().action_toggle_auto()
        self.note_control()

    def action_sides(self) -> None:
        """`g`: the sides screen, with the participants' sides locked."""
        self.push_screen(MatchSidesScreen(), lambda _: self.after_sides())

    def note_control(self) -> None:
        """Each participant's control (the AI or the player) saved in the tournament when it changed."""
        for n in self.match.names:
            who = T.AI if n in self.auto else T.PLAYER
            if self.match.state.set_control(n, who) and who == T.PLAYER:
                self.taken = True


# ---------------------------------------------------------------------------- the bracket


def participant_hp(state: T.TournamentState, name: str) -> tuple[int, int]:
    """(HP, max HP) a participant goes into their next match with (fresh before their first)."""
    s = state.status.get(name)
    if s is None:
        s = R.fresh_status(json.loads(Path(state.sheet_for(name)).read_text(encoding="utf-8")))
    return s["hp"], s["max_hp"]


def match_lines(state: T.TournamentState, si: int, mi: int, *, next_up: bool) -> Text:
    """A match in the bracket: the two names (the winner marked), how it was won; the next match highlighted."""
    m = state.match(si, mi)
    text = Text()
    for name in m["slots"]:
        won = m["winner"] == name
        style = "reverse bold" if next_up else ("bold green" if won else ("dim" if m["winner"] else ""))
        text.append(("✓ " if won else "  ") + name, style)
        text.append("\n")
    if m["winner"]:
        text.append("  " + HOW_WON.get(m["how"], str(m["how"])), "dim italic")
    elif next_up:
        text.append("  next", "bold")
    return text


def bracket_text(state: T.TournamentState, si: int) -> Text:
    """Stage `si` as a column: its name, then each match."""
    nxt = state.next_match()
    text = Text(state.stage_label(si), style="bold underline")
    for mi in range(len(state.stages[si]["matches"])):
        text.append("\n\n")
        text.append_text(match_lines(state, si, mi, next_up=nxt == (si, mi)))
    return text


class TournamentApp(App):
    """The bracket screen: each stage so far as a column, the next match highlighted, the participants still in.

    Enter plays the next match, `a` hands the selected participant to the AI or takes them back, `A` does it for
    everyone, `p` pauses auto-play or resumes it, `q` quits (the state is saved). Unless auto-play is paused (`paused`,
    the tournament's switch, which the next match gets), a next match with both participants on the AI starts by
    itself after the delay; any other key but Enter pauses it. run() returns "play", or None when quit.
    """

    HELP_GROUP = "Bracket"
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("enter", "play", "Play the next match", priority=True),
        Binding("a", "toggle", "AI or you"),
        Binding("A", "toggle_all", "Everyone to the AI, or back"),
        Binding("p", "pause", "Pause or resume auto-play"),
        Binding("q", "quit", "Quit"),
        Binding("ctrl+q", "quit", "Quit", show=False, priority=True),
        Binding("question_mark", "keys", "Keys"),
    ]
    CSS = """
    #bracket { height: 1fr; }
    #stages { width: 1fr; height: 1fr; border: round $primary; padding: 0 1; }
    .stage { width: auto; min-width: 24; margin-right: 3; }
    #people { width: 44; height: 1fr; border: round $secondary; }
    #people:focus { border: round $warning; }
    #brmsg { height: 1; color: $warning; padding: 0 1; }
    * { scrollbar-size-vertical: 1; }
    """

    def __init__(self, state: T.TournamentState, *, delay: float = F.DELAY, paused: bool = True) -> None:
        """The bracket of `state`; an all-AI next match starts after `delay` seconds unless auto-play is `paused`."""
        super().__init__()
        self.state = state
        self.delay = delay
        self.paused = paused  # auto-play paused: no automatic start (p resumes it)
        self.timer = None
        self.ready = False  # True once the screen is up (for tests; the app never reads it)

    def compose(self) -> ComposeResult:
        """The header, the stages beside the participants, the message line and the footer."""
        yield Header()
        with Horizontal(id="bracket"):
            yield VerticalScroll(Horizontal(id="stagerow"), id="stages")
            yield OptionList(id="people")
        yield Static("", id="brmsg")
        yield Footer()

    def on_mount(self) -> None:
        """Draw the bracket and arm the automatic start."""
        self.title = "Brawl"
        self.query_one("#stages").border_title = self.state.record["name"]
        self.query_one("#people", OptionList).border_title = "Still in"
        self.draw()
        self.query_one("#people").focus()
        self.arm()
        self.ready = True

    def draw(self) -> None:
        """The stages, the participants and the sub-title, from the state."""
        row = self.query_one("#stagerow", Horizontal)
        row.remove_children()
        stages = [Static(bracket_text(self.state, i), classes="stage") for i in range(len(self.state.stages))]
        for i in range(len(self.state.stages), len(self.state.record["rounds"])):  # the rounds still to draw
            later = Text(self.state.stage_label(i), style="bold underline")
            later.append(f"\n\n  drawn after the {self.state.stage_label(i - 1).lower()}", "dim italic")
            stages.append(Static(later, classes="stage"))
        row.mount_all(stages)
        people = self.query_one("#people", OptionList)
        keep = people.highlighted
        people.clear_options()
        people.add_options([Option(self.person_line(n), id=n) for n in self.state.remaining()])
        people.highlighted = min(keep or 0, people.option_count - 1) if people.option_count else None
        nxt = self.state.next_match()
        if self.state.winner:
            self.sub_title = f"{self.state.winner} wins the tournament"
        elif nxt:
            a, b = self.state.match(*nxt)["slots"]
            self.sub_title = f"Next: {a} vs {b}  ({self.state.stage_label(nxt[0])})"

    def person_line(self, name: str) -> Text:
        """A participant still in: name, HP going into their next match, who controls them."""
        hp, top = participant_hp(self.state, name)
        who = "AI" if self.state.control.get(name) == T.AI else "you"
        text = Text(f"{name[:24]:<24} ")
        text.append(f"HP {hp}/{top}".ljust(11), "dim")
        text.append(who, "magenta" if who == "AI" else "bold")
        return text

    def say(self, text: str) -> None:
        """A line under the bracket."""
        self.query_one("#brmsg", Static).update(text)

    def all_ai_next(self) -> bool:
        """Both participants of the next match are on the AI."""
        nxt = self.state.next_match()
        return nxt is not None and all(self.state.control.get(n) == T.AI for n in self.state.match(*nxt)["slots"])

    def arm(self) -> None:
        """Start the next match after the delay when both its participants are on the AI (and no key paused it)."""
        if self.timer is not None:
            self.timer.stop()
            self.timer = None
        if self.all_ai_next() and not self.paused:
            self.timer = self.set_timer(max(self.delay, MIN_TIMER), self.action_play)
            self.say("Both on the AI: the match starts by itself (any key pauses)")
        elif self.paused:
            self.say("Auto-play paused: Enter plays the next match, p resumes")
        else:
            self.say("")

    async def on_event(self, event: events.Event) -> None:
        """Any key but Enter and `p` pauses auto-play while the automatic start is armed."""
        if isinstance(event, events.Key) and self.timer is not None and event.key not in {"enter", "p"}:
            self.paused = True
            self.arm()
        await super().on_event(event)

    def action_pause(self) -> None:
        """`p`: pause auto-play, or resume it (the next match starts paused or not, and comes back to wait or not)."""
        self.paused = not self.paused
        self.arm()

    def action_play(self) -> None:
        """Enter: play the next match (the bracket closes with "play")."""
        if self.state.next_match() is None:
            self.say("The tournament is over" + (f": {self.state.winner} wins" if self.state.winner else ""))
            return
        self.exit("play")

    def selected(self) -> str | None:
        """The participant highlighted in the list."""
        people = self.query_one("#people", OptionList)
        if people.highlighted is None:
            return None
        return people.get_option_at_index(people.highlighted).id

    def action_toggle(self) -> None:
        """`a`: the selected participant to the AI, or back to the player (saved at once)."""
        name = self.selected()
        if name is None:
            return
        self.state.set_control(name, T.PLAYER if self.state.control.get(name) == T.AI else T.AI)
        self.draw()
        self.arm()

    def action_toggle_all(self) -> None:
        """`A`: everyone still in to the AI, or, when they all are already, everyone back to the player."""
        names = self.state.remaining()
        who = T.PLAYER if all(self.state.control.get(n) == T.AI for n in names) else T.AI
        for n in names:
            self.state.set_control(n, who)
        self.draw()
        self.arm()

    def action_keys(self) -> None:
        """`?`: the keys screen."""
        if isinstance(self.screen, F.KeysScreen):
            raise SkipAction
        self.push_screen(F.KeysScreen([(self.HELP_GROUP, F.binding_rows(self, self.BINDINGS))]))


# ---------------------------------------------------------------------------- the loop


def match_seed(state: T.TournamentState, si: int, mi: int) -> int:
    """A match's dice seed, from the tournament's (so a tournament replays its matches' dice too)."""
    return (state.seed * 64 + si) * 64 + mi


def match_app(
    state: T.TournamentState, si: int, mi: int, args: argparse.Namespace, *, paused: bool = False
) -> MatchApp:
    """Match (si, mi) set up as a scenario fight in its own folder (begun in the state), auto-play `paused`."""
    state.begin(si, mi)
    m = state.open_match(si, mi)
    sc = m["scenario"]
    grid = R.load_map(sc["map_path"])
    chars, sides, lethal, auto, zones, env, map_path, intro, refs = F.scenario_setup(
        sc, m["files"], m["folder"], grid, env=args.env
    )
    match = Match(state, si, mi, m["names"], m["sides"])
    intro = [f"{state.record['name']}: {match.title()}: {' vs '.join(m['names'])}", *intro]
    return MatchApp(
        chars,
        env,
        match_seed(state, si, mi),
        None if args.no_log else m["folder"] / F.LOG_FILE,
        m["folder"],
        sides=sides,
        lethal=lethal,
        auto=(auto - set(m["names"])) | m["auto"],  # the tournament says who the AI plays, not the slots
        zones=zones,
        map_path=map_path,
        intro=intro,
        scenario=sc["path"],
        scenario_name=sc["name"],
        objectives=OB.defaults(sc),
        waves=sc["waves"],
        scenario_state={"refs": refs},
        match=match,
        paused=paused,
        **screen_options(args),
    )


def screen_options(args: argparse.Namespace) -> dict:
    """The fight screen's options of the command line, for a match."""
    return {
        "delay": F.DELAY if args.delay is None else args.delay,
        "placement": not args.auto_place,
        "tiles": args.tiles,
        "motion": args.motion == "on",
        "callouts": args.callouts == "on",
        "fold_blocked": True,
    }


def resumed_match_app(
    state: T.TournamentState, si: int, mi: int, args: argparse.Namespace, *, paused: bool = False
) -> MatchApp:
    """The unfinished match (si, mi) going on from its fight folder (fight.settings and fight.state), `paused`."""
    folder = state.match_folder(si, mi)
    saved = F.load_settings(folder)
    R.open_fight(folder)
    chars = [R.load(f) for f in saved["sheets"] if Path(f).is_file()]
    names = list(state.match(si, mi)["slots"])
    sides = {n: state.stages[si]["scenario"]["slots"][k]["side"] for k, n in enumerate(names)}
    auto = (set(saved["auto"]) - set(names)) | {n for n in names if state.control.get(n) == T.AI}
    return MatchApp(
        chars,
        saved["env"],
        match_seed(state, si, mi),
        None if args.no_log else folder / F.LOG_FILE,
        folder,
        sides=saved["sides"],
        lethal=saved["lethal"],
        auto=auto,
        zones=saved["zones"],
        map_path=saved["map"],
        scenario=saved["scenario"],
        scenario_name=saved["scenario_name"],
        objectives=saved["objectives"],
        waves=saved["waves"],
        scenario_state=saved["scenario_state"] or {"round": saved["round"]},
        match=Match(state, si, mi, names, sides),
        paused=paused,
        **screen_options(args) | {"delay": saved["delay"] if args.delay is None else args.delay},
    )


def unfinished(state: T.TournamentState) -> tuple[int, int] | None:
    """The match begun and not decided whose fight folder holds a fight to go on with, else None."""
    if state.current is None:
        return None
    si, mi = state.current
    if state.match(si, mi)["winner"] is None and (state.match_folder(si, mi) / F.SETTINGS).exists():
        return si, mi
    return None


def play(state: T.TournamentState, args: argparse.Namespace) -> int:
    """The loop: the bracket, then the match it hands over, then the bracket again, until quit.

    Auto-play starts paused; whether it is paused goes from each app to the next.
    """
    delay = F.DELAY if args.delay is None else args.delay
    paused = True
    while True:
        cur = unfinished(state)
        if cur is not None:
            app = resumed_match_app(state, *cur, args, paused=paused)
        else:
            bracket = TournamentApp(state, delay=delay, paused=paused)
            if bracket.run() != "play":
                return 0
            paused = bracket.paused
            app = match_app(state, *state.next_match(), args, paused=paused)
        if app.run() != "bracket":
            return 0
        paused = app.auto_paused


def tournament_folder(logs: str | Path) -> Path:
    """A new tournament's folder under `logs`: `<date>_<time>_tournament`."""
    return Path(logs) / f"{dt.datetime.now().astimezone():%Y-%m-%d_%H%M%S}_tournament"


def run_tournament(p: argparse.ArgumentParser, args: argparse.Namespace) -> int:
    """main() with --tournament: the file found and loaded, its state started in a new folder, then play()."""
    path = T.find_tournament(args.tournament, args.tournaments)
    if path is None:
        p.error(f"--tournament {args.tournament!r}: no such file, nor a tournament of that name in {args.tournaments}")
    try:
        record = T.load_tournament(path, args.scenarios)
    except SystemExit as e:
        p.error(f"--tournament: {e}")
    names = {x["name"] for x in record["participants"]}
    for name in args.auto:
        if name not in names:
            p.error(f"--auto {name!r}: not the name of a participant")
    state = T.TournamentState.start(tournament_folder(args.logs), record, seed=args.seed, auto=args.auto)
    return play(state, args)


def resume_tournament(p: argparse.ArgumentParser, args: argparse.Namespace) -> int:
    """main() with --resume on a tournament's folder: its bracket, or its unfinished match."""
    try:
        state = T.TournamentState.load(args.resume)
    except SystemExit as e:
        p.error(f"--resume: {e}")
    for name in args.auto:
        if name not in state.control:
            p.error(f"--auto {name!r}: not the name of a participant")
        state.set_control(name, T.AI)
    return play(state, args)
