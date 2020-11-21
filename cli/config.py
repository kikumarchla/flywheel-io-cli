"""Flywheel CLI config module."""
import typing as t
from pathlib import Path

from pydantic import (  # pylint: disable=no-name-in-module
    BaseModel,
    BaseSettings,
    Field,
    validator,
)

from cli import models as m
from cli.util import user_config_dir

APP_NAME = "Flywheel CLI"
ENV_PREFIX = "FW_CLI_"
DEFAULT_CONFIG_DIR = user_config_dir("flywheel")


class Config(BaseSettings):  # pylint: disable=too-few-public-methods
    """Flywheel CLI configuration."""

    log_dir: Path = Field(Path("~/.fw/logs"), description="Log directory.")
    log_backup_count: int = Field(
        20,
        description="Keep logs of the previous N execution.",
    )

    @validator("log_dir")
    @classmethod
    def log_dir_validator(cls, value):
        """Expand user and create directory."""
        log_dir = Path(value).expanduser().resolve()
        return log_dir

    class Config:  # pylint: disable=too-few-public-methods
        """Enable envvar config using prefix the common prefix."""

        env_prefix = ENV_PREFIX


class AuthConfig(BaseModel):  # pylint: disable=too-few-public-methods
    """Auth configuration."""

    profile: t.Optional[str]
    logins: t.Dict[str, m.Login] = Field(default_factory=dict)

    @property
    def active_login(self) -> t.Optional[m.Login]:
        """Get active login."""
        if self.profile:
            return self.logins.get(self.profile)
        return None
