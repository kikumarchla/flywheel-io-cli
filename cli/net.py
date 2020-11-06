"""Flywheel CLI networking module."""
import typing as t

import typer
from fw_core_client import CoreClient
from fw_core_client import get_client as get_core_client_
from fw_http_client import get_client as get_http_client_

from cli import __version__
from cli.config import APP_NAME, load_config
from cli.state import state


def get_core_client(api_key: t.Optional[str] = None) -> CoreClient:
    """Get core client instance."""
    config = load_config()
    if not api_key and config.profile:
        # if not api key provided explicitly, try to get one from config
        login_profile = config.logins.get(config.profile)
        if login_profile:
            api_key = login_profile.api_key

    if not api_key:
        # if we still don't have an api key at this point then
        # fail ultimately
        typer.secho("ERROR: Not logged in.", fg=typer.colors.RED)
        raise typer.Exit(code=1)

    return get_core_client_(
        client_name=APP_NAME,
        client_version=__version__,
        client_info=dict(command=state.command),
        api_key=api_key,
    )


def get_http_client(**kwargs):
    """Get http client instance with set client name and version."""
    return get_http_client_(
        client_name=APP_NAME,
        client_version=__version__,
        **kwargs,
    )
