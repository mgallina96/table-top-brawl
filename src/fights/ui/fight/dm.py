"""The DM menu and form in Textual: the presenters of `fights.present.world.dm` drawn by the adapter.

`DMMenuScreen` and `DMFormScreen` are the `DMMenu` and `DMForm` presenters' screens (`F.ViewModal`); an app's
screen_of() draws those presenters with them (`F.DRAWN`). Every name of the old module (`Field`, `MENU`, `options()`,
`shaped()`, `Bad`, `UNDO` ...) is the presenter module's, re-exported here.
"""

from __future__ import annotations

from typing import ClassVar

from fights import fight as F
from fights.present.world import dm as _moved
from fights.present.world.dm import DMForm, DMMenu
from fights.ui import presenter_host as PH

globals().update({k: v for k, v in vars(_moved).items() if not k.startswith("__")})


class DMMenuScreen(F.ViewModal):
    """The DM menu (DMMenu) as Textual draws it."""

    PRESENTER = DMMenu
    HELP_GROUP = DMMenu.HELP_GROUP
    BINDINGS: ClassVar[list] = PH.screen_bindings(DMMenu)


class DMFormScreen(F.ViewModal):
    """One DM command's form (DMForm) as Textual draws it."""

    PRESENTER = DMForm
    HELP_GROUP = DMForm.HELP_GROUP
    BINDINGS: ClassVar[list] = PH.screen_bindings(DMForm)


F.DRAWN.update({DMMenu: DMMenuScreen, DMForm: DMFormScreen})
