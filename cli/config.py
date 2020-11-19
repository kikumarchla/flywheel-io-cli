"""Flywheel CLI config module."""
import functools
import os
import typing as t
from pathlib import Path

import yaml
from pydantic import BaseSettings, validator

from cli import models as m

APP_NAME = "Flywheel CLI"


class Config(BaseSettings):  # pylint: disable=too-few-public-methods
    """Flywheel CLI configuration."""

    install_dir: t.Optional[str]
    logins: t.Dict[str, m.Login] = {}
    profile: t.Optional[str]
    log_dir: Path = Path("~/.fw/logs")
    log_backup_count: int = 20

    class Config:  # pylint: disable=too-few-public-methods
        """Enable envvar config using prefix 'FW_CLI_'."""

        env_prefix = "fw_cli_"

    @validator("log_dir")
    @classmethod
    def log_dir_validator(cls, value):
        """Expand user and create directory."""
        log_dir = Path(value).expanduser().resolve()
        log_dir.mkdir(exist_ok=True)
        return log_dir


def get_config_file() -> str:
    """Get config file path."""
    return os.getenv("FW_CLI_CONFIG_FILE", "~/.fw/config.yml")


@functools.lru_cache()
def load_config() -> Config:
    """Load and return configuration."""
    path = Path(get_config_file()).expanduser()
    config: t.Dict[str, t.Any] = {}
    if path.is_file():
        with open(path) as file_obj:
            config = yaml.safe_load(file_obj) or {}
    return Config(**config)


def save_config(config: Config) -> None:
    """Save configuration to the config file."""
    path = Path(get_config_file()).expanduser()
    if not path.is_file():
        path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w") as file_obj:
        yaml.safe_dump(yaml.safe_load(config.json(exclude_none=True)), file_obj)
    load_config.cache_clear()
