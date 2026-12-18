"""Presenters: a screen's state, keys and view in plain Python, drawn by a host (the web host, the test harness).

`kit` is what a screen shows (plain data), `events` what happens to it, `behave` how the interactive components
answer keys (as the TUI's widgets did, frozen in tests/__snapshots__), `keys` the binding
rows, panel keys and the key router, `focus` the focus order, `presenter` the `Presenter`, its `Context` and the
`Program` a host runs. `fights.present` imports neither Textual nor `fights.web` (`tests/test_layout.py`); the
hosts are `fights.web.host` and the test harness `tests/present.py`.
"""
