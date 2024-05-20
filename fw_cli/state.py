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

    debug = False
    profile_name = "default"
    container_client: str = "docker"
    connect_timeout: int = 10
    read_timeout: int = 30

    config = Cached(get_config, fork_safe=True)
    profile = Cached(get_profile, fork_safe=True)
    user_id = Cached(lambda profile: profile.id, fork_safe=True)

    fw = Cached(
        lambda profile, connect_timeout, read_timeout: get_fw_client(
            api_key=profile.api_key,
            connect_timeout=connect_timeout,
            read_timeout=read_timeout,
        )
    )

    def __init__(self) -> None:
        """Initialize state."""
        app_dir = os.getenv("FW_CLI_CONFIG_DIR", "~/.fw")
        self.app_dir = Path(app_dir).expanduser().resolve()
        self.config_file = self.app_dir / "config.yml"
        self.log_file = self.app_dir / "logs/fw.log"
        self.secure_config()

    def save_config(self) -> None:
        """Save the CLI config to disk."""
        self.app_dir.mkdir(parents=True, exist_ok=True)
        with open(self.config_file, "w", encoding="utf8") as file:
            yaml.safe_dump(self.config.model_dump(), file)
        self.secure_config()

    def secure_config(self) -> None:
        """Ensure secure config file permissions."""
        if self.app_dir.exists():
            self.app_dir.chmod(0o700)
        if self.config_file.exists():
            self.config_file.chmod(0o600)
        for logfile in self.app_dir.glob("logs/fw.log*"):
            logfile.chmod(0o600)  # pragma: no cover

    @property
    def has_profile(self) -> bool:
        """Return True if there is an active profile."""
        return any(prof.name == self.profile_name for prof in self.config.profiles)
