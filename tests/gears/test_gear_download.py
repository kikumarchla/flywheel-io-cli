import docker
import pytest


def test_download(cli, api, tmp_path, gear_response, mocker):
    mocker.patch.object(docker, "from_env")
    api.add_response("/api/gears", gear_response([("test", False)]))
    api.add_response("/api/gears/test", gear_response([("test", False)])[0])
    res = cli.run(f"gear download test -d {tmp_path}", input="0\n")
    assert (tmp_path / "test-gear_0.1.0").is_dir()
    assert (tmp_path / "test-gear_0.1.0/manifest.json").is_file()
    assert res.exit_code == 0


def test_download_cant_get_gears(cli, api, tmp_path):
    api.add_response("/api/gears", status=403)
    res = cli.run(f"gear download test -d {tmp_path}")
    assert res.exit_code == 1
    assert "Could not get list of gears" in res.stderr


def test_download_no_input(api, cli, tmp_path, gear_response):
    api.add_response("/api/gears", gear_response([("test", False)]))
    res = cli.run(f"gear download test -d {tmp_path}", input="\n")
    assert res.exit_code == 0
    assert "Exiting" in res.stdout


@pytest.mark.parametrize("to_handle", ["a,b", "1,2"])
def test_download_parse_error(cli, api, to_handle, gear_response):
    api.add_response("/api/gears", gear_response([("test", True)]))
    res = cli.run("gear download test-gear", input=to_handle)
    assert res.exit_code == 1
    assert "Could not parse" in res.stderr


def test_gear_download_cant_get_gear_by_id(cli, api, gear_response):
    api.add_response("/api/gears", gear_response([("test", True)]))
    api.add_response("/api/gears/test", status=404)
    res = cli.run("gear download test-gear", input="0\n")
    assert res.exit_code == 1


def test_gear_download_cant_download_image(cli, api, gear_response, mocker):
    d_patch = mocker.patch.object(docker, "from_env")
    d_patch.return_value.api.pull.side_effect = docker.errors.APIError("test")
    api.add_response("/api/gears", gear_response([("test", True)]))
    api.add_response("/api/gears/test", gear_response([("test", True)]))
    res = cli.run("gear download test-gear", input="0\n")
    assert res.exit_code == 1
