import json
from unittest.mock import MagicMock

import docker
import pytest

from fw_cli.state import get_state

from .conftest import gear_response, mock_push_response


def test_export_profile_not_found(api, cli):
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
def test_export_parse_error(cli, api, to_handle):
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


def test_export_gear_full(cli, api, mocker, monkeypatch):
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


def test_export_gear_full_debug(cli, api, mocker, monkeypatch):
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


def test_export_gear_get_gear_error(cli, api):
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
    state.profile_name = "mytest"
    state.profile = profile
    api.add_response("/api/gears", status=461)
    res = cli.run("gear export test:0.1.0 -d mytest")
    assert res.exit_code == 1
    assert "Could not get list of gears" in res.stderr
    assert "461" in res.stderr


def test_export_gear_add_gear_error(cli, api, mocker):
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


def test_download(cli, api, tmp_path, mocker):
    mocker.patch.object(docker, "from_env")
    api.add_response("/api/gears", gear_response([("test", False)]))
    api.add_response("/api/gears/test", gear_response([("test", False)])[0])
    res = cli.run(f"gear export test -p {tmp_path}", input="0\n")
    assert (tmp_path / "test-gear_0.1.0").is_dir()
    assert (tmp_path / "test-gear_0.1.0/manifest.json").is_file()
    assert res.exit_code == 0


def test_download_no_gears(cli, api, tmp_path, mocker):
    mocker.patch.object(docker, "from_env")
    api.add_response("/api/gears", [])
    res = cli.run(f"gear export test -p {tmp_path}", input="0\n")
    assert res.exit_code == 0
    assert "No gears found. Exiting" in res.stdout


def test_gear_download_full(cli, api, mocker, tmp_path, monkeypatch):
    monkeypatch.setenv("FW_CLI_DEBUG", "false")
    d_patch = mocker.patch.object(docker, "from_env")
    d_patch.return_value.api.pull.return_value = mock_push_response()
    api.add_response("/api/gears", gear_response([("test", False)]))
    gear = gear_response([("test", False)])[0]
    # Add invalid capabilities in response
    gear["gear"]["capabilities"] = None
    api.add_response("/api/gears/test", gear)
    res = cli.run(f"gear export test-gear -p {tmp_path}")
    assert res.exit_code == 0
    manifest = tmp_path / "test-gear_0.1.0/manifest.json"
    assert manifest.is_file()
    gear_image = f"{api.url.split('http://')[1]}/test-gear:0.1.0"
    with open(manifest, "r", encoding="utf-8") as fp:
        manifest_raw = json.load(fp)
        assert manifest_raw["custom"]["gear-builder"]["image"] == gear_image
        # Verify it is fixed locally
        assert manifest_raw["capabilities"] == []


def test_gear_download_full_debug(cli, api, mocker, tmp_path, monkeypatch):
    monkeypatch.setenv("FW_CLI_DEBUG", "true")
    d_patch = mocker.patch.object(docker, "from_env")
    d_patch.return_value.api.pull.return_value = mock_push_response()
    api.add_response("/api/gears", gear_response([("test", False)]))
    gear = gear_response([("test", False)])[0]
    # Add invalid capabilities in response
    gear["gear"]["capabilities"] = None
    api.add_response("/api/gears/test", gear)
    res = cli.run(f"gear export test-gear -p {tmp_path}")
    assert res.exit_code == 0
    manifest = tmp_path / "test-gear_0.1.0/manifest.json"
    assert manifest.is_file()
    gear_image = f"{api.url.split('http://')[1]}/test-gear:0.1.0"
    with open(manifest, "r", encoding="utf-8") as fp:
        manifest_raw = json.load(fp)
        assert manifest_raw["custom"]["gear-builder"]["image"] == gear_image
        # Verify it is fixed locally
        assert manifest_raw["capabilities"] == []
    assert "The push refers to repository [test/test]" in res.stderr
