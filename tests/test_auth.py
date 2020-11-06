"""Test authentication related commands."""
# pylint: disable=missing-function-docstring
import pytest
import requests

from cli.config import Config, load_config, save_config


def test_login_w_valid_api_key(run, server):
    api_key = f"localhost:{server.port}:key"
    server.add_response(
        "/api/auth/status",
        {
            "user_id": "user@flywheel.io",
            "origin": {"type": "user", "id": "user@flywheel.io"},
            "user_is_admin": False,
            "is_device": False,
        },
    )
    server.add_response("/api/users/self", {"firstname": "Foo", "lastname": "Bar"})

    result = run(f"login {api_key}")

    assert result.exit_code == 0
    assert result.stdout == ("Logged in with user api key\n" "Username: Foo Bar\n")
    assert load_config().api_key == api_key


@pytest.mark.parametrize(
    "side_effect,expected_output",
    [
        (
            requests.exceptions.ConnectionError("Foo bar"),
            "ERROR: Connection error. Details: Foo bar\n",
        ),
        (
            requests.exceptions.HTTPError("Foo bar"),
            "ERROR: Unknown http error. Details: Foo bar\n",
        ),
    ],
)
def test_login_error_handling(side_effect, expected_output, run, mocker):
    mocker.patch(
        "requests.Session.get",
        side_effect=side_effect,
    )

    result = run("login foo:bar")

    assert result.exit_code == 1
    assert result.stdout == expected_output
    assert load_config().api_key is None


def test_login_w_invalid_api_key(run, server):
    api_key = f"localhost:{server.port}:key"
    server.add_response("/api/auth/status", status=401)

    result = run(f"login {api_key}")

    assert result.exit_code == 1
    assert result.stdout == (
        "ERROR: Authentication error. Details: "
        "401 Client Error: UNAUTHORIZED for url: "
        "http://localhost:5000/api/auth/status\n"
    )
    assert load_config().api_key is None


def test_login_w_valid_device_key(run, server):
    api_key = f"localhost:{server.port}:key"
    server.add_response(
        "/api/auth/status",
        {
            "user_id": None,
            "origin": {"type": "device", "id": "0"},
            "user_is_admin": True,
            "is_device": True,
        },
    )
    server.add_response(
        "/api/devices/0",
        {
            "_id": "0",
            "label": "foo_bar",
            "name": "Foo Bar",
            "type": "importer",
        },
    )
    result = run(f"login {api_key}")

    assert result.exit_code == 0
    assert result.stdout == (
        "Logged in with device key\n" "Device type: importer\n" "Device name: Foo Bar\n"
    )
    assert load_config().api_key == api_key


def test_login_status_logged_in(run, server):
    api_key = f"localhost:{server.port}:key"
    save_config(Config(api_key=api_key))
    server.add_response(
        "/api/auth/status",
        {
            "user_id": "user@flywheel.io",
            "origin": {"type": "user", "id": "user@flywheel.io"},
            "user_is_admin": False,
            "is_device": False,
        },
    )
    server.add_response("/api/users/self", {"firstname": "Foo", "lastname": "Bar"})

    result = run("status")

    assert result.exit_code == 0
    assert result.stdout == ("Logged in with user api key\n" "Username: Foo Bar\n")


def test_login_status_not_logged_in(run):
    result = run("status")

    assert result.exit_code == 1
    assert result.stdout == "ERROR: Not logged in.\n"


def test_logout_logged_in(run):
    save_config(Config(api_key="foo:bar"))

    result = run("logout")

    assert result.exit_code == 0
    assert result.stdout == "Successfully logged out.\n"
    assert load_config().api_key is None


def test_logout_not_logged_in(run):
    result = run("logout")

    assert result.exit_code == 0
    assert result.stdout == "Successfully logged out.\n"
    assert load_config().api_key is None
