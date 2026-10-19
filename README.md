# Brawl

A dice-based brawl resolver for fiction. Characters are JSON sheets with six stats and moves of their own; fights are
played one action at a time on a grid map, with opposed d10 rolls, conditions, grappling, terrain and traps. Every turn
ends with a narrator's line in plain words, ready to turn into prose.

- **The fight screen** (`fight.py`): play a scenario or a free fight in the terminal, on maps from a 10×10 arena to a
  50×50 warehouse, with the AI suggesting moves or playing any side.
- **The editor** (`editor.py`): make actions, characters, creatures, maps and scenarios, with checks as you type,
  balance figures and a strength rating.
- **The command line** (`resolve.py`): resolve one action at a time and get the outcome as JSON, for narrators who run
  the fight themselves.

![The fight screen](docs/manual/images/fight.svg)

## Install

You need Python 3.14+ and [uv](https://docs.astral.sh/uv/):

```bash
uv sync
```

## Play

```bash
uv run python fight.py
```

opens the scenario picker: pick **Dogs in the Alley**, choose two fighters for its slots, and fight. Or go straight in:

```bash
uv run python fight.py --scenario dogs_in_the_alley fighters/aida_grassi.json fighters/zoie_ross.json
```

On your turn pick a target (`t`), an action (arrow keys), and press `x` to act. `i` asks the AI for a move, `?` lists
every key, ctrl+q quits; the fight is saved every turn and `--resume` goes on with it.

## Read on

- [The manual](docs/manual/README.md)
- **I want to play**: [Getting started](docs/manual/getting-started.md), [Playing a fight](docs/manual/playing.md),
  [The fight screen](docs/manual/fight-screen.md), [Keys](docs/manual/keys.md)
- **I want to make things**: [Characters](docs/manual/characters.md), [Actions](docs/manual/actions.md),
  [Maps](docs/manual/maps.md), [Scenarios](docs/manual/scenarios.md), [The editor](docs/manual/editor.md),
  [The command line](docs/manual/command-line.md)

## For developers

- Tests: `uv run pytest -n auto` ([docs/dev/testing.md](docs/dev/testing.md)).
- The developer reference is in [docs/dev/](docs/dev/), the specs and planned changes in [openspec/](openspec/).
- Start with [CLAUDE.md](CLAUDE.md): how the modules fit together and the rules that bite.
