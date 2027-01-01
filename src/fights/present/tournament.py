"""A tournament on presenters: the bracket (`Bracket`), a match (`MatchFight`) and the flow between them.

`fight --tournament NAME|PATH` (and `--resume` on a tournament's folder, the start menu's New tournament) starts the
tournament's state (`start_tournament()`, `resume_tournament()`) and runs `TournamentFlow`: the bracket, the match it
hands over (the fight screen on the round's scenario with the two entrants' fighters in its slots, a `MatchFight`), then
the bracket again. Auto-play's pause is one switch for the whole run: on at the start, carried from the bracket into
each match and back. The web host runs the flow in one tab. The tournament's state is the engine's `TournamentState`
(src/fights/engine/tournament.py), saved in its folder.
"""

from __future__ import annotations

import datetime as dt
import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, ClassVar

from rich.text import Text

from fights.engine import objectives as OB
from fights.engine import resolve as R
from fights.engine import tournament as T
from fights.engine.fightfiles import DELAY, SETTINGS, load_settings
from fights.present import events as EV
from fights.present import keys as KY
from fights.present import kit as K
from fights.present.fight import screens as FD
from fights.present.fight import setup as FS
from fights.present.fight.screen import SIZE, FightPresenter
from fights.present.presenter import Presenter, Program

if TYPE_CHECKING:
    import argparse
    from collections.abc import Callable

MIN_TIMER = 0.01  # seconds: an AI delay of 0 still waits this long (as the TUI's timers, which refused 0)
RETURN_FACTOR = 3  # an unattended match goes back to the bracket this many AI delays after its outcome
COUNTDOWN = 5  # seconds the bracket counts down before an all-AI next match starts by itself
SIDES_LOCKED = "sides are set by the match"
NO_KEEP_GOING = "A tournament match ends at its outcome"
PAUSED_NOTE = "Auto-play is paused: p resumes, . plays one turn"
PAUSED_LINE = "Auto-play paused: Enter plays the next match, p resumes"  # the bracket's message line, paused
COUNTDOWN_LINE = "All on the AI: the next match starts in {} s (any key pauses, Enter starts it now)"
HIGH_RISK_MARK = " · high risk"  # after a high-risk stage's title (the bracket, a match's sub-title)
HIGH_RISK_INTRO = "High risk: everyone fights to the death, and each fighter has {turns} after the outcome."
AFTERMATH_START = "High risk: {turns} each before the match ends."  # at the start of each extra round, those left
AFTERMATH_END = "The extra round is over."  # one extra turn each
AFTERMATH_END_MANY = "The extra rounds are over."  # more
NUMBER_WORDS = ("zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten")
START, TICK, BACK = "start", "tick", "back"  # the bracket's timers (the automatic start, the countdown) and a match's
PLAY, BRACKET = "play", "bracket"  # what the bracket and a match exit with to go on
TITLE = "Brawl"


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
    """The match a MatchFight plays.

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


# ---------------------------------------------------------------------------- a match


class MatchFight(FightPresenter):
    """The fight screen for one tournament match: a scenario fight that ends at its outcome.

    The sub-title starts with the stage and the match; the outcome (or the referee's call when the match can't end,
    or reaches the tournament's round limit) is recorded in the tournament at once; Enter goes back to the bracket and
    K is refused; an unattended match (auto-play not paused) goes back by itself (the context's timer `back`). Who
    plays a participant stays free (A, the sides screen) and every change is saved in the tournament; their sides
    are locked. It starts with auto-play paused when `paused` (the tournament's switch); `auto_paused` at its end is
    the switch the bracket gets.

    A high-risk match plays its extra rounds after its outcome (not after a referee's call because nobody can act):
    `sc.aftermath` holds the fighters still to take their turn in the current one, in turn order; each turn taken or
    skipped takes its fighter off, the dead and those gone are dropped; when nobody is left, the next extra round
    starts from `sc.aftermath_cycle` while `sc.aftermath_left` says there is one, else the match ends and is recorded.
    """

    BINDINGS: ClassVar[list[KY.Binding]] = [
        *FightPresenter.BINDINGS,
        KY.Binding("enter", "bracket", "Back to the bracket", show=False, priority=True),
    ]
    OUTCOME_HINT = "Enter: back to the bracket."

    def __init__(
        self, setup: FS.FightSetup, size: tuple[int, int] = SIZE, *, match: Match, paused: bool = False
    ) -> None:
        """The fight of `setup` as the tournament match `match`, auto-play paused when `paused`."""
        self.match = match
        self.taken = False  # the player took a participant back from the AI during the match
        super().__init__(setup, size)
        self.auto_paused = paused
        if paused and self.auto:
            self.pending_log.append(PAUSED_NOTE)

    def undo_refusal(self) -> str | None:
        """A recorded match can't be taken back (the tournament's later matches may already carry its result)."""
        m = self.match
        if T.decided(m.state.match(m.stage, m.index)):
            return "The match is recorded: it can't be taken back"
        return None

    def update_subtitle(self) -> None:
        """The fight screen's sub-title, after the stage and the match."""
        super().update_subtitle()
        self.show_sub_title(f"{self.match.title()}  |  {self.sub_title}")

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

    def finish_scenario(  # type: ignore[override]  # `extra`: the match's own keyword
        self, outcome: dict, *, next_up: bool = True, again: bool = False, hint: str | None = None, extra: bool = True
    ) -> None:
        """The outcome: logged as for a scenario, recorded in the tournament, and back by itself when unattended.

        A high-risk match (`extra`: unless the referee called it because nobody can act) plays its extra round first.
        """
        if self.match.high_risk and extra and self.sc.aftermath is None:
            self.start_aftermath(outcome, next_up=next_up, again=again)
            return
        super().finish_scenario(outcome, next_up=next_up, again=again, hint=hint)
        self.record_match()

    # ------------------------------------------------------------------ a high-risk match's extra round
    def start_aftermath(self, outcome: dict, *, next_up: bool, again: bool) -> None:
        """The outcome logged, then the extra rounds: each from the next fighter up to the one who just acted."""
        FightPresenter.finish_scenario(
            self, outcome, next_up=next_up, again=again, hint=aftermath_start(self.match.high_risk)
        )
        start = self.turn + (1 if self.next_up else 0)
        self.sc.aftermath = [self.order[(start + k) % len(self.order)] for k in range(len(self.order))]
        self.sc.aftermath_cycle = list(self.sc.aftermath)
        self.sc.aftermath_left = self.match.high_risk - 1
        self.sc.done = True  # no objective is checked again
        self.over = False
        self.part("act").disabled = False
        self.part("dry").disabled = False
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
        self.part("act").disabled = True
        self.part("dry").disabled = True
        self.save_settings()
        self.refresh_status()
        self.record_match()

    def record_match(self) -> None:
        """The match's result in the tournament (once), then back to the bracket by itself when unattended."""
        m = self.match
        if not T.decided(m.state.match(m.stage, m.index)):
            outcome = self.sc.outcome
            winner = T.winner_of(outcome, m.entrant_sides) or m.entrants[0]
            statuses = {n: R.st(self.participant(n)) for n in m.names}
            m.state.record_result(m.stage, m.index, winner, outcome, statuses)
        self.arm_return()

    def arm_return(self) -> None:
        """Unattended: back to the bracket by itself, `RETURN_FACTOR` AI delays from now (the context's timer)."""
        if self.unattended():
            self.later(max(self.delay * RETURN_FACTOR, MIN_TIMER), BACK, self.back_unattended)

    def unattended(self) -> bool:
        """Every fighter of the match is on the AI, nobody took one back during the match and auto-play isn't paused."""
        return not self.taken and not self.auto_paused and all(n in self.auto for n in self.match.names)

    def back_unattended(self) -> None:
        """Back to the bracket after an unattended match's outcome (unless the player took over since)."""
        if self.unattended():
            self.back()

    def back(self) -> None:
        """The match left for the bracket: the fight closed (the round to narration.txt, the log file), "bracket"."""
        self.close()
        if self.ctx is not None:
            self.ctx.exit(BRACKET)

    def ended(self) -> bool:
        """The match is over at its outcome (Enter goes back to the bracket)."""
        return bool(self.over and self.sc.outcome)

    def action_bracket(self) -> None:
        """Enter after the match's end: back to the bracket (before it, Enter does what it does in the fight)."""
        if not self.ended():
            raise KY.Skip
        self.back()

    def action_keep_going(self) -> None:
        """K: refused, a tournament match ends at its outcome."""
        self.notify(NO_KEEP_GOING, severity="warning")

    def action_pause_auto(self) -> None:
        """`p`: as in any fight; resumed after an unattended match's outcome, back to the bracket by itself."""
        super().action_pause_auto()
        if self.ended():
            self.arm_return()

    def action_toggle_auto(self) -> None:
        """A: as in any fight, and a participant's new control saved in the tournament."""
        super().action_toggle_auto()
        self.note_control()

    def action_sides(self) -> None:
        """`g`: the sides screen, with the participants' sides locked (their AI ticks saved in the tournament)."""
        sides = FD.Sides(self, locked=dict(self.match.sides), locked_note=SIDES_LOCKED, on_ai=self.note_control)
        self.open_sides(self.after_sides, sides)

    def note_control(self) -> None:
        """Each fighter's control (the AI or the player) saved in the tournament when it changed."""
        for n in self.match.names:
            who = T.AI if n in self.auto else T.PLAYER
            if self.match.state.set_control(n, who) and who == T.PLAYER:
                self.taken = True


# ---------------------------------------------------------------------------- the bracket's text


def fighter_hp(state: T.TournamentState, fid: str) -> tuple[int, int]:
    """(HP, max HP) a fighter goes into their next match with (fresh before their first, and with full recovery)."""
    s = None if state.record["full_recovery"] else state.status.get(fid)
    if s is None:
        s = R.fresh_status(json.loads(Path(state.sheet_for(fid)).read_text(encoding="utf-8")))
    return s["hp"], s["max_hp"]


def match_words(state: T.TournamentState, si: int, mi: int) -> str:
    """Who is in match (si, mi), in a line: "Aida Grassi vs Wolf"."""
    return " vs ".join(state.match(si, mi)["slots"])


def match_lines(state: T.TournamentState, si: int, mi: int, *, next_up: bool) -> Text:
    """A match in the bracket: the two entrants (the winner marked), how it was won; the next match highlighted."""
    m = state.match(si, mi)
    text = Text()
    for name in m["slots"]:
        won = m["winner"] == name
        style = "reverse bold" if next_up else ("bold green" if won else ("dim" if T.decided(m) else ""))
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


def person_line(state: T.TournamentState, fid: str) -> Text:
    """A fighter still in (by id): ("<team> · ") name, HP going into their next match, who controls them."""
    hp, top = fighter_hp(state, fid)
    who = "AI" if state.control.get(fid) == T.AI else "you"
    team = state.team_of(fid)
    name = state.name_of(fid)
    label = f"{team} · {name}" if team else name
    text = Text(f"{label[:30]:<30} ")
    text.append(f"HP {hp}/{top}".ljust(11), "dim")
    text.append(who, "magenta" if who == "AI" else "bold")
    return text


# ---------------------------------------------------------------------------- the bracket

PEOPLE = "people"
DAY_KEYS = ("left", "right")  # a round robin's matchdays: listed only on a round robin's bracket


class Bracket(Presenter):
    """The bracket screen: each stage so far as a column, the next match highlighted, the fighters still in.

    A round robin shows its table beside one matchday (the current one; left and right go to the ones before and
    after), then its playoff's columns. Enter plays the next match, `a` hands the selected fighter to the AI or takes
    them back, `A` does it for everyone, `p` pauses auto-play or resumes it, `ctrl+q` quits (the state is saved). Unless
    auto-play is paused (`paused`, the tournament's switch, which the next match gets), a next match with all its
    fighters on the AI starts by itself at the end of a `countdown` shown under the bracket (the context's timers
    `start` and `tick`); any other key but Enter and `p` pauses it. It exits with "play", or None when quit.
    """

    HELP_GROUP = "Bracket"
    PANELS = (KY.Panel("stages", "Bracket", "b"), KY.Panel(PEOPLE, "Still in", "s"))
    BINDINGS: ClassVar[list[KY.Binding]] = [
        KY.Binding("enter", "play", "Play the next match", priority=True),
        KY.Binding("ctrl+q", "quit", "Quit", priority=True),  # second: where the app's ctrl+q showed in the footer
        KY.Binding("a", "toggle", "AI or you"),
        KY.Binding("A", "toggle_all", "Everyone to the AI, or back"),
        KY.Binding("p", "pause", "Pause or resume auto-play"),
        KY.Binding("left", "day(-1)", "Matchday before"),
        KY.Binding("right", "day(1)", "Matchday after"),
        KY.Binding("question_mark", "keys", "Keys"),
        *KY.panel_bindings(PANELS),
    ]

    def __init__(self, state: T.TournamentState, *, countdown: float = COUNTDOWN, paused: bool = True) -> None:
        """The bracket of `state`; an all-AI next match starts after `countdown` seconds unless auto-play `paused`."""
        super().__init__()
        self.state = state
        self.countdown = countdown
        self.paused = paused  # auto-play paused: no automatic start (p resumes it)
        self.armed = False  # the automatic start is pending (its timer `start`)
        self.left = 0.0  # the countdown's seconds left (one less at each `tick`)
        self.day: int | None = None  # the round robin's matchday shown (from 0), None: the current one
        if not state.round_robin:  # left and right only for a round robin (check_action() hides them)
            self.BINDINGS = [b for b in type(self).BINDINGS if b.key not in DAY_KEYS]
        self.highlighted[PEOPLE] = 0 if state.fighters_in() else None
        self.focused = PEOPLE

    @property
    def timer(self) -> str | None:
        """The automatic start's timer name while it is pending, else None."""
        return START if self.armed else None

    @property
    def sub_title(self) -> str:
        """The winner, or the next match and its stage."""
        nxt = self.state.next_match()
        if self.state.winner:
            return f"{self.state.winner} wins the tournament"
        if nxt:
            return f"Next: {match_words(self.state, *nxt)}  ({self.state.stage_label(nxt[0])})"
        return ""

    def mounted(self) -> None:
        """The screen is up: the automatic start armed (or the paused line)."""
        self.arm()

    # ------------------------------------------------------------------ the view
    def view(self) -> K.Root:
        """The header, the table (a round robin's) and the stages beside the fighters, the message line, the footer."""
        state = self.state
        table = K.Static(
            table_text(state) if state.round_robin else "",
            id="table",
            style={"width": "auto", "margin": "0 4 0 0"} | ({} if state.round_robin else {"display": "none"}),
        )
        columns = [
            K.Static(
                t,
                id=f"stage{i}",
                classes="stage column",
                style={"width": "auto", "min-width": "24", "margin": "0 3 0 0"},
            )
            for i, t in enumerate(stage_columns(state, self.day))
        ]
        stages, people = self.PANELS
        people_ids = state.fighters_in()
        high = self.highlighted.get(PEOPLE)
        if people_ids:
            high = min(high or 0, len(people_ids) - 1)
            self.highlighted[PEOPLE] = high
        else:
            high = None
        bracket = K.Row(
            K.Pane(
                title=state.record["name"],
                key=stages.key,
                body=(K.Row(table, *columns, id="stagerow"),),
                id="stages",
                scroll=True,
                classes="",
                style={"width": "1fr", "height": "1fr", "border": "round $primary", "padding": "0 1"},
            ),
            K.Pane(
                title=people.title,
                key=people.key,
                body=(
                    K.OptionList(
                        options=tuple(K.Option(n, person_line(state, n)) for n in people_ids),
                        highlighted=high,
                        id=PEOPLE,
                        style={"width": "50", "height": "1fr", "border": "round $secondary"},
                        focus_style={"border": "round $warning"},
                    ),
                ),
                classes="",
            ),
            id="bracket",
            style={"height": "1fr"},
        )
        msg = K.Static(self.message, id="brmsg", style={"height": "1", "color": "$warning", "padding": "0 1"})
        return K.Root(K.Header(title=TITLE, sub_title=self.sub_title), bracket, msg, K.Footer())

    # ------------------------------------------------------------------ the automatic start
    def all_ai_next(self) -> bool:
        """Every fighter of the next match is on the AI."""
        nxt = self.state.next_match()
        if nxt is None:
            return False
        names = [n for e in self.state.match(*nxt)["slots"] for n in self.state.fielded(e, nxt[0])]
        return all(self.state.control.get(n) == T.AI for n in names)

    def disarm(self) -> None:
        """The automatic start and its countdown cancelled."""
        self.armed = False
        if self.ctx is not None:
            self.ctx.cancel(START)
            self.ctx.cancel(TICK)

    def arm(self) -> None:
        """Start the next match after the countdown when all its fighters are on the AI (and no key paused it)."""
        self.disarm()
        if self.all_ai_next() and not self.paused:
            self.armed = True
            self.left = self.countdown
            if self.ctx is not None:
                self.ctx.set_timer(max(self.countdown, MIN_TIMER), START)
                self.ctx.set_timer(1, TICK)
            self.tick()
        elif self.paused:
            self.say(PAUSED_LINE)
        else:
            self.say("")

    def tick(self) -> None:
        """The countdown's line: the whole seconds left before the next match starts by itself."""
        self.say(COUNTDOWN_LINE.format(max(math.ceil(self.left), 0)))

    def on_timer(self, event: EV.Timer) -> None:
        """`start`: the next match; `tick`: a second less (the timer set again)."""
        if not self.armed:
            return
        if event.name == START:
            self.action_play()
        elif event.name == TICK:
            self.left -= 1
            self.tick()
            if self.ctx is not None:
                self.ctx.set_timer(1, TICK)

    def key_seen(self, key: str) -> None:
        """Any key but Enter and `p` pauses auto-play while the automatic start is armed."""
        if self.armed and key not in {"enter", "p"}:
            self.paused = True
            self.arm()

    # ------------------------------------------------------------------ actions
    def action_day(self, step: int) -> None:
        """Left / right: the round robin's matchday before or after the one shown (results, or pairs to come)."""
        if not self.state.round_robin:
            return
        last = len(self.state.record["rounds"]) - 1
        current = len(matchdays(self.state)) - 1
        day = min(max((current if self.day is None else self.day) + step, 0), last)
        self.day = None if day == current else day

    def action_pause(self) -> None:
        """`p`: pause auto-play, or resume it (the next match starts paused or not, and comes back to wait or not)."""
        self.paused = not self.paused
        self.arm()

    def action_play(self) -> None:
        """Enter: play the next match (the bracket exits with "play")."""
        if self.state.next_match() is None:
            self.say("The tournament is over" + (f": {self.state.winner} wins" if self.state.winner else ""))
            return
        self.disarm()
        if self.ctx is not None:
            self.ctx.exit(PLAY)

    def action_quit(self) -> None:
        """ctrl+q: the bracket closes (the state is saved), the run ends."""
        self.disarm()
        if self.ctx is not None:
            self.ctx.exit(None)

    def action_keys(self) -> None:
        """`?`: the keys screen."""
        if self.ctx is not None:
            self.ctx.show_keys()

    def highlighted_fighter(self) -> str | None:
        """The fighter highlighted in the list."""
        people = self.state.fighters_in()
        i = self.highlighted.get(PEOPLE)
        return people[i] if i is not None and 0 <= i < len(people) else None

    def action_toggle(self) -> None:
        """`a`: the selected fighter to the AI, or back to the player (saved at once)."""
        name = self.highlighted_fighter()
        if name is None:
            return
        self.state.set_control(name, T.PLAYER if self.state.control.get(name) == T.AI else T.AI)
        self.arm()

    def action_toggle_all(self) -> None:
        """`A`: everyone still in to the AI, or, when they all are already, everyone back to the player."""
        names = self.state.fighters_in()
        who = T.PLAYER if all(self.state.control.get(n) == T.AI for n in names) else T.AI
        for n in names:
            self.state.set_control(n, who)
        self.arm()


# ---------------------------------------------------------------------------- the set-up


def match_seed(state: T.TournamentState, si: int, mi: int) -> int:
    """A match's dice seed, from the tournament's (so a tournament replays its matches' dice too)."""
    return (state.seed * 64 + si) * 64 + mi


def screen_options(args: argparse.Namespace) -> dict:
    """The fight screen's options of the command line, for a match."""
    return {
        "delay": DELAY if args.delay is None else args.delay,
        "motion_speed": getattr(args, "motion_speed", None),
        "placement": not args.auto_place,
        "tiles": args.tiles,
        "motion": args.motion == "on",
        "callouts": args.callouts == "on",
        "fold_blocked": True,
    }


def match_setup(state: T.TournamentState, si: int, mi: int, args: argparse.Namespace) -> tuple[FS.FightSetup, Match]:
    """Match (si, mi) set up as a scenario fight in its own folder (begun in the state): its setup and its Match."""
    state.begin(si, mi)
    m = state.open_match(si, mi)
    sc = m["scenario"]
    grid = R.load_map(sc["map_path"])
    chars, sides, lethal, auto, zones, env, map_path, intro, refs = FS.scenario_setup(
        m["session"], sc, m["files"], m["folder"], grid, env=args.env
    )
    match = Match(
        state, si, mi, m["names"], m["sides"], m["entrants"], m["fighters"], m["entrant_sides"], m["high_risk"]
    )
    head = [f"{state.record['name']}: {match.title()}: {' vs '.join(m['entrants'])}"]
    intro = [*head, *([high_risk_intro(m["high_risk"])] if m["high_risk"] else []), *intro]
    setup = FS.FightSetup(
        chars=chars,
        env=env,
        seed=match_seed(state, si, mi),
        log_path=None if args.no_log else m["folder"] / FS.LOG_FILE,
        creature_dir=m["folder"],
        sides=sides,
        lethal=lethal | m["lethal"],  # a high-risk match: everyone on `dead`, over the slots
        attitudes=FS.scenario_attitudes(sc, chars),
        goals=FS.scenario_goals(sc, chars, sides),
        auto=(auto - set(m["names"])) | m["auto"],  # the tournament says who the AI plays, not the slots
        zones=zones,
        map_path=map_path,
        intro=intro,
        scenario=sc["path"],
        scenario_name=sc["name"],
        objectives=OB.defaults(sc),
        waves=sc["waves"],
        scenario_state={"refs": refs},
        **screen_options(args),
    )
    return setup, match


def saved_match(state: T.TournamentState, si: int, mi: int) -> Match:
    """Match (si, mi) as open_match() recorded it (a state saved before teams: its two participants in slot order)."""
    m = state.match(si, mi)
    entrant_sides = state.entrant_sides(si, mi)
    fighters = m.get("fighters") or {e: state.members(e, si) for e in m["slots"]}
    sides = m.get("sides") or {n: entrant_sides[e] for e, names in fighters.items() for n in names}
    names = list(sides)
    return Match(state, si, mi, names, sides, list(m["slots"]), fighters, entrant_sides, state.stage_high_risk(si))


def resumed_match_setup(
    state: T.TournamentState, si: int, mi: int, args: argparse.Namespace
) -> tuple[FS.FightSetup, Match]:
    """The unfinished match (si, mi) going on from its fight folder (fight.settings and fight.state)."""
    folder = state.match_folder(si, mi)
    saved = load_settings(folder)
    grid = R.load_map(saved["map"])
    session = R.open_fight(folder, grid, saved["sheets"])  # the cells it saved are on its map
    chars = [session.join(R.load(f)) for f in saved["sheets"] if Path(f).is_file()]
    match = saved_match(state, si, mi)
    auto = (set(saved["auto"]) - set(match.names)) | {n for n in match.names if state.control.get(n) == T.AI}
    setup = FS.FightSetup(
        chars=chars,
        env=",".join(sorted(session.state.env)),
        seed=match_seed(state, si, mi),
        log_path=None if args.no_log else folder / FS.LOG_FILE,
        creature_dir=folder,
        sides=dict(session.state.sides),
        lethal=saved["lethal"],
        attitudes=saved["attitude"],
        goals=saved["goal"],
        auto=auto,
        zones={s: r for s, w in saved["zones"].items() if (r := FS.zone_on(w, grid)) is not None},
        map_path=saved["map"],
        scenario=saved["scenario"],
        scenario_name=saved["scenario_name"],
        objectives=saved["objectives"],
        waves=saved["waves"],
        scenario_state=session.state.scenario or saved["scenario_state"] or {"round": saved["round"]},
        **screen_options(args) | {"delay": saved["delay"] if args.delay is None else args.delay},
    )
    return setup, match


def unfinished(state: T.TournamentState) -> tuple[int, int] | None:
    """The match begun and not decided whose fight folder holds a fight to go on with, else None."""
    if state.current is None:
        return None
    si, mi = state.current
    if not T.decided(state.match(si, mi)) and (state.match_folder(si, mi) / SETTINGS).exists():
        return si, mi
    return None


def tournament_folder(logs: str | Path) -> Path:
    """A new tournament's folder under `logs`: `<date>_<time>_tournament`."""
    return Path(logs) / f"{dt.datetime.now().astimezone():%Y-%m-%d_%H%M%S}_tournament"


def start_tournament(p: argparse.ArgumentParser, args: argparse.Namespace) -> T.TournamentState:
    """--tournament: the file found and loaded, `--auto` names checked, its state started in a new folder.

    The errors are `p.error()`'s (the command line's exit, or the web menu's note).
    """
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
    return T.TournamentState.start(tournament_folder(args.logs), record, seed=args.seed, auto=want.values())


def resume_tournament(p: argparse.ArgumentParser, args: argparse.Namespace) -> T.TournamentState:
    """--resume on a tournament's folder: its state, `--auto` names to the AI."""
    try:
        state = T.TournamentState.load(args.resume)
    except SystemExit as e:
        p.error(f"--resume: {e}")
    for name in args.auto:
        if (fid := state.find(name)) is None:
            p.error(f"--auto {name!r}: not the name of a participant")
        state.set_control(fid, T.AI)
    return state


# ---------------------------------------------------------------------------- the flow


def match_fight(
    state: T.TournamentState, si: int, mi: int, args: argparse.Namespace, *, paused: bool = False
) -> MatchFight:
    """Match (si, mi) begun and set up as its MatchFight, auto-play `paused`."""
    setup, match = match_setup(state, si, mi, args)
    return MatchFight(setup, match=match, paused=paused)


def resumed_match_fight(
    state: T.TournamentState, si: int, mi: int, args: argparse.Namespace, *, paused: bool = False
) -> MatchFight:
    """The unfinished match (si, mi) as its MatchFight, going on from its fight folder, auto-play `paused`."""
    setup, match = resumed_match_setup(state, si, mi, args)
    return MatchFight(setup, match=match, paused=paused)


class TournamentFlow(Program):
    """The run of a tournament: the bracket, the match it hands over, the bracket again, until quit.

    `first()` is the unfinished match when there is one, else the bracket; `next(value)` is what follows a screen that
    ended with `value` (the bracket's "play": the next match; a match's "bracket": the bracket), None when the run is
    over (quit). Auto-play starts paused; whether it is paused goes from each screen to the next. Its screens have
    their own ctrl+q (no app-level keys).
    """

    TITLE = TITLE
    BINDINGS = ()

    def __init__(self, state: T.TournamentState, args: argparse.Namespace) -> None:
        """The run of `state` with the command line's fight options `args`."""
        self.state, self.args = state, args
        self.paused = True
        self.current: Presenter | None = None

    def first(self) -> Presenter:
        """The unfinished match, else the bracket."""
        self.current = self.screen()
        return self.current

    def screen(self) -> Presenter:
        """The unfinished match (resumed), else the bracket."""
        cur = unfinished(self.state)
        if cur is not None:
            return resumed_match_fight(self.state, *cur, self.args, paused=self.paused)
        return Bracket(self.state, countdown=COUNTDOWN, paused=self.paused)

    def next(self, value: object) -> Presenter | None:
        """The bracket's "play": the next match; a match's "bracket": the bracket (or a match to go on with)."""
        cur = self.current
        if isinstance(cur, Bracket):
            if value != PLAY:
                return self.done()
            self.paused = cur.paused
            nxt = self.state.next_match()
            self.current = match_fight(self.state, *nxt, self.args, paused=self.paused)
            return self.current
        if value != BRACKET or not isinstance(cur, MatchFight):
            return self.done()
        self.paused = cur.auto_paused
        self.current = self.screen()
        return self.current

    def done(self) -> None:
        """The run is over (quit)."""
        self.current = None
