"""Authentication commands.

- login: login or activate a previous login
- logout: remove active or all login profile(s)
- status: display login status (active profile)
"""
import time
import typing as t

import typer
from pydantic import BaseSettings, Field
from tabulate import tabulate

from .. import models as m
from .. import utils
from ..base import Exit
from ..config import ENV_PREFIX
from ..net import get_core_client
from ..state import state


class LoginConfig(BaseSettings):  # pylint: disable=too-few-public-methods
    """Login specific config class.

    Allows to read inputs from environment instead of prompting.
    """

    api_key: t.Optional[str] = Field(description="api key, skip prompt if specified")

    class Config:  # pylint: disable=too-few-public-methods
        """Enable envvar config using prefix the common prefix."""

        env_prefix = ENV_PREFIX


@utils.document_settings(LoginConfig)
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
        raise Exit()

    profile_name = profile or "default"
    login_config = LoginConfig()

    if profile_name in state.auth_config.logins:
        typer.echo(f"Using {utils.text_green(profile_name)} login profile ...")
        api_key = state.auth_config.logins[profile_name].api_key
    else:
        api_key = login_config.api_key or prompt_for_api_key()

    # TODO: handle error and re-prompt for a new api key if it is an
    # existing profile
    login_profile = get_login_profile(api_key)
    state.auth_config.logins[profile_name] = login_profile
    state.auth_config.profile = profile_name
    utils.write_json_file(state.auth_file, state.auth_config.dict())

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
        utils.write_json_file(state.auth_file, {})
        typer.echo("Removed all login profiles.")
        return

    profile = profile or state.auth_config.profile
    if not profile:
        raise Exit(code=1, msg="No active login profile found.")

    try:
        state.auth_config.logins.pop(profile)
    except KeyError as exc:
        msg = f"No profile with name: {profile}."
        raise Exit(code=1, msg=msg) from exc

    # set default as active if exists and logged out from the
    # currently active profile
    if profile == state.auth_config.profile and "default" in state.auth_config.logins:
        state.auth_config.profile = "default"
    elif profile == state.auth_config.profile:
        state.auth_config.profile = None

    # save the updated config
    utils.write_json_file(state.auth_file, state.auth_config.dict(exclude_none=True))
    typer.echo(f"Successfully logged out from {utils.text_green(profile)} profile.")


def status() -> None:
    """Display information about the currently active login profile."""
    if not state.auth_config.active_login:
        raise Exit(code=1, msg="No active login profile found.")
    echo_login_status()


def echo_login_profiles():
    """Print login profiles."""
    if not state.auth_config.logins:
        raise Exit(msg="No profile found.")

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
            active = utils.text_green("(active)")
        rows.append([name, login_.site, user_name, user_type, active])
    typer.echo(tabulate(rows, headers=["Name", "Site", "Name", "Type", ""]))


def echo_login_status() -> None:
    """Print login status."""
    assert state.auth_config.profile is not None, "No login profile set"
    assert state.auth_config.active_login is not None, "No active login set"
    profile = state.auth_config.profile
    active_login = state.auth_config.active_login
    login_status = [
        ("Profile name:", utils.text_green(profile)),
        ("Site:", utils.text_green(active_login.site)),
    ]
    info = active_login.auth_status.info
    if isinstance(info, m.DeviceInfo):
        login_status.append(
            (
                "Device type:",
                utils.text_green(info.type),
            )
        )
        login_status.append(
            (
                "Device label:",
                utils.text_green(info.label),
            )
        )
    if isinstance(info, m.UserInfo):
        name = f"{info.firstname} {info.lastname}"
        login_status.append(("User name:", utils.text_green(name)))
        login_status.append(("User email:", utils.text_green(info.email)))
    typer.echo(tabulate(login_status, tablefmt="plain"))


def get_login_profile(api_key: str) -> m.Login:
    """Collect login information for a given api key."""
    client = get_core_client(api_key=api_key)
    return m.Login(
        api_key=api_key,
        api_version=client.api_version,
        auth_status=dict(
            info=client.auth_status.info,
            is_admin=client.auth_status.user_is_admin,
            is_device=client.auth_status.is_device,
            roles=client.auth_status.roles,
        ),
        site=api_key.rsplit(":", maxsplit=1)[0],  # type: ignore
        updated_at=time.time(),
    )


def prompt_for_api_key(prompt_msg: t.Optional[str] = None) -> str:
    """Prompt for api key."""
    msg = prompt_msg or "Please enter your api key"
    if state.no_interaction:
        msg = (
            "Running in non-interactive mode and no api key provided.\n"
            "Specify the api key using the FW_CLI_API_KEY environment variable."
        )
        raise Exit(code=1, msg=msg)

    api_key = typer.prompt(msg, hide_input=True)

    utils.validate_api_key(api_key)  # type: ignore

    return api_key
