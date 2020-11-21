"""Test all command related functionalities."""
# pylint: disable=missing-function-docstring
import os
from pathlib import Path

from typer.testing import CliRunner

from cli import __version__
from cli.base import App
from cli.state import state
from conftest import format_output


def test_help(run):
    result = run("--help")

    assert "USAGE" in result.stdout
    assert "DESCRIPTION" in result.stdout
    assert "OPTIONS" in result.stdout
    assert "COMMANDS" in result.stdout
    assert f"Flywheel CLI {__version__}" in result.stdout


def test_help_shortcut(run):
    result = run("-h")

    assert "USAGE" in result.stdout
    assert "DESCRIPTION" in result.stdout
    assert "OPTIONS" in result.stdout
    assert "COMMANDS" in result.stdout
    assert f"Flywheel CLI {__version__}" in result.stdout


def test_version(run):
    result = run("--version")

    assert f"Flywheel CLI version: {__version__}\n" == result.stdout


def test_deprecated_command_w_help():
    def cmd():
        """Help text"""

    app = App()
    app.add_command(cmd, deprecated=True)
    runner = CliRunner()

    result = runner.invoke(app, ["--help"])

    assert result.exit_code == 0
    expected = f"""
    USAGE
      cmd [OPTIONS]

    DESCRIPTION
      Help text (DEPRECATED)

    OPTIONS
      --install-completion  Install completion for the current shell.
      --show-completion     Show completion for the current shell, to copy it or
                            customize the installation.

      -h, --help            Show this message and exit.

    Flywheel CLI {__version__}
    """
    assert result.output == format_output(expected)


def test_deprecated_command_wo_help():
    def cmd():
        pass

    app = App()
    app.add_command(cmd, deprecated=True)
    runner = CliRunner()

    result = runner.invoke(app, ["--help"])

    assert result.exit_code == 0
    expected = f"""
    USAGE
      cmd [OPTIONS]

    DESCRIPTION
       (DEPRECATED)

    OPTIONS
      --install-completion  Install completion for the current shell.
      --show-completion     Show completion for the current shell, to copy it or
                            customize the installation.

      -h, --help            Show this message and exit.

    Flywheel CLI {__version__}
    """
    assert result.output == format_output(expected)


def test_help_w_arguments():
    def cmd(arg1: str):  # pylint: disable=unused-argument
        pass

    app = App()
    app.add_command(cmd)
    runner = CliRunner()

    result = runner.invoke(app, ["--help"])

    assert result.exit_code == 0
    expected = f"""
    USAGE
      cmd [OPTIONS] ARG1

    ARGUMENTS
      ARG1  [required]

    OPTIONS
      --install-completion  Install completion for the current shell.
      --show-completion     Show completion for the current shell, to copy it or
                            customize the installation.

      -h, --help            Show this message and exit.

    Flywheel CLI {__version__}
    """
    assert result.output == format_output(expected)


def test_load_dotenv_default_path(isolated_filesystem, run, mocker):
    env_copy = os.environ.copy()
    env_copy.pop("FW_CLI_LOG_DIR", None)
    env_copy.pop("FW_CORE_SECURE", None)
    mocker.patch.dict(os.environ, env_copy, clear=True)
    dotenv = """
    FW_CLI_LOG_DIR=foo
    FW_CLI_LOG_BACKUP_COUNT=300
    FW_CORE_SECURE=false
    """
    Path(".env").write_text(format_output(dotenv))

    run("status")

    assert state.config.log_dir == Path(isolated_filesystem) / "foo"
    assert state.config.log_backup_count == 300
    assert os.environ.get("FW_CLI_LOG_DIR") == "foo"
    assert os.environ.get("FW_CLI_LOG_BACKUP_COUNT") == "300"
    # non cli env variables also loaded
    assert os.environ.get("FW_CORE_SECURE") == "false"


def test_load_dotenv_custom_path(isolated_filesystem, run, mocker):
    env_copy = os.environ.copy()
    env_copy.pop("FW_CLI_LOG_DIR", None)
    mocker.patch.dict(os.environ, env_copy, clear=True)
    dotenv = """
    FW_CLI_LOG_DIR=foo
    """
    Path("foo.env").write_text(format_output(dotenv))

    run("--dotenv foo.env status")

    assert state.config.log_dir == Path(isolated_filesystem) / "foo"
    assert os.environ.get("FW_CLI_LOG_DIR") == "foo"
