"""Flywheel CLI config module."""
# pylint: disable=too-few-public-methods
import typing as t
from pathlib import Path

from pydantic import BaseModel, BaseSettings, Field, validator

from . import __version__
from . import models as m
from .utils import user_config_dir

APP_NAME = "Flywheel CLI"
APP_VERSION = __version__
ENV_PREFIX = "FW_CLI_"
DEFAULT_CONFIG_DIR = user_config_dir("flywheel")


class Config(BaseSettings):
    """Flywheel CLI configuration."""

    log_dir: Path = Field(Path("~/.fw/logs"), description="Log directory.")

    @validator("log_dir")
    @classmethod
    def log_dir_validator(cls, value):
        """Expand user and create directory."""
        log_dir = Path(value).expanduser().resolve()
        return log_dir

    class Config:
        """Enable envvar config using prefix the common prefix."""

        env_prefix = ENV_PREFIX


class AuthConfig(BaseModel):
    """Auth configuration."""

    profile: t.Optional[str]
    logins: t.Dict[str, m.Login] = Field(default_factory=dict)

    @property
    def active_login(self) -> t.Optional[m.Login]:
        """Get active login."""
        if self.profile:
            return self.logins.get(self.profile)
        return None
