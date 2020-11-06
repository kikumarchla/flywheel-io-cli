"""Pytest config defining fixtures used by test modules."""
# pylint: disable=missing-function-docstring,invalid-name,unused-argument,redefined-outer-name
import os
import shlex
import textwrap

import pytest
from typer.testing import CliRunner

from cli.config import Config, load_config, save_config
from cli.main import app
from cli.models import Login

pytest_plugins = "fw_http_testserver"


@pytest.fixture(scope="function")
def env(mocker):
    mocker.patch.dict(
        os.environ,
        dict(
            fw_core_retry_total="1",
            fw_core_connect_timeout="1",
            FW_CLI_CONFIG_FILE="config.yml",
            FW_CORE_SECURE="false",
        ),
    )


@pytest.fixture(scope="function")
def run(env):
    """Fixture that returns a typer.testing.CliRunner instance."""
    load_config.cache_clear()
    cli_runner = CliRunner(mix_stderr=False)

    def invoke(cmd, **kwargs):
        return cli_runner.invoke(app, args=shlex.split(cmd), **kwargs)

    with cli_runner.isolated_filesystem():
        yield invoke


@pytest.fixture(scope="function")
def config(server):
    site = f"localhost:{server.port}"
    config = Config(
        profile="default",
        logins=dict(default=create_login_profile(site=site, api_key=f"{site}:key")),
    )
    save_config(config)
    return config


def create_login_profile(**kwargs):
    profile = dict(
        name="foo",
        api_key="host:key",
        api_version="0.1.0",
        auth_status=dict(
            is_admin=True,
            is_device=False,
            info=dict(
                email="user@flywheel.io",
                firstname="Foo",
                lastname="Bar",
            ),
            roles=["site_admin"],
        ),
        site="host",
        updated_at=1,
    )
    # override defaults
    profile.update(kwargs)
    return Login(**profile)


def format_output(expected):
    return textwrap.dedent(expected).lstrip()
