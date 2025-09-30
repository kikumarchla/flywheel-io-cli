"""Login and logout commands."""

from concurrent.futures import ThreadPoolExecutor
from enum import Enum

from fw_client import (
    ClientError,
    ConnectError,
    ServerError,
    TimeoutException,
    ValidationError,
)
from rich import print as rprint
from typer import Context, Exit, Option

from .. import ENV_PREFIX
from ..exceptions import Error
from ..state import Profile, get_fw_client, get_state
from ..styles import red


class LoginStatus(Enum):
    """Enum representing login status."""

    NOT_LOGGED_IN = "not_logged_in"
    LOGGED_IN = "logged_in"
    EXPIRED_KEY = "expired_key"
    INVALID_KEY = "invalid_key"
    UNREACHABLE = "unreachable"


def get_login_status(profile: Profile | None = None) -> LoginStatus:  # noqa: PLR0911
    """Get the current login status as an enum."""
    if profile:
        fw = get_fw_client(
            profile.api_key, connect_timeout=1, read_timeout=1, retry_total=0
        )
    else:
        state = get_state()
        if not state.has_profile:
            return LoginStatus.NOT_LOGGED_IN
        fw = state.fw

    try:
        fw.get("/api/auth/status")
        return LoginStatus.LOGGED_IN
    except (ConnectError, TimeoutException, ServerError):
        return LoginStatus.UNREACHABLE
    except ClientError as e:
        errtext = e.response.text.lower()
        if "expired" in errtext:
            return LoginStatus.EXPIRED_KEY
        elif "invalid key" in errtext:
            return LoginStatus.INVALID_KEY
        else:
            return LoginStatus.NOT_LOGGED_IN


def get_login_status_message() -> str:
    """Get a formatted message describing the current login status."""
    state = get_state()
    status = get_login_status()

    if status == LoginStatus.NOT_LOGGED_IN:
        if not state.has_profile:
            return "Not logged in"
        return f"{red('Error:')} Not logged in to {state.profile.format()}."
    elif status == LoginStatus.LOGGED_IN:
        return f"Logged in to {state.profile.format()}"
    elif status == LoginStatus.EXPIRED_KEY:
        return f"{red('Error:')} API key expired for {state.profile.format()}"
    elif status == LoginStatus.INVALID_KEY:
        return (
            f"{red('Error:')} Invalid API key for {state.profile.format()}.\n"
            f"Ensure the key is not deleted."
        )
    elif status == LoginStatus.UNREACHABLE:
        return f"{red('Error:')} Unable to reach {state.profile.format()}. Check your network connection."


def show_status(ctx: Context, status_option: bool) -> None:
    """Display the current login status and exit when using --status."""
    if not status_option or ctx.resilient_parsing:
        return
    message = get_login_status_message()
    rprint(message)
    raise Exit()


def show_list(ctx: Context, list_option: bool) -> None:
    """Display the saved profiles and exit when using --list."""
    if not list_option or ctx.resilient_parsing:
        return
    state = get_state()
    if not state.config.profiles:
        rprint("No login profiles found")
    else:
        with ThreadPoolExecutor(
            max_workers=min(len(state.config.profiles), 10)
        ) as executor:
            futures = {
                profile.name: executor.submit(get_login_status, profile)
                for profile in state.config.profiles
            }
            for profile in state.config.profiles:
                active = profile.name == state.profile_name
                prefix = "*" if active else " "
                status = futures[profile.name].result()
                validity = (
                    ""
                    if status == LoginStatus.LOGGED_IN
                    else red(" [Unreachable]")
                    if status == LoginStatus.UNREACHABLE
                    else red(" [Invalid profile]")
                )
                rprint(f"{prefix} {profile.format()}{validity}")
    raise Exit()


def login(
    status: bool = Option(
        False,
        "--status",
        is_eager=True,
        callback=show_status,
        show_default=False,
        help="Show the login status and exit",
    ),
    list_: bool = Option(
        False,
        "--list",
        is_eager=True,
        callback=show_list,
        show_default=False,
        help="List saved login profiles and exit",
    ),
    api_key: str = Option(
        None,
        "--api-key",
        hidden=True,
        prompt="Flywheel API key",
        hide_input=True,
        envvar=f"{ENV_PREFIX}_API_KEY",
        show_envvar=False,
        show_default=False,
    ),
):
    """Log in using a Flywheel API key.

    Examples:
    fw-beta login
    fw-beta login --status
    """
    state = get_state()
    # TODO TODO gracefully handle 400 500 errors
    try:
        fw = get_fw_client(api_key=api_key)
    except ValidationError:
        raise Error("Invalid API key format - expected <site>:<key>")
    auth_status = fw.get("/api/auth/status")
    profile = Profile(
        name=state.profile_name,
        api_key=api_key,
        id=auth_status["origin"]["id"],
        is_admin=auth_status["user_is_admin"],
        is_drone=auth_status["is_device"],
    )
    if not state.has_profile:
        state.config.profiles.append(profile)
        state.profile = profile
    elif state.profile != profile:
        state.profile.__dict__.update(profile.__dict__)
    state.save_config()
    rprint(f"Logged in to {state.profile.format()}")


def logout(
    all_: bool = Option(
        False,
        "-a",
        "--all",
        show_default=False,
        help="Log out from all saved profiles",
    ),
):
    """Log out and remove profile credentials."""
    state = get_state()
    if all_ and state.config.profiles:
        state.config.profiles.clear()
        state.save_config()
        rprint("Logged out from all saved profiles")
    elif state.has_profile:
        state.config.profiles.remove(state.profile)
        state.save_config()
        rprint(f"Logged out from {state.profile.format()}")
    else:
        rprint("Not logged in")
