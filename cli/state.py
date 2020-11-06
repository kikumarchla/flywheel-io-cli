"""Flywheel CLI global state."""

import typing as t
from dataclasses import dataclass

from cli.base import Context


@dataclass
class State:
    """Global CLI state."""

    command: t.Optional[str] = None
    no_interaction: bool = False


state = State()


def update_state(ctx: Context) -> None:
    """Update the state according to the given context object."""
    state.no_interaction = ctx.params.get("no_interaction", False)
    state.command = ctx.command.name
