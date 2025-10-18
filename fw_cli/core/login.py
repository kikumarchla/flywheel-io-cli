"""Login and logout commands."""

import getpass
import os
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

from .. import ENV_PREFIX, state
from ..exceptions import Error
from ..state import Profile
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
        fw = state.get_fw_client(
            profile.api_key, connect_timeout=1, read_timeout=1, retry_total=0
        )
    else:
        state_ = state.get_state()
        if not state_.has_profile:
            return LoginStatus.NOT_LOGGED_IN
        fw = state_.fw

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
    state_ = state.get_state()
    status = get_login_status()

    if status == LoginStatus.NOT_LOGGED_IN:
        if not state_.has_profile:
            return "Not logged in"
        return f"{red('Error:')} Not logged in to {state_.profile.format()}."
    elif status == LoginStatus.LOGGED_IN:
        return f"Logged in to {state_.profile.format()}"
    elif status == LoginStatus.EXPIRED_KEY:
        return f"{red('Error:')} API key expired for {state_.profile.format()}"
    elif status == LoginStatus.INVALID_KEY:
        return (
            f"{red('Error:')} Invalid API key for {state_.profile.format()}.\n"
            f"Ensure the key is not deleted."
        )
    elif status == LoginStatus.UNREACHABLE:
        return f"{red('Error:')} Unable to reach {state_.profile.format()}. Check your network connection."


def show_status() -> None:
    """Display the current login status and exit."""
    message = get_login_status_message()
    rprint(message)


def show_list() -> None:
    """Display the saved profiles and exit."""
    state_ = state.get_state()
    if not state_.config.profiles:
        rprint("No login profiles found")
    else:
        with ThreadPoolExecutor(
            max_workers=min(len(state_.config.profiles), 10)
        ) as executor:
            futures = {
                profile.name: executor.submit(get_login_status, profile)
                for profile in state_.config.profiles
            }
            for profile in state_.config.profiles:
                active = profile.name == state_.profile_name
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


def login(api_key: str | None = None):
    """Log in using a Flywheel API key.

    Examples:
    fw-beta login
    fw-beta login --status
    """
    state_ = state.get_state()

    # Get API key from env var if not provided
    if api_key is None:
        api_key = os.getenv(f"{ENV_PREFIX}_API_KEY")

    # Prompt for API key if still not provided
    if api_key is None:  # pragma: no cover
        api_key = getpass.getpass("Flywheel API key: ")

    # TODO gracefully handle 400 500 errors
    try:
        fw = state.get_fw_client(api_key=api_key)
    except ValidationError:
        raise Error("Invalid API key format - expected <site>:<key>")
    auth_status = fw.get("/api/auth/status")
    profile = Profile(
        name=state_.profile_name,
        api_key=api_key,
        id=auth_status["origin"]["id"],
        is_admin=auth_status["user_is_admin"],
        is_drone=auth_status["is_device"],
    )
    if not state_.has_profile:
        state_.config.profiles.append(profile)
        state_.profile = profile
    elif state_.profile != profile:
        state_.profile.__dict__.update(profile.__dict__)
    state_.save_config()
    rprint(f"Logged in to {state_.profile.format()}")


def logout(all_: bool = False):
    """Log out and remove profile credentials."""
    state_ = state.get_state()
    if all_ and state_.config.profiles:
        state_.config.profiles.clear()
        state_.save_config()
        rprint("Logged out from all saved profiles")
    elif state_.has_profile:
        state_.config.profiles.remove(state_.profile)
        state_.save_config()
        rprint(f"Logged out from {state_.profile.format()}")
    else:
        rprint("Not logged in")
