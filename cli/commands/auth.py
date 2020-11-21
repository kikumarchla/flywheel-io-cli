"""Authentication commands.

- login: login or activate a previous login
- logout: remove active or all login profile(s)
- satus: display login status (active profile)
"""
import time
import typing as t

import typer
from pydantic import BaseSettings, Field
from tabulate import tabulate

from cli import models as m
from cli import util
from cli.config import ENV_PREFIX
from cli.net import get_core_client
from cli.state import state


class LoginConfig(BaseSettings):  # pylint: disable=too-few-public-methods
    """Login specific config class.

    Allows to read inputs from environment instead of prompting.
    """

    api_key: t.Optional[str] = Field(description="api key, skip prompt if specified")

    class Config:  # pylint: disable=too-few-public-methods
        """Enable envvar config using prefix the common prefix."""

        env_prefix = ENV_PREFIX


@util.document_settings(LoginConfig)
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

    When using an existing profile then that profile will be activated
    and this command won't ask for an api key otherwise a new login
    profile will be created and saved with the specified name.
    The default profile name is `default`.
    """
    if list_:
        echo_login_profiles()
        raise typer.Exit()

    profile_name = profile or "default"
    login_config = LoginConfig()

    if profile_name in state.auth_config.logins:
        typer.echo(f"Using {util.text_green(profile_name)} login profile ...")
        api_key = state.auth_config.logins[profile_name].api_key
    else:
        api_key = login_config.api_key or prompt_for_api_key()

    # pylint: disable=fixme
    # TODO: handle error and re-prompt for a new api key if it is an
    # existing profile
    login_profile = get_login_profile(api_key)
    state.auth_config.logins[profile_name] = login_profile
    state.auth_config.profile = profile_name
    util.write_json_file(state.auth_file, state.auth_config.dict())

    typer.echo("Successfully logged in. Details:")
    echo_login_status()


def logout(
    profile: t.Optional[str] = typer.Option(
        None,
        "-p",
        "--profile",
        metavar="NAME",
        help="Login profile name.",
    ),
    all_: bool = typer.Option(  # pylint: disable=redefined-builtin
        False,
        "-a",
        "--all",
        show_default=False,
        help="Remove all login profiles.",
    ),
) -> None:
    """Remove currently active/specified/all login profile(s)."""
    if all_:
        util.write_json_file(state.auth_file, {})
        typer.echo("Removed all login profiles.")
        raise typer.Exit()

    profile = profile or state.auth_config.profile
    if not profile:
        typer.echo("No active login profile found.")
        raise typer.Exit(code=1)

    try:
        state.auth_config.logins.pop(profile)
    except KeyError as exc:
        typer.echo(util.text_red(f"ERROR: No profile with name: {profile}."))
        raise typer.Exit(code=1) from exc

    # set default as active if exists and logged out from the
    # currently active profile
    if profile == state.auth_config.profile and "default" in state.auth_config.logins:
        state.auth_config.profile = "default"
    elif profile == state.auth_config.profile:
        state.auth_config.profile = None

    # save the updated config
    util.write_json_file(state.auth_file, state.auth_config.dict(exclude_none=True))
    typer.echo(f"Successfully logged out from {util.text_green(profile)} profile.")


def status() -> None:
    """Display information about the currently active login profile."""
    if not state.auth_config.active_login:
        typer.echo("No active login profile found.")
        raise typer.Exit(code=1)
    echo_login_status()


def echo_login_profiles():
    """Print login profiles."""
    if not state.auth_config.logins:
        typer.echo("No profile found.")
        raise typer.Exit()

    rows = []
    for name, login_ in (state.auth_config.logins).items():
        active = ""
        info = login_.auth_status.info
        if login_.auth_status.is_device:
            user_name = info.label
            user_type = "device"
        else:
            user_name = f"{info.firstname} {info.lastname}"
            user_type = "user"
        if login_ == state.auth_config.active_login:
            active = util.text_green("(active)")
        rows.append([name, login_.site, user_name, user_type, active])
    typer.echo(tabulate(rows, headers=["Name", "Site", "Name", "Type", ""]))


def echo_login_status() -> None:
    """Print login status."""
    assert state.auth_config.profile is not None, "No login profile set"
    assert state.auth_config.active_login is not None, "No active login set"
    profile = state.auth_config.profile
    active_login = state.auth_config.active_login
    login_status = [
        ("Profile name:", util.text_green(profile)),
        ("Site:", util.text_green(active_login.site)),
    ]
    info = active_login.auth_status.info
    if isinstance(info, m.DeviceInfo):
        login_status.append(
            (
                "Device type:",
                util.text_green(info.type),
            )
        )
        login_status.append(
            (
                "Device label:",
                util.text_green(info.label),
            )
        )
    if isinstance(info, m.UserInfo):
        name = f"{info.firstname} {info.lastname}"
        login_status.append(("User name:", util.text_green(name)))
        login_status.append(("User email:", util.text_green(info.email)))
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
