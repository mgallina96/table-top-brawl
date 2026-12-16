"""The fight screen's undo, free of Textual: taking the last played turn back, and keeping the fight state's turn order.

`Undo` writes the app's turn bookkeeping (the order, whose turn it is, the turn number, the round and the scenario's
progress) into the fight's state through `Session.turn()` (`sync_turns()`), and on `u` / `ctrl+z` takes the last
played turn back (`Session.undo_turn()`) and reads that bookkeeping back (`restore()`). A plain controller, not a
widget; LogStrip builds it (`app.log_strip.undo`) because it trims the strip and the narration log the undo touches.
Moved from `fights.ui.fight.undo` (web-fight), which re-exports it.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from rich.text import Text

from fights.engine import objectives as OB
from fights.engine import resolve as R
from fights.engine.session import ReplayError
from fights.present.fight.text import TELL_STYLE

if TYPE_CHECKING:
    from fights.engine.session import Undone
    from fights.present.fight.owner import Fight

AUTO_PAUSE = "undo: p resumes, . plays one turn"  # why auto-play pauses when a turn is taken back with the AI on


class Undo:
    """Undo for a fight screen: the turn bookkeeping in the state, the key's flow and what it restores."""

    def __init__(self, fight: Fight) -> None:
        """Set up undo for `fight` (the app holds the order, the turn and the scenario state it writes and reads)."""
        self.fight = fight

    # ------------------------------------------------------------------ the bookkeeping, in the state
    def sync_turns(self, *, begin: bool = False) -> None:
        """The app's turn order, actor, turn number, round state and scenario progress into the fight's state.

        Only what differs from the state's is logged (nothing when all is the same and `begin` is False). `begin`
        marks the start of a turn a fighter can play: where `Session.undo_turn()` goes back to.
        """
        f = self.fight
        if not f.order:  # not started (or nobody left)
            return
        f.session.turn(
            order=f.order,
            keys={i: f.init_keys[i] for i in f.order if i in f.init_keys},
            at=f.turn,
            no=f.turn_no,
            due=f.round_due,
            scenario=f.sc.to_json(),
            begin=begin,
        )

    def read_turns(self) -> bool:
        """The state's order, actor, turn number and round state read into the app; False when it has none."""
        f = self.fight
        turns = f.session.state.turns
        if turns is None or not turns.order:
            return False
        f.order = list(turns.order)
        f.init_keys = {i: tuple(k) for i, k in turns.keys.items()}
        f.turn, f.turn_no, f.round_due = turns.at, turns.no, turns.due
        if f.session.state.scenario is not None:
            f.sc = OB.ScenarioState.from_json(f.session.state.scenario)
        return True

    # ------------------------------------------------------------------ the key
    def undo(self) -> None:
        """`u`, `ctrl+z`: the last played turn taken back; the fight shows that turn's start again."""
        f = self.fight
        if f.thinking:
            f.notify("The AI is still thinking", severity="warning")
            return
        if why := f.undo_refusal():
            f.notify(why, severity="warning")
            return
        f.board.finish_motion()  # a turn being animated goes on first: it is the one taken back
        if not f.session.can_undo_turn():
            f.notify("Nothing to undo", severity="warning")
            return
        f.autoplay.cancel_auto()
        f.autoplay.drop_stream()  # the picks ahead were computed from the turns taken back
        try:
            undone = f.session.undo_turn()
        except ReplayError as e:
            f.notify(f"Can't take the turn back: {e}", severity="error")
            return
        self.restore(undone)

    def restore(self, undone: Undone) -> None:
        """The app shows the start of the turn the state is at: order, round, scenario, map, roster, panels, logs."""
        f = self.fight
        self.read_turns()
        state = f.session.state
        f.env_text = ",".join(sorted(state.env))
        f.over, f.next_up = False, True
        f.dest, f.away, f.away_mode, f.then, f.then_mode, f.aim = None, None, False, None, False, None
        f.shells, f.hit_ids = [], {}
        f.summaries, f.summary_actor = [], None
        f.ai_note = f.auto_best = f.varied = f.stall_before = None
        f.auto_streak = 0
        f.actions.set_acting(on=True)
        if (view := f.board.map_view()) is not None:
            view.clear_callouts()
        f.board.follow_actor()
        f.show_turn_start()
        f.update_subtitle()
        if not (f.expanded or f.log_tall):
            f.part("actions").focus()
        self.take_back_logs(undone)
        if f.auto:
            f.autoplay.pause_auto(AUTO_PAUSE)
        f.save_settings()

    def take_back_logs(self, undone: Undone) -> None:
        """The narrator lines of the undone turns off narration.txt and the strip; the `# Undone` line in the log."""
        f = self.fight
        for text in f.log_strip.narration.take_back([text for text, _ in undone.tail]):
            f.log_line(f"# narration.txt: could not take back: {text}", "dim")
        stay = [text for text, stays in undone.tail if stays]  # told of an older turn after these: written again
        f.log_strip.drop_summaries_after(f.session.seq - len(stay))
        for text in stay:
            f.log_strip.narration.add(f.round_no, text)
            f.log_strip.strip_add("summary", Text(text, style=TELL_STYLE))
        who = next((c["name"] for c in f.chars if R.fid(c) == undone.actor), "?")
        msg = f"Undone: back to the start of turn {undone.no} ({who}'s turn)"
        f.log_line(f"# {msg}", "dim")
        f.notify(msg)
