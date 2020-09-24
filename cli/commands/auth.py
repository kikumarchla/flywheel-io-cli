"""Authentication commands.

- login: Login to Flywheel and save api key.
- logout: Logout and remove saved api key.
- satus: Display login status.
"""
import functools
import typing as t

import typer
from fw_core_client import CoreClient

from cli.config import Config, load_config, save_config
from cli.net import get_core_client


def login(api_key: str) -> None:
    """Login to Flywheel and save api key."""
    client = get_core_client(api_key=api_key)
    auth_status = get_auth_status(client)
    save_config(Config(api_key=api_key))
    echo_login_status(auth_status)


def logout() -> None:
    """Logout and remove saved api key."""
    config = load_config()
    config.api_key = None
    save_config(config)
    typer.echo("Successfully logged out.")


def status() -> None:
    """Display login status."""
    client = get_core_client()
    auth_status = get_auth_status(client)
    echo_login_status(auth_status)


def echo_login_status(auth_status) -> None:
    """Print login status."""
    style = functools.partial(typer.style, fg=typer.colors.GREEN)
    if auth_status.is_device:
        typer.echo("Logged in with device key")
        typer.echo(f"Device type: {style(auth_status.info.type)}")
        typer.echo(f"Device name: {style(auth_status.info.name)}")
    else:
        typer.echo("Logged in with user api key")
        name = f"{auth_status.info.firstname} {auth_status.info.lastname}"
        typer.echo(f"Username: {style(name)}")


def get_auth_status(client: CoreClient) -> t.Dict[str, t.Any]:
    """Get authentication status.

    Also fetch user/device info depending on
    what kind of api-key used when logged in.
    """
    auth_status = client.get("/auth/status")
    fetch_info_url = (
        f"/devices/{auth_status.origin.id}" if auth_status.is_device else "/users/self"
    )
    auth_status["info"] = client.get(fetch_info_url)
    return auth_status
