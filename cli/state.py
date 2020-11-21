"""Flywheel CLI global state."""
import os
import typing as t
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

from cli import util
from cli.base import Context
from cli.config import DEFAULT_CONFIG_DIR, ENV_PREFIX, AuthConfig, Config


@dataclass
class State:  # pylint: disable=too-many-instance-attributes
    """Global CLI state."""

    config_dir: Path = DEFAULT_CONFIG_DIR
    install_dir: t.Optional[Path] = None
    auth_file: Path = DEFAULT_CONFIG_DIR / "auth.json"
    dotenv_file: Path = Path(".env")
    config: Config = field(default_factory=Config)
    auth_config: AuthConfig = field(default_factory=AuthConfig)
    command: t.Optional[str] = None
    no_interaction: bool = False
    verbose: int = 0


state = State()


def update_state(ctx: Context) -> None:
    """Update the state according to the given context object."""
    state.command = ctx.command.name
    state.no_interaction = ctx.params.get("no_interaction", False)
    state.verbose = ctx.params.get("verbose", 0)
    # get dotenv file
    dotenv_file = ctx.params.get("dotenv")
    if dotenv_file:
        state.dotenv_file = Path(ctx.params["dotenv"])
    # load dotenv if exists
    if state.dotenv_file.exists():
        load_dotenv(state.dotenv_file)
    # we have evrything now to load config now
    state.config = Config()
    # determine install dir
    install_dir = os.environ.get(ENV_PREFIX + "INSTALL_DIR")
    if install_dir:
        state.install_dir = Path(install_dir)
    # determine config dir, currently only used to store logins
    state.config_dir = Path(
        os.environ.get(ENV_PREFIX + "CONFIG_DIR", util.user_config_dir("flywheel"))
    )
    # load auth config
    state.auth_file = state.config_dir / "auth.json"
    state.auth_config = AuthConfig(**util.load_json_file(state.auth_file))
