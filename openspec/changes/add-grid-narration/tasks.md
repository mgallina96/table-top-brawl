## 1. Words for places

- [ ] 1.1 `where(c, chars, grid)` (by / near / in the middle of the room; "against the wall")
- [ ] 1.2 `describe_move()` with the ordered table from design.md
- [ ] 1.3 Pushes (`against`), drags, throw landings, flanking clause in `summary()`; `FLAG_TEXT` for movement flags
- [ ] 1.4 `positions_prose(chars, grid)`

## 2. Outputs

- [ ] 2.1 `resolve.py status --prose`
- [ ] 2.2 `fight.py`: `P` toggle, sub-title, `s` copies the positions line first

## 3. Tests

- [ ] 3.1 One test per row of the movement table, plus standing still
- [ ] 3.2 Push against the bar, drag toward the door, throw landing, flanking clause
- [ ] 3.3 Positions line (by / near / middle, close to, locked up with, pinned under)
- [ ] 3.4 Simulation: no digits / no "turn" with feature names removed; `test_data.py`: shipped map feature names have
  no digits
- [ ] 3.5 CLI `status --prose`; TUI copy with the toggle
- [ ] 3.6 `uv run pytest -n auto`

## 4. Docs

- [ ] 4.1 CLAUDE.md: output contract (movement sentences, positions line)
