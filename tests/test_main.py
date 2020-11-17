"""Test main."""
# pylint: disable=missing-function-docstring,unused-argument
from pathlib import Path

import pytest

from cli.main import main


def test_main_logging(env, isolated_filesystem, mocker):
    with pytest.raises(SystemExit):
        mocker.patch("sys.argv", new=["fw", "--version"])
        main()

    with pytest.raises(SystemExit) as excinfo:
        mocker.patch("sys.argv", new=["fw", "--help"])
        main()

    assert excinfo.value.code == 0
    assert "CLI args: ['fw', '--version']" in Path("logs/cli01.log").read_text()
    latest_log = Path("logs/cli.log").read_text()
    assert "CLI version:" in latest_log
    assert "CLI args:" in latest_log
    assert "Platform:" in latest_log
    assert "Python version:" in latest_log
    assert "Python executable:" in latest_log
    assert "CLI execution time:" in latest_log
    assert "CLI exit code:" in latest_log
