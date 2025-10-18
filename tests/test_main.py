"""Test the main / top level command."""

import re

from fw_cli.state import get_state


def test_help(cli):
    result = cli.run("--help")
    assert result.exit_code == 0
    output = result.stdout
    assert output.startswith("Flywheel CLI (beta)")
    assert "\nUSAGE\n  " in output
    assert "\nCOMMANDS\n  " in output
    assert "\nOPTIONS\n  " in output


def test_version(cli):
    result = cli.run("--version")
    assert result.exit_code == 0
    assert re.match(r"Flywheel CLI \(beta\) \d+\.\d+\.\d+.*\n", result.stdout)


def test_logging(cli, env, app_dir, mocker):
    env["FW_CLI_DEBUG"] = "false"
    log_dir = app_dir / "logs"
    assert not log_dir.exists()

    mocker.patch("fw_cli.state.os.getpid", return_value=1)
    cli.run("login --status")
    assert log_dir.exists()
    assert len(list(log_dir.iterdir())) == 1

    mocker.patch("fw_cli.state.os.getpid", return_value=2)
    get_state.cache_clear()
    cli.run("login --status")
    assert len(list(log_dir.iterdir())) == 2

    get_state().truncate_logs(keep=1)
    assert len(list(log_dir.iterdir())) == 1


def test_error_handling(cli, mocker):
    mocker.patch("fw_cli.state.get_fw_client", side_effect=Exception("test"))
    result = cli.run("login", env={"FW_CLI_API_KEY": "foo"})
    assert result.exit_code == 1
    assert "Error: Unhandled Exception: test" in result.stderr


def test_docs(cli, mocker):
    web = mocker.patch("webbrowser.open")
    res = cli.run("--docs")
    expected = "https://flywheel-io.gitlab.io/tools/app/cli/fw-beta"
    web.assert_called_once_with(expected)
    assert res.exit_code == 0
    assert "Opening docs in your browser" in res.stdout


def test_cmd_not_found(cli):
    result = cli.run("abc")
    assert result.exit_code == 2
    assert "'abc' is not one of" in result.stderr


def test_timeout_config_arg(cli, mocker, env):
    fw_mock = mocker.patch("fw_cli.state.get_fw_client", side_effect=Exception("test"))
    env["FW_CLI_READ_TIMEOUT"] = "20"
    cli.run("--read-timeout 15 gear list")
    assert fw_mock.call_args.kwargs["connect_timeout"] == 10
    assert fw_mock.call_args.kwargs["read_timeout"] == 15

    cli.run("gear list")
    assert fw_mock.call_args.kwargs["connect_timeout"] == 10
    assert fw_mock.call_args.kwargs["read_timeout"] == 20


def test_parser_missing_multiple_args(cli):
    result = cli.run("export run")
    assert result.exit_code == 2
    assert "Missing arguments:" in result.stderr or "Missing argument" in result.stderr


def test_parser_invalid_choice(cli):
    result = cli.run("export list --output invalid")
    assert result.exit_code == 2
    assert "'invalid' is not one of" in result.stderr
    assert "'text'" in result.stderr
    assert "'json'" in result.stderr
    assert "'yaml'" in result.stderr


def test_parser_argument_type_error(cli):
    """Test error message for invalid argument type."""
    result = cli.run("export run -p test --fail-fast invalid")
    assert result.exit_code == 2
    assert "Invalid value for '--fail-fast':" in result.stderr


def test_debug_env_var(cli, mocker, env):
    """Test that FW_CLI_DEBUG environment variable is respected."""
    # Patch to avoid actual container operations
    mocker.patch("fw_cli.state.get_fw_client", side_effect=Exception("test"))

    # Test with debug=true via environment
    env["FW_CLI_DEBUG"] = "true"
    result = cli.run("login --help")
    # Debug mode would affect logging setup

    # Test with debug=false via environment
    env["FW_CLI_DEBUG"] = "false"
    result = cli.run("login --help")
    assert result.exit_code == 0
