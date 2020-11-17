"""Pytest config defining fixtures used by test modules."""
# pylint: disable=missing-function-docstring,invalid-name,unused-argument,redefined-outer-name
import os
import shlex
import shutil
import tempfile
import textwrap

import pytest
from typer.testing import CliRunner

from cli.config import Config, load_config, save_config
from cli.main import app
from cli.models import Login

pytest_plugins = "fw_http_testserver"


AUTH_STATUS_USER = dict(
    is_device=False,
    origin=dict(type="user", id="user@flywheel.io"),
    roles=["site_admin"],
    user_id="user@flywheel.io",
    user_is_admin=True,
)


USER_INFO = dict(
    email="user@flywheel.io",
    firstname="Foo",
    lastname="Bar",
)


@pytest.fixture(scope="function")
def env(mocker):
    # make sure to clear config cache
    load_config.cache_clear()
    mocker.patch.dict(
        os.environ,
        dict(
            fw_core_retry_total="1",
            fw_core_connect_timeout="1",
            FW_CLI_CONFIG_FILE="config.yml",
            FW_CLI_LOG_DIR="logs",
            FW_CORE_SECURE="false",
        ),
    )


@pytest.fixture(scope="function")
def isolated_filesystem():
    """Fixture that creates a temp dir set as the current working dir."""
    cwd = os.getcwd()
    t = tempfile.mkdtemp()
    os.chdir(t)
    try:
        yield t
    finally:
        os.chdir(cwd)
        try:
            shutil.rmtree(t)
        except (OSError, IOError):
            pass


@pytest.fixture(scope="function")
def run(env, isolated_filesystem):
    """Fixture that returns a typer.testing.CliRunner instance."""
    cli_runner = CliRunner(mix_stderr=False)

    def invoke(cmd, **kwargs):
        return cli_runner.invoke(app, args=shlex.split(cmd), **kwargs)

    yield invoke


@pytest.fixture(scope="function")
def as_user(server):
    site = f"localhost:{server.port}"
    config = Config(
        profile="default",
        logins=dict(default=create_login_profile(site=site, api_key=f"{site}:key")),
    )
    save_config(config)
    server.add_response("/api/auth/status", AUTH_STATUS_USER)
    server.add_response("/api/users/self", USER_INFO)
    return USER_INFO


def create_login_profile(**kwargs):
    profile = dict(
        name="foo",
        api_key="host:key",
        api_version="0.1.0",
        auth_status=dict(
            is_admin=AUTH_STATUS_USER["user_is_admin"],
            is_device=AUTH_STATUS_USER["is_device"],
            info=USER_INFO,
            roles=AUTH_STATUS_USER["roles"],
        ),
        site="host",
        updated_at=1,
    )
    # override defaults
    profile.update(kwargs)
    return Login(**profile)


def format_output(expected):
    return textwrap.dedent(expected).lstrip()
