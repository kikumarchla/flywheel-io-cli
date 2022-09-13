"""Test the main / top level command."""
import re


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
    assert re.match(r"Flywheel CLI \(beta\) \d+\.\d+\.\d+\n", result.stdout)


def test_logging(cli, env, app_dir):
    env["FW_CLI_DEBUG"] = "false"
    log_dir = app_dir / "logs"
    assert not log_dir.exists()

    cli.run("login --status")
    assert log_dir.exists()
    assert set(log_dir.iterdir()) == {log_dir / "fw.log"}

    cli.run("login --status")
    assert set(log_dir.iterdir()) == {log_dir / "fw.log", log_dir / "fw.log.1"}


def test_error_handling(cli, mocker):
    mocker.patch("fw_cli.commands.login.get_core_client", side_effect=Exception("test"))
    result = cli.run("login", env={"FW_CLI_API_KEY": "foo"})
    assert result.exit_code == 1
    assert result.stderr.endswith("Error: Exception: test\n")


def test_docs(cli, mocker):
    web = mocker.patch("fw_cli.patch.webbrowser")
    res = cli.run("--docs")
    expected = "https://flywheel-io.gitlab.io/tools/app/cli/fw"
    web.open.assert_called_once_with(expected)
    assert res.exit_code == 0
    assert "Opening docs in your browser" in res.stdout
