"""A tournament on the fight screen: the bracket (TournamentApp), a match (MatchApp) and the loop between them.

`fight.py --tournament NAME|PATH` (and `--resume` on a tournament's folder) calls `run_tournament()`: the bracket app
runs, returns the next match to play, the match runs as a `MatchApp` (the fight screen on the round's scenario with
the two entrants' fighters in its slots), then the bracket runs again, one app at a time. Auto-play's pause is one
switch for the whole run: on at the start, carried from the bracket into each match and back. The tournament's state
is the engine's `TournamentState` (src/fights/engine/tournament.py), saved in the tournament's folder.
"""

from __future__ import annotations

import datetime as dt
import json
import math
import time
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, ClassVar

from rich.text import Text
from textual import events
from textual.actions import SkipAction
from textual.app import App, ComposeResult
from textual.binding import Binding, BindingType
from textual.containers import Horizontal, VerticalScroll
from textual.widgets import Button, Footer, Header, OptionList, Static
from textual.widgets.option_list import Option

from fights import fight as F
from fights.engine import objectives as OB
from fights.engine import resolve as R
from fights.engine import tournament as T
from fights.ui.panels import Panel, PanelKeys, panel_bindings, title_with_key

if TYPE_CHECKING:
    import argparse

    from textual.widgets import Checkbox, Input

MIN_TIMER = 0.01  # seconds: Textual's timers refuse 0 (an AI delay of 0 still waits this long)
RETURN_FACTOR = 3  # an unattended match goes back to the bracket this many AI delays after its outcome
COUNTDOWN = 5  # seconds the bracket counts down before an all-AI next match starts by itself
SIDES_LOCKED = "sides are set by the match"
NO_KEEP_GOING = "A tournament match ends at its outcome"
PAUSED_NOTE = "Auto-play is paused: p resumes, . plays one turn"
HIGH_RISK_MARK = " · high risk"  # after a high-risk stage's title (the bracket, a match's sub-title)
HIGH_RISK_INTRO = "High risk: everyone fights to the death, and each fighter has {turns} after the outcome."
AFTERMATH_START = "High risk: {turns} each before the match ends."  # at the start of each extra round, those left
AFTERMATH_END = "The extra round is over."  # one extra turn each
AFTERMATH_END_MANY = "The extra rounds are over."  # more
NUMBER_WORDS = ("zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten")


def turns_words(n: int) -> str:
    """`n` more turns in words: "one more turn", "two more turns" (a number past the words table in digits)."""
    word = NUMBER_WORDS[n] if 0 <= n < len(NUMBER_WORDS) else str(n)
    return f"{word} more turn" + ("" if n == 1 else "s")


def high_risk_intro(n: int) -> str:
    """A high-risk match's intro line, with its `n` extra turns per fighter in words."""
    return HIGH_RISK_INTRO.format(turns=turns_words(n))


def aftermath_start(n: int) -> str:
    """The line at the start of an extra round, `n` the extra rounds left (this one included)."""
    return AFTERMATH_START.format(turns=turns_words(n))


def aftermath_end(n: int) -> str:
    """The line when the last of a match's `n` extra rounds is over."""
    return AFTERMATH_END if n <= 1 else AFTERMATH_END_MANY


HOW_WON = {  # how a match was won (the objective's type, or the referee), in the bracket's words
    "last_side": "last one standing",
    "defeat": "beat every foe",
    "survive": "held out",
    "escape": "got away",
    "reach": "got there",
    "take": "took the prize",
    "protect": "the other side lost its charge",
    "tiebreak": "the referee's call",
    T.WALKOVER: "walkover",
}


@dataclass
class Match:
    """The match a MatchApp plays.

    The tournament's state, the stage and match (from 0), its fighters (ids) in slot order (`names`) with their sides,
    the two entrants with their fighters and their sides, and its extra turns per fighter (`high_risk`; 0: not a
    high-risk match).
    """

    state: T.TournamentState
    stage: int
    index: int
    names: list[str]
    sides: dict[str, str]
    entrants: list[str]
    fighters: dict[str, list[str]]
    entrant_sides: dict[str, str]
    high_risk: int = 0

    def title(self) -> str:
        """The stage and the match in words: "Semifinal · Match 1 of 2" ("Final · high risk · Match 1 of 1")."""
        count = len(self.state.stages[self.stage]["matches"])
        return f"{stage_title(self.state, self.stage)} · Match {self.index + 1} of {count}"


def stage_title(state: T.TournamentState, si: int) -> str:
    """Stage `si`'s name ("Final"), with " · high risk" after it when it is high risk."""
    return state.stage_label(si) + (HIGH_RISK_MARK if state.stage_high_risk(si) else "")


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

    A high-risk match plays its extra rounds after its outcome (not after a referee's call because nobody can act):
    `sc.aftermath` holds the fighters still to take their turn in the current one, in turn order; each turn taken or
    skipped takes its fighter off, the dead and those gone are dropped; when nobody is left, the next extra round
    starts from `sc.aftermath_cycle` while `sc.aftermath_left` says there is one, else the match ends and is recorded.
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

    def undo_refusal(self) -> str | None:
        """A recorded match can't be taken back (the tournament's later matches may already carry its result)."""
        m = self.match
        if m.state.match(m.stage, m.index)["winner"] is not None:
            return "The match is recorded: it can't be taken back"
        return None

    def update_subtitle(self) -> None:
        """The fight screen's sub-title, after the stage and the match."""
        super().update_subtitle()
        self.sub_title = f"{self.match.title()}  |  {self.sub_title}"

    def participant(self, fid: str) -> dict:
        """A participant (by id) as a fighter: in the fight, else (fled) their status as the fight state keeps it."""
        found = next((c for c in self.chars if R.fid(c) == fid), None)
        if found is not None:
            return found
        status = dict(self.session.state.fighters.get(fid) or {"hp": 0, "max_hp": 1})
        return R.Fighter.stub({"_id": fid, "name": self.match.state.name_of(fid)}, status)

    def scenario_tick(
        self, ended_turn: dict | None = None, *, round_started: bool = False, next_up: bool = True
    ) -> bool:
        """The scenario's waves and objectives, then the referee when the match can't end or reached its limit.

        During a high-risk match's extra round: no wave, objective or referee, only the turn that ended counted.
        """
        if self.sc.aftermath is not None:
            return self.aftermath_tick(ended_turn)
        if super().scenario_tick(ended_turn, round_started=round_started, next_up=next_up):
            return True
        if self.over or self.sc.outcome:
            return False
        limit = self.match.state.record.get("round_limit")
        if round_started and limit and self.round_no > limit:
            self.referee(next_up=next_up)
            return True
        if T.stalled(self.chars):
            self.referee(next_up=next_up, extra=False)
            return True
        return False

    def finish(self) -> None:
        """Nobody left to fight on with: the extra round is over, else the referee calls it (no extra round)."""
        if self.sc.aftermath is not None:
            self.end_aftermath()
        elif self.sc.outcome is None:
            self.referee(extra=False)
        else:
            super().finish()

    def referee(self, *, next_up: bool = True, extra: bool = True) -> None:
        """The tiebreak decides the match: the larger mean share of max HP left per side, then the tournament's coin.

        `extra`: a high-risk match still plays its extra round (False: nobody can act, the match ends at once).
        """
        m = self.match
        a, b = ([self.participant(n) for n in m.fighters[e]] for e in m.entrants)
        w = T.tiebreak(a, b, m.state.rng())
        outcome = T.referee_outcome(m.entrant_sides[m.entrants[0 if w is a else 1]])
        self.finish_scenario(outcome, next_up=next_up, extra=extra)

    def finish_scenario(self, outcome: dict, *, next_up: bool = True, again: bool = False, extra: bool = True) -> None:
        """The outcome: logged as for a scenario, recorded in the tournament, and back by itself when unattended.

        A high-risk match (`extra`: unless the referee called it because nobody can act) plays its extra round first.
        """
        if self.match.high_risk and extra and self.sc.aftermath is None:
            self.start_aftermath(outcome, next_up=next_up, again=again)
            return
        super().finish_scenario(outcome, next_up=next_up, again=again)
        self.record_match()

    # ------------------------------------------------------------------ a high-risk match's extra round
    def start_aftermath(self, outcome: dict, *, next_up: bool, again: bool) -> None:
        """The outcome logged, then the extra rounds: each from the next fighter up to the one who just acted."""
        self.OUTCOME_HINT = aftermath_start(self.match.high_risk)
        super().finish_scenario(outcome, next_up=next_up, again=again)
        del self.OUTCOME_HINT
        start = self.turn + (1 if self.next_up else 0)
        self.sc.aftermath = [self.order[(start + k) % len(self.order)] for k in range(len(self.order))]
        self.sc.aftermath_cycle = list(self.sc.aftermath)
        self.sc.aftermath_left = self.match.high_risk - 1
        self.sc.done = True  # no objective is checked again
        self.over = False
        self.query_one("#act", Button).disabled = False
        self.query_one("#dry", Button).disabled = False
        self.save_settings()
        self.begin_turn()

    def aftermath_head(self) -> int | None:
        """The extra round's next fighter's place in the order (the dead and those gone dropped), None when done.

        The current extra round over with more to play, and someone left to play them with: the next one starts.
        """
        left = self.still_in(self.sc.aftermath)
        if not left and self.sc.aftermath_left > 0 and len(self.alive_chars()) > 1:
            left = self.next_extra_round()
        self.sc.aftermath[:] = left
        return self.order.index(left[0]) if left else None

    def still_in(self, ids: list[str]) -> list[str]:
        """`ids` less the dead and those no longer in the fight."""
        return [n for n in ids if n in self.order and not R.dead(self.by_id(n))]

    def next_extra_round(self) -> list[str]:
        """Another extra round starts, in the order of the first (logged with the rounds left); its fighters."""
        self.sc.aftermath_left -= 1
        left = self.still_in(self.sc.aftermath_cycle or [])
        if left:
            self.log_line(aftermath_start(self.sc.aftermath_left + 1), "bold green")
        return left

    def aftermath_tick(self, ended_turn: dict | None) -> bool:
        """A turn of the extra round ended (or someone left): its fighter off the list; True when the match ended."""
        if self.over:
            return False
        if ended_turn is not None and R.fid(ended_turn) in self.sc.aftermath:
            self.sc.aftermath.remove(R.fid(ended_turn))
        head = self.aftermath_head()
        self.save_settings()
        if head is None:
            self.end_aftermath()
            return True
        if ended_turn is not None:  # the next turn (advance_turn()) is the extra round's next fighter's
            self.turn = (head - 1) % len(self.order)
        return False

    def begin_turn(self) -> None:
        """The next turn; in the extra round, the next fighter on its list."""
        if self.board.finish_motion():
            return None
        if self.sc.aftermath is not None and not self.over:
            head = self.aftermath_head()
            if head is None:
                return self.end_aftermath()
            self.turn = head
        return super().begin_turn()

    def end_aftermath(self) -> None:
        """The extra round is over: the match ends, recorded with the statuses as they are now."""
        if self.over:
            return
        self.over = True
        self.next_up = True
        self.log_strip.narration.write()
        msg = f"{aftermath_end(self.match.high_risk)} {self.OUTCOME_HINT}"
        self.log_line(msg, "bold green")
        self.notify(msg, timeout=10)
        self.query_one("#act", Button).disabled = True
        self.query_one("#dry", Button).disabled = True
        self.save_settings()
        self.refresh_status()
        self.record_match()

    def record_match(self) -> None:
        """The match's result in the tournament (once), then back to the bracket by itself when unattended."""
        m = self.match
        if m.state.match(m.stage, m.index)["winner"] is None:
            outcome = self.sc.outcome
            winner = T.winner_of(outcome, m.entrant_sides) or m.entrants[0]
            statuses = {n: R.st(self.participant(n)) for n in m.names}
            m.state.record_result(m.stage, m.index, winner, outcome, statuses)
        if self.unattended():
            self.set_timer(max(self.delay * RETURN_FACTOR, MIN_TIMER), self.back_unattended)

    def unattended(self) -> bool:
        """Every fighter of the match is on the AI, nobody took one back during the match and auto-play isn't paused."""
        return not self.taken and not self.auto_paused and all(n in self.auto for n in self.match.names)

    def back_unattended(self) -> None:
        """Back to the bracket after an unattended match's outcome (unless the player took over since)."""
        if self.unattended():
            self.exit("bracket")

    def action_bracket(self) -> None:
        """Enter after the match's end: back to the bracket (before it, Enter does what it does in the fight)."""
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
        """Each fighter's control (the AI or the player) saved in the tournament when it changed."""
        for n in self.match.names:
            who = T.AI if n in self.auto else T.PLAYER
            if self.match.state.set_control(n, who) and who == T.PLAYER:
                self.taken = True


# ---------------------------------------------------------------------------- the bracket


def fighter_hp(state: T.TournamentState, fid: str) -> tuple[int, int]:
    """(HP, max HP) a fighter goes into their next match with (fresh before their first, and with full recovery)."""
    s = None if state.record["full_recovery"] else state.status.get(fid)
    if s is None:
        s = R.fresh_status(json.loads(Path(state.sheet_for(fid)).read_text(encoding="utf-8")))
    return s["hp"], s["max_hp"]


def match_lines(state: T.TournamentState, si: int, mi: int, *, next_up: bool) -> Text:
    """A match in the bracket: the two entrants (the winner marked), how it was won; the next match highlighted."""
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
    """Stage `si` as a column: its name, then each match (and a matchday's bye)."""
    nxt = state.next_match()
    text = Text(stage_title(state, si), style="bold underline")
    for mi in range(len(state.stages[si]["matches"])):
        text.append("\n\n")
        text.append_text(match_lines(state, si, mi, next_up=nxt == (si, mi)))
    if bye := state.stages[si].get("bye"):
        text.append(f"\n\n  bye: {bye}", "dim italic")
    return text


TABLE_NAME = 22  # the table's entrant column, at most


def table_text(state: T.TournamentState) -> Text:
    """A round robin's table: rank, entrant, played, won, lost, points; a line under the last seed of a playoff."""
    rows = state.table()
    width = min(max(len(r["entrant"]) for r in rows), TABLE_NAME)
    text = Text("Table", style="bold underline")
    text.append(f"\n\n{'':>2}  {'':<{width}}  {'P':>2} {'W':>2} {'L':>2} {'Pts':>3}", "dim")
    cut = state.record["playoff"]
    for rank, r in enumerate(rows, 1):
        text.append(f"\n{rank:>2}. {r['entrant'][:width]:<{width}}  {r['played']:>2} {r['won']:>2} {r['lost']:>2} ")
        text.append(f"{r['points']:>3}", "bold")
        if rank == cut and rank < len(rows):
            text.append("\n" + "─" * (width + 17), "dim")
    return text


def later_text(state: T.TournamentState, si: int) -> Text:
    """A stage still to draw: its name and when it is drawn."""
    text = Text(stage_title(state, si), style="bold underline")
    if state.stage_kind(si) == T.PLAYOFF and state.stage_kind(si - 1) == T.MATCHDAY:
        text.append("\n\n  seeded by the table", "dim italic")
    else:
        text.append(f"\n\n  drawn after the {state.stage_label(si - 1).lower()}", "dim italic")
    return text


def future_text(state: T.TournamentState, day: int) -> Text:
    """A round robin's matchday not drawn yet: its pairs as the schedule fixed them (sides to toss) and its bye."""
    text = Text(stage_title(state, day), style="bold underline")
    plan = state.schedule[day]
    for a, b in plan["pairs"]:
        text.append(f"\n\n  {a}\n  {b}", "dim")
    if plan["bye"]:
        text.append(f"\n\n  bye: {plan['bye']}", "dim italic")
    return text


def matchdays(state: T.TournamentState) -> list[int]:
    """The stage indexes of a round robin's matchdays drawn so far."""
    return [i for i in range(len(state.stages)) if state.stages[i]["kind"] == T.MATCHDAY]


def stage_columns(state: T.TournamentState, day: int | None = None) -> list[Text]:
    """The bracket's columns: a knockout's (or a playoff's) stages, those to draw.

    A round robin shows one matchday: `day` (from 0: played with its results, or still to come with its pairs), the
    current one when None.
    """
    drawn = range(len(state.stages))
    if not state.round_robin:
        return [bracket_text(state, i) for i in drawn] + [
            later_text(state, i) for i in range(len(state.stages), state.stage_count())
        ]
    days = matchdays(state)
    day = days[-1] if day is None else day
    shown = bracket_text(state, days[day]) if day < len(days) else future_text(state, day)
    first_later = max(len(state.stages), len(state.record["rounds"]))
    return [shown, *(bracket_text(state, i) for i in drawn if i not in days)] + [
        later_text(state, i) for i in range(first_later, state.stage_count())
    ]


class TournamentApp(PanelKeys, App):
    """The bracket screen: each stage so far as a column, the next match highlighted, the fighters still in.

    A round robin shows its table beside one matchday (the current one; left and right go to the ones before and
    after), then its playoff's columns. Enter plays the next match, `a` hands the selected fighter to the AI or takes
    them back, `A` does it for everyone, `p` pauses auto-play or resumes it, `ctrl+q` quits (the state is saved). Unless
    auto-play is paused (`paused`, the tournament's switch, which the next match gets), a next match with all its
    fighters on the AI starts by itself at the end of a `countdown` shown under the bracket; any other key but Enter
    pauses it. run() returns "play", or None when quit.
    """

    HELP_GROUP = "Bracket"
    PANELS = (Panel("stages", "Bracket", "b"), Panel("people", "Still in", "s"))
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("enter", "play", "Play the next match", priority=True),
        Binding("a", "toggle", "AI or you"),
        Binding("A", "toggle_all", "Everyone to the AI, or back"),
        Binding("p", "pause", "Pause or resume auto-play"),
        Binding("left", "day(-1)", "Matchday before"),
        Binding("right", "day(1)", "Matchday after"),
        Binding("ctrl+q", "quit", "Quit", priority=True),
        Binding("question_mark", "keys", "Keys"),
        *panel_bindings(PANELS),
    ]
    CSS = """
    #bracket { height: 1fr; }
    #stages { width: 1fr; height: 1fr; border: round $primary; padding: 0 1; }
    .stage { width: auto; min-width: 24; margin-right: 3; }
    #table { width: auto; margin-right: 4; }
    #people { width: 50; height: 1fr; border: round $secondary; }
    #people:focus { border: round $warning; }
    #brmsg { height: 1; color: $warning; padding: 0 1; }
    * { scrollbar-size-vertical: 1; }
    """

    def __init__(self, state: T.TournamentState, *, countdown: float = COUNTDOWN, paused: bool = True) -> None:
        """The bracket of `state`; an all-AI next match starts after `countdown` seconds unless auto-play `paused`."""
        super().__init__()
        self.state = state
        self.countdown = countdown
        self.paused = paused  # auto-play paused: no automatic start (p resumes it)
        self.timer = None  # the automatic start
        self.ticker = None  # the countdown's seconds under the bracket
        self.clock = time.monotonic  # what "now" is (the tests' ManualTimers put a hand-moved one in)
        self.deadline = 0.0  # when the automatic start comes (on `clock`)
        self.day: int | None = None  # the round robin's matchday shown (from 0), None: the current one
        self.ready = False  # True once the screen is up (for tests; the app never reads it)

    def compose(self) -> ComposeResult:
        """The header, the table (a round robin's) and the stages beside the fighters, the message line, the footer."""
        yield Header()
        with Horizontal(id="bracket"):
            yield VerticalScroll(Horizontal(Static("", id="table"), id="stagerow"), id="stages")
            yield OptionList(id="people")
        yield Static("", id="brmsg")
        yield Footer()

    def on_mount(self) -> None:
        """Draw the bracket and arm the automatic start."""
        self.title = "Brawl"
        self.query_one("#stages").border_title = title_with_key(self.PANELS[0], title=self.state.record["name"])
        self.query_one("#people", OptionList).border_title = title_with_key(self.PANELS[1])
        self.query_one("#table").display = self.state.round_robin
        self.draw()
        self.query_one("#people").focus()
        self.arm()
        self.ready = True

    def draw(self) -> None:
        """The table, the stages, the fighters and the sub-title, from the state."""
        if self.state.round_robin:
            self.query_one("#table", Static).update(table_text(self.state))
        row = self.query_one("#stagerow", Horizontal)
        row.query(".column").remove()
        row.mount_all([Static(t, classes="stage column") for t in stage_columns(self.state, self.day)])
        people = self.query_one("#people", OptionList)
        keep = people.highlighted
        people.clear_options()
        people.add_options([Option(self.person_line(n), id=n) for n in self.state.fighters_in()])
        people.highlighted = min(keep or 0, people.option_count - 1) if people.option_count else None
        nxt = self.state.next_match()
        if self.state.winner:
            self.sub_title = f"{self.state.winner} wins the tournament"
        elif nxt:
            a, b = self.state.match(*nxt)["slots"]
            self.sub_title = f"Next: {a} vs {b}  ({self.state.stage_label(nxt[0])})"

    def person_line(self, fid: str) -> Text:
        """A fighter still in (by id): ("<team> · ") name, HP going into their next match, who controls them."""
        hp, top = fighter_hp(self.state, fid)
        who = "AI" if self.state.control.get(fid) == T.AI else "you"
        team = self.state.team_of(fid)
        name = self.state.name_of(fid)
        label = f"{team} · {name}" if team else name
        text = Text(f"{label[:30]:<30} ")
        text.append(f"HP {hp}/{top}".ljust(11), "dim")
        text.append(who, "magenta" if who == "AI" else "bold")
        return text

    def say(self, text: str) -> None:
        """A line under the bracket."""
        self.query_one("#brmsg", Static).update(text)

    def all_ai_next(self) -> bool:
        """Every fighter of the next match is on the AI."""
        nxt = self.state.next_match()
        if nxt is None:
            return False
        names = [n for e in self.state.match(*nxt)["slots"] for n in self.state.fielded(e)]
        return all(self.state.control.get(n) == T.AI for n in names)

    def arm(self) -> None:
        """Start the next match after the countdown when all its fighters are on the AI (and no key paused it)."""
        for t in (self.timer, self.ticker):
            if t is not None:
                t.stop()
        self.timer = self.ticker = None
        if self.all_ai_next() and not self.paused:
            self.deadline = self.clock() + self.countdown
            self.timer = self.set_timer(max(self.countdown, MIN_TIMER), self.action_play)
            self.ticker = self.set_interval(1, self.tick)
            self.tick()
        elif self.paused:
            self.say("Auto-play paused: Enter plays the next match, p resumes")
        else:
            self.say("")

    def tick(self) -> None:
        """The countdown's line: the seconds left before the next match starts by itself."""
        left = max(math.ceil(self.deadline - self.clock()), 0)
        self.say(f"All on the AI: the next match starts in {left} s (any key pauses, Enter starts it now)")

    def check_action(self, action: str, _parameters: tuple[object, ...]) -> bool | None:
        """Left and right only for a round robin."""
        return action != "day" or self.state.round_robin

    def action_day(self, step: int) -> None:
        """Left / right: the round robin's matchday before or after the one shown (results, or pairs to come)."""
        last = len(self.state.record["rounds"]) - 1
        current = len(matchdays(self.state)) - 1
        day = min(max((current if self.day is None else self.day) + step, 0), last)
        self.day = None if day == current else day
        self.draw()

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
        """The fighter highlighted in the list."""
        people = self.query_one("#people", OptionList)
        if people.highlighted is None:
            return None
        return people.get_option_at_index(people.highlighted).id

    def action_toggle(self) -> None:
        """`a`: the selected fighter to the AI, or back to the player (saved at once)."""
        name = self.selected()
        if name is None:
            return
        self.state.set_control(name, T.PLAYER if self.state.control.get(name) == T.AI else T.AI)
        self.draw()
        self.arm()

    def action_toggle_all(self) -> None:
        """`A`: everyone still in to the AI, or, when they all are already, everyone back to the player."""
        names = self.state.fighters_in()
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
        m["session"], sc, m["files"], m["folder"], grid, env=args.env
    )
    match = Match(
        state, si, mi, m["names"], m["sides"], m["entrants"], m["fighters"], m["entrant_sides"], m["high_risk"]
    )
    head = [f"{state.record['name']}: {match.title()}: {' vs '.join(m['entrants'])}"]
    intro = [*head, *([high_risk_intro(m["high_risk"])] if m["high_risk"] else []), *intro]
    return MatchApp(
        chars,
        env,
        match_seed(state, si, mi),
        None if args.no_log else m["folder"] / F.LOG_FILE,
        m["folder"],
        sides=sides,
        lethal=lethal | m["lethal"],  # a high-risk match: everyone on `dead`, over the slots
        attitudes=F.scenario_attitudes(sc, chars),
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


def saved_match(state: T.TournamentState, si: int, mi: int) -> Match:
    """Match (si, mi) as open_match() recorded it (a state saved before teams: its two participants in slot order)."""
    m = state.match(si, mi)
    entrant_sides = state.entrant_sides(si, mi)
    fighters = m.get("fighters") or {e: state.members(e) for e in m["slots"]}
    sides = m.get("sides") or {n: entrant_sides[e] for e, names in fighters.items() for n in names}
    names = list(sides)
    return Match(state, si, mi, names, sides, list(m["slots"]), fighters, entrant_sides, state.stage_high_risk(si))


def resumed_match_app(
    state: T.TournamentState, si: int, mi: int, args: argparse.Namespace, *, paused: bool = False
) -> MatchApp:
    """The unfinished match (si, mi) going on from its fight folder (fight.settings and fight.state), `paused`."""
    folder = state.match_folder(si, mi)
    saved = F.load_settings(folder)
    grid = R.load_map(saved["map"])
    session = R.open_fight(folder, grid, saved["sheets"])  # the cells it saved are on its map
    chars = [session.join(R.load(f)) for f in saved["sheets"] if Path(f).is_file()]
    match = saved_match(state, si, mi)
    auto = (set(saved["auto"]) - set(match.names)) | {n for n in match.names if state.control.get(n) == T.AI}
    return MatchApp(
        chars,
        ",".join(sorted(session.state.env)),
        match_seed(state, si, mi),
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
        match=match,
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
    paused = True
    while True:
        cur = unfinished(state)
        if cur is not None:
            app = resumed_match_app(state, *cur, args, paused=paused)
        else:
            bracket = TournamentApp(state, countdown=COUNTDOWN, paused=paused)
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
    want = {name: T.find_fighter(record, name) for name in args.auto}
    for name, fid in want.items():
        if fid is None:
            p.error(f"--auto {name!r}: not the name of a participant")
    state = T.TournamentState.start(tournament_folder(args.logs), record, seed=args.seed, auto=want.values())
    return play(state, args)


def resume_tournament(p: argparse.ArgumentParser, args: argparse.Namespace) -> int:
    """main() with --resume on a tournament's folder: its bracket, or its unfinished match."""
    try:
        state = T.TournamentState.load(args.resume)
    except SystemExit as e:
        p.error(f"--resume: {e}")
    for name in args.auto:
        if (fid := state.find(name)) is None:
            p.error(f"--auto {name!r}: not the name of a participant")
        state.set_control(fid, T.AI)
    return play(state, args)
