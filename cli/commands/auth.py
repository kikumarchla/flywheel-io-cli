"""Authentication commands.

- login: login or activate a previous login
- logout: remove active or all login profile(s)
- satus: display login status (active profile)
"""
import os
import time
import typing as t

import typer
from tabulate import tabulate

from cli import models as m
from cli import util
from cli.config import load_config, save_config
from cli.net import get_core_client
from cli.state import state


def login(
    profile: t.Optional[str] = typer.Option(
        "default",
        "-p",
        "--profile",
        metavar="NAME",
        help="Login profile name.",
    ),
    list_: bool = typer.Option(  # pylint: disable=redefined-builtin
        False,
        "-l",
        "--list",
        show_default=False,
        help="List available login profiles.",
    ),
) -> None:
    """Login to Flywheel and save as a login profile.

    When using an existing profile then that profile
    will be activated and this command won't ask for
    an api key otherwise a new login profile will be
    created and saved with the specified name.
    The default profile name is `default`.

    Use the FW_CLI_API_KEY environment variable to skip prompt.
    """
    if list_:
        echo_login_profiles()
        raise typer.Exit()

    profile_name = profile or "default"
    config = load_config()

    if profile_name in config.logins:
        typer.echo(f"Using {util.text_green(profile_name)} login profile ...")
        api_key = config.logins[profile_name].api_key
    else:
        api_key = os.environ.get("FW_CLI_API_KEY") or prompt_for_api_key()

    # pylint: disable=fixme
    # TODO: handle error and re-prompt for a new api key if it is an
    # existing profile
    login_profile = get_login_profile(api_key)

    config.logins[profile_name] = login_profile  # type: ignore
    # set profile active by default
    config.profile = profile_name
    # presist config
    save_config(config)
    typer.echo("Successfully logged in. Details:")
    echo_login_status(profile_name, config.logins[profile_name])


def logout(
    profile: t.Optional[str] = typer.Option(
        None,
        "-p",
        "--profile",
        metavar="NAME",
        help="Login profile name.",
    ),
    all: bool = typer.Option(  # pylint: disable=redefined-builtin
        False,
        "--all",
        show_default=False,
        help="Remove all login profiles.",
    ),
) -> None:
    """Remove currently active/specified/all login profile(s)."""
    config = load_config()
    if all:
        config.logins = {}
        config.profile = None
        save_config(config)
        typer.echo("Removed all login profiles.")
        raise typer.Exit()

    profile = profile or config.profile
    if not profile:
        typer.echo("No active login profile found.")
        raise typer.Exit(code=1)

    if profile not in config.logins:
        typer.echo(util.text_red(f"ERROR: No profile with name: {profile}."))
        raise typer.Exit(code=2)

    config.logins.pop(profile)
    # if logged out from the currently active one
    # try to set default as active, otherwise set
    # active to None
    if profile == config.profile and "default" in config.logins:
        config.profile = "default"
    elif profile == config.profile:
        config.profile = None
    # save the updated config
    save_config(config)
    typer.echo(f"Successfully logged out from {util.text_green(profile)} profile.")


def status() -> None:
    """Display information about the currently active login profile."""
    config = load_config()
    if not config.profile:
        typer.echo("No active login profile found.")
        raise typer.Exit(code=1)
    echo_login_status(config.profile, config.logins[config.profile])


def echo_login_profiles():
    """Print login profiles."""
    config = load_config()
    if not config.logins:
        typer.echo("No profile found.")
        raise typer.Exit()

    rows = []
    for name, profile in (config.logins).items():
        info = profile.auth_status.info
        if profile.auth_status.is_device:
            user_name = info.label
            user_type = "device"
        else:
            user_name = f"{info.firstname} {info.lastname}"
            user_type = "user"
        active = util.text_green("(active)") if config.profile == name else ""
        rows.append([name, profile.site, user_name, user_type, active])
    typer.echo(tabulate(rows, headers=["Name", "Site", "Name", "Type", ""]))


def echo_login_status(profile_name: str, profile: m.Login) -> None:
    """Print login status."""
    login_status = [
        ("Profile name:", util.text_green(profile_name)),
        ("Site:", util.text_green(profile.site)),
    ]
    if profile.auth_status.is_device:
        login_status.append(
            (
                "Device type:",
                util.text_green(profile.auth_status.info.type),  # type: ignore
            )
        )
        login_status.append(
            (
                "Device label:",
                util.text_green(profile.auth_status.info.label),  # type: ignore
            )
        )
    else:
        name = (
            f"{profile.auth_status.info.firstname} "  # type: ignore
            f"{profile.auth_status.info.lastname}"  # type: ignore
        )
        login_status.append(("User name:", util.text_green(name)))
        login_status.append(
            (
                "User email:",
                util.text_green(profile.auth_status.info.email),  # type: ignore
            )
        )
    typer.echo(tabulate(login_status, tablefmt="plain"))


def get_login_profile(api_key: str) -> m.Login:
    """Collect login informations for a given api key."""
    client = get_core_client(api_key=api_key)
    # collect any information from core that is needed
    # to fill the login profile
    version_resp = client.get("/version")
    status_resp = client.get("/auth/status")
    if status_resp.is_device:
        info_resp = client.get(f"/devices/{status_resp.origin.id}")
    else:
        info_resp = client.get("/users/self")
    # set the profile in the config
    return m.Login(
        api_key=api_key,
        api_version=version_resp.release,
        auth_status=dict(
            info=info_resp,
            is_admin=status_resp.user_is_admin,
            is_device=status_resp.is_device,
            roles=status_resp.roles,
        ),
        site=api_key.rsplit(":", maxsplit=1)[0],  # type: ignore
        updated_at=time.time(),
    )


def prompt_for_api_key(prompt_msg: t.Optional[str] = None) -> str:
    """Prompt for api key."""
    msg = prompt_msg or "Please enter your api key"
    if state.no_interaction:
        typer.echo(
            util.text_red(
                "ERROR: Running in non-interactive mode and no api key provided.\n"
                "Specify the api key using the FW_CLI_API_KEY environment variable."
            )
        )
        raise typer.Exit(code=1)

    api_key = typer.prompt(msg, hide_input=True)

    util.validate_api_key(api_key)  # type: ignore

    return api_key
