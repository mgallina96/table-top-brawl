## 1. Layout

- [ ] 1.1 The new tree and CSS (design Decision 1); `#left`, `#panes`, `#env`, the panes rule of `fit_log()` removed
- [ ] 1.2 The map window fitted to the pane (Decision 2); `WINDOWS`/`window_size()` removed; the minimum pane size
- [ ] 1.3 Narrow and short terminals, `m`, `M`, `move_details()` between the sidebar and the right column (Decision 3)

## 2. Panels

- [ ] 2.1 The roster's columns, bars and short conditions; holding and cells into the details (Decision 4)
- [ ] 2.2 Targets sized to their rows; blocked actions folded and `h`; compact Act / Dry run; pool and compel only when
  needed (Decision 5)
- [ ] 2.3 `EnvScreen` and `e`; `env_text` everywhere `#env` was read; the scene line in the details (Decision 6)

## 3. Tests

- [ ] 3.1 `tests/test_fight.py`: the layout at 160×45, 200×55, 90×30 (and `m`), 120×25; the roster columns and the
  big-fight cap; targets' height; folding and `h`; the tags dialog (apply, cancel, saved); `TestKeys` (`e`, `h`); tests
  that typed into `#env` moved to the dialog; the expanded map unchanged. Where rounding differs from the spec's values
  by a row or column, fix the spec's numbers to what the code does and say so in the PR
- [ ] 3.2 `tests/test_viewport.py` and `tests/test_motion.py`: what depended on `WINDOWS` uses the fitted window
- [ ] 3.3 `uv run pytest -n auto` green; `tests/stress.sh 3`; the frozen drawing and `test_frozen_ai.py` unchanged

## 4. Docs

- [ ] 4.1 CLAUDE.md: the Layout paragraph, the map pane's size, the roster, `e`, `h`; screenshots (SVG via
  `app.save_screenshot()`) at 160×45 on the bar and 200×55 on the warehouse attached to the PR if possible
