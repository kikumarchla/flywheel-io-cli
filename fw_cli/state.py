"""Global state."""
import functools
import logging
import os
import typing as t
from pathlib import Path

import yaml
from fw_core_client import CoreClient
from pydantic import BaseModel

from . import __version__
from .exceptions import Error

log = logging.getLogger(__name__)


@functools.cache
def get_state() -> "State":
    """Return the app state (cached/singleton)."""
    return State()


def get_core_client(api_key: str, **kwargs) -> CoreClient:
    """Return a Core-API client for the given API key."""
    return CoreClient(
        api_key=api_key,
        headers={"X-Accept-Feature": "Subject-Container"},
        client_name="fw-cli",
        client_version=__version__,
        connect_timeout=2.5,
        read_timeout=5.0,
        retry_backoff_factor=0.1,
        **kwargs,
    )


class Profile(BaseModel):
    """Profile model."""

    name: str
    api_key: str
    id: str
    is_admin: bool
    is_drone: bool


class Config(BaseModel):
    """Config model."""

    profiles: t.List[Profile] = []


class State:
    """CLI state."""

    profile_name = "default"
    debug = False
    env: t.Dict = {}

    def __init__(self):
        """Initialize state."""
        install_dir = os.getenv("FW_CLI_INSTALL_DIR", "~/.fw")
        self.app_dir = Path(install_dir).expanduser().resolve()
        self.config_file = self.app_dir / "config.yml"
        self.log_file = self.app_dir / "logs/fw.log"

    @functools.cached_property
    def config(self) -> Config:
        """Return the loaded configuration."""
        # TODO is_dir, perm, invalid/migrate
        if not self.config_file.exists():
            return Config()
        with open(self.config_file, "r", encoding="utf8") as file:
            return Config(**yaml.safe_load(file))

    def save_config(self):
        """Save the CLI config to disk."""
        # TODO handle perm err?
        self.config_file.parent.mkdir(parents=True, exist_ok=True)
        with open(self.config_file, "w", encoding="utf8") as file:
            yaml.safe_dump(self.config.dict(), file)

    @property
    def has_profile(self) -> bool:
        """Return True if there is an active profile."""
        return any(prof.name == self.profile_name for prof in self.config.profiles)

    @functools.cached_property
    def profile(self) -> Profile:
        """Return the current profile."""
        for profile in self.config.profiles:
            if profile.name == self.profile_name:
                return profile
        # TODO cover, consider auto-prompting (after adding non-interactive)
        raise Error("Login required")  # pragma: no cover

    @functools.cached_property
    def user_id(self) -> str:
        """Return the current user id."""
        return self.profile.id

    @functools.cached_property
    def fw(self) -> CoreClient:
        """Return Core-API client for the current profile."""
        # TODO pass in current command context as client_info for usage stats
        return get_core_client(api_key=self.profile.api_key)
