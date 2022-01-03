from unittest.mock import MagicMock

from fw_core_client import CoreClient

from fw_cli.state import get_state


def test_export_gear_full(cli, api, mocker, gear_response):
    add_gear = mocker.patch("fw_cli.commands.gear.export.add_gear")
    state = get_state()
    profile = MagicMock()
    profile.name = "mytest"
    state.config.profiles = [profile]
    d_client = mocker.patch("fw_cli.commands.gear.utils.docker.from_env")
    d_client.return_value.images.pull.return_value.tags = ["test:0.1.0"]
    d_client.return_value.images.get.return_value.id = "test"
    get_core = mocker.patch("fw_cli.commands.gear.export.get_core_client")
    core = CoreClient(api_key=f"{api.url}:user")
    get_core.return_value = core
    state.fw = core
    state.profile_name = "mytest"
    state.profile = profile
    api.add_response(
        "/api/auth/status",
        {
            "origin": {"id": "test@flywheel.io"},
            "user_is_admin": True,
            "is_device": False,
        },
    )
    api.add_response("/api/gears", gear_response([("test", False)]))
    api.add_response("/api/gears/test", gear_response([("test", False)])[0])
    api.add_response("/api/gears/prepare-add", {"ticket": "test"}, method="POST")
    api.add_response("/api/gears/save", {"_id": "test-gear"}, method="POST")
    res = cli.run("gear export test:0.1.0 -d mytest")
    assert res.exit_code == 0
    add_call = add_gear.call_args
    assert add_call[0][0] == get_core.return_value
    assert add_call[0][1] == profile
    assert add_call[0][2] == f"{api.url.split('://')[1]}/test-gear:0.1.0"
    assert add_call[1]["report"] is False


def test_export_gear_exits_all_version_no_to_prompt(cli):
    res = cli.run("gear export test:0.1.0 -d mytest -a", input="no")
    assert res.exit_code == 0
    assert "Exiting" in res.stdout


def test_export_gear_errors_no_destination_found(cli):
    res = cli.run("gear export test:0.1.0 -d mytest")
    assert res.exit_code == 1
    assert "Could not find profile mytest." in res.stderr


def test_export_gear_get_gear_error(cli, api, mocker, gear_response):
    get_gear = mocker.patch("fw_cli.commands.gear.export.get_gear")
    get_gear.side_effect = ValueError("Some error")
    state = get_state()
    profile = MagicMock()
    profile.name = "mytest"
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
    get_core = mocker.patch("fw_cli.commands.gear.export.get_core_client")
    core = CoreClient(api_key=f"{api.url}:user")
    get_core.return_value = core
    state.fw = core
    state.profile_name = "mytest"
    state.profile = profile
    res = cli.run("gear export test:0.1.0 -d mytest")
    assert res.exit_code == 1
    assert "Some error" in res.stderr
