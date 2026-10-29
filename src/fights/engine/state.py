"""A fight as a value: the definitions it is played with, and (below) the state that changes during it.

`Library` is the common pools (actions, objects, creatures) read from their folders, plus each sheet's action pool.
Definitions never change while a fight is played, so what a library computes from them is cached on it.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path


class Library:
    """The common action, object and creature pools of a set of folders, and the action pool of a sheet.

    The folders are read the first time a pool is asked for (`actions`, `objects`, `creatures`) and not again; a
    library is read-only from then on. `pool(sheet)` is a sheet's own actions over the common ones its creature type
    allows, computed once per sheet (its `actions` list, its creature type and whether it is a fixture) and kept.
    """

    def __init__(self, actions: Path | str, objects: Path | str, creatures: Path | str) -> None:
        """A library of these folders (or single files); nothing is read yet."""
        self.paths: tuple[Path, Path, Path] = (actions, objects, creatures)  # type: ignore[assignment]
        self._actions: list | None = None
        self._objects: list | None = None
        self._creatures: list | None = None
        self._pools: dict[tuple, tuple[list, int, list]] = {}

    @property
    def actions(self) -> list:
        """The pool every character can use (every file under the actions folder)."""
        if self._actions is None:
            from fights.engine import resolve as R  # noqa: PLC0415  resolve imports this module

            self._actions = R.checked_entries(
                self.paths[0],
                "actions",
                lambda a: a.get("id"),
                R.check_action_conditions,
                lambda a: f"action {a.get('id')!r}",
                source="common",
            )
        return self._actions

    @property
    def objects(self) -> list:
        """Templates of the objects a scene can add to the ground (every file under the objects folder)."""
        if self._objects is None:
            from fights.engine import resolve as R  # noqa: PLC0415  resolve imports this module

            self._objects = R.checked_entries(
                self.paths[1],
                "objects",
                lambda o: o.get("name"),
                lambda o: R.check_object(o, template=True),
                lambda o: f"{o.get('name')}",
            )
        return self._objects

    @property
    def creatures(self) -> list:
        """Templates of the generic creatures a fight can spawn (every file under the creatures folder)."""
        if self._creatures is None:
            from fights.engine import resolve as R  # noqa: PLC0415  resolve imports this module

            self._creatures = R.checked_entries(
                self.paths[2], "creatures", lambda t: t.get("id"), R.check_creature, lambda t: f"{t.get('id')}"
            )
        return self._creatures

    def pool(self, sheet: Mapping) -> list:
        """The sheet's action pool: the common pool its creature type allows, its own actions winning by id.

        Computed once per sheet and kept (a sheet's `actions` don't change while it is played).
        """
        mine = sheet.get("actions")
        key = (id(mine), sheet.get("creature_type", "humanoid"), bool(sheet.get("fixed")))
        hit = self._pools.get(key)
        if hit is None or hit[0] is not mine or hit[1] != len(mine or ()):
            from fights.engine import resolve as R  # noqa: PLC0415  resolve imports this module

            hit = self._pools[key] = (mine, len(mine or ()), R.build_pool(sheet, self.actions))
        return hit[2]
