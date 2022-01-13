from unittest.mock import MagicMock

import pytest

from fw_cli.state import get_state


def test_export_profile_not_found(api, cli, gear_response):
    state = get_state()
    profile = MagicMock()
    profile.name = "mytest"
    profile.api_key = f"{api.url}:myuser"
    state.config.profiles.append(profile)
    api.add_response("/api/gears", gear_response([("test", False)]))
    res = cli.run("gear export -d test my_gear_1")
    assert res.exit_code == 1
    assert "Could not find profile test" in res.stderr


@pytest.mark.parametrize("to_handle", ["a,b", "1,2"])
def test_export_parse_error(cli, api, to_handle, gear_response):
    state = get_state()
    profile = MagicMock()
    profile.name = "mytest"
    profile.api_key = f"{api.url}:user"
    state.config.profiles = [profile]
    api.add_response(
        "/api/auth/status",
        {
            "origin": {"id": "test@flywheel.io"},
            "user_is_admin": True,
            "is_device": False,
        },
    )
    api.add_response("/api/gears", gear_response([("test", False)]))
    state.profile_name = "mytest"
    state.profile = profile
    gears = gear_response([("test", False), ("test", False)])
    gears[1]["gear"]["version"] = "0.2.0"
    api.add_response("/api/gears", gears)
    res = cli.run("gear export -d mytest test-gear", input=to_handle)
    assert res.exit_code == 1
    assert "Could not parse" in res.stderr


def test_export_gear_full(cli, api, mocker, gear_response, monkeypatch):
    monkeypatch.setenv("FW_CLI_DEBUG", "false")
    add_gear = mocker.patch("fw_cli.commands.gear.export.add_gear")
    get_gear = mocker.patch("fw_cli.commands.gear.export.get_gear")
    state = get_state()
    profile = MagicMock()
    profile.name = "mytest"
    profile.api_key = f"{api.url}:user"
    state.config.profiles = [profile]
    api.add_response(
        "/api/auth/status",
        {
            "origin": {"id": "test@flywheel.io"},
            "user_is_admin": True,
            "is_device": False,
        },
    )
    api.add_response("/api/gears", gear_response([("test", False)]))
    state.profile_name = "mytest"
    state.profile = profile
    res = cli.run("gear export test:0.1.0 -d mytest")
    assert res.exit_code == 0
    assert "Exporting 1 gears" in res.stdout
    assert "test-gear:0.1.0" in res.stdout
    assert len(res.stderr) == 0
    get_gear.assert_called_once()
    add_gear.assert_called_once()


def test_export_gear_full_debug(cli, api, mocker, gear_response, monkeypatch):
    monkeypatch.setenv("FW_CLI_DEBUG", "true")
    add_gear = mocker.patch("fw_cli.commands.gear.export.add_gear")
    get_gear = mocker.patch("fw_cli.commands.gear.export.get_gear")
    state = get_state()
    profile = MagicMock()
    profile.name = "mytest"
    profile.api_key = f"{api.url}:user"
    state.config.profiles = [profile]
    api.add_response(
        "/api/auth/status",
        {
            "origin": {"id": "test@flywheel.io"},
            "user_is_admin": True,
            "is_device": False,
        },
    )
    api.add_response("/api/gears", gear_response([("test", False)]))
    state.profile_name = "mytest"
    state.profile = profile
    res = cli.run("gear export test:0.1.0 -d mytest")
    assert res.exit_code == 0
    assert "Exporting 1 gears" in res.stdout
    assert "test-gear:0.1.0" in res.stdout
    assert "Overall Progress" not in res.stdout
    assert len(res.stderr) > 0
    get_gear.assert_called_once()
    add_gear.assert_called_once()


def test_export_gear_get_gear_error(cli, api, mocker, gear_response):
    get_gear = mocker.patch("fw_cli.commands.gear.export.get_gear")
    get_gear.side_effect = ValueError("Some error")
    state = get_state()
    profile = MagicMock()
    profile.name = "mytest"
    profile.api_key = f"{api.url}:user"
    state.config.profiles = [profile]
    api.add_response(
        "/api/auth/status",
        {
            "origin": {"id": "test@flywheel.io"},
            "user_is_admin": True,
            "is_device": False,
        },
    )
    api.add_response("/api/gears", gear_response([("test", False)]))
    state.profile_name = "mytest"
    state.profile = profile
    res = cli.run("gear export test:0.1.0 -d mytest")
    assert res.exit_code == 1
    assert "Some error" in res.stderr


def test_export_gear_add_gear_error(cli, api, mocker, gear_response):
    mocker.patch("fw_cli.commands.gear.export.get_gear")
    add_gear = mocker.patch("fw_cli.commands.gear.export.add_gear")
    add_gear.side_effect = ValueError("Some error")
    state = get_state()
    profile = MagicMock()
    profile.name = "mytest"
    profile.api_key = f"{api.url}:user"
    state.config.profiles = [profile]
    api.add_response(
        "/api/auth/status",
        {
            "origin": {"id": "test@flywheel.io"},
            "user_is_admin": True,
            "is_device": False,
        },
    )
    api.add_response("/api/gears", gear_response([("test", False)]))
    state.profile_name = "mytest"
    state.profile = profile
    res = cli.run("gear export test:0.1.0 -d mytest")
    assert res.exit_code == 1
    assert "Some error" in res.stderr
