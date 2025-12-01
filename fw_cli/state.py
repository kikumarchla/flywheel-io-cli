"""Global state."""

import functools
import json
import logging
import os
import re
import sys
from contextlib import suppress
from datetime import datetime
from functools import partial
from importlib.metadata import distribution
from pathlib import Path
from typing import Any

import yaml
from fw_client import FWClient
from fw_utils import Cached
from pydantic import BaseModel
from rich import print as rprint

import fw_cli

from . import ENV_PREFIX, __version__
from . import styles as s
from .exceptions import Error

log = logging.getLogger(__name__)

FW_DIST = "https://storage.googleapis.com/flywheel-dist"
CLI_GIT = "https://gitlab.com/flywheel-io/tools/app/cli/-/raw/main"


def getenv(cls: type, key: str):
    """Return config from prefixed envvar, with type casting and default."""
    default = getattr(fw_cli, f"DEFAULT_{key.upper()}")
    return cls(os.getenv(f"{ENV_PREFIX}_{key}", default))


def getenv_bool(key: str, default: bool = False) -> bool:
    """Return boolean from prefixed envvar."""
    value = os.getenv(f"{ENV_PREFIX}_{key}")
    return value.lower() in ("1", "true", "yes", "on") if value else default


DEBUG = partial(getenv_bool, "DEBUG")
LOG_BACKUP_COUNT = partial(getenv, int, "LOG_BACKUP_COUNT")
LOG_MAX_BYTES = partial(getenv, int, "LOG_MAX_BYTES")
LOGS_RETAINED = partial(getenv, int, "LOGS_RETAINED")
LIVE_REFRESH_INTERVAL = partial(getenv, float, "LIVE_REFRESH_INTERVAL")
RETRY_BACKOFF_FACTOR = partial(getenv, float, "RETRY_BACKOFF_FACTOR")
RETRY_TOTAL = partial(getenv, float, "RETRY_TOTAL")
CONNECT_TIMEOUT = partial(getenv, int, "CONNECT_TIMEOUT")
READ_TIMEOUT = partial(getenv, int, "READ_TIMEOUT")
SSL_VERIFY = partial(getenv, str, "SSL_VERIFY")
CONCURRENT_FILE_UPLOADS = partial(getenv, int, "CONCURRENT_FILE_UPLOADS")
CONCURRENT_CHUNK_UPLOADS = partial(getenv, int, "CONCURRENT_CHUNK_UPLOADS")
# TODO implement range-reads / chunks for downloads to improve large file performance
CONCURRENT_FILE_DOWNLOADS = partial(getenv, int, "CONCURRENT_FILE_DOWNLOADS")
DISABLE_COMPATIBILITY_CHECK = partial(getenv_bool, "DISABLE_COMPATIBILITY_CHECK")
DISABLE_AUTO_UPDATE = partial(getenv_bool, "DISABLE_AUTO_UPDATE")


@functools.lru_cache()
def get_state() -> "State":
    """Return the app state (cached/singleton)."""
    return State()


class Compat(BaseModel):
    """Compatibility model."""

    release_minor: str
    latest_minor: str
    compat_minors: list[str] = []
    latest_patch: str | None = None
    checked: datetime


class Profile(BaseModel):
    """Profile model."""

    name: str
    api_key: str
    id: str
    is_admin: bool
    is_drone: bool
    compat: Compat | None = None

    def format(self, no_colors: bool = False) -> str:
        """Format a profile as a colorized string."""
        site = self.api_key.rsplit(":", maxsplit=1)[0]
        user = f"drone {self.id}" if self.is_drone else self.id
        if no_colors:
            return f"{site} as {user} (profile: {self.name})"
        return f"{s.cyan(site)} as {s.cyan(user)} (profile: {self.name})"


class Config(BaseModel):
    """Config model."""

    profiles: list[Profile] = []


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


def get_fw_client(api_key: str, **kwargs) -> FWClient:
    """Return a Core-API client for the given API key."""
    state = get_state()
    connect_timeout = kwargs.pop("connect_timeout", state.connect_timeout)
    read_timeout = kwargs.pop("read_timeout", state.read_timeout)
    ssl_verify = kwargs.pop("ssl_verify", state.ssl_verify)
    retry_backoff_factor = kwargs.pop(
        "retry_backoff_factor", fw_cli.DEFAULT_RETRY_BACKOFF_FACTOR
    )
    retry_total = kwargs.pop("retry_total", fw_cli.DEFAULT_RETRY_TOTAL)
    kwargs.setdefault("verify", validate_ssl_verify(ssl_verify))
    return FWClient(
        api_key=api_key,
        # TODO remove when updating to newer client which has these set
        headers={"X-Accept-Feature": "Subject-Container"},
        client_name="fw-cli",
        client_version=__version__,
        retry_backoff=retry_backoff_factor,
        retry_total=retry_total,
        timeout=(connect_timeout, read_timeout),
        **kwargs,
    )


def get_fw_client_for_state(
    profile: Profile,
    connect_timeout: int = fw_cli.DEFAULT_CONNECT_TIMEOUT,
    read_timeout: int = fw_cli.DEFAULT_READ_TIMEOUT,
    ssl_verify: str = fw_cli.DEFAULT_SSL_VERIFY,
) -> FWClient:
    """Return a Core-API client for the given API key - no kwargs for state."""
    client = get_fw_client(
        profile.api_key,
        connect_timeout=connect_timeout,
        read_timeout=read_timeout,
        ssl_verify=ssl_verify,
    )
    if not DISABLE_COMPATIBILITY_CHECK():  # pragma: no cover
        check_version_compat(client, profile)
    return client


def validate_ssl_verify(ssl_verify: bool | str) -> bool | str:  # pragma: no cover
    """Return validated SSL verify parameter."""
    if isinstance(ssl_verify, bool):
        return ssl_verify
    if ssl_verify.lower() in ("yes", "true", ""):
        return True
    if ssl_verify.lower() in ("no", "false"):
        return False
    if Path(ssl_verify).exists():
        # NOTE requests handles CA bundle paths in verify
        # TODO replace w/ loaded SSL ctx for httpx where this is deprecated
        return ssl_verify
    raise ValueError(f"Invalid SSL verify parameter: {ssl_verify!r}")


class State:
    """CLI state."""

    debug = False
    profile_name = "default"
    container_client: str = fw_cli.DEFAULT_CONTAINER_CLIENT
    connect_timeout: int = fw_cli.DEFAULT_CONNECT_TIMEOUT
    read_timeout: int = fw_cli.DEFAULT_READ_TIMEOUT
    ssl_verify: str = fw_cli.DEFAULT_SSL_VERIFY

    config = Cached(get_config)
    profile = Cached(get_profile)
    fw = Cached(get_fw_client_for_state)

    def __init__(self) -> None:
        """Initialize state."""
        app_dir = os.getenv("FW_CLI_CONFIG_DIR", "~/.fw")
        self.app_dir = Path(app_dir).expanduser().resolve()
        self.config_file = self.app_dir / "config.yml"
        timestamp = datetime.now().strftime("%Y%m%dT%H%M%S")
        self.log_file = self.app_dir / f"logs/{timestamp}.{os.getpid()}.log"
        self.ssl_verify = validate_ssl_verify(self.ssl_verify)
        self.secure_config()
        self.truncate_logs()

    def __setattr__(self, name: str, value: Any) -> None:
        """Set an attribute value by name on the instance."""
        if name == "ssl_verify":
            value = validate_ssl_verify(value)
        super().__setattr__(name, value)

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
        for log_file in self.app_dir.glob("logs/*"):
            with suppress(FileNotFoundError):
                log_file.chmod(0o600)

    def truncate_logs(self, keep: int = fw_cli.DEFAULT_LOGS_RETAINED) -> None:
        """Remove old log files, only keeping the N most recent ones."""
        # NOTE this hardly depends on that the file name contains the timestamp and pid
        log_files = sorted(self.app_dir.glob("logs/*"), reverse=True)
        for log_file in log_files[keep:]:
            log_file.unlink(missing_ok=True)

    @property
    def has_profile(self) -> bool:
        """Return True if there is an active profile."""
        return any(prof.name == self.profile_name for prof in self.config.profiles)


def check_version_compat(  # noqa: PLR0912
    fw: FWClient, profile: Profile
):  # pragma: no cover
    """Check cli version compatibility with Flywheel."""
    if "update" == sys.argv[1] or is_dev_mode():
        return
    now = datetime.now()
    minor = functools.partial(re.sub, r"^(\d+\.\d+).*", r"\1")
    patch = functools.partial(re.sub, r"^(\d+\.\d+\.\d+).*", r"\1")
    # check if we need to refresh: no compat data or last check was on a different day
    if not profile.compat or profile.compat.checked.date() < now.date():
        core_v = cli_v = release_minor = None
        latest_ver, compat_vers = "stable", []
        # attempt to get release/cli compat info from xfer (20.3+)
        try:
            xfer_v = fw.get("/xfer/version")
        except Exception as exc:
            log.warning(exc)
            try:
                core_v = fw.get("/api/version")
                cli_v = fw.get(f"{CLI_GIT}/versions.json")
            except Exception as exc:
                log.warning(exc)
            # backwards compat: support pre-20.3 (ie. no /xfer/version)
            if core_v and cli_v:
                release_minor = minor(core_v.get("flywheel_release", ""))
                compat_vers = cli_v.get(release_minor, [])
                latest_ver = compat_vers[0] if compat_vers else latest_ver
        else:
            release_minor = minor(xfer_v.get("version"))
            latest_ver = xfer_v.get("latest_cli_version", latest_ver)
            compat_vers = xfer_v.get("compat_cli_versions", [])

        if release_minor:
            if (latest_patch := latest_ver) in ["stable", "latest"]:
                latest_patch = get_latest_compat_patch(fw, latest_ver)
            profile.compat = Compat(
                release_minor=release_minor,
                compat_minors=compat_vers,
                latest_minor=minor(latest_ver),
                latest_patch=latest_patch,
                checked=datetime.now(),
            )
            get_state().save_config()
    if not profile.compat:
        log.warning("Could not check release version compatibility")
        return

    release_minor = profile.compat.release_minor
    current = patch(__version__)
    latest = profile.compat.latest_patch

    if not latest or current == latest:
        return
    if os.getenv("FW_CLI_INSTALL_DIR") and not DISABLE_AUTO_UPDATE:
        create_update_trigger(latest, current, release_minor, fw.base_url.host)
    else:
        msg = (
            f"Please install CLI version {latest} "
            f"instead of the current {current} in order to\n"
            f"ensure compatibility with Flywheel {release_minor} "
            f"on {fw.base_url.host}."
        )
        rprint(s.yellow(msg), file=sys.stderr)


def create_update_trigger(
    latest: str, current: str, release_minor: str, host: str
):  # pragma: no cover
    """Create a script file to trigger auto-update and relaunch."""
    state = get_state()
    is_windows = sys.platform == "win32"
    trigger_file = state.app_dir / (
        "update-pending.bat" if is_windows else "update-pending.sh"
    )
    msg = (
        f"Auto-updating CLI from {current} to {latest} "
        f"for compatibility with Flywheel {release_minor} on {host}"
    )
    rprint(s.yellow(msg), file=sys.stderr)

    # create platform-specific script that will update and relaunch
    if is_windows:
        script_content = f"""@echo off
setlocal enabledelayedexpansion
set ORIGINAL_ARGS=%*
"%FW_CLI_INSTALL_DIR%\\fw-beta.bat" update {latest}
if !ERRORLEVEL! neq 0 exit /b !ERRORLEVEL!
"%FW_CLI_INSTALL_DIR%\\fw-beta.bat" !ORIGINAL_ARGS!
exit /b !ERRORLEVEL!
"""
    else:
        script_content = f"""#!/bin/sh
set -e
ORIGINAL_ARGS="$@"
"$FW_CLI_INSTALL_DIR/fw-beta" update {latest}
exec "$FW_CLI_INSTALL_DIR/fw-beta" $ORIGINAL_ARGS
"""

    try:
        trigger_file.write_text(script_content, encoding="utf-8")
        if not is_windows:
            trigger_file.chmod(0o700)
        log.info(f"Created update trigger script at {trigger_file}")
    except Exception as exc:
        log.warning(f"Failed to create update trigger: {exc}")
        # fall back to showing warning message
        msg = (
            f"Please install CLI version {latest} "
            f"instead of the current {current} in order to\n"
            f"ensure compatibility with Flywheel {release_minor} on {host}."
        )
        rprint(s.yellow(msg), file=sys.stderr)


def get_latest_compat_patch(fw: FWClient, tag: str) -> str | None:  # pragma: no cover
    """Get the latest patch version for the given floating tag like stable."""
    url, headers = f"{FW_DIST}/fw-cli/{tag}", {"Authorization": None}
    try:
        response = fw.get(f"{url}/VERSION", headers=headers, raw=True)
        if response.status_code == 200:
            return response.text.strip()
        response = fw.get(f"{url}/install.sh", headers=headers, raw=True)
        response.raise_for_status()
    except Exception as exc:
        log.warning(exc)
        return None
    match = re.search(r'CLI_VERSION="?(\d+\.\d+\.\d+)', response.text)
    return match.group(1) if match else None


def is_dev_mode() -> bool:  # pragma: no cover
    """Check if CLI is installed in editable mode."""
    try:
        dist = distribution("fw-cli")
        # editable installs have direct_url.json with "editable": true
        if content := dist.read_text("direct_url.json"):
            direct_url = json.loads(content)
            return direct_url.get("dir_info", {}).get("editable", False)
    except Exception:
        pass
    return False
