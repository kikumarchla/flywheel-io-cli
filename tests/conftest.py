"""Pytest config defining fixtures used by test modules."""
# pylint: disable=missing-function-docstring,invalid-name,unused-argument,redefined-outer-name
import os
import shlex
import shutil
import tempfile
import textwrap

import pytest
from typer.testing import CliRunner

from cli.config import AuthConfig
from cli.main import app
from cli.models import Login
from cli.net import get_core_client, get_http_client
from cli.utils import write_json_file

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

AUTH_CONFIG_FILE = "./config/auth.json"


@pytest.fixture(autouse=True)
def cache_clear():
    get_core_client.cache_clear()
    get_http_client.cache_clear()


@pytest.fixture
def env(mocker):
    # make sure to clear config cache
    mocker.patch.dict(
        os.environ,
        dict(
            FW_CORE_RETRY_TOTAL="1",
            FW_CORE_CONNECT_TIMEOUT="1",
            FW_CLI_LOG_DIR="logs",
            FW_CLI_CONFIG_DIR="./config",
            FW_CORE_SECURE="false",
        ),
    )


@pytest.fixture(autouse=True)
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


@pytest.fixture
def run(env, isolated_filesystem):
    """Fixture that returns a typer.testing.CliRunner instance."""
    cli_runner = CliRunner(mix_stderr=False)

    def invoke(cmd, **kwargs):
        return cli_runner.invoke(app, args=shlex.split(cmd), **kwargs)

    yield invoke


@pytest.fixture
def core(http_testserver):
    return http_testserver


@pytest.fixture
def as_user(core):
    profile = create_login_profile(site=core.url, api_key=f"{core.url}:key")
    auth_config = AuthConfig(
        profile="default",
        logins=dict(default=profile),
    )
    write_json_file(AUTH_CONFIG_FILE, auth_config.dict())
    core.add_response("/api/auth/status", AUTH_STATUS_USER)
    core.add_response("/api/users/self", USER_INFO)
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
