"""Test authentication related commands."""
# pylint: disable=missing-function-docstring
import pytest
import requests

from cli.config import AuthConfig
from cli.util import load_json_file, write_json_file
from conftest import (
    AUTH_CONFIG_FILE,
    AUTH_STATUS_USER,
    USER_INFO,
    create_login_profile,
    format_output,
)

AUTH_STATUS_DEVICE = dict(
    is_device=True,
    origin=dict(type="device", id="0"),
    roles=["drone"],
    user_id=None,
    user_is_admin=True,
)

DEVICE_INFO = dict(
    label="Dicom Reaper",
    type="reaper",
)


VERSION_RESP = dict(release="0.1.0")


def format_status_output(profile_name="default", site="host", info=None):
    info = info or USER_INFO

    if info.get("email"):
        output = f"""
        Profile name:  {profile_name}
        Site:          {site}
        User name:     {info['firstname']} {info['lastname']}
        User email:    {info['email']}
        """
    else:
        output = f"""
        Profile name:  {profile_name}
        Site:          {site}
        Device type:   {info['type']}
        Device label:  {info['label']}
        """

    return format_output(output)


@pytest.fixture(scope="function", autouse=True)
def time_mock(mocker):
    mocker.patch("time.time", return_value=1)


def test_login_persists_login_profile(run, server):
    host = f"localhost:{server.port}"
    api_key = f"{host}:key"
    server.add_response("/api/version", VERSION_RESP)
    server.add_response("/api/auth/status", AUTH_STATUS_USER)
    server.add_response("/api/users/self", USER_INFO)

    result = run("login", input=api_key)

    assert result.exit_code == 0
    assert result.output == (
        "Please enter your api key: \n"
        "Successfully logged in. Details:\n"
        f"{format_status_output(site=host)}"
    )
    config = AuthConfig(**load_json_file(AUTH_CONFIG_FILE))
    assert config.profile == "default"
    assert config.logins == dict(
        default=dict(
            api_key=api_key,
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
            site=host,
            updated_at=1,
        )
    )


def test_login_w_custom_profile_name(run, server):
    host = f"localhost:{server.port}"
    api_key = f"{host}:key"
    server.add_response("/api/version", VERSION_RESP)
    server.add_response("/api/auth/status", AUTH_STATUS_USER)
    server.add_response("/api/users/self", USER_INFO)

    result = run("login --profile foo", input=api_key)

    assert result.exit_code == 0
    assert result.output == (
        "Please enter your api key: \n"
        "Successfully logged in. Details:\n"
        f"{format_status_output(profile_name='foo', site=host)}"
    )


def test_login_multiple_profiles(run, server):
    write_json_file(
        AUTH_CONFIG_FILE,
        AuthConfig(
            profile="default",
            logins=dict(default=create_login_profile()),
        ).dict(),
    )
    host = f"localhost:{server.port}"
    api_key = f"{host}:key"
    server.add_response("/api/version", VERSION_RESP)
    server.add_response("/api/auth/status", AUTH_STATUS_USER)
    server.add_response("/api/users/self", USER_INFO)

    result = run("login --profile foo", input=api_key)

    assert result.exit_code == 0
    assert result.output == (
        "Please enter your api key: \n"
        "Successfully logged in. Details:\n"
        f"{format_status_output(profile_name='foo', site=host)}"
    )
    config = AuthConfig(**load_json_file(AUTH_CONFIG_FILE))
    assert set(config.logins.keys()) == {"default", "foo"}


def test_login_w_device_key(run, server):
    host = f"localhost:{server.port}"
    api_key = f"{host}:key"
    server.add_response("/api/version", VERSION_RESP)
    server.add_response("/api/auth/status", AUTH_STATUS_DEVICE)
    server.add_response("/api/devices/0", DEVICE_INFO)

    result = run("login", input=api_key)

    assert result.exit_code == 0
    assert result.output == (
        "Please enter your api key: \n"
        "Successfully logged in. Details:\n"
        f"{format_status_output(site=host, info=DEVICE_INFO)}"
    )


def test_login_w_invalid_api_key(run, server):
    host = f"localhost:{server.port}"
    api_key = f"{host}:key"
    server.add_response("/api/version", {"release": "0.1.0"})
    server.add_response("/api/auth/status", status=401)

    result = run("login", input=api_key)

    assert result.exit_code == 1
    assert result.output == (
        "Please enter your api key: \n"
        "ERROR: Authentication error. Details: "
        "401 Client Error: UNAUTHORIZED for url: "
        "http://localhost:5000/api/auth/status\n"
    )
    config = AuthConfig(**load_json_file(AUTH_CONFIG_FILE))
    assert config.profile is None
    assert config.logins == {}


def test_login_w_invalid_api_key_format(run):
    result = run("login", input="foo")

    assert result.exit_code == 1
    assert result.output == (
        "Please enter your api key: \n"
        "ERROR: Invalid api key format, expected in '<host>:<key>' format.\n"
    )


def test_login_activate_existing_profile(run, server):
    host = f"localhost:{server.port}"
    api_key = f"{host}:key"
    server.add_response("/api/version", VERSION_RESP)
    server.add_response("/api/auth/status", AUTH_STATUS_USER)
    server.add_response("/api/users/self", USER_INFO)

    write_json_file(
        AUTH_CONFIG_FILE,
        AuthConfig(
            profile="default",
            logins=dict(
                default=create_login_profile(),
                foo=create_login_profile(
                    api_key=api_key,
                    auth_status=dict(
                        is_admin=False,
                        is_device=False,
                        info=dict(
                            email="before_user@flywheel.io",
                            firstname="before_Foo",
                            lastname="before_Bar",
                        ),
                        roles=["before"],
                    ),
                ),
            ),
        ).dict(),
    )

    result = run("login --profile foo")

    assert result.exit_code == 0
    assert result.output == (
        "Using foo login profile ...\n"
        "Successfully logged in. Details:\n"
        f"{format_status_output(profile_name='foo', site=host, info=USER_INFO)}"
    )
    # verify that login info is refreshed
    config = AuthConfig(**load_json_file(AUTH_CONFIG_FILE))
    assert config.profile == "foo"
    assert config.logins["foo"].auth_status == dict(
        is_admin=True,
        is_device=False,
        info=dict(
            email="user@flywheel.io",
            firstname="Foo",
            lastname="Bar",
        ),
        roles=["site_admin"],
    )


def test_login_non_interactive_mode_w_envvar(run, server, monkeypatch):
    host = f"localhost:{server.port}"
    api_key = f"{host}:key"
    monkeypatch.setenv("FW_CLI_API_KEY", api_key)
    server.add_response("/api/version", VERSION_RESP)
    server.add_response("/api/auth/status", AUTH_STATUS_USER)
    server.add_response("/api/users/self", USER_INFO)

    result = run("-I login")

    assert result.exit_code == 0
    assert result.output == (
        "Successfully logged in. Details:\n" f"{format_status_output(site=host)}"
    )


def test_login_non_interactive_mode_wo_envvar(run):
    result = run("-I login")

    assert result.exit_code == 1
    assert result.output == (
        "ERROR: Running in non-interactive mode and no api key provided.\n"
        "Specify the api key using the FW_CLI_API_KEY environment variable.\n"
    )


@pytest.mark.parametrize(
    "side_effect,expected_output",
    [
        (
            requests.exceptions.ConnectionError("Foo bar"),
            "ERROR: Connection error. Details: Foo bar\n",
        ),
        (
            requests.exceptions.HTTPError("Foo bar"),
            "ERROR: Http error. Details: Foo bar\n",
        ),
    ],
)
def test_login_error_handling(side_effect, expected_output, run, mocker):
    mocker.patch(
        "requests.Session.get",
        side_effect=side_effect,
    )

    result = run("login", input="host:key")

    assert result.exit_code == 1
    assert result.output == ("Please enter your api key: \n" f"{expected_output}")
    assert load_json_file(AUTH_CONFIG_FILE) == {}


def test_status_w_device_profile(run):
    write_json_file(
        AUTH_CONFIG_FILE,
        AuthConfig(
            profile="default",
            logins=dict(
                default=create_login_profile(
                    auth_status=dict(
                        is_admin=True,
                        is_device=True,
                        info=dict(
                            label="Dicom Reaper",
                            type="reaper",
                        ),
                        roles=["drone"],
                    )
                )
            ),
        ).dict(),
    )

    result = run("status")

    assert result.exit_code == 0
    assert result.output == format_status_output(
        info=dict(
            label="Dicom Reaper",
            type="reaper",
        )
    )


def test_status_w_user_profile(run):
    write_json_file(
        AUTH_CONFIG_FILE,
        AuthConfig(
            profile="default",
            logins=dict(default=create_login_profile()),
        ).dict(),
    )

    result = run("status")

    assert result.exit_code == 0
    assert result.output == format_status_output()


def test_status_not_logged_in(run):
    result = run("status")

    assert result.exit_code == 1
    assert result.output == "No active login profile found.\n"


def test_logout_from_default(run):
    write_json_file(
        AUTH_CONFIG_FILE,
        AuthConfig(
            profile="default",
            logins=dict(
                default=create_login_profile(),
                foo=create_login_profile(),
            ),
        ).dict(),
    )

    result = run("logout")

    assert result.exit_code == 0
    assert result.output == "Successfully logged out from default profile.\n"
    config = AuthConfig(**load_json_file(AUTH_CONFIG_FILE))
    assert config.profile is None
    assert set(config.logins.keys()) == {"foo"}


def test_logout_from_non_default(run):
    write_json_file(
        AUTH_CONFIG_FILE,
        AuthConfig(
            profile="foo",
            logins=dict(
                default=create_login_profile(),
                foo=create_login_profile(),
            ),
        ).dict(),
    )

    result = run("logout")

    assert result.exit_code == 0
    assert result.output == "Successfully logged out from foo profile.\n"
    config = AuthConfig(**load_json_file(AUTH_CONFIG_FILE))
    assert config.profile == "default"
    assert set(config.logins.keys()) == {"default"}


def test_logout_from_non_default_no_default(run):
    write_json_file(
        AUTH_CONFIG_FILE,
        AuthConfig(
            profile="foo",
            logins=dict(
                foo=create_login_profile(),
                bar=create_login_profile(),
            ),
        ).dict(),
    )

    result = run("logout")

    assert result.exit_code == 0
    assert result.output == "Successfully logged out from foo profile.\n"
    config = AuthConfig(**load_json_file(AUTH_CONFIG_FILE))
    assert config.profile is None
    assert set(config.logins.keys()) == {"bar"}


def test_logout_from_non_active_one(run):
    write_json_file(
        AUTH_CONFIG_FILE,
        AuthConfig(
            profile="bar",
            logins=dict(
                default=create_login_profile(),
                foo=create_login_profile(),
                bar=create_login_profile(),
            ),
        ).dict(),
    )

    result = run("logout --profile foo")

    assert result.exit_code == 0
    assert result.output == "Successfully logged out from foo profile.\n"
    config = AuthConfig(**load_json_file(AUTH_CONFIG_FILE))
    assert config.profile == "bar"
    assert set(config.logins.keys()) == {"default", "bar"}


def test_logout_from_non_existent_profile(run):
    config_before = AuthConfig(
        profile="default",
        logins=dict(default=create_login_profile()),
    )
    write_json_file(AUTH_CONFIG_FILE, config_before.dict())

    result = run("logout --profile foo")

    assert result.exit_code == 1
    assert result.output == "ERROR: No profile with name: foo.\n"
    # config not touched
    config_after = AuthConfig(**load_json_file(AUTH_CONFIG_FILE))
    assert config_before == config_after


def test_logout_no_active_profile(run):
    write_json_file(
        AUTH_CONFIG_FILE,
        AuthConfig(
            profile=None,
            logins=dict(foo=create_login_profile()),
        ).dict(),
    )

    result = run("logout")

    assert result.exit_code == 1
    assert result.output == "No active login profile found.\n"


def test_logout_from_all_profile(run):
    write_json_file(
        AUTH_CONFIG_FILE,
        AuthConfig(
            profile="bar",
            logins=dict(
                default=create_login_profile(),
                foo=create_login_profile(),
                bar=create_login_profile(),
            ),
        ).dict(),
    )

    result = run("logout --all")

    assert result.exit_code == 0
    assert result.output == "Removed all login profiles.\n"
    config = load_json_file(AUTH_CONFIG_FILE)
    assert config == {}


def test_login_list_profiles(run):
    write_json_file(
        AUTH_CONFIG_FILE,
        AuthConfig(
            profile="foo",
            logins=dict(
                default=create_login_profile(),
                foo=create_login_profile(site="host2"),
                bar=create_login_profile(
                    auth_status=dict(
                        is_admin=True,
                        is_device=True,
                        info=dict(
                            label="Dicom Reaper",
                            type="reaper",
                        ),
                        roles=["drone"],
                    )
                ),
            ),
        ).dict(),
    )

    result = run("login --list")

    assert result.exit_code == 0
    expected = """
    Name     Site    Name          Type
    -------  ------  ------------  ------  --------
    default  host    Foo Bar       user
    foo      host2   Foo Bar       user    (active)
    bar      host    Dicom Reaper  device
    """
    assert result.output == format_output(expected)


def test_login_list_no_profile_found(run):
    result = run("login --list")

    assert result.exit_code == 0
    assert result.output == "No profile found.\n"
