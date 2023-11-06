"""Global state."""
import functools
import logging
import os
import typing as t
from pathlib import Path

import yaml
from fw_client import FWClient
from fw_utils import Cached
from pydantic import BaseModel

from . import __version__
from .exceptions import Error

log = logging.getLogger(__name__)

RETRY_BACKOFF_FACTOR = 0.1


@functools.lru_cache()
def get_state() -> "State":
    """Return the app state (cached/singleton)."""
    return State()


def get_fw_client(api_key: str, **kwargs) -> FWClient:
    """Return a Core-API client for the given API key."""
    return FWClient(
        api_key=api_key,
        headers={"X-Accept-Feature": "Subject-Container"},
        client_name="fw-cli",
        client_version=__version__,
        connect_timeout=5.0,
        read_timeout=10.0,
        retry_backoff_factor=RETRY_BACKOFF_FACTOR,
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


def get_config(config_file: Path) -> Config:
    """Return the loaded configuration."""
    # TODO is_dir, perm, invalid/migrate
    if not config_file.exists():
        return Config()
    with open(config_file, "r", encoding="utf8") as file:
        return Config(**yaml.safe_load(file))


def get_profile(config: Config, profile_name: str) -> Profile:
    """Return the current profile."""
    for profile in config.profiles:
        if profile.name == profile_name:
            return profile
    # TODO cover, consider auto-prompting (after adding non-interactive)
    raise Error("Login required")  # pragma: no cover


class State:
    """CLI state."""

    profile_name = "default"
    debug = False
    container_client: str = "docker"

    config = Cached(get_config, fork_safe=True)
    profile = Cached(get_profile, fork_safe=True)
    user_id = Cached(lambda profile: profile.id, fork_safe=True)

    fw = Cached(lambda profile: get_fw_client(api_key=profile.api_key))

    def __init__(self):
        """Initialize state."""
        install_dir = os.getenv("FW_CLI_INSTALL_DIR", "~/.fw")
        self.app_dir = Path(install_dir).expanduser().resolve()
        self.config_file = self.app_dir / "config.yml"
        self.log_file = self.app_dir / "logs/fw.log"

    def save_config(self):
        """Save the CLI config to disk."""
        # TODO handle perm err?
        self.config_file.parent.mkdir(parents=True, exist_ok=True)
        with open(self.config_file, "w", encoding="utf8") as file:
            yaml.safe_dump(self.config.model_dump(), file)

    @property
    def has_profile(self) -> bool:
        """Return True if there is an active profile."""
        return any(prof.name == self.profile_name for prof in self.config.profiles)
