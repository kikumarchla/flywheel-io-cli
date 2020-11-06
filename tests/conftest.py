"""Pytest config defining fixtures used by test modules."""
# pylint: disable=missing-function-docstring,invalid-name,unused-argument,redefined-outer-name
import os
import shlex
import textwrap

import pytest
from typer.testing import CliRunner

from cli.config import load_config
from cli.main import app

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


def format_output(expected):
    return textwrap.dedent(expected).lstrip()
