## Context

`fight.DELAY` (0.8 s) is the one pause between an auto fighter's pick showing and `auto_fire()` playing it;
`start_auto()` passes it to `set_timer`. Per-fight state already travels in `fight.settings` (`settings()`,
`load_settings()`, `save_settings()` writes only on a change) and `--resume` merges it with the command line
(`--side`, `--lethality`, `--env` win, `--auto` adds). The tests monkeypatch `F.DELAY` (a tiny value to let auto turns
fire, 60 to keep them from firing), so those keep working if the constant stays the default.

## Goals / Non-Goals

**Goals:**

- A per-fight delay, set with `--delay`, changed with keys during the fight, shown, saved and restored on resume.

**Non-Goals:**

- Cutting short a timer that is already scheduled (the change applies from the next one).
- Any per-fighter delay, or a free-text delay prompt in the screen.

## Decisions

- **`FightApp.delay`**, a new keyword `delay: float | None = None` of the constructor, falling back to `DELAY` when
  None (read at construction, so a test patching `F.DELAY` before building the app still works). `start_auto()` uses
  `self.delay` instead of the constant. Alternative: mutate the module constant: rejected, it is global and can't be
  saved per fight.
- **A fixed ladder**, `DELAYS = (0, 0.2, 0.4, 0.8, 1.5, 3, 6)`, stepped by `+` (faster: the next smaller value) and
  `-` (slower: the next larger value). From a value off the ladder (`--delay 1`) a key goes to the nearest ladder
  value in its direction; at either end it stays and says so in a notification. Alternative: multiply/divide by a
  factor: rejected, the numbers drift and are hard to show.
- **Delay 0** is valid. Textual timers divide by the interval, so the timer is scheduled with
  `max(self.delay, MIN_DELAY)` (`MIN_DELAY = 0.01`); the displayed and saved value stays 0.
- **Keys** are `Binding("plus", "faster", ...)` and `Binding("minus", "slower", ...)`. Each action sets
  `self.delay`, logs `Auto-play delay: 0.4 s`, notifies, refreshes the display and calls `save_settings()`.
- **Display**: the sub-title (already used for the ground objects) gets `  |  AI delay 0.8 s` while `self.auto` is
  non-empty; one `update_subtitle()` builds it, called where the sub-title is set today and after a change of delay or
  of `self.auto`.
- **Settings**: `settings()` gains `"delay"`; `load_settings()` returns it, `DELAY` for a file without it. In
  `main()` the `--delay` option (type float, default None) is validated (`>= 0` and finite, `p.error` otherwise) and
  wins over the saved value, which wins over `DELAY`.

## Risks / Trade-offs

- [A very small delay (0) floods the log and the 200-turn `AUTO_CAP` pauses quickly] -> that cap is the intended
  stop, unchanged.
- [A timer already scheduled plays at the old pace] -> accepted and documented; the next auto turn uses the new one.
- [`+` needs shift on many layouts] -> `=` is bound to the same action too, hidden from the footer.
