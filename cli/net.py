"""Flywheel CLI networking module."""
import typing as t

import typer
from fw_core_client import CoreClient, get_client

from cli import __version__
from cli.config import load_config
from cli.state import state

APP_NAME = "Flywheel CLI"


def get_core_client(api_key: t.Optional[str] = None) -> CoreClient:
    """Get core client instance."""
    api_key = api_key or load_config().api_key
    if not api_key:
        typer.secho("ERROR: Not logged in.", fg=typer.colors.RED)
        raise typer.Exit(code=1)

    return get_client(
        client_name=APP_NAME,
        client_version=__version__,
        client_info=dict(command=state.command),
        api_key=api_key,
    )
