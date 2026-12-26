# Table Top Brawl

A dice-based brawl resolver for fiction. Characters are JSON sheets with six stats and moves of their own; fights are
played one action at a time on a grid map, with opposed d10 rolls, conditions, grappling, terrain and traps. Every turn
ends with a narrator's line in plain words, ready to turn into prose.

- **The fight screen** (`uv run fight`): play a scenario, a free fight or a tournament in your browser, on maps from a 10×10 arena to a
  50×50 warehouse, with the AI suggesting moves or playing any side.
- **The editor** (`uv run editor`): make, edit and delete actions, characters, creatures, objects, maps, scenarios and
  tilesets, with checks as you type, balance figures and a strength rating.
- **The command line** (`uv run fights-resolve`): resolve one action at a time and get the outcome as JSON, for narrators who run
  the fight themselves.

![The fight screen](docs/manual/images/fight.png)

The fights are violent: there is blood, dismemberment and death, drawn on the map and told in the text. The optional
narrator, which writes prose, calls Anthropic's API with a key of your own; everything else runs on your computer.

## Install

You need Python 3.14+ (uv gets it for you) and [uv](https://docs.astral.sh/uv/):

```bash
git clone https://github.com/mgallina96/table-top-brawl.git
cd table-top-brawl
uv sync
```

`uv sync` installs the project and its commands (`fight`, `editor`, `fights-resolve`, `fights-rating`,
`fights-balance`, `fights-uuid-names`). After updating the checkout:

```bash
git pull
uv sync                              # the commands and packages of the new version
uv run fights-uuid-names --dry-run   # what would get a uuid file name (sheets you added by hand, say)
uv run fights-uuid-names             # rename them, and fix the scenarios, tournaments and saved fights that link to them
```

## Play

```bash
uv run fight
```

opens the start menu: pick **New**, then **New scenario**, then **Dogs in the Alley**, choose two fighters for its slots, and fight.
The same menu goes on with a saved fight or tournament, and starts a free fight or a tournament. Or go straight in:

```bash
uv run fight --scenario "Dogs in the Alley" "Aida Grassi" "Zoie Ross"
```

Scenarios, fighters and maps are named on the command line by their names (their files have uuid names; the editor's
Export writes a readable copy).

On your turn pick a target (`t`), an action (arrow keys), and press `x` to act. `i` asks the AI for a move, `?` lists
every key, ctrl+q quits back to the menu; the fight is saved every turn and the menu (or `--resume`) goes on with it.

## Read on

- [The manual](docs/manual/README.md)
- **I want to play**: [Getting started](docs/manual/getting-started.md), [Playing a fight](docs/manual/playing.md),
  [The fight screen](docs/manual/fight-screen.md), [Keys](docs/manual/keys.md)
- **I want to make things**: [Characters](docs/manual/characters.md), [Actions](docs/manual/actions.md),
  [Maps](docs/manual/maps.md), [Scenarios](docs/manual/scenarios.md), [The editor](docs/manual/editor.md),
  [The command line](docs/manual/command-line.md)

## For developers

A personal project, written with Claude Code and shared as it is.

- Layout: the package `fights` under `src/` (the command lines `src/fights/fight.py` and `src/fights/editor.py`, the
  engine in `src/fights/engine/` with no UI code, `src/fights/engine/paths.py` holding every default location, the
  screens as presenters in `src/fights/present/`, the web front end in `src/fights/web/` with its client's sources in
  `web/client/`), installed by `uv sync`; all the data (common actions, objects and creatures, fighters,
  maps, scenarios, tilesets, fight logs) under `data/`.
- Tests: `uv run python tests/select.py --touched --run` (the touched test files; every pull request runs what its
  changes need on GitHub), or `uv run pytest -n auto --dist worksteal --full` (everything, on demand) ([docs/dev/testing.md](docs/dev/testing.md));
  lint: `uv run ruff format .` and `uv run ruff check --fix .`.
- Start with [docs/dev/architecture.md](docs/dev/architecture.md): the model, the modules and the developer docs.
- The specs and planned changes are in [openspec/](openspec/); [CLAUDE.md](CLAUDE.md) holds the rules that bite.

## Licence

[MIT](LICENSE). The page ships other people's work under its own licences: [third-party notices](THIRD_PARTY_NOTICES.md).
