"""Flywheel CLI networking module."""
import typing as t

import fw_core_client
import fw_http_client

from . import __version__
from .base import Exit
from .config import APP_NAME
from .state import state


def get_core_client(api_key: t.Optional[str] = None) -> fw_core_client.CoreClient:
    """Get core client instance."""
    if not api_key and state.auth_config.active_login:
        # if not api key provided explicitly, try to get one from config
        api_key = state.auth_config.active_login.api_key

    if not api_key:
        # if we still don't have an api key at this point then fail ultimately
        raise Exit(code=1, msg="Not logged in.")

    return fw_core_client.get_client(
        client_name=APP_NAME,
        client_version=__version__,
        client_info=dict(command=state.command),
        api_key=api_key,
        headers={"X-Accept-Feature": "Subject-Container"},
    )


def get_http_client(**kwargs) -> fw_http_client.HttpClient:
    """Get http client instance with set client name and version."""
    return fw_http_client.get_client(
        client_name=APP_NAME, client_version=__version__, **kwargs
    )
